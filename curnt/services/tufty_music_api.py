"""Tufty music API: isolated from CURNT presentation/Spotify modules.

Disabled until explicitly configured. Dedicated bearer secret; never expose HA token.
"""
from __future__ import annotations
import hmac
import json
import re
import logging
import sys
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
from curnt.services import raumfeld_live, audio_groups

from curnt.services.spotify_direct import PRIVATE_DIR, SpotifyDirect
from curnt.services import spotify_profiles as profiles
from curnt.services import mixed_music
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
    return (config.get('token'), provider, config.get('entity_id') if provider == 'home_assistant' else None, profiles.account(config) if provider=='spotify_direct' else None)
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


def authenticated_config(header, config, requested_room="", android_uid=""):
    # Existing single-device configuration remains valid. New devices have
    # independently revocable tokens and share only master-owned settings.
    from curnt.services.badgeware import entries, display_brightness, display_ambient_settings, display_mode, media_categories, media_sort, podcast_mode, nfc_settings
    for key, item in entries(config).items():
        if item.get('application', 'curnt_music') == 'curnt_music' and authorize(header, item):
            from curnt.services.nfc_tags import music_docks
            # Once the master owns room assignments, no app-level UID map is authoritative.
            docks = music_docks(config,item.get('provider',config.get('provider','home_assistant'))) if isinstance(config.get('nfc_room_assignments'),dict) else item.get('docks',{})
            if item.get('hardware') in ('presto','android'):
                from curnt.services.badgeware import presto_room_choices,resolved_fixed_room
                from curnt.services.room_targets import explicit,priority
                rid=requested_room or resolved_fixed_room(config,key)
                choice=presto_room_choices(config,key).get(rid)
                if requested_room and choice is None:return None
                if choice is not None:
                    item={**item,'presto_music_target':choice['music_target'],'_room_id':rid,'_room_targets':explicit(config,rid),'_music_priority':priority(config,rid),'_unified_speaker':rid in (config.get('room_speaker_ids') or {})}
                    from curnt.services.unified_audio import routes
                    item['_room_radio_native']=(routes(config,rid) or {}).get('raumfeld_chime','')
                    from curnt.services.raumfeld_radio import native_room_for_endpoint
                    native_room=native_room_for_endpoint(Path(SETTINGS).parent,item['_room_radio_native'])
                    sid=(config.get('room_speaker_ids') or {}).get(rid)
                    item['_room_radio_conflict']=bool(native_room and any(k!=sid and v.get('routes',{}).get('radio_browser')==native_room for k,v in (config.get('logical_speakers') or {}).items()))
            # Only explicitly configured playback targets of this remote may be
            # manipulated from the multiroom panel. Never use discovery names as permission.
            if item.get('hardware') in ('presto','android'):
                group_targets={v['music_target']:v['name'] for v in presto_room_choices(config,key).values() if v.get('music_target')}
            else:
                group_targets={v:v for v in docks.values() if isinstance(v,str) and v}
                from curnt.services.room_targets import target as room_target
                for rid,room in (config.get('room_control_rooms') or {}).items():
                    configured=room_target(config,rid,item.get('provider',config.get('provider','home_assistant')))
                    if configured:group_targets[configured]=room.get('name') or configured
            radio_group_targets=audio_groups.radio_targets(Path(SETTINGS).parent,config,
                presto_room_choices(config,key) if item.get('hardware') in ('presto','android') else None,group_targets)
            item={**item,'_group_targets':group_targets,'_radio_group_targets':radio_group_targets}
            if android_uid:
                from curnt.services.android_nfc import resolve
                try: dock=resolve(config,key,android_uid,requested_room)
                except (ValueError,PermissionError):return None
                if dock is None or not dock['music_target']:return None
                item={**item,'presto_music_target':dock['music_target'],'_explicit_android_dock':True}
            if item.get('provider', config.get('provider','home_assistant') if key=='legacy' else 'home_assistant')=='spotify_direct':
                from curnt.services.spotify_direct import credentials
                item={**item,'_spotify_authorization_id':credentials(profiles.path_for(item)).get('authorization_id')}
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

    def playback_target(self, name, *, exact=False,new_playback=False):
        from contextlib import contextmanager
        @contextmanager
        def prepare():
            path=getattr(self,'_raumfeld_path',Path(SETTINGS).parent)
            allowed=getattr(self,'_raumfeld_allowed',None)
            if allowed is not None and name not in allowed:raise ValueError('Spotify target not allowed')
            if raumfeld_live.is_native_target(path,name):
                with raumfeld_live.playback_target(path,self,name,allowed,exact=exact,new_playback=new_playback) as result:yield result
                return
            # Explicitly paired, non-Raumfeld HA routes may represent a
            # grouped speaker even while Spotify still advertises its name.
            links=getattr(self,'_ha_links',{})
            if name in links:
                from curnt.services import ha_radio,radio_browser
                from curnt.services.room_control import HA
                ha=HA(self._ha_private);eid=links[name]
                allowed_ids={e for n,e in links.items() if allowed is None or n in allowed}
                with radio_browser._WRITE:
                    original=raumfeld_live.playback_sample(self)
                    ha_radio.prepare_individual(path,ha,eid,allowed_ids)
                    def ready():
                        return raumfeld_live._exact_device(self,name)
                    device=raumfeld_live.wait_for(ready,timeout=8,interval=1,stage='Spotify Connect individual output')
                    if ha_radio.members(ha_radio._raw(ha,eid),eid)!=[eid]:raise ValueError('Audio group changed')
                    yield device,original
                return
            # Without a verified manufacturer-specific binding, only exact
            # advertised targets are valid; never parse foreign group names.
            with raumfeld_live.playback_target(path,self,name,allowed,exact=True) as result:yield result
        return prepare()

    def command(self, action, value=None, **target):
        if action=='select_source':
            with self.playback_target(value) as (device,state):
                # Native preparation may have temporarily paused the source.
                if state is None:state=raumfeld_live.playback_sample(self)
                self._api('/me/player','PUT',{'device_ids':[device],'play':bool(state.get('playing'))})
            return self._notify({'accepted':True,'confirmed':False})
        name=getattr(self,'_selected_ha_target',None)
        links=getattr(self,'_ha_links',{})
        if name in links and not raumfeld_live.is_native_target(getattr(self,'_raumfeld_path',Path(SETTINGS).parent),name) and action in ('play','pause','next','previous','volume','shuffle','repeat'):
            from curnt.services import ha_radio,radio_browser
            from curnt.services.room_control import HA
            with radio_browser._WRITE:
                current=raumfeld_live.playback_sample(self)
                if current.get('source')!=name or not current.get('device_id') or target.get('device_id',current['device_id'])!=current['device_id']:raise ValueError('Spotify target changed')
                allowed=getattr(self,'_raumfeld_allowed',None)
                allowed_ids={e for n,e in links.items() if allowed is None or n in allowed}
                path=getattr(self,'_raumfeld_path',Path(SETTINGS).parent)
                ha=HA(self._ha_private);eid=links[name]
                group,states,_=ha_radio.live_group(path,ha,eid,allowed_ids)
                if group[0]!=eid:raise ValueError('Spotify group coordinator changed')
                if action=='volume' and not current.get('can_volume'):raise ValueError('Spotify volume unavailable')
                if action in ('shuffle','repeat') and not current.get('can_'+action):raise ValueError('Spotify setting unavailable')
                fresh=raumfeld_live.playback_sample(self)
                if fresh.get('source')!=name or fresh.get('device_id')!=current['device_id'] or fresh.get('track_id')!=current.get('track_id'):raise ValueError('Spotify playback changed')
                if any(not ha_radio.same_group(ha_radio.members(ha_radio._raw(ha,x),x),group) for x in group):raise ValueError('Audio group changed')
                return self._notify(super().command(action,value,device_id=current['device_id']))
        return self._notify(super().command(action, value, **target))

    def play_media(self, media_id, media_type):
        return self._notify(super().play_media(media_id, media_type))

    def play_media_on_source(self, media_id, media_type, source):
        # Single targeted playback command; no transfer of the old playlist.
        from urllib.parse import urlencode
        from curnt.services.tufty_library import playback_body
        body = playback_body(media_id, media_type)
        with self.playback_target(source,new_playback=True) as (device_id,_):
            self._api('/me/player/play?' + urlencode({'device_id': device_id}), 'PUT', body)
        return self._notify({'accepted': True, 'confirmed': False})

    def play_ordered_album(self, media_id, source, bookmark=None):
        from urllib.parse import urlencode
        from curnt.services.spotify_bookmarks import playback_body as album_body
        body=album_body(media_id,bookmark)
        with self.playback_target(source,new_playback=True) as (device_id,_):
            from curnt.services.spotify_direct import ordered_start
            ordered_start(self,device_id,body)
        return self._notify({'accepted':True,'confirmed':False})


def linked_ha_outputs(path):
    from curnt.services import badgeware,radio_browser,tufty_audio_outputs as outputs
    from collections import Counter
    groups=badgeware.load(Path(path)/'tufty_music.json').get('logical_speakers') or {}
    aliases=radio_browser.output_targets(path)
    pairs=[]
    for group in groups.values():
        routes=group.get('routes') or {}
        name=routes.get('spotify_direct')
        chime=routes.get('ha_chime') or ''
        direct=chime[3:] if chime.startswith('ha:') else None
        radio=aliases.get(routes.get('radio_browser'))
        if direct and radio and direct!=radio:continue
        eid=direct or radio
        if isinstance(name,str) and name and isinstance(eid,str) and outputs.HA_ID.fullmatch(eid):pairs.append((name,eid))
    names=Counter(n for n,e in pairs);ids=Counter(e for n,e in pairs)
    return {n:e for n,e in pairs if names[n]==1 and ids[e]==1}


def bridge(config, private):
    if config.get('provider', 'home_assistant') == 'spotify_direct':
        music=TuftySpotifyProvider() if profiles.account(config)=='default' else TuftySpotifyProvider(token_path=profiles.path_for(config))
        if '_spotify_authorization_id' in config and music.authorization_id!=config['_spotify_authorization_id']:
            raise RuntimeError('Spotify authorization changed; reconnect')
        music._raumfeld_path=Path(SETTINGS).parent
        music._raumfeld_allowed=set(config['_group_targets']) if '_group_targets' in config else None
        if private.get('home_assistant'):
            music._ha_private=private
            music._ha_links=linked_ha_outputs(music._raumfeld_path)
            music._selected_ha_target=selected_room(config)
        return music
    if config.get('provider', 'home_assistant') != 'home_assistant':
        raise ValueError('Unknown music provider')
    ha=private.get('home_assistant') or {}
    if not ha.get('url') or not ha.get('token'):
        raise RuntimeError('Home Assistant not configured')
    return MusicBridge(HAReader(ha['url'],ha['token']),config.get('entity_id',''))


def native_state(private_dir=None):
    from curnt.services.spotify_runtime import read_snapshot
    if private_dir is not None and Path(private_dir).name=='second' and Path(private_dir).parent.name=='spotify-accounts':
        profiles.sample(private_dir)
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
    return {**{key:live.attributes.get(key) for key in ('shuffle','repeat','volume','can_shuffle','can_repeat','can_volume','spotify_context_uri','spotify_album_uri','can_pause')},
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
    return config.get('presto_music_target') if config.get('hardware') in ('presto','android') else _DOCK_TARGETS.get(dock_key(config))


def radio_target(config):
    if config.get('_unified_speaker') and config.get('hardware') in ('presto','android'):
        explicit=(config.get('_room_targets') or {}).get('radio_browser','')
        from curnt.services import raumfeld_radio
        path=Path(SETTINGS).parent;native=config.get('_room_radio_native','')
        if native:
            if config.get('_room_radio_conflict'):return ''
            target=raumfeld_radio.native_room_for_endpoint(path,native)
            from curnt.services.tufty_timer_audio import cached_speakers
            old_alias=next((r['name'] for r in cached_speakers(path) if r['location']==native),'')
            # Old invalid physical alias can be repaired because the native
            # endpoint is already explicitly bound to this same speaker.
            if target and explicit in ('',target,old_alias):return target
            return ''
        return explicit if explicit in raumfeld_radio.all_rooms(path) else ''
    if config.get('provider')=='music_assistant' and config.get('hardware') in ('presto','android'):
        return (config.get('_room_targets') or {}).get('radio_browser','')
    if config.get('provider')=='music_assistant':return ''
    if config.get('hardware') in ('presto','android'):
        explicit=(config.get('_room_targets') or {}).get('radio_browser','')
        if explicit:
            from curnt.services import raumfeld_radio
            return explicit if explicit in raumfeld_radio.all_rooms(Path(SETTINGS).parent) else ''
    return selected_room(config)


def radio_rooms(config):
    if config.get('provider')=='music_assistant' and config.get('hardware') not in ('presto','android'):return []
    from curnt.services import raumfeld_radio
    target=radio_target(config)
    rooms=raumfeld_radio.all_rooms(Path(SETTINGS).parent)
    # Presto has a fixed target; a mobile Tufty can choose another room.
    return ([target] if target in rooms else []) if target else ([] if config.get('hardware') in ('presto','android') else rooms)


def radio_only(config):return config.get('provider')=='radio_browser'


def radio_idle(config):
    return {'audio_source':'radio','source':'','sources':radio_rooms(config),'playing':False,'ha_state':'idle','title':'','artist':'','album':'','track_id':'','cover_reference':'','can_volume':False,'can_shuffle':False,'can_repeat':False,'position':None,'duration':None,'resume_available':False}


def account_state(config):
    profiles.verify(config)
    result=native_state() if profiles.account(config)=='default' else native_state(profiles.path_for(config).parent)
    profiles.verify(config)
    return result

def library_scope(config):
    import hashlib
    if config.get('provider')=='music_assistant':
        from curnt.services import music_assistant as ma
        cfg=ma.load(Path(SETTINGS).parent)
        from curnt.services import raumfeld_radio,radio_browser,ard_sounds
        p=Path(SETTINGS).parent
        return hashlib.sha256(json.dumps([cfg,config.get('media_categories'),config.get('media_sort'),config.get('_room_targets'),radio_target(config),raumfeld_radio.enabled(p),radio_browser.load(p),radio_browser.targets(p),ard_sounds.enabled(p),ard_sounds.targets(p)],sort_keys=True).encode()).hexdigest()
    scope=[config.get(k) for k in ('provider','entity_id','media_categories','media_sort','podcast_mode','combined_music')]
    from curnt.services import raumfeld_radio
    scope.append(raumfeld_radio.enabled(Path(SETTINGS).parent))
    scope.append(radio_target(config))
    from curnt.services import radio_browser
    scope.append(radio_browser.load(Path(SETTINGS).parent))
    scope.append(radio_browser.targets(Path(SETTINGS).parent))
    from curnt.services import ard_sounds
    scope.append(ard_sounds.targets(Path(SETTINGS).parent))
    scope.append(ard_sounds.enabled(Path(SETTINGS).parent))
    if config.get('provider')=='spotify_direct':
        from curnt.services import spotify_direct,spotify_extra_playlists
        scope.extend([profiles.scope(config),spotify_extra_playlists.load(profiles.path_for(config))])
    import sys
    if mixed_music.enabled(config,sys.modules[__name__]):
        from curnt.services import music_assistant as ma
        scope.extend([config.get('_room_id'),config.get('_room_targets'),config.get('_music_priority'),ma.load(Path(SETTINGS).parent)])
    return hashlib.sha256(json.dumps(scope,sort_keys=True).encode()).hexdigest()


def exposed_categories(config):
    if config.get('provider')=='alexa':cats=[]
    elif config.get('provider')=='music_assistant':
        from curnt.services import music_assistant as ma
        cats=[c for c in config.get('media_categories',['playlists']) if c in ma.CATEGORIES]
        if config.get('hardware') not in ('presto','android'):return cats
    else:cats=[] if radio_only(config) else list(config.get('media_categories',['playlists']))
    from curnt.services import radio_browser
    from curnt.services import ard_sounds, raumfeld_radio
    p=Path(SETTINGS).parent
    if config.get('provider')=='alexa':
        target=radio_target(config)
        if target and target in radio_rooms(config):cats.append('radio')
        if target and target in ard_sounds.targets(p) and ard_sounds.enabled(p):cats.append('football')
        return cats
    if radio_browser.enabled(p) or raumfeld_radio.enabled(p):cats.append('radio')
    if ard_sounds.enabled(p):cats.append('football')
    return cats


def _radio_projection(config,radio,target):
    from curnt.services import radio_handoff
    from curnt.services.tufty_cover import remember_cover, prefetch, presto_art_size
    projected=radio_handoff.project(Path(SETTINGS).parent,dock_key(config),radio,target)
    if config.get('_radio_group_targets'):
        projected.update(audio_groups.radio_panel(Path(SETTINGS).parent,dock_key(config),radio,target,config['_radio_group_targets'],selected_room(config)))
    remember_cover(config,projected.get('cover_reference',''))
    # Foreign playback is a menu, not a local player. Do not fetch its cover.
    if projected.get('source')==target:
        mode=config.get('display_mode','cover')
        prefetch(projected.get('cover_reference',''),[presto_art_size(config,mode)] if config.get('hardware') in ('presto','android') else ['full' if mode=='full_cover' else 'small'])
    if config.get('hardware') in ('presto','android') and target and selected_room(config) and projected.get('source')==target and target!=selected_room(config):
        projected={**projected,'actual_source':target,'source':selected_room(config),'sources':[selected_room(config) if v==target else v for v in projected.get('sources',[])]}
    return projected


def get_state(config,private):
    from curnt.services import speaker_power
    startup=speaker_power.status(Path(SETTINGS).parent,radio_target(config))
    if startup and startup['speaker_start']=='pending':
        # Project the accepted job without pretending playback is confirmed.
        target=selected_room(config) or radio_target(config)
        data=radio_idle(config)
        return {**data,**startup,'source':target,'ha_state':'buffering' if startup['speaker_start']=='pending' else 'idle',
                'title':startup['speaker_start_message'],'track_id':startup['speaker_start_station']}
    import sys
    try:
        if mixed_music.enabled(config,sys.modules[__name__]):
            data=mixed_music.state(config,private,sys.modules[__name__])
        else:data=_single_state(config,private)
    except (OSError,ValueError,RuntimeError):
        if not startup:raise
        data=radio_idle(config)
    if startup and not data.get('playing'):
        return {**data,**startup,'title':startup['speaker_start_message']}
    if startup:speaker_power.clear_failure(Path(SETTINGS).parent,radio_target(config))
    with raumfeld_live._lock:
        job=raumfeld_live._results.get(dock_key(config))
        if job and job[3]=='selected_start' and job[5]==selected_room(config) and (job[2]=='pending' or time.monotonic()-job[0]<120):
            data={**data,'group_job':job[2],'group_action':job[3],'group_error':job[4]}
    return data


def _single_state(config,private):
    music=None
    from curnt.services import raumfeld_radio,radio_handoff
    path=Path(SETTINGS).parent
    target=selected_room(config)
    rt=radio_target(config)
    radios=raumfeld_radio.states(path) if rt else {}
    radio=radios.get(rt)
    if radio and radio.get('playing') is True:
        return _radio_projection(config,radio,rt)
    foreign=radio_handoff.active_other(path,rt,radios)
    if config.get('provider')=='alexa':
        from curnt.services import alexa
        return alexa.remote_state(path,target)
    if config.get('provider')=='music_assistant':
        from curnt.services import music_assistant as ma
        from curnt.services.tufty_cover import remember_cover
        status=radio_handoff.project(path,dock_key(config),radio_idle(config),rt)
        if status.get('raumfeld_job')=='pending':return status
        try:state=ma.state(ma.client(path),target)
        except (OSError,ValueError,RuntimeError):
            if foreign or radio:return _radio_projection(config,foreign or radio,rt)
            # Keep the independent radio catalogue reachable if MA is offline.
            if rt and rt in radio_rooms(config):return {**status,'ha_state':'unavailable','playing':None}
            raise
        if not state.get('playing') and state.get('ha_state')!='buffering' and (foreign or radio):return _radio_projection(config,foreign or radio,rt)
        remember_cover(config,'')
        return state
    if radio_only(config):
        if foreign or radio:return _radio_projection(config,foreign or radio,rt)
        idle=radio_idle(config)
        if rt and rt in radio_rooms(config) and not raumfeld_radio.sampled(path,rt):
            idle.update(ha_state='unavailable',playing=None)
        return radio_handoff.project(path,dock_key(config),idle,rt)
    try:
        if config.get('provider') == 'spotify_direct':
            state=account_state(config)
        else:
            music = bridge(config,private)
            state = music.state()
            from curnt.services.tufty_ha_library import observe
            observe(music,state)
    except (OSError,ValueError,RuntimeError):
        status=radio_handoff.project(path,dock_key(config),radio_idle(config),rt)
        if status.get('raumfeld_job') in ('pending','failed'):return status
        if config.get('provider')=='spotify_direct' and multiroom.enabled():
            idle=radio_idle(config)
            group=audio_groups.spotify_panel(path,dock_key(config),idle,target,config.get('_group_targets',{}))
            if group.get('group_job') in ('pending','failed'):
                return {**idle,**group,'audio_source':'spotify','ha_state':'unavailable','playing':None,
                        'raumfeld_job':group['group_job'] if group.get('group_action') in ('join','leave') else None,
                        'raumfeld_error':group.get('group_error')}
        if foreign or radio:return _radio_projection(config,foreign or radio,rt)
        raise
    grouped=multiroom.enabled()
    spotify_local=state.get('playing') and scoped_matches(state.get('source'),target,grouped)
    if not spotify_local:
        # Preserve Spotify as the default active foreign source. A paused local
        # radio must not conceal a playing radio elsewhere if Spotify is idle.
        if foreign and not state.get('playing'):return _radio_projection(config,foreign,rt)
        if radio and not foreign:
            grouped_status=audio_groups.spotify_panel(path,dock_key(config),state,target,config.get('_group_targets',{})) if grouped and config.get('provider')=='spotify_direct' else {}
            if not grouped_status.get('group_source') and not grouped_status.get('group_job') in ('pending','failed'):return _radio_projection(config,radio,rt)
    if grouped:
        state={**state,**raumfeld_live.options(path,dock_key(config),state,target)}
        if config.get('provider')=='spotify_direct':
            state={**state,**audio_groups.spotify_panel(path,dock_key(config),state,target,config.get('_group_targets',{}))}
    projected=scoped_project(state,target,grouped)
    if can_prepare_native_target(config,target) and target not in (projected.get('sources') or []):
        projected={**projected,'sources':[*projected.get('sources',[]),target]}
    from curnt.services.radio_artwork import easter_cover
    special=easter_cover(projected.get('artist',''),projected.get('title',''))
    if special:projected={**projected,'cover_reference':special}
    from curnt.services.tufty_cover import remember_cover
    remember_cover(config,projected.get('cover_reference') or '',music)
    if music is not None and projected.get('cover_reference') and projected.get('playing'):
        from curnt.services.tufty_cover import prefetch, presto_art_size
        mode=config.get('display_mode','cover')
        if config.get('hardware') in ('presto','android'):
            if mode!='text' or config.get('caselights_enabled') is True:
                prefetch(projected['cover_reference'],[presto_art_size(config,mode)])
        elif mode!='text': prefetch(projected['cover_reference'],['full' if mode=='full_cover' else 'small'])
    # A pending native radio job is visible even if the old source disappears
    # during a zone transition, rather than accidentally exposing Spotify controls.
    status=radio_handoff.project(path,dock_key(config),radio_idle(config),rt)
    if status.get('raumfeld_job')=='pending':return status
    if status.get('raumfeld_job')=='failed' and not projected.get('playing'):
        projected={**projected,'raumfeld_job':'failed','radio_job_action':status.get('radio_job_action')}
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
    desired=normalized.get(normalize_uid(payload['uid']))
    if payload.get('scoped') is True and desired:
        from curnt.services import raumfeld_radio,radio_handoff
        path=Path(SETTINGS).parent
        local=raumfeld_radio.state(path,desired)
        if desired in raumfeld_radio.all_rooms(path) and ((local and local.get('playing')) or radio_handoff.active_other(path,desired)):
            _remember_nfc(config,desired)
            return {'action':'remember','target':desired,'selected_target':desired}
    music = bridge(config, private)
    started = time.monotonic()
    current = music.state()
    DIAG.info('MUSIC_DIAG dock_before source=%r playing=%s state=%r read_ms=%s', current.get('source'), current.get('playing'), current.get('ha_state'), _diag_ms(started))
    desired=normalized.get(normalize_uid(payload['uid']))
    projected=scoped_project(current,desired,multiroom.enabled())
    # In Spotify Multiroom, an unassigned Raumfeld room is not advertised as a
    # Connect target. Retain the configured NFC target without a Spotify write;
    # join capability is separately verified against the actual Raumfeld host.
    from curnt.services import radio_browser
    if payload.get('scoped') is True and desired and desired not in projected['sources'] and (multiroom.enabled() or desired in raumfeld_radio.all_rooms(Path(SETTINGS).parent)):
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
        if current['playing'] and (not scoped or scoped_matches(current['source'],_DOCK_TARGETS.get(dock_key(config)),multiroom.enabled())):
            music.command('pause')
    # Deliberately retain the selected room for subsequent Play.
    return {'action':'undocked', 'target':_DOCK_TARGETS.get(dock_key(config))}


def native_group_name(source):
    names=multiroom.members(source)
    return bool(names and all(raumfeld_live.is_native_target(Path(SETTINGS).parent,n) for n in names))

def scoped_matches(actual,target,active=False):
    return multiroom.matches(actual,target,bool(active and native_group_name(actual)))

def scoped_resolve(target,sources,current=None,active=False):
    return multiroom.resolve(target,[s for s in sources if s==target or not multiroom.members(s) or native_group_name(s)],current,active)

def scoped_project(state,target,active=False):
    if not active:return state
    current=state.get('source');sources=state.get('sources') or []
    accepted=[s for s in sources if s==target or not multiroom.members(s) or native_group_name(s)]
    projected=multiroom.project({**state,'sources':accepted},target,native_group_name(current) or (not multiroom.members(current) and any(native_group_name(s) for s in accepted)))
    projected['sources']=list(dict.fromkeys([*sources,*projected.get('sources',[])]))
    if multiroom.members(current) and not native_group_name(current) and current!=target:
        projected['source']=current;projected.pop('actual_source',None)
    return projected

def can_prepare_native_target(config,target):
    # Discovery is only a hint to offer/start a command. The mode transaction
    # verifies physical identity, permissions and playback on the live host.
    return config.get('provider')=='spotify_direct' and raumfeld_live.is_native_target(Path(SETTINGS).parent,target)


def ensure_dock_target(config, music):
    """Verify the selected target before any playback-starting action."""
    desired = config.get('presto_music_target') if config.get('hardware') in ('presto','android') else _DOCK_TARGETS.get(dock_key(config))
    if config.get('hardware') in ('presto','android') and not desired: raise ValueError('Presto playback target missing')
    if desired is not None:
        current = music.state()
        grouped=multiroom.enabled()
        if grouped and scoped_matches(current['source'],desired,True):return
        if scoped_resolve(desired,current['sources'],current['source'],grouped) is None and not can_prepare_native_target(config,desired):
            raise RuntimeError('Dock playback target unavailable')
        if current['source'] != desired:
            music.command('select_source', desired)
            # HA's service call is only an acknowledgement, not confirmation.
            if not scoped_matches(music.state()['source'],desired,multiroom.enabled()):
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
    from contextlib import nullcontext
    preparation=music.playback_target(target,new_playback=True) if callable(getattr(type(music),'playback_target',None)) else nullcontext((music._device_id(target),None))
    with preparation as (device_id,prepared):
        if credentials(music.token_path).get('authorization_id') != auth_id:
            raise ValueError('Spotify authorization changed')
        path = '/me/player/play?' + urlencode({'device_id':device_id})
        if live_uri == uri and scoped_matches(live.get('source'),target,multiroom.enabled()) and live.get('device_id') in (None,device_id):
            music._api(path, 'PUT')
        else:
            body = playback_body(uri, 'episode')
            body['position_ms'] = int(round(position * 1000))
            music._api(path, 'PUT', body)
    return music._notify({'accepted':True, 'confirmed':False})


from curnt.services.tufty_music_bridge import serialized

@serialized
def ma_command(config,payload):
    from curnt.services import music_assistant as ma
    action=payload.get('action');target=selected_room(config)
    fixed=config.get('hardware') in ('presto','android')
    if action=='release_dock' and not fixed:return _release_nfc(config)
    if action in ('undock','dock') and not fixed:
        if payload.get('retained') is True and not config.get('nfc_retention_minutes',0):return _release_nfc(config)
        uid=payload.get('uid')
        if action=='undock' or uid is None:return {'action':'undocked','target':target}
        desired=(config.get('docks') or {}).get(normalize_uid(uid))
        if desired:
            if config.get('dock_insert_action')=='none' and payload.get('observe_only') is not True:
                return {'action':'none','target':desired}
            _remember_nfc(config,desired)
            return {'action':'remember','target':desired,'selected_target':desired}
        if config.get('nfc_retention_minutes',0):return _release_nfc(config)
        return {'action':'ignore','target':None}
    api=ma.client(Path(SETTINGS).parent)
    if action=='select_source' and not fixed:
        desired=payload.get('value')
        if desired not in ma.sources(api):raise ValueError('Music Assistant target unavailable')
        _NFC_TARGETS.pop(dock_key(config),None)
        _DOCK_TARGETS[dock_key(config)]=desired
        return {'accepted':True,'confirmed':True,'target':desired}
    if action in ('play_media','play_playlist'):
        desired=payload.get('source')
        if 'dock_uid' in payload:
            if fixed or desired is not None:raise ValueError('Choose exactly one target')
            desired=(config.get('docks') or {}).get(normalize_uid(payload['dock_uid']))
        if not isinstance(desired,str) or not desired or (fixed and desired!=target) or (payload.get('nfc_auto') is True and target!=desired):raise ValueError('Music Assistant target changed')
        category=payload.get('category') if action=='play_media' else 'playlists'
        if 'search_ref' in payload:
            import sys
            from curnt.services import android_search
            row=android_search.resolve(config,payload,sys.modules[__name__])
            if row.get('_provider')!='music_assistant' or category not in ('albums','playlists','tracks'):raise ValueError('Music Assistant: media not playable')
            player,_=ma.player_queue(api,desired,True)
            ma.submit_play(api,player,row['id'])
            result={'accepted':True,'confirmed':False,'target':desired}
        else:
            if category not in exposed_categories(config):raise ValueError('Media category disabled')
            result=ma.play(api,desired,category,payload.get('value'))
        if not fixed:
            if payload.get('nfc_auto') is not True:_NFC_TARGETS.pop(dock_key(config),None)
            _DOCK_TARGETS[dock_key(config)]=desired
        return result
    if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume'):
        if not target or payload.get('expected_source')!=target or payload.get('source',target)!=target or payload.get('audio_source')!='music_assistant':raise ValueError('Music Assistant playback target changed')
        return ma.control(api,target,action,payload.get('value'))
    raise ValueError('Music Assistant: command not supported')


def command(config,private,payload):
    import sys
    if not isinstance(payload,dict):raise ValueError('Expected JSON object')
    if 'selected_rooms' in payload:
        from curnt.services import selected_playback
        return selected_playback.execute(config,private,payload,sys.modules[__name__])
    from curnt.services import speaker_power
    action=payload.get('action')
    from curnt.services import radio_handoff
    if (raumfeld_live.busy() or radio_handoff.busy()) and action in (
        'play','pause','toggle','previous','next','shuffle','repeat','volume','play_media','play_playlist',
        'resume_episode','series_play','bookmark_resume','bookmark_from_start','shortcut_play','takeover','join','leave',
        'group_join','group_leave','group_volume','group_level','queue_track'):
        raise ValueError('Lautsprecheraktion läuft bereits. Bitte warten.')
    rt=radio_target(config)
    if rt and speaker_power.status(Path(SETTINGS).parent,rt).get('speaker_start')=='pending':
        # Exact scoped cancellation only. Do not start a second source while
        # a delayed write to the same output remains queued.
        if action=='pause' and payload.get('audio_source')=='radio' and payload.get('expected_source')==selected_room(config) and payload.get('source',payload.get('expected_source'))==selected_room(config):
            speaker_power.cancel(Path(SETTINGS).parent,rt)
            return {'accepted':True,'confirmed':False}
        if action not in ('dock','undock','release_dock','select_source','shortcut_save','shortcut_remove') and not (action=='play_media' and payload.get('category') in ('radio','football')):
            raise ValueError('Lautsprecher startet bereits. Bitte warten.')
    if action in ('series_create','series_add','series_import','series_remove','series_select','series_complete','series_remove_episode','series_play','sleep_start','sleep_cancel','sleep_extend'):
        from curnt.services import spotify_listening
        return spotify_listening.execute(config,private,payload,sys.modules[__name__])
    if action in ('radio_playlist_target','radio_add_favorite','radio_add_playlist','radio_playlist_create'):
        from curnt.services import spotify_radio_finds
        return spotify_radio_finds.execute(config,private,payload,sys.modules[__name__])
    if payload.get('action') in ('shortcut_save','shortcut_remove','shortcut_play'):
        from curnt.services import music_shortcuts
        return music_shortcuts.execute(config,private,payload,sys.modules[__name__])
    if payload.get('action')=='queue_track':
        from curnt.services import music_queue
        return music_queue.execute(config,private,payload,sys.modules[__name__])
    if mixed_music.enabled(config,sys.modules[__name__]):
        return mixed_music.command(config,private,payload,sys.modules[__name__])
    return _single_command(config,private,payload)


def _single_command(config,private,payload):
    if not isinstance(payload,dict): raise ValueError('Expected JSON object')
    action=payload.get('action')
    if config.get('provider')=='alexa' and not (action=='play_media' and payload.get('category') in ('radio','football') or payload.get('audio_source')=='radio' and action in ('play','pause','toggle','previous','next','volume','takeover','join','leave','group_join','group_leave','group_volume','group_level')):
        from curnt.services import alexa,radio_handoff
        if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Audio group change in progress')
        from curnt.services import raumfeld_radio
        rt=radio_target(config)
        if rt and (raumfeld_radio.state(Path(SETTINGS).parent,rt) or {}).get('playing'):raise ValueError('Audio source changed; refresh playback')
        return alexa.remote_command(Path(SETTINGS).parent,selected_room(config),payload)
    if action in ('bookmark_save','bookmark_auto','bookmark_auto_set','bookmark_remove','bookmark_resume','bookmark_from_start','bookmark_sync'):
        from curnt.services import spotify_bookmarks as bookmarks
        if not ((payload.get('_android_client') is True and config.get('hardware')=='android') or (payload.get('_presto_client') is True and config.get('hardware')=='presto')) or config.get('provider')!='spotify_direct':
            raise ValueError('Spotify Android bookmarks unavailable')
        target=selected_room(config)
        if not target or payload.get('source')!=target or payload.get('expected_account_scope')!=profiles.scope(config):
            raise ValueError('Playback target or account changed')
        music=bridge(config,private)
        if action in ('bookmark_save','bookmark_auto'):
            from curnt.services import raumfeld_radio
            radio=raumfeld_radio.state(Path(SETTINGS).parent,radio_target(config))
            if radio and radio.get('playing'):raise ValueError('Radio playback active')
            row=bookmarks.save(music,target,payload.get('value'),multiroom.enabled() and can_prepare_native_target(config,target),auto=True if action=='bookmark_auto' else None)
            return {'accepted':True,'confirmed':True,'bookmark':row}
        if action=='bookmark_remove':
            if not bookmarks.remove(music,payload.get('value')):raise ValueError('Spotify-Lesezeichen konnte nicht sicher entfernt werden')
            return {'accepted':True,'confirmed':True}
        if action=='bookmark_auto_set':
            row=bookmarks.set_auto(music,payload.get('value'),payload.get('enabled'))
            return {'accepted':True,'confirmed':True,'bookmark':row}
        if action=='bookmark_sync':
            bookmarks.request_sync(music)
            return {'accepted':True,'confirmed':False}
        bookmarks.sync_best_effort(music)
        row=bookmarks.find(music,payload.get('value'))
        if not row:raise ValueError('Bookmark not found')
        # Do not bypass an in-flight group change or radio handoff.
        from curnt.services import radio_handoff,raumfeld_radio
        if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Group change in progress')
        profiles.verify(config)
        result=music.play_ordered_album(row['album_uri'],target,None if action=='bookmark_from_start' else row)
        if row.get('auto') is True and row.get('auto_ignore_track'):
            bookmarks.set_auto(music,row['album_uri'],True)
        raumfeld_radio.invalidate(Path(SETTINGS).parent,radio_target(config))
        return result
    if action in ('group_join','group_leave','group_volume','group_level') and payload.get('audio_source')=='radio':
        from curnt.services import radio_handoff,raumfeld_radio
        desired=selected_room(config);rt=radio_target(config)
        if not desired or payload.get('source')!=desired or payload.get('expected_source')!=desired or payload.get('expected_account_scope')!=profiles.scope(config):raise ValueError('Radio target or account changed')
        state=raumfeld_radio.state(Path(SETTINGS).parent,rt)
        if not state or radio_handoff.identity(state)!=payload.get('radio_station_id'):raise ValueError('Radio playback changed')
        return audio_groups.radio_command(Path(SETTINGS).parent,dock_key(config),state,rt,config.get('_radio_group_targets',{}),desired,payload.get('group_source',''),payload.get('group_target'),action,payload.get('value'),private)
    if config.get('provider')=='music_assistant' and (config.get('hardware') not in ('presto','android') or not (
        action=='play_media' and payload.get('category') in ('radio','football')
        or payload.get('audio_source')=='radio' and action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','takeover','join','leave','select_source'))):
        return ma_command(config,payload)
    scoped = payload.get('scoped') is True
    grouped=multiroom.enabled()
    from curnt.services import radio_handoff
    if action in ('takeover','join','leave') and payload.get('audio_source')=='radio':
        desired=selected_room(config)
        if not desired or not radio_target(config) or payload.get('expected_source')!=desired:raise ValueError('Radio target changed')
        source=payload.get('source');station=payload.get('radio_station_id')
        if not isinstance(source,str) or not source or not isinstance(station,str) or not station:raise ValueError('Radio session missing')
        return radio_handoff.start(Path(SETTINGS).parent,dock_key(config),radio_target(config) if source==desired else source,radio_target(config),station,action,private=private,allowed=config.get('_radio_group_targets'))
    if radio_handoff.busy() and action not in ('release_dock','undock') and not (action=='dock' and payload.get('observe_only') is True):
        raise ValueError('Radio group or takeover in progress')
    if action in ('group_join','group_leave','group_volume','group_level'):
        if config.get('provider')!='spotify_direct' or not grouped or radio_only(config):
            raise ValueError('Multiroom nicht verfügbar')
        desired=selected_room(config)
        if not desired or payload.get('source')!=desired or payload.get('expected_source')!=desired or payload.get('expected_account_scope')!=profiles.scope(config):
            raise ValueError('Raum oder Konto geändert')
        if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Gruppenwechsel läuft')
        profiles.verify(config)
        live=account_state(config)
        source=live.get('source','')
        targets=config.get('_group_targets',{})
        member=payload.get('group_target')
        if not raumfeld_live.same_source(source,raumfeld_live.source_names(payload.get('group_source'))) or desired not in raumfeld_live.source_names(source) or not set(raumfeld_live.source_names(source))<=set(targets):
            raise ValueError('Wiedergabegruppe geändert')
        from curnt.services import raumfeld_radio
        affected=set(raumfeld_live.source_names(source))|{radio_target(config)}
        if isinstance(member,str):affected.add(member)
        if any(isinstance(v,dict) and v.get('playing') is True for k,v in raumfeld_radio.states(Path(SETTINGS).parent).items() if k in affected):
            raise ValueError('Andere Audioquelle aktiv')
        if action in ('group_join','group_leave'):
            if not isinstance(member,str) or member not in targets:raise ValueError('Lautsprecher nicht freigegeben')
            return raumfeld_live.start(Path(SETTINGS).parent,dock_key(config),bridge(config,private),source,member,action[6:],anchor=desired)
        return raumfeld_live.start_volume(Path(SETTINGS).parent,dock_key(config),bridge(config,private),source,member,payload.get('value'),action=='group_level',anchor=desired)
    if action in ('join','leave'):
        if radio_only(config):raise ValueError('Radio grouping unavailable')
        if not grouped:raise ValueError('Raumfeld group control disabled')
        desired=config.get('presto_music_target') if config.get('hardware') in ('presto','android') else _DOCK_TARGETS.get(dock_key(config))
        if not desired or payload.get('expected_source')!=desired:raise ValueError('Raumfeld target changed')
        source=payload.get('source')
        if not isinstance(source,str) or not source:raise ValueError('Raumfeld source missing')
        return raumfeld_live.start(Path(SETTINGS).parent,dock_key(config),bridge(config,private),source,desired,action)
    if grouped and raumfeld_live.busy() and action not in ('release_dock','undock') and not (action=='dock' and payload.get('observe_only') is True):
        raise ValueError('Raumfeld group change in progress')
    from curnt.services import raumfeld_radio
    radio_path=Path(SETTINGS).parent
    target=radio_target(config)
    if action=='play_media' and payload.get('category') in ('radio','football'):
        if config.get('hardware') in ('presto','android'):
            if payload.get('source')!=selected_room(config):raise ValueError('Presto playback target changed')
        else:
            target=payload.get('source')
            if not isinstance(target,str) or not target:raise ValueError('Radio playback target missing')
            if payload.get('nfc_auto') is True and selected_room(config)!=target:raise ValueError('Radio dock target changed')
        from curnt.services import radio_browser
        if target not in raumfeld_radio.all_rooms(radio_path):raise ValueError('Radio not available for target; check room speaker assignment')
        sid=payload.get('value')
        if payload.get('category')=='football':
            from curnt.services import ard_sounds,ha_radio,dlna_radio,speaker_power,badgeware
            if target in ard_sounds.native_rooms(radio_path) and not speaker_power.configured(badgeware.load(radio_path/'tufty_music.json'),target):result=raumfeld_radio.play_ard(radio_path,target,sid)
            elif target in dlna_radio.targets(radio_path,True) or speaker_power.configured(badgeware.load(radio_path/'tufty_music.json'),target):result=dlna_radio.start(radio_path,target,sid,private)
            else:result=ha_radio.play_ard(radio_path,target,sid,private,allowed=config.get('_radio_group_targets'))
        elif isinstance(sid,str) and sid.startswith(radio_browser.PREFIX):
            result=radio_browser.play(radio_path,target,sid,private,allowed=config.get('_radio_group_targets'))
        else:
            if not raumfeld_radio.available(radio_path,target):raise ValueError('Raumfeld TuneIn not available for target')
            result=raumfeld_radio.play(radio_path,target,sid)
        if config.get('hardware') not in ('presto','android'):
            if payload.get('nfc_auto') is not True:_NFC_TARGETS.pop(dock_key(config),None)
            _DOCK_TARGETS[dock_key(config)]=target
        return result
    if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode') and target in radio_rooms(config):
        current_radio=raumfeld_radio.state(radio_path,target)
        if payload.get('audio_source')=='radio':
            if payload.get('expected_source')!=(selected_room(config) if config.get('hardware') in ('presto','android') else target) or payload.get('source',payload.get('expected_source'))!=payload.get('expected_source'):raise ValueError('Radio playback target changed')
            if current_radio and current_radio.get('radio_backend') in ('radio_browser_dlna','ard_sounds_dlna'):
                from curnt.services import dlna_radio
                return dlna_radio.command(radio_path,target,action,payload.get('value'))
            if current_radio and current_radio.get('radio_backend')=='ard_sounds_ha':
                from curnt.services import ha_radio
                return ha_radio.command(radio_path,target,action,payload.get('value'),private,allowed=config.get('_radio_group_targets'),expected=current_radio)
            if current_radio and current_radio.get('radio_backend')=='radio_browser':
                from curnt.services import radio_browser
                return radio_browser.command(radio_path,target,action,payload.get('value'),private,allowed=config.get('_radio_group_targets'),expected=current_radio)
            if current_radio is None:raise ValueError('Radio playback unavailable; refresh')
            return raumfeld_radio.command(radio_path,target,action,payload.get('value'))
        if current_radio is not None:
            if current_radio.get('playing'):raise ValueError('Audio source changed; refresh playback')
            if config.get('provider')=='music_assistant':raise ValueError('Audio source changed; refresh playback')
            live=account_state(config) if config.get('provider')=='spotify_direct' else bridge(config,private).state()
            if not (live.get('playing') and scoped_matches(live.get('source'),target,True)):
                raise ValueError('Audio source changed; refresh playback')
    elif payload.get('audio_source')=='radio' and action!='select_source':raise ValueError('Radio playback target changed')
    if action=='select_source' and payload.get('audio_source')=='radio' and config.get('hardware') not in ('presto','android'):
        desired=payload.get('value')
        if desired not in raumfeld_radio.all_rooms(radio_path):raise ValueError('Radio target unavailable')
        _NFC_TARGETS.pop(dock_key(config),None)
        _DOCK_TARGETS[dock_key(config)]=desired
        return {'accepted':True,'confirmed':True,'target':desired}
    if config.get('provider') in ('music_assistant','alexa'):raise ValueError('Radio command not supported for target')
    if radio_only(config):
        if config.get('hardware') in ('presto','android'):raise ValueError('Choose a radio station')
        if action=='dock':
            if payload.get('uid') is None:return {'action':'undocked','target':target}
            desired=(config.get('docks') or {}).get(normalize_uid(payload['uid']))
            if desired in raumfeld_radio.all_rooms(radio_path):_remember_nfc(config,desired);return {'action':'remember','target':desired}
            return {'action':'ignore','target':None}
        if action in ('undock','release_dock'):
            if action=='release_dock':_release_nfc(config)
            return {'action':'undocked','target':target}
        raise ValueError('Choose a radio station')
    if config.get('hardware') in ('presto','android'):
        desired=config.get('presto_music_target','')
        if not desired: raise ValueError('Presto playback target missing')
        if action in ('dock','undock','release_dock','select_source'): raise ValueError('Presto has a fixed target')
        if action=='volume':
            value=payload.get('value')
            if type(value) is not int or not 0<=value<=100 or payload.get('source')!=desired or (scoped and payload.get('expected_source')!=desired):
                raise ValueError('Invalid volume or playback target')
            music=bridge(config,private)
            if config.get('provider')=='spotify_direct':
                current=account_state(config)
                if not scoped_matches(current.get('source'),desired,grouped) or not current.get('can_volume') or not current.get('device_id'):
                    raise ValueError('Playback control unavailable or room changed')
                return music.command('volume',value,device_id=current['device_id'])
            return music.command('volume',value,expected_source=desired)

        if action in ('shuffle','repeat') and payload.get('_android_client') is True and config.get('provider')=='spotify_direct':
            # Same device-specific, capability-checked snapshot path as volume.
            # Avoid two synchronous /me/player calls for one Android control.
            value=payload.get('value')
            if payload.get('source')!=desired or payload.get('expected_source')!=desired:
                raise ValueError('Playback target changed')
            if (action=='shuffle' and type(value) is not bool) or (action=='repeat' and value not in ('off','context','track')):
                raise ValueError('Invalid playback control value')
            current=account_state(config)
            if not scoped_matches(current.get('source'),desired,grouped) or not current.get('can_'+action) or not current.get('device_id'):
                raise ValueError('Playback control unavailable or room changed')
            return bridge(config,private).command(action,value,device_id=current['device_id'])
        if action in ('play','pause','next','previous'):
            if payload.get('source')!=desired or (scoped and payload.get('expected_source')!=desired):
                raise ValueError('Playback target changed')
            music=bridge(config,private)
            if config.get('provider')=='spotify_direct':
                current=account_state(config)
                if not scoped_matches(current.get('source'),desired,grouped) or not current.get('device_id'):
                    raise ValueError('Playback target changed')
                return music.command(action,device_id=current['device_id'])
            return music.command(action,expected_source=desired)
        if action=='takeover':
            current=bridge(config,private).state()
            if (scoped_resolve(desired,current['sources'],current['source'],grouped) is None and not can_prepare_native_target(config,desired)) or not current['playing'] or scoped_matches(current['source'],desired,grouped) or current['source']!=payload.get('source'):
                raise ValueError('No transferable playback')
            return bridge(config,private).command('select_source',desired)
        if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode'):
            if not scoped_matches(bridge(config,private).state().get('source'),desired,grouped): raise ValueError('Playback is in another room')
        if action in ('play_playlist','play_media'):
            payload=dict(payload,source=desired);payload.pop('dock_uid',None)
    if action == 'release_dock':
        return _release_nfc(config)
    if action == 'takeover':
        desired = _DOCK_TARGETS.get(dock_key(config))
        music = bridge(config, private)
        current = music.state()
        if (not desired or (scoped_resolve(desired,current['sources'],current['source'],grouped) is None and not can_prepare_native_target(config,desired)) or not current['playing']
                or scoped_matches(current['source'],desired,grouped) or current['source'] != payload.get('source')):
            raise ValueError('Keine übernehmbare Wiedergabe am gewählten Ziel')
        return music.command('select_source', desired)
    if scoped and action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode'):
        desired = config.get('presto_music_target') if config.get('hardware') in ('presto','android') else _DOCK_TARGETS.get(dock_key(config)) or payload.get('expected_source')
        if desired:
            music=bridge(config,private)
            current = music.state()
            if not scoped_matches(current['source'],desired,grouped):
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
            if 'search_ref' in payload:
                import sys
                from curnt.services import android_search
                match=android_search.resolve(config,payload,sys.modules[__name__])
            else:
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
            if payload.get('ordered_album') is True and payload.get('_android_client') is True and config.get('hardware') in ('presto','android') and config.get('provider')=='spotify_direct' and match['media_type']=='album':
                from curnt.services import spotify_bookmarks as bookmarks
                if payload.get('from_start') is not True and config.get('hardware')=='android' and getattr(music,'authorization_id',None):
                    if bookmarks.find(music,match['id']):bookmarks.sync_best_effort(music)
                bookmark=bookmarks.find(music,match['id']) if payload.get('from_start') is not True and config.get('hardware')=='android' and getattr(music,'authorization_id',None) else None
                result = music.play_ordered_album(match['id'],source,bookmark)
            else:
                result = music.play_media_on_source(match['id'], match.get('_ha_type',match['media_type']), source)
            raumfeld_radio.invalidate(radio_path,radio_target(config) if config.get('_unified_speaker') else source)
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
        current = account_state(config) if config.get('provider') == 'spotify_direct' else music.state()
        if not current.get('can_'+action) or not current.get('source') or not scoped_matches(current['source'],payload.get('source'),grouped):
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


def _android_uid(handler):
    from curnt.services.android_nfc import header_uid
    return header_uid(handler.headers)

def add_bookmark_state(config,private,data, sync=False):
    if config.get('hardware') not in ('android','presto') or config.get('provider')!='spotify_direct':return
    from curnt.services import spotify_bookmarks as bookmarks
    try:
        provider=bridge(config,private)
        if sync:bookmarks.sync_best_effort(provider)
        data['bookmarks']=bookmarks.list_items(provider)
        data['bookmark_write_authorized']=bookmarks.write_authorized(provider)
        from curnt.services import spotify_radio_finds
        spotify_radio_finds.state(config,provider,data)
        from curnt.services import spotify_listening
        spotify_listening.state(config,provider,data,selected_room(config))
    except (OSError,ValueError,RuntimeError):
        LOG.warning('Spotify bookmarks unavailable')
        return
    data['can_bookmark']=data.get('audio_source') not in ('radio','music_assistant') and bool((data.get('track_id') or '').startswith('spotify:track:')) and data.get('source')==selected_room(config) and not data.get('resume_available')


def handle_get(handler, private):
    from curnt.services.tufty_app_status import check
    if check(Path(SETTINGS),handler.headers.get('Authorization'),'music'):
        return handler.send_json({'error':'app_not_configured'},409)
    config=authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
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
        data['account_scope'] = profiles.scope(config)
        if handler.headers.get('X-CURNT-Android')=='1' or (config.get('hardware')=='presto' and handler.headers.get('X-CURNT-Presto')=='1'):add_bookmark_state(config,private,data,handler.headers.get('X-CURNT-Bookmark-Sync')=='1' and config.get('hardware')=='android')
        if handler.headers.get('X-CURNT-Android')=='1':
            from curnt.services import music_shortcuts
            music_shortcuts.state(config,data,sys.modules[__name__])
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
    config=authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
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
        # In-process web remote dispatch may skip the redundant settings read.
        # Validate all of its current addressing information before any action.
        if config.get('web_remote') is True and isinstance(payload,dict) and payload.get('scoped') is True:
            target=selected_room(config)
            if (not isinstance(payload,dict) or not target
                or handler.headers.get('X-CURNT-Room','')!=(config.get('_room_id') or '')
                or payload.get('scoped') is not True or payload.get('source')!=target
                or payload.get('expected_source')!=target
                or payload.get('expected_account_scope')!=profiles.scope(config)):
                _diag_response(handler,{'error':'Raum oder Konto geändert'},409);return
        if isinstance(payload,dict) and 'expected_account_scope' in payload and payload['expected_account_scope']!=profiles.scope(config):
            _diag_response(handler,{'error':'Spotify profile changed; reconnect'},409);return
        candidate = payload.get('action') if isinstance(payload, dict) else None
        if candidate in ('play', 'pause', 'previous', 'next', 'toggle', 'select_source', 'play_playlist', 'play_media', 'resume_episode', 'dock', 'undock', 'shuffle', 'repeat', 'volume', 'takeover', 'release_dock', 'join', 'leave', 'group_join', 'group_leave', 'group_volume', 'group_level'):
            action = candidate
        DIAG.info('MUSIC_DIAG command_input id=%s action=%s tag_suffix=%r observe_only=%s retained=%s', trace, action, str(payload.get('uid'))[-4:] if action == 'dock' and isinstance(payload.get('uid'), str) else None, isinstance(payload,dict) and payload.get('observe_only') is True, isinstance(payload,dict) and payload.get('retained') is True)
        if action == 'dock':
            DIAG.info('MUSIC_DIAG nfc_sample_age id=%s ms=%s', trace, _diag_header(handler, 'X-CURNT-Diag-Nfc', r'[0-9]{1,10}'))
        if action == 'dock' and isinstance(payload,dict) and payload.get('uid') is not None and payload.get('retained') is not True:
            from curnt.services.nfc_tags import observe
            from curnt import web_setup as _ws
            observe(_ws.CONFIG_PATH.parent/'tufty_music.json', handler.headers.get('Authorization'), payload['uid'])
        if isinstance(payload,dict):
            payload.pop('_android_client',None)
            payload.pop('_presto_client',None)
            if config.get('hardware')=='presto' and handler.headers.get('X-CURNT-Presto')=='1':payload['_presto_client']=True
            if handler.headers.get('X-CURNT-Android')=='1':payload['_android_client']=True
            else:payload.pop('ordered_album',None)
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
        radio_request=isinstance(payload,dict) and (payload.get('category') in ('radio','football') or payload.get('audio_source')=='radio')
        provider_error=('Radio: HTTP '+str(exc.code)) if radio_request else ('Music Assistant: playback HTTP '+str(exc.code)) if config.get('provider')=='music_assistant' or (isinstance(payload,dict) and (payload.get('audio_source')=='music_assistant' or '://' in str(payload.get('value','')))) else str(exc)
        if exc.code==429 and config.get('provider')=='spotify_direct' and not radio_request:
            from curnt.services.spotify_direct import rate_limit_reply
            return _diag_response(handler, {**rate_limit_reply(exc),'outcome':'rejected'},429)
        _diag_response(handler, {'error':provider_error, 'outcome':'rejected' if rejected else 'unknown'},503)
    except (ValueError, TypeError, KeyError) as exc:
        DIAG.info('MUSIC_DIAG command_error id=%s type=%s elapsed_ms=%s', trace, type(exc).__name__, _diag_ms(started))
        LOG.warning('Tufty command %s rejected: %s', action, type(exc).__name__)
        data={'error':str(exc),'outcome':'rejected'}
        if str(exc)==raumfeld_live.SPOTIFY_ELSEWHERE:
            data['error_code']='spotify_playing_elsewhere'
            data['diagnostic']={'de':str(exc),'en':'Spotify is already playing in another room. Join or take over playback.'}
        elif 'Lautsprecher-Aktivierung unter Integrationen' in str(exc):
            data['error_code']='spotify_connect_grant_required'
            data['diagnostic']={'de':'Spotify: Lautsprecher-Aktivierung im Master unter Integrationen → Spotify-Konten freigeben.','en':'Spotify: authorize speaker activation in the Master under Integrations → Spotify accounts.'}
        elif isinstance(payload,dict) and 'selected_rooms' in payload:
            parts=str(exc).split(' / ',1)
            data['diagnostic']={'de':parts[0],'en':parts[-1]}
        elif action and action.startswith('group_'):
            data['diagnostic']={'de':str(exc),'en':'Group action rejected. Refresh speaker status.'}
        _diag_response(handler,data,400)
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
            if profiles.account(config)=='default':request_playback()
            else:request_playback(profiles.path_for(config).parent)
        except (OSError, RuntimeError):
            LOG.warning('Tufty: could not request state refresh after uncertain command')


def handle_playlists(handler, private):
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        if config.get('provider')=='alexa':return handler.send_json({'playlists':[]})
        if config.get('provider')=='music_assistant':
            from curnt.services import music_assistant as ma
            playlists=ma.items(ma.client(Path(SETTINGS).parent),'playlists')
        else:playlists = bridge(config, private).playlists() if config.get('provider') == 'spotify_direct' else playlist_items(browse_playlists(config, private))
        handler.send_json({'playlists':playlists})
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)


def handle_sources(handler, private):
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        from urllib.parse import parse_qs, urlsplit
        query=parse_qs(urlsplit(handler.path).query)
        if (query.get('category') in (['radio'],['football']) or radio_only(config)) and not (config.get('provider')=='music_assistant' and config.get('hardware') not in ('presto','android')):
            from curnt.services import raumfeld_radio,radio_browser
            p=Path(SETTINGS).parent;sid=(query.get('station') or [''])[0]
            targets=radio_rooms(config)
            if config.get('hardware') not in ('presto','android'):targets=raumfeld_radio.all_rooms(p)
            if query.get('category')==['football']:
                from curnt.services import ard_sounds
                targets=[r for r in targets if r in ard_sounds.targets(p)]
            elif sid.startswith(radio_browser.PREFIX):targets=[r for r in targets if r in radio_browser.targets(p)]
            elif sid:targets=[r for r in targets if raumfeld_radio.available(p,r)]
            if config.get('hardware') in ('presto','android') and targets and selected_room(config):targets=[selected_room(config)]
            return handler.send_json({'sources':targets})
        if config.get('provider')=='alexa':
            from curnt.services import alexa
            target=selected_room(config)
            return handler.send_json({'sources':[target] if any(p['id']==target and p['available'] for p in alexa.players(Path(SETTINGS).parent)) else []})
        if config.get('provider')=='music_assistant':
            from curnt.services import music_assistant as ma
            service=ma.client(Path(SETTINGS).parent)
            if config.get('hardware') in ('presto','android'):
                target=selected_room(config);player=ma.player_for_target(service,target)
                names=[target] if player and ma.independent(player) else []
            else:names=ma.sources(service)
            return handler.send_json({'sources':names})
        music = bridge(config, private)
        sources = music.sources() if config.get('provider') == 'spotify_direct' else music.state()['sources']
        handler.send_json({'sources':sources})
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)


def library_items(config, music, category, show=None):
    if config.get('provider')=='music_assistant' and config.get('hardware') not in ('presto','android') and category in ('radio','football'):raise ValueError('Media category disabled')
    if category=='football':
        from curnt.services import ard_sounds
        if show is not None:raise ValueError('Invalid football category')
        return ard_sounds.favorites(Path(SETTINGS).parent)
    if category=='radio':
        from curnt.services import raumfeld_radio,radio_browser
        p=Path(SETTINGS).parent
        if show is not None or not (raumfeld_radio.enabled(p) or radio_browser.enabled(p)):raise ValueError('Radio category unavailable')
        rows=radio_browser.favorites(p) if radio_browser.enabled(p) else []
        # TuneIn is a house-wide catalogue; playback target validation happens
        # on the explicit play request, not when reading favourites.
        if raumfeld_radio.enabled(p):
            try:rows+=raumfeld_radio.favorites(p)
            except (OSError,ValueError,RuntimeError):
                if not rows:raise
        return rows
    if config.get('provider')=='music_assistant':
        from curnt.services import music_assistant as ma
        if show is not None or category not in exposed_categories(config):raise ValueError('Media category disabled')
        rows=ma.items(ma.client(Path(SETTINGS).parent),category)
        return sorted(rows,key=lambda x:x['name'].casefold()) if config.get('media_sort',{}).get(category)=='alphabetical' else rows
    from curnt.services import tufty_library as lib
    if config.get('provider','home_assistant') == 'home_assistant':
        from curnt.services import tufty_ha_library as lib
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
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        category = (query.get('category') or [''])[0]
        show = (query.get('show') or [None])[0]
        if config.get('provider')=='alexa' and (category not in ('radio','football') or any(k in query for k in ('q','shared','parent'))):raise ValueError('Alexa catalogue unavailable')
        if category=='series_artist_preview':
            if handler.headers.get('X-CURNT-Android')!='1' or config.get('hardware')!='android' or config.get('provider')!='spotify_direct':raise ValueError('Spotify nicht verfügbar')
            from curnt.services import spotify_listening
            return handler.send_json(spotify_listening.artist_preview(config,private,(query.get('artist') or [''])[0],(query.get('ref') or [''])[0],__import__(__name__,fromlist=['selected_room'])))
        if category=='series_detail':
            if not ((handler.headers.get('X-CURNT-Android')=='1' and config.get('hardware')=='android') or (handler.headers.get('X-CURNT-Presto')=='1' and config.get('hardware')=='presto')) or config.get('provider')!='spotify_direct':raise ValueError('Spotify nicht verfügbar')
            from curnt.services import spotify_listening
            return handler.send_json(spotify_listening.detail(bridge(config,private),(query.get('series_id') or [''])[0]))
        if category=='radio_playlists':
            if not ((handler.headers.get('X-CURNT-Android')=='1' and config.get('hardware')=='android') or (handler.headers.get('X-CURNT-Presto')=='1' and config.get('hardware')=='presto')) or config.get('provider')!='spotify_direct':raise ValueError('Spotify nicht verfügbar')
            from curnt.services import spotify_radio_finds
            provider=bridge(config,private)
            return handler.send_json({'items':spotify_radio_finds.playlists(provider),'default':spotify_radio_finds.default(provider)})
        if 'shared' in query:
            import sys
            from curnt.services import android_search
            if handler.headers.get('X-CURNT-Android')!='1' or len(query['shared'])!=1:raise ValueError('Invalid Android share')
            return handler.send_json(android_search.shared_item(config,private,query['shared'][0],sys.modules[__name__]))
        if 'parent' in query:
            import sys
            from curnt.services import android_search
            if handler.headers.get('X-CURNT-Android')!='1':raise ValueError('Android client required')
            result=android_search.browse(config,private,category,query['parent'][0],(query.get('ref') or [''])[0],int((query.get('offset') or ['0'])[0]),sys.modules[__name__])
            if category=='albums' and config.get('hardware')=='android' and config.get('provider')=='spotify_direct':
                from curnt.services import spotify_bookmarks as bookmarks
                try:
                    music=bridge(config,private)
                    if bookmarks.find(music,query['parent'][0]):bookmarks.sync_best_effort(music)
                    result['bookmarks']=bookmarks.list_items(music)
                except (OSError,ValueError,RuntimeError):pass
            return handler.send_json(result)
        if category=='radio_find':
            if not ((handler.headers.get('X-CURNT-Android')=='1' and config.get('hardware')=='android') or (handler.headers.get('X-CURNT-Presto')=='1' and config.get('hardware')=='presto')) or config.get('provider')!='spotify_direct':raise ValueError('Spotify nicht verfügbar')
            from curnt.services import android_search
            import sys
            return handler.send_json(android_search.radio_search(config,private,(query.get('q') or [''])[0],sys.modules[__name__]))
        if 'q' in query:
            import sys
            from curnt.services import android_search
            if show is not None or len(query['q'])!=1:raise ValueError('Invalid search')
            if 'search_source' in query or category=='all':
                if handler.headers.get('X-CURNT-Android')!='1' or len(query.get('search_source',['all']))!=1:raise ValueError('Android client required')
                return handler.send_json(android_search.filtered_search(config,private,query['q'][0],category,sys.modules[__name__],query.get('search_source',['all'])[0]))
            return handler.send_json(android_search.search(config,private,query['q'][0],category,sys.modules[__name__]))
        import sys
        if handler.headers.get('X-CURNT-Android')=='1' and mixed_music.enabled(config,sys.modules[__name__]) and category in mixed_music.KINDS:
            if show is not None or category not in exposed_categories(config):raise ValueError('Media category disabled')
            from curnt.services import android_search
            key=android_search.scope(config,sys.modules[__name__])
            rows,partial=mixed_music.fetch_library(config,private,category,sys.modules[__name__])
            if key!=android_search.scope(config,sys.modules[__name__]):raise ValueError('Configuration changed')
            return handler.send_json({'items':[{k:v for k,v in r.items() if not k.startswith('_')} for r in rows],'search_mode':'library','partial':partial})
        rows = library_items(config, None if category in ('radio','football') or config.get('provider')=='music_assistant' else bridge(config, private), category, show)
        handler.send_json({'items':[{k:v for k,v in r.items() if not k.startswith('_')} for r in rows]})
    except HTTPError as exc:
        provider = 'Spotify' if config.get('provider') == 'spotify_direct' else 'Home Assistant'
        if exc.code==429 and provider=='Spotify':
            from curnt.services.spotify_direct import rate_limit_reply
            return handler.send_json(rate_limit_reply(exc),429)
        handler.send_json({'error':provider+': Zugriff verweigert, Berechtigungen prüfen' if exc.code == 403 else provider+' HTTP '+str(exc.code)}, 503)
    except (ValueError, RuntimeError, OSError) as exc:
        handler.send_json({'error':str(exc)}, 503)
