"""Master-wide audio targets for the Tufty timer.

A target is either an existing, LAN-validated Raumfeld UPnP URL or a strictly
validated `ha:media_player.*` entity ID.  No automatic inference that Spotify
Connect can play arbitrary MP3s.  HA capabilities are taken from the entity's
reported supported_features, not a speaker name or brand guess.

This is deliberately a thin adapter around the existing Raumfeld transport;
there is no new background discovery worker or separate audio queue.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import urllib.parse
from pathlib import Path

from curnt.services import tufty_timer_audio as upnp

HA_PREFIX = 'ha:'
HA_ID = re.compile(r'media_player\.[a-z0-9_]{1,100}\Z')
PLAY_MEDIA = 512
MEDIA_ANNOUNCE = 1048576
HA_FILE = 'tufty_ha_audio_speakers.json'


def is_ha_target(target):
    return isinstance(target, str) and target.startswith(HA_PREFIX)


def validate_target(target):
    if is_ha_target(target):
        eid = target[len(HA_PREFIX):]
        if not HA_ID.fullmatch(eid):
            raise ValueError('Ungültiger Home-Assistant-Mediaplayer')
        return HA_PREFIX + eid
    return upnp.validate_location(target)


def _ha():
    from curnt.services.room_control import HA
    from curnt.web_setup import read_private
    return HA(read_private())


def _media_features(state):
    if not isinstance(state, dict):
        return 0
    try:
        features = (state.get('attributes') or {}).get('supported_features', 0)
        return int(features) if not isinstance(features, bool) else 0
    except (ValueError, TypeError):
        return 0


def catalogue(states, domains=None):
    """Return *possible* MP3 targets (not an MP3-playback guarantee)."""
    if isinstance(states, dict):
        states = states.values()
    result = []
    seen = set()
    domains = domains or {}
    for state in states:
        if not isinstance(state, dict):
            continue
        eid = state.get('entity_id')
        if not isinstance(eid, str) or not HA_ID.fullmatch(eid) or eid in seen:
            continue
        features = _media_features(state)
        if not features & PLAY_MEDIA or domains.get(eid) in NON_URL_DOMAINS:
            continue
        attrs = state.get('attributes') or {}
        name = str(attrs.get('friendly_name') or eid).strip()[:100] or eid
        announce = bool(features & MEDIA_ANNOUNCE)
        result.append({'name': name, 'location': HA_PREFIX+eid, 'source': 'ha',
                       'mode': 'announce' if announce else 'direct'})
        seen.add(eid)
    return sorted(result, key=lambda x: (x['name'].casefold(),x['location']))[:100]


def cached_ha(private_dir):
    try:
        data = json.loads((Path(private_dir) / HA_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    result = []
    seen = set()
    for entry in data[:100]:
        if not isinstance(entry, dict):
            continue
        try:
            location = validate_target(entry.get('location',''))
        except (ValueError, TypeError):
            continue
        if not is_ha_target(location) or location in seen:
            continue
        seen.add(location)
        result.append({'name':str(entry.get('name') or location).strip()[:100],
                       'location':location, 'source':'ha',
                       'mode':'announce' if entry.get('mode')=='announce' else 'direct'})
    return result


def save_ha(private_dir, speakers):
    """Refresh HA device list on explicit user action; use an atomic private file."""
    private = Path(private_dir)
    private.mkdir(parents=True, exist_ok=True)
    records = cached_ha_from_items(speakers)
    target = private / HA_FILE
    tmp = target.with_name(target.name+'.tmp.'+str(os.getpid()))
    try:
        tmp.write_text(json.dumps(records,ensure_ascii=False),encoding='utf-8')
        os.chmod(tmp,0o600)
        os.replace(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    return records


def cached_ha_from_items(items):
    result = []
    seen = set()
    for entry in items[:100]:
        if not isinstance(entry,dict):
            continue
        try: location = validate_target(entry.get('location',''))
        except (ValueError,TypeError): continue
        if not is_ha_target(location) or location in seen: continue
        seen.add(location)
        result.append({'name':str(entry.get('name') or location).strip()[:100],
                       'location':location, 'source':'ha',
                       'mode':'announce' if entry.get('mode')=='announce' else 'direct'})
    return result


# Explicit HA discovery only. No added periodic requests or native discovery.
GROUP_DOMAINS={'sonos','heos','linkplay','musiccast','yamaha_musiccast','bluesound','music_assistant'}
# Alexa media requests are provider/search phrases, not arbitrary audio URLs.
NON_URL_DOMAINS={'alexa_devices','alexa_media','spotify'}
DOMAIN_FILE='ha_audio_domains.json'
GROUPING=524288
GROUP_FILE='ha_audio_group_domains.json'


def discover_domains(client, ids):
    ids=[eid for eid in ids if HA_ID.fullmatch(eid)]
    if not ids:return {}
    template=('{% set ns = namespace(out={}) %}{% for eid in '+json.dumps(ids)+' %}'
              '{% set entry = config_entry_id(eid) %}{% if entry %}'
              '{% set ns.out = dict(ns.out, **{eid: config_entry_attr(entry, "domain")}) %}'
              '{% endif %}{% endfor %}{{ ns.out | to_json }}')
    try: result=client.request('/api/template',{'template':template})
    except Exception:return {}
    if not isinstance(result,dict):return {}
    return {eid:domain for eid,domain in result.items() if eid in ids and isinstance(domain,str) and re.fullmatch(r'[a-z0-9_]{1,100}',domain)}

def discover_group_domains(client, ids, extra_domains=()):
    return {eid:d for eid,d in discover_domains(client,ids).items() if d in GROUP_DOMAINS | set(extra_domains)}

def normalize_uri(uri, domain):
    if domain=='sonos' and isinstance(uri,str) and uri.startswith('x-rincon-mp3radio://'):
        underlying=uri[len('x-rincon-mp3radio://'):]
        if underlying.startswith(('https://','http://')):return underlying
    return uri

def media_type(client, eid, url, *, direct=False, domain=None):
    if domain is None:domain=discover_domains(client,[eid]).get(eid)
    if domain in NON_URL_DOMAINS:raise ValueError('This audio output does not support direct stream URLs')
    if domain=='heos':
        if len(url)>255:raise ValueError('HEOS audio URL exceeds 255 characters')
        return 'url'
    return 'audio/mpeg' if direct else 'music'

def independent_state(state):
    eid=state.get('entity_id')
    value=(state.get('attributes') or {}).get('group_members')
    if value is None:return not bool(_media_features(state)&GROUPING)
    return isinstance(value,list) and (value==[] or value==[eid])

def provider_domains(path):
    try:
        data=json.loads((Path(path)/DOMAIN_FILE).read_text())
        return {k:v for k,v in data.items() if HA_ID.fullmatch(k) and isinstance(v,str)}
    except (OSError,ValueError,AttributeError):return {}



def group_domains(path):
    try:
        data=json.loads((Path(path)/GROUP_FILE).read_text())
        return {k:v for k,v in data.items() if HA_ID.fullmatch(k) and isinstance(v,str) and v in GROUP_DOMAINS}
    except (OSError,ValueError,AttributeError):return {}


def refresh_ha(private_dir, *, ha=None):
    client = ha if ha is not None else _ha()
    # Successful zero results must clear stale HA candidates; failed requests
    # must leave the existing cache alone.
    states=client.states()
    candidates=catalogue(states)
    domains=discover_domains(client,[r['location'][len(HA_PREFIX):] for r in candidates])
    records=save_ha(private_dir,catalogue(states,domains))
    from curnt.atomic_io import atomic_write_json
    atomic_write_json(Path(private_dir)/DOMAIN_FILE,domains,mode=0o600)
    atomic_write_json(Path(private_dir)/GROUP_FILE,{k:v for k,v in domains.items() if v in GROUP_DOMAINS},mode=0o600)
    return records


def cached_outputs(private_dir):
    results = [{'name':item['name'], 'location':item['location'], 'source':'raumfeld',
                'mode':'upnp'} for item in upnp.cached_speakers(private_dir)]
    results += cached_ha(private_dir)
    from curnt.services import silk_discovery
    snap=silk_discovery.read(private_dir)
    if not snap.get('at'):return results
    def suitable(row):
        loc=row['location']
        if row['source']=='ha':
            return snap.get('ha_status')!='ok' or loc[3:] in snap.get('ha_ids',[])
        if 'SSDP' in snap.get('errors',[]):return True
        observed=[x for x in snap.get('devices',[]) if x.get('url')==loc and x.get('kind')=='raumfeld']
        if not observed:return True
        ids={x.get('id','').casefold() for x in observed if x.get('avtransport')}
        expected=(snap.get('audio_identity') or {}).get(loc,'').casefold()
        return len(ids)==1 and (not expected or ids=={expected})
    return [row for row in results if suitable(row)]


def _ha_state(target, *, ha=None):
    eid = validate_target(target)[len(HA_PREFIX):]
    client = ha if ha is not None else _ha()
    state = client.state(eid)
    if not isinstance(state, dict) or state.get('entity_id') != eid:
        raise ValueError('Home-Assistant-Mediaplayer nicht verfügbar')
    if state.get('state') in ('unknown','unavailable'):
        raise ValueError('Home-Assistant-Lautsprecher nicht erreichbar')
    if not _media_features(state) & PLAY_MEDIA:
        raise ValueError('Lautsprecher kann keine Medien per HA abspielen')
    return client, state


def playback_identity(state):
    attrs = state.get('attributes') or {}
    return {'uri': str(attrs.get('media_content_id') or ''),
            'source': str(attrs.get('source') or '')}


def target_mode(target, *, ha=None):
    if not is_ha_target(target): return 'upnp'
    _, state = _ha_state(target,ha=ha)
    return 'announce' if _media_features(state) & MEDIA_ANNOUNCE else 'direct'


def play(target, url, *, ha=None):
    """Play once; return mode and a per-source baseline for repeat guards.

    Without MEDIA_ANNOUNCE, never overwrite active/paused music. A direct
    MP3 may play only on an otherwise idle player, and is never auto-resumed.
    """
    if not is_ha_target(target):
        upnp.play(target,url)
        return {'mode':'upnp'}
    client,state = _ha_state(target,ha=ha)
    mode = 'announce' if _media_features(state) & MEDIA_ANNOUNCE else 'direct'
    if mode == 'direct' and (state.get('state') not in ('idle','off','standby') or not independent_state(state)):
        raise ValueError('MP3-Ausgabe würde laufende Musik unterbrechen; keine sichere Wiederherstellung möglich')
    eid=validate_target(target)[len(HA_PREFIX):]
    kind=media_type(client,eid,url,direct=mode=='direct')
    # Recheck after the provider lookup, immediately before sending.
    latest=client.state(eid)
    if latest.get('entity_id')!=eid or latest.get('state') in ('unknown','unavailable') or not _media_features(latest)&PLAY_MEDIA or (mode=='announce' and not _media_features(latest)&MEDIA_ANNOUNCE) or (mode=='direct' and (latest.get('state') not in ('idle','off','standby') or not independent_state(latest))):
        raise ValueError('Audio state changed')
    baseline = playback_identity(latest)
    client.service('media_player','play_media',{
        'entity_id': validate_target(target)[len(HA_PREFIX):],
        'media_content_id': url,
        'media_content_type': kind,
        **({'announce':True} if mode=='announce' else {})})
    return {'mode':mode,'baseline':baseline}


def owned(target,url,*,mode='upnp',baseline=None,ha=None):
    """No new chime after another source has been selected."""
    if not is_ha_target(target):
        return upnp.current_uri(target)==url
    client,state = _ha_state(target,ha=ha)
    live = playback_identity(state)
    if mode == 'announce':
        # An announcement overlays media; the original identity should stay
        # unchanged. Do not send further alarms if a user changed it.
        return isinstance(baseline,dict) and live == baseline
    return independent_state(state) and live['uri'] == url


def stop_if_ours(target,url,*,mode='upnp',ha=None):
    if not is_ha_target(target):
        return upnp.stop_if_ours(target,url)
    if mode == 'announce':
        # Stopping Sonos here could stop the user's underlying music.
        return False
    client,state = _ha_state(target,ha=ha)
    if not independent_state(state) or playback_identity(state)['uri'] != url:
        return False
    client.service('media_player','media_stop',
                   {'entity_id':validate_target(target)[len(HA_PREFIX):]})
    return True


def _private_ipv4(host):
    for item in socket.getaddrinfo(host,None,family=socket.AF_INET,type=socket.SOCK_DGRAM):
        ip = item[4][0]
        try: return upnp._lan_ip(ip)
        except (ValueError,TypeError): pass
    raise ValueError('Home Assistant benötigt eine im LAN erreichbare IPv4-Adresse für den Gong')


def master_url_for(target,run_id,secret,*,port=8080,ha_url=None):
    if not is_ha_target(target):
        return upnp.master_url_for(target,run_id,secret,port=port)
    if ha_url is None:
        client = _ha()
        ha_url = client.url
    host = urllib.parse.urlsplit(ha_url).hostname
    if not host:
        raise ValueError('Ungültige HA-Adresse')
    import contextlib
    ip = _private_ipv4(host)
    with contextlib.closing(socket.socket(socket.AF_INET,socket.SOCK_DGRAM)) as sock:
        sock.connect((ip,9))
        local = upnp._lan_ip(sock.getsockname()[0])
    return 'http://%s:%d/api/tufty/timer/chime/%s/%s.mp3' % (local,int(port),run_id,secret)
