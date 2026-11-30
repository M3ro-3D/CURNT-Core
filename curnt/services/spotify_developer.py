"""Temporary master-only Spotify inspection. No extra network requests or history.
Remove this module, the runtime hooks, web route/nav and RuntimeDirectory for release.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict
import json
import logging
from pathlib import Path
import time
from urllib.error import HTTPError

from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_direct as direct

PATH = Path('/run/curnt-spotify-debug/state.json')
ENDPOINTS = {direct.API + '/me/player': 'player', direct.API + '/me/player?additional_types=track,episode': 'player', direct.API + '/me/player/devices': 'devices'}
LOG = logging.getLogger(__name__)


def redact(value):
    """Only playback JSON; additionally redact credential-shaped keys defensively."""
    if isinstance(value, dict):
        return {key: ('[redacted]' if key.lower().replace('-', '_') in {
            'access_token', 'refresh_token', 'client_secret', 'client_id', 'authorization',
            'code_verifier', 'token', 'id_token', 'password', 'authorization_id', 'cookie',
        } else redact(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


class Inspection:
    def __init__(self, path=PATH, *, endpoint_for=None):
        self.path = Path(path)
        self.endpoint_for = endpoint_for or ENDPOINTS.get
        self.samples = {}
        self.last_start = {}
        self.attempts = defaultdict(int)
        self.cycle = None

    def clear(self):
        self.samples.clear()
        self.last_start.clear()
        self.attempts.clear()
        self.cycle = None
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def begin(self, now):
        self.cycle = now
        self.attempts.clear()

    def wrap(self, request):
        def observed(url, method='GET', **kwargs):
            endpoint = self.endpoint_for(url) if method == 'GET' else None
            if endpoint is None:
                # Includes OAuth token exchange/refresh: never observe it.
                return request(url, method, **kwargs)
            start = time.time()
            clock = time.monotonic()
            previous = self.last_start.get(endpoint)
            # Retry attempts belong to the same poll, not the normal interval.
            self.attempts[endpoint] += 1
            if self.attempts[endpoint] == 1:
                self.last_start[endpoint] = clock
            entry = {'requested_at': start, 'interval_seconds': (
                round(clock - previous, 3) if previous is not None and self.attempts[endpoint] == 1 else None),
                'http_status': None, 'body_present': None, 'json': None, 'error': None,
                'retry_after': None}
            def response(status, body_present, body):
                entry.update(http_status=status, body_present=body_present, json=redact(body))
            try:
                if request is direct._json_request:
                    return request(url, method, **kwargs, observe=response)
                result = request(url, method, **kwargs)
                response(None, None, result)  # mock/alternate transport: status unknown
                return result
            except HTTPError as exc:
                body = None
                present = None
                try:
                    raw = getattr(exc, 'spotify_error_body', None)
                    if raw is None:
                        raw = exc.read(1048576) if exc.fp is not None else b''
                    present = bool(raw)
                    body = json.loads(raw) if raw else None
                except (OSError, ValueError, TypeError):
                    pass
                response(exc.code, present, body)
                if exc.code == 429:
                    exc.spotify_quota_exceeded = direct.quota_exceeded(body) or getattr(exc, 'spotify_quota_exceeded', False)
                if exc.headers:
                    entry['retry_after'] = exc.headers.get('Retry-After')
                entry['error'] = 'HTTPError'
                raise
            except Exception as exc:
                entry['error'] = type(exc).__name__
                raise
            finally:
                entry['duration_ms'] = round((time.monotonic() - clock) * 1000, 1)
                if self.attempts[endpoint] == 1:
                    self.samples[endpoint] = {'cycle_at': self.cycle, 'attempts': [entry]}
                else:
                    self.samples[endpoint]['attempts'].append(entry)
        return observed

    def publish(self, auth_id, state, reason, delay):
        # systemd owns this private RAM directory; never fall back to flash.
        if not self.path.parent.is_dir():
            return
        try:
            now = time.time()
            atomic_write_json(self.path, {'authorization_id': auth_id, 'updated_at': now,
                'next_poll_at': now + delay, 'next_delay_seconds': delay,
                'reason': reason, 'entity': asdict(state), 'responses': self.samples}, mode=0o600)
        except (OSError, ValueError, TypeError):
            LOG.warning('Spotify developer snapshot unavailable')


def read(private_dir, path=PATH, *, now=None):
    from curnt.services.spotify_runtime import ACTIVE_INTERVAL, IDLE_INTERVAL, LONG_IDLE_INTERVAL, IDLE_AFTER, DEVICE_INTERVAL
    from curnt.services.spotify_api_metrics import counts
    result = {'intervals': {'playing': ACTIVE_INTERVAL, 'idle': IDLE_INTERVAL, 'long_idle': LONG_IDLE_INTERVAL, 'idle_after': IDLE_AFTER, 'devices': DEVICE_INTERVAL},
              'reason':'not_authorized', 'responses': {}, 'entity': None, 'request_counts': counts(now=now)}
    auth = direct.credentials(Path(private_dir) / 'spotify_direct_tokens.json')
    if not auth.get('client_id') or not auth.get('refresh_token') or not auth.get('authorization_id'):
        return result
    result['reason'] = 'waiting'
    try:
        snapshot = json.loads(Path(path).read_text(encoding='utf-8'))
        if snapshot.get('authorization_id') != auth['authorization_id']:
            return result
        now = time.time() if now is None else now
        age = now - float(snapshot['updated_at'])
        if age < 0:
            return result
        # Long Retry-After values are valid; surface age/overdue, not false "live" data.
        overdue = now > float(snapshot['next_poll_at']) + 30
        for key in ('updated_at','next_poll_at','next_delay_seconds','reason','entity','responses'):
            result[key] = snapshot[key]
        result.update(age_seconds=round(age, 1), overdue=overdue)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return result


# On-demand only; keep results in the browser, not on disk. Reuse the same
# provider/pagination and observation transport as the existing Spotify paths.
from threading import Lock
_PLAYLIST_LOCK = Lock()


def fetch_playlists(private_dir, *, provider_factory=direct.SpotifyDirect):
    if not _PLAYLIST_LOCK.acquire(blocking=False):
        return {'error': 'busy', 'complete': False, 'playlists': [], 'responses': []}, 409
    try:
        token_path = Path(private_dir) / 'spotify_direct_tokens.json'
        auth = direct.credentials(token_path)
        if not auth.get('authorization_id') or not auth.get('refresh_token') or not auth.get('client_id'):
            return {'error': 'not_authorized', 'complete': False, 'playlists': [], 'responses': []}, 409
        inspection = Inspection(endpoint_for=lambda url: url[len(direct.API):] if url.startswith(direct.API + '/me/playlists?') else None)
        inspection.begin(time.time())
        results = []
        total = None
        error = None
        try:
            provider = provider_factory(auth['client_id'], token_path)
            provider.request = inspection.wrap(provider.request)
            for page in provider.playlist_pages():
                total = page.get('total', total)
                results.extend(provider.playlist_items(page))
        except (ValueError, RuntimeError, OSError, TypeError, KeyError) as exc:
            error = ('quota_exceeded' if getattr(exc, 'spotify_quota_exceeded', False) else
                     'rate_limited' if getattr(exc, 'code', None) == 429 else 'request_failed')
        if direct.credentials(token_path).get('authorization_id') != auth['authorization_id']:
            return {'error': 'authorization_changed', 'complete': False, 'playlists': [], 'responses': []}, 409
        return {'error': error, 'complete': error is None, 'playlists': results, 'total': total,
                'responses': [{'endpoint': key, **value} for key, value in inspection.samples.items()],
                'fetched_at': time.time()}, 200
    finally:
        _PLAYLIST_LOCK.release()
