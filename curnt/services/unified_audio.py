"""Master-owned logical speakers. Cross-provider links require identity proof or user confirmation.
No network calls from the UI; existing transport contracts remain authoritative.
"""
from pathlib import Path
import hashlib, uuid
from curnt.atomic_io import atomic_write_json

ROLES=('spotify_direct','music_assistant','home_assistant','radio_browser','raumfeld_chime','ha_chime','alexa')
LABELS={'spotify_direct':'Spotify','music_assistant':'Music Assistant','home_assistant':'Home Assistant · Musik','radio_browser':'Webradio','raumfeld_chime':'Raumfeld','ha_chime':'Home Assistant · Audio','alexa':'Amazon Alexa'}
KEEP='__keep_legacy__'
RESTORE='__restore_legacy__'
ROOM_SPEAKER='__room_speaker__'
SPEAKER_PREFIX='speaker:'

def key(role,value):
    return 'sp-'+hashlib.sha256((role+'\0'+value).encode()).hexdigest()[:24]

def inventory(path, *, snapshot=None, ha_states=(), doc=None):
    from curnt.services import silk_discovery,tufty_audio_outputs,spotify_runtime,spotify_profiles,raumfeld_radio,badgeware
    path=Path(path); snap=silk_discovery.read(path) if snapshot is None else snapshot
    if doc is None:doc=badgeware.load(path/'tufty_music.json')
    rows={}
    def add(role,value,name,available=True,identity=''):
        if isinstance(value,str) and value and len(value)<=300 and not any(ord(c)<32 for c in value):
            rows[(role,value)]={'name':str(name or value)[:160],'available':bool(available),'identity':identity}
    for r in tufty_audio_outputs.cached_outputs(path):
        role='ha_chime' if r.get('source')=='ha' else 'raumfeld_chime'
        add(role,r['location'],r['name'],snap.get('ha_status')=='ok' and r['location'][3:] in snap.get('ha_ids',[]) if role=='ha_chime' else snap.get('at') and 'SSDP' not in snap.get('errors',[]) and any(x.get('url')==r['location'] for x in snap.get('devices',[])),snap.get('ha_udns',{}).get(r['location'][3:],'') if role=='ha_chime' and snap.get('ha_status')=='ok' else '')
    from curnt.services import music_assistant as ma
    ma_rows=(snap.get('ma_players',[]) if snap.get('ma_status') in ('ok','offline') else ma.load(path).get('player_options',[])) if ma.enabled(path) else []
    for r in ma_rows:
        if r.get('value','').startswith('ma-id:'):
            add('music_assistant',r['value'],r.get('name'),snap.get('ma_status')=='ok' and r.get('available') and not r.get('problem'),r.get('hardware_uuid','') if snap.get('ma_status')=='ok' else '')
    for r in snap.get('devices',[]):
        if 'SSDP' not in snap.get('errors',[]) and r.get('kind')=='raumfeld' and r.get('avtransport') and ('raumfeld_chime',r.get('url')) in rows:
            ident=uuid_value(r.get('id'))
            if ident and sum(1 for x in snap.get('devices',[]) if x.get('kind')=='raumfeld' and uuid_value(x.get('id'))==ident)==1 and snap.get('audio_identity',{}).get(r['url'],r['id']).casefold()==r['id'].casefold():
                rows[('raumfeld_chime',r['url'])]['identity']=ident
    for profile in spotify_profiles.SLOTS:
        sample=spotify_runtime.read_snapshot(spotify_profiles.token_path(profile,path).parent)
        if sample.get('reason')=='ok':
            for name in ((sample.get('entity') or {}).get('attributes') or {}).get('source_list',[]):add('spotify_direct',name,name)
    native=set(raumfeld_radio.known_rooms(path))
    for (role,value),meta in rows.items():
        if role=='raumfeld_chime':
            meta['native_room']=raumfeld_radio.native_room_for_endpoint(path,value)
            identified=meta['identity'] or (snap.get('audio_identity') or {}).get(value,'')
            meta['virtual']=silk_discovery.virtual_renderer(snap,value,identified)
            meta['selectable']=bool(meta['available'] and not meta['virtual'])
            if meta['virtual']:meta['eligible']=False
            if silk_discovery.physical_room(snap,value,identified):
                meta['display_name']=silk_discovery.physical_room(snap,value,identified)

            # A positively identified conflict is not a suitable new gong target.
            if snap.get('at') and 'SSDP' not in snap.get('errors',[]):
                observed=[x for x in snap.get('devices',[]) if x.get('url')==value and x.get('kind')=='raumfeld']
                expected=(snap.get('audio_identity') or {}).get(value,'')
                ids={x.get('id','').casefold() for x in observed if x.get('avtransport')}
                if observed and (len(ids)!=1 or expected and ids!={expected.casefold()}):meta['eligible']=False
    from curnt.services import dlna_audio,dlna_radio,ha_radio
    retained=dlna_audio.targets(path)
    ha_targets=ha_radio.targets(path)
    dlna_names=set(dlna_radio.targets(path))
    for name in raumfeld_radio.all_rooms(path):
        add('radio_browser',name,name,not retained.get(name,{}).get('retained',False))
        meta=rows.get(('radio_browser',name))
        if meta is not None:
            meta['radio_kind']='native' if name in native else 'stream'
            # UI suggestion only, based on the exact HA entity, not alias/name.
            # Native and DLNA precedence must not be bypassed.
            if name not in native and name not in dlna_names and name in ha_targets and ('ha_chime','ha:'+ha_targets[name]) in rows:
                meta['ha_target']='ha:'+ha_targets[name]

    from curnt.services import alexa
    for r in alexa.players(path):
        add('alexa',r['id'],r['name'],r['available'])
        if ('alexa',r['id']) in rows:rows['alexa',r['id']]['eligible']=bool(r['available'])
    entities={r.get('entity_id') for r in badgeware.entries(doc).values() if r.get('provider','home_assistant')=='home_assistant'}
    for state in ha_states or ():
        if isinstance(state,dict) and state.get('entity_id') in entities:
            for name in (state.get('attributes') or {}).get('source_list',[]):add('home_assistant',name,name)
    return rows

def route_eligible(rows,role,value,routes):
    meta=rows.get((role,value))
    if not meta or meta.get('eligible') is False:return False
    if role!='radio_browser':return True
    native=routes.get('raumfeld_chime')
    if not native:return True
    endpoint=rows.get(('raumfeld_chime',native),{})
    # Legacy cached/test inventories without a verified mapping are not proof
    # of incompatibility. An explicit empty native_room is a failed resolution.
    if 'native_room' not in endpoint:return True
    return bool(endpoint['native_room'] and value==endpoint['native_room'] and meta.get('radio_kind')=='native')


def repaired_radio_routes(groups,rows):
    # Only repair the exact former physical alias of this explicitly assigned
    # native endpoint, never a similarly named arbitrary HA/DLNA player.
    used=owners(groups)
    for sid,g in groups.items():
        routes=g['routes'];old=routes.get('radio_browser');native=rows.get(('raumfeld_chime',routes.get('raumfeld_chime')),{});new=native.get('native_room')
        if old and new and old!=new and old==native.get('name') and route_eligible(rows,'radio_browser',new,routes) and not (used.get(('radio_browser',new),set())-{sid}) and not (used.get(('radio_browser',old),set())-{sid}):
            routes['radio_browser']=new;used.setdefault(('radio_browser',new),set()).add(sid)
    return groups


def uuid_value(value):
    try:return str(uuid.UUID(str(value or '').lower().removeprefix('uuid:')))
    except (ValueError,TypeError):return ''

def blocked(doc):
    return {tuple(x) for x in doc.get('speaker_detached_routes',[]) if isinstance(x,list) and len(x)==2 and all(isinstance(v,str) for v in x)}

def owners(groups):
    result={}
    for sid,g in groups.items():
        for pair in g['routes'].items():result.setdefault(pair,set()).add(sid)
    return result

def groups(doc,rows):
    """Only saved speakers and unambiguous cross-provider hardware identities.
    Raw endpoints (including Spotify/radio aliases) are never standalone speakers.
    A manually detached endpoint stays a finding until explicitly assigned again.
    """
    result={}
    for sid,item in (doc.get('logical_speakers') or {}).items():
        if not isinstance(item,dict):continue
        routes={r:v for r,v in (item.get('routes') or {}).items() if r in ROLES and isinstance(v,str) and v}
        result[sid]={'name':item.get('name') or sid,'routes':routes}
        if isinstance(item.get('power'),dict) and item['power']:result[sid]['power']=item['power']
    excluded=blocked(doc)
    by_identity={}
    for pair,m in rows.items():
        ident=uuid_value(m.get('identity'))
        if ident and m.get('available') and m.get('eligible') is not False and pair[0] in ('raumfeld_chime','music_assistant','ha_chime'):
            by_identity.setdefault(ident,[]).append(pair)
    for ident,matches in sorted(by_identity.items()):
        roles={r for r,v in matches}
        if len(roles)!=len(matches):continue
        ownership=owners(result)
        assigned=set().union(*(ownership.get(pair,set()) for pair in matches))
        if len(assigned)>1:continue
        free=[pair for pair in matches if pair not in ownership and pair not in excluded]
        if not free:continue
        if assigned:
            sid=next(iter(assigned))
            identities={uuid_value(rows.get(pair,{}).get('identity')) for pair in result[sid]['routes'].items()}-{''}
            if identities-{ident}:continue
            # Never silently replace a manually configured route of the same kind.
            for role,value in free:
                if role not in result[sid]['routes']:result[sid]['routes'][role]=value
        elif len(free)>=2:
            # A single discovery record cannot establish a leading physical device.
            # Independent providers reporting the same UUID can.
            lead=next((x for x in free if x[0]=='raumfeld_chime'),free[0])
            sid=key('hardware',ident)
            if sid not in result:
                result[sid]={'name':rows[lead]['name'],'routes':dict(free)}
    return dict(sorted(repaired_radio_routes(result,rows).items(),key=lambda x:(x[1]['name'].casefold(),x[0])))

def findings(doc,rows,available=None):
    available=groups(doc,rows) if available is None else available
    used=owners(available)
    return {pair:m for pair,m in rows.items() if pair not in used}

def revision(group):
    import json
    return hashlib.sha256(json.dumps(group,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def save_speaker(path,sid,name,values,*,expected='',ha_states=(),power_entity=None,power_timeout=None):
    """One locked transaction; ownership is enforced even for stale/forged POSTs."""
    from curnt.services import badgeware
    path=Path(path);name=name.strip()
    if not 1<=len(name)<=64 or any(ord(c)<32 for c in name):raise ValueError('Lautsprechername erforderlich (max. 64 Zeichen)')
    if set(values) not in (set(ROLES),set(ROLES)-{'alexa'}) or any(not isinstance(v,str) or len(v)>300 or any(ord(c)<32 for c in v) for v in values.values()):raise ValueError('Ungültige Anbindung')
    with badgeware.locked(path) as doc:
        rows=inventory(path.parent,ha_states=ha_states,doc=doc);available=groups(doc,rows)
        if sid and sid not in available:raise ValueError('Lautsprecher nicht gefunden – bitte aktualisieren')
        old=available.get(sid,{'name':'','routes':{}})
        if sid and expected!=revision(old):raise ValueError('Lautsprecher wurde inzwischen geändert – bitte aktualisieren')
        if any(other!=sid and g['name'].casefold()==name.casefold() for other,g in available.items()):
            # Allow editing an existing legacy duplicate without requiring a rename.
            if not sid or name.casefold()!=old['name'].casefold():raise ValueError('Lautsprechername bereits vorhanden')
        used=owners(available);new={r:v for r,v in values.items() if v}
        if 'alexa' not in values and old['routes'].get('alexa'):new['alexa']=old['routes']['alexa']
        for pair in new.items():
            if used.get(pair,set())-{sid}:raise ValueError('Anbindung ist bereits einem anderen Lautsprecher zugeordnet – bitte aktualisieren')
            if (not route_eligible(rows,*pair,new) or rows.get(pair,{}).get('selectable') is False) and old['routes'].get(pair[0])!=pair[1]:raise ValueError('Anbindung nicht geeignet oder nicht gefunden – bitte aktualisieren')
        from curnt.services import speaker_power
        power=speaker_power.configure(path.parent,doc,old,new,power_entity,power_timeout,ha_states)
        detached=blocked(doc);detached.update(set(old['routes'].items())-set(new.items()));detached.difference_update(new.items())
        doc['speaker_detached_routes']=[list(x) for x in sorted(detached)]
        sid=sid or 'sp-'+uuid.uuid4().hex
        # Persist automatic groups too, so another request cannot reassign their endpoints.
        doc['logical_speakers']=available
        doc['logical_speakers'][sid]={'name':name,'routes':new}
        if power:doc['logical_speakers'][sid]['power']=power
        atomic_write_json(path,doc,mode=0o600)
        return sid

def delete_speaker(path,sid,*,expected='',ha_states=()):
    from curnt.services import badgeware
    path=Path(path)
    with badgeware.locked(path) as doc:
        available=groups(doc,inventory(path.parent,ha_states=ha_states,doc=doc))
        if sid not in available or revision(available[sid])!=expected:raise ValueError('Lautsprecher wurde inzwischen geändert – bitte aktualisieren')
        if sid in (doc.get('room_speaker_ids') or {}).values() or SPEAKER_PREFIX+sid in (doc.get('nfc_tag_audio_targets') or {}).values():raise ValueError('Lautsprecher wird noch in einem Raum oder NFC-Tag verwendet')
        detached=blocked(doc)|set(available.pop(sid)['routes'].items())
        doc['speaker_detached_routes']=[list(x) for x in sorted(detached)]
        doc['logical_speakers']=available
        atomic_write_json(path,doc,mode=0o600)

def selected(doc,rid):
    mapping=doc.get('room_speaker_ids') or {}
    if rid not in mapping:return None
    return (doc.get('logical_speakers') or {}).get(mapping[rid],{'routes':{}})

def routes(doc,rid):
    group=selected(doc,rid)
    return None if group is None else group.get('routes',{})

def chime_eligible(group,rows):
    return any(route_eligible(rows,r,v,group['routes']) for r,v in group['routes'].items() if r in ('raumfeld_chime','ha_chime'))


def chime(doc,rid):
    row=routes(doc,rid)
    if row is None:return None
    return row.get('raumfeld_chime') or row.get('ha_chime') or ''

def update_room_mapping(doc,path,rid,sid,*,ha_states=()):
    """Validate and update the caller's locked document; caller commits once."""
    if rid not in (doc.get('room_control_rooms') or {}):raise ValueError('Unbekannter Raum')
    if sid==KEEP or (doc.get('room_speaker_ids') or {}).get(rid)==sid:return
    if sid==RESTORE:
        raise ValueError('Frühere Einzelzuordnungen sind nicht mehr auswählbar. Bitte einen logischen Lautsprecher zuordnen.')
    available=groups(doc,inventory(Path(path).parent,ha_states=ha_states,doc=doc))
    if sid and sid not in available:raise ValueError('Lautsprecher nicht gefunden – bitte Auswahl aktualisieren')
    if sid:
        if any(len(owners(available)[pair])>1 for pair in available[sid]['routes'].items()):raise ValueError('Lautsprecher hat eine mehrdeutige Anbindung – bitte zuerst korrigieren')
        doc['logical_speakers']=available
    doc.setdefault('room_speaker_ids',{})[rid]=sid

def save_room(path,rid,sid,*,ha_states=()):
    from curnt.services import badgeware
    path=Path(path)
    with badgeware.locked(path) as doc:
        update_room_mapping(doc,path,rid,sid,ha_states=ha_states)
        atomic_write_json(path,doc,mode=0o600)

def merge(path,primary,secondary,*,ha_states=()):
    """Explicitly confirmed by admin. Preserve every reference to either group."""
    from curnt.services import badgeware
    path=Path(path)
    with badgeware.locked(path) as doc:
        available=groups(doc,inventory(path.parent,ha_states=ha_states,doc=doc))
        if primary==secondary or primary not in available or secondary not in available:raise ValueError('Zwei unterschiedliche Lautsprecher auswählen')
        a,b=available[primary],available[secondary]
        if set(a['routes']) & set(b['routes']):raise ValueError('Konflikt: Beide Geräte haben dieselbe Anbindung. Keine Änderung vorgenommen.')
        if any(owners(available)[pair]-{primary,secondary} for pair in [*a['routes'].items(),*b['routes'].items()]):raise ValueError('Anbindung ist bereits einem anderen Lautsprecher zugeordnet')
        if a.get('power') and b.get('power'):raise ValueError('Konflikt: Beide Lautsprecher haben eine Einschaltautomatik.')
        saved=doc['logical_speakers']=available
        saved[primary]={'name':a['name'],'routes':{**a['routes'],**b['routes']}}
        power=a.get('power') or b.get('power')
        if power:saved[primary]['power']=power
        saved.pop(secondary,None)
        for rid,sid in (doc.get('room_speaker_ids') or {}).items():
            if sid==secondary:doc['room_speaker_ids'][rid]=primary
        for uid,value in (doc.get('nfc_tag_audio_targets') or {}).items():
            if value==SPEAKER_PREFIX+secondary:doc['nfc_tag_audio_targets'][uid]=SPEAKER_PREFIX+primary
        atomic_write_json(path,doc,mode=0o600)

def nfc_chime(doc,uid):
    from curnt.services.nfc_tags import global_room_assignments
    value=(doc.get('nfc_tag_audio_targets') or {}).get(uid,'')
    if value==ROOM_SPEAKER:
        return chime(doc,global_room_assignments(doc).get(uid)) or ''
    if isinstance(value,str) and value.startswith(SPEAKER_PREFIX):
        row=(doc.get('logical_speakers') or {}).get(value[len(SPEAKER_PREFIX):],{}).get('routes',{})
        return row.get('raumfeld_chime') or row.get('ha_chime') or ''
    return value

def refresh_groups(path,snapshot):
    from curnt.services import badgeware
    registry=Path(path)/'tufty_music.json'
    with badgeware.locked(registry) as doc:
        stored=doc.get('logical_speakers') or {}
        found=groups(doc,inventory(path,snapshot=snapshot,doc=doc))
        if found!=stored:
            doc['logical_speakers']=found
            atomic_write_json(registry,doc,mode=0o600)

def repair_routes(doc,role,remap):
    changed=False
    for item in (doc.get('logical_speakers') or {}).values():
        row=item.get('routes') or {};old=row.get(role)
        if old in remap and remap[old]!=old and not any(g is not item and g.get('routes',{}).get(role)==remap[old] for g in (doc.get('logical_speakers') or {}).values()):row[role]=remap[old];changed=True
    old_blocked=blocked(doc)
    new_blocked={(r,remap.get(v,v) if r==role else v) for r,v in old_blocked}
    if new_blocked!=old_blocked:
        doc['speaker_detached_routes']=[list(x) for x in sorted(new_blocked)];changed=True
    return changed

def legacy_refs(doc,rid):
    from curnt.services.room_targets import legacy_explicit,candidates
    from curnt.services.badgeware import presto_timer_targets
    refs=set((r,v) for r,v in legacy_explicit(doc,rid).items() if v)
    for r,values in candidates(doc,rid).items():
        if r not in legacy_explicit(doc,rid):refs.update((r,v) for v in values if v and v!=ROOM_SPEAKER)
    c=presto_timer_targets(doc).get(rid)
    if c:refs.add(('ha_chime' if c.startswith('ha:') else 'raumfeld_chime',c))
    return refs

def legacy_match(doc,rid,available):
    refs=legacy_refs(doc,rid)
    if not refs:return ''
    matches=[sid for sid,g in available.items() if refs<=set(g['routes'].items())]
    return matches[0] if len(matches)==1 else ''
