"""Capability-driven Raumfeld Spotify group control. LAN-only, verified commands, no blind retries."""
import re
import threading
import time
import logging
import xml.etree.ElementTree as ET
from urllib.error import HTTPError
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
_READ_ENDPOINTS=('getZones','listDevices','getHostInfo')

def parse_inventory(raw):
    if len(raw)>MAX_DESCRIPTION or b'<!' in raw:raise ValueError('Unsafe Raumfeld inventory')
    root=ET.fromstring(raw)
    if root.tag!='devices':raise ValueError('Invalid Raumfeld inventory')
    found={}
    for node in root.findall('device'):
        uid=node.get('udn','').lower()
        if not _UUID.fullmatch(uid) or 'MediaRenderer:' not in node.get('type',''):continue
        try:loc=validate_location(node.get('location'))
        except ValueError:continue
        if loc:found.setdefault(uid,set()).add(loc)
    return {uid:next(iter(locs)) if len(locs)==1 else None for uid,locs in found.items()}


class ZoneClient:
    def __init__(self, host):
        self.base = 'http://' + _lan_ip(host) + ':47365'
        self.prefix = ''
        self._inventory=None
        self._inventory_at=0
        self._zone_raw=None
        self._update_id=None
        self._last_update_id=None
        self._conditional=True
        self.opener = build_opener(ProxyHandler({}), self.Redirect())

    class Redirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            # Only the observed relative UUID discovery path, on the same origin.
            # urllib passes an absolute newurl; inspect original Location instead.
            original = headers.get('Location','')
            endpoint=urlsplit(req.full_url).path.lstrip('/')
            if code != 307 or endpoint not in _READ_ENDPOINTS or not re.fullmatch(r'/'+_UUID_PART+'/'+endpoint,original):
                raise ValueError('Unsafe Raumfeld redirect')
            if newurl != req.full_url.rsplit('/',1)[0]+original:
                raise ValueError('Unsafe Raumfeld redirect origin')
            return Request(newurl,headers=dict(req.header_items()))

    def _read(self, path, headers=None):
        with self.opener.open(Request(self.base+path,headers=headers or {}),timeout=2) as response:
            self._last_update_id=response.headers.get('updateID')
            raw = response.read(MAX_DESCRIPTION+1)
            if len(raw)>MAX_DESCRIPTION:raise ValueError('Raumfeld response too large')
            return raw, urlsplit(response.geturl()).path

    def snapshot(self):
        raw,path = self._read('/getZones')
        self.prefix = path[:-len('/getZones')]
        if self.prefix and not _PREFIX.fullmatch(path):raise ValueError('Invalid Raumfeld API path')
        result=parse_zones(raw)
        if raw!=self._zone_raw:self._inventory=None
        self._zone_raw=raw;self._update_id=self._last_update_id
        return result

    def poll_snapshot(self):
        # Short conditional long-poll only in the background. All mutation
        # decisions still require a non-conditional snapshot().
        if not self._conditional or not self._update_id or not self._zone_raw:return self.snapshot()
        try:
            raw,path=self._read('/getZones',{'Prefer':'wait=1','updateID':self._update_id})
        except HTTPError as exc:
            if exc.code==304:return parse_zones(self._zone_raw)
            if exc.code in (400,404,405,501):self._conditional=False;return self.snapshot()
            raise
        result=parse_zones(raw)
        self.prefix=path[:-len('/getZones')]
        if self.prefix and not _PREFIX.fullmatch(path):raise ValueError('Invalid Raumfeld API path')
        self._zone_raw=raw;self._update_id=self._last_update_id
        return result

    def inventory(self, *, force=False):
        if not force and self._inventory is not None and time.monotonic()-self._inventory_at<15:return self._inventory.copy()
        raw,_=self._read('/listDevices')
        self._inventory=parse_inventory(raw);self._inventory_at=time.monotonic()
        return self._inventory.copy()

    def host_info(self):
        raw,_=self._read('/getHostInfo')
        if len(raw)>MAX_DESCRIPTION or b'<!' in raw:raise ValueError('Unsafe Raumfeld host info')
        root=ET.fromstring(raw)
        if root.tag!='hostInfo':raise ValueError('Invalid Raumfeld host info')
        return root

    def write(self, action, **params):
        if action not in ('connectRoomsToZone','dropRoomJob','setSpotifyMode'):raise ValueError('Unknown Raumfeld action')
        self._read(self.prefix+'/'+action+'?'+urlencode(params))


def names(zone):return tuple(r['name'] for r in zone['rooms'])
def source_names(source):return (members(source) if ',' in source else (source,)) if isinstance(source,str) and source else ()
def same_source(source, expected):return bool(source) and set(source_names(source)) == set(expected)

def active_rooms(snapshot):
    return [r for r in snapshot['unassigned'] + [r for z in snapshot['zones'] for r in z['rooms']] if 'active' in r['spotify']]

_IDLE = frozenset(('PAUSED_PLAYBACK','STOPPED','NO_MEDIA_PRESENT'))


def other_sessions_idle(snapshot, source):
    """An active Connect session is not necessarily playing. Unknown is unsafe."""
    return all(r.get('transport') in _IDLE for r in active_rooms(snapshot) if r['name'] != source)


def native_zones(snapshot, exclude=()):
    """Normal one-room playback zones are not Spotify groups. A global mode
    switch may reuse/release them, so require a verified idle transport.
    Preserve multi-room native groups rather than disbanding them implicitly.
    """
    excluded=set(exclude)
    return [z for z in snapshot['zones'] if not excluded or set(names(z))!=excluded]

def idle_native_zones(snapshot, exclude=()):
    zones=native_zones(snapshot,exclude)
    if any(z.get('spotify')=='active' or not _UUID.fullmatch(z['udn']) or len(z['rooms'])!=1
           or z['rooms'][0].get('transport') not in _IDLE for z in zones):return None
    return tuple(sorted((z['udn'],z['rooms'][0]['udn']) for z in zones))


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
        self.force_scan = False
        self.lock = threading.Lock()

    @staticmethod
    def inventory(client, force=False):
        if client is None:return {}
        try:
            result=client.inventory(force=force)
            return result if isinstance(result,dict) else {}
        except (OSError,ValueError,RuntimeError,ET.ParseError):return {}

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
    def read(location, expected_udn=None):
        try:
            if expected_udn:
                from curnt.services.raumfeld_radio import service_from_description
                _,control,service=service_from_description(location,'urn:schemas-upnp-org:service:AVTransport:',expected_udn=expected_udn)
            else:control, service = renderer(location)
            info = soap(control, service, 'GetTransportInfo', (('InstanceID',0),))
            if info.get('CurrentTransportStatus') != 'OK':return None
            return info.get('CurrentTransportState') or None
        except Exception:
            return None

    def zone_transport(self, zone, client):
        uid=zone['udn'].lower()
        if not _UUID.fullmatch(uid):return None
        location=self.inventory(client,force=True).get(uid)
        return self.read(location,uid) if location else None

    def enrich(self, snapshot, source=None, client=None):
        # Only competing Connect sessions need UPnP status: the selected source
        # is independently checked by the authenticated Spotify provider.
        active=active_rooms(snapshot)
        spotify_zones=[z for z in snapshot['zones'] if z.get('spotify')=='active']
        if len(spotify_zones)>1:
            for z in spotify_zones:z['transport']=self.zone_transport(z,client)
        # Read native zone transports too, even when they have no Spotify
        # flag. E.g. paused football in a one-room zone is not a second
        # playing Spotify session. Exact renderer UUIDs only.
        native=[r for z in snapshot['zones'] if z.get('spotify')!='active' for r in z['rooms']]
        rooms=[r for r in snapshot['unassigned']+native
               if r['name']!=source and (r in active or r in native)]
        if source is None and len(active)<2 and not native:return snapshot
        if not rooms:return snapshot
        with self.lock:
            if not self.locations and self.last_scan is None:self.locations = self.index(cached_speakers(self.path))
            inventory=self.inventory(client)
            native_ids={r['udn']:z['udn'].lower() for z in snapshot['zones'] if z.get('spotify')!='active' for r in z['rooms']}
            def lookup(room):
                zone_id=native_ids.get(room['udn'])
                if zone_id:
                    loc=inventory[zone_id] if zone_id in inventory else self.locations.get(zone_id)
                    return (loc,zone_id) if loc else None
                ids=room.get('renderers',[])
                if len(ids)!=1 or not _UUID.fullmatch(ids[0]):return None
                uid=ids[0].lower()
                url=inventory[uid] if uid in inventory else self.locations.get(uid)
                return (url,uid) if url else None
            def query(items):
                with ThreadPoolExecutor(max_workers=min(4,len(items))) as pool:
                    return list(pool.map(lambda room:self.read(*pair) if (pair:=lookup(room)) else None,items))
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


def idle_target_zone(snapshot,room):
    if room in snapshot['unassigned']:
        return '' if 'active' not in room.get('spotify',[]) or room.get('transport') in _IDLE else None
    for zone in snapshot['zones']:
        if room in zone['rooms'] and len(zone['rooms'])==1 and zone.get('spotify')!='active' and room.get('transport') in _IDLE:
            return zone['udn'] if _UUID.fullmatch(zone['udn']) else None
    return None


def candidate(snapshot,source,target,action):
    """Only exact discovered names; never guess a speaker by its friendly name."""
    rooms = snapshot['unassigned']+[r for z in snapshot['zones'] for r in z['rooms']]
    by_name = {r['name']:r for r in rooms}
    if len(by_name)!=len(rooms) or len({r['udn'] for r in rooms})!=len(rooms) or not all(r['name'] and _UUID.fullmatch(r['udn']) for r in rooms):return None
    if target not in by_name or ',' in target:return None
    mode=snapshot['mode'].lower()
    if mode=='multiroom':
        zones=[z for z in snapshot['zones'] if z.get('spotify')=='active']
        owned=[z for z in zones if same_source(source,names(z))]
        if len(owned)!=1:return None
        z=owned[0]; old=tuple(sorted(names(z)))
        stale=[x for x in zones if x is not z]
        if not _UUID.fullmatch(z['udn']) or any(x.get('transport') not in _IDLE for x in stale):return None
        cleanup={'stale':tuple(sorted(x['udn'] for x in stale))} if stale else {}
        if action=='join' and target not in old:
            target_zone='' if any(by_name[target] in x['rooms'] for x in stale) else idle_target_zone(snapshot,by_name[target])
            if target_zone is not None:
                return {'mode':mode,'zone':z['udn'],'room':by_name[target]['udn'],'old':old,'expected':old+(target,),'expected_ids':tuple(sorted([r['udn'] for r in z['rooms']]+[by_name[target]['udn']])),**({'detach':target_zone} if target_zone else {}),**cleanup}
        if action=='leave' and target in old and len(old)>1:
            return {'mode':mode,'zone':z['udn'],'room':by_name[target]['udn'],'old':old,'expected':tuple(n for n in old if n!=target),'expected_ids':tuple(sorted(r['udn'] for r in z['rooms'] if r['name']!=target)),**cleanup}
    elif mode=='singleroom' and action=='join' and source in by_name and source!=target:
        # Never change global mode if another session is playing/unknown or
        # existing unrelated zones would be affected.
        active=active_rooms(snapshot)
        idle=idle_native_zones(snapshot)
        if not any(r['name']==source for r in active) or not other_sessions_idle(snapshot,source) or idle is None:return None
        target_zone=idle_target_zone(snapshot,by_name[target])
        if by_name[source] in snapshot['unassigned'] and target_zone is not None:
            return {'mode':mode,'zone':'','room':by_name[target]['udn'],'source_room':by_name[source]['udn'],'old':(source,), 'expected':(source,target),'idle_zones':idle,**({'detach':target_zone} if target_zone else {})}
    return None


def topology_key(snapshot):
    def room_key(room):
        return (room['udn'],room['name'],tuple(sorted(room.get('renderers',[]))),tuple(sorted(room.get('spotify',[]))))
    return (snapshot['mode'].lower(),
        tuple(sorted((z['udn'],z.get('spotify') or '',tuple(sorted(room_key(r) for r in z['rooms']))) for z in snapshot['zones'])),
        tuple(sorted(room_key(r) for r in snapshot['unassigned'])))


def unique_snapshots(rows):
    # Multiple host addresses can serve the same physical Raumfeld controller.
    # Do not collapse distinct or inconsistent zone/renderer identities.
    found={}
    for c,s in rows:
        try:key=topology_key(s)
        except (KeyError,TypeError,ValueError):continue
        found.setdefault(key,(c,s))
    return list(found.values())


def plans_for(rows,source,target,action):
    return [(c,p) for c,s in unique_snapshots(rows) if (p:=candidate(s,source,target,action))]


def playback_sample(music, *, sources=False):
    # Volume and membership confirmation need the current playback, not a
    # fresh additional Spotify device-list read on every iteration.
    return music.state(sources=[] if not sources else None) if hasattr(music,'_device_id') else music.state()


def wait_for(fn, timeout=12, interval=.5, stage="topology"):
    end=time.monotonic()+timeout
    while True:
        result=fn()
        if result:return result
        if time.monotonic()>=end:raise RuntimeError('Raumfeld confirmation missing: '+stage)
        time.sleep(interval)


def group_confirm(snapshot, expected, *, active=False):
    matches=[z for z in snapshot['zones'] if set(names(z))==set(expected) and (not active or z.get('spotify')=='active')]
    return matches[0] if len(matches)==1 else None


SPOTIFY_ELSEWHERE = 'Spotify läuft bereits in einem anderen Raum. Bitte Wiedergabe beitreten oder übernehmen.'

def _zone_identity(zone):
    return (zone['udn'],tuple(sorted((r['udn'],r['name']) for r in zone['rooms'])))

def _prune_idle_spotify(client,resolver,music,snapshot,*,keep=(),eligible=None,guard=None,master_cleanup=False):
    """Release stale Connect zones, not native zones or a playing/unknown session.
    Check all candidates before the first write, then again before each drop.
    No speculative retries. Manual actions retain room scope; an explicit new
    playback may release confirmed idle former Spotify groups master-wide.
    """
    stale=[z for z in snapshot['zones'] if (z.get('spotify')=='active' or (master_cleanup and z.get('spotify')=='inactive')) and not same_source(','.join(names(z)),keep)]
    if not stale:return snapshot
    allowed=getattr(music,'_raumfeld_allowed',None)
    def verify(z):
        if not _UUID.fullmatch(z['udn']) or not z['rooms'] or any(not _UUID.fullmatch(r['udn']) for r in z['rooms']):
            raise ValueError('Raumfeld zone identity changed')
        if not master_cleanup and allowed is not None and not set(names(z))<=set(allowed):
            raise ValueError('Another Spotify group contains a room that is not allowed')
        if eligible is not None and not {r['udn'] for r in z['rooms']}<=eligible:
            raise ValueError('Unexpected concurrent zone change')
        transport=resolver.zone_transport(z,client) if resolver is not None else z.get('transport')
        if transport=='PLAYING':raise ValueError(SPOTIFY_ELSEWHERE)
        if transport not in _IDLE:raise ValueError('Spotify Gruppenstatus nicht bestätigt. Bitte Lautsprecher prüfen.')
    for z in stale:verify(z)
    # Pin the complete topology. Only the intended room removal may change it.
    expected=topology_key(snapshot)
    for old in stale:
        for room in old['rooms']:
            current=client.snapshot()
            if topology_key(current)!=expected:raise ValueError('Raumfeld group changed during cleanup')
            zone=next((z for z in current['zones'] if z['udn']==old['udn']),None)
            if zone is None or room['udn'] not in {r['udn'] for r in zone['rooms']}:
                raise ValueError('Raumfeld group changed during cleanup')
            verify(zone)
            if guard is not None:guard()
            client.write('dropRoomJob',roomUDN=room['udn'])
            def detached():
                fresh=client.snapshot()
                if not any(r['udn']==room['udn'] for r in fresh['unassigned']):return None
                if fresh['mode'].lower()!=current['mode'].lower():raise ValueError('Raumfeld mode changed during cleanup')
                before={_zone_identity(z) for z in current['zones'] if z['udn']!=zone['udn']}
                after={_zone_identity(z) for z in fresh['zones'] if z['udn']!=zone['udn']}
                if before!=after:raise ValueError('Unexpected concurrent zone change')
                remaining=[r for r in zone['rooms'] if r['udn']!=room['udn']]
                changed=next((z for z in fresh['zones'] if z['udn']==zone['udn']),None)
                if remaining and (not changed or _zone_identity(changed)!=_zone_identity(dict(zone,rooms=remaining))):
                    raise ValueError('Raumfeld remaining zone changed')
                if not remaining and changed:return None
                return fresh
            snapshot=wait_for(detached,stage='stale Spotify zone cleanup')
            expected=topology_key(snapshot)
    return snapshot


def operate(client, music, source, target, action, expected_plan, resolver=None):
    def read_snapshot():
        s=client.snapshot()
        return resolver.enrich(s,source,client) if resolver is not None else s
    snapshot=read_snapshot()
    p=candidate(snapshot,source,target,action)
    if p is None or p!=expected_plan:raise ValueError('Raumfeld group changed')
    state=playback_sample(music)
    if not same_source(state.get('source'),p['old']) or (p['mode']!='multiroom' and not state.get('playing')):raise ValueError('Spotify playback changed')
    if p['mode']=='multiroom':
        if p.get('stale'):
            def unchanged():
                current=playback_sample(music)
                if not same_source(current.get('source'),p['old']) or current.get('playing')!=state.get('playing'):
                    raise ValueError('Spotify playback changed')
            _prune_idle_spotify(client,resolver,music,snapshot,keep=p['old'],guard=unchanged)
            clean=read_snapshot()
            next_plan=candidate(clean,source,target,action)
            if next_plan!={k:v for k,v in p.items() if k!='stale'}:
                raise ValueError('Raumfeld group changed after cleanup')
            p=next_plan
        if p.get('detach'):
            client.write('dropRoomJob',roomUDN=p['room'])
            wait_for(lambda:any(r['udn']==p['room'] for r in client.snapshot()['unassigned']),stage='idle room detach')
            fresh=read_snapshot();old=group_confirm(fresh,p['old'],active=True)
            if not old or old['udn']!=p['zone'] or fresh['mode'].lower()!='multiroom':raise ValueError('Raumfeld group changed')
            current=playback_sample(music)
            if not same_source(current.get('source'),p['old']) or current.get('playing')!=state.get('playing'):raise ValueError('Spotify playback changed')
        if action=='join':client.write('connectRoomsToZone',zoneUDN=p['zone'],roomUDNs=p['room'])
        else:client.write('dropRoomJob',roomUDN=p['room'])
        def confirm():
            s=client.snapshot();z=group_confirm(s,p['expected'],active=True)
            return s if s['mode'].lower()=='multiroom' and z and z['udn']==p['zone'] and tuple(sorted(r['udn'] for r in z['rooms']))==p['expected_ids'] and (action!='leave' or any(r['udn']==p['room'] for r in s['unassigned'])) else None
        confirmed=wait_for(confirm)
        # Membership alone does not confirm the requested Spotify session. Track
        # transitions are normal in a running group; verify its account target and state.
        wait_for(lambda:(lambda st:same_source(st.get('source'),p['expected']) and st.get('playing')==state.get('playing'))(playback_sample(music)),timeout=15,interval=2,stage='Spotify group playback')
        if action=='leave' and len(p['expected'])==1 and hasattr(music,'_device_id') and resolver is not None:
            current=playback_sample(music)
            if current.get('playing')!=state.get('playing') or not same_source(current.get('source'),p['expected']):
                raise ValueError('Spotify playback changed after leave')
            remaining=p['expected'][0];allowed=getattr(music,'_raumfeld_allowed',None)
            fresh=resolver.enrich(client.snapshot(),source='',client=client)
            try:_switch_plan(fresh,remaining,current,allowed)
            except ValueError:
                # The requested leave already succeeded. Do not disturb
                # another group just to change the global mode.
                LOG.info('Keeping multiRoom because single-room switch is not safe')
                return confirmed
            return restore_single_playback(client,resolver,music,remaining,allowed,fresh,current)
        return confirmed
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
        s=playback_sample(music)
        if not s.get('track_id') and not s.get('playing'):return False
        if s.get('track_id')!=track or not same_source(s.get('source'),p['old']):raise RuntimeError('Spotify session changed after pause')
        return s.get('ha_state')=='paused' and not s.get('playing')
    wait_for(paused,interval=1.5,stage="Spotify pause")
    after=read_snapshot()
    pending_rooms={p['source_room']} if p.get('detach') else {p['source_room'],p['room']}
    if after['mode'].lower()!='singleroom' or idle_native_zones(after)!=p['idle_zones'] or not other_sessions_idle(after,source) or not pending_rooms <= {r['udn'] for r in after['unassigned']}:
        raise RuntimeError('Room membership changed; playback left paused')
    if p.get('detach'):
        if candidate(after,source,target,'join')!=p:raise ValueError('Raumfeld target changed')
        client.write('dropRoomJob',roomUDN=p['room'])
        wait_for(lambda:any(r['udn']==p['room'] for r in client.snapshot()['unassigned']),stage='idle room detach')
        fresh=read_snapshot()
        remaining=idle_native_zones(fresh)
        if fresh['mode'].lower()!='singleroom' or remaining is None or not set(remaining)<=set(p['idle_zones']) or not other_sessions_idle(fresh,source) or not {p['source_room'],p['room']}<={r['udn'] for r in fresh['unassigned']}:raise ValueError('Raumfeld room changed')
        if not paused():raise RuntimeError('Spotify pause no longer confirmed')
    client.write('connectRoomsToZone',roomUDNs=p['source_room']+','+p['room'])
    def created():
        s=read_snapshot()
        z=group_confirm(s,p['expected'])
        return s if z and {r['udn'] for r in z['rooms']}=={p['source_room'],p['room']} else None
    grouped=wait_for(created,stage="zone creation")
    residual=idle_native_zones(grouped,p['expected'])
    if grouped['mode'].lower()!='singleroom' or not other_sessions_idle(grouped,source) or residual is None or not set(residual)<=set(p['idle_zones']):
        raise RuntimeError('Another session or zone changed before Spotify mode switch')
    client.write('setSpotifyMode',mode='multiRoom')
    def mode_confirm():
        s=client.snapshot();z=group_confirm(s,p['expected'])
        if s['mode'].lower()!='multiroom' or not z:return None
        if {r['udn'] for r in z['rooms']}!={p['source_room'],p['room']}:raise RuntimeError('Unexpected Spotify zone membership')
        others=native_zones(s,p['expected'])
        if any(len(x['rooms'])!=1 or (x['udn'],x['rooms'][0]['udn']) not in p['idle_zones'] for x in others if x.get('spotify')!='active'):
            raise RuntimeError('Unexpected concurrent zone change')
        return s
    switched=wait_for(mode_confirm,stage="Spotify group mode")
    # Firmware can resurrect a previously idle Connect room during the global
    # switch. That marker is NOT evidence that its renderer is playing.
    eligible={r['udn'] for r in grouped['unassigned'] if 'active' not in r.get('spotify',[]) or r.get('transport') in _IDLE}|{rid for _,rid in p['idle_zones']}
    def original_session():
        cur=playback_sample(music)
        if cur.get('playing') and (cur.get('track_id')!=track or not same_source(cur.get('source'),p['expected'])):
            raise ValueError(SPOTIFY_ELSEWHERE)
        if cur.get('track_id') and cur.get('track_id')!=track:
            raise ValueError('Spotify playback changed')
    _prune_idle_spotify(client,resolver,music,switched,keep=p['expected'],eligible=eligible,guard=original_session)
    # Resolve by exact set of names, not an assumed comma ordering. Use only
    # the existing provider's authenticated account and its advertised targets.
    def find_target():
        s=playback_sample(music,sources=True); found=[n for n in dict.fromkeys(s.get('sources') or []) if same_source(n,p['expected'])]
        if len(found)>1:raise RuntimeError('Ambiguous Spotify group target')
        # Spotify may expose no active device after mode change. Direct can
        # transfer the paused account session without starting it; require the
        # same track on read-back before resuming. HA cannot guarantee a paused
        # transfer and must retain the track identity before selecting a target.
        if s.get('playing'):
            if s.get('track_id')==track and same_source(s.get('source'),p['expected']):
                return ('already_playing',s['source'])
            raise RuntimeError('Spotify session changed; no automatic restart')
        if s.get('track_id')!=track and not (direct and not s.get('track_id') and not s.get('source')):raise RuntimeError('Spotify session changed; no automatic restart')
        return ('transfer',found[0]) if found else None
    operation,name=wait_for(find_target,timeout=20,interval=2,stage="Spotify group device discovery")
    if operation=='already_playing':
        return wait_for(lambda:(lambda s:s if group_confirm(s,p['expected'],active=True) else None)(client.snapshot()))
    if direct:
        device=music._device_id(name)
        music._api('/me/player','PUT',{'device_ids':[device],'play':False})
    else:music.command('select_source',name)
    def transferred():
        s=playback_sample(music)
        if s.get('track_id') and s.get('track_id')!=track:raise RuntimeError('Spotify session changed during transfer')
        if s.get('playing') and not same_source(s.get('source'),p['expected']):raise RuntimeError('Another playback started during transfer')
        if s.get('track_id')!=track:return None
        return s if same_source(s.get('source'),p['expected']) else None
    s=wait_for(transferred,timeout=20,interval=2,stage="Spotify transfer")
    if not s.get('playing'):
        if direct:
            if s.get('device_id')!=device:raise RuntimeError('Spotify device changed')
            music.command('play',device_id=device)
        else:music.command('play',expected_source=name)
    wait_for(lambda: (lambda s:s.get('playing') and s.get('track_id')==track and same_source(s.get('source'),p['expected']))(playback_sample(music)),timeout=15,interval=2,stage="Spotify resume")
    return wait_for(lambda:(lambda s:s if group_confirm(s,p['expected'],active=True) else None)(client.snapshot()))

# One opportunistic cache, no additional daemon/service. Discovery only when
# opted in and a paired client's playback status is requested.
_lock=threading.RLock()
_cache={}
_refreshing=set()
_job=None
_generation=0
_results={}
_resolvers={}
_host_retry={}
_clients={}

def _resolver(path):
    with _lock:
        if path not in _resolvers:_resolvers[path]=TransportResolver(path)
        return _resolvers[path]


def _refresh(path):
    found=[]
    with _lock: generation=_generation
    try:
        hosts=list(dict.fromkeys(urlsplit(x['location']).hostname for x in cached_speakers(path)))
        def probe(host):
            key=(path,host)
            c=_clients.get(key)
            if _host_retry.get(key,0)>time.monotonic():return None
            try:
                if c is None:
                    c=ZoneClient(host);snap=c.snapshot();_clients[key]=c
                    # Host information is optional on older firmware.
                    try:c.host_info()
                    except Exception:pass
                else:snap=c.snapshot()
                _host_retry.pop(key,None)
                return c,snap
            except Exception as exc:
                # A known controller can be temporarily unavailable. Discard its
                # stale write authority, but recheck it promptly. Addresses that
                # never answered (ordinary renderers) keep the longer backoff.
                was_controller=c is not None
                if was_controller:
                    LOG.warning('Raumfeld controller refresh failed (%s): %s',host,type(exc).__name__)
                else:_clients.pop(key,None)
                _host_retry[key]=time.monotonic()+(3 if was_controller else 15)
                return None
        if hosts:
            with ThreadPoolExecutor(max_workers=min(6,len(hosts))) as pool:
                found=unique_snapshots([row for row in pool.map(probe,hosts) if row])
        for c,snap in found:
            try:
                resolver=_resolver(path)
                resolver.enrich(snap,client=c)
                active=[z for z in snap['zones'] if z.get('spotify')=='active']
                live=[z for z in active if z.get('transport') not in _IDLE]
                if len(active)==1 or len(live)==1:
                    sample_group_volumes(snap,(active if len(active)==1 else live)[0],resolver,c)
                for zone in native_zones(snap):
                    if zone.get('spotify')!='active' and len(zone['rooms'])>1:
                        sample_group_volumes(snap,zone,resolver,c,spotify=False)
            except Exception:
                LOG.warning('Raumfeld topology enrichment failed',exc_info=True)
    finally:
        with _lock:
            if _job is None and generation==_generation:_cache[path]=(time.monotonic(),found)
            _refreshing.discard(path)


def _expire_results(now):
    # Called under _lock; keep the active command, discard only invisible results.
    for key, result in list(_results.items()):
        if key != _job and now-result[0]>=120:
            _results.pop(key,None)


def blocked_reason(snapshot,source,target):
    rooms=snapshot['unassigned']+[r for z in snapshot['zones'] for r in z['rooms']]
    nameset={r['name'] for r in rooms}
    if not {source,target}<=nameset and not any(same_source(source,names(z)) for z in snapshot['zones']):
        return 'room_unknown'
    if snapshot['mode'].lower()=='singleroom':
        if not any(r['name']==source for r in active_rooms(snapshot)):return 'checking'
        if not other_sessions_idle(snapshot,source):return 'other_playback'
        if idle_native_zones(snapshot) is None:return 'native_zone_busy'
    return 'group_unavailable'

def request_refresh(path):
    path=str(path)
    with _lock:
        cache=_cache.get(path)
        # Healthy topology needs only the normal 8-second refresh. A failed
        # scan is retried sooner without repeatedly probing non-controller hosts.
        interval=3 if cache and not cache[1] else 8
        if _job is None and not radio_busy() and (cache is None or time.monotonic()-cache[0]>=interval) and path not in _refreshing:
            _refreshing.add(path);threading.Thread(target=_refresh,args=(path,),daemon=True).start()
        return cache if cache and time.monotonic()-cache[0]<=30 else None


def options(path,key,state,target):
    path=str(path)
    with _lock:
        now=time.monotonic()
        _expire_results(now)
        result=_results.get(key)
        if result and (result[5] if len(result)>5 else result[1])!=target:result=None
        info={'raumfeld_action':None,'raumfeld_job':result[2] if result and now-result[0]<120 and (len(result)<4 or result[3] in ('join','leave')) else None}
        if info['raumfeld_job'] and len(result)>4:info['raumfeld_error']=result[4]
        foreign=bool(state.get('playing') and target and state.get('source') and target not in source_names(state['source']))
        if _job is not None or radio_busy():
            if foreign:info['raumfeld_reason']='busy'
            return info
        cached=request_refresh(path)
        if not cached or not state.get('playing') or not target:
            if foreign:info['raumfeld_reason']='checking'
            return info
        source=state.get('source','')
        matches=[a for a in ('join','leave') for c,p in plans_for(cached[1],source,target,a)]
        if len(matches)==1:info['raumfeld_action']=matches[0]
        elif foreign:
            reasons={blocked_reason(s,source,target) for c,s in cached[1]}
            info['raumfeld_reason']='ambiguous' if len(matches)>1 else 'unreachable' if not cached[1] else next(iter(reasons)) if len(reasons)==1 else 'group_unavailable'
        return info


def busy():
    with _lock:return _job is not None

def radio_busy():
    from curnt.services import radio_handoff
    return radio_handoff.busy()


def _launch(path,key,target,action,anchor,work,music,*,native_topology=True):
    """Call under _lock. Network and Spotify I/O always outside the lock."""
    global _job,_generation
    _job=key;_generation+=1
    _results[key]=(time.monotonic(),target,'pending',action,None,anchor)
    def run():
        global _job
        result='failed';error=None
        try:
            observation=work()
            if native_topology:
                client,snapshot=observation
                with _lock:_cache[path]=(time.monotonic()-(9 if action in ('join','leave','selected_start') else 0),[(client,snapshot)])
            result='done'
            if music is not None and action in ('join','leave','selected_start'):
                from curnt.services import raumfeld_radio
                try:raumfeld_radio.topology_changed(path)
                except Exception:LOG.warning('Radio topology invalidation failed',exc_info=True)
        except Exception as exc:
            # Keep service errors distinguishable, but do not expose URLs or
            # credentials. The journal contains the full traceback.
            LOG.exception('Audio group %s failed; no automatic retry',action)
            error=group_error(exc,spotify=native_topology and music is not None)
            if native_topology and action in ('join','leave','selected_start'):
                from curnt.services import raumfeld_radio
                try:raumfeld_radio.topology_changed(path)
                except Exception:LOG.warning('Radio topology invalidation failed',exc_info=True)
            if native_topology and action in ('group_volume','group_level'):
                resolver=_resolver(path)
                with resolver.lock:resolver.locations={};resolver.last_scan=None;resolver.force_scan=True
            if native_topology:
                with _lock:_cache.pop(path,None)
        finally:
            # Even a failed first join can have changed playback or topology.
            if hasattr(music,'_notify'):
                try:music._notify({'accepted':True,'confirmed':result=='done'})
                except Exception:LOG.warning('Raumfeld playback refresh unavailable')
            with _lock:
                _results[key]=(time.monotonic(),target,result,action,error,anchor);_job=None
    threading.Thread(target=run,daemon=True).start()
    return {'accepted':True,'confirmed':False,'action':action,'target':target}


def group_error(exc,*,spotify=True):
    from urllib.error import HTTPError
    if isinstance(exc,HTTPError):
        return 'spotify_rate_limit' if spotify and exc.code==429 else 'device_rejected'
    if isinstance(exc,OSError):return 'device_unreachable'
    message=str(exc)
    if 'rate_limited' in message or 'quota_exceeded' in message:return 'spotify_rate_limit'
    if 'confirmation missing' in message:return 'confirmation_missing'
    if 'Lautsprecher' in message or 'Service unavailable' in message or 'volume' in message.lower():return 'speaker_unavailable'
    if 'Spotify' in message or 'session' in message:return 'playback_changed'
    if 'changed' in message or 'geändert' in message:return 'group_changed'
    return 'group_unconfirmed'


def start(path,key,music,source,target,action,anchor=None):
    path=str(path)
    with _lock:
        if _job is not None or radio_busy():raise ValueError('Raumfeld command already running')
        _expire_results(time.monotonic())
        cached=_cache.get(path)
        if not cached or time.monotonic()-cached[0]>30:raise ValueError('Raumfeld state unavailable; refresh')
        matches=plans_for(cached[1],source,target,action)
        if len(matches)!=1:raise ValueError('Raumfeld target unavailable or ambiguous')
        client,p=matches[0]
        if isinstance(client,ZoneClient):client=ZoneClient(urlsplit(client.base).hostname)
        return _launch(path,key,target,action,anchor or target,
            lambda:(client,operate(client,music,source,target,action,p,_resolver(path))),music)


def _room_rows(snapshot):
    rows=snapshot['unassigned']+[r for z in snapshot['zones'] for r in z['rooms']]
    if (len({r['name'] for r in rows})!=len(rows) or len({r['udn'] for r in rows})!=len(rows)
            or not all(r['name'] and _UUID.fullmatch(r['udn']) for r in rows)):
        raise ValueError('Raumfeld room identity ambiguous')
    return {r['name']:r for r in rows}


def _exact_device(music,target):
    devices=[d['id'] for d in music._devices() if d.get('name')==target and d.get('id') and not d.get('is_restricted')]
    if len(devices)>1:raise ValueError('Spotify device ambiguous')
    return devices[0] if devices else None


def fresh_controllers(path):
    """Probe discovered host addresses, not cached zone states, on a write."""
    hosts=list(dict.fromkeys(urlsplit(x['location']).hostname for x in cached_speakers(path)))
    with _lock:
        cache=_cache.get(str(path))
        for client,_ in cache[1] if cache else ():
            if isinstance(client,ZoneClient):
                host=urlsplit(client.base).hostname
                if host not in hosts:hosts.append(host)
    def probe(host):
        try:
            client=ZoneClient(host)
            return client,client.snapshot()
        except (OSError,ValueError,RuntimeError,ET.ParseError):return None
    if not hosts:return []
    with ThreadPoolExecutor(max_workers=min(6,len(hosts))) as pool:
        return unique_snapshots([row for row in pool.map(probe,hosts) if row])


def controller_for_room(path,target):
    matches=[]
    for client,snapshot in fresh_controllers(path):
        rooms=_room_rows(snapshot)
        if target in rooms:matches.append((client,snapshot))
    if len(matches)!=1:raise ValueError('Raumfeld target unavailable or ambiguous')
    return matches[0]


def _switch_plan(snapshot,target,state,allowed):
    """Permit a global mode switch only for the authenticated account's zone.
    Unrelated native groups, playing/unknown native zones and other active
    Connect sessions must not be changed."""
    rooms=_room_rows(snapshot)
    if target not in rooms or snapshot['mode'].lower()!='multiroom':
        raise ValueError('Raumfeld mode or target changed')
    if allowed is not None and target not in allowed:raise ValueError('Raumfeld target not allowed')
    active=[z for z in snapshot['zones'] if z.get('spotify')=='active']
    if len(active)>1:raise ValueError('Another Spotify group is active')
    owned=active[0] if active else None
    group=tuple(names(owned)) if owned else ()
    if owned:
        if not _UUID.fullmatch(owned['udn']) or not same_source(state.get('source'),group) or not state.get('device_id') or not state.get('track_id'):
            raise ValueError('Spotify group ownership not confirmed')
        if allowed is not None and not set(group)<=set(allowed):
            raise ValueError('Another room of the Spotify group is not allowed')
    elif state.get('playing') and any(n in rooms for n in source_names(state.get('source'))):
        raise ValueError('Spotify group ownership not confirmed')
    if any(r['name'] not in group and r.get('transport') not in _IDLE for r in active_rooms(snapshot)):
        raise ValueError('Another Spotify session is active or unknown')
    if idle_native_zones(snapshot,group) is None:
        raise ValueError('Another native playback group is active or unknown')
    return (rooms[target]['udn'],owned['udn'] if owned else '',tuple(sorted((rooms[n]['udn'],tuple(sorted(rooms[n]['renderers']))) for n in group)),
            tuple(sorted(group)),idle_native_zones(snapshot,group))


def _single_mode_switch(client,resolver,music,target,allowed,*,snapshot=None,state=None):
    """Return fresh exact Spotify device ID and original playback state.
    No retry of a mode or playback write. Caller holds the audio job reservation."""
    def read():
        return resolver.enrich(client.snapshot(),source='',client=client)
    if snapshot is None:snapshot=read()
    else:snapshot=resolver.enrich(snapshot,source='',client=client)
    if state is None:state=playback_sample(music)
    plan=_switch_plan(snapshot,target,state,allowed)
    uid,zone,identities,group,idle=plan
    original=dict(state)
    track=state.get('track_id')
    if zone and state.get('playing'):
        music.command('pause',device_id=state['device_id'])
        def paused():
            s=playback_sample(music)
            if s.get('track_id')!=track or not same_source(s.get('source'),group) or s.get('device_id')!=state['device_id']:
                raise RuntimeError('Spotify session changed while pausing')
            return s if not s.get('playing') and s.get('ha_state')=='paused' else None
        wait_for(paused,timeout=8,interval=1,stage='Spotify pause before single-room mode')
    # Revalidate topology and ownership after the pause. The zone's Spotify
    # marker may disappear once paused; verify its identity independently.
    fresh=read()
    cur=playback_sample(music)
    if zone:
        if cur.get('playing') or cur.get('track_id')!=track or cur.get('device_id')!=state['device_id'] or not same_source(cur.get('source'),group):
            raise RuntimeError('Spotify playback changed before mode switch')
        owned=group_confirm(fresh,group)
        if not owned or owned['udn']!=zone:raise ValueError('Raumfeld group changed')
        # A pause can de-activate this zone; it remains our verified zone.
        if owned.get('spotify')!='active':
            owned=dict(owned,spotify='active')
            fresh={**fresh,'zones':[owned if z['udn']==zone else z for z in fresh['zones']]}
    elif cur.get('source')!=state.get('source') or cur.get('playing')!=state.get('playing') or cur.get('track_id')!=track:
        raise ValueError('Spotify playback changed before mode switch')
    if _switch_plan(fresh,target,cur,allowed)!=plan:
        raise ValueError('Raumfeld group changed before mode switch')
    client.write('setSpotifyMode',mode='singleRoom')
    def mode_ready():
        after=client.snapshot()
        room=_room_rows(after).get(target)
        if not room or room['udn']!=uid:raise RuntimeError('Raumfeld room changed')
        return after if after['mode'].lower()=='singleroom' else None
    wait_for(mode_ready,timeout=12,interval=.5,stage='Raumfeld single-room mode')
    def device_ready():
        current=playback_sample(music)
        # A disappeared context is expected while Connect re-registers.
        # Never overwrite an unrelated playback started meanwhile.
        if (zone and current.get('playing')) or (current.get('track_id') and track and current['track_id']!=track) or (not zone and current.get('playing') and (not state.get('playing') or current.get('device_id')!=state.get('device_id') or current.get('source')!=state.get('source'))):
            raise RuntimeError('Spotify playback changed after mode switch')
        return _exact_device(music,target)
    device=wait_for(device_ready,timeout=15,interval=1,stage='Spotify single-room device discovery')
    return device,original


def restore_single_playback(client,resolver,music,target,allowed,snapshot,state):
    """Last member removal: keep the original account's playback/paused state."""
    device,original=_single_mode_switch(client,resolver,music,target,allowed,snapshot=snapshot,state=state)
    track=original.get('track_id')
    if not track:raise RuntimeError('Spotify session identity missing')
    music._api('/me/player','PUT',{'device_ids':[device],'play':False})
    def transferred():
        current=playback_sample(music)
        if current.get('track_id') and current['track_id']!=track:raise RuntimeError('Spotify session changed')
        if current.get('playing') and (current.get('device_id')!=device or current.get('source')!=target):
            raise RuntimeError('Spotify source changed')
        return current if current.get('device_id')==device and current.get('source')==target and current.get('track_id')==track else None
    current=wait_for(transferred,timeout=15,interval=1,stage='Spotify single-room transfer')
    if original.get('playing') and not current.get('playing'):
        music.command('play',device_id=device)
        wait_for(lambda:(lambda s:s and s.get('playing'))(transferred()),timeout=12,interval=1,stage='Spotify single-room resume')
    elif not original.get('playing') and current.get('playing'):
        raise RuntimeError('Spotify paused state changed')
    return client.snapshot()


def is_native_target(path,target):
    from curnt.services.raumfeld_radio import known_rooms
    return isinstance(target,str) and ',' not in target and target in known_rooms(path)


from contextlib import contextmanager

@contextmanager
def playback_target(path,music,target,allowed=None,*,exact=False,new_playback=False):
    """Explicit native playback start/transfer. Keep a valid group if it
    includes the target; otherwise prepare single-room mode if necessary.
    Hold the shared mutation reservation through the subsequent Spotify write."""
    global _job,_generation
    path=str(path)
    if not is_native_target(path,target):
        device=_exact_device(music,target) if exact else music._device_id(target)
        if not device:raise ValueError('Spotify device missing or ambiguous')
        yield device,None
        return
    marker=object();switch_attempted=False
    with _lock:
        if _job is not None or radio_busy():raise ValueError('Audio group action already running')
        _job=marker;_generation+=1
    try:
        from curnt.services import raumfeld_radio as radio
        with radio._WRITE:
            client,snapshot=controller_for_room(path,target)
            state=playback_sample(music)
            room=_room_rows(snapshot).get(target)
            if not room:raise ValueError('Raumfeld room unavailable')
            mode=snapshot['mode'].lower()
            if mode not in ('singleroom','multiroom'):raise ValueError('Unknown Raumfeld Spotify mode')
            if allowed is not None and target not in allowed:raise ValueError('Raumfeld target not allowed')
            resolver=_resolver(path)
            rooms=_room_rows(snapshot)
            source=source_names(state.get('source'))
            if new_playback and state.get('playing') and set(source)&rooms.keys() and target not in source:
                raise ValueError(SPOTIFY_ELSEWHERE)
            if mode=='singleroom' and new_playback:
                snapshot=resolver.enrich(snapshot,source=target,client=client)
                for other in active_rooms(snapshot):
                    if other['name']==target:continue
                    if other.get('transport')=='PLAYING':raise ValueError(SPOTIFY_ELSEWHERE)
                    if other.get('transport') not in _IDLE:raise ValueError('Spotify Gruppenstatus nicht bestätigt. Bitte Lautsprecher prüfen.')
            if mode=='multiroom':
                # For a new start, a paused/stopped Connect group is no longer
                # a playback target. For takeover, retain the account's context.
                keep=source if state.get('playing') or not new_playback else ()
                stale=[z for z in snapshot['zones'] if (z.get('spotify')=='active' or (new_playback and not state.get('playing') and z.get('spotify')=='inactive')) and not same_source(','.join(names(z)),keep)]
                if stale:
                    switch_attempted=True
                    def safe_cleanup():
                        current=playback_sample(music)
                        if current.get('playing') and (not state.get('playing') or not same_source(current.get('source'),source) or current.get('track_id')!=state.get('track_id')):
                            raise ValueError(SPOTIFY_ELSEWHERE)
                    snapshot=_prune_idle_spotify(client,resolver,music,snapshot,keep=keep,guard=safe_cleanup,master_cleanup=new_playback and not state.get('playing'))
                    safe_cleanup()
                    if new_playback and not state.get('playing'):state=playback_sample(music)
                group=[z for z in snapshot['zones'] if z.get('spotify')=='active' and target in names(z)]
                if group:
                    if len(group)!=1 or not same_source(state.get('source'),names(group[0])) or not state.get('device_id'):
                        raise ValueError('Spotify group ownership not confirmed')
                    if len(names(group[0]))>1:
                        if exact:raise ValueError('Bitte für diese Hörspiel-Funktion einen einzelnen Lautsprecher wählen')
                        # Verify the currently advertised ID, not a stale name.
                        device=_exact_device(music,state['source'])
                        if device!=state['device_id']:raise ValueError('Spotify group device changed')
                    else:
                        device=_exact_device(music,target)
                        if not device:
                            switch_attempted=True
                            device,state=_single_mode_switch(client,_resolver(path),music,target,allowed,snapshot=snapshot,state=state)
                elif state.get('source')==target and state.get('device_id') and _exact_device(music,target)==state['device_id']:
                    # Already a verified individual Connect session; no mode
                    # mutation is needed even if firmware kept multiRoom.
                    device=state['device_id']
                else:
                    switch_attempted=True
                    # An interrupted first join can leave an empty native zone
                    # with several rooms and no Spotify marker. Only detach
                    # the explicitly requested room, and only on verified
                    # NO_MEDIA_PRESENT with all affected rooms authorized.
                    if new_playback and not state.get('playing'):
                        partial=next((z for z in snapshot['zones'] if target in names(z) and len(z['rooms'])==2 and z.get('spotify') is None),None)
                        if partial and (allowed is None or set(names(partial))<=set(allowed)) and resolver.zone_transport(partial,client)=='NO_MEDIA_PRESENT':
                            fresh=client.snapshot()
                            current=playback_sample(music)
                            if topology_key(fresh)!=topology_key(snapshot) or current.get('playing'):raise ValueError('Raumfeld group changed')
                            client.write('dropRoomJob',roomUDN=room['udn'])
                            snapshot=wait_for(lambda:(lambda s:s if any(r['udn']==room['udn'] for r in s['unassigned']) else None)(client.snapshot()),stage='empty zone detach')
                    device,state=_single_mode_switch(client,resolver,music,target,allowed,snapshot=snapshot,state=state)
            else:
                device=_exact_device(music,target)
                if not device:
                    if not new_playback:raise ValueError('Spotify single-room device unavailable')
                    from curnt.services.spotify_connect import recover
                    device=recover(path,music,target,client,resolver,snapshot,state)
            yield device,state
    finally:
        # Even a failed mode switch may have changed the network topology.
        if switch_attempted:
            try:
                from curnt.services import raumfeld_radio
                raumfeld_radio.topology_changed(path)
            except Exception:LOG.warning('Radio topology invalidation failed',exc_info=True)
        with _lock:
            _cache.pop(path,None)
            # A native playback start/transfer can change individual Connect
            # markers even without setSpotifyMode. Never publish the pre-start
            # topology again after this reservation is released.
            _job=None


def _group_locations(snapshot, source, resolver, client=None, *, spotify=True):
    """Only physical renderers confirmed by exact UUID in the current group."""
    expected=set(source_names(source))
    if not expected:return {}
    zone=group_confirm(snapshot,expected,active=spotify)
    if not zone or (spotify and snapshot['mode'].lower()!='multiroom') or (not spotify and zone.get('spotify')=='active'):return {}
    ids={r['name']:r['renderers'][0].lower() for r in zone['rooms']
         if len(r.get('renderers',[]))==1 and _UUID.fullmatch(r['renderers'][0])}
    with resolver.lock:
        if not resolver.locations and resolver.last_scan is None and not resolver.force_scan:
            resolver.locations=resolver.index(cached_speakers(resolver.path))
        inventory=resolver.inventory(client) if client is not None else {}
        missing=set(ids.values())-set(resolver.locations)-set(inventory)
        if (missing or resolver.force_scan) and (resolver.last_scan is None or time.monotonic()-resolver.last_scan>=15):
            resolver.last_scan=time.monotonic();resolver.force_scan=False
            try:resolver.locations=resolver.index(discover(timeout=5))
            except Exception:
                resolver.locations={}
                LOG.warning('Raumfeld group renderer discovery failed',exc_info=True)
        return {name:loc for name,uid in ids.items() if (loc:=inventory[uid] if uid in inventory else resolver.locations.get(uid))}


def native_rendering(zone,resolver,client,force=False):
    from curnt.services.raumfeld_rendering import ZoneRendering
    loc=resolver.inventory(client,force).get(zone['udn'].lower())
    if not loc:return None
    try:return ZoneRendering(loc,zone['udn'])
    except (OSError,ValueError,RuntimeError,ET.ParseError):return None


def sample_group_volumes(snapshot,zone,resolver,client,spotify=True):
    sample=snapshot if spotify else zone
    from curnt.services.raumfeld_radio import _volume
    native=native_rendering(zone,resolver,client)
    volumes={}
    if native:
        try:
            if native.supports('GetVolume') and native.supports('SetVolume',value=True):
                sample['group_level']=native.volume()
            if native.supports('GetRoomVolume',room=True) and native.supports('SetRoomVolume',room=True,value=True):
                for room in zone['rooms']:
                    volumes[room['name']]=native.volume(room['udn'])
        except (OSError,ValueError,RuntimeError,KeyError):pass
    if len(volumes)!=len(zone['rooms']):
        locations=_group_locations(snapshot,','.join(names(zone)),resolver,client,spotify=spotify)
        for room in zone['rooms']:
            name=room['name']
            if name in volumes or name not in locations:continue
            try:volumes[name]=_volume(locations[name],expected_udn=room['renderers'][0])
            except Exception:
                with resolver.lock:resolver.force_scan=True
    sample['group_volumes']=volumes
    if 'group_level' not in sample and len(volumes)==len(zone['rooms']):sample['group_level']=max(volumes.values(),default=0)


def group_options(path,key,state,target,allowed):
    path=str(path)
    source=state.get('source') or ''
    active=set(source_names(source))
    cached=_cache.get(path)
    paused_group=bool(cached and time.monotonic()-cached[0]<=30 and any(s['mode'].lower()=='multiroom' and group_confirm(s,active,active=True) for _,s in cached[1]))
    if (not state.get('playing') and not paused_group) or target not in active or not active<=set(allowed):
        with _lock:
            result=_results.get(key)
            if result and (result[5] if len(result)>5 else result[1])==target and time.monotonic()-result[0]<120:
                if result[2] in ('pending','failed'):return {'group_job':result[2],'group_action':result[3] if len(result)>3 else 'join','group_error':result[4] if len(result)>4 else None,'group_speakers':[]}
        return {}
    with _lock:
        cache=_cache.get(path)
        result=_results.get(key)
        if result and ((result[5] if len(result)>5 else result[1])!=target or time.monotonic()-result[0]>=120):result=None
        info={'group_source':source,'group_job':'pending' if _job is not None else result[2] if result else None,'group_action':result[3] if result and len(result)>3 else None,'group_error':result[4] if result and len(result)>4 else None,'group_speakers':[]}
        cache=request_refresh(path)
        snapshots=cache[1] if cache else []
        in_flight=_job is not None or radio_busy()
        for name,label in allowed.items():
            member=name in active
            action='leave' if member else 'join'
            plans=plans_for(snapshots,source,name,action)
            available=len(plans)==1 and not in_flight
            reason=None
            if not member and not available:
                if in_flight:reason='busy'
                elif cache is None:reason='checking'
                elif not snapshots:reason='unreachable'
                elif len(plans)>1:reason='ambiguous'
                else:
                    reasons={blocked_reason(s,source,name) for _,s in snapshots}
                    reason=next(iter(reasons)) if len(reasons)==1 else 'group_unavailable'
            info['group_speakers'].append({'target':name,'name':label,'member':member,
                'action':action if available else None,**({'reason':reason} if reason else {})})
        # Volume data are sampled by the same topology refresh, not per UI poll.
        matched=[s for _,s in unique_snapshots(snapshots) if group_confirm(s,active,active=True)]
        if len(matched)==1:
            volumes=matched[0].get('group_volumes',{})
            if type(matched[0].get('group_level')) is int:info['group_level']=matched[0]['group_level']
            for row in info['group_speakers']:
                if row['target'] in volumes:row['volume']=volumes[row['target']]
        return info


def _volume_transaction(path,music,source,member,value,whole,client,*,spotify=True):
    # Serialize through the job reservation, never hold the status lock while
    # communicating with Spotify/UPnP. Re-read the actual topology before writes.
    if spotify:
        state=playback_sample(music)
        if not same_source(state.get('source',''),source_names(source)):raise ValueError('Wiedergabegruppe geändert')
    snapshot=client.snapshot()
    resolver=_resolver(path)
    zone=group_confirm(snapshot,source_names(source),active=spotify)
    if not zone or (spotify and snapshot['mode'].lower()!='multiroom') or (not spotify and zone.get('spotify')=='active'):raise ValueError('Wiedergabegruppe geändert')
    native=native_rendering(zone,resolver,client,True)
    room_ids={r['name']:r['udn'] for r in zone['rooms']}
    if not whole and member not in room_ids:raise ValueError('Lautsprecher nicht in Gruppe')
    action='Volume' if whole else 'RoomVolume'
    native_room=None if whole else room_ids[member]
    if native and native.supports('Get'+action,room=not whole) and native.supports('Set'+action,room=not whole,value=True):
        # Check the getter before writing; once sent, never fall back to another setter.
        try:native.volume(native_room)
        except (OSError,ValueError,RuntimeError,KeyError):native=None
    else:native=None
    if native:
        native.volume(native_room,value)
        wait_for(lambda:native.volume(native_room)==value,timeout=4,interval=.5,stage='native room/group volume')
        observed={}
        if native.supports('GetRoomVolume',room=True):
            for name,uid in room_ids.items():
                try:observed[name]=native.volume(uid)
                except (OSError,ValueError,RuntimeError,KeyError):continue
        level=value if whole else None
        if not whole and native.supports('GetVolume'):
            try:level=native.volume()
            except (OSError,ValueError,RuntimeError,KeyError):pass
    else:
        # Legacy fallback is also expressed in Raumfeld's max-room-volume scale.
        locations=_group_locations(snapshot,source,resolver,client,spotify=spotify)
        if whole:
            if set(locations)!=set(source_names(source)):raise ValueError('Nicht alle Lautsprecher erreichbar')
        elif member not in locations:raise ValueError('Lautsprecher nicht erreichbar')
        from curnt.services.raumfeld_radio import _volume
        ids={r['name']:r['renderers'][0] for r in zone['rooms'] if len(r.get('renderers',[]))==1}
        if not set(locations)<=set(ids):raise ValueError('Lautsprecheridentität nicht eindeutig')
        if whole:
            before={n:_volume(loc,expected_udn=ids[n]) for n,loc in locations.items()}
            highest=max(before.values(),default=0)
            desired={n:round(v*value/highest) if highest else value for n,v in before.items()}
        else:desired={member:value}
        for n,v in desired.items():_volume(locations[n],v,expected_udn=ids[n])
        def confirmed():
            observation={n:_volume(locations[n],expected_udn=ids[n]) for n in desired}
            return observation if all(observation[n]==v for n,v in desired.items()) else None
        observed=wait_for(confirmed,timeout=4,interval=.5,stage='speaker volume')
        for n,loc in locations.items():
            if n not in observed:
                try:observed[n]=_volume(loc,expected_udn=ids[n])
                except Exception:continue
        level=max(observed.values()) if len(observed)==len(room_ids) else None
    fresh=client.snapshot()
    current_zone=group_confirm(fresh,source_names(source),active=spotify)
    if not current_zone or (not spotify and current_zone.get('spotify')=='active') or current_zone['udn']!=zone['udn'] or sorted((r['udn'],tuple(sorted(r['renderers']))) for r in current_zone['rooms'])!=sorted((r['udn'],tuple(sorted(r['renderers']))) for r in zone['rooms']):raise ValueError('Wiedergabegruppe geändert')
    sample=fresh if spotify else current_zone
    sample['group_volumes']=observed
    if level is not None:sample['group_level']=level
    if native and len(observed)<len(room_ids):sample_group_volumes(fresh,current_zone,resolver,client,spotify=spotify)
    return client,fresh


def start_volume(path,key,music,source,member,value,whole=False,anchor=None):
    path=str(path)
    if type(value) is not int or not 0<=value<=100:raise ValueError('Ungültige Lautstärke')
    if not whole and member not in source_names(source):raise ValueError('Lautsprecher nicht in der Gruppe')
    with _lock:
        cache=_cache.get(path)
        if _job is not None or radio_busy() or not cache or time.monotonic()-cache[0]>30:raise ValueError('Gruppe nicht verfügbar; Status aktualisieren')
        candidates=[c for c,s in unique_snapshots(cache[1]) if group_confirm(s,source_names(source),active=True)]
        if len(candidates)!=1:raise ValueError('Gruppe nicht eindeutig')
        client=candidates[0]
        if isinstance(client,ZoneClient):client=ZoneClient(urlsplit(client.base).hostname)
        return _launch(path,key,member,'group_level' if whole else 'group_volume',anchor or member,
            lambda:_volume_transaction(path,music,source,member,value,whole,client),music)
