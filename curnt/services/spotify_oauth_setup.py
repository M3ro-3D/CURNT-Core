"""Session-bound Spotify PKCE setup; no secrets in URLs or application config."""
from __future__ import annotations
import hmac
import json
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from curnt.services import spotify_direct

PENDING = {}  # session id -> pending one-use transaction; process-local by design
TTL = 600


def validate_settings(client_id, redirect_uri):
    client_id = str(client_id).strip()
    uri = urlsplit(str(redirect_uri).strip())
    if not client_id or len(client_id) > 256 or not client_id.isascii() or not client_id.replace('-', '').replace('_', '').isalnum():
        raise ValueError('Ungültige Spotify Client-ID')
    if uri.scheme not in {'https', 'http'} or not uri.hostname or uri.username or uri.password or uri.fragment or uri.query:
        raise ValueError('Ungültige Redirect-URI')
    if uri.scheme == 'http' and uri.hostname not in {'127.0.0.1', '::1'}:
        raise ValueError('HTTP-Redirect nur für Loopback zulässig; für Netzwerkzugriff HTTPS verwenden')
    if uri.path != '/system/spotify/callback':
        raise ValueError('Redirect-URI muss auf /system/spotify/callback enden')
    return client_id, redirect_uri.strip()


def begin(session_id, client_id, redirect_uri, now=None):
    client_id, redirect_uri = validate_settings(client_id, redirect_uri)
    if not session_id:
        raise PermissionError('Anmeldung erforderlich')
    now = time.time() if now is None else now
    for key, value in list(PENDING.items()):
        if now - value['created'] > TTL:
            PENDING.pop(key, None)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    PENDING[session_id] = dict(state=state, verifier=verifier, client_id=client_id,
                               redirect_uri=redirect_uri, created=now)
    return spotify_direct.authorization_url(client_id, redirect_uri, state, verifier)


def pending_settings(session_id, now=None):
    """Only public setup fields, scoped to the authenticated browser session."""
    now = time.time() if now is None else now
    p = PENDING.get(session_id)
    if not p or not 0 <= now - p['created'] <= TTL:
        return {}
    return {key:p[key] for key in ('client_id','redirect_uri')}


def complete(session_id, state, code, token_path=None, now=None, exchange=None):
    now = time.time() if now is None else now
    pending = PENDING.pop(session_id, None)  # consume before network call, including on error
    if not pending or now - pending['created'] > TTL or now < pending['created']:
        raise PermissionError('Spotify-Autorisierung abgelaufen oder nicht gestartet')
    if not isinstance(state, str) or not hmac.compare_digest(pending['state'], state):
        raise PermissionError('Ungültiger Spotify OAuth-State')
    if not isinstance(code, str) or not code or len(code) > 4096:
        raise ValueError('Spotify-Autorisierungscode fehlt')
    exchange = exchange or spotify_direct.exchange_code
    result = exchange(pending['client_id'], pending['redirect_uri'], code, pending['verifier'])
    if not isinstance(result, dict) or not result.get('access_token') or not result.get('refresh_token'):
        raise ValueError('Spotify lieferte keine vollständigen Zugangsdaten')
    try:
        lifetime = int(result.get('expires_in', 0))
    except (ValueError, TypeError):
        lifetime = 0
    if lifetime <= 0:
        raise ValueError('Ungültige Spotify-Tokenlaufzeit')
    spotify_direct.save_authorization({'client_id': pending['client_id'],
                                       'redirect_uri': pending['redirect_uri'],
                                       'access_token': result['access_token'],
                                       'refresh_token': result['refresh_token'],
                                       'expires_at': now + lifetime}, token_path)
    return pending['client_id']



def complete_from_redirect(session_id, callback_url, token_path=None, now=None, exchange=None):
    """Finish PKCE from a loopback redirect URL pasted into authenticated CURNT.

    The browser's loopback address belongs to the user's computer, not the Pi.
    Do not follow/fetch the supplied URL or put it in application logs.
    """
    if not isinstance(callback_url, str) or len(callback_url) > 8192:
        raise ValueError('Ungültige Rücksprungadresse')
    pending = PENDING.get(session_id)
    if not pending:
        raise PermissionError('Spotify-Autorisierung nicht gestartet oder abgelaufen')
    parsed = urlsplit(callback_url.strip())
    expected = urlsplit(pending['redirect_uri'])
    if (parsed.scheme, parsed.netloc, parsed.path, parsed.fragment) != (
        expected.scheme, expected.netloc, expected.path, expected.fragment
    ) or expected.scheme != 'http' or expected.hostname not in {'127.0.0.1', '::1'}:
        raise ValueError('Rücksprungadresse entspricht nicht der gestarteten Autorisierung')
    query = parse_qs(parsed.query, strict_parsing=True)
    if 'error' in query:
        PENDING.pop(session_id, None)
        raise PermissionError('Spotify-Autorisierung wurde abgelehnt')
    if len(query.get('state', [])) != 1 or len(query.get('code', [])) != 1:
        raise ValueError('Spotify-Code oder State fehlt beziehungsweise ist mehrfach vorhanden')
    return complete(session_id, query['state'][0], query['code'][0], token_path, now, exchange)

def status(client_id, token_path=None, request=None):
    path = Path(spotify_direct.TOKEN_PATH if token_path is None else token_path)
    if not path.is_file():
        return {'connected': False, 'reason': 'not_authorized'}
    try:
        provider = spotify_direct.SpotifyDirect(client_id, path, request=request or spotify_direct._json_request)
        response = provider._api('/me')
        return {'connected': bool(response and response.get('id')), 'reason': 'ok' if response and response.get('id') else 'invalid_response'}
    except Exception:
        return {'connected': False, 'reason': 'connection_failed'}
