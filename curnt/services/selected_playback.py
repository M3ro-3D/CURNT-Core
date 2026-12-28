"""Explicit, authorized room selection for the Android compact landing page.

Use the existing provider start and native group transactions. Never guess a
target, join another session, retry writes, or silently start an unsupported
multi-room selection. A failed join leaves the observed topology visible.
"""
from pathlib import Path
from curnt.services import raumfeld_live as live, radio_handoff as hand, raumfeld_radio as radio, spotify_profiles as profiles

STARTS = {'play_media','play_playlist','bookmark_resume','bookmark_from_start','series_play','resume_episode','shortcut_play'}
RADIO = {'radio','football'}


def selection(cfg,payload,api):
    ids=payload.get('selected_rooms')
    if cfg.get('hardware')!='android' or payload.get('_android_client') is not True:
        raise ValueError('Raumauswahl nur für Android / Room selection requires Android')
    if (not isinstance(ids,list) or not 1<=len(ids)<=32 or
            not all(isinstance(x,str) and x for x in ids) or len(set(ids))!=len(ids) or
            ids[0]!=cfg.get('_room_id') or payload.get('source')!=api.selected_room(cfg) or
            payload.get('expected_account_scope')!=profiles.scope(cfg) or payload.get('action') not in STARTS or cfg.get('_explicit_android_dock')):
        raise ValueError('Raum oder Konto geändert / Room or account changed')
    doc=api.settings()
    rows=[]
    for rid in ids:
        item=api.authenticated_config('Bearer '+cfg['token'],doc,rid)
        if not item or not api.selected_room(item) or profiles.scope(item)!=profiles.scope(cfg):
            raise ValueError('Raum nicht freigegeben / Room not authorized')
        rows.append(item)
    if api.selected_room(rows[0])!=api.selected_room(cfg):raise ValueError('Wiedergabeziel geändert / Playback target changed')
    return rows


def media_identity(payload):
    action=payload['action']
    if action=='series_play':return payload.get('album_uri')
    if action in ('bookmark_resume','bookmark_from_start','play_media','play_playlist','resume_episode'):
        return payload.get('value')
    return None


def matches(state,uri):
    if not uri or not state.get('playing'):return False
    if uri.startswith(('spotify:track:','spotify:episode:')):return state.get('track_id')==uri
    return state.get('spotify_context_uri')==uri or (uri.startswith('spotify:album:') and state.get('spotify_album_uri')==uri)


def preflight(path,targets,anchor,*,is_radio=False):
    client,snapshot=live.controller_for_room(path,anchor)
    snapshot=live._resolver(path).enrich(snapshot,source=anchor,client=client)
    rooms=live._room_rows(snapshot)
    if not set(targets)<=rooms.keys():raise ValueError('Lautsprecher nicht im selben Raumfeld-System / Speakers are not in the same Raumfeld system')
    for zone in snapshot['zones']:
        if zone.get('spotify')=='active' and zone.get('transport') is None:
            zone['transport']=live._resolver(path).zone_transport(zone,client)
        members=set(live.names(zone))
        if anchor in members and not members<=set(targets):
            # Inactive Spotify groups are cleaned up by playback_target; do not
            # disturb an existing active/native group containing other rooms.
            if zone.get('spotify')!='active' or zone.get('transport') not in live._IDLE:
                raise ValueError('Weitere Lautsprecher sind bereits verbunden. Bitte Gruppe prüfen. / Other speakers are already grouped')
    for target in targets[1:]:
        if is_radio:
            if any(anchor in live.names(z) and target in live.names(z) and z.get('spotify')!='active' for z in snapshot['zones']):continue
            hand._target_idle(path,snapshot,target)
        else:
            zone=next((z for z in snapshot['zones'] if target in live.names(z)),None)
            if zone and zone.get('spotify')=='active' and zone.get('transport') in live._IDLE:continue
            if zone and anchor in live.names(zone) and zone.get('spotify')=='active':continue
            if live.idle_target_zone(snapshot,rooms[target]) is None:
                raise ValueError('Lautsprecher beschäftigt oder Status unbekannt / Speaker busy or status unknown')
    return client


def spotify_join(path,music,anchor,targets,uri,guard):
    # Confirm the requested content on our exact authorized source, not merely
    # a playing flag from a previous track or another account.
    def sample():
        guard()
        state=live.playback_sample(music)
        members=set(live.source_names(state.get('source')))
        return state if anchor in members and members<=set(targets) and matches(state,uri) else None
    state=live.wait_for(sample,timeout=18,interval=1.5,stage='selected playback')
    client,_=live.controller_for_room(path,anchor)
    for target in targets:
        state=sample()
        if not state:raise ValueError('Spotify playback changed')
        source=state['source']
        if target in live.source_names(source):continue
        snapshot=live._resolver(path).enrich(client.snapshot(),source=source,client=client)
        plan=live.candidate(snapshot,source,target,'join')
        if not plan:raise ValueError('Raumfeld group target unavailable')
        live.operate(client,music,source,target,'join',plan,live._resolver(path))
    state=sample()
    if not state or not live.same_source(state['source'],targets):raise ValueError('Spotify group confirmation missing')
    return client,client.snapshot()


def radio_join(path,anchor,targets,station,guard):
    def sample():
        guard()
        try:
            _,s=hand._live(path,anchor)
            if not s:return None
            client,snapshot=live.controller_for_room(path,anchor)
            zones=[z for z in snapshot['zones'] if z.get('spotify')!='active' and anchor in live.names(z)]
            if len(zones)!=1:return None
            s={**s,'radio_members':list(live.names(zones[0]))}
        except (OSError,ValueError,RuntimeError):return None
        return s if hand.native(s) and s.get('playing') and hand.identity(s)==station and set(hand.members(s))<=set(targets) and anchor in hand.members(s) else None
    live.wait_for(sample,timeout=18,interval=1,stage='selected radio playback')
    for target in targets:
        s=sample()
        if not s:raise ValueError('Radio playback changed')
        if target not in hand.members(s):hand._operate(path,s['source'],target,s,'join')
    s=sample()
    if not s or set(hand.members(s))!=set(targets):raise ValueError('Radio group confirmation missing')
    client,snapshot=live.controller_for_room(path,anchor)
    return client,snapshot


def execute(cfg,private,payload,api):
    rows=selection(cfg,payload,api)
    clean={k:v for k,v in payload.items() if k!='selected_rooms'}
    path=str(Path(api.SETTINGS).parent)
    is_radio=payload.get('category') in RADIO and payload.get('action')=='play_media'
    targets=[(api.radio_target(r) if is_radio else api.selected_room(r)) for r in rows]
    anchor=targets[0]
    native=all(live.is_native_target(path,t) for t in targets)
    # Individual playback is unchanged for non-Raumfeld integrations. A
    # multi-selection must have a proven common native grouping backend.
    if len(targets)==1:
        if native and (is_radio or cfg.get('provider')=='spotify_direct'):
            preflight(path,targets,anchor,is_radio=is_radio)
        return api.command(cfg,private,clean)
    if not native or len(set(targets))!=len(targets) or (not is_radio and cfg.get('provider')!='spotify_direct'):
        raise ValueError('Gemeinsame Wiedergabe dieser Lautsprecher ist nicht verfügbar / Selected speakers cannot play together')
    if not is_radio:
        uri=media_identity(payload)
        # Series completion tracks the exact individual Spotify device. Do
        # not invalidate a saved episode run through a device switch.
        if payload['action'] in ('series_play','shortcut_play') or not isinstance(uri,str) or not uri.startswith('spotify:'):
            raise ValueError('Für diese Wiedergabe bitte einen Raum wählen / Select one room for this playback')
        if payload.get('search_ref'):
            from curnt.services import android_search
            found=android_search.resolve(cfg,payload,api)
            if found.get('_provider')=='music_assistant':
                raise ValueError('Music Assistant: bitte einen Raum wählen / Select one room')
    if live.busy() or hand.busy():raise ValueError('Gruppenwechsel läuft / Group change in progress')
    if is_radio:
        from curnt.services import radio_browser, ard_sounds, speaker_power, badgeware
        sid=payload.get('value','')
        native_rooms=(ard_sounds.native_rooms(path) if payload.get('category')=='football' else
                      radio_browser.native_rooms(path) if isinstance(sid,str) and sid.startswith(radio_browser.PREFIX) else radio.known_rooms(path))
        if anchor not in native_rooms or speaker_power.configured(badgeware.load(Path(path)/'tufty_music.json'),anchor):
            raise ValueError('Für diese Radioausgabe bitte einen Raum wählen / Select one room for this radio output')
    preflight(path,targets,anchor,is_radio=is_radio)
    result=api.command(cfg,private,clean)
    if not result.get('accepted'):return result
    # The normal start has passed; never issue a second play. Reserve the
    # established group worker and confirm each join before proceeding.
    music=None if is_radio else api.bridge(cfg,private)
    def guard():
        fresh=selection(cfg,payload,api)
        if [(api.radio_target(r) if is_radio else api.selected_room(r)) for r in fresh]!=targets:
            raise ValueError('Lautsprecherzuordnung geändert / Speaker assignment changed')
    work=(lambda:radio_join(path,anchor,targets,payload['value'],guard)) if is_radio else (lambda:spotify_join(path,music,anchor,targets,uri,guard))
    with live._lock:
        if live._job is not None or hand.busy():
            raise ValueError('Wiedergabe gestartet, Gruppe nicht geändert / Playback started, group not changed')
        return live._launch(path,api.dock_key(cfg),targets[-1],'selected_start',api.selected_room(cfg),work,music)
