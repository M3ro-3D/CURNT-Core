"""Explicit native radio handoff/group jobs. Reads use the existing radio cache.

Zone writes are experimental until tested on actual Raumfeld hardware. No
Spotify mode change, no parallel stream as a substitute for group playback.
"""
import logging
import threading
import time
from urllib.parse import urlsplit
from curnt.services import raumfeld_radio as radio, radio_browser as rb, raumfeld_live as live

LOG=logging.getLogger(__name__)
_LOCK=threading.RLock()
_JOB=None
_RESULTS={}
_IDLE={'STOPPED','NO_MEDIA_PRESENT','PAUSED_PLAYBACK'}


def native(state):
    return bool(state and state.get('audio_source')=='radio' and state.get('radio_backend') in (None,'radio_browser_native','ard_sounds_native'))


def members(state):
    return tuple(state.get('radio_members') or [state.get('source')])


def identity(state):
    return (state or {}).get('radio_station_id') or (state or {}).get('track_id')


def active_other(path,target,states=None):
    if not target or target not in radio.all_rooms(path):return None
    # Same grouped stream is not a foreign session. Prefer a deterministic
    # existing source if more than one independent radio is playing.
    candidates=[]
    for room,state in (radio.states(path) if states is None else states).items():
        if room==target:continue
        if state and state.get('playing') is True and target not in members(state):
            candidates.append(state)
    return next((state for state in candidates if any(capabilities(path,state,target))),next(iter(candidates),None))


def capabilities(path,state,target):
    if state and state.get('radio_backend') in ('radio_browser','ard_sounds_ha'):
        from curnt.services import ha_radio
        return ha_radio.capabilities(path,state,target)
    if not target or not native(state) or not state.get('playing') or not identity(state):return False,None
    source=state.get('source');rooms=set(radio.known_rooms(path))
    if source not in rooms or target not in rooms:return False,None
    if state.get('radio_backend')=='radio_browser_native':
        enabled=rb.enabled(path)
        startable=enabled and any(row.get('id')==identity(state) for row in rb.rows(path))
    elif state.get('radio_backend')=='ard_sounds_native':
        from curnt.services import ard_sounds as ard
        enabled=ard.enabled(path)
        row=ard.row_for(path,identity(state)) if enabled else None
        startable=bool(row and row['start']-600<=time.time()<row['end'])
    else:
        enabled=radio.enabled(path);startable=enabled
    if not enabled:return False,None
    group=members(state)
    if target in group:
        return False,'leave' if len(group)>1 else None
    if source==target:return False,None
    # Actual zone membership/idle transport is revalidated only on explicit
    # action. No additional getZones polling in the ordinary status path.
    return bool(startable and len(group)==1),'join'


def project(path,key,state,target):
    takeover,action=capabilities(path,state,target)
    with _LOCK:
        result=_RESULTS.get(key)
        status=result[2] if result and result[1]==target and (result[2]=='pending' or time.monotonic()-result[0]<120) else None
        if _JOB is not None:takeover=False;action=None
    return {**{k:v for k,v in state.items() if k not in ('ha_output','ha_peers')},'sources':radio.all_rooms(path),'radio_can_takeover':takeover,
            'raumfeld_action':action,'raumfeld_job':status,'radio_job_action':result[3] if status else None}


def busy():
    with _LOCK:return _JOB is not None


def _zone(snapshot, rooms):
    matches=[z for z in snapshot['zones'] if set(live.names(z))==set(rooms)]
    if len(matches)!=1 or not radio.UUID.fullmatch(matches[0]['udn'] or ''):raise ValueError('Raumfeld source zone missing or ambiguous')
    return matches[0]


def _room(snapshot,target):
    matches=[(r,None) for r in snapshot['unassigned'] if r['name']==target]
    matches += [(r,z) for z in snapshot['zones'] for r in z['rooms'] if r['name']==target]
    if len(matches)!=1 or not radio.UUID.fullmatch(matches[0][0]['udn'] or ''):raise ValueError('Raumfeld target missing or ambiguous')
    return matches[0]


def _live(path,room):
    loc=radio.renderer_for(path,room,True)
    if not loc:raise RuntimeError('Logical radio renderer unavailable')
    return loc,radio.read_state(loc,room,path)


def _same(current,expected):
    return bool(native(current) and current.get('playing') is True and identity(current)==identity(expected)
                and current.get('track_id')==expected.get('track_id'))


def _target_idle(path,snapshot,target):
    room,zone=_room(snapshot,target)
    if zone is not None:
        if len(zone['rooms'])!=1:raise ValueError('Target belongs to another group')
        loc=radio.renderer_for(path,target,True)
        if not loc or radio._transport(loc)('GetTransportInfo').get('CurrentTransportState') not in _IDLE:
            raise ValueError('Target playback active or unknown')
    elif 'active' in room.get('spotify',[]):
        # Unassigned Spotify Connect room can still be playing; refuse until
        # its physical renderer is verified idle using the existing resolver.
        resolver=live.TransportResolver(path)
        ids=room.get('renderers',[])
        if len(ids)!=1:raise ValueError('Target Spotify renderer ambiguous')
        location=resolver.index(radio.audio.cached_speakers(path)).get(ids[0].lower())
        if not location or resolver.read(location) not in _IDLE:raise ValueError('Target Spotify playback active or unknown')
    return room,zone


def _confirmed(path,room,expected):
    try:
        loc,current=_live(path,room)
        if _same(current,expected):return loc
    except (OSError,RuntimeError,ValueError):pass
    return None


def _operate(path,source,target,expected,action):
    # One explicit job, no repeated mutation on timeout. Verify source and
    # target against current zone membership before changing anything.
    with radio._WRITE:
        takeover,group_action=capabilities(path,expected,target)
        if (action=='takeover' and not takeover) or (action in ('join','leave') and group_action!=action):raise ValueError('Radio integration or target changed')
        srv=radio.server(path)
        client=live.ZoneClient(urlsplit(srv[1]).hostname)
        snapshot=client.snapshot()
        group=members(expected)
        zone=_zone(snapshot,group)
        loc,current=_live(path,source)
        if not _same(current,expected):raise ValueError('Radio playback changed')
        if action=='leave':
            if target not in group or len(group)<2:raise ValueError('No group to leave')
            room,_=_room(snapshot,target)
            if client.snapshot()!=snapshot:raise ValueError('Room membership changed')
            client.write('dropRoomJob',roomUDN=room['udn'])
            radio.topology_changed(path)
            remaining=tuple(r for r in group if r!=target)
            def detached():
                current=client.snapshot()
                return live.group_confirm(current,remaining) and any(r['udn']==room['udn'] for r in current['unassigned'])
            live.wait_for(detached,timeout=10)
            radio.topology_changed(path)
            live.wait_for(lambda: _confirmed(path,remaining[0],expected),timeout=10)
            return
        if target in group:raise ValueError('Already in playback group')
        room,target_zone=_target_idle(path,snapshot,target)
        if client.snapshot()!=snapshot:raise ValueError('Room membership changed')
        if action=='join':
            if target_zone is not None:
                client.write('dropRoomJob',roomUDN=room['udn'])
                radio.topology_changed(path)
                live.wait_for(lambda:any(r['udn']==room['udn'] for r in client.snapshot()['unassigned']),timeout=8)
            after=client.snapshot()
            if _zone(after,group)['udn']!=zone['udn'] or not any(r['udn']==room['udn'] for r in after['unassigned']):raise ValueError('Room membership changed')
            if not _same(_live(path,source)[1],expected):raise ValueError('Radio playback changed')
            client.write('connectRoomsToZone',zoneUDN=zone['udn'],roomUDNs=room['udn'])
            radio.topology_changed(path)
            live.wait_for(lambda:live.group_confirm(client.snapshot(),group+(target,)),timeout=12)
            radio.topology_changed(path)
            live.wait_for(lambda:_confirmed(path,target,expected),timeout=12)
            return
        if action!='takeover' or len(group)!=1:raise ValueError('Invalid radio takeover')
        # Start using only the configured provider and advertised favorites.
        # Never pass a client-supplied stream URL to a renderer.
        sid=identity(current)
        if current.get('radio_backend')=='radio_browser_native':
            if not rb.enabled(path):raise ValueError('Radio Browser disabled')
            radio._start_stream(path,target,sid)
        elif current.get('radio_backend')=='ard_sounds_native':
            radio._start_ard(path,target,sid)
        else:
            if not radio.enabled(path):raise ValueError('TuneIn disabled')
            favorites=radio.favorites(path)
            matches=[row['id'] for row in favorites if row['id']==sid or row.get('name')==current.get('title')]
            if len(matches)!=1:raise ValueError('TuneIn favorite unavailable or ambiguous')
            radio._start(path,target,matches[0])
        # Station IDs can be canonicalized differently by TuneIn; require a
        # matching native provider and station identity, or exact station name
        # for the explicitly resolved TuneIn favorite only.
        def target_playing():
            try:
                _,s=_live(path,target)
                return native(s) and s.get('playing') is True and s.get('radio_backend')==current.get('radio_backend') and (identity(s)==sid or
                    (current.get('radio_backend') is None and s.get('radio_backend') is None and s.get('title')==current.get('title')))
            except (OSError,RuntimeError,ValueError):return False
        live.wait_for(target_playing,timeout=12)
        # Never stop the source if it has switched or joined another zone.
        after=client.snapshot()
        if _zone(after,(source,))['udn']!=zone['udn']:raise ValueError('Source zone changed')
        loc,current=_live(path,source)
        if not _same(current,expected):raise ValueError('Source playback changed; not stopped')
        radio._transport(loc)('Stop')
        radio.invalidate(path,source)
        radio.invalidate(path,target)
        live.wait_for(lambda:radio._transport(loc)('GetTransportInfo').get('CurrentTransportState') in _IDLE,timeout=8)


def start(path,key,source,target,station,action,*,private=None):
    global _JOB
    # A client may supply a group label on leave; the local cache is indexed
    # by physical room and the actual members are verified by the job.
    if action=='leave':state=radio.state(path,target)
    else:
        states=radio.states(path)
        state=states.get(source)
        if state is None:
            state=next((s for s in states.values() if s and s.get('actual_source')==source),None)
    if not state or identity(state)!=station or source not in (state.get('source'),state.get('actual_source')):raise ValueError('Radio playback changed; refresh')
    takeover,group_action=capabilities(path,state,target)
    if (action=='takeover' and not takeover) or (action in ('join','leave') and group_action!=action):raise ValueError('Radio action unavailable')
    with _LOCK:
        if _JOB is not None or live.busy():raise ValueError('Group or radio action already running')
        _JOB=key;_RESULTS[key]=(time.monotonic(),target,'pending',action)
    def run():
        global _JOB
        result='failed'
        try:
            if state.get('radio_backend') in ('radio_browser','ard_sounds_ha'):
                from curnt.services import ha_radio
                ha_radio.operate(path,state['source'],target,state,action,private or {})
            else:_operate(path,state['source'],target,state,action)
            result='done'
        except Exception:
            LOG.exception('Radio %s failed; no automatic retry',action)
            if action in ('join','leave') and native(state):radio.topology_changed(path)
        finally:
            with _LOCK:
                _RESULTS[key]=(time.monotonic(),target,result,action);_JOB=None
    threading.Thread(target=run,daemon=True,name='radio-handoff').start()
    return {'accepted':True,'confirmed':False,'action':action,'target':target}
