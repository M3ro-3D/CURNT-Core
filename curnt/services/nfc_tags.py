"""Global, master-owned NFC registry: one room and optional music target per tag.

Device-authenticated last-seen scans remain per Tufty; applications consume
the same global UID-to-room contract. Legacy local mappings are read-only input
for a safe, explicit migration; they are not another active source afterward.
"""
from __future__ import annotations

import hmac
import time
from pathlib import Path
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware
from curnt.services.tufty_dock import normalize_uid


def known(doc):
    """Include unlabelled legacy assignments without migrating/removing them."""
    tags = dict(doc.get('nfc_tags') or {})
    for raw in (doc.get('nfc_room_assignments') or {}):
        try: tags.setdefault(normalize_uid(raw), {'name': ''})
        except (ValueError,TypeError): pass
    # After central migration, legacy device maps are not catalogue sources.
    # Otherwise a deleted master tag would reappear from a dormant old map.
    if isinstance(doc.get('nfc_room_assignments'), dict):
        return {uid: value if isinstance(value,dict) else {'name':''} for uid,value in tags.items()}
    for room in (doc.get('room_control_rooms') or {}).values():
        if isinstance(room, dict):
            for raw in room.get('docks', ()):
                try: tags.setdefault(normalize_uid(raw), {'name': ''})
                except ValueError: pass
    for item in [doc] + list(badgeware.entries(doc).values()):
        for raw in (item.get('docks') or {}):
            try: tags.setdefault(normalize_uid(raw), {'name': ''})
            except ValueError: pass
        for raw in (item.get('room_tag_assignments') or {}):
            try: tags.setdefault(normalize_uid(raw), {'name': ''})
            except ValueError: pass
    return {uid: value if isinstance(value, dict) else {'name':''} for uid,value in tags.items()}


def tag_name(record, uid):
    return (str(record.get('name') or '').strip() if isinstance(record,dict) else '') or uid


def key_from_auth(doc, header):
    for key, item in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''), 'Bearer ' + item['token']):
            return key
    return None


def observe(path, auth_header, raw_uid):
    """Record only authenticated scans; throttle repeat writes and bound entries."""
    uid = normalize_uid(raw_uid)
    now = int(time.time())
    with badgeware.locked(path) as doc:
        key = key_from_auth(doc, auth_header)
        if key is None:
            raise PermissionError('Unauthorized NFC scan')
        scans = doc.setdefault('nfc_last_seen', {})
        previous = scans.get(key) if isinstance(scans.get(key), dict) else {}
        tags = doc.setdefault('nfc_tags', {})
        is_new = uid not in tags
        if is_new:
            if len(tags) >= 200:
                raise ValueError('NFC catalogue is full')
            tags[uid] = {'name': ''}
        if is_new or previous.get('uid') != uid or now - int(previous.get('at',0)) >= 60:
            scans[key] = {'uid': uid, 'at': now}
            atomic_write_json(path,doc,mode=0o600)
        return key, uid


def set_name(path, raw_uid, raw_name, *, remove=False):
    uid = normalize_uid(raw_uid)
    name = str(raw_name).strip()
    if not remove and (not 1 <= len(name) <= 64 or any(ord(c)<32 for c in name)):
        raise ValueError('Tag-Name muss 1 bis 64 Zeichen lang sein.')
    with badgeware.locked(path) as doc:
        tags=doc.setdefault('nfc_tags',{})
        if remove:
            if isinstance(doc.get('nfc_room_assignments'),dict):
                in_use = uid in doc['nfc_room_assignments']
            else:
                in_use = any(uid in (item.get('docks') or {}) or uid in (item.get('room_tag_assignments') or {}) for item in badgeware.entries(doc).values())
                in_use = in_use or any(uid in (r.get('docks') or []) for r in (doc.get('room_control_rooms') or {}).values())
            if in_use: raise ValueError('Tag ist noch einem Gerät oder Raum zugeordnet.')
            tags.pop(uid,None)
            (doc.get('nfc_tag_audio_targets') or {}).pop(uid,None)
        else:
            if uid not in tags and len(tags)>=200: raise ValueError('Maximal 200 NFC-Tags.')
            if any(k != uid and isinstance(v,dict) and str(v.get('name','')).casefold() == name.casefold() for k,v in tags.items()):
                raise ValueError('Tag-Name wird bereits verwendet.')
            tags[uid]={'name':name}
        atomic_write_json(path, doc, mode=0o600)


def last_seen(path, key):
    doc=badgeware.load(path)
    if key not in badgeware.entries(doc): raise KeyError('unknown device')
    item=(doc.get('nfc_last_seen') or {}).get(key) or {}
    uid=item.get('uid','')
    return {'uid': uid, 'name': tag_name(known(doc).get(uid, {}),uid) if uid else '', 'at': int(item.get('at',0))}


def _legacy_room_assignments(doc):
    """Suggest only unambiguous historical room assignments for migration.

    Per-device differences must never be silently collapsed into a wrong room.
    """
    choices={}
    for rid,room in (doc.get('room_control_rooms') or {}).items():
        if isinstance(room,dict):
            for raw in room.get('docks', ()):
                try: choices.setdefault(normalize_uid(raw),set()).add(rid)
                except ValueError: pass
    for item in [doc]+list(badgeware.entries(doc).values()):
        for raw,rid in (item.get('room_tag_assignments') or {}).items():
            try: choices.setdefault(normalize_uid(raw),set()).add(rid)
            except ValueError: pass
    return {uid:next(iter(ids)) for uid,ids in choices.items() if len(ids)==1}


def global_room_assignments(doc):
    """Master-wide UID to room. Unambiguous legacy values prefill first save."""
    values=doc.get('nfc_room_assignments')
    if not isinstance(values,dict):
        values=_legacy_room_assignments(doc)
    valid=set(doc.get('room_control_rooms') or {})
    result={}
    for raw,rid in values.items():
        try: uid=normalize_uid(raw)
        except (ValueError,TypeError): continue
        if rid in valid: result[uid]=rid
    return result


def room_assignments(doc,key,*,allowed=None):
    """Shared room mapping after migration; historical per-device maps before it."""
    if isinstance(doc.get('nfc_room_assignments'),dict):
        mapping=global_room_assignments(doc)
        # The global mapping already validates and normalizes every UID.
        return mapping if allowed is None else {uid:rid for uid,rid in mapping.items() if rid in allowed}
    else:
        item=doc if key=='legacy' else badgeware.entries(doc)[key]
        mapping=item.get('room_tag_assignments')
        if not isinstance(mapping,dict):
            mapping={uid:rid for rid,room in (doc.get('room_control_rooms') or {}).items() for uid in room.get('docks',())}
    result={}
    for raw,rid in mapping.items():
        try: uid=normalize_uid(raw)
        except (ValueError,TypeError): continue
        if allowed is None or rid in allowed: result[uid]=rid
    return result


def global_music_targets(doc, *, mapping=None):
    """Historical rc149/rc152 room sources, used only for one-time migration.

    Active music routing uses tag_music_targets() and never reads this room
    map once a UID-specific music mapping has been saved.
    """
    stored=doc.get('nfc_room_music_targets')
    if not isinstance(stored,dict):
        if mapping is None: mapping=global_room_assignments(doc)
        candidates={}
        for item in [doc]+list(badgeware.entries(doc).values()):
            for raw,target in (item.get('docks') or {}).items():
                try: uid=normalize_uid(raw)
                except (ValueError,TypeError): continue
                room=mapping.get(uid)
                if room and isinstance(target,str) and target.strip():
                    candidates.setdefault(room,set()).add(target.strip())
        stored={rid:next(iter(names)) for rid,names in candidates.items() if len(names)==1}
    rooms=set(doc.get('room_control_rooms') or {})
    return {rid:target for rid,target in stored.items() if rid in rooms and isinstance(target,str) and target.strip()}


def tag_music_targets(doc, *, rooms=None):
    """Master-wide optional UID -> Spotify device; never infer a device from a room.

    Before the first per-tag save, migrate the previous room-wide choices as
    defaults for the *currently assigned* tags. An explicit empty dict is
    authoritative: an NFC tag without a Spotify device must remain silent.
    """
    if rooms is None: rooms = global_room_assignments(doc)
    stored = doc.get('nfc_tag_music_targets')
    if not isinstance(stored, dict):
        by_room = global_music_targets(doc, mapping=rooms)
        stored = {uid:by_room[rid] for uid,rid in rooms.items() if rid in by_room}
    return {uid:target.strip() for uid,target in stored.items()
            if uid in rooms and isinstance(target,str) and target.strip()}


def music_docks(doc,provider='spotify_direct'):
    """Only tags with explicit Spotify devices trigger Music Remote actions."""
    from curnt.services.room_targets import target
    rooms = global_room_assignments(doc)
    return {uid:chosen for uid,old in tag_music_targets(doc, rooms=rooms).items() if (chosen:=target(doc,rooms.get(uid),provider,old))}


def configure_global(path,assignments,targets):
    """Atomic master-wide NFC assignment, independent of all Tufty apps."""
    if not isinstance(assignments,dict) or not isinstance(targets,dict) or len(assignments)>200 or len(targets)>200:
        raise ValueError('Ungültige NFC-Zuordnungen')
    with badgeware.locked(path) as doc:
        tags=set(known(doc)); room_ids=set(doc.get('room_control_rooms') or {})
        mapped={}
        for raw,rid in assignments.items():
            uid=normalize_uid(raw)
            if uid not in tags or rid not in room_ids or uid in mapped:
                raise ValueError('Unbekannter Tag oder Raum')
            mapped[uid]=rid
        audio={}
        for rid,value in targets.items():
            if rid not in room_ids or not isinstance(value,str):
                raise ValueError('Unbekannter Raum oder Wiedergabeziel')
            value=value.strip()
            if not value: continue
            if len(value)>256 or any(ord(char)<32 for char in value):
                raise ValueError('Ungültiges Spotify-Wiedergabeziel')
            audio[rid]=value
        # Persist every previously visible legacy tag before switching the
        # catalogue over to its master-only source.
        catalogue=doc.setdefault('nfc_tags',{})
        for uid in tags:
            catalogue.setdefault(uid,{'name':''})
        doc['nfc_room_assignments']=mapped
        doc['nfc_room_music_targets']=audio  # Historical browser contract only.
        doc['nfc_tag_music_targets']={uid:audio[room] for uid,room in mapped.items() if room in audio}
        atomic_write_json(path,doc,mode=0o600)


def configure_rooms(path,key,mappings):
    """Compatibility for old clients until global configuration is saved."""
    if not isinstance(mappings,dict) or len(mappings)>200: raise ValueError('Ungültige NFC-Raumzuordnung')
    with badgeware.locked(path) as doc:
        if isinstance(doc.get('nfc_room_assignments'),dict):
            raise ValueError('NFC-Zuordnungen werden jetzt zentral unter Master → System verwaltet')
        item=badgeware.entries(doc).get(key)
        if item is None: raise ValueError('Unbekannter Tufty')
        room_ids=set(doc.get('room_control_rooms') or {})
        tags=set(known(doc)); result={}
        for raw,rid in mappings.items():
            uid=normalize_uid(raw)
            if uid not in tags or rid not in room_ids: raise ValueError('Unbekannter Tag oder Raum')
            if uid in result: raise ValueError('Tag doppelt zugeordnet')
            result[uid]=rid
        target=doc if key=='legacy' else doc['badgeware'][key]
        target['room_tag_assignments']=result
        atomic_write_json(path,doc,mode=0o600)


def configure_music(path, key, form):
    """Store this Tufty's named-tag Spotify target selections atomically.

    Empty values remove a device assignment. Unknown form keys are rejected:
    the global catalogue is never rewritten by a device-specific assignment.
    """
    def first(name, default=''):
        value=form.get(name, [default])
        return value[0] if isinstance(value,list) and value else default
    insert=first('dock_insert_action')
    remove=first('dock_remove_action')
    if insert not in ('transfer','remember','none') or remove not in ('continue','pause'):
        raise ValueError('Ungültige NFC-Ladeschalenaktion')
    with badgeware.locked(path) as doc:
        if key not in badgeware.entries(doc):
            raise ValueError('Unbekannter Tufty')
        tags=known(doc)
        allowed={'nfc_music_'+uid for uid in tags}
        if any(name.startswith('nfc_music_') and name not in allowed for name in form):
            raise ValueError('Unbekannter NFC-Tag')
        if len(tags)>200: raise ValueError('Zu viele NFC-Tags')
        legacy_fields=any(name.startswith('nfc_music_') for name in form)
        mapping={}
        if legacy_fields:
            if isinstance(doc.get('nfc_room_assignments'),dict):
                raise ValueError('NFC-Zuordnungen werden am Master verwaltet')
            for uid in tags:
                value=first('nfc_music_'+uid).strip()
                if not value: continue
                if len(value)>256 or any(ord(char)<32 for char in value):
                    raise ValueError('Ungültiges Wiedergabeziel')
                mapping[uid]=value
            if len(mapping)>100: raise ValueError('Zu viele NFC-Zuordnungen')
        target=doc if key=='legacy' else doc['badgeware'][key]
        target.update(dock_insert_action=insert,dock_remove_action=remove)
        target.setdefault('docks', {})
        if legacy_fields: target['docks']=mapping
        atomic_write_json(path,doc,mode=0o600)


def configure_catalogue(path, visible_uids, names, assignments, targets, *, new_uid='', new_name='', new_room='', new_music='', remove_uid='', speakers=None, new_speaker=''):
    """One atomic master-owned edit: tag identity, room, and optional per-tag audio.

    Only rows actually rendered in the browser may be edited. A concurrent new
    scan must not disappear or lose its room assignment when an older page is
    submitted. Historical per-device maps remain as read-only migration data.
    """
    if (not isinstance(visible_uids, (list, tuple)) or not isinstance(names, dict)
            or not isinstance(assignments, dict) or not isinstance(targets, dict)
            or len(visible_uids) > 200 or len(targets) > 200):
        raise ValueError('Ungültige NFC-Einstellungen')
    with badgeware.locked(path) as doc:
        catalogue = {uid:dict(record) for uid,record in known(doc).items()}
        rooms = set(doc.get('room_control_rooms') or {})
        mapping = global_room_assignments(doc)
        audio = tag_music_targets(doc)
        speaker_map = dict(doc.get('nfc_tag_audio_targets') or {})
        if speakers is not None:
            from curnt.services.tufty_audio_outputs import cached_outputs, validate_target
            from curnt.services import unified_audio as ua
            speaker_inventory=ua.inventory(Path(path).parent,doc=doc)
            speaker_groups=ua.groups(doc,speaker_inventory)
            available = {item['location'] for item in cached_outputs(Path(path).parent)}
            def set_speaker(uid, target):
                if not isinstance(target, str):
                    raise ValueError('Ungültiger Lautsprecher')
                if not target:
                    speaker_map.pop(uid, None)
                elif target==ua.ROOM_SPEAKER:
                    speaker_map[uid]=target
                elif target.startswith(ua.SPEAKER_PREFIX):
                    sid=target[len(ua.SPEAKER_PREFIX):]
                    if sid not in speaker_groups:raise ValueError('Lautsprecher nicht verfügbar')
                    group=speaker_groups[sid]
                    if not ua.chime_eligible(group,speaker_inventory) and target!=speaker_map.get(uid):raise ValueError('Lautsprecher unterstützt keinen Gong oder ist nicht bestätigt')
                    doc.setdefault('logical_speakers',{})[sid]=group
                    speaker_map[uid]=target
                elif target == speaker_map.get(uid) or target in available:
                    speaker_map[uid] = validate_target(target)
                else:
                    raise ValueError('Lautsprecher nicht verfügbar')
        seen = set()
        for raw in visible_uids:
            uid = normalize_uid(raw)
            if uid in seen or uid not in catalogue:
                raise ValueError('Unbekannter oder doppelter NFC-Tag')
            seen.add(uid)
        if remove_uid:
            uid = normalize_uid(remove_uid)
            if uid not in seen:
                raise ValueError('Unbekannter NFC-Tag')
            catalogue.pop(uid, None)
            mapping.pop(uid, None)
            audio.pop(uid, None)
            speaker_map.pop(uid, None)
            # Removing a tag is a separate action; unsaved edits in the other
            # rows are deliberately not committed as a side effect.
        else:
            for uid in seen:
                value = names.get(uid)
                room = assignments.get(uid)
                if not isinstance(value, str) or not isinstance(room, str):
                    raise ValueError('Unvollständige NFC-Zuordnung')
                value = value.strip()
                if len(value) > 64 or any(ord(c)<32 for c in value):
                    raise ValueError('Ungültiger NFC-Tag-Name')
                if room and room not in rooms:
                    raise ValueError('Unbekannter NFC-Raum')
                catalogue[uid] = {'name':value}
                if room: mapping[uid] = room
                else:
                    mapping.pop(uid, None)
                    audio.pop(uid, None)
            if speakers is not None:
                if not isinstance(speakers, dict) or set(speakers)-seen:
                    raise ValueError('Unbekannter NFC-Tag für Lautsprecher')
                for uid, target in speakers.items():
                    set_speaker(uid, target)
            if new_uid:
                uid = normalize_uid(new_uid)
                if uid in catalogue:
                    raise ValueError('Dieser NFC-Tag ist bereits erfasst.')
                value = str(new_name).strip()
                if not 1 <= len(value) <= 64 or any(ord(c)<32 for c in value):
                    raise ValueError('Neuen NFC-Tag bitte benennen.')
                if new_room and new_room not in rooms:
                    raise ValueError('Unbekannter NFC-Raum')
                if len(catalogue) >= 200:
                    raise ValueError('Maximal 200 NFC-Tags.')
                catalogue[uid] = {'name':value}
                if speakers is not None and new_speaker: set_speaker(uid, new_speaker)
                if new_room: mapping[uid] = new_room
                if new_music:
                    if not new_room:
                        raise ValueError('Für ein Spotify-Ziel muss ein Raum gewählt sein.')
                    value = str(new_music).strip()
                    if len(value)>256 or any(ord(c)<32 for c in value):
                        raise ValueError('Ungültiges Spotify-Wiedergabeziel')
                    audio[uid] = value
            elif str(new_name).strip() or new_room or str(new_music).strip() or new_speaker:
                raise ValueError('Zum Hinzufügen ist eine Tag-UID erforderlich.')
            # New UI posts a distinct target for each UID. Recognize historical
            # rc152 submissions (room keys) only as an explicit migration path.
            if targets and set(targets).issubset(rooms) and not (set(targets) & seen):
                # Old tab: don't let a stale room-wide form overwrite already
                # independent, per-tag settings.
                if isinstance(doc.get('nfc_tag_music_targets'),dict):
                    raise ValueError('NFC-Einstellungen wurden aktualisiert. Bitte die Systemseite neu laden.')
                legacy_audio = global_music_targets(doc)
                for rid,target in targets.items():
                    if not isinstance(target,str):
                        raise ValueError('Ungültiges Spotify-Wiedergabeziel')
                    value=target.strip()
                    if len(value)>256 or any(ord(c)<32 for c in value):
                        raise ValueError('Ungültiges Spotify-Wiedergabeziel')
                    if value: legacy_audio[rid]=value
                    else: legacy_audio.pop(rid,None)
                audio={uid:legacy_audio[rid] for uid,rid in mapping.items() if rid in legacy_audio}
                doc['nfc_room_music_targets']=legacy_audio  # Backward migration only.
            else:
                if set(targets)-seen:
                    raise ValueError('Unbekannter NFC-Tag für Spotify-Ziel')
                for uid,target in targets.items():
                    if not isinstance(target,str):
                        raise ValueError('Ungültiges Spotify-Wiedergabeziel')
                    value=target.strip()
                    if len(value)>256 or any(ord(c)<32 for c in value):
                        raise ValueError('Ungültiges Spotify-Wiedergabeziel')
                    if value:
                        if uid not in mapping:
                            raise ValueError('Für ein Spotify-Ziel muss ein Raum gewählt sein.')
                        audio[uid]=value
                    else: audio.pop(uid,None)
        labelled = [record['name'].casefold() for record in catalogue.values() if record.get('name')]
        if len(set(labelled)) != len(labelled):
            raise ValueError('Tag-Name wird bereits verwendet.')
        doc['nfc_tag_audio_targets'] = {uid:target for uid,target in speaker_map.items() if uid in catalogue}
        doc['nfc_tags'] = catalogue
        doc['nfc_room_assignments'] = {uid:rid for uid,rid in mapping.items() if uid in catalogue and rid in rooms}
        doc['nfc_tag_music_targets'] = {uid:target for uid,target in audio.items() if uid in catalogue and uid in mapping}
        atomic_write_json(path,doc,mode=0o600)


def retention_minutes(doc):
    """Zero disables retention; old documents are unchanged."""
    value=doc.get('nfc_retention_minutes',0)
    return value if type(value) is int and 0 <= value <= 1440 else 0


def configure_retention(path, enabled, minutes):
    if enabled:
        try: value=int(minutes)
        except (ValueError,TypeError): raise ValueError('NFC retention: 1–1440 minutes')
        if not 1 <= value <= 1440: raise ValueError('NFC retention: 1–1440 minutes')
    else:
        value=0
    with badgeware.locked(path) as doc:
        doc['nfc_retention_minutes']=value
        atomic_write_json(path,doc,mode=0o600)
