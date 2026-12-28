"""Master-owned Badgeware registry, independent of CURNT node membership."""
import json
import secrets
import uuid
import fcntl
from contextlib import contextmanager
from pathlib import Path
from curnt.atomic_io import atomic_write_json
from curnt.services.spotify_direct import authorized_client_id

HARDWARE_TYPES = ("tufty", "presto", "android")

def hardware_type(item):
    value = item.get("hardware", "tufty") if isinstance(item, dict) else "tufty"
    return "android" if value == "web" else value if value in HARDWARE_TYPES else "tufty"

def load(path):
    try:
        doc = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict) or not isinstance(doc.get('badgeware', {}), dict):
        raise ValueError('Invalid Badgeware configuration')
    return doc


@contextmanager
def locked(path):
    path = Path(path)
    with open(path.with_suffix('.lock'), 'a', encoding='utf-8') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield load(path)


def entries(doc):
    result = {}
    if isinstance(doc.get('token'), str) and len(doc['token']) >= 32:
        result['legacy'] = {'name': 'Tufty (bestehend)', 'token': doc['token'], 'provider': doc.get('provider', 'home_assistant'), 'application': 'curnt_music', 'hardware': 'tufty', 'spotify_profile': doc.get('spotify_profile','default'), 'display_name': doc.get('display_name','')}
    devices = doc.get('badgeware', {})
    if not isinstance(devices, dict):
        return result
    for key, item in devices.items():
        if key != 'legacy' and isinstance(item, dict) and isinstance(item.get('name'), str) and isinstance(item.get('token'), str) and len(item['token']) >= 32:
            entry = dict(item)
            entry['hardware'] = hardware_type(item)  # shared Android-compatible service contract
            if item.get('web_remote') is True or item.get('hardware') == 'web':
                entry.update(device_class='web', web_remote=True)
            result[key] = entry
    return result


def add(path, name, *, application=None, hardware="tufty"):
    web_remote = hardware == "web"
    hardware = "web" if web_remote else hardware_type({"hardware": hardware})
    path = Path(path)
    name = name.strip()
    if not 1 <= len(name) <= 64 or any(ord(c) < 32 for c in name):
        raise ValueError('Gerätename muss 1–64 Zeichen enthalten.')
    if application not in (None, 'curnt_music'):
        raise ValueError('Unbekannte Anwendung.')
    if application and not authorized_client_id(path.parent / 'spotify_direct_tokens.json'):
        raise ValueError('Spotify zuerst unter Integrationen autorisieren.')
    with locked(path) as doc:
        if any(entry['name'].casefold() == name.casefold() for entry in entries(doc).values()):
            raise ValueError('Gerätename bereits vorhanden.')
        key = uuid.uuid4().hex
        doc.setdefault('badgeware', {})[key] = {'name': name, 'application': application or '', 'provider': 'spotify_direct', 'token': secrets.token_urlsafe(32), 'hardware': hardware}
        from curnt.services import spotify_profiles as profiles
        authorized=[slot for slot in profiles.SLOTS if profiles.configured(slot,path.parent)]
        if len(authorized)==1:doc['badgeware'][key]['spotify_profile']=authorized[0]
        if web_remote:
            doc['badgeware'][key].update(web_remote=True, device_class="web", nfc_reader_enabled=False)
        atomic_write_json(path, doc, mode=0o600)
    return key


def remove(path, key):
    path = Path(path)
    with locked(path) as doc:
        if key not in entries(doc):
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        if key == 'legacy':
            doc.pop('token', None)
        else:
            del doc['badgeware'][key]
        reminders = doc.get('room_reminders')
        if isinstance(reminders,dict):
            reminders.pop(key,None)
            if not reminders:doc.pop('room_reminders',None)
        atomic_write_json(path, doc, mode=0o600)


def configure_application(path, key, *, insert=None, remove=None, docks=None):
    """Activate Music Remote and store only this device's app settings."""
    from curnt.services.tufty_dock import normalize_uid
    path = Path(path)
    assigning = insert is None and remove is None and docks is None
    if not assigning and (insert not in ('transfer', 'remember', 'none') or remove not in ('continue', 'pause')):
        raise ValueError('Ungültige Dock-Einstellung.')
    if not assigning and (not isinstance(docks, dict) or len(docks) > 100):
        raise ValueError('Ungültige Dock-Zuordnung.')
    normalized = {}
    for uid, target in (docks or {}).items():
        uid = normalize_uid(uid)
        if uid in normalized or not isinstance(target, str) or not target.strip() or len(target) > 256:
            raise ValueError('Ungültige Dock-Zuordnung.')
        normalized[uid] = target.strip()
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        if item.get('provider') == 'spotify_direct' and not item.get('application') and not authorized_client_id(path.parent / 'spotify_direct_tokens.json'):
            raise ValueError('Spotify zuerst unter Integrationen autorisieren.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        target['application'] = 'curnt_music'
        if not assigning:
            target.update(dock_insert_action=insert, dock_remove_action=remove, docks=normalized)
        atomic_write_json(path, doc, mode=0o600)


def configure_visuals(path,key,brightness,enabled,led_brightness,auto_enabled=False,min_percent=10,max_percent=100,nfc_reader_enabled=None, deep_sleep_minutes=None, presto_idle_seconds=None, presto_theme=None, tufty_theme=None):
    """Validate both controls before saving their single shared form."""
    if (type(brightness) is not int or not 5<=brightness<=100 or type(enabled) is not bool
            or type(led_brightness) is not int or not 0<=led_brightness<=100
            or type(auto_enabled) is not bool or type(min_percent) is not int or type(max_percent) is not int
            or not 5 <= min_percent <= max_percent <= 100
            or (nfc_reader_enabled is not None and type(nfc_reader_enabled) is not bool)):
        raise ValueError('Ungültige Display- oder LED-Einstellung.')
    if deep_sleep_minutes is not None and (type(deep_sleep_minutes) is not int or not 0 <= deep_sleep_minutes <= 1440):
        raise ValueError('Ungültige Tiefschlafzeit.')
    if presto_idle_seconds is not None and (type(presto_idle_seconds) is not int or presto_idle_seconds not in (0,60,120,180,300,600,900,1800)):
        raise ValueError('Ungültiger Displaytimer')
    if presto_theme is not None:
        from curnt.services.theme_extensions import load as load_theme
        extension=load_theme(Path(path).parent)
        from curnt.services.theme_extensions import presto_spec, canonical_theme
        presto_theme=canonical_theme(presto_theme)
        if presto_theme!='standard' and not presto_spec(presto_theme,extension):raise ValueError('Ungültiges Design.')
    if tufty_theme is not None:
        from curnt.services.theme_extensions import load as load_theme
        extension=load_theme(Path(path).parent)
        from curnt.services.theme_extensions import tufty_spec, canonical_theme
        tufty_theme=canonical_theme(tufty_theme)
        if tufty_theme!='standard' and not tufty_spec(tufty_theme,extension):raise ValueError('Ungültiges Design.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None: raise ValueError('Badgeware-Gerät nicht gefunden.')
        if tufty_theme is not None and hardware_type(item) != 'tufty':raise ValueError('Tufty required')
        if presto_idle_seconds is not None and hardware_type(item) != 'presto': raise ValueError('Presto required')
        if presto_theme is not None and hardware_type(item) != 'presto': raise ValueError('Presto required')
        target=doc if key=='legacy' else doc['badgeware'][key]
        if presto_idle_seconds is not None: target['presto_idle_seconds'] = presto_idle_seconds
        if presto_theme is not None: target['presto_theme'] = presto_theme
        if tufty_theme is not None: target['tufty_theme'] = tufty_theme
        if deep_sleep_minutes is not None:
            target['deep_sleep_minutes'] = deep_sleep_minutes
        target.update(display_brightness=brightness,caselights_enabled=enabled,caselights_brightness=led_brightness,
                      display_auto_brightness=auto_enabled,display_brightness_min=min_percent,display_brightness_max=max_percent)
        if nfc_reader_enabled is not None:
            target['nfc_reader_enabled'] = nfc_reader_enabled
        atomic_write_json(path,doc,mode=0o600)


def configure_lights(path, key, enabled, brightness):
    if type(enabled) is not bool or type(brightness) is not int or not 0 <= brightness <= 100:
        raise ValueError('Ungültige LED-Einstellung.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        target.update(caselights_enabled=enabled, caselights_brightness=brightness)
        atomic_write_json(path, doc, mode=0o600)


# Shared UI/API default and validation for the per-device LCD setting.
DISPLAY_BRIGHTNESS_DEFAULT = 50

def display_brightness(doc, key):
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    value = target.get('display_brightness', DISPLAY_BRIGHTNESS_DEFAULT)
    return value if type(value) is int and 5 <= value <= 100 else DISPLAY_BRIGHTNESS_DEFAULT

def caselight_settings(doc, key):
    """Per-device LED permission and configured normal brightness."""
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    raw = target.get('caselights_brightness', 12)
    value = raw if type(raw) is int and 0 <= raw <= 100 else 12
    return {'caselights_enabled': target.get('caselights_enabled') is True,
            'caselights_brightness': value / 100.0}


def nfc_settings(doc, key):
    from curnt.services.nfc_tags import retention_minutes
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    return {'nfc_retention_minutes': retention_minutes(doc) if target.get('nfc_reader_enabled') is True else 0}


def deep_sleep_minutes(doc, key):
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    value = target.get('deep_sleep_minutes', 0)
    return value if type(value) is int and 0 <= value <= 1440 else 0


def display_ambient_settings(doc, key):
    """Tufty-local light-sensor controls; never use the master as the sensor."""
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    minimum = target.get('display_brightness_min', 10)
    maximum = target.get('display_brightness_max', 100)
    if (type(minimum) is not int or type(maximum) is not int
            or not 5 <= minimum <= maximum <= 100):
        minimum, maximum = 10, 100
    return {'display_auto_brightness': target.get('display_auto_brightness') is True,
            'display_brightness_min': minimum, 'display_brightness_max': maximum}

def presto_theme(doc, key, extension=None):
    item=entries(doc).get(key,{})
    from curnt.services.theme_extensions import presto_spec
    spec=presto_spec(item.get('presto_theme','standard'),extension)
    return spec['id'] if hardware_type(item)=='presto' and spec else 'standard'


def tufty_theme(doc,key,extension=None):
    item=entries(doc).get(key,{})
    from curnt.services.theme_extensions import tufty_spec
    spec=tufty_spec(item.get('tufty_theme','standard'),extension)
    return spec['id'] if spec and hardware_type(item)=='tufty' else 'standard'


DISPLAY_MODES = ("cover", "text", "full_cover")
PRESTO_DISPLAY_MODES = DISPLAY_MODES + ("contour_large",)

def supported_display_modes(item):
    return PRESTO_DISPLAY_MODES if hardware_type(item)=="presto" else DISPLAY_MODES

def display_mode(doc, key):
    target = doc if key == "legacy" else doc.get("badgeware", {}).get(key, {})
    default = "full_cover" if key != "legacy" and hardware_type(target) == "presto" else "cover"
    value = target.get("display_mode", default)
    return value if value in supported_display_modes(target) else default

def configure_display(path, key, brightness, mode=None):
    if mode is not None and mode not in PRESTO_DISPLAY_MODES:
        raise ValueError("Ungültiger Displaymodus.")
    if type(brightness) is not int or not 5 <= brightness <= 100:
        raise ValueError('Ungültige Displayhelligkeit.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        if mode is not None and mode not in supported_display_modes(item):raise ValueError('Ungültiger Displaymodus.')
        if mode is not None and item.get('application') != 'curnt_music':
            raise ValueError('Badgeware-Anwendung nicht eingerichtet.')
        target['display_brightness'] = brightness
        if mode is not None:
            target['display_mode'] = mode
        atomic_write_json(path, doc, mode=0o600)


def configure_display_mode(path, key, mode):
    if mode not in PRESTO_DISPLAY_MODES:
        raise ValueError('Ungültiger Displaymodus.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None or item.get('application') != 'curnt_music':
            raise ValueError('Badgeware-Anwendung nicht eingerichtet.')
        if mode not in supported_display_modes(item):raise ValueError('Ungültiger Displaymodus.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        target['display_mode'] = mode
        atomic_write_json(path, doc, mode=0o600)


def media_categories(doc, key):
    from curnt.services.tufty_library import CATEGORIES
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    configured = target.get('media_categories', media_defaults(doc,key).get('media_categories', []))
    if not isinstance(configured, list):
        configured = []
    return [x for x in CATEGORIES if x == 'playlists' or x in configured]


def media_sort(doc, key):
    from curnt.services.tufty_library import CATEGORIES, SORT_MODES
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    values = target.get('media_sort', media_defaults(doc,key).get('media_sort', {}))
    if not isinstance(values, dict): values = {}
    provider=entries(doc).get(key,{}).get('provider','spotify_direct')
    return {x: values[x] if values.get(x) in SORT_MODES and not (values.get(x)=='recent' and (provider=='music_assistant' or provider=='home_assistant' and x!='tracks')) else 'spotify' for x in CATEGORIES}


def podcast_mode(doc, key):
    from curnt.services.tufty_library import PODCAST_MODES
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    mode = target.get('podcast_mode', media_defaults(doc,key).get('podcast_mode'))
    if entries(doc).get(key,{}).get('provider','spotify_direct')!='spotify_direct' and mode=='latest':mode='episodes'
    return mode if mode in PODCAST_MODES else 'episodes'


def configure_media(path, key, categories, *, sorting=None, podcast=None):
    from curnt.services.tufty_library import CATEGORIES, SORT_MODES, PODCAST_MODES
    if sorting is not None and (not isinstance(sorting,dict) or any(x not in CATEGORIES or v not in SORT_MODES for x,v in sorting.items())):
        raise ValueError('Ungültige Mediensortierung.')
    if podcast is not None and podcast not in PODCAST_MODES:
        raise ValueError('Ungültige Podcast-Auswahl.')
    if not isinstance(categories, list) or any(x not in CATEGORIES for x in categories):
        raise ValueError('Ungültige Medienkategorie.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None or item.get('application') != 'curnt_music':
            raise ValueError('Spotify-Anwendung nicht eingerichtet.')
        if item.get('provider','home_assistant') == 'home_assistant':
            if podcast == 'latest' or any(v=='recent' and x!='tracks' for x,v in (sorting or {}).items()):
                raise ValueError('Diese Option wird für Home Assistant nicht unterstützt.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        previous_sorts=media_sort(doc,key)
        target['media_categories'] = [x for x in CATEGORIES if x == 'playlists' or x in categories]
        if sorting is not None:
            target['media_sort'] = {**previous_sorts, **sorting}
        if podcast is not None:
            target['podcast_mode'] = podcast
        atomic_write_json(path, doc, mode=0o600)




def fixed_room(doc, key):
    target = doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})
    value = target.get('fixed_room', '')
    return value.strip() if isinstance(value, str) else ''


def resolved_fixed_room(doc, key, *, device_entries=None):
    registry = doc.get('room_control_rooms', {})
    value = fixed_room(doc, key)
    if value in registry: return value
    matches = [rid for rid, room in registry.items() if value and room.get('name','').casefold() == value.casefold()]
    if len(matches)==1: return matches[0]
    if not value:
        device_entries = entries(doc) if device_entries is None else device_entries
        if device_entries.get(key, {}).get('fixed_room_explicit') is True: return ''
        allowed=[rid for rid in device_entries.get(key,{}).get('room_access',[]) if rid in registry]
        if len(allowed)==1: return allowed[0]
    return ''


def presto_room_choices(doc,key):
    device_entries=entries(doc)
    item=device_entries.get(key,{})
    default=resolved_fixed_room(doc,key,device_entries=device_entries)
    mapping=item.get('presto_room_targets',{})
    if not isinstance(mapping,dict):mapping={}
    registry=doc.get('room_control_rooms',{})
    from curnt.services.room_targets import target
    return {rid:{'id':rid,'name':room.get('name',''),'music_target':target(doc,rid,item.get('provider','home_assistant'),item.get('presto_music_target','') if rid==default else mapping[rid])}
            for rid,room in registry.items() if rid==default or (rid in mapping and isinstance(mapping[rid],str))}


def presto_timer_targets(doc):
    """Explicit global room-to-chime assignments for touch selection only.

    If no explicit mapping exists yet, reuse unambiguous existing tag audio
    assignments. Never infer a speaker from Spotify or a room name. Explicit
    empty values disable a room; NFC tag behavior remains independent.
    """
    from curnt.services.nfc_tags import global_room_assignments
    from curnt.services.tufty_audio_outputs import validate_target
    configured=doc.get('presto_timer_room_targets',{})
    if not isinstance(configured,dict):configured={}
    tags=doc.get('nfc_tag_audio_targets') or {}
    if not isinstance(tags,dict):tags={}
    candidates={}
    for uid,rid in global_room_assignments(doc).items():
        target=tags.get(uid)
        if isinstance(target,str) and target:
            candidates.setdefault(rid,set()).add(target)
    result={}
    for rid in doc.get('room_control_rooms',{}):
        options=candidates.get(rid,set())
        from curnt.services.unified_audio import chime
        unified=chime(doc,rid)
        target=unified if unified is not None else configured.get(rid,next(iter(options)) if len(options)==1 else '')
        if not isinstance(target,str) or not target:continue
        try:result[rid]=validate_target(target)
        except (ValueError,TypeError,OSError):continue
    return result


def presto_timer_choices(doc,key,*,room_choices=None):
    if hardware_type(entries(doc).get(key,{})) not in ('presto','android'):return {}
    targets=presto_timer_targets(doc)
    if room_choices is None:room_choices=presto_room_choices(doc,key)
    return {rid:{'id':rid,'name':room['name']} for rid,room in room_choices.items() if rid in targets}


def configure_presto_timer_targets(path, mapping, *, partial=False):
    from curnt.services.tufty_audio_outputs import cached_outputs,validate_target
    if not isinstance(mapping,dict):raise ValueError('Invalid chime room settings')
    with locked(path) as doc:
        registry=doc.get('room_control_rooms',{})
        if (partial and (len(mapping)!=1 or not set(mapping)<=set(registry))) or (not partial and set(mapping)!=set(registry)):raise ValueError('Room list changed; reload settings')
        available={item['location'] for item in cached_outputs(Path(path).parent)}
        previous=presto_timer_targets(doc)
        for rid,value in mapping.items():
            if not isinstance(value,str) or (value and value not in available and previous.get(rid)!=value):
                raise ValueError('Unknown chime output')
            if value:validate_target(value)
        doc['presto_timer_room_targets']={**(doc.get('presto_timer_room_targets') or {}),**mapping} if partial else dict(mapping)
        atomic_write_json(path,doc,mode=0o600)


def presto_idle_seconds(doc,key):
    value=entries(doc).get(key,{}).get('presto_idle_seconds',180)
    return value if type(value) is int and value in (0,60,120,180,300,600,900,1800) else 180


def configure_presto_standby(path,key,seconds):
    if type(seconds) is not int or seconds not in (0,60,120,180,300,600,900,1800): raise ValueError('Ungültiger Displaytimer')
    with locked(path) as doc:
        if hardware_type(entries(doc).get(key))!='presto': raise ValueError('Presto required')
        doc['badgeware'][key]['presto_idle_seconds']=seconds
        atomic_write_json(path,doc,mode=0o600)


def configure_presto_room(path, key, room_id, music_target, room_targets=None):
    with locked(path) as doc:
        item = entries(doc).get(key)
        if not item or hardware_type(item) not in ('presto','android'): raise ValueError('Presto required')
        if room_id and room_id not in doc.get('room_control_rooms', {}): raise ValueError('Unbekannter Raum')
        if len(music_target)>256 or any(ord(c)<32 for c in music_target): raise ValueError('Ungültiges Musikziel')
        target=doc['badgeware'][key]
        if room_targets is not None:
            if not isinstance(room_targets,dict) or any(r not in doc.get('room_control_rooms',{}) or not isinstance(t,str) or len(t)>256 or any(ord(c)<32 for c in t) for r,t in room_targets.items()):raise ValueError('Ungültige Raumfreigabe')
            target['presto_room_targets']={r:t.strip() for r,t in room_targets.items()}
        target.update(fixed_room=room_id, presto_music_target=music_target.strip())
        atomic_write_json(path,doc,mode=0o600)


# The old per-device target fields remain a compatibility fallback, not an
# editable second source of room configuration. Room access is saved alone.
KEEP_UNRESOLVED_ROOM = '__keep_unresolved_room__'

def configure_presto_room_access(path, key, room_id, allowed_rooms):
    with locked(path) as doc:
        item = entries(doc).get(key)
        if not item or hardware_type(item) not in ('presto','android'):
            raise ValueError('Presto / Android required')
        registry = doc.get('room_control_rooms', {})
        if not isinstance(allowed_rooms, (list, tuple)) or any(not isinstance(r,str) or r not in registry for r in allowed_rooms):
            raise ValueError('Ungültige Raumfreigabe')
        old_default = resolved_fixed_room(doc,key)
        old_target = item.get('presto_music_target','')
        old_mapping = item.get('presto_room_targets',{})
        if not isinstance(old_mapping,dict): old_mapping={}
        old_mapping={r:v for r,v in old_mapping.items() if isinstance(v,str)}
        if not isinstance(old_target,str):old_target=''
        if room_id == KEEP_UNRESOLVED_ROOM:
            if old_default or not (fixed_room(doc,key) or old_target):
                raise ValueError('Keine bisherige Raumzuordnung vorhanden')
            new_room = fixed_room(doc,key)
            new_target = old_target
            explicit_default = item.get('fixed_room_explicit',False) is True
        else:
            if not isinstance(room_id,str) or (room_id and room_id not in registry):
                raise ValueError('Unbekannter Raum')
            new_room = room_id
            # Never move the previous room's speaker to another room.
            new_target = old_target if room_id and room_id == old_default else old_mapping.get(room_id,'') if room_id else ''
            explicit_default = not bool(room_id)
        mapping = {rid:old_mapping.get(rid,'') for rid in dict.fromkeys(allowed_rooms)}
        # If the previous standard room is now an additional room, retain its
        # previously effective legacy fallback even when its old mapping differs.
        if old_default in mapping and old_default != new_room:
            mapping[old_default] = old_target
        target = doc['badgeware'][key]
        target.update(fixed_room=new_room,presto_music_target=new_target,presto_room_targets=mapping)
        if explicit_default: target['fixed_room_explicit']=True
        else: target.pop('fixed_room_explicit',None)
        atomic_write_json(path,doc,mode=0o600)


def configure_fixed_room(path, key, room_name):
    room_name = room_name.strip()
    if len(room_name) > 64 or any(ord(c) < 32 for c in room_name):
        raise ValueError('Ungültiger Raumname.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        target['fixed_room'] = room_name
        atomic_write_json(path, doc, mode=0o600)

def configure_provider(path, key, provider, entity_id, private):
    """Select a source per badge; no cross-device or module mutation."""
    import re
    combined = provider == 'all'
    if combined:
        from curnt.services import music_assistant as ma
        if hardware_type(entries(load(path)).get(key,{})) != 'android':raise ValueError('Kombinierte Musikquellen benötigen Android.')
        if not ma.enabled(Path(path).parent):raise ValueError('Music Assistant zuerst unter Integrationen einrichten.')
        provider = 'spotify_direct'
    if provider not in ('spotify_direct','home_assistant','radio_browser','music_assistant','alexa'):
        raise ValueError('Ungültige Musikquelle.')
    if provider == 'home_assistant':
        ha = private.get('home_assistant') or {}
        if not ha.get('url') or not ha.get('token'):
            raise ValueError('Home Assistant zuerst am Master einrichten.')
        if not re.fullmatch(r'media_player\.[a-z0-9_]+',entity_id or ''):
            raise ValueError('Home Assistant Media-Player auswählen.')
    elif provider=='alexa':
        from curnt.services import alexa
        if hardware_type(entries(load(path)).get(key,{})) not in ('android','presto') or not alexa.enabled(Path(path).parent):raise ValueError('Alexa zuerst unter Integrationen einrichten; nur Android und Presto unterstützt.')
    elif provider=='music_assistant':
        from curnt.services import music_assistant as ma
        if not ma.enabled(Path(path).parent):raise ValueError('Music Assistant zuerst unter Integrationen einrichten.')
    elif provider=='radio_browser':
        from curnt.services import radio_browser, ard_sounds
        if not (radio_browser.configured(Path(path).parent) or ard_sounds.targets(Path(path).parent)):raise ValueError('Radio Browser oder ARD Sounds zuerst unter Integrationen einrichten.')
    elif not __import__('curnt.services.spotify_profiles',fromlist=['configured']).configured(entries(load(path)).get(key,{}).get('spotify_profile','default'),Path(path).parent):
        raise ValueError('Spotify zuerst unter Integrationen autorisieren.')
    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        target.update(provider=provider, application='curnt_music')
        if provider=='spotify_direct' and hardware_type(item)=='android':
            from curnt.services import music_assistant as ma
            if ma.enabled(Path(path).parent) or combined:target['combined_music']=combined
        elif provider!='spotify_direct':target['combined_music']=False
        if provider == 'home_assistant': target['entity_id']=entity_id
        atomic_write_json(path,doc,mode=0o600)


def configure_music_page(path, key, *, provider, entity_id, private, mode=None,
                         categories=None, sorting=None, podcast=None,
                         insert=None, remove=None, docks=None, spotify_profile=None, media_scope=None):
    """Save the combined MUSIC REMOTE form as a single validated transaction.

    Legacy single-section writers remain available for older callers.  With
    ``mode=None`` preserves display settings. Media fields are independently
    validated when provided; omitted media fields preserve stored settings.
    """
    import re
    from curnt.services.tufty_library import CATEGORIES, SORT_MODES, PODCAST_MODES
    from curnt.services.tufty_dock import normalize_uid

    path = Path(path)
    from curnt.services import spotify_profiles as profiles
    if spotify_profile is not None:profiles.slot(spotify_profile)
    combined = provider == 'all'
    if combined:
        from curnt.services import music_assistant as ma
        if hardware_type(entries(load(path)).get(key,{})) != 'android':raise ValueError('Kombinierte Musikquellen benötigen Android.')
        if not ma.enabled(Path(path).parent):raise ValueError('Music Assistant zuerst unter Integrationen einrichten.')
        provider = 'spotify_direct'
    if provider not in ('spotify_direct', 'home_assistant','radio_browser','music_assistant','alexa'):
        raise ValueError('Ungültige Musikquelle.')
    if provider == 'home_assistant':
        ha = private.get('home_assistant') or {}
        if not ha.get('url') or not ha.get('token'):
            raise ValueError('Home Assistant zuerst am Master einrichten.')
        if not re.fullmatch(r'media_player\.[a-z0-9_]+', entity_id or ''):
            raise ValueError('Home Assistant Media-Player auswählen.')
    elif provider=='alexa':
        from curnt.services import alexa
        if hardware_type(entries(load(path)).get(key,{})) not in ('android','presto') or not alexa.enabled(Path(path).parent):raise ValueError('Alexa zuerst unter Integrationen einrichten; nur Android und Presto unterstützt.')
    elif provider=='music_assistant':
        from curnt.services import music_assistant as ma
        if not ma.enabled(Path(path).parent):raise ValueError('Music Assistant zuerst unter Integrationen einrichten.')
    elif provider=='radio_browser':
        from curnt.services import radio_browser, ard_sounds
        if not (radio_browser.configured(path.parent) or ard_sounds.targets(path.parent)):raise ValueError('Radio Browser oder ARD Sounds zuerst unter Integrationen einrichten.')
    elif not profiles.configured(spotify_profile if spotify_profile is not None else entries(load(path)).get(key,{}).get('spotify_profile','default'),path.parent):
        raise ValueError('Spotify zuerst unter Integrationen autorisieren.')

    if mode is not None and mode not in PRESTO_DISPLAY_MODES:
        raise ValueError('Ungültiger Displaymodus.')
    if media_scope not in (None,'inherit','custom'):raise ValueError('Ungültiger Bibliotheksmodus.')
    has_media = media_scope!='inherit' and (mode is not None or categories is not None or sorting is not None or podcast is not None)
    if has_media:
        if not isinstance(categories, list) or any(x not in CATEGORIES for x in categories):
            raise ValueError('Ungültige Medienkategorie.')
        if not isinstance(sorting,dict) or any(x not in CATEGORIES or v not in SORT_MODES for x,v in sorting.items()):
            raise ValueError('Ungültige Mediensortierung.')
        if podcast is not None and podcast not in PODCAST_MODES:
            raise ValueError('Ungültige Podcast-Auswahl.')
        if provider == 'home_assistant' and (podcast == 'latest' or any(v == 'recent' and x != 'tracks' for x,v in sorting.items())):
            raise ValueError('Diese Option wird für Home Assistant nicht unterstützt.')

    has_docks = insert is not None or remove is not None or docks is not None
    normalized = {}
    if has_docks:
        if insert not in ('transfer','remember','none') or remove not in ('continue','pause'):
            raise ValueError('Ungültige Dock-Einstellung.')
        if not isinstance(docks,dict) or len(docks)>100:
            raise ValueError('Ungültige Dock-Zuordnung.')
        for uid,target in docks.items():
            uid = normalize_uid(uid)
            if uid in normalized or not isinstance(target,str) or not target.strip() or len(target)>256:
                raise ValueError('Ungültige Dock-Zuordnung.')
            normalized[uid] = target.strip()

    with locked(path) as doc:
        item = entries(doc).get(key)
        if item is None:
            raise ValueError('Badgeware-Gerät nicht gefunden.')
        target = doc if key == 'legacy' else doc['badgeware'][key]
        if mode is not None and mode not in supported_display_modes(item):raise ValueError('Ungültiger Displaymodus.')
        previous_sorts = media_sort(doc,key) if has_media else None
        previous_podcast = podcast_mode(doc,key)
        if provider=='spotify_direct' and spotify_profile is not None:
            if not profiles.configured(spotify_profile,path.parent):raise ValueError('Spotify-Konto zuerst verbinden.')
            target['spotify_profile']=spotify_profile
        target.update(provider=provider, application='curnt_music')
        if provider=='spotify_direct' and hardware_type(item)=='android':
            from curnt.services import music_assistant as ma
            if ma.enabled(Path(path).parent) or combined:target['combined_music']=combined
        elif provider!='spotify_direct':target['combined_music']=False
        if provider == 'home_assistant':
            target['entity_id'] = entity_id
        if mode is not None:
            target['display_mode'] = mode
        if media_scope=='inherit':
            for field in MEDIA_KEYS:target.pop(field,None)
        if has_media:
            if provider!='radio_browser':
                target['media_categories'] = [x for x in CATEGORIES if x == 'playlists' or x in categories]
                target['media_sort'] = {**previous_sorts, **sorting}
            if podcast is not None or media_scope=='custom':
                target['podcast_mode'] = podcast if podcast is not None else previous_podcast
        if has_docks:
            target.update(dock_insert_action=insert, dock_remove_action=remove, docks=normalized)
        atomic_write_json(path, doc, mode=0o600)


def configure_personalization(path, key, *, display_name, spotify_profile):
    from curnt.services import spotify_profiles as profiles
    path=Path(path); name=None if display_name is None else str(display_name).strip()
    if name is not None and (len(name)>64 or any(ord(c)<32 for c in name)): raise ValueError('Ungültiger Anzeigename.')
    profile=profiles.slot(spotify_profile) if spotify_profile is not None else None
    with locked(path) as doc:
        item=entries(doc).get(key)
        if item is None: raise ValueError('Badgeware-Gerät nicht gefunden.')
        if profile not in (None,'default') and not profiles.configured(profile,path.parent): raise ValueError('Spotify-Profil zuerst autorisieren.')
        target=doc if key=='legacy' else doc['badgeware'][key]
        if name is not None: target['display_name']=name
        if profile is not None:target['spotify_profile']=profile
        atomic_write_json(path,doc,mode=0o600)


def configure_header_weather(path,key,enabled):
    with locked(path) as doc:
        item=entries(doc).get(key)
        if not item or hardware_type(item)!='android':raise ValueError('Nur Android-Geräte unterstützen diese Anzeige.')
        doc['badgeware'][key]['header_weather_enabled']=bool(enabled)
        atomic_write_json(Path(path),doc,mode=0o600)

# These control the same app flags as the individual device pages. No new
# permissions, credentials or room assignments are created by the matrix.
APP_FIELDS = {'music':'application','room':'room_enabled','timer':'timer_enabled','print':'print_enabled','av':'av_enabled'}

def app_matrix(doc, path):
    from curnt.services import av, spotify_profiles, music_assistant, alexa, radio_browser, ard_sounds
    from curnt.services.room_control import allowed_room_ids
    result={}
    for key,item in entries(doc).items():
        target=doc if key=='legacy' else item
        provider=item.get('provider','home_assistant')
        profile=item.get('spotify_profile','default')
        music_ready=(provider=='spotify_direct' and profile in spotify_profiles.SLOTS and spotify_profiles.configured(profile,path.parent)
                     or provider=='music_assistant' and music_assistant.enabled(path.parent)
                     or provider=='alexa' and alexa.enabled(path.parent) and hardware_type(item) in ('android','presto')
                     or provider=='home_assistant' and bool(target.get('entity_id'))
                     or provider=='radio_browser' and bool(radio_browser.configured(path.parent) or ard_sounds.targets(path.parent)))
        printer_ready=bool(target.get('print_ha_config') and target.get('print_ha_id')) if target.get('print_provider')=='home_assistant' else bool(doc.get('prusa_printers'))
        ready={'music':music_ready,'room':bool(allowed_room_ids(doc,key)),'timer':True,'print':printer_ready,'av':av.eligible(item) and bool(presto_room_choices(doc,key))}
        states={}
        for app,field in APP_FIELDS.items():
            active=(item.get(field)=='curnt_music') if app=='music' else target.get(field) is True
            editable=not (app=='music' and key=='legacy') and not (app=='av' and not av.eligible(item)) and (active or ready[app])
            states[app]=(active,editable)
        result[key]=states
    return result

def matrix_revision(matrix):
    import hashlib
    return hashlib.sha256(json.dumps(matrix,sort_keys=True).encode()).hexdigest()

def configure_app_matrix(path, revision, selected):
    path=Path(path)
    with locked(path) as doc:
        matrix=app_matrix(doc,path)
        if revision!=matrix_revision(matrix):raise ValueError('Geräteliste oder Einstellungen geändert – bitte neu laden.')
        editable={key+'|'+app for key,row in matrix.items() for app,(_,can_edit) in row.items() if can_edit}
        if not set(selected)<=editable:raise ValueError('Ungültige Anwendungsfreigabe.')
        for key,row in matrix.items():
            target=doc if key=='legacy' else doc['badgeware'][key]
            for app,(active,can_edit) in row.items():
                if not can_edit:continue
                value=key+'|'+app in selected
                if value==active:continue
                field=APP_FIELDS[app]
                if app=='music' and active and target.get('provider')=='spotify_direct':
                    # Preserve implicit legacy account when deactivating an app.
                    target.setdefault('spotify_profile','default')
                target[field]=('curnt_music' if value else '') if app=='music' else value
                if app=='print':
                    # Re-enabling monitoring must not implicitly restore commands.
                    target['print_control']=False
        atomic_write_json(path,doc,mode=0o600)

MEDIA_KEYS=('media_categories','media_sort','podcast_mode')

def media_custom(doc,key):
    target=doc if key=='legacy' else doc.get('badgeware',{}).get(key,{})
    return any(k in target for k in MEDIA_KEYS)

def media_defaults(doc,key):
    prefs=doc.get('music_preferences')
    return prefs if isinstance(prefs,dict) and not media_custom(doc,key) else {}

def configure_media_defaults(path,categories,sorting,podcast):
    from curnt.services.tufty_library import CATEGORIES,SORT_MODES,PODCAST_MODES
    if not isinstance(categories,list) or not set(categories)<=set(CATEGORIES):raise ValueError('Ungültige Medienkategorie.')
    if set(sorting)!=set(CATEGORIES) or any(v not in SORT_MODES for v in sorting.values()):raise ValueError('Ungültige Sortierung.')
    if podcast not in PODCAST_MODES:raise ValueError('Ungültiger Podcast-Modus.')
    with locked(path) as doc:
        doc['music_preferences']={'media_categories':[x for x in CATEGORIES if x=='playlists' or x in categories],'media_sort':dict(sorting),'podcast_mode':podcast}
        atomic_write_json(path,doc,mode=0o600)
