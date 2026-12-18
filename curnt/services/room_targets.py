"""Explicit room-owned targets; legacy values stay intact until confirmed by admin."""
from curnt.atomic_io import atomic_write_json

PROVIDERS=('spotify_direct','home_assistant','music_assistant','radio_browser')
KEEP='__keep_legacy__'

def priority(doc,rid):
    value=(doc.get('room_music_priority') or {}).get(rid,'spotify_direct')
    return value if value in ('spotify_direct','music_assistant') else 'spotify_direct'

def legacy_explicit(doc,rid):
    row=(doc.get('room_music_targets') or {}).get(rid,{})
    return {k:v for k,v in row.items() if k in PROVIDERS and isinstance(v,str)} if isinstance(row,dict) else {}

def explicit(doc,rid):
    from curnt.services.unified_audio import routes
    row=routes(doc,rid)
    if row is not None:return {k:row.get(k,'') for k in PROVIDERS}
    return legacy_explicit(doc,rid)

def candidates_by_room(doc, room_ids, *, device_entries=None, rooms=None, music=None):
    """Collect existing suggestions once for a set of rooms; never persist them."""
    from curnt.services import badgeware,nfc_tags
    result={rid:{k:set() for k in PROVIDERS} for rid in room_ids}
    if device_entries is None:device_entries=badgeware.entries(doc)
    for key,item in device_entries.items():
        p=item.get('provider','home_assistant')
        if p not in PROVIDERS:continue
        mapping=item.get('presto_room_targets') or {}
        fixed=badgeware.resolved_fixed_room(doc,key,device_entries=device_entries)
        # Only visit configured candidate rooms. Keep the existing fixed-room
        # precedence and historical handling of non-dict mapping data.
        candidate_ids=(mapping.keys() | {fixed}) & result.keys() if isinstance(mapping,dict) else result
        for rid in candidate_ids:
            value=item.get('presto_music_target') if fixed==rid else mapping.get(rid)
            if isinstance(value,str) and value.strip():result[rid][p].add(value.strip())
    if rooms is None:rooms=nfc_tags.global_room_assignments(doc)
    if music is None:music=nfc_tags.tag_music_targets(doc,rooms=rooms)
    for uid,value in music.items():
        rid=rooms.get(uid)
        if rid in result:
            # Tag target is historically Spotify; no automatic inference for MA.
            result[rid]['spotify_direct'].add(value)
    return result

def candidates(doc,rid):
    return candidates_by_room(doc,[rid])[rid]

def target(doc,rid,provider,legacy=''):
    from curnt.services.unified_audio import ROOM_SPEAKER,routes
    if provider=='alexa':return (routes(doc,rid) or {}).get('alexa','')
    return explicit(doc,rid).get(provider,'' if legacy==ROOM_SPEAKER else legacy)

def save(path,name,rid,targets,preferred=None):
    from curnt.services import badgeware
    import uuid
    keep_name=name is None
    if not keep_name:
        name=name.strip()
        if not name or len(name)>64 or any(ord(c)<32 for c in name):raise ValueError('Raumname erforderlich (max. 64 Zeichen)')
    elif not rid:raise ValueError('Unbekannter Raum')
    if set(targets)!=set(PROVIDERS) or any(not isinstance(v,str) or len(v)>256 or any(ord(c)<32 for c in v) for v in targets.values()):raise ValueError('Ungültiges Wiedergabeziel')
    if preferred is not None and preferred not in ('spotify_direct','music_assistant'):raise ValueError('Ungültige Quellenpriorität')
    with badgeware.locked(path) as doc:
        registry=doc.setdefault('room_control_rooms',{})
        if rid and rid not in registry:raise ValueError('Unbekannter Raum')
        if keep_name:name=registry[rid]['name']
        if any(k!=rid and r['name'].casefold()==name.casefold() for k,r in registry.items()):raise ValueError('Raumname bereits vorhanden')
        if not rid:
            rid=uuid.uuid4().hex;registry[rid]={'area':'','categories':[],'docks':[]}
        registry[rid]['name']=name
        updated=legacy_explicit(doc,rid)
        for k,v in targets.items():
            if v!=KEEP:updated[k]=v.strip()
        doc.setdefault('room_music_targets',{})[rid]=updated
        if preferred is not None:doc.setdefault('room_music_priority',{})[rid]=preferred
        atomic_write_json(path,doc,mode=0o600)
        return rid
