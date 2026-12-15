"""Tufty music API: isolated from CURNT presentation/Spotify modules.

Disabled until explicitly configured. Dedicated bearer secret; never expose HA token.
"""
from __future__ import annotations
import hmac
import json
import re
import logging
import time
from datetime import datetime
import urllib.request
from urllib.error import HTTPError
from http.client import HTTPException
from pathlib import Path
from curnt.models import EntityState
from curnt.services.tufty_music_bridge import MusicBridge
from curnt.services.tufty_dock import dock_action, normalize_uid
from curnt.services import raumfeld_multiroom as multiroom
from curnt.services import raumfeld_live

from curnt.services.spotify_direct import PRIVATE_DIR, SpotifyDirect
SETTINGS = PRIVATE_DIR / 'tufty_music.json'
# Runtime-only desired dock target, scoped to device and provider/HA entity.
_DOCK_TARGETS = {}
_NFC_TARGETS = {}


def _remember_nfc(config, desired):
    key=dock_key(config)
    if key not in _NFC_TARGETS:
        _NFC_TARGETS[key]=_DOCK_TARGETS.get(key)
    if desired:
        _DOCK_TARGETS[key]=desired


def _release_nfc(config):
    key=dock_key(config)
    if key in _NFC_TARGETS:
        previous=_NFC_TARGETS.pop(key)
        if previous: _DOCK_TARGETS[key]=previous
        else: _DOCK_TARGETS.pop(key,None)
    return {'action':'released','target':_DOCK_TARGETS.get(key),'selected_target':_DOCK_TARGETS.get(key)}


def dock_key(config):
    provider = config.get('provider','home_assistant')
    return (config.get('token'), provider, config.get('entity_id') if provider == 'home_assistant' else None)
LOG = logging.getLogger(__name__)
DIAG = logging.getLogger("curnt.music_diag")


def _diag_header(handler, name, pattern):
    value = handler.headers.get(name, '')
    return value if isinstance(value, str) and re.fullmatch(pattern, value) else '-'


def _diag_id(handler):
    return _diag_header(handler, 'X-CURNT-Diag', r'[0-9]{1,12}-[0-9]{1,10}')


def _diag_ms(start):
    return round((time.monotonic() - start) * 1000)


def _diag_response(handler, data, status=200):
    trace = _diag_id(handler)
    started = time.monotonic()
    DIAG.info('MUSIC_DIAG response_begin id=%s status=%s', trace, status)
    try:
        if status == 200:
            handler.send_json(data)
        else:
            handler.send_json(data, status)
    except Exception as exc:
        DIAG.info('MUSIC_DIAG response_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        raise
    else:
        # Completion here means server-side write returned, not client receipt.
        DIAG.info('MUSIC_DIAG response_return id=%s elapsed_ms=%s', trace, _diag_ms(started))


def settings(path=None):
    try:
        doc=json.loads(Path(SETTINGS if path is None else path).read_text(encoding='utf-8'))
        if not isinstance(doc,dict): return {}
        return doc
    except (OSError, ValueError): return {}


def authorize(header, config):
    token=config.get('token','')
    return isinstance(token,str) and len(token)>=32 and hmac.compare_digest(str(header or ''), 'Bearer '+token)


def authenticated_config(header, config, requested_room=""):
    # Existing single-device configuration remains valid. New devices have
    # independently revocable tokens and share only master-owned settings.
    from curnt.services.badgeware import entries, display_brightness, display_ambient_settings, display_mode, media_categories, media_sort, podcast_mode, nfc_settings
    for key, item in entries(config).items():
        if item.get('application', 'curnt_music') == 'curnt_music' and authorize(header, item):
            from curnt.services.nfc_tags import music_docks
            # Once the master owns room assignments, no app-level UID map is authoritative.
            docks = music_docks(config) if isinstance(config.get('nfc_room_assignments'),dict) else item.get('docks',{})
            if requested_room and item.get('hardware')=='presto':
                from curnt.services.badgeware import presto_room_choices
                choice=presto_room_choices(config,key).get(requested_room)
                if choice is None:return None
                item={**item,'presto_music_target':choice['music_target']}
            return {**(config if key == 'legacy' else {}), **item, **nfc_settings(config,key), 'docks':docks, 'display_brightness':display_brightness(config, key), **display_ambient_settings(config,key), 'display_mode':display_mode(config,key), 'media_categories':media_categories(config,key), 'media_sort':media_sort(config,key), 'podcast_mode':podcast_mode(config,key), 'caselights_enabled':item.get('caselights_enabled',config.get('caselights_enabled',False) if item.get('token')==config.get('token') else False), 'caselights_brightness':item.get('caselights_brightness',config.get('caselights_brightness',12) if item.get('token')==config.get('token') else 12)}
    return None


class HAReader:
    def __init__(self, url, token):
        self.base_url=url.rstrip('/')
        self.token=token
    def get(self, entity_id):
        if not re.fullmatch(r'media_player\.[a-z0-9_]+',entity_id): raise ValueError('Invalid media entity')
        req=urllib.request.Request(self.base_url+'/api/states/'+entity_id,
            headers={'Authorization':'Bearer '+self.token})
        with urllib.request.urlopen(req,timeout=5) as response:
            return EntityState.from_ha(json.load(response))


class TuftySpotifyProvider(SpotifyDirect):
    def _api(self, path, method='GET', data=None):
        from curnt.services.spotify_runtime import read_snapshot
        reason = read_snapshot(self.token_path.parent).get('reason')
        # Do not circumvent a known master-poller cooldown via Tufty commands.
        if reason in ('rate_limited', 'quota_exceeded'):
            raise RuntimeError('Spotify temporarily unavailable: ' + reason)
        return super()._api(path, method, data)

    def _notify(self, result):
        from curnt.services.spotify_runtime import request_playback
        try:
            request_playback(self.token_path.parent)
        except (OSError, RuntimeError):
            LOG.warning('Spotify command accepted but immediate state refresh could not be requested')
        return result

    def command(self, action, value=None, **target):
        return self._notify(super().command(action, value, **target))

    def play_media(self, media_id, media_type):
        return self._notify(super().play_media(media_id, media_type))

    def play_media_on_source(self, media_id, media_type, source):
        # Single targeted playback command; no transfer of the old playlist.
        from urllib.parse import urlencode
        from curnt.services.tufty_library import playback_body
        body = playback_body(media_id, media_type)
        device_id = self._device_id(source)
        self._api('/me/player/play?' + urlencode({'device_id': device_id}), 'PUT', body)
        return self._notify({'accepted': True, 'confirmed': False})


def bridge(config, private):
    if config.get('provider', 'home_assistant') == 'spotify_direct':
        return TuftySpotifyProvider()
    if config.get('provider', 'home_assistant') != 'home_assistant':
        raise ValueError('Unknown music provider')
    ha=private.get('home_assistant') or {}
    if not ha.get('url') or not ha.get('token'):
        raise RuntimeError('Home Assistant not configured')
    return MusicBridge(HAReader(ha['url'],ha['token']),config.get('entity_id',''))


def native_state(private_dir=None):
    from curnt.services.spotify_runtime import read_snapshot
    snapshot = read_snapshot(private_dir)
    entity = snapshot.get('entity')
    if snapshot.get('reason') != 'ok' or not entity:
        raise RuntimeError('Spotify state unavailable: ' + snapshot.get('reason', 'waiting'))
    # Reuse the existing media-state contract, not a second Spotify request.
    live = EntityState(**entity)
    saved = snapshot.get('episode_resume')
    # Fallback is explicitly flagged, never presented as active playback.
    resume = isinstance(saved, dict) and live.state == 'idle'
    player = EntityState(**saved) if resume else live
    a = player.attributes
    updated = a.get('media_position_updated_at')
    try:
        stamp = datetime.fromisoformat(updated.replace('Z', '+00:00')).timestamp()
    except (AttributeError, ValueError, OverflowError):
        stamp = None
    return {**{key:live.attributes.get(key) for key in ('shuffle','repeat','volume','can_shuffle','can_repeat','can_volume')},
            'device_id':live.attributes.get('device_id'),
            'title':a.get('media_title',''), 'artist':a.get('media_artist',''),
            'album':a.get('media_album_name',''), 'source':a.get('source',''),
            'playing':not resume and player.state == 'playing', 'track_id':a.get('media_content_id',''),
            'resume_available':resume,
            'content_url':a.get('spotify_content_url',''), 'release_year':a.get('spotify_release_year',''),
            'position':a.get('media_position'), 'duration':a.get('media_duration'),
            'position_updated_at':stamp, 'sample_age_seconds':max(0, time.time()-stamp) if stamp is not None and not resume else 0,
            'next_sample_in_seconds':snapshot.get('next_sample_in_seconds'),
            'sources':live.attributes.get('source_list', []), 'playlists':[], 'cover_reference':a.get('entity_picture',''),
            'ha_state':'paused' if resume else player.state, 'supported_features':0}


def selected_room(config):
    return config.get('presto_music_target') if config.get('hardware')=='presto' else _DOCK_TARGETS.get(dock_key(config))


def radio_rooms(config):
    from curnt.services import raumfeld_radio
    target=selected_room(config)
    rooms=raumfeld_radio.all_rooms(Path(SETTINGS).parent)
    # Presto has a fixed target; a mobile Tufty can choose another room.
    return ([target] if target in rooms else []) if target else ([] if config.get('hardware')=='presto' else rooms)


def radio_only(config):return config.get('provider')=='radio_browser'


def radio_idle(config):
    return {'audio_source':'radio','source':'','sources':radio_rooms(config),'playing':False,'ha_state':'idle','title':'','artist':'','album':'','track_id':'','cover_reference':'','can_volume':False,'can_shuffle':False,'can_repeat':False,'position':None,'duration':None,'resume_available':False}


def library_scope(config):
    import hashlib
    scope=[config.get(k) for k in ('provider','entity_id','media_categories','media_sort','podcast_mode')]
    from curnt.services import raumfeld_radio
    scope.append(raumfeld_radio.enabled(Path(SETTINGS).parent))
    from curnt.services import radio_browser
    scope.append(radio_browser.load(Path(SETTINGS).parent))
    scope.append(radio_browser.targets(Path(SETTINGS).parent))
    if config.get('provider')=='spotify_direct':
        from curnt.services import spotify_direct,spotify_extra_playlists
        scope.extend([spotify_direct.credentials().get('authorization_id'),spotify_extra_playlists.load()])
    return hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()


def exposed_categories(config):
    cats=[] if radio_only(config) else list(config.get('media_categories',['playlists']))
    from curnt.services import radio_browser
    if radio_rooms(config) or radio_browser.enabled(Path(SETTINGS).parent):cats.append('radio')
    return cats


def get_state(config,private):
    music=None
    from curnt.services import raumfeld_radio
    target=selected_room(config)
    radio=raumfeld_radio.state(Path(SETTINGS).parent,target) if target and target in radio_rooms(config) else None
    if radio is not None:
        from curnt.services.tufty_cover import remember_cover, prefetch
        # Keep a paused radio visible for restart, unless Spotify has since
        # begun playing at the very same room.
        spotify_local=False
        if not radio.get('playing') and not radio_only(config):
            try:
                live=native_state() if config.get('provider')=='spotify_direct' else bridge(config,private).state()
                spotify_local=live.get('playing') and multiroom.matches(live.get('source'),target,multiroom.enabled())
            except (OSError,ValueError,RuntimeError):pass
        if radio.get('playing') or not spotify_local:
            remember_cover(config,radio.get('cover_reference',''))
            mode=config.get('display_mode','cover')
            prefetch(radio.get('cover_reference',''),[{'full_cover':'presto_full','contour_large':'presto_large'}.get(mode,'presto')] if config.get('hardware')=='presto' else ['full' if mode=='full_cover' else 'small'])
            return radio
    if radio_only(config):
        idle=radio_idle(config)
        if target and target in radio_rooms(config) and not raumfeld_radio.sampled(Path(SETTINGS).parent,target):
            idle.update(ha_state='unavailable',playing=None)
        return idle
    if config.get('provider') == 'spotify_direct':
        state=native_state()
    else:
        music = bridge(config,private)
        state = music.state()
        from curnt.services.tufty_ha_library import observe
        observe(music,state)
    target=config.get('presto_music_target') if config.get('hardware')=='presto' else _DOCK_TARGETS.get(dock_key(config))
    grouped=multiroom.enabled()
    if grouped:
        state={**state,**raumfeld_live.options(Path(SETTINGS).parent,dock_key(config),state,target)}
    projected=multiroom.project(state,target,grouped)
    from curnt.services.radio_artwork import easter_cover
    special=easter_cover(projected.get('artist',''),projected.get('title',''))
    if special:projected={**projected,'cover_reference':special}
    from curnt.services.tufty_cover import remember_cover
    remember_cover(config,projected.get('cover_reference') or '',music)
    # Direct Spotify is prewarmed by its central runtime; HA public artwork
    # can be warmed as soon as its scoped media entity has been observed.
    if music is not None and projected.get('cover_reference') and projected.get('playing'):
        from curnt.services.tufty_cover import prefetch
        mode=config.get('display_mode','cover')
        if config.get('hardware')=='presto':
            if mode!='text' or config.get('caselights_enabled') is True:
                prefetch(projected['cover_reference'],[{'full_cover':'presto_full','contour_large':'presto_large'}.get(mode,'presto')])
        elif mode!='text': prefetch(projected['cover_reference'],['full' if mode=='full_cover' else 'small'])
    return projected


def browse_playlists(config, private):
    from curnt.services import tufty_ha_library as ha
    rows=ha.items(bridge(config,private),'playlists')
    return {'children':[{'media_class':'playlist','can_play':True,'media_content_id':r['id'],'media_content_type':r['_ha_type'],'title':r['name']} for r in rows]}


def playlist_items(tree):
    if not isinstance(tree, dict):
        return []
    found = []
    for item in tree.get('children') or []:
        if not isinstance(item, dict) or str(item.get('media_class','')).lower() != 'playlist':
            continue
        media_id, media_type = item.get('media_content_id'), item.get('media_content_type')
        if item.get('can_play') and isinstance(media_id, str) and media_id and isinstance(media_type, str) and media_type:
            found.append({'id':media_id, 'name':str(item.get('title') or media_id), 'media_type':media_type})
    return found


def dock_command(config, private, payload):
    """Resolve NFC UID on master, never trust a client-supplied room name."""
    if payload.get('uid') is None:
        return undock_command(config, private, scoped=payload.get('scoped') is True)
    mapping = config.get('docks') or {}
    if not isinstance(mapping, dict):
        raise ValueError('Invalid dock mapping')
    normalized = {normalize_uid(k):v for k,v in mapping.items()}
    if payload.get('observe_only') is True:
        desired = normalized.get(normalize_uid(payload['uid']))
        DIAG.info('MUSIC_DIAG dock_observe target=%r retained=%s', desired, payload.get('retained') is True)
        if desired:
            _remember_nfc(config,desired)
        elif config.get('nfc_retention_minutes',0):
            _release_nfc(config)
        result={'action':'remember' if desired else 'ignore','target':desired}
        if config.get('nfc_retention_minutes',0): result['selected_target']=_DOCK_TARGETS.get(dock_key(config))
        return result
    music = bridge(config, private)
    started = time.monotonic()
    current = music.state()
    DIAG.info('MUSIC_DIAG dock_before source=%r playing=%s state=%r read_ms=%s', current.get('source'), current.get('playing'), current.get('ha_state'), _diag_ms(started))
    desired=normalized.get(normalize_uid(payload['uid']))
    projected=multiroom.project(current,desired,multiroom.enabled())
    # In Spotify Multiroom, an unassigned Raumfeld room is not advertised as a
    # Connect target. Retain the configured NFC target without a Spotify write;
    # join capability is separately verified against the actual Raumfeld host.
    from curnt.services import radio_browser
    if payload.get('scoped') is True and desired and desired not in projected['sources'] and (multiroom.enabled() or desired in radio_browser.targets(Path(SETTINGS).parent)):
        _remember_nfc(config,desired)
        return {'action':'remember','target':desired,'selected_target':desired}
    plan = dock_action(payload['uid'], normalized, projected['sources'], projected['playing'], projected['source'])
    if plan['action'] == 'ignore':
        if config.get('nfc_retention_minutes',0):
            _release_nfc(config)
            return dict(plan,selected_target=_DOCK_TARGETS.get(dock_key(config)))
        return plan
    mode = config.get('dock_insert_action', 'transfer')
    if mode not in ('transfer', 'remember', 'none'):
        raise ValueError('Invalid dock insertion policy')
    if mode == 'none':
        if payload.get('scoped') is True: _remember_nfc(config,plan['target'])
        return {'action': 'none', 'target': plan['target']}
    if mode == 'remember' and plan['action'] == 'transfer':
        plan = {'action': 'remember', 'target': plan['target']}
    DIAG.info('MUSIC_DIAG dock_plan mode=%s action=%s target=%r', mode, plan['action'], plan.get('target'))
    if plan['action'] == 'transfer':
        started = time.monotonic()
        DIAG.info('MUSIC_DIAG transfer_begin target=%r', plan['target'])
        try:
            provider_result = music.command('select_source', plan['target'])
        except Exception as exc:
            DIAG.info('MUSIC_DIAG transfer_error type=%s elapsed_ms=%s', type(exc).__name__, _diag_ms(started))
            raise
        DIAG.info('MUSIC_DIAG transfer_return accepted=%s confirmed=%s elapsed_ms=%s', provider_result.get('accepted') if isinstance(provider_result, dict) else None, provider_result.get('confirmed') if isinstance(provider_result, dict) else None, _diag_ms(started))
    _remember_nfc(config,plan['target'])
    return plan


def undock_command(config, private, *, scoped=False):
    """Pause only on a confirmed dock removal event sent by the Tufty."""
    mode = config.get('dock_remove_action', 'continue')
    if mode not in ('continue', 'pause'):
        raise ValueError('Invalid dock removal policy')
    if mode == 'pause':
        music = bridge(config, private)
        current = music.state()
        if current['playing'] and (not scoped or multiroom.matches(current['source'],_DOCK_TARGETS.get(dock_key(config)),multiroom.enabled())):
            music.command('pause')
    # Deliberately retain the selected room for subsequent Play.
    return {'action':'undocked', 'target':_DOCK_TARGETS.get(dock_key(config))}


def ensure_dock_target(config, music):
    """Verify the selected target before any playback-starting action."""
    desired = config.get('presto_music_target') if config.get('hardware')=='presto' else _DOCK_TARGETS.get(dock_key(config))
    if config.get('hardware')=='presto' and not desired: raise ValueError('Presto playback target missing')
    if desired is not None:
        current = music.state()
        grouped=multiroom.enabled()
        if grouped and multiroom.matches(current['source'],desired,True):return
        if multiroom.resolve(desired,current['sources'],current['source'],grouped) is None:
            raise RuntimeError('Dock playback target unavailable')
        if current['source'] != desired:
            music.command('select_source', desired)
            # HA's service call is only an acknowledgement, not confirmation.
            if not multiroom.matches(music.state()['source'],desired,multiroom.enabled()):
                raise RuntimeError('Dock target change not yet confirmed; playback not started')


def play_from_dock(config, private):
    """Never start on the wrong room if the transfer is unconfirmed."""
    music = bridge(config, private)
    ensure_dock_target(config, music)
    return music.command('play')


def resume_episode(config, private, uri):
    """Explicit B press only. Never resume a stale episode over a new item."""
    from curnt.services.tufty_library import playback_body, uri_valid
    from curnt.services.spotify_runtime import episode_candidate
    from curnt.services.spotify_direct import credentials
    from urllib.parse import urlencode
    if config.get('provider') != 'spotify_direct' or not uri_valid(uri, 'episode'):
        raise ValueError('Invalid Spotify episode resume')
    music = bridge(config, private)
    auth_id = credentials(music.token_path).get('authorization_id')
    saved = native_state(music.token_path.parent)
    if not auth_id or saved.get('track_id') != uri or saved.get('playing'):
        raise ValueError('Playback changed; refresh the remote')
    if not saved.get('resume_available') and saved.get('ha_state') != 'paused':
        raise ValueError('No resumable episode')
    if not episode_candidate(saved):
        raise ValueError('Episode position or room unavailable')
    # One live read, only on explicit resume, to avoid overwriting an item
    # started externally since the cached sample. Ordinary status reads remain
    # cache-only. Never retry a write or start without a confirmed target.
    live = music.state(sources=[])
    live_uri = live.get('track_id')
    if live_uri and live_uri != uri:
        raise ValueError('Playback changed; refresh the remote')
    if live_uri == uri and live.get('playing'):
        return music._notify({'accepted':True, 'confirmed':True})
    if live_uri != uri and not live.get('context_missing'):
        raise ValueError('Playback context unavailable')
    if live_uri == uri and live.get('ha_state') != 'paused':
        raise ValueError('Episode no longer paused')
    target = _DOCK_TARGETS.get(dock_key(config)) or (live.get('source') if live_uri == uri else None) or saved['source']
    position = live.get('position') if live_uri == uri else saved['position']
    duration = live.get('duration') if live_uri == uri else saved['duration']
    if not episode_candidate({'track_id':uri, 'title':saved['title'], 'source':target, 'position':position, 'duration':duration}):
        raise ValueError('Episode position unavailable')
    device_id = music._device_id(target)
    if credentials(music.token_path).get('authorization_id') != auth_id:
        raise ValueError('Spotify authorization changed')
    path = '/me/player/play?' + urlencode({'device_id':device_id})
    if live_uri == uri and multiroom.matches(live.get('source'),target,multiroom.enabled(music.token_path.parent)):
        # Spotify still knows the paused context: resume it without a seek.
        music._api(path, 'PUT')
    else:
        # Same experimental episode URI path as the existing podcast player,
        # plus the last confirmed position. Never fall back to position zero.
        body = playback_body(uri, 'episode')
        body['position_ms'] = int(round(position * 1000))
        music._api(path, 'PUT', body)
    return music._notify({'accepted':True, 'confirmed':False})


from curnt.services.tufty_music_bridge import serialized

@serialized
def command(config,private,payload):
    if not isinstance(payload,dict): raise ValueError('Expected JSON object')
    action=payload.get('action')
    scoped = payload.get('scoped') is True
    grouped=multiroom.enabled()
    if action in ('join','leave'):
        if radio_only(config):raise ValueError('Radio grouping unavailable')
        if not grouped:raise ValueError('Raumfeld group control disabled')
        desired=config.get('presto_music_target') if config.get('hardware')=='presto' else _DOCK_TARGETS.get(dock_key(config))
        if not desired or payload.get('expected_source')!=desired:raise ValueError('Raumfeld target changed')
        source=payload.get('source')
        if not isinstance(source,str) or not source:raise ValueError('Raumfeld source missing')
        return raumfeld_live.start(Path(SETTINGS).parent,dock_key(config),bridge(config,private),source,desired,action)
    if grouped and raumfeld_live.busy() and action not in ('release_dock','undock') and not (action=='dock' and payload.get('observe_only') is True):
        raise ValueError('Raumfeld group change in progress')
    from curnt.services import raumfeld_radio
    radio_path=Path(SETTINGS).parent
    target=selected_room(config)
    if action=='play_media' and payload.get('category')=='radio':
        if config.get('hardware')=='presto':
            if payload.get('source')!=target:raise ValueError('Presto playback target changed')
        else:
            target=payload.get('source')
            if not isinstance(target,str) or not target:raise ValueError('Radio playback target missing')
            if payload.get('nfc_auto') is True and selected_room(config)!=target:raise ValueError('Radio dock target changed')
        from curnt.services import radio_browser
        if target not in raumfeld_radio.all_rooms(radio_path):raise ValueError('Radio not available for target')
        sid=payload.get('value')
        if isinstance(sid,str) and sid.startswith(radio_browser.PREFIX):
            result=radio_browser.play(radio_path,target,sid,private)
        else:result=raumfeld_radio.play(radio_path,target,sid)
        if config.get('hardware')!='presto':
            if payload.get('nfc_auto') is not True:_NFC_TARGETS.pop(dock_key(config),None)
            _DOCK_TARGETS[dock_key(config)]=target
        return result
    if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode') and target in radio_rooms(config):
        current_radio=raumfeld_radio.state(radio_path,target)
        if payload.get('audio_source')=='radio':
            if payload.get('expected_source')!=target or payload.get('source',target)!=target:raise ValueError('Radio playback target changed')
            if current_radio and current_radio.get('radio_backend')=='radio_browser':
                from curnt.services import radio_browser
                return radio_browser.command(radio_path,target,action,payload.get('value'),private)
            if current_radio is None:raise ValueError('Radio playback unavailable; refresh')
            return raumfeld_radio.command(radio_path,target,action,payload.get('value'))
        if current_radio is not None:
            if current_radio.get('playing'):raise ValueError('Audio source changed; refresh playback')
            live=native_state() if config.get('provider')=='spotify_direct' else bridge(config,private).state()
            if not (live.get('playing') and multiroom.matches(live.get('source'),target,True)):
                raise ValueError('Audio source changed; refresh playback')
    elif payload.get('audio_source')=='radio':raise ValueError('Radio playback target changed')
    if radio_only(config):
        if config.get('hardware')=='presto':raise ValueError('Choose a radio station')
        if action=='dock':
            if payload.get('uid') is None:return {'action':'undocked','target':target}
            desired=(config.get('docks') or {}).get(normalize_uid(payload['uid']))
            if desired in raumfeld_radio.all_rooms(radio_path):_remember_nfc(config,desired);return {'action':'remember','target':desired}
            return {'action':'ignore','target':None}
        if action in ('undock','release_dock'):
            if action=='release_dock':_release_nfc(config)
            return {'action':'undocked','target':target}
        raise ValueError('Choose a radio station')
    if config.get('hardware')=='presto':
        desired=config.get('presto_music_target','')
        if not desired: raise ValueError('Presto playback target missing')
        if action in ('dock','undock','release_dock','select_source'): raise ValueError('Presto has a fixed target')
        if action=='volume':
            value=payload.get('value')
            if type(value) is not int or not 0<=value<=100 or payload.get('source')!=desired or (scoped and payload.get('expected_source')!=desired):
                raise ValueError('Invalid volume or playback target')
            music=bridge(config,private)
            if config.get('provider')=='spotify_direct':
                current=native_state()
                if not multiroom.matches(current.get('source'),desired,grouped) or not current.get('can_volume') or not current.get('device_id'):
                    raise ValueError('Playback control unavailable or room changed')
                return music.command('volume',value,device_id=current['device_id'])
            return music.command('volume',value,expected_source=desired)

        if action in ('play','pause','next','previous'):
            if payload.get('source')!=desired or (scoped and payload.get('expected_source')!=desired):
                raise ValueError('Playback target changed')
            music=bridge(config,private)
            if config.get('provider')=='spotify_direct':
                current=native_state()
                if not multiroom.matches(current.get('source'),desired,grouped) or not current.get('device_id'):
                    raise ValueError('Playback target changed')
                return music.command(action,device_id=current['device_id'])
            return music.command(action,expected_source=desired)
        if action=='takeover':
            current=bridge(config,private).state()
            if multiroom.resolve(desired,current['sources'],current['source'],grouped) is None or not current['playing'] or multiroom.matches(current['source'],desired,grouped) or current['source']!=payload.get('source'):
                raise ValueError('No transferable playback')
            return bridge(config,private).command('select_source',desired)
        if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode'):
            if not multiroom.matches(bridge(config,private).state().get('source'),desired,grouped): raise ValueError('Playback is in another room')
        if action in ('play_playlist','play_media'):
            payload=dict(payload,source=desired);payload.pop('dock_uid',None)
    if action == 'release_dock':
        return _release_nfc(config)
    if action == 'takeover':
        desired = _DOCK_TARGETS.get(dock_key(config))
        music = bridge(config, private)
        current = music.state()
        if (not desired or multiroom.resolve(desired,current['sources'],current['source'],grouped) is None or not current['playing']
                or multiroom.matches(current['source'],desired,grouped) or current['source'] != payload.get('source')):
            raise ValueError('Keine übernehmbare Wiedergabe am gewählten Ziel')
        return music.command('select_source', desired)
    if scoped and action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode'):
        desired = config.get('presto_music_target') if config.get('hardware')=='presto' else _DOCK_TARGETS.get(dock_key(config)) or payload.get('expected_source')
        if desired:
            music=bridge(config,private)
            current = music.state()
            if not multiroom.matches(current['source'],desired,grouped):
                raise ValueError('Wiedergabe läuft an einem anderen Ziel')
            if grouped and action in ('play','pause','toggle','previous','next') and current['source']!=desired:
                actual_action=('pause' if current['playing'] else 'play') if action=='toggle' else action
                if config.get('provider')=='spotify_direct':
                    if not current.get('device_id'):raise ValueError('Playback target changed')
                    return music.command(actual_action,device_id=current['device_id'])
                return music.command(actual_action,expected_source=current['source'])
    if action == 'dock':
        if payload.get('retained') is True:
            if not config.get('nfc_retention_minutes',0): return _release_nfc(config)
            payload=dict(payload,observe_only=True)
        return dock_command(config, private, payload)
    if action == 'undock':
        return undock_command(config, private, scoped=payload.get('scoped') is True)
    if action=='toggle':
        action='pause' if bridge(config,private).state()['playing'] else 'play'
    if action == 'play':
        return play_from_dock(config, private)
    if action == 'resume_episode':
        return resume_episode(config, private, payload.get('value'))
    if action in ('play_playlist', 'play_media'):
        value = payload.get('value')
        if action == 'play_media':
            if 'source' not in payload and 'dock_uid' not in payload:
                raise ValueError('Playback target required')
            music = bridge(config, private)
            media = library_items(config, music, payload.get('category'), payload.get('show'))
            match = next((item for item in media if item['id'] == value), None)
            if match and match['media_type'] == 'show':
                if payload.get('category') != 'podcasts' or config.get('podcast_mode') != 'latest':
                    raise ValueError('Choose a podcast episode')
                if config.get('provider','home_assistant') != 'spotify_direct':
                    raise ValueError('HA does not expose episode release dates; choose an episode')
                from curnt.services.tufty_library import latest_episode
                match = latest_episode(library_items(config, music, 'episodes', value))
        else:
            playlists = bridge(config, private).playlists() if config.get('provider') == 'spotify_direct' else playlist_items(browse_playlists(config, private))
            match = next((item for item in playlists if item['id'] == value), None)
        if match is None:
            raise ValueError('Media not advertised')
        if action == 'play_playlist':
            music = bridge(config, private)
        # New clients explicitly select a room or send the known dock UID.
        # Old clients keep their established dock/playlist contract.
        if 'source' in payload or 'dock_uid' in payload:
            if 'source' in payload and 'dock_uid' in payload:
                raise ValueError('Choose exactly one playback target')
            if 'dock_uid' in payload:
                mapping = {normalize_uid(k): v for k, v in (config.get('docks') or {}).items()}
                source = mapping.get(normalize_uid(payload['dock_uid']))
            else:
                source = payload['source']
            if not isinstance(source, str) or not source:
                raise ValueError('Playback target missing or unknown dock')
            result = music.play_media_on_source(match['id'], match.get('_ha_type',match['media_type']), source)
            raumfeld_radio.invalidate(radio_path,source)
            if scoped:
                if payload.get('nfc_auto') is not True: _NFC_TARGETS.pop(dock_key(config),None)
                _DOCK_TARGETS[dock_key(config)] = source
            elif 'source' in payload:
                _DOCK_TARGETS.pop(dock_key(config), None)
            return result
        ensure_dock_target(config, music)
        return music.play_media(match['id'], match.get('_ha_type',match['media_type']))
    if action in ('shuffle','repeat','volume'):
        music = bridge(config,private)
        current = native_state() if config.get('provider') == 'spotify_direct' else music.state()
        if not current.get('can_'+action) or not current.get('source') or not multiroom.matches(current['source'],payload.get('source'),grouped):
            raise ValueError('Playback control unavailable or room changed')
        if config.get('provider') == 'spotify_direct':
            if not current.get('device_id'): raise ValueError('Playback device unavailable')
            return music.command(action,payload.get('value'),device_id=current['device_id'])
        return music.command(action,payload.get('value'),expected_source=current['source']) if grouped else music.command(action,payload.get('value'))
    if action not in ('play','pause','previous','next','select_source'):
        raise ValueError('Unsupported command')
    result = bridge(config,private).command(action,payload.get('value'))
    if action == 'select_source':
        _NFC_TARGETS.pop(dock_key(config),None)
        if scoped: _DOCK_TARGETS[dock_key(config)] = payload['value']
        else: _DOCK_TARGETS.pop(dock_key(config), None)
    return result


def handle_get(handler, private):
    from curnt.services.tufty_app_status import check
    if check(Path(SETTINGS),handler.headers.get('Authorization'),'music'):
        return handler.send_json({'error':'app_not_configured'},409)
    config=authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''))
    if config is None:
        handler.send_json({'error':'unauthorized'},401); return
    trace = _diag_id(handler)
    previous = _diag_header(handler, 'X-CURNT-Diag-Previous', r'[0-9]{1,12}-[0-9]{1,10}:(?:ok|rejected|unknown|error):[0-9]{1,10}')
    started = time.monotonic()
    DIAG.info('MUSIC_DIAG state_begin id=%s provider=%s previous_client_ack=%s', trace, config.get('provider', 'home_assistant'), previous)
    try:
        data = get_state(config,private)
        data['nfc_retention_minutes'] = config.get('nfc_retention_minutes',0)
        data['selected_target'] = _DOCK_TARGETS.get(dock_key(config))
        data['display_brightness'] = config['display_brightness'] / 100
        for name in ('display_auto_brightness','display_brightness_min','display_brightness_max'):
            data[name] = config[name]
        data['display_mode'] = config['display_mode']
        data['media_categories'] = exposed_categories(config)
        data['library_scope'] = library_scope(config)
        data['podcast_mode'] = config['podcast_mode'] if config.get('provider') == 'spotify_direct' else 'episodes'
        data['caselights_enabled'] = config.get('caselights_enabled') is True
        value = config.get('caselights_brightness', 12)
        data['caselights_brightness'] = max(0,min(100,value))/100 if type(value) is int else 0.12
        DIAG.info('MUSIC_DIAG state_result id=%s target=%r source=%r playing=%s state=%r elapsed_ms=%s', trace, data.get('selected_target'), data.get('source'), data.get('playing'), data.get('ha_state'), _diag_ms(started))
        _diag_response(handler, data)
    except (ValueError, RuntimeError, OSError) as exc:
        DIAG.info('MUSIC_DIAG state_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        _diag_response(handler, {'error':str(exc)},503)


def handle_post(handler, private):
    config=authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''))
    if config is None:
        handler.send_json({'error':'unauthorized'},401); return
    action = None
    trace = _diag_id(handler)
    started = time.monotonic()
    DIAG.info('MUSIC_DIAG command_begin id=%s provider=%s', trace, config.get('provider', 'home_assistant'))
    try:
        length=int(handler.headers.get('Content-Length','0'))
        if not 0<length<=2048: raise ValueError('Invalid body length')
        body=handler.rfile.read(length)
        if len(body)!=length: raise ValueError('Incomplete body')
        payload=json.loads(body)
        candidate = payload.get('action') if isinstance(payload, dict) else None
        if candidate in ('play', 'pause', 'previous', 'next', 'toggle', 'select_source', 'play_playlist', 'play_media', 'resume_episode', 'dock', 'undock', 'shuffle', 'repeat', 'volume', 'takeover', 'release_dock', 'join', 'leave'):
            action = candidate
        DIAG.info('MUSIC_DIAG command_input id=%s action=%s tag_suffix=%r observe_only=%s retained=%s', trace, action, str(payload.get('uid'))[-4:] if action == 'dock' and isinstance(payload.get('uid'), str) else None, isinstance(payload,dict) and payload.get('observe_only') is True, isinstance(payload,dict) and payload.get('retained') is True)
        if action == 'dock':
            DIAG.info('MUSIC_DIAG nfc_sample_age id=%s ms=%s', trace, _diag_header(handler, 'X-CURNT-Diag-Nfc', r'[0-9]{1,10}'))
        if action == 'dock' and isinstance(payload,dict) and payload.get('uid') is not None and payload.get('retained') is not True:
            from curnt.services.nfc_tags import observe
            from curnt import web_setup as _ws
            observe(_ws.CONFIG_PATH.parent/'tufty_music.json', handler.headers.get('Authorization'), payload['uid'])
        result=command(config,private,payload)
        LOG.info('Tufty command %s acknowledged by provider', action)
        DIAG.info('MUSIC_DIAG command_result id=%s action=%s plan=%r target=%r elapsed_ms=%s', trace, action, result.get('action'), result.get('target'), _diag_ms(started))
        _diag_response(handler, {'ok':True,**result})
    except HTTPError as exc:
        # 4xx is an explicit upstream rejection; 5xx cannot prove that no
        # side effect occurred. Never repeat a non-idempotent write here.
        DIAG.info('MUSIC_DIAG command_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        rejected = 400 <= exc.code < 500
        LOG.warning('Tufty command %s: upstream HTTP %s', action, exc.code)
        if not rejected:
            refresh_after_uncertain_command(config, action)
        _diag_response(handler, {'error':str(exc), 'outcome':'rejected' if rejected else 'unknown'},503)
    except (ValueError, TypeError, KeyError) as exc:
        DIAG.info('MUSIC_DIAG command_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        LOG.warning('Tufty command %s rejected: %s', action, type(exc).__name__)
        _diag_response(handler, {'error':str(exc), 'outcome':'rejected'},400)
    except (RuntimeError, OSError, HTTPException) as exc:
        DIAG.info('MUSIC_DIAG command_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        LOG.warning('Tufty command %s: confirmation unavailable (%s)', action, type(exc).__name__)
        refresh_after_uncertain_command(config, action)
        _diag_response(handler, {'error':str(exc), 'outcome':'unknown'},503)


def refresh_after_uncertain_command(config, action):
    # Read back the actual state via the existing bounded master schedule;
    # do not issue another playback command or bypass rate limiting.
    if action is not None and config.get('provider') == 'spotify_direct':
        from curnt.services.spotify_runtime import request_playback
        try:
            request_playback()
        except (OSError, RuntimeError):
            LOG.warning('Tufty: could not request state refresh after uncertain command')


def handle_playlists(handler, private):
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        playlists = bridge(config, private).playlists() if config.get('provider') == 'spotify_direct' else playlist_items(browse_playlists(config, private))
        handler.send_json({'playlists':playlists})
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)


def handle_sources(handler, private):
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        from urllib.parse import parse_qs, urlsplit
        query=parse_qs(urlsplit(handler.path).query)
        if query.get('category')==['radio'] or radio_only(config):
            from curnt.services import raumfeld_radio,radio_browser
            p=Path(SETTINGS).parent;sid=(query.get('station') or [''])[0]
            targets=radio_rooms(config)
            if config.get('hardware')!='presto':targets=raumfeld_radio.all_rooms(p)
            if sid.startswith(radio_browser.PREFIX):targets=[r for r in targets if r in radio_browser.targets(p)]
            elif sid:targets=[r for r in targets if raumfeld_radio.available(p,r)]
            return handler.send_json({'sources':targets})
        music = bridge(config, private)
        sources = music.sources() if config.get('provider') == 'spotify_direct' else music.state()['sources']
        handler.send_json({'sources':sources})
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)


def library_items(config, music, category, show=None):
    from curnt.services import tufty_library as lib
    if config.get('provider','home_assistant') == 'home_assistant':
        from curnt.services import tufty_ha_library as lib
    if category=='radio':
        from curnt.services import raumfeld_radio,radio_browser
        p=Path(SETTINGS).parent;targets=radio_rooms(config)
        if show is not None or not (targets or radio_browser.enabled(p)):raise ValueError('Radio category unavailable')
        if config.get('hardware')!='presto':targets=raumfeld_radio.all_rooms(p)
        rows=radio_browser.favorites(p) if radio_browser.enabled(p) else []
        if any(raumfeld_radio.available(p,r) for r in targets):
            try:rows+=raumfeld_radio.favorites(p)
            except (OSError,ValueError,RuntimeError):
                if not rows:raise
        return rows
    if radio_only(config):raise ValueError('Media category disabled')
    allowed = config.get('media_categories', ['playlists'])
    if category == 'episodes':
        if 'podcasts' not in allowed or not any(row['id'] == show for row in lib.items(music, 'podcasts')):
            raise ValueError('Podcast not advertised')
    elif category not in allowed or show is not None:
        raise ValueError('Media category disabled')
    rows = lib.items(music, category, show)
    mode = config.get('media_sort', {}).get(category, 'spotify')
    if config.get('provider','home_assistant') == 'home_assistant' and mode == 'recent' and category not in ('tracks','episodes'):
        mode = 'spotify'
    return lib.sorted_items(music, rows, mode)


def handle_media(handler, private, query):
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        category = (query.get('category') or [''])[0]
        show = (query.get('show') or [None])[0]
        rows = library_items(config, None if category=='radio' else bridge(config, private), category, show)
        handler.send_json({'items':[{k:v for k,v in r.items() if not k.startswith('_')} for r in rows]})
    except HTTPError as exc:
        provider = 'Spotify' if config.get('provider') == 'spotify_direct' else 'Home Assistant'
        handler.send_json({'error':provider+': Zugriff verweigert, Berechtigungen prüfen' if exc.code == 403 else provider+' HTTP '+str(exc.code)}, 503)
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)
