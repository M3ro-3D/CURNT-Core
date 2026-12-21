"""Master-only Room Control. No polling workers; only allow-listed HA entities/services."""
import hmac, json, math, re, uuid, hashlib
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlsplit, parse_qs
from curnt.services import badgeware
from curnt.services.ha_scoped_states import entity_id, read_many, read_one
from curnt.services.prusalink import NoRedirect
from curnt.atomic_io import atomic_write_json
from curnt.features import home_assistant_enabled
from curnt.services.tufty_dock import normalize_uid

KINDS={'climate':('climate',),'light':('light',),'cover':('cover',),'fan':('fan',),'humidifier':('humidifier',),'switch':('switch',),'scene':('scene','script')}

# Display-only, high-contrast device identifiers. They never change HA light colour.
LIGHT_COLORS = (
    ('#f4ce56', 'Gelb', 'Yellow'), ('#42c6e5', 'Cyan', 'Cyan'),
    ('#f78bc9', 'Pink', 'Pink'), ('#56d995', 'Grün', 'Green'),
    ('#ffa563', 'Orange', 'Orange'), ('#af9bff', 'Violett', 'Purple'),
    ('#77b9ff', 'Blau', 'Blue'), ('#ff7980', 'Rot', 'Red'),
)
LIGHT_COLOR_VALUES = frozenset(entry[0] for entry in LIGHT_COLORS)

def light_color(category, eid, index=0):
    """Resolved display colour for current light; safe for legacy room configs."""
    assigned = category.get('colors') or {}
    raw = assigned.get(eid) if isinstance(assigned, dict) else None
    return raw if isinstance(raw, str) and raw in LIGHT_COLOR_VALUES else LIGHT_COLORS[index % len(LIGHT_COLORS)][0]

MAX_NAV_ITEMS = 7  # 320 px Tufty: max seven tappable/scrollable focus positions.


def navigation_items(room):
    """Only structurally valid, assigned entities become direct main-nav entries."""
    if room.get('navigation_mode') != 'tiles':
        return None
    # Direct navigation is independent of the classic category configuration.
    permitted = {(item.get('kind'), item.get('entity'))
                 for item in room.get('navigation_items', ()) if isinstance(item, dict)}
    entries = []
    for item in room.get('navigation_items', ()):
        if not isinstance(item, dict):
            continue
        pair = (item.get('kind'), item.get('entity'))
        if pair in permitted and pair not in entries:
            entries.append(pair)
        if len(entries) >= MAX_NAV_ITEMS:
            break
    return entries


def valid_entity(kind,eid):
    return isinstance(eid,str) and bool(re.fullmatch(r'[a-z_]+\.[a-z0-9_]+',eid)) and eid.split('.')[0] in KINDS.get(kind,())

def catalog(states):
    return {s['entity_id']: {'name':str((s.get('attributes') or {}).get('friendly_name') or s['entity_id']), 'area':str((s.get('_curnt') or {}).get('area_id') or ''), 'area_name':str((s.get('_curnt') or {}).get('area_name') or '')} for s in states if isinstance(s,dict) and any(valid_entity(k,s.get('entity_id')) for k in KINDS)}

def rooms(doc): return doc.get('room_control_rooms',{})


def ordered_room_ids(registry, saved_order):
    """Per-Tufty ordering; unknown/deleted IDs disappear, new rooms append."""
    if not isinstance(saved_order, list):
        saved_order = []
    result = list(dict.fromkeys(r for r in saved_order if isinstance(r, str) and r in registry))
    return result + [rid for rid in registry if rid not in result]

def control_pairs(room):
    """The central room's effective controls, in the centrally defined order."""
    direct = navigation_items(room)
    pairs = direct if direct is not None else [
        (cat['kind'], eid) for cat in room.get('categories', []) for eid in cat['entities']]
    return list(dict.fromkeys((kind, eid) for kind, eid in pairs if valid_entity(kind, eid)))


def control_revision(room):
    return hashlib.sha256(json.dumps(control_pairs(room), separators=(',', ':')).encode()).hexdigest()


def allowed_room_ids(doc, key):
    item = doc if key == 'legacy' else badgeware.entries(doc).get(key, {})
    if badgeware.hardware_type(item) in ('presto', 'android'):
        return list(badgeware.presto_room_choices(doc, key))
    return item.get('room_access', [])


def effective_room(room, target, rid):
    """Apply a device-specific allowlist, without mutating shared room data.
    
    Missing override inherits; an explicitly empty list hides all controls.
    New global controls are automatically inherited only in inheritance mode.
    Read-only room sensors remain global and independent of control visibility.
    """
    overrides = target.get('room_control_overrides', {})
    if not isinstance(overrides, dict) or rid not in overrides:
        return room
    raw = overrides[rid]
    selected = set(x for x in raw if isinstance(x, str)) if isinstance(raw, list) else set()
    allowed = {(kind, eid) for kind, eid in control_pairs(room)
               if kind + '|' + eid in selected}
    cats = []
    for cat in room.get('categories', []):
        ids = [eid for eid in cat['entities'] if (cat['kind'], eid) in allowed]
        if ids:
            new = {**cat, 'entities': ids, 'main': cat['main'] if cat['main'] in ids else ids[0]}
            if isinstance(cat.get('colors'), dict):
                new['colors'] = {eid: color for eid, color in cat['colors'].items() if eid in ids}
            cats.append(new)
    tiles = [x for x in room.get('navigation_items', [])
             if isinstance(x, dict) and (x.get('kind'), x.get('entity')) in allowed]
    return {**room, 'categories': cats, 'navigation_items': tiles}


def temperature_sensor(eid, state):
    """Optional independent HA temperature sensor (read-only)."""
    if not isinstance(eid, str) or not re.fullmatch(r'sensor\.[a-z0-9_]+', eid):
        return False
    if not isinstance(state, dict):
        return False
    attrs=state.get('attributes') or {}
    return attrs.get('device_class') == 'temperature' or attrs.get('unit_of_measurement') in ('°C','°F')

def humidity_sensor(eid, state):
    """HA relative humidity sensor; battery percentages are not humidity."""
    return (isinstance(eid, str) and bool(re.fullmatch(r'sensor\.[a-z0-9_]+', eid))
            and isinstance(state, dict)
            and (state.get('attributes') or {}).get('device_class') == 'humidity')

def numeric_reading(state, default_unit):
    if not isinstance(state, dict): return None, default_unit
    attrs=state.get('attributes') or {}
    unit=attrs.get('unit_of_measurement') or default_unit
    if state.get('state') in ('unknown', 'unavailable', None): return None, unit
    try: value=float(state.get('state'))
    except (TypeError, ValueError): return None, unit
    return (value if math.isfinite(value) else None), unit

def temperature_reading(state):
    return numeric_reading(state, '°C')

def humidity_reading(state):
    value, unit=numeric_reading(state, '%')
    if unit != '%' or value is None or not 0<=value<=100: return None, '%'
    return value, '%'

def thermostat_humidity(state):
    if not isinstance(state,dict) or state.get('state') in ('unknown','unavailable',None): return None
    value=(state.get('attributes') or {}).get('current_humidity')
    if isinstance(value,bool): return None
    try: value=float(value)
    except (TypeError,ValueError): return None
    return value if math.isfinite(value) and 0<=value<=100 else None


def room_entity_ids(room):
    """Only assigned visible devices and selected independent sensors."""
    direct = navigation_items(room)
    ids = ([eid for kind, eid in direct if valid_entity(kind, eid)] if direct is not None
           else [eid for cat in room.get('categories', []) for eid in cat['entities'] if valid_entity(cat['kind'], eid)])
    for key in ('temperature_sensor', 'humidity_sensor'):
        eid = room.get(key)
        if isinstance(eid, str) and re.fullmatch(r'sensor\.[a-z0-9_]+', eid):
            ids.append(eid)
    return tuple(dict.fromkeys(ids))


def room_readings(room, states):
    """Independent readings; in direct mode only visible climate tiles supply fallback."""
    tid=room.get('temperature_sensor') or ''
    hid=room.get('humidity_sensor') or ''
    direct=navigation_items(room)
    fallback=(next((eid for kind,eid in direct if kind=='climate'), '') if direct is not None
              else next((c['main'] for c in room.get('categories',[]) if c['kind']=='climate'), ''))
    if tid:
        temp,tu=temperature_reading(states.get(tid))
    else:
        m=model(fallback,states.get(fallback)) if fallback else None
        raw=m.get('current') if m and m.get('available') else None
        try: temp=float(raw) if raw is not None else None
        except (TypeError, ValueError):temp=None
        if temp is not None and not math.isfinite(temp):temp=None
        tu=m.get('current_unit') if m else '°C'
    humid,hu=(thermostat_humidity(states.get(fallback)),'%') if hid=='thermostat' else humidity_reading(states.get(hid)) if hid else (None,'%')
    return {'temperature':temp,'temperature_unit':tu or '°C',
            'temperature_enabled':bool(tid or fallback),
            'humidity':humid,'humidity_unit':hu,'humidity_enabled':bool(hid)}


def configure_room_identity(path, name, rid=''):
    """Global room creation/rename independent of a device, HA or NFC tag."""
    name=name.strip()
    if not name or len(name)>64 or any(ord(c)<32 for c in name):raise ValueError('Raumname erforderlich (max. 64 Zeichen)')
    with badgeware.locked(path) as doc:
        registry=doc.setdefault('room_control_rooms',{})
        if any(k!=rid and r['name'].casefold()==name.casefold() for k,r in registry.items()):raise ValueError('Raumname bereits vorhanden')
        if rid:
            if rid not in registry:raise ValueError('Unbekannter Raum')
            registry[rid]['name']=name
        else:
            rid=uuid.uuid4().hex
            registry[rid]={'name':name,'area':'','categories':[],'docks':[]}
        atomic_write_json(path,doc,mode=0o600)
        return rid


def importable_areas(doc, areas):
    rooms=doc.get('room_control_rooms',{})
    used_areas={r.get('area') for r in rooms.values()}
    names={r['name'].casefold() for r in rooms.values()}
    return {aid:name for aid,name in areas.items() if isinstance(aid,str) and aid and isinstance(name,str)
            and 0<len(name.strip())<=64 and not any(ord(c)<32 for c in name)
            and aid not in used_areas and name.strip().casefold() not in names}

def import_areas(path, selected, areas):
    """Import only selected HA room identities. No device controls are granted."""
    if not selected or len(selected)>100 or len(set(selected))!=len(selected):
        raise ValueError('Bitte Räume auswählen.')
    with badgeware.locked(path) as doc:
        available=importable_areas(doc,areas)
        if not set(selected)<=set(available):raise ValueError('Raumliste geändert – bitte neu laden.')
        names=[available[aid].strip() for aid in selected]
        if len(set(n.casefold() for n in names))!=len(names):raise ValueError('Raumnamen sind nicht eindeutig.')
        registry=doc.setdefault('room_control_rooms',{})
        for aid,name in zip(selected,names):
            registry[uuid.uuid4().hex]={'name':name,'area':aid,'categories':[],'docks':[]}
        atomic_write_json(path,doc,mode=0o600)
        return len(selected)

def configure(path,key,form,ha_states=(),ha_areas=None):
    def v(k,d=''): return (form.get(k) or [d])[0]
    # Reordering and membership changes are purely local configuration writes:
    # do not inspect HA entities or fetch the HA area cache on those paths.
    editing_entities = v('room_settings') in ('add', 'save')
    if editing_entities and ha_areas is None:
        from curnt.web_setup_cache import load_ha_area_cache
        ha_areas = load_ha_area_cache()
    known_areas = ({a["area"]: a["area_name"] or a["area"] for a in catalog(ha_states).values() if a["area"]}
                   if editing_entities else {})
    if editing_entities:
        known_areas.update(ha_areas or {})
    with badgeware.locked(path) as doc:
        if key is None:
            if v('room_settings') not in ('add','save','remove') or 'room_assignment_present' in form: raise ValueError('Ungültige globale Raumeinstellung')
            target=None
        else:
            if key not in badgeware.entries(doc): raise ValueError('Unbekanntes Gerät')
            target=doc if key=='legacy' else doc['badgeware'][key]
        registry=doc.setdefault('room_control_rooms',{})
        action=v('room_settings'); rid=v('room_id'); known=catalog(ha_states) if editing_entities else {}
        if action in ('access','settings'):
            if action=='access':
                requested=form.get('room_access',[])
                if any(r not in registry for r in requested): raise ValueError('Unbekannter Raum')
                target['room_access']=list(dict.fromkeys(requested))
                if 'room_order' in form:
                    order=form['room_order']
                    if len(order)!=len(registry) or set(order)!=set(registry):
                        raise ValueError('Ungültige Raumreihenfolge')
                    target['room_order']=list(order)
            # Historical access requests may include settings fields. Update
            # those only when explicitly supplied, never reset an unrelated
            # option during a room-assignment request.
            if action=='settings' or 'room_enabled' in form:
                target['room_enabled']=v('room_enabled')=='1'
            if (action=='settings' and badgeware.hardware_type(target) not in ('presto','android')) or 'room_idle_seconds' in form:
                idle=int(v('room_idle_seconds','180'))
                if idle not in (0,60,120,180,300,600,900): raise ValueError('Ungültiger Displaytimer')
                target['room_idle_seconds']=idle
            if (action=='settings' and badgeware.hardware_type(target) not in ('presto','android')) or 'room_keep_awake_charging' in form:
                target['room_keep_awake_charging']=v('room_keep_awake_charging')=='1'
            if action=='settings' and badgeware.hardware_type(target) not in ('presto','android'):
                # Optional per-Tufty passive NFC search; defaults off.
                target['room_passive_docks']=v('room_passive_docks')=='1'
        elif action=='move_room':
            if badgeware.hardware_type(target) != 'tufty' or rid not in registry or v('direction') not in ('up','down'):
                raise ValueError('Ungültige Raumreihenfolge')
            ordered=ordered_room_ids(registry,target.get('room_order',[]))
            i=ordered.index(rid); j=i+(-1 if v('direction')=='up' else 1)
            if 0<=j<len(ordered):
                ordered[i],ordered[j]=ordered[j],ordered[i]
                target['room_order']=ordered
        elif action=='room_scope':
            if rid not in registry:
                raise ValueError('Unbekannter Raum')
            if v('room_access_present')=='1' and badgeware.hardware_type(target)=='tufty':
                access=list(target.get('room_access',[]))
                if v('room_assigned')=='1':
                    if rid not in access: access.append(rid)
                else:
                    access=[r for r in access if r!=rid]
                target['room_access']=access
            elif rid not in allowed_room_ids(doc,key):
                raise ValueError('Raum nicht für dieses Gerät freigegeben')
            room=registry[rid]
            if v('room_revision') != control_revision(room):
                raise ValueError('Raumfunktionen wurden geändert – bitte Seite neu laden')
            mode=v('room_scope')
            if mode not in ('inherit','custom'): raise ValueError('Ungültiger Bedienumfang')
            overrides=target.setdefault('room_control_overrides',{})
            if mode=='inherit':
                overrides.pop(rid,None)
            else:
                valid=[kind+'|'+eid for kind,eid in control_pairs(room)]
                from curnt.services import room_ambient
                if room_ambient.device(Path(path).parent,rid):
                    valid.append(room_ambient.PAIR)
                requested=form.get('room_visible',[])
                if not isinstance(requested,list) or any(x not in valid for x in requested):
                    raise ValueError('Gerät gehört nicht zur Raumkonfiguration')
                overrides[rid]=[x for x in valid if x in requested]
            if not overrides: target.pop('room_control_overrides',None)
        elif action=='tag_assignment':
            if isinstance(doc.get('nfc_room_assignments'),dict):
                raise ValueError('NFC-Zuordnungen werden jetzt zentral unter Master → System verwaltet')
            from curnt.services.nfc_tags import known
            tags=set(known(doc)); room_ids=set(registry)
            mapping={}
            for uid in tags:
                rid=v('nfc_room_'+uid)
                if rid:
                    if rid not in room_ids or rid not in target.get('room_access',[]): raise ValueError('Raum nicht auf diesem Tufty aktiviert')
                    mapping[uid]=rid
            target['room_tag_assignments']=mapping
        elif action=='order':
            # Ordering is per Tufty, completely independent of shared room
            # content and which rooms happen to be assigned to this device.
            requested=form.get('room_order',[])
            if (not isinstance(requested,list) or len(requested)!=len(registry)
                    or len(set(requested))!=len(requested) or set(requested)!=set(registry)):
                raise ValueError('Ungültige Raumreihenfolge')
            target['room_order']=list(requested)
        elif action=='assignment':
            # Per-Tufty membership only. A switch must never implicitly save or
            # overwrite the shared room definition, settings, or another Tufty.
            if rid not in registry: raise ValueError('Unbekannter Raum')
            allowed=list(target.get('room_access',[]))
            if v('room_assigned')=='1' and rid not in allowed: allowed.append(rid)
            elif v('room_assigned')!='1': allowed=[r for r in allowed if r!=rid]
            target['room_access']=allowed
        elif action=='add':
            area=v('room_area'); name=v('room_name').strip() if not area else known_areas.get(area, '')
            if not name or len(name)>64: raise ValueError('Raumname erforderlich (max. 64 Zeichen)')
            if any(r['name'].casefold()==name.casefold() for r in registry.values()): raise ValueError('Raumname bereits vorhanden')
            if area and area not in known_areas: raise ValueError('Unbekannter HA-Raum')
            rid=uuid.uuid4().hex; registry[rid]={'name':name,'area':area,'categories':[],'docks':[]}
        elif action=='save':
            if rid not in registry: raise ValueError('Unbekannter Raum')
            old=registry[rid]; name=v('room_name').strip()
            if not name or len(name)>64: raise ValueError('Raumname erforderlich')
            if any(k!=rid and r['name'].casefold()==name.casefold() for k,r in registry.items()): raise ValueError('Raumname bereits vorhanden')
            area=v('room_area'); cats=[]
            if area and area!=old.get('area') and area not in known_areas: raise ValueError('Unbekannter HA-Raum')
            previous={e for c in old['categories'] for e in c['entities']}
            previous_tiles={(a.get('kind'), a.get('entity')) for a in old.get('navigation_items', ())
                            if isinstance(a, dict)}
            for i,kind in enumerate(KINDS):
                # The classic category setup is not edited when using direct tiles.
                # Keep it intact for users who switch back to the original UI.
                if v('room_navigation_mode', old.get('navigation_mode','categories')) == 'tiles':
                    break
                if v('enable_'+kind)!='1': continue
                main=v('main_'+kind); extra=form.get('extra_'+kind,[])
                if not main: raise ValueError('Hauptgerät fehlt: '+kind)
                entities=list(dict.fromkeys([main]+extra))
                if len(entities)>40 or any(not valid_entity(kind,e) or e not in known and e not in previous for e in entities): raise ValueError('Ungültige Entität: '+kind)
                order=int(v('order_'+kind,str(i+1)))
                if not 1<=order<=len(KINDS): raise ValueError('Ungültige Reihenfolge')
                cat={'kind':kind,'main':main,'entities':entities}
                if kind == 'light':
                    # Colours belong to HA entity IDs, not positional menu slots.
                    # Only selected devices survive; removed lights lose old metadata.
                    old_light=next((c for c in old['categories'] if c.get('kind')=='light'), {})
                    old_devices=old_light.get('entities') or []
                    colors={}
                    for j, eid in enumerate(entities):
                        old_index=old_devices.index(eid) if eid in old_devices else j
                        fallback=light_color(old_light, eid, old_index)
                        field='main_color_light' if eid == main else 'color_light_'+eid
                        chosen=v(field, fallback)
                        if chosen not in LIGHT_COLOR_VALUES:
                            raise ValueError('Ungültige Kennfarbe für Leuchte')
                        colors[eid]=chosen
                    cat['colors']=colors
                cats.append((order,i,cat))
            # Room measurements live independently of the currently selected heating device.
            # Support old experimental per-climate sensor entries if they exist.
            legacy_temp=next((c.get('temperature_sensor','') for c in old.get('categories',[]) if c.get('kind')=='climate'),'')
            temp=v('room_temperature_sensor', old.get('temperature_sensor', legacy_temp))
            humidity=v('room_humidity_sensor',old.get('humidity_sensor',''))
            by_id={a.get('entity_id'):a for a in ha_states if isinstance(a,dict)}
            for sensor,predicate,sensor_label in ((temp,temperature_sensor,'Temperatursensor'),(humidity,humidity_sensor,'Luftfeuchtesensor')):
                if sensor and not (sensor_label=='Luftfeuchtesensor' and sensor=='thermostat') and not (predicate(sensor,by_id.get(sensor)) or (re.fullmatch(r'sensor\.[a-z0-9_]+', sensor) and sensor == (old.get('temperature_sensor') or legacy_temp if sensor_label=='Temperatursensor' else old.get('humidity_sensor')))):
                    raise ValueError('Unbekannter '+sensor_label)
            docks=(list(dict.fromkeys(normalize_uid(x.strip()) for x in v('room_docks').splitlines() if x.strip())) if 'room_docks' in form else list(old.get('docks',[])))
            if any(u in r.get('docks',[]) for k,r in registry.items() if k!=rid for u in docks): raise ValueError('NFC-Tag bereits zugeordnet')
            navigation_mode = v('room_navigation_mode', old.get('navigation_mode','categories'))
            ordered_cats = (list(old['categories']) if navigation_mode == 'tiles'
                            else [c for _,_,c in sorted(cats)])
            if navigation_mode not in ('categories', 'tiles'):
                raise ValueError('Ungültige Hauptnavigation')
            # A direct tile can point to any *known* HA entity of the chosen
            # class, not only devices preselected in classic categories.
            # Previously saved entries remain usable if HA cache is temporarily empty.
            allowed_items = {(kind, eid) for eid in known for kind in KINDS if valid_entity(kind, eid)}
            allowed_items.update((kind, eid) for kind,eid in previous_tiles if valid_entity(kind, eid))
            # Old direct tiles also carried their colours through classic lights.
            legacy_light = next((c for c in old['categories'] if c['kind']=='light'), {})
            legacy_colors = legacy_light.get('colors') or {}
            old_tiles = { (item.get('kind'), item.get('entity')):item for item in old.get('navigation_items', ()) if isinstance(item,dict)}
            requested_items = form.get('navigation_item', [])
            if not isinstance(requested_items, list):
                raise ValueError('Ungültige Kachelliste')
            chosen_items = []
            for raw in requested_items:
                if not isinstance(raw, str) or len(raw) > 110 or '|' not in raw:
                    raise ValueError('Ungültige Kachel')
                kind, eid = raw.split('|', 1)
                pair = (kind, eid)
                if pair not in allowed_items or pair in chosen_items:
                    raise ValueError('Kachel doppelt oder Gerät nicht freigegeben')
                chosen_items.append(pair)
            if len(chosen_items) > MAX_NAV_ITEMS:
                raise ValueError('Höchstens %d Kacheln' % MAX_NAV_ITEMS)
            # Do not discard an old custom arrangement merely by switching back
            # to the classic layout. However, dropped HA entities may not survive.
            if not requested_items and navigation_mode != 'tiles':
                chosen_items = [(a['kind'], a['entity']) for a in old.get('navigation_items', ())
                                if isinstance(a, dict) and (a.get('kind'), a.get('entity')) in allowed_items][:MAX_NAV_ITEMS]
            if navigation_mode == 'tiles' and not chosen_items:
                raise ValueError('Mindestens eine Kachel für die Hauptnavigation auswählen')
            requested_colors = form.get('navigation_color', [])
            if requested_colors and (not isinstance(requested_colors, list) or len(requested_colors) != len(requested_items)):
                raise ValueError('Ungültige Kachelfarben')
            tile_defs=[]
            for i,(kind,eid) in enumerate(chosen_items):
                tile={'kind':kind,'entity':eid}
                if kind=='light':
                    old_color=old_tiles.get((kind,eid),{}).get('color') or legacy_colors.get(eid)
                    default=old_color if old_color in LIGHT_COLOR_VALUES else LIGHT_COLORS[i % len(LIGHT_COLORS)][0]
                    # When the classic layout is posted, retain previously chosen colours.
                    provided=requested_colors[i] if requested_colors and i<len(requested_colors) else default
                    if provided not in LIGHT_COLOR_VALUES: raise ValueError('Ungültige Kachelfarbe')
                    tile['color']=provided
                tile_defs.append(tile)
            registry[rid]={**old,'name':name,'area':area,'categories':ordered_cats,'docks':docks,
                           'temperature_sensor':temp,'humidity_sensor':humidity,
                           'navigation_mode':navigation_mode,'navigation_items':tile_defs}
            if v('room_assignment_present')=='1':
                allowed=list(target.get('room_access',[]))
                if v('room_assigned')=='1' and rid not in allowed: allowed.append(rid)
                elif v('room_assigned')!='1': allowed=[r for r in allowed if r!=rid]
                target['room_access']=allowed
        elif action=='remove':
            if rid not in registry: raise ValueError('Unbekannter Raum')
            from curnt.services import room_ambient
            room_ambient.unlink(Path(path).parent,rid)
            del registry[rid]
            reminders=doc.get('room_reminders')
            if isinstance(reminders,dict):
                for owner,rooms_for_owner in list(reminders.items()):
                    if isinstance(rooms_for_owner,dict):
                        rooms_for_owner.pop(rid,None)
                        if not rooms_for_owner:reminders.pop(owner,None)
                if not reminders:doc.pop('room_reminders',None)
            for field in ('room_music_targets','room_music_priority','presto_timer_room_targets','room_speaker_ids','av_activities','av_ir_commands'):
                if isinstance(doc.get(field),dict):doc[field].pop(rid,None)
            # Clean up global NFC references to a deleted room, not just
            # historical per-device maps. This is the single source of truth.
            if isinstance(doc.get('nfc_room_assignments'),dict):
                removed_uids={uid for uid,room in doc['nfc_room_assignments'].items() if room==rid}
                doc['nfc_room_assignments']={uid:room for uid,room in doc['nfc_room_assignments'].items() if room!=rid}
                if isinstance(doc.get('nfc_tag_music_targets'),dict):
                    for uid in removed_uids: doc['nfc_tag_music_targets'].pop(uid,None)
            if isinstance(doc.get('nfc_room_music_targets'),dict):
                doc['nfc_room_music_targets'].pop(rid,None)
            for item in [doc]+list(doc.get('badgeware',{}).values()):
                if 'room_access' in item: item['room_access']=[r for r in item['room_access'] if r!=rid]
                if 'room_order' in item: item['room_order']=[r for r in item['room_order'] if r!=rid]
                if isinstance(item.get('room_control_overrides'),dict): item['room_control_overrides'].pop(rid,None)
                if 'room_tag_assignments' in item: item['room_tag_assignments']={k:v for k,v in item['room_tag_assignments'].items() if v!=rid}
        else: raise ValueError('Ungültige Einstellung')
        if key is None and action=='save' and v('room_speaker_present')=='1':
            from curnt.services.unified_audio import update_room_mapping
            update_room_mapping(doc,path,rid,v('room_speaker_id'),ha_states=ha_states)
        atomic_write_json(path,doc,mode=0o600)

def authenticate(path,header):
    doc=badgeware.load(path)
    for key,item in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''),'Bearer '+item['token']):
            target=doc if key=='legacy' else item
            if target.get('room_enabled') is not True: break
            allowed=allowed_room_ids(doc,key)
            registry=rooms(doc)
            ordered=ordered_room_ids(registry,target.get('room_order',[]))
            return {rid:effective_room(registry[rid],target,rid) for rid in ordered if rid in allowed},badgeware.display_brightness(doc,key)
    raise PermissionError('disabled')

class HA:
    def __init__(self,private):
        cfg=private.get('home_assistant') or {}
        if not home_assistant_enabled(private) or not cfg.get('url') or not cfg.get('token'): raise ValueError('HA unavailable')
        self.url=cfg['url'].rstrip('/'); self.token=cfg['token']; self.opener=build_opener(ProxyHandler({}),NoRedirect())
    def request(self,path,data=None):
        req=Request(self.url+path,data=None if data is None else json.dumps(data).encode(),headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        with self.opener.open(req,timeout=5) as r:
            raw=r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024: raise ValueError('HA response too large')
        return json.loads(raw)
    def states(self):
        # Explicit discovery only (e.g. search for compatible audio outputs).
        return {s['entity_id']:s for s in self.request('/api/states')}
    def state(self,eid): return self.request('/api/states/'+entity_id(eid))
    def service(self,domain,service,data): return self.request('/api/services/'+domain+'/'+service,data)

def num(x): return isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x)

def model(eid,s):
    s=s or {}; a=s.get('attributes') or {}; status=s.get('state','unavailable'); domain=eid.split('.')[0]
    try: features=int(a.get('supported_features',0))
    except (TypeError,ValueError): features=0
    out={'id':eid,'name':str(a.get('friendly_name') or eid),'state':status,'available':status not in ('unknown','unavailable'),'value':None,'min':0,'max':100,'step':5,'mode':'toggle','toggle':domain in ('light','fan','switch','humidifier')}
    if domain=='climate':
        out.update(mode='value' if features&1 and all(num(a.get(k)) for k in ('temperature','min_temp','max_temp')) else 'readonly', value=a.get('temperature'),min=a.get('min_temp'),max=a.get('max_temp'),step=a.get('target_temp_step') or 0.5,current=a.get('current_temperature'),current_unit=a.get('temperature_unit','°C'),current_humidity=thermostat_humidity(s),unit=a.get('temperature_unit','°'),toggle=False)
    elif domain=='light':
        modes=a.get('supported_color_modes') or []
        if any(m not in ('onoff','unknown') for m in modes): out.update(mode='value',value=round((a.get('brightness') or 0)*100/255) if status=='on' else 0,step=5)
    elif domain=='cover':
        out.update(mode='value' if features&4 and num(a.get('current_position')) else 'cover',value=a.get('current_position'),step=10,open=bool(features&1),close=bool(features&2),stop=bool(features&8),toggle=False)
    elif domain=='fan' and features&1 and num(a.get('percentage')): out.update(mode='value',value=a['percentage'],step=a.get('percentage_step') or 5)
    elif domain=='humidifier' and all(num(a.get(k)) for k in ('humidity','min_humidity','max_humidity')): out.update(mode='value',value=a['humidity'],min=a['min_humidity'],max=a['max_humidity'],step=1,current=a.get('current_humidity'))
    elif domain in ('scene','script'): out.update(mode='activate',toggle=False)
    if out['mode']=='value' and (not all(num(out.get(k)) for k in ('min','max','step','value')) or out['step']<=0 or out['min']>out['max']): out['mode']='readonly'
    return out

class RoomUnavailable(ValueError): pass
class RoomCommandUnconfirmed(RuntimeError): pass


def command(ha,kind,eid,action,value,expected=None):
    if not valid_entity(kind,eid): raise ValueError('Invalid entity')
    s=read_one(ha.state,eid); m=model(eid,s); d=eid.split('.')[0]; data={'entity_id':eid}
    if not m['available']: raise RoomUnavailable('Unavailable')
    if expected is not None and (m['state']!=expected.get('expected_state') or m['value']!=expected.get('expected_value')): raise ValueError('State changed')
    if action=='set' and m['mode']=='value':
        if not num(value) or not m['min']<=value<=m['max']: raise ValueError('Out of range')
        if d=='climate': service='set_temperature'; data['temperature']=value
        elif d=='light': service='turn_off' if value==0 else 'turn_on'; data.update({'brightness_pct':round(value)} if value else {})
        elif d=='cover': service='set_cover_position'; data['position']=round(value)
        elif d=='fan': service='turn_off' if value==0 else 'set_percentage'; data.update({'percentage':round(value)} if value else {})
        elif d=='humidifier': service='set_humidity'; data['humidity']=round(value)
        else: raise ValueError('Invalid action')
    elif action in ('on','off') and m['toggle']: service='turn_'+action
    elif action in ('open','close','stop') and d=='cover' and m.get(action): service=action+'_cover'
    elif action=='activate' and m['mode']=='activate': service='turn_on'
    else: raise ValueError('Unsupported action')
    try:ha.service(d,service,data)
    except Exception as exc:raise RoomCommandUnconfirmed('Service response unavailable') from exc

def allowed_room_entity(room, kind, eid):
    if not valid_entity(kind,eid): return False
    direct=navigation_items(room)
    return ((kind,eid) in direct if direct is not None else
            any(cat['kind']==kind and eid in cat['entities'] for cat in room['categories']))


def command_confirmed(device, action, value):
    if not device or not device.get('available'): return False
    state=device.get('state');actual=device.get('value')
    if action in ('on','off'): return state==action
    if action=='set':
        if device['id'].startswith(('light.','fan.')) and value==0: return state=='off'
        if device['id'].startswith(('light.','fan.')) and state!='on': return False
        return num(actual) and num(value) and abs(actual-value)<=0.01
    if action=='open': return state in ('open','opening')
    if action=='close': return state in ('closed','closing')
    if action=='stop': return state in ('open','closed')
    return False


def handle(handler,path,method,private):
    try:
        from curnt.services.tufty_app_status import check
        if method=='GET' and urlsplit(handler.path).path.endswith('/rooms') and check(Path(path),handler.headers.get('Authorization'),'room'):
            return handler.send_json({'error':'app_not_configured'},409)
        registry,brightness=authenticate(path,handler.headers.get('Authorization'))
        u=urlsplit(handler.path); endpoint=u.path.rsplit('/',1)[-1]; q=parse_qs(u.query); data={}
        if method=='POST':
            n=int(handler.headers.get('Content-Length','0'))
            if not 0<n<=4096: raise ValueError('Invalid body')
            raw=handler.rfile.read(n)
            if len(raw)!=n: raise ValueError('Incomplete body')
            data=json.loads(raw)
            if not isinstance(data,dict): raise ValueError('Invalid body')
        if endpoint=='rooms' and method=='GET':
            doc=badgeware.load(path)
            device_key,item=next(((k,x) for k,x in badgeware.entries(doc).items() if hmac.compare_digest('Bearer '+x['token'],handler.headers.get('Authorization') or '')),('legacy',None))
            idle=(item or {}).get('room_idle_seconds',180)
            if idle not in (0,60,120,180,300,600,900): idle=180
            return handler.send_json({'rooms':[{'id':k,'name':r['name']} for k,r in registry.items()],'brightness':brightness,
                                      **badgeware.display_ambient_settings(doc, device_key),
                                      **badgeware.caselight_settings(doc, device_key),
                                      **badgeware.nfc_settings(doc, device_key),
                                      **({'fixed_room': next(iter(registry),'')} if badgeware.hardware_type(item or {}) in ('presto','android') else {}),
                                      'idle_seconds':idle,'keep_awake_charging':(item or {}).get('room_keep_awake_charging',True),
                                      'passive_docks':(item or {}).get('room_passive_docks',False) is True})
        if endpoint=='dock' and method=='POST':
            uid=normalize_uid(data.get('uid',''))
            from curnt.services.nfc_tags import observe, room_assignments
            doc=badgeware.load(path)
            if data.get('retained') is True:
                from curnt.services.nfc_tags import key_from_auth, known
                device_key=key_from_auth(doc,handler.headers.get('Authorization'))
                if device_key is None or not badgeware.nfc_settings(doc,device_key)['nfc_retention_minutes'] or uid not in known(doc):
                    return handler.send_json({'room':None})
            else:
                device_key,_=observe(path,handler.headers.get('Authorization'),uid)
                doc=badgeware.load(path)
            mapping=room_assignments(doc,device_key,allowed=set(registry))
            return handler.send_json({'room':mapping.get(uid)})
        rid=data.get('room') if method=='POST' else (q.get('room') or [''])[0]
        room=registry.get(rid)
        if room is None: raise ValueError('Unknown room')
        from curnt.services import room_ambient
        ambient_private=Path(path).parent
        ambient_allowed=room_ambient.permitted(path,handler.headers.get('Authorization'),rid)
        ambient=room_ambient.device(ambient_private,rid) if ambient_allowed else None
        requested_entity=data.get('entity') if method=='POST' else (q.get('entity') or [''])[0]
        if requested_entity==room_ambient.ENTITY and endpoint in ('entity','command'):
            kind=data.get('kind') if method=='POST' else (q.get('kind') or [''])[0]
            if not ambient or kind!='switch': raise ValueError('Not allowed')
            if endpoint=='entity' and method=='GET':
                return handler.send_json({'room':rid,'entity':requested_entity,'device':ambient})
            if endpoint=='command' and method=='POST':
                if rid not in authenticate(path,handler.headers.get('Authorization'))[0] or not room_ambient.permitted(path,handler.headers.get('Authorization'),rid):
                    raise ValueError('Configuration changed')
                try:
                    updated=room_ambient.set_enabled(ambient_private,rid,data.get('action'),data.get('expected_state'),data.get('value'))
                except ValueError:
                    return handler.send_json({'error':'room_command_unconfirmed','diagnostic':{'de':'Hue-Einrichtung oder Lichtzuordnung prüfen','en':'Check Hue setup or light assignment'}},409)
                return handler.send_json({'ok':True,'room':rid,'entity':requested_entity,'device':updated,'confirmed':bool(updated),'scoped_reads':True})
            raise ValueError('Invalid endpoint')
        if endpoint=='state' and method=='GET' and not room['categories'] and not navigation_items(room) and not room.get('temperature_sensor') and not room.get('humidity_sensor'):
            from curnt.services import home_health as health
            snap=health.fresh_snapshot(Path(path).parent,private)
            return handler.send_json({'name':room['name'],'categories':room_ambient.category(ambient),'room_status':room_readings(room,{}),'diagnostics':health.room_alerts(snap,room,[])})
        from curnt.services import home_health as health
        snapshot=health.fresh_snapshot(Path(path).parent,private)
        def model_with_health(eid,row):return health.annotate(snapshot,model(eid,row))
        def diagnostic_failure(code,de,en,http,entity=None):
            hint=health.diagnostics_for(snapshot,entity) if entity else {}
            if hint.get('de')=='Batterie schwach':hint={}
            if not hint and code=='room_device_unavailable' and entity in snapshot.get('optional_power_entities',[]):
                hint=health.optional_power_hint()
            if snapshot.get('ha')=='offline':
                hint={'de':'Home Assistant nicht erreichbar','en':'Home Assistant unavailable'}
            return handler.send_json({'error':code,'diagnostic':hint or {'de':de,'en':en}},http)
        try:ha=HA(private)
        except ValueError:
            if endpoint=='state' and method=='GET' and ambient: ha=None
            else: return diagnostic_failure('ha_unavailable','Home Assistant nicht verfügbar','Home Assistant unavailable',503)
        if endpoint=='state' and method=='GET':
            try:states=read_many(ha.state, room_entity_ids(room))
            except Exception:
                if not ambient: return diagnostic_failure('ha_unavailable','Raumstatus nicht abrufbar','Room status unavailable',503)
                states={}
            direct=navigation_items(room)
            if direct is not None:
                # Fetch models only for the visible cards, never all historic
                # classic-category entities during a direct-navigation request.
                tile_data={(x['kind'],x['entity']):x for x in room.get('navigation_items', ())
                           if isinstance(x,dict) and 'kind' in x and 'entity' in x}
                old_light=next((c for c in room['categories'] if c['kind']=='light'), {})
                result=[]
                for kind,eid in direct:
                    device=model_with_health(eid,states.get(eid))
                    if kind=='light':
                        explicit=tile_data.get((kind,eid),{}).get('color')
                        device['ui_color']=explicit if explicit in LIGHT_COLOR_VALUES else light_color(old_light,eid)
                    result.append({'kind':kind,'main':eid,'devices':[device],'slot_id':eid})
            else:
                result=[]
                for cat in room['categories']:
                    devices=[model_with_health(e,states.get(e)) for e in cat['entities']]
                    if cat['kind']=='light':
                        for j,d in enumerate(devices):
                            d['ui_color']=light_color(cat,d['id'],j)
                    result.append({'kind':cat['kind'],'main':cat['main'],'devices':devices})
            return handler.send_json({'name':room['name'],'categories':result+room_ambient.category(ambient),
                                      'navigation_mode':'tiles' if direct is not None else 'categories',
                                      'room_status':room_readings(room,states),'diagnostics':health.room_alerts(snapshot,room,room_entity_ids(room)),'scoped_reads':True})
        if endpoint=='entity' and method=='GET':
            kind=(q.get('kind') or [''])[0];eid=(q.get('entity') or [''])[0]
            if not allowed_room_entity(room,kind,eid): raise ValueError('Not allowed')
            row=read_one(ha.state,eid)
            return handler.send_json({'room':rid,'entity':eid,'device':model_with_health(eid,row)})
        if endpoint=='command' and method=='POST':
            kind=data.get('kind'); eid=data.get('entity')
            if not allowed_room_entity(room,kind,eid): raise ValueError('Not allowed')
            # Re-read authorization just before forwarding a single explicit command.
            if authenticate(path,handler.headers.get('Authorization'))[0].get(rid)!=room: raise ValueError('Configuration changed')
            try:command(ha,kind,eid,data.get('action'),data.get('value'),data)
            except RoomUnavailable:
                return diagnostic_failure('room_device_unavailable','Gerät nicht verfügbar. Verbindung prüfen.','Device unavailable. Check connection.',503,eid)
            except (ValueError,KeyError,TypeError):raise
            except Exception:
                # A transport/service error is not proof that the action did not execute.
                return diagnostic_failure('room_command_unconfirmed','Änderung nicht bestätigt. Verbindung prüfen.','Change unconfirmed. Check connection.',503,eid)
            # The write already succeeded. Read only its target, never retry
            # the write or misrepresent an unavailable confirmation as failure.
            result={'ok':True,'room':rid,'entity':eid,'scoped_reads':True,'confirmed':False}
            try:
                confirmed=read_one(ha.state,eid)
                if confirmed is not None:
                    result['device']=model_with_health(eid,confirmed)
                    result['confirmed']=command_confirmed(result['device'],data.get('action'),data.get('value'))
            except Exception:
                pass
            return handler.send_json(result)
        raise ValueError('Invalid endpoint')
    except PermissionError: handler.send_json({'error':'unauthorized_or_disabled'},403)
    except (ValueError,KeyError,TypeError): handler.send_json({'error':'rejected'},400)
    except Exception: handler.send_json({'error':'unavailable'},503)
