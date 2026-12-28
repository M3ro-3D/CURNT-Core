"""One master-side Spotify polling source for the existing CURNT state contract.

The web process reads a bounded, private runtime snapshot. It never polls the
Spotify API while rendering a page. Hardware/refresh scheduling stays unchanged.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import threading
import time
from urllib.error import HTTPError

from curnt.models import EntityState
from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_direct as direct
from curnt.services import spotify_developer as developer

LOG = logging.getLogger(__name__)
ACTIVE_INTERVAL = 10
COMMAND_FIRST_DELAY = 0.5
COMMAND_SECOND_DELAY = 2.0
WAKE_CHECK_INTERVAL = 0.25
RUNTIME_DIR = Path("/run/curnt-spotify")
IDLE_INTERVAL = 15
LONG_IDLE_INTERVAL = 60
IDLE_AFTER = 180
# Device list: authorization/start, new playback device, or explicit refresh.
DEVICE_INTERVAL = None


def request_devices(private_dir):
    path = Path(private_dir) / 'spotify_devices_request.json'
    atomic_write_json(path, {'requested_at': time.time()}, mode=0o600)


def device_request_stamp(private_dir):
    try:
        return (Path(private_dir) / 'spotify_devices_request.json').stat().st_mtime_ns
    except OSError:
        return None
CACHE_MAX_AGE = 90


def runtime_dir(private_dir=None):
    base = Path(private_dir or direct.TOKEN_PATH.parent)
    # Custom config paths also isolate test fixtures. Production never writes
    # playback samples onto the SD card.
    if base == direct.PRIVATE_DIR: return RUNTIME_DIR
    if base == direct.PRIVATE_DIR/'spotify-accounts'/'second': return RUNTIME_DIR/'second'
    return base


def cache_path(private_dir=None):
    return runtime_dir(private_dir) / 'spotify_direct_state.json'


def request_playback(private_dir=None):
    import secrets
    base = Path(private_dir or direct.TOKEN_PATH.parent)
    auth = direct.credentials(base / 'spotify_direct_tokens.json')
    if not auth.get('authorization_id'):
        raise RuntimeError('Spotify authorization required')
    marker = {'id': secrets.token_hex(12), 'authorization_id': auth['authorization_id']}
    atomic_write_json(runtime_dir(base) / 'playback_request.json', marker, mode=0o600)
    return marker['id']


def playback_request(private_dir, auth_id):
    import json
    try:
        marker = json.loads((runtime_dir(private_dir) / 'playback_request.json').read_text())
        return marker['id'] if marker.get('authorization_id') == auth_id else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def state_entity(payload):
    """Translate once into the established media-state contract (seconds, UTC)."""
    stamp = datetime.fromtimestamp(payload['position_updated_at'], timezone.utc).isoformat()
    return EntityState(direct.DIRECT_ENTITY_ID, payload['ha_state'], {
        'media_content_id': payload['track_id'],
        'media_title': payload['title'], 'media_artist': payload['artist'],
        'media_album_name': payload['album'], 'source': payload['source'],
        'source_list': list(payload['sources']), 'media_duration': payload['duration'],
        'media_position': payload['position'], 'media_position_updated_at': stamp,
        'entity_picture': payload['cover_reference'], 'spotify_content_url': payload['content_url'],
        'spotify_release_year': payload['release_year'],
        **{key:payload.get(key) for key in ('shuffle','repeat','volume','can_shuffle','can_repeat','can_volume','device_id','spotify_context_uri','spotify_album_uri','can_pause')},
        'friendly_name': 'Spotify Web API',
    }, last_changed=stamp, last_updated=stamp)


def state_fingerprint(state):
    a = state.attributes
    return (state.state, *(str(a.get(key)) for key in ('media_content_id', 'media_title', 'media_artist',
            'media_album_name', 'source', 'source_list', 'entity_picture', 'media_duration')))


def episode_candidate(payload):
    """Only a real, unfinished episode with a known position and room is resumable."""
    from curnt.services.tufty_library import uri_valid
    pos, duration = payload.get('position'), payload.get('duration')
    return (uri_valid(payload.get('track_id'), 'episode') and bool(payload.get('title'))
            and bool(payload.get('source')) and type(pos) in (int, float)
            and type(duration) in (int, float) and math.isfinite(pos)
            and math.isfinite(duration) and 0 <= pos < duration)


def read_snapshot(private_dir=None, *, now=None):
    """A stale or disconnected authorization must never provide fake playback."""
    import json
    base = Path(private_dir or direct.TOKEN_PATH.parent)
    auth = direct.credentials(base / 'spotify_direct_tokens.json')
    if not auth.get('client_id') or not auth.get('refresh_token'):
        return {'reason':'not_authorized', 'entity':None}
    try:
        raw = json.loads(cache_path(base).read_text(encoding='utf-8'))
        age = (time.time() if now is None else now) - float(raw['updated_at'])
        if age < 0 or raw['authorization_id'] != auth.get('authorization_id'):
            raise ValueError('stale snapshot')
        if age > CACHE_MAX_AGE and not (raw['reason'] in ('rate_limited', 'quota_exceeded') and age <= float(raw.get('retry_delay', 0))):
            raise ValueError('stale snapshot')
        entity = raw.get('entity')
        return {'reason':str(raw['reason']), 'entity':entity if isinstance(entity, dict) else None,
                'updated_at':float(raw['updated_at']), 'next_sample_in_seconds':max(0, float(raw.get('retry_delay', 0)) - age),
                'episode_resume':raw.get('episode_resume') if raw['reason'] == 'ok' else None}
    except (OSError, ValueError, KeyError, TypeError):
        return {'reason':'waiting', 'entity':None}


class SpotifyStateSource:
    def __init__(self, private_dir, *, provider_factory=direct.SpotifyDirect, inspection_path=developer.PATH):
        self.private_dir = Path(private_dir)
        self.token_path = self.private_dir / 'spotify_direct_tokens.json'
        self.provider_factory = provider_factory
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        self._listeners = []
        self._state = None
        self._authorization_id = None
        self._provider = None
        self._sources = []
        self._devices_loaded = False
        self._devices_at = 0
        self._daily_check_at = 0
        self._device_request = None
        self._last_source = None
        self._idle_since = None
        self._limit_streak = 0
        self._last_reason = None
        self._seen_request = None
        self._followup = False
        self._end_track = None
        self._end_polls = 0
        self._last_episode = None
        self._inspection = developer.Inspection(inspection_path)

    def add_listener(self, callback):
        self._listeners.append(callback)

    def get(self):
        with self._lock:
            return self._state

    def _publish(self, state, reason, auth_id, now, *, retry_delay=0, episode_resume=None):
        with self._lock:
            old = self._state
            # Keep last_changed stable when only progress/sample time changed.
            changed = old is None or state_fingerprint(old) != state_fingerprint(state)
            if not changed:
                state.last_changed = old.last_changed
            self._state = state
        if reason == 'not_authorized':
            try:
                cache_path(self.private_dir).unlink(missing_ok=True)
            except OSError:
                LOG.warning('Spotify runtime snapshot could not be removed')
        else:
            try:
                atomic_write_json(cache_path(self.private_dir), {
                    'authorization_id': auth_id, 'updated_at': now,
                    'reason': reason, 'entity': asdict(state), 'retry_delay': retry_delay,
                    'episode_resume':episode_resume,
                }, mode=0o600)
            except OSError:
                LOG.warning('Spotify runtime snapshot could not be saved')
        self._last_reason = reason
        if reason == 'ok' and self.private_dir == direct.PRIVATE_DIR and changed:
            reference = state.attributes.get('entity_picture')
            if reference and (old is None or old.attributes.get('entity_picture') != reference):
                try:
                    from curnt.services.tufty_cover import prefetch, configured_sizes
                    prefetch(reference, configured_sizes(self.private_dir / 'tufty_music.json'))
                except Exception:
                    LOG.debug('Cover prefetch unavailable',exc_info=True)
        if changed:
            for listener in tuple(self._listeners):
                try:
                    listener(old, state)
                except Exception:
                    LOG.exception('Spotify state event handler failed')

    def poll_once(self, *, now=None):
        now = time.time() if now is None else now
        auth = direct.credentials(self.token_path)
        auth_id = auth.get('authorization_id')
        client_id = auth.get('client_id')
        if not client_id or not auth.get('refresh_token') or not auth_id:
            self._inspection.clear()
            self._provider = None
            self._authorization_id = None
            self._last_episode = None
            self._publish(EntityState(direct.DIRECT_ENTITY_ID, 'unavailable'), 'not_authorized', None, now)
            return IDLE_INTERVAL
        if auth_id != self._authorization_id:
            self._inspection.clear()
            self._provider = self.provider_factory(client_id, self.token_path)
            if isinstance(self._provider, direct.SpotifyDirect):
                self._provider.request = self._inspection.wrap(self._provider.request)
            self._authorization_id = auth_id
            self._last_episode = None
            self._sources = []
            self._devices_loaded = False
            self._devices_at = 0
            self._daily_check_at = 0
            self._device_request = None
            self._last_source = None
            self._idle_since = None
            self._limit_streak = 0
            self._end_track = None
            self._end_polls = 0
        self._inspection.begin(now)
        wait = IDLE_INTERVAL
        episode_resume = None
        try:
            requested = device_request_stamp(self.private_dir)
            refreshed = not self._devices_loaded or requested != self._device_request
            if refreshed:
                self._sources = self._provider.sources()
                self._devices_loaded = True
                self._device_request = requested
                self._devices_at = time.time()
            elif time.monotonic() >= self._daily_check_at:
                self._daily_check_at = time.monotonic() + 60
                from curnt.services.spotify_connect import daily_sources
                daily = daily_sources(self.private_dir, auth_id, after=self._devices_at)
                if daily is not None:
                    self._devices_at, self._sources = daily
                    refreshed = True
            payload = self._provider.state(sources=self._sources)
            active_source = payload.get('source') or ''
            if active_source and self._last_source is not None and active_source != self._last_source and not refreshed:
                # Only a newly observed active device needs a fresh inventory.
                self._sources = self._provider.sources()
                self._devices_at = time.time()
            self._last_source = active_source
            payload['sources'] = sorted(set(self._sources) | ({active_source} if active_source else set()))
            # Disconnect or reauthorization may race a network response.
            if direct.credentials(self.token_path).get('authorization_id') != auth_id:
                return 0.1
            # Only a marked album is tracked; never create a new entry from a poll.
            if payload.get('bookmark_sample') and (self.private_dir/'spotify_bookmarks.json').exists():
                try:
                    from curnt.services.spotify_bookmarks import observe
                    from curnt.services.tufty_music_api import TuftySpotifyProvider
                    bookmark_provider=TuftySpotifyProvider(token_path=self.token_path)
                    if bookmark_provider.authorization_id==auth_id:observe(bookmark_provider,payload['bookmark_sample'])
                except (OSError,ValueError,RuntimeError):
                    LOG.warning('Spotify automatic bookmark not saved')
            listening_wait = None
            try:
                from curnt.services.spotify_listening import observe as observe_listening
                if isinstance(self._provider, direct.SpotifyDirect):
                    listening_wait = observe_listening(self._provider, payload)
            except (OSError,ValueError,RuntimeError):
                LOG.warning('Spotify listening job could not be processed')
            state = state_entity(payload)
            # Separate from the live media entity: never keep an idle E-Paper
            # screen playing. The runtime-only snapshot survives badge resets,
            # not master reboots. Another real item invalidates the candidate.
            if episode_candidate(payload):
                self._last_episode = asdict(state)
            elif not payload.get('context_missing'):
                self._last_episode = None
            if payload.get('context_missing') and self._last_episode:
                episode_resume = self._last_episode
            if payload['playing']:
                from curnt.services.tufty_library import record_playback
                try:
                    record_playback(self.private_dir, auth_id, payload)
                except OSError:
                    LOG.warning('Spotify library history could not be saved')
                self._idle_since = None
                wait = ACTIVE_INTERVAL
                track = payload.get('track_id')
                if track != self._end_track:
                    self._end_track, self._end_polls = track, 0
                pos, duration = payload.get('position'), payload.get('duration')
                if isinstance(pos,(int,float)) and isinstance(duration,(int,float)) and duration > 0:
                    remaining = duration - pos
                    if remaining > ACTIVE_INTERVAL:
                        self._end_polls = 0
                    elif track and self._end_polls == 0 and remaining + 0.6 < ACTIVE_INTERVAL:
                        wait = max(1.0, remaining + 0.6)
                        self._end_polls = 1
                    elif track and self._end_polls == 1 and remaining <= 2:
                        # Spotify Connect may report the previous track briefly
                        # after its expected end. One bounded confirmation only.
                        wait = 2.0
                        self._end_polls = 2
            else:
                if self._idle_since is None:
                    self._idle_since = now
                wait = LONG_IDLE_INTERVAL if now - self._idle_since >= IDLE_AFTER else IDLE_INTERVAL
            if listening_wait is not None:wait=min(wait,listening_wait)
            reason = 'ok'
            self._limit_streak = 0
        except HTTPError as exc:
            state = EntityState(direct.DIRECT_ENTITY_ID, 'unavailable')
            if exc.code == 429:
                reason = 'quota_exceeded' if getattr(exc, 'spotify_quota_exceeded', False) else 'rate_limited'
                self._limit_streak += 1
                # Honor Retry-After. Without it, deliberately conservative local
                # backoff, not a purported reset time supplied by Spotify.
                base = 3600 if reason == 'quota_exceeded' else 30
                fallback = min(86400, base * 2 ** min(self._limit_streak - 1, 12))
                try:
                    retry_after = float(exc.headers.get('Retry-After', 'nan'))
                    wait = max(IDLE_INTERVAL, retry_after) if math.isfinite(retry_after) and retry_after >= 0 else fallback
                except (ValueError, TypeError, AttributeError):
                    wait = fallback
            elif exc.code in {400, 401, 403}:
                reason = 'authorization_failed'
                wait = 60
            else:
                reason = 'connection_failed'
        except (OSError, ValueError, RuntimeError, KeyError, TypeError):
            state = EntityState(direct.DIRECT_ENTITY_ID, 'unavailable')
            reason = 'connection_failed'
        if direct.credentials(self.token_path).get('authorization_id') != auth_id:
            return 0.1
        if reason!='ok' and isinstance(self._provider,direct.SpotifyDirect):
            try:
                from curnt.services.spotify_listening import unavailable
                unavailable(self._provider,reason)
            except (OSError,ValueError,RuntimeError):LOG.warning('Spotify listening cancellation unavailable')
        if not self._stop.is_set():
            self._publish(state, reason, auth_id, now, retry_delay=wait, episode_resume=episode_resume)
            self._inspection.publish(auth_id, state, reason, wait)
        return wait

    def wait_for_poll(self, wait):
        """Only the one state-source thread calls the playback API. New commands
        coalesce and can interrupt normal sleep, never an error/backoff sleep.
        Two bounded samples allow for asynchronous Spotify Connect application.
        """
        if self._last_reason != 'ok':
            self._followup = False
            self._stop.wait(wait)
            self._seen_request = playback_request(self.private_dir, self._authorization_id)
            return
        deadline = time.monotonic() + wait
        if self._followup:
            deadline = min(deadline, time.monotonic() + COMMAND_SECOND_DELAY)
            self._followup = False
        while not self._stop.is_set():
            marker = playback_request(self.private_dir, self._authorization_id)
            if marker is not None and marker != self._seen_request:
                self._seen_request = marker
                # A newer command supersedes the pending second sample.
                deadline = min(deadline, time.monotonic() + COMMAND_FIRST_DELAY)
                self._followup = True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self._stop.wait(min(WAKE_CHECK_INTERVAL, remaining))

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._followup = False
        # Do not serve a previous process's state before its first live sample.
        try:
            cache_path(self.private_dir).unlink(missing_ok=True)
        except OSError:
            LOG.warning('Spotify runtime snapshot could not be removed')
        self._seen_request = playback_request(self.private_dir, direct.credentials(self.token_path).get('authorization_id'))
        def run():
            while not self._stop.is_set():
                try:
                    wait = self.poll_once()
                except Exception:
                    LOG.exception('Spotify source polling failed')
                    self._last_reason = 'connection_failed'
                    wait = IDLE_INTERVAL
                self.wait_for_poll(wait)
        self._thread = threading.Thread(target=run, name='spotify-state-source', daemon=True)
        self._thread.start()
        if self.private_dir == direct.PRIVATE_DIR:
            def secondary_listening():
                from curnt.services import spotify_listening, spotify_profiles
                secondary = self.private_dir / 'spotify-accounts' / 'second'
                while not self._stop.is_set():
                    if spotify_listening.active(secondary):
                        try:spotify_profiles.sample(secondary)
                        except (OSError, ValueError, RuntimeError):LOG.warning('Secondary Spotify listening state unavailable')
                    self._stop.wait(1)
            self._secondary_listening_thread = threading.Thread(target=secondary_listening,name='spotify-secondary-listening',daemon=True)
            self._secondary_listening_thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)


class MasterStateClient:
    """Combine HA and native state without pretending Spotify is HA connectivity."""
    def __init__(self, ha, spotify, prusa=None, radio=None):
        self._ha = ha
        self._spotify = spotify
        self._prusa = prusa
        self._radio = radio
        self._hue_ambient = None
        self._shared_artwork_cache = True

    def __getattr__(self, name):
        return getattr(self._ha, name)

    def _room_entities(self, states=None):
        from curnt.services.music_display_state import room_entities
        from curnt.services import raumfeld_multiroom as multiroom, raumfeld_radio as radio
        if states is None:
            media=getattr(self._ha,"media_snapshot",None)
            states=media() if callable(media) else self._ha.snapshot()
        states=dict(states)
        native=self.get(direct.DIRECT_ENTITY_ID)
        if native is not None:states[direct.DIRECT_ENTITY_ID]=native
        path=getattr(self._radio,'path',getattr(self._spotify,'private_dir',None))
        rooms=radio.all_rooms(path) if path is not None else []
        return room_entities(states,rooms,grouped=multiroom.enabled(path))

    def add_listener(self, callback):
        from curnt.services.music_display_state import combined
        previous={}
        lock=threading.Lock()
        def publish(old,new):
            callback(old,new)
            if new is None or not (new.entity_id==direct.DIRECT_ENTITY_ID or new.entity_id.startswith('media_player.')):return
            with lock:
                current=self._room_entities()
                before=dict(previous);previous.clear();previous.update(current)
            for eid in set(before)|set(current):
                left=before.get(eid);right=current.get(eid) or EntityState(eid,'unavailable')
                if left!=right:callback(left,right)
        self._ha.add_listener(publish)
        if self._radio:
            def spotify_event(old,new):
                radios=self._radio.get();publish(combined(old,radios),combined(new,radios))
            def radio_event(old,new):
                spotify=self._spotify.get();before=combined(spotify,old);after=combined(spotify,new)
                publish(before,after or EntityState(direct.DIRECT_ENTITY_ID,'unavailable'))
            self._spotify.add_listener(spotify_event);self._radio.add_listener(radio_event)
        else:self._spotify.add_listener(publish)
        if self._prusa: self._prusa.add_listener(callback)

    def start(self):
        self._ha.start()
        self._spotify.start()
        if self._radio:self._radio.start()
        if self._prusa: self._prusa.start()
        if self._hue_ambient: self._hue_ambient.start()

    def stop(self):
        if self._hue_ambient: self._hue_ambient.stop()
        if self._prusa: self._prusa.stop()
        if self._radio:self._radio.stop()
        self._spotify.stop()
        self._ha.stop()

    def snapshot(self, entity_ids=None):
        ids = None if entity_ids is None else set(entity_ids)
        states = self._ha.snapshot(ids)
        if ids is None or direct.DIRECT_ENTITY_ID in ids:
            state = self.get(direct.DIRECT_ENTITY_ID)
            if state is not None:
                states[direct.DIRECT_ENTITY_ID] = state
        if self._prusa: states.update(self._prusa.snapshot(ids))
        from curnt.services.music_display_state import PREFIX
        if ids is None or any(eid.startswith(PREFIX) for eid in ids):
            virtual=self._room_entities(states if ids is None else None)
            states.update({k:v for k,v in virtual.items() if ids is None or k in ids})
            if ids is not None:
                for eid in ids:
                    if eid.startswith(PREFIX):states.setdefault(eid,EntityState(eid,'unavailable'))
        return states

    def get(self, entity_id):
        from curnt.services.music_display_state import PREFIX
        if entity_id.startswith(PREFIX):return self._room_entities().get(entity_id,EntityState(entity_id,'unavailable'))
        if entity_id == direct.DIRECT_ENTITY_ID:
            state=self._spotify.get()
            if self._radio:
                from curnt.services.music_display_state import combined
                return combined(state,self._radio.get())
            return state
        if self._prusa and entity_id.startswith("curnt.prusalink_"):
            return self._prusa.get(entity_id)
        return self._ha.get(entity_id)
