"""Separate, explicitly authorized local Connect streaming grant per account.

Only a streaming-only short-lived access token may leave this module for the
verified LAN speaker. Its refresh credential stays on the Master (0600).
Never reuse the Web API grant or automatically create a streaming grant.
"""
from pathlib import Path
import time
from curnt.services import spotify_direct as direct

FILENAME = 'spotify_connect_streaming.json'
SCOPE = 'streaming'


def path_for(token_path):
    return Path(token_path).with_name(FILENAME)


def _valid_grant(primary, grant):
    from curnt.services.spotify_oauth_setup import identity, same_identity
    return bool(primary.get('refresh_token') and primary.get('authorization_id')
                and primary.get('authorization_id') == grant.get('authorization_id')
                and primary.get('client_id') == grant.get('client_id')
                and grant.get('scope') == SCOPE and isinstance(grant.get('refresh_token'),str)
                and grant.get('refresh_token') and grant['refresh_token']!=primary.get('refresh_token')
                and identity(grant.get('spotify_identity')).get('id')
                and same_identity(identity(primary.get('spotify_identity')),
                                  identity(grant.get('spotify_identity'))) is True)


def enabled(token_path):
    return _valid_grant(direct.credentials(token_path), direct.credentials(path_for(token_path)))


def disable(token_path):
    path = path_for(token_path)
    with direct.token_lock(path):
        path.unlink(missing_ok=True)


def _access(result, *, initial=False):
    if not isinstance(result, dict):
        raise ValueError('Spotify Connect: ungültige Token-Antwort')
    scope = result.get('scope', None if initial else SCOPE)
    lifetime = result.get('expires_in')
    token = result.get('access_token')
    if (not isinstance(scope, str) or set(scope.split()) != {SCOPE}
            or type(lifetime) is not int or not 15 < lifetime <= 3600
            or not isinstance(token, str) or not token
            or not isinstance(result.get('token_type', 'Bearer'), str)
            or result.get('token_type', 'Bearer').casefold() != 'bearer'):
        raise ValueError('Spotify Connect: kein gültiger reiner Streaming-Token')
    return token, time.monotonic() + lifetime


def authorize(token_path, expected_auth, client_id, result, request):
    """Call under the account-registration lock; no change to the main grant."""
    from curnt.services.spotify_oauth_setup import identity, same_identity
    primary = direct.credentials(token_path)
    if (not expected_auth or primary.get('authorization_id') != expected_auth
            or primary.get('client_id') != client_id or not primary.get('refresh_token')):
        raise ValueError('Spotify Connect: Konto wurde inzwischen geändert')
    token, _ = _access(result, initial=True)
    refresh = result.get('refresh_token')
    if not isinstance(refresh, str) or not refresh or refresh==primary.get('refresh_token') or token==primary.get('access_token'):
        raise ValueError('Spotify Connect: keine dauerhafte Streaming-Freigabe erhalten')
    try:
        user = identity(request(direct.API + '/me', token=token))
    except Exception:
        raise ValueError('Spotify Connect: Streaming-Konto konnte nicht geprüft werden') from None
    if not user.get('id') or same_identity(identity(primary.get('spotify_identity')), user) is not True:
        raise ValueError('Spotify Connect: anderes Spotify-Konto ausgewählt')
    grant = {'authorization_id': expected_auth, 'client_id': client_id, 'scope': SCOPE,
             'spotify_identity': user, 'refresh_token': refresh}
    path = path_for(token_path)
    with direct.token_lock(path):
        direct.save_tokens(grant, path)


def streaming_access(music):
    """Refresh only on demand; validate exact scope and canonical user.
    No access token is persisted. Caller holds the registration lock.
    """
    from curnt.services.spotify_oauth_setup import identity, same_identity
    token_path = Path(music.token_path)
    path = path_for(token_path)
    with direct.token_lock(path):
        primary, grant = direct.credentials(token_path), direct.credentials(path)
        if not _valid_grant(primary, grant) or primary.get('authorization_id') != music.authorization_id:
            raise ValueError('Spotify Connect: Lautsprecher-Aktivierung unter Integrationen → Spotify-Konten freigeben')
        try:
            result = direct._json_request(direct.ACCOUNTS + '/api/token', 'POST',
                data={'grant_type':'refresh_token', 'refresh_token':grant['refresh_token'],
                      'client_id':grant['client_id']}, form=True)
            token, deadline = _access(result)
            if token==primary.get('access_token'):
                raise ValueError('Spotify Connect: Streaming-Token nicht separat')
            user = identity(direct._json_request(direct.API + '/me', token=token))
        except Exception as exc:
            # No raw response/body, URL or traceback containing credentials.
            if getattr(exc, 'code', None) == 429:
                raise ValueError(direct.rate_limit_reply(exc)['error']) from None
            raise ValueError('Spotify Connect: Streaming-Freigabe prüfen oder erneut erteilen') from None
        if not user.get('id') or same_identity(identity(grant['spotify_identity']), user) is not True:
            raise ValueError('Spotify Connect: Streaming-Konto nicht bestätigt')
        new_refresh = result.get('refresh_token')
        if new_refresh is not None:
            if not isinstance(new_refresh, str) or not new_refresh or new_refresh==primary.get('refresh_token'):
                raise ValueError('Spotify Connect: ungültige Streaming-Freigabe')
            if new_refresh != grant['refresh_token']:
                direct.save_tokens(dict(grant, refresh_token=new_refresh), path)
        return token, user['id'], deadline
