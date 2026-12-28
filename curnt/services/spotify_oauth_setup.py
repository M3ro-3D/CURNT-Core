"""Session-bound Spotify PKCE setup; no secrets in URLs or application config."""
from __future__ import annotations
import hmac
import json
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, urlencode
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


def begin(session_id, client_id, redirect_uri, now=None, account="default", *, connect_auth=None):
    from curnt.services.spotify_profiles import slot
    account=slot(account)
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
                               redirect_uri=redirect_uri, created=now, account=account)
    if connect_auth:
        PENDING[session_id]['connect_auth'] = connect_auth
        return spotify_direct.ACCOUNTS + '/authorize?' + urlencode({
            'client_id':client_id, 'response_type':'code', 'redirect_uri':redirect_uri,
            'scope':'streaming', 'state':state, 'code_challenge_method':'S256',
            'code_challenge':spotify_direct.pkce_challenge(verifier), 'show_dialog':'true'})
    return spotify_direct.authorization_url(client_id, redirect_uri, state, verifier) + ("&show_dialog=true" if account=="second" else "")


def pending_settings(session_id, now=None):
    """Only public setup fields, scoped to the authenticated browser session."""
    now = time.time() if now is None else now
    p = PENDING.get(session_id)
    if not p or not 0 <= now - p['created'] <= TTL:
        return {}
    return {**{key:p[key] for key in ('client_id','redirect_uri')}, **({'account':'second'} if p.get('account')=='second' else {})}


def identity(response):
    if not isinstance(response,dict):return {}
    result={k:str(response[k])[:256] for k in ('account_id','id','display_name') if isinstance(response.get(k),str) and response[k].strip()}
    return result if result.get('account_id') or result.get('id') else {}


def same_identity(a,b):
    # Compare like identifiers only. No display-name matching.
    for key in ('account_id','id'):
        if a.get(key) and b.get(key):return a[key]==b[key]
    return None


def verified_identity(path, request=None):
    """Reuse a recorded, authenticated identity, or verify a legacy grant."""
    current=spotify_direct.credentials(path)
    cached=identity(current.get('spotify_identity'))
    if cached:return cached
    if not current.get('refresh_token'):return {}
    return identity(spotify_direct.SpotifyDirect(token_path=path,request=request or spotify_direct._json_request)._api('/me'))


def complete(session_id, state, code, token_path=None, now=None, exchange=None, request=None):
    now = time.time() if now is None else now
    pending = PENDING.pop(session_id, None)
    if not pending or now - pending['created'] > TTL or now < pending['created']:
        raise PermissionError('Spotify-Autorisierung abgelaufen oder nicht gestartet')
    if not isinstance(state, str) or not hmac.compare_digest(pending['state'], state):
        raise PermissionError('Ungültiger Spotify OAuth-State')
    if not isinstance(code, str) or not code or len(code) > 4096:
        raise ValueError('Spotify-Autorisierungscode fehlt')
    from curnt.services.spotify_profiles import token_path as profile_path
    account=pending.get('account','default')
    canonical=token_path is None
    token_path=Path(profile_path(account) if canonical else token_path)
    root=Path(spotify_direct.PRIVATE_DIR) if canonical else token_path.parent
    counterpart=profile_path('second' if account=='default' else 'default',root) if canonical else None
    request=request or spotify_direct._json_request
    exchange=exchange or spotify_direct.exchange_code
    # Serialize account grants across sessions/processes. The lock is distinct
    # from token refresh locks, so comparison and installation are one action.
    with spotify_direct.token_lock(root/'spotify-account-registration'):
        previous=spotify_direct.credentials(token_path)
        previous_auth=previous.get('authorization_id')
        if pending.get('connect_auth'):
            if previous_auth != pending['connect_auth'] or previous.get('client_id') != pending['client_id']:
                raise ValueError('Spotify-Konto wurde inzwischen geändert')
            from curnt.services.spotify_connect_grant import authorize
            try:
                result=exchange(pending['client_id'],pending['redirect_uri'],code,pending['verifier'])
            except Exception:
                raise ValueError('Spotify Connect: Streaming-Anmeldung fehlgeschlagen') from None
            authorize(token_path, pending['connect_auth'], pending['client_id'], result, request)
            return pending['client_id']
        old_user={}
        if previous.get('refresh_token'):
            try:old_user=verified_identity(token_path,request)
            except Exception:raise ValueError('Das bisherige Spotify-Konto konnte nicht geprüft werden. Verbindung prüfen oder das Konto bewusst trennen.') from None
        other_user={}
        if counterpart and spotify_direct.authorized_client_id(counterpart):
            try:other_user=verified_identity(counterpart,request)
            except Exception:raise ValueError('Das andere Spotify-Konto konnte nicht geprüft werden. Bitte zuerst dessen Verbindung prüfen.') from None
            if not other_user:raise ValueError('Das andere Spotify-Konto konnte nicht eindeutig erkannt werden.')
        result=exchange(pending['client_id'],pending['redirect_uri'],code,pending['verifier'])
        if not isinstance(result,dict) or not result.get('access_token') or not result.get('refresh_token'):
            raise ValueError('Spotify lieferte keine vollständigen Zugangsdaten')
        try:lifetime=int(result.get('expires_in',0))
        except (ValueError,TypeError):lifetime=0
        if lifetime<=0:raise ValueError('Ungültige Spotify-Tokenlaufzeit')
        try:new_user=identity(request(spotify_direct.API+'/me',token=result['access_token']))
        except Exception:raise ValueError('Spotify-Konto konnte nach der Anmeldung nicht geprüft werden.') from None
        if not new_user:raise ValueError('Spotify-Konto konnte nicht eindeutig erkannt werden.')
        if other_user and same_identity(other_user,new_user) is not False:
            raise ValueError('Dieses Spotify-Konto ist bereits verbunden oder nicht eindeutig unterscheidbar. Bei Spotify das andere Konto auswählen und erneut anmelden.')
        same_user=same_identity(old_user,new_user) is True
        if previous.get('refresh_token') and not same_user:
            raise ValueError('Es wurde ein anderes Konto ausgewählt. Das bisherige Konto bleibt unverändert. Für einen bewussten Wechsel zuerst trennen.')
        spotify_direct.save_authorization({'client_id':pending['client_id'],'redirect_uri':pending['redirect_uri'],
            'access_token':result['access_token'],'refresh_token':result['refresh_token'],'expires_at':now+lifetime,
            'scope':result.get('scope',''),'spotify_identity':new_user},token_path,previous_auth=previous_auth,preserve_bookmarks=same_user)
        from curnt.services.spotify_connect_grant import disable
        disable(token_path)
    return pending['client_id']


def complete_from_redirect(session_id, callback_url, token_path=None, now=None, exchange=None, request=None, expected_account=None):
    """Finish PKCE from a loopback redirect URL pasted into authenticated CURNT.

    The browser's loopback address belongs to the user's computer, not the Pi.
    Do not follow/fetch the supplied URL or put it in application logs.
    """
    if not isinstance(callback_url, str) or len(callback_url) > 8192:
        raise ValueError('Ungültige Rücksprungadresse')
    pending = PENDING.get(session_id)
    if not pending:
        raise PermissionError('Spotify-Autorisierung nicht gestartet oder abgelaufen')
    if expected_account is not None and pending.get('account','default') != expected_account:
        raise PermissionError('Anmeldung gehört zu einem anderen Spotify-Konto')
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
    return complete(session_id, query['state'][0], query['code'][0], token_path, now, exchange, request)

def status(client_id, token_path=None, request=None):
    path=Path(spotify_direct.TOKEN_PATH if token_path is None else token_path)
    if not path.is_file():return {'connected':False,'reason':'not_authorized'}
    try:
        provider=spotify_direct.SpotifyDirect(client_id,path,request=request or spotify_direct._json_request)
        response=identity(provider._api('/me'))
        if not response:return {'connected':False,'reason':'invalid_response'}
        with spotify_direct.token_lock(path):
            current=spotify_direct.credentials(path)
            if provider.authorization_id!=current.get('authorization_id'):return {'connected':False,'reason':'authorization_changed'}
            old=identity(current.get('spotify_identity'))
            if old and same_identity(old,response) is not True:return {'connected':False,'reason':'identity_changed'}
            current['spotify_identity']=response
            spotify_direct.save_tokens(current,path)
        return {'connected':True,'reason':'ok'}
    except Exception:return {'connected':False,'reason':'connection_failed'}
