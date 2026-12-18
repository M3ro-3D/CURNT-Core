"""Opt-in Raumfeld Spotify group control. LAN-only, verified commands, no blind retries."""
import re
import threading
import time
import logging
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, urlencode
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request
from curnt.services.tufty_timer_audio import _lan_ip, cached_speakers, MAX_DESCRIPTION, discover, renderer, soap, validate_location
from curnt.services.raumfeld_join import parse_zones
from curnt.services.raumfeld_multiroom import members

LOG = logging.getLogger(__name__)
_UUID_PART = r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
_UUID = re.compile(r'uuid:'+_UUID_PART+r'\Z')
_PREFIX = re.compile(r'/'+_UUID_PART+r'/getZones\Z')

class ZoneClient:
    def __init__(self, host):
        self.base = 'http://' + _lan_ip(host) + ':47365'
        self.prefix = ''
        self.opener = build_opener(ProxyHandler({}), self.Redirect())

    class Redirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            # Only the observed relative UUID discovery path, on the same origin.
            # urllib passes an absolute newurl; inspect original Location instead.
            original = headers.get('Location','')
            if code != 307 or urlsplit(req.full_url).path != '/getZones' or not _PREFIX.fullmatch(original):
                raise ValueError('Unsafe Raumfeld redirect')
            if newurl != req.full_url.rsplit('/',1)[0]+original:
                raise ValueError('Unsafe Raumfeld redirect origin')
            return Request(newurl)

    def _read(self, path):
        with self.opener.open(Request(self.base+path),timeout=2) as response:
            raw = response.read(MAX_DESCRIPTION+1)
            if len(raw)>MAX_DESCRIPTION:raise ValueError('Raumfeld response too large')
            return raw, urlsplit(response.geturl()).path

    def snapshot(self):
        raw,path = self._read('/getZones')
        self.prefix = path[:-len('/getZones')]
        if self.prefix and not _PREFIX.fullmatch(path):raise ValueError('Invalid Raumfeld API path')
        return parse_zones(raw)

    def write(self, action, **params):
        if action not in ('connectRoomsToZone','dropRoomJob','setSpotifyMode'):raise ValueError('Unknown Raumfeld action')
        self._read(self.prefix+'/'+action+'?'+urlencode(params))


def names(zone):return tuple(r['name'] for r in zone['rooms'])
def source_names(source):return members(source) if ',' in source else (source,)
def same_source(source, expected):return bool(source) and set(source_names(source)) == set(expected)

def active_rooms(snapshot):
    return [r for r in snapshot['unassigned'] + [r for z in snapshot['zones'] for r in z['rooms']] if 'active' in r['spotify']]

_IDLE = frozenset(('PAUSED_PLAYBACK','STOPPED','NO_MEDIA_PRESENT'))


def other_sessions_idle(snapshot, source):
    """An active Connect session is not necessarily playing. Unknown is unsafe."""
    return all(r.get('transport') in _IDLE for r in active_rooms(snapshot) if r['name'] != source)


class TransportResolver:
    """Remember discovered addresses, never cache playback for write decisions.

    Match physical renderer UUIDs from getZones against the observed Raumfeld
    description URL, not room labels or an arbitrary UPnP speaker. Refresh
    addresses only after a missing/failed endpoint, with a bounded scan cooldown.
    Stored speaker configuration is left untouched.
    """
    def __init__(self, path):
        self.path = path
        self.locations = {}
        self.last_scan = None
        self.lock = threading.Lock()

    @staticmethod
    def index(speakers):
        result = {}
        for item in speakers:
            try:
                url = validate_location(item['location'])
                match = re.fullmatch(r'/('+_UUID_PART+r')\.xml', urlsplit(url).path)
                if match:
                    result.setdefault('uuid:'+match[1].lower(), set()).add(url)
            except (KeyError, ValueError, TypeError):
                continue
        return {key: next(iter(urls)) for key, urls in result.items() if len(urls)==1}

    @staticmethod
    def read(location):
        try:
            control, service = renderer(location)
            info = soap(control, service, 'GetTransportInfo', (('InstanceID',0),))
            if info.get('CurrentTransportStatus') != 'OK':return None
            return info.get('CurrentTransportState') or None
        except Exception:
            return None

    def enrich(self, snapshot, source=None):
        # Only competing Connect sessions need UPnP status: the selected source
        # is independently checked by the authenticated Spotify provider.
        if snapshot['mode'].lower() != 'singleroom':return snapshot
        rooms = [r for r in active_rooms(snapshot) if source is None or r['name'] != source]
        if source is None and len(rooms)<2:return snapshot
        if not rooms:return snapshot
        with self.lock:
            if not self.locations and self.last_scan is None:self.locations = self.index(cached_speakers(self.path))
            def lookup(room):
                ids=room.get('renderers',[])
                if len(ids)!=1 or not _UUID.fullmatch(ids[0]):return None
                return self.locations.get(ids[0].lower())
            def query(items):
                with ThreadPoolExecutor(max_workers=min(4,len(items))) as pool:
                    return list(pool.map(lambda room:self.read(url) if (url:=lookup(room)) else None,items))
            states=query(rooms)
            missing=[i for i,state in enumerate(states) if state is None]
            if missing and (self.last_scan is None or time.monotonic()-self.last_scan>=15):
                self.last_scan=time.monotonic()
                try:
                    # Replace, do not mix old and newly advertised addresses.
                    self.locations=self.index(discover(timeout=5))
                except Exception:
                    self.locations={}
                    LOG.warning('Raumfeld renderer rediscovery failed',exc_info=True)
                states=query(rooms)
            for room,state in zip(rooms,states):room['transport']=state
        return snapshot


def candidate(snapshot,source,target,action):
    """Only exact discovered names; never guess a speaker by its friendly name."""
    rooms = snapshot['unassigned']+[r for z in snapshot['zones'] for r in z['rooms']]
    by_name = {r['name']:r for r in rooms}
    if len(by_name)!=len(rooms) or len({r['udn'] for r in rooms})!=len(rooms) or not all(r['name'] and _UUID.fullmatch(r['udn']) for r in rooms):return None
    if target not in by_name or ',' in target:return None
    mode=snapshot['mode'].lower()
    if mode=='multiroom':
        zones=[z for z in snapshot['zones'] if z.get('spotify')=='active']
        if len(zones)!=1:return None
        z=zones[0]; old=names(z)
        if not _UUID.fullmatch(z['udn']) or not same_source(source,old):return None
        if action=='join' and target not in old and by_name[target] in snapshot['unassigned']:
            return {'mode':mode,'zone':z['udn'],'room':by_name[target]['udn'],'old':old,'expected':old+(target,)}
        if action=='leave' and target in old and len(old)>1:
            return {'mode':mode,'zone':z['udn'],'room':by_name[target]['udn'],'old':old,'expected':tuple(n for n in old if n!=target)}
    elif mode=='singleroom' and action=='join' and source in by_name and source!=target:
        # Never change global mode if another session is playing/unknown or
        # existing unrelated zones would be affected.
        active=active_rooms(snapshot)
        if not any(r['name']==source for r in active) or not other_sessions_idle(snapshot,source) or snapshot['zones']:return None
        if by_name[source] in snapshot['unassigned'] and by_name[target] in snapshot['unassigned']:
            return {'mode':mode,'zone':'','room':by_name[target]['udn'],'source_room':by_name[source]['udn'],'old':(source,), 'expected':(source,target)}
    return None


def wait_for(fn, timeout=12, interval=.5):
    end=time.monotonic()+timeout
    while True:
        result=fn()
        if result:return result
        if time.monotonic()>=end:raise RuntimeError('Raumfeld confirmation missing')
        time.sleep(interval)


def group_confirm(snapshot, expected, *, active=False):
    return next((z for z in snapshot['zones'] if set(names(z))==set(expected) and (not active or z.get('spotify')=='active')),None)


def operate(client, music, source, target, action, expected_plan, resolver=None):
    def read_snapshot():
        s=client.snapshot()
        return resolver.enrich(s,source) if resolver is not None else s
    snapshot=read_snapshot()
    p=candidate(snapshot,source,target,action)
    if p is None or p!=expected_plan:raise ValueError('Raumfeld group changed')
    state=music.state()
    if not state.get('playing') or not same_source(state.get('source'),p['old']):raise ValueError('Spotify playback changed')
    if p['mode']=='multiroom':
        if action=='join':client.write('connectRoomsToZone',zoneUDN=p['zone'],roomUDNs=p['room'])
        else:client.write('dropRoomJob',roomUDN=p['room'])
        def confirm():
            s=client.snapshot();z=group_confirm(s,p['expected'],active=True)
            return s if s['mode'].lower()=='multiroom' and z and z['udn']==p['zone'] and (action!='leave' or any(r['udn']==p['room'] for r in s['unassigned'])) else None
        return wait_for(confirm)
    # First join: pause only the verified original session. Create the intended
    # zone while paused (tested singleRoom command), then activate that zone.
    track=state.get('track_id')
    if not track:raise ValueError('Spotify session identity missing')
    direct=hasattr(music,'_device_id')
    if direct:
        if not state.get('device_id'):raise ValueError('Spotify device identity missing')
        music.command('pause',device_id=state['device_id'])
    else:music.command('pause',expected_source=source)
    def paused():
        s=music.state()
        if s.get('track_id')!=track or not same_source(s.get('source'),p['old']):raise RuntimeError('Spotify session changed after pause')
        return s.get('ha_state')=='paused' and not s.get('playing')
    wait_for(paused,interval=1.5)
    after=read_snapshot()
    if after['mode'].lower()!='singleroom' or after['zones'] or not other_sessions_idle(after,source) or not {p['source_room'],p['room']} <= {r['udn'] for r in after['unassigned']}:
        raise RuntimeError('Room membership changed; playback left paused')
    client.write('connectRoomsToZone',roomUDNs=p['source_room']+','+p['room'])
    def created():
        s=read_snapshot()
        return s if group_confirm(s,p['expected']) else None
    grouped=wait_for(created)
    if grouped['mode'].lower()!='singleroom' or not other_sessions_idle(grouped,source) or len(grouped['zones'])!=1:
        raise RuntimeError('Another session or zone changed before Spotify mode switch')
    client.write('setSpotifyMode',mode='multiRoom')
    def mode_confirm():
        s=client.snapshot();return s['mode'].lower()=='multiroom' and group_confirm(s,p['expected'])
    wait_for(mode_confirm)
    # Resolve by exact set of names, not an assumed comma ordering. Use only
    # the existing provider's authenticated account and its advertised targets.
    def find_target():
        s=music.state(); found=[n for n in dict.fromkeys(s.get('sources') or []) if same_source(n,p['expected'])]
        if len(found)>1:raise RuntimeError('Ambiguous Spotify group target')
        # Spotify may expose no active device after mode change. Direct can
        # transfer the paused account session without starting it; require the
        # same track on read-back before resuming. HA cannot guarantee a paused
        # transfer and must retain the track identity before selecting a target.
        if s.get('playing') or (s.get('track_id')!=track and not (direct and not s.get('track_id') and not s.get('source'))):raise RuntimeError('Spotify session changed; no automatic restart')
        return found[0] if found else None
    name=wait_for(find_target,timeout=20,interval=2)
    if direct:
        device=music._device_id(name)
        music._api('/me/player','PUT',{'device_ids':[device],'play':False})
    else:music.command('select_source',name)
    def transferred():
        s=music.state()
        if s.get('track_id') and s.get('track_id')!=track:raise RuntimeError('Spotify session changed during transfer')
        if s.get('playing') and not same_source(s.get('source'),p['expected']):raise RuntimeError('Another playback started during transfer')
        if s.get('track_id')!=track:return None
        return s if same_source(s.get('source'),p['expected']) else None
    s=wait_for(transferred,timeout=20,interval=2)
    if not s.get('playing'):
        if direct:
            if s.get('device_id')!=device:raise RuntimeError('Spotify device changed')
            music.command('play',device_id=device)
        else:music.command('play',expected_source=name)
    wait_for(lambda: (lambda s:s.get('playing') and s.get('track_id')==track and same_source(s.get('source'),p['expected']))(music.state()),timeout=15,interval=2)
    return wait_for(lambda:(lambda s:s if group_confirm(s,p['expected'],active=True) else None)(client.snapshot()))

# One opportunistic cache, no additional daemon/service. Discovery only when
# opted in and a paired client's playback status is requested.
_lock=threading.RLock()
_cache={}
_refreshing=set()
_job=None
_results={}
_resolvers={}

def _resolver(path):
    with _lock:
        if path not in _resolvers:_resolvers[path]=TransportResolver(path)
        return _resolvers[path]


def _refresh(path):
    found=[]
    try:
        hosts=list(dict.fromkeys(urlsplit(x['location']).hostname for x in cached_speakers(path)))
        for host in hosts:
            try:
                c=ZoneClient(host);found.append((c,_resolver(path).enrich(c.snapshot())))
            except Exception:continue
    finally:
        with _lock:
            if _job is None:_cache[path]=(time.monotonic(),found)
            _refreshing.discard(path)


def _expire_results(now):
    # Called under _lock; keep the active command, discard only invisible results.
    for key, result in list(_results.items()):
        if key != _job and now-result[0]>=120:
            _results.pop(key,None)


def options(path,key,state,target):
    path=str(path)
    with _lock:
        now=time.monotonic()
        _expire_results(now)
        result=_results.get(key)
        if result and result[1]!=target:result=None
        info={'raumfeld_action':None,'raumfeld_job':result[2] if result and now-result[0]<120 else None}
        if _job is not None:return info
        cached=_cache.get(path)
        if (cached is None or time.monotonic()-cached[0]>8) and path not in _refreshing:
            _refreshing.add(path);threading.Thread(target=_refresh,args=(path,),daemon=True).start()
        if not cached or time.monotonic()-cached[0]>30 or not state.get('playing') or not target:return info
        source=state.get('source','')
        matches=[a for c,s in cached[1] for a in ('join','leave') if candidate(s,source,target,a)]
        if len(matches)==1:info['raumfeld_action']=matches[0]
        return info


def busy():
    with _lock:return _job is not None


def start(path,key,music,source,target,action):
    global _job
    path=str(path)
    with _lock:
        if _job is not None:raise ValueError('Raumfeld command already running')
        _expire_results(time.monotonic())
        cached=_cache.get(path)
        if not cached or time.monotonic()-cached[0]>30:raise ValueError('Raumfeld state unavailable')
        matches=[(c,p) for c,s in cached[1] if (p:=candidate(s,source,target,action))]
        if len(matches)!=1:raise ValueError('Raumfeld target unavailable or ambiguous')
        client,p=matches[0]
        _job=key;_results[key]=(time.monotonic(),target,'pending')
        def run():
            global _job
            result='failed'
            try:
                snapshot=operate(client,music,source,target,action,p,_resolver(path))
                with _lock:_cache[path]=(time.monotonic(),[(c,snapshot if c is client else s) for c,s in cached[1]])
                result='done'
                if hasattr(music,'_notify'):music._notify({'accepted':True,'confirmed':True})
            except Exception:
                LOG.exception('Raumfeld group action failed; no automatic retry')
                with _lock:_cache.pop(path,None)
            finally:
                with _lock:
                    _results[key]=(time.monotonic(),target,result);_job=None
        threading.Thread(target=run,daemon=True).start()
        return {'accepted':True,'confirmed':False,'action':action,'target':target}
