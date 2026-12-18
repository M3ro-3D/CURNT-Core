"""Android-only NFC context, using the existing master-owned registry."""
from curnt.services import badgeware, nfc_tags
from curnt.services.tufty_dock import normalize_uid

def resolve(doc, key, raw_uid, requested_room=None):
    item=badgeware.entries(doc).get(key,{})
    if badgeware.hardware_type(item)  not in ('presto','android'):
        raise PermissionError('Presto profile required')
    uid=normalize_uid(raw_uid)
    rooms=nfc_tags.global_room_assignments(doc)
    rid=rooms.get(uid)
    allowed=badgeware.presto_room_choices(doc,key)
    if not uid or rid not in allowed or (requested_room is not None and requested_room != rid):
        return None
    from curnt.services.room_targets import target as room_target
    # Preserve room-control-only tags. Central room targets replace the old
    # output only when this tag was explicitly enabled for music.
    old=nfc_tags.tag_music_targets(doc,rooms=rooms).get(uid,'')
    target=room_target(doc,rid,item.get('provider','home_assistant'),old) if old else ''
    from curnt.services.unified_audio import nfc_chime
    gong=nfc_chime(doc,uid)
    return {'uid':uid,'room_id':rid,'room_name':allowed[rid]['name'],
            'music_target':target,'has_gong':bool(gong),'name':nfc_tags.tag_name(nfc_tags.known(doc).get(uid),uid)}

def scan(path, auth, raw_uid):
    doc=badgeware.load(path)
    key=nfc_tags.key_from_auth(doc,auth)
    if key is None or badgeware.hardware_type(badgeware.entries(doc).get(key,{}))  not in ('presto','android'):
        raise PermissionError('Presto profile required')
    _,uid=nfc_tags.observe(path,auth,raw_uid)
    doc=badgeware.load(path)
    dock=resolve(doc,key,uid)
    result={'ok':True,'uid':uid,'dock':dock,'nfc_retention_minutes':nfc_tags.retention_minutes(doc)}
    if dock and badgeware.hardware_type(badgeware.entries(doc)[key])=='android':
        from curnt.services.room_reminders import authorized,rows
        try:result['reminders']=rows(doc,authorized(doc,auth,dock['room_id']),dock['room_id'])
        except PermissionError:pass
    return result

def header_uid(headers):
    return headers.get('X-CURNT-NFC','') if headers.get('X-CURNT-Android')=='1' else ''

def gong_target(doc,key,uid,room):
    resolved=resolve(doc,key,uid,room)
    if resolved is None:raise ValueError('NFC room changed')
    from curnt.services.tufty_audio_outputs import validate_target
    from curnt.services.unified_audio import nfc_chime
    target=nfc_chime(doc,resolved['uid'])
    return validate_target(target) if target else ''
