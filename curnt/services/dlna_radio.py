"""Experimental direct radio output. Only explicitly started, identified streams
are controlled. No grouping or takeover guesses; no native Raumfeld calls."""
import json
import secrets
import threading
import time
from xml.etree.ElementTree import ParseError as ETError
from pathlib import Path
from html import escape
from curnt.atomic_io import atomic_write_json
from curnt.services import dlna_audio as dlna, radio_browser as rb, ard_sounds as ard

_LOCK=threading.RLock()
_WRITE=threading.RLock()
_CACHE={}
_ERRORS={}
_BUSY=set()
INSTANCE=(('InstanceID',0),)
ARD_BACKEND='ard_sounds_dlna'
RB_BACKEND='radio_browser_dlna'


def targets(path,football=False):
    return dlna.targets(path) if (ard.enabled(path) if football else rb.enabled(path)) else {}


def sessions_path(path):
    from curnt.services.spotify_runtime import runtime_dir
    return runtime_dir(path)/'dlna_radio_sessions.json'


def sessions(path):
    try:
        data=json.loads(sessions_path(path).read_text());return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}


def av(d,action,args=()):return dlna.call(d,'AVTransport',action,INSTANCE+args)


def volume(d,value=None):
    args=INSTANCE+(('Channel','Master'),)
    if value is None:return int(dlna.call(d,'RenderingControl','GetVolume',args)['CurrentVolume'])
    if type(value) is not int or not 0<=value<=100:raise ValueError('Invalid volume')
    dlna.call(d,'RenderingControl','SetVolume',args+(('DesiredVolume',value),))


def row_for(path,sid):
    return rb.playable_station(path,sid)


def start(path,room,sid,private=None):
    from curnt.services import badgeware, speaker_power
    record=targets(path,ard.valid_id(sid)).get(room)
    if not record:raise ValueError('DLNA output unavailable')
    row=row_for(path,sid);rb._public(row['url'])
    binding=speaker_power.configured(badgeware.load(Path(path)/'tufty_music.json'),room)
    if not binding:
        speaker_power.clear_failure(path,room)
        return _start_now(path,room,sid,record,row)
    if record['udn']!=binding[1]['dlna']['udn']:raise ValueError('Renderer identity changed; rescan')
    if private is None:
        from curnt.web_setup import read_private
        private=read_private()
    candidate=[record];last_search=[-1000]
    def probe(deadline):
        def ready(r):
            try:
                d=dlna.device(r)
                st=av(d,'GetTransportInfo')
                if st.get('CurrentTransportState') in ('PLAYING','STOPPED','PAUSED_PLAYBACK','TRANSITIONING','NO_MEDIA_PRESENT') and st.get('CurrentTransportStatus','OK')=='OK':
                    return d
            except (OSError,ValueError,RuntimeError,KeyError,ETError):pass
            return None
        current=targets(path,ard.valid_id(sid)).get(room)
        if not current or current['udn']!=record['udn']:raise ValueError('DLNA assignment changed')
        d=ready(candidate[0])
        if d:return d
        # A powered renderer may acquire a new DHCP address. Target its UDN,
        # not all LAN devices, and verify its description and transport again.
        if deadline-time.monotonic()>5 and time.monotonic()-last_search[0]>=6:
            last_search[0]=time.monotonic()
            found=dlna.discover(timeout=1,udn=record['udn'])
            if len(found)==1 and found[0]['udn']==record['udn']:
                candidate[0]=found[0]
                d=ready(found[0])
                if d:dlna.remember(path,found[0]);return d
        return None
    def play(d,guard):
        current=targets(path,ard.valid_id(sid)).get(room)
        if not current or current['udn']!=record['udn']:raise ValueError('DLNA assignment changed')
        fresh=row_for(path,sid)
        if fresh['url']!=row['url']:raise ValueError('Radio station changed')
        return _start_now(path,room,sid,current,fresh,d,guard)
    return speaker_power.enqueue(path,room,sid,binding,private,probe,play)


def _start_now(path,room,sid,record,row,d=None,guard=lambda:None):
    with _WRITE:
        guard()
        if d is None:d=dlna.device(record)
        if d['udn']!=record['udn']:raise ValueError('Renderer identity changed; rescan')
        # Do not assume a generic renderer supports HTTPS, HLS or all codecs.
        codec=str(row.get('codec','MP3')).upper()
        mime={'MP3':'audio/mpeg','AAC':'audio/aac','OGG':'audio/ogg','FLAC':'audio/flac'}.get(codec,'audio/mpeg')
        meta=('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
              '<item id="'+escape(sid,quote=True)+'" parentID="0" restricted="1"><dc:title>'+escape(row['name'])+'</dc:title><upnp:class>object.item.audioItem.audioBroadcast</upnp:class><res protocolInfo="http-get:*:'+mime+':*">'+escape(row['url'])+'</res></item></DIDL-Lite>')
        av(d,'SetAVTransportURI',(('CurrentURI',row['url']),('CurrentURIMetaData',meta)))
        from curnt.services.raumfeld_live import wait_for
        def ready():
            guard()
            if av(d,'GetMediaInfo').get('CurrentURI')!=row['url']:return None
            info=av(d,'GetTransportInfo')
            if info.get('CurrentTransportStatus','OK')!='OK':raise RuntimeError('DLNA transport error')
            status=info.get('CurrentTransportState')
            return status if status in ('PLAYING','STOPPED','PAUSED_PLAYBACK') else None
        status=wait_for(ready,timeout=5,interval=.3,stage='DLNA URI readiness')
        guard()
        if status!='PLAYING':
            # Recheck once immediately before writing, never repeat an
            # uncertain command or restart an already playing renderer.
            latest=ready()
            if latest not in ('PLAYING','STOPPED','PAUSED_PLAYBACK'):raise ValueError('DLNA source changed')
            if latest!='PLAYING':av(d,'Play',(('Speed','1'),))
        data=sessions(path);data[room]={'id':sid,'url':row['url'],'name':row['name'],'udn':record['udn'],'end':row.get('end'),'league':row.get('league',''),'generation':secrets.token_hex(8)}
        atomic_write_json(sessions_path(path),data,mode=0o600)
        with _LOCK:_CACHE.pop((str(path),room),None);_ERRORS.pop((str(path),room),None)
        return {'accepted':True,'confirmed':False}


def observe(path,room,record,session):
    sid=session.get('id');is_ard=ard.valid_id(sid)
    if (is_ard and (not ard.enabled(path) or not session.get('end') or time.time()>=session['end'])) or (not is_ard and (not rb.enabled(path) or not rb.valid_id(sid))):return None
    if record['udn']!=session.get('udn'):return None
    d=dlna.device(record);media=av(d,'GetMediaInfo')
    if media.get('CurrentURI')!=session.get('url'):return None
    st=av(d,'GetTransportInfo').get('CurrentTransportState')
    state={'PLAYING':'playing','STOPPED':'paused','PAUSED_PLAYBACK':'paused','TRANSITIONING':'buffering'}.get(st)
    if not state:return None
    try:v=volume(d);v=v/100 if 0<=v<=100 else None
    except (OSError,ValueError,RuntimeError,KeyError,ETError):v=None
    row=session if is_ard else next((r for r in rb.rows(path) if r.get('id')==sid and r.get('url')==session['url']),None)
    if not row:return None
    result=rb.project_station(room,{'state':state,'attributes':{'volume_level':v,'supported_features':4 if v is not None else 0}},row,artwork=not is_ard)
    result['radio_backend']=ARD_BACKEND if is_ard else RB_BACKEND
    if is_ard:result.update(album='ARD Sounds',artist=session['league'])
    return result


def samples(path):
    # No discovery or extra traffic for existing native installations. Poll
    # only explicitly discovered outputs, at most one worker per output.
    if not (rb.enabled(path) or ard.enabled(path)):return {}
    records=dlna.targets(path)
    if not records:return {}
    from curnt.services import speaker_power
    data=sessions(path);result={};now=time.monotonic()
    def run(room,record,session,key):
        try:
            if session is None:
                # Verify reachability before reporting no CURNT-managed stream.
                state=av(dlna.device(record),'GetTransportInfo').get('CurrentTransportState')
                if state not in ('PLAYING','STOPPED','PAUSED_PLAYBACK','TRANSITIONING','NO_MEDIA_PRESENT','RECORDING','PAUSED_RECORDING'):
                    raise ValueError('DLNA transport status unavailable')
                value=None
            else:value=observe(path,room,record,session)
            with _LOCK:
                if sessions(path).get(room)==session or session is None:
                    _CACHE[key]=(time.monotonic(),value,session)
                    _ERRORS.pop(key,None)
        except (OSError,ValueError,RuntimeError,KeyError,ETError):
            with _LOCK:_ERRORS[key]=time.monotonic()
        finally:
            with _LOCK:_BUSY.discard(key)
    for room,record in records.items():
        if speaker_power.status(path,room).get('speaker_start')=='pending':continue
        session=data.get(room)
        if not isinstance(session,dict) or (ard.valid_id(session.get('id')) and (not ard.enabled(path) or time.time()>=(session.get('end') or 0))) or (not ard.valid_id(session.get('id')) and not rb.enabled(path)):session=None
        key=(str(path),room)
        with _LOCK:
            hit=_CACHE.get(key)
            if (not hit or hit[2]!=session or now-hit[0]>=(5 if session and hit[1] else 15)) and key not in _BUSY and len(_BUSY)<4 and now-_ERRORS.get(key,-1000)>=15:
                _BUSY.add(key);threading.Thread(target=run,args=(room,record,session,key),daemon=True).start()
            if hit and hit[2]==session and now-hit[0]<20:result[room]=hit[:2]
    return result


def command(path,room,action,value):
    from curnt.services import speaker_power
    if action=='pause' and speaker_power.cancel(path,room):return {'accepted':True,'confirmed':False}
    if speaker_power.status(path,room).get('speaker_start')=='pending':raise ValueError('Lautsprecher startet bereits. Bitte warten.')
    with _WRITE:
        session=sessions(path).get(room);record=dlna.targets(path).get(room)
        if not session or not record:raise ValueError('DLNA playback unavailable')
        current=observe(path,room,record,session)
        if not current:raise ValueError('Audio source changed; refresh playback')
        d=dlna.device(record)
        if av(d,'GetMediaInfo').get('CurrentURI')!=session['url']:raise ValueError('Audio source changed')
        if action=='toggle':action='pause' if current['playing'] else 'play'
        if action=='play':
            row=row_for(path,session['id']);rb._public(row['url']);return _start_now(path,room,session['id'],record,row,d)
        if action=='pause':av(d,'Stop')
        elif action=='volume' and current['can_volume']:volume(d,value)
        elif action in ('next','previous') and current['radio_backend']==RB_BACKEND:
            ids=[r['id'] for r in rb.rows(path)];i=ids.index(session['id']);sid=ids[(i+(1 if action=='next' else -1))%len(ids)];row=row_for(path,sid);rb._public(row['url']);return _start_now(path,room,sid,record,row,d)
        else:raise ValueError('Unsupported DLNA radio command')
        with _LOCK:_CACHE.pop((str(path),room),None)
        return {'accepted':True,'confirmed':False}
