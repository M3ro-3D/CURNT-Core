"""Native Raumfeld TuneIn favourites. Only discovered, local Raumfeld endpoints.
No TuneIn credentials, stream proxy, or Spotify group/mode changes.
"""
import logging
import json
import re
import socket
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, urlsplit, urljoin
from curnt.services import tufty_timer_audio as audio
from curnt.services.raumfeld_live import ZoneClient

LOG = logging.getLogger(__name__)
RADIO_CLASS = 'object.item.audioItem.audioBroadcast.radio'
FAV = '0/Favorites/MyFavorites'
UUID = re.compile(r'uuid:[0-9a-fA-F-]{36}\Z')
FAV_ID = re.compile(r'0/Favorites/MyFavorites/[0-9]+\Z')
STATION = re.compile(r'0/RadioTime/Search/s-(s[0-9]+)\Z')
LOGO = re.compile(r'https?://cdn-profiles\.tunein\.com/s[0-9]+/images/[A-Za-z0-9_.-]+(?:\?t=[0-9]+)?\Z')
_LOCK = threading.RLock()
_WRITE = threading.Lock()
_SERVERS = {}
_RENDERERS = {}
_FAVS = {}
_STATES = {}
_BUSY = set()
_GENERATION = {}
_LAST_SCAN = {}
_DISCOVERY_LOCK = threading.Lock()
_TRANSPORTS = {}


def enabled(path):
    from curnt.services.raumfeld_multiroom import path_for
    try:
        doc=json.loads(path_for(path).read_text())
        return doc.get('raumfeld_radio',doc.get('raumfeld_multiroom',False)) is True
    except (OSError,ValueError,AttributeError):return False

def save_options(path,radio,artwork):
    from curnt.services import badgeware
    from curnt.atomic_io import atomic_write_json
    from curnt.services.raumfeld_multiroom import path_for
    file=path_for(path)
    with badgeware.locked(file) as doc:
        if radio is not None:doc['raumfeld_radio']=bool(radio)
        if artwork is not None:doc['radio_album_art']=bool(artwork)
        atomic_write_json(file,doc,mode=0o600)

def artwork_enabled(path):
    from curnt.services.raumfeld_multiroom import path_for
    try:return json.loads(path_for(path).read_text()).get('radio_album_art') is True
    except (OSError,ValueError,AttributeError):return False

def known_rooms(path):
    names = {s['name'][8:] if s['name'].startswith('Speaker ') else s['name']
             for s in audio.cached_speakers(path)}
    return sorted(n for n in names if n and ',' not in n)


def all_rooms(path):
    from curnt.services import radio_browser
    return sorted(set(known_rooms(path) if enabled(path) else []) | set(radio_browser.targets(path)))


def available(path, target):
    return bool(enabled(path) and target and target in known_rooms(path))


def native_available(path,target):
    from curnt.services import radio_browser
    return available(path,target) or target in radio_browser.native_rooms(path)


def xml(raw):
    if len(raw) > audio.MAX_DESCRIPTION or ('<!' in raw if isinstance(raw,str) else b'<!' in raw):
        raise ValueError('Unsafe Raumfeld XML')
    try: return ET.fromstring(raw)
    except ET.ParseError as exc: raise ValueError('Invalid Raumfeld XML') from exc


def service_from_description(location, prefix):
    location = audio.validate_location(location)
    root = xml(audio._safe_open(location, timeout=2))
    device = root.find('.//{*}device')
    if device is None or not any(v in (device.findtext('{*}manufacturer') or '').lower() for v in ('raumfeld','teufel')):
        raise ValueError('Not a Raumfeld device')
    for node in device.findall('.//{*}service'):
        kind = node.findtext('{*}serviceType') or ''
        if kind.startswith(prefix):
            control = audio.validate_location(urljoin(location, node.findtext('{*}controlURL') or ''))
            if urlsplit(control).netloc != urlsplit(location).netloc: raise ValueError('Unsafe control origin')
            return device.findtext('{*}UDN'), control, kind
    raise ValueError('Service unavailable')


def find_servers(path):
    # Only hosts previously registered via the existing Raumfeld discovery.
    hosts = {urlsplit(s['location']).hostname for s in audio.cached_speakers(path)}
    if not hosts: return []
    st = 'urn:schemas-upnp-org:device:MediaServer:1'
    req = ('M-SEARCH * HTTP/1.1\r\nHOST:239.255.255.250:1900\r\nMAN:"ssdp:discover"\r\nMX:1\r\nST:'+st+'\r\n\r\n').encode()
    urls = set()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(.2);sock.sendto(req,('239.255.255.250',1900));end=time.monotonic()+2
        while time.monotonic()<end and len(urls)<10:
            try: raw, addr=sock.recvfrom(8192)
            except socket.timeout: continue
            if addr[0] not in hosts: continue
            for line in raw.decode('latin-1').splitlines():
                k,_,v=line.partition(':')
                if k.lower()=='location':
                    try:
                        loc=audio.validate_location(v.strip())
                        if urlsplit(loc).hostname==addr[0]: urls.add(loc)
                    except ValueError: pass
    found=[]
    for url in sorted(urls):
        try:
            udn, control, kind = service_from_description(url,'urn:schemas-upnp-org:service:ContentDirectory:')
            if UUID.fullmatch(udn or ''): found.append((udn,control,kind))
        except (ValueError,OSError): continue
    return list(dict.fromkeys(found))


def server(path, fresh=False):
    key=str(path)
    with _LOCK: hit=_SERVERS.get(key)
    if not fresh and hit and time.monotonic()-hit[0]<300: return hit[1]
    found=find_servers(path)
    if len(found)!=1: raise ValueError('Raumfeld media server unavailable or ambiguous')
    with _LOCK: _SERVERS[key]=(time.monotonic(),found[0])
    return found[0]


def browse(srv, oid, flag='BrowseDirectChildren', start=0, count=30):
    _, control, kind=srv
    result=audio.soap(control,kind,'Browse',(('ObjectID',oid),('BrowseFlag',flag),('Filter','*'),('StartingIndex',start),('RequestedCount',count),('SortCriteria','')))
    return xml(result.get('Result','')),result


def favorites(path, fresh=False):
    key=str(path)
    with _LOCK: hit=_FAVS.get(key)
    if not fresh and hit and time.monotonic()-hit[0]<(60 if hit[1] else 10): return hit[1]
    for attempt in range(2):
        try:
            srv=server(path,fresh=bool(attempt));rows=[];seen=set();start=0
            while start<300:
                root, response=browse(srv,FAV,start=start)
                for item in root:
                    oid=item.get('id','');name=item.findtext('{*}title') or ''
                    if (FAV_ID.fullmatch(oid) and name and oid not in seen and item.findtext('{*}class')==RADIO_CLASS):
                        seen.add(oid);rows.append({'id':oid,'name':name,'media_type':'radio'})
                returned=int(response.get('NumberReturned',len(root)))
                if returned<=0 or start+returned>=int(response.get('TotalMatches',start+returned)):break
                start+=returned
            with _LOCK:_FAVS[key]=(time.monotonic(),rows)
            return rows
        except (OSError,ValueError,RuntimeError):
            if attempt: raise
    raise RuntimeError('Raumfeld favourites unavailable')


def renderer_for(path,target,fresh=False):
    # Never use "Speaker <room>" as an AVTransport logical zone.
    if not native_available(path,target):raise ValueError('Raumfeld room unavailable')
    key=(str(path),target)
    with _LOCK:hit=_RENDERERS.get(key)
    if not fresh and hit and time.monotonic()-hit[0]<(60 if hit[1] else 15):return hit[1]
    # One inventory per master, even when several E-Inks/remotes use it.
    with _DISCOVERY_LOCK:
        with _LOCK: hit=_RENDERERS.get(key);scan=_LAST_SCAN.get(str(path),-1000)
        if hit and time.monotonic()-scan < (2 if fresh else 15):return hit[1]
        found=audio.discover(timeout=2)
        if not found:raise RuntimeError('Raumfeld discovery unavailable')
        hosts={urlsplit(s['location']).hostname for s in audio.cached_speakers(path)}
        stamp=time.monotonic()
        with _LOCK:
            for room in known_rooms(path):
                matches={s['location'] for s in found if s['name']==room and urlsplit(s['location']).hostname in hosts}
                _RENDERERS[(str(path),room)]=(stamp,next(iter(matches)) if len(matches)==1 else None)
            _LAST_SCAN[str(path)]=stamp
            return _RENDERERS.get(key,(stamp,None))[1]


def _radio_metadata(data):
    value=data.get('CurrentURIMetaData') or data.get('TrackMetaData') or ''
    root=xml(value) if value else None
    if root is None:return None
    item=root.find('.//{*}item')
    return item if item is not None and item.findtext('{*}class')==RADIO_CLASS else None


def _transport(location):
    with _LOCK:hit=_TRANSPORTS.get(location)
    if hit is None or time.monotonic()-hit[0]>=60:
        control,kind=audio.renderer(location)
        with _LOCK:
            if len(_TRANSPORTS)>=40:_TRANSPORTS.clear()
            _TRANSPORTS[location]=(time.monotonic(),control,kind)
    else:_,control,kind=hit
    def call(action,params=()):
        try:return audio.soap(control,kind,action,(('InstanceID',0),)+tuple(params))
        except (OSError,ValueError,RuntimeError,ET.ParseError):
            with _LOCK:_TRANSPORTS.pop(location,None)
            raise
    return call


def _volume(location, value=None):
    _,control,kind=service_from_description(location,'urn:schemas-upnp-org:service:RenderingControl:')
    params=(('InstanceID',0),('Channel','Master'))
    if value is not None:
        if type(value) is not int or not 0<=value<=100:raise ValueError('Invalid volume')
        audio.soap(control,kind,'SetVolume',params+(('DesiredVolume',value),));return value
    n=int(audio.soap(control,kind,'GetVolume',params)['CurrentVolume'])
    if not 0<=n<=100:raise ValueError('Invalid volume response')
    return n


def _native_stream_state(path, location, target, call, media):
    from curnt.services import radio_browser as rb
    # The renderer's explicit station ID is independent of the local source toggle.
    try:item=_radio_metadata(media)
    except ValueError:item=None
    sid=item.get('id','') if item is not None else ''
    uri=media.get('CurrentURI') or ''
    if rb.valid_id(sid) and urlsplit(uri).scheme in ('http','https'):
        row=rb.observed_station(path,sid)
        if not row:
            # dc:title is rewritten by Raumfeld from the live ICY metadata.
            # Never mistake it for the station name. New starts also send a description.
            name=(item.findtext('{*}description') or '').strip()[:120] or 'Radio Browser'
            row={'id':sid,'name':name,'url':uri,'logo':''}
    else:
        # Legacy renderers may discard the item ID. Exact local URL is the fallback.
        matches=[row for row in rb.rows(path) if row.get('url')==uri]
        if len(matches)!=1:return None
        row=matches[0]
    status=call('GetTransportInfo').get('CurrentTransportState')
    states={'PLAYING':'playing','STOPPED':'paused','PAUSED_PLAYBACK':'paused','TRANSITIONING':'buffering'}
    if status not in states:return None
    position=call('GetPositionInfo') if status=='PLAYING' else {}
    title=artist=''
    try:
        raw=position.get('TrackMetaData') or media.get('CurrentURIMetaData') or ''
        item=xml(raw).find('.//{*}item') if raw else None
        if item is not None:
            title=item.findtext('{*}title') or ''
            artist=item.findtext('{*}artist') or item.findtext('{*}creator') or ''
    except ValueError:pass
    try:volume=_volume(location)
    except (OSError,ValueError,RuntimeError,KeyError):volume=None
    state=rb.project_station(target,{'state':states[status], 'attributes':{'media_content_id':uri,'media_title':title,'media_artist':artist,'volume_level':volume/100 if volume is not None else None,'supported_features':4}},row)
    if state:state['radio_backend']='radio_browser_native'
    return state


def read_state(location,target,path=None):
    call=_transport(location)
    media=call('GetMediaInfo')
    if path is not None:
        direct=_native_stream_state(path,location,target,call,media)
        if direct is not None:return direct
    item=_radio_metadata(media)
    if item is None:return None
    if path is not None:
        from curnt.services import radio_browser as rb
        oid=item.get('id','')
        if rb.valid_id(oid):return None
        # Observe explicit TuneIn identities even if starting TuneIn is disabled.
        if not enabled(path) and not (FAV_ID.fullmatch(oid) or STATION.fullmatch(oid) or item.findtext('{*}section')=='RadioTime'):return None
    status=call('GetTransportInfo').get('CurrentTransportState')
    if status not in ('PLAYING','STOPPED','PAUSED_PLAYBACK','TRANSITIONING'):return None
    position=call('GetPositionInfo') if status=='PLAYING' else {}
    track=_radio_metadata(position)
    station=item.findtext('{*}title') or 'TuneIn'
    title=track.findtext('{*}title') if track is not None else ''
    logo=(track.findtext('{*}albumArtURI') if track is not None else None) or item.findtext('{*}albumArtURI') or ''
    logo=logo.replace('http://','https://',1) if LOGO.fullmatch(logo) else ''
    try:volume=_volume(location)
    except (OSError,ValueError,RuntimeError,KeyError):volume=None
    # Stable station identity, independent of the current song.
    return {'audio_source':'radio','source':target,'sources':[target], 'playing':status=='PLAYING',
            'ha_state':{'PLAYING':'playing','STOPPED':'paused','PAUSED_PLAYBACK':'paused','TRANSITIONING':'buffering'}[status],
            'title':station,'artist':title if title!=station else '', 'album':'TuneIn','cover_reference':logo,'station_logo':logo,
            'track_id':media.get('CurrentURI') or item.get('id',''), 'radio_station_id':item.get('id',''),
            'position':None,'duration':None,'can_shuffle':False,'can_repeat':False,'shuffle':None,'repeat':None,
            'volume':volume,'can_volume':volume is not None,'resume_available':False,'next_sample_in_seconds':5,
            'raumfeld_action':None,'raumfeld_job':None}


def _refresh(path,target,key,generation):
    state=None;success=False
    try:
        loc=renderer_for(path,target)
        if loc:
            try:state=read_state(loc,target,path)
            except (OSError,ValueError,RuntimeError,ET.ParseError):
                loc=renderer_for(path,target,True)
                if loc:state=read_state(loc,target,path)
                else:return
        success=True
    except (OSError,ValueError,RuntimeError,ET.ParseError,KeyError):pass
    finally:
        with _LOCK:
            if success and _GENERATION.get(key,0)==generation:_STATES[key]=(time.monotonic(),state)
            _BUSY.discard(key)


def snapshot_path(path):
    from curnt.services.spotify_runtime import runtime_dir
    return runtime_dir(path) / 'raumfeld_radio_state.json'


def shared_samples(path):
    try:
        data=json.loads(snapshot_path(path).read_text())
        if not isinstance(data,dict):return {}
        return {room:(entry[0],entry[1]) for room,entry in data.items()
                if isinstance(entry,list) and len(entry)==2 and type(entry[0]) in (int,float)
                and 0<=time.monotonic()-entry[0]<20 and (entry[1] is None or isinstance(entry[1],dict))}
    except (OSError,ValueError,TypeError):return {}


def state(path,target):
    # The running Master is the sole periodic reader; web requests reuse its
    # runtime snapshot. A freshly acknowledged write may have a newer sample.
    if target not in all_rooms(path):return None
    key=(str(path),target)
    hit=shared_samples(path).get(target)
    with _LOCK:local=_STATES.get(key)
    if local and (hit is None or local[0]>hit[0]):hit=local
    return hit[1] if hit and 0<=time.monotonic()-hit[0]<20 else None


def sampled(path,target):
    # Unknown must not be interpreted as confirmed idle by power management.
    hit=shared_samples(path).get(target)
    with _LOCK:local=_STATES.get((str(path),target))
    if local and (hit is None or local[0]>hit[0]):hit=local
    return bool(hit and 0<=time.monotonic()-hit[0]<20)


class RadioStateSource:
    """One master-owned poller, shared by E-Ink and both Badgeware clients."""
    def __init__(self,path,ha=None):
        self.ha=ha
        self.path=Path(path);self._stop=threading.Event();self._thread=None
        self._states={};self._listeners=[];self._lock=threading.Lock()

    def get(self):
        with self._lock:return self._states.copy()

    def add_listener(self,callback):self._listeners.append(callback)

    @staticmethod
    def fingerprint(states):
        return {room:tuple(s.get(k) for k in ('playing','ha_state','title','artist','cover_reference','track_id')) for room,s in states.items()}

    def poll_once(self):
        from curnt.atomic_io import atomic_write_json
        from curnt.services import radio_browser
        rooms=known_rooms(self.path) if enabled(self.path) or radio_browser.enabled(self.path) else []
        samples={}
        for room in rooms:
            key=(str(self.path),room)
            with _LOCK:
                hit=_STATES.get(key)
                if (not hit or time.monotonic()-hit[0]>=5) and key not in _BUSY:
                    _BUSY.add(key);threading.Thread(target=_refresh,args=(self.path,room,key,_GENERATION.get(key,0)),daemon=True).start()
                if hit and 0<=time.monotonic()-hit[0]<20:samples[room]=hit
        from curnt.services import radio_browser
        # HA is already subscribed by the Master; no new periodic HA reads.
        for room,hit in radio_browser.samples(self.path,self.ha).items():
            if (samples.get(room,(None,None))[1] or {}).get("radio_backend")=="radio_browser_native":continue
            if room not in samples or (hit[1] is not None and (hit[1].get("playing") or not (samples[room][1] or {}).get("playing"))):samples[room]=hit
        from curnt.services.radio_artwork import request, split, easter_cover, clear_pending, search_parts, set_active
        external_art=bool((rooms or radio_browser.configured(self.path)) and artwork_enabled(self.path))
        if external_art:
            set_active(value.get('artist','') for _,value in samples.values()
                       if value and value.get('playing') and search_parts(value.get('artist',''),value.get('title')))
        else:clear_pending()
        for room,(stamp,value) in list(samples.items()):
            if value and value.get('playing'):
                text=value.get('artist',''); pair=split(text)
                ref=easter_cover(*pair) if pair else None
                if not ref and external_art and search_parts(text,value.get('title')):ref=request(text)
                if ref:samples[room]=(stamp,{**value,'cover_reference':ref})
        try:
            path=snapshot_path(self.path);atomic_write_json(path,samples,mode=0o600)
        except OSError:LOG.debug('Radio runtime snapshot unavailable',exc_info=True)
        states={room:hit[1] for room,hit in samples.items() if hit[1] is not None}
        with self._lock:old=self._states;self._states=states
        if self.fingerprint(old)!=self.fingerprint(states):
            for listener in tuple(self._listeners):
                try:listener(old,states)
                except Exception:LOG.exception('Radio state listener failed')
        return 2 if rooms or radio_browser.configured(self.path) else 15

    def start(self):
        if self._thread and self._thread.is_alive():return
        self._stop.clear()
        try:snapshot_path(self.path).unlink(missing_ok=True)
        except OSError:pass
        def run():
            while not self._stop.is_set():
                try:wait=self.poll_once()
                except Exception:LOG.exception('Radio polling failed');wait=15
                self._stop.wait(wait)
        self._thread=threading.Thread(target=run,name='raumfeld-radio-source',daemon=True);self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:self._thread.join(timeout=3)
        try:snapshot_path(self.path).unlink(missing_ok=True)
        except OSError:pass


def invalidate(path,target):
    if not target:return
    key=(str(path),target)
    with _LOCK:
        _GENERATION[key]=_GENERATION.get(key,0)+1;_STATES[key]=(time.monotonic(),None)


def _remember(path,target,loc):
    try: result=read_state(loc,target,path)
    except (OSError,ValueError,RuntimeError):return
    key=(str(path),target)
    with _LOCK:
        _GENERATION[key]=_GENERATION.get(key,0)+1;_STATES[key]=(time.monotonic(),result)


def _single_room_renderer(path,target,srv):
    loc=renderer_for(path,target,True)
    client=ZoneClient(urlsplit(srv[1]).hostname)
    zones=client.snapshot()
    rooms=[r for r in zones['unassigned'] if r['name']==target]
    assigned=[z for z in zones['zones'] if any(r['name']==target for r in z['rooms'])]
    if assigned:
        if len(assigned)!=1 or len(assigned[0]['rooms'])!=1 or rooms:raise ValueError('Radio group control not enabled')
        if not loc:raise ValueError('Logical Raumfeld renderer unavailable')
        return loc
    if len(rooms)!=1 or not UUID.fullmatch(rooms[0]['udn']):raise ValueError('Raumfeld room unavailable or ambiguous')
    # Explicit start only: create a single-room zone without changing Spotify mode
    # or touching any other zone. This idle-room case still needs hardware QA.
    client.write('connectRoomsToZone',roomUDNs=rooms[0]['udn'])
    end=time.monotonic()+8
    while time.monotonic()<end:
        loc=renderer_for(path,target,True)
        if loc:return loc
        time.sleep(.25)
    raise RuntimeError('Logical Raumfeld renderer unavailable after zone creation')


def _start(path,target,oid):
    if not FAV_ID.fullmatch(str(oid or '')) or oid not in {r['id'] for r in favorites(path,fresh=True)}:
        raise ValueError('Radio favourite not advertised')
    srv=server(path);root,response=browse(srv,oid,'BrowseMetadata',count=1)
    item=root.find('.//{*}item')
    if item is None or item.findtext('{*}class')!=RADIO_CLASS:raise ValueError('Not a radio favourite')
    # Preserve the server's original DIDL, including Raumfeld-specific metadata.
    metadata=response['Result']
    uri='dlna-playsingle://'+quote(srv[0],safe='')+'?sid='+quote('urn:upnp-org:serviceId:ContentDirectory',safe='')+'&iid='+quote(oid,safe='')
    loc=_single_room_renderer(path,target,srv)
    call=_transport(loc)
    call('SetAVTransportURI',(('CurrentURI',uri),('CurrentURIMetaData',metadata)))
    call('Play',(('Speed',1),))
    _remember(path,target,loc)
    return {'accepted':True,'confirmed':False}


def play(path,target,oid):
    if not available(path,target):raise ValueError('Raumfeld radio unavailable for room')
    with _WRITE:return _start(path,target,oid)


def _start_stream(path,target,sid):
    from curnt.services import radio_browser as rb
    row=next((x for x in rb.rows(path) if x.get('id')==sid),None)
    if not row or target not in rb.native_rooms(path):raise ValueError('Radio station or room not configured')
    rb._public(row['url'])
    # Standard UPnP radio DIDL, no TuneIn object or service required.
    didl=ET.Element('DIDL-Lite',{'xmlns':'urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/','xmlns:dc':'http://purl.org/dc/elements/1.1/','xmlns:upnp':'urn:schemas-upnp-org:metadata-1-0/upnp/'})
    item=ET.SubElement(didl,'item',{'id':sid,'parentID':'0','restricted':'1'})
    ET.SubElement(item,'dc:title').text=row['name']
    ET.SubElement(item,'dc:description').text=row['name']
    ET.SubElement(item,'upnp:class').text=RADIO_CLASS
    mime={'MP3':'audio/mpeg','AAC':'audio/aac','AAC+':'audio/aac','OGG':'audio/ogg','FLAC':'audio/flac'}.get(str(row.get('codec','')).upper(),'audio/mpeg')
    ET.SubElement(item,'res',{'protocolInfo':'http-get:*:'+mime+':*'}).text=row['url']
    loc=_single_room_renderer(path,target,server(path))
    call=_transport(loc)
    call('SetAVTransportURI',(('CurrentURI',row['url']),('CurrentURIMetaData',ET.tostring(didl,encoding='unicode'))))
    call('Play',(('Speed',1),))
    # The master poller confirms actual playback; no synchronous SOAP readback
    # in the HTTP command path (the write may already have succeeded).
    invalidate(path,target)
    return {'accepted':True,'confirmed':False}


def play_stream(path,target,sid):
    with _WRITE:return _start_stream(path,target,sid)


def command(path,target,action,value=None):
    if not native_available(path,target):raise ValueError('Raumfeld radio unavailable for room')
    with _WRITE:
        loc=renderer_for(path,target)
        if not loc:raise ValueError('Logical Raumfeld renderer unavailable')
        current=read_state(loc,target,path)
        if not current:raise ValueError('Audio source changed')
        call=_transport(loc)
        if action=='toggle':action='pause' if current['playing'] else 'play'
        if action=='pause':call('Stop')
        elif action=='play':call('Play',(('Speed',1),))
        elif action=='volume':_volume(loc,value)
        elif action in ('previous','next'):
            if current.get('radio_backend')=='radio_browser_native':
                from curnt.services import radio_browser as rb
                ids=[r['id'] for r in rb.rows(path)]
                if not rb.enabled(path) or current['radio_station_id'] not in ids:raise ValueError('Radio favorites unavailable')
                i=ids.index(current['radio_station_id'])
                return _start_stream(path,target,ids[(i+(1 if action=='next' else -1))%len(ids)])
            if not enabled(path):raise ValueError('TuneIn favorites unavailable')
            rows=favorites(path)
            if not rows:raise ValueError('No radio favourites')
            # CurrentURI may be canonical TuneIn ID or favourite ID. Resolve
            # by displayed station name if unambiguous (no positional guessing).
            matches=[i for i,row in enumerate(rows) if row['name']==current['title']]
            if len(matches)!=1:raise ValueError('Current station not in favourites')
            return _start(path,target,rows[(matches[0]+(1 if action=='next' else -1))%len(rows)]['id'])
        else:raise ValueError('Command not supported for radio')
        _remember(path,target,loc)
        return {'accepted':True,'confirmed':False}
