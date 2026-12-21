"""Read-only Spotify-zone diagnostic and fail-closed join workflow.

Normal Raumfeld zone writes are not evidence of Spotify zone write support.
No live adapter is registered until verified on hardware.
"""
from dataclasses import dataclass
import xml.etree.ElementTree as ET
from curnt.services.tufty_timer_audio import _lan_ip, _safe_open, MAX_DESCRIPTION
from curnt.services.raumfeld_multiroom import members

@dataclass(frozen=True)
class JoinPlan:
    source: str
    target: str
    expected: str
    zone: str
    room: str


def parse_zones(raw):
    if len(raw)>MAX_DESCRIPTION or b'<!' in raw: raise ValueError('Unsafe zone response')
    root=ET.fromstring(raw)
    if root.tag!='zoneConfig': raise ValueError('Not a Raumfeld zone configuration')
    def room(r):
        return {'name':r.get('name',''),'udn':r.get('udn',''), 'spotify': [x.get('spotifyConnect') for x in r.iter() if x.get('spotifyConnect') is not None], 'renderers': [x.get('udn','') for x in r.findall('renderer')], **({'power_state':r.get('powerState')} if r.get('powerState') else {})}
    return {'mode':root.get('spotifyMode',''), 'zones':[{'udn':z.get('udn',''),'spotify':z.get('spotifyConnect'),'rooms':[room(r) for r in z.findall('room')]} for z in root.findall('./zones/zone')], 'unassigned':[room(r) for r in root.findall('./unassignedRooms/room')]}


def read_zones(host):
    return parse_zones(read_raw_zones(host))

def read_raw_zones(host):
    from curnt.services.raumfeld_live import ZoneClient
    raw,_=ZoneClient(host)._read('/getZones')
    if len(raw)>MAX_DESCRIPTION or b'<!' in raw: raise ValueError('Unsafe zone response')
    return raw


def plan(snapshot,source,target):
    if snapshot['mode'].lower()!='multiroom': raise ValueError('Spotify Multiroom mode not verified')
    rooms=members(source) if ',' in source else (source,)
    if not rooms or not target or ',' in target or target in rooms: raise ValueError('Invalid target')
    zones=snapshot['zones']; all_rooms=[r for z in zones for r in z['rooms']]+snapshot['unassigned']
    names=[r['name'] for r in all_rooms]; ids=[r['udn'] for r in all_rooms]
    if not all(names) or not all(ids) or len(names)!=len(set(names)) or len(ids)!=len(set(ids)): raise ValueError('Ambiguous room identity')
    matching=[z for z in zones if set(r['name'] for r in z['rooms'])==set(rooms)]
    targets=[r for r in snapshot['unassigned'] if r['name']==target]
    if len(matching)!=1 or not matching[0]['udn'] or len(targets)!=1: raise ValueError('Exact source zone or unassigned target missing')
    return JoinPlan(source,target,source+','+target,matching[0]['udn'],targets[0]['udn'])


def join(adapter, playback, source, target):
    """Protocol contract for a future verified Spotify-specific adapter.
    No unverified mutation or blind playback restart; failures are explicit.
    Playback must implement state, pause, wait_paused, wait_target,
    transfer_paused, wait_transferred and resume with source/session checks.
    """
    if not getattr(adapter,'spotify_write_verified',False): raise ValueError('Spotify group mutation unverified')
    p=plan(adapter.snapshot(),source,target)
    session=playback.state()
    if session.get('source')!=source or session.get('playing') is not True: raise ValueError('Source no longer playing')
    playback.pause(source)
    if not playback.wait_paused(source,session): raise RuntimeError('Pause not confirmed')
    if plan(adapter.snapshot(),source,target)!=p: raise RuntimeError('Room membership changed after pause')
    adapter.add(p)
    if not adapter.confirm(p): raise RuntimeError('Group not confirmed; playback remains paused')
    if not playback.wait_target(p.expected): raise RuntimeError('Spotify target not available; playback remains paused')
    playback.transfer_paused(p.expected)
    if not playback.wait_transferred(p.expected,session): raise RuntimeError('Transfer not confirmed; playback remains paused')
    playback.resume(p.expected)
    return p.expected
