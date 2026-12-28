"""Direct Spotify Web API provider for CURNT Music Remote.

Shared master-side Spotify Web API transport. User-owned developer app, PKCE,
private mode-0600 credentials, no client secret.
"""
from __future__ import annotations
import json
from urllib.error import HTTPError
import fcntl
from contextlib import contextmanager
import os
import time
import math
import threading
import hashlib
import urllib.parse
import urllib.request
from pathlib import Path

ACCOUNTS = 'https://accounts.spotify.com'
API = 'https://api.spotify.com/v1'
SCOPES = 'user-read-playback-state user-modify-playback-state user-read-currently-playing playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-library-read user-library-modify user-follow-read'
PRIVATE_DIR = Path(os.environ.get('CURNT_PRIVATE_CONFIG', '/opt/curnt/private/config.toml')).parent
TOKEN_PATH = PRIVATE_DIR / 'spotify_direct_tokens.json'
DIRECT_ENTITY_ID = 'curnt.spotify_direct'
LOOPBACK_REDIRECT = 'http://127.0.0.1:8765/system/spotify/callback'


@contextmanager
def token_lock(path):
    """Serialize refresh, reauthorization and disconnect across CURNT processes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path) + '.lock', os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def credentials(path=None):
    path = Path(TOKEN_PATH if path is None else path)
    try:
        doc = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def authorized_client_id(path=None):
    doc = credentials(path)
    return str(doc.get('client_id') or '') if doc.get('refresh_token') else ''


def disconnect(path=None):
    path = Path(TOKEN_PATH if path is None else path)
    with token_lock(path):
        path.unlink(missing_ok=True)


def save_authorization(tokens, path=None, *, previous_auth=None, preserve_bookmarks=False):
    import secrets
    path = Path(TOKEN_PATH if path is None else path)
    with token_lock(path):
        old = credentials(path)
        doc = dict(tokens, authorization_id=secrets.token_hex(16))
        if preserve_bookmarks and previous_auth and old.get('authorization_id') == previous_auth:
            doc['bookmark_owner_id'] = old.get('bookmark_owner_id') or previous_auth
        save_tokens(doc, path)


def quota_exceeded(body):
    error = body.get('error') if isinstance(body, dict) else None
    return isinstance(error, dict) and error.get('reason') == 'QUOTA_EXCEEDED'


# Shared, bounded transport cooldown: polling and interactive catalogue
# requests for the same Spotify bearer respect the same Retry-After.
_RATE_LOCK = threading.Lock()
_RATE_LIMITS = {}

def retry_after_seconds(exc):
    try:
        n = float(exc.headers.get('Retry-After'))
        return max(1, math.ceil(n)) if math.isfinite(n) and n >= 0 else None
    except (AttributeError, TypeError, ValueError):
        return None

def rate_limit_reply(exc):
    seconds = retry_after_seconds(exc)
    if seconds is None:
        return {'error':'Spotify HTTP 429: Anfragelimit erreicht. Spotify nennt keine Wartezeit. Bitte später erneut versuchen.'}
    minutes = math.ceil(seconds/60)
    duration = f'{minutes} min' if seconds >= 60 else f'{seconds} s'
    local = getattr(exc,'curnt_local_backoff',False)
    return {'error':f'Spotify HTTP 429: Anfragelimit erreicht. Bitte in {duration} erneut versuchen.' + (' (CURNT-Schutzpause)' if local else ' (Spotify-Vorgabe)'), 'retry_after':seconds}

def _cooldown_key(url, token):
    return hashlib.sha256(token.encode()).digest() if token and url.startswith(API+'/') else None

def _check_cooldown(url, key):
    if key is None:return
    with _RATE_LOCK:
        now = time.monotonic()
        for k,entry in list(_RATE_LIMITS.items()):
            if entry[0] <= now:_RATE_LIMITS.pop(k,None)
        entry = _RATE_LIMITS.get(key)
    if entry:
        from email.message import Message
        headers = Message();headers['Retry-After']=str(max(1,math.ceil(entry[0]-now)))
        exc = HTTPError(url,429,'Spotify rate limit',headers,None)
        exc.curnt_local_backoff=entry[1]
        exc.spotify_quota_exceeded=entry[2]
        raise exc

def _record_cooldown(key, exc):
    if key is None:return
    seconds = retry_after_seconds(exc)
    local = seconds is None
    quota = getattr(exc,'spotify_quota_exceeded',False)
    if seconds is None:seconds = 3600 if quota else 30
    if local:
        # Distinguish our fallback from a provider-supplied delay.
        from email.message import Message
        if exc.headers is None:exc.headers=Message()
        if 'Retry-After' in exc.headers:del exc.headers['Retry-After']
        exc.headers['Retry-After']=str(seconds)
        exc.curnt_local_backoff=True
    with _RATE_LOCK:
        deadline=time.monotonic()+seconds
        old=_RATE_LIMITS.get(key)
        if old is None or old[0]<deadline:_RATE_LIMITS[key]=(deadline,local,quota)

def _json_request(url, method='GET', token=None, data=None, form=False, *, observe=None):
    headers = {'Accept':'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            body = json.dumps(data).encode('utf-8')
            headers['Content-Type'] = 'application/json'
    key = _cooldown_key(url,token)
    _check_cooldown(url,key)
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    if url.startswith(API + '/'):
        from curnt.services.spotify_api_metrics import record
        record()
    try:
        response = urllib.request.urlopen(req, timeout=8)
    except HTTPError as exc:
        if exc.code == 429 and url.startswith(API + '/'):
            # Preserve the bounded error body for the caller/diagnostic observer.
            try:
                raw = exc.read(1048576) if exc.fp is not None else b''
                exc.spotify_error_body = raw
                exc.spotify_quota_exceeded = quota_exceeded(json.loads(raw)) if raw else False
            except (OSError, ValueError, TypeError):
                pass
            _record_cooldown(key,exc)
        raise
    with response as res:
        # A successful Player write is acknowledged by HTTP status, not by a
        # JSON document. Do not read/parse an irrelevant body after Spotify
        # has accepted the command (notably 204 for skip/play/pause).
        if (url.startswith(API + '/me/player') and method in ('POST', 'PUT')
                and 200 <= res.status < 300):
            if observe is not None:
                observe(res.status, False, None)
            return {}
        payload = res.read(1048576)
        try:
            result = json.loads(payload) if payload else {}
        except (ValueError, UnicodeError):
            if observe is not None:
                observe(res.status, bool(payload), None)
            raise
        if observe is not None:
            observe(res.status, bool(payload), result if payload else None)
        return result


def pkce_challenge(verifier):
    import base64
    import hashlib
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')


def authorization_url(client_id, redirect_uri, state, verifier):
    if not client_id or not redirect_uri or not state or not 43 <= len(verifier) <= 128:
        raise ValueError('Invalid Spotify OAuth settings')
    params = {'client_id':client_id,'response_type':'code','redirect_uri':redirect_uri,
              'scope':SCOPES,'state':state,'code_challenge_method':'S256',
              'code_challenge':pkce_challenge(verifier)}
    return ACCOUNTS + '/authorize?' + urllib.parse.urlencode(params)


def exchange_code(client_id, redirect_uri, code, verifier):
    return _json_request(ACCOUNTS+'/api/token','POST',data={
        'grant_type':'authorization_code','client_id':client_id,'code':code,
        'redirect_uri':redirect_uri,'code_verifier':verifier},form=True)


def save_tokens(tokens, path=TOKEN_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    import tempfile
    fd, name = tempfile.mkstemp(prefix='.spotify-',dir=str(path.parent))
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(tokens,f)
            f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)


class SpotifyDirect:
    def __init__(self, client_id=None, token_path=None, request=_json_request):
        self.token_path = Path(TOKEN_PATH if token_path is None else token_path)
        self.client_id = client_id or authorized_client_id(self.token_path)
        if not self.client_id: raise ValueError('Spotify authorization required')
        self.request = request
        self.authorization_id=credentials(self.token_path).get("authorization_id")

    def _token(self, rejected_token=None):
        with token_lock(self.token_path):
            tokens = credentials(self.token_path)
            if self.authorization_id!=tokens.get('authorization_id'):
                raise RuntimeError('Spotify authorization changed; reconnect')
            if not tokens.get('access_token'):
                raise RuntimeError('Spotify authorization required')
            if tokens.get('client_id') and tokens['client_id'] != self.client_id:
                raise RuntimeError('Spotify authorization changed; reconnect')
            expired = time.time() >= float(tokens.get('expires_at', 0)) - 60
            rejected = rejected_token is not None and tokens['access_token'] == rejected_token
            if expired or rejected:
                refresh = tokens.get('refresh_token')
                if not refresh:
                    raise RuntimeError('Spotify authorization required')
                result = self.request(ACCOUNTS+'/api/token', 'POST', data={
                    'grant_type':'refresh_token', 'refresh_token':refresh, 'client_id':self.client_id}, form=True)
                if not isinstance(result, dict) or not result.get('access_token') or int(result.get('expires_in', 0)) <= 0:
                    raise RuntimeError('Spotify returned invalid token response')
                tokens.update(result)
                tokens['refresh_token'] = result.get('refresh_token') or refresh
                tokens['expires_at'] = time.time() + int(result['expires_in'])
                tokens['client_id'] = self.client_id
                save_tokens(tokens, self.token_path)
            return tokens['access_token']

    def _api(self, path, method='GET', data=None):
        from urllib.error import HTTPError
        token = self._token()
        if method!='GET':
            from curnt.services.spotify_listening import playback_intent
            playback_intent(self.token_path,method,path)
        try:
            return self.request(API+path, method, token=token, data=data)
        except HTTPError as exc:
            if exc.code != 401:
                raise
        return self.request(API+path, method, token=self._token(rejected_token=token), data=data)

    def _devices(self):
        result = self._api('/me/player/devices')
        rows = (result or {}).get('devices') or []
        # Record independently observed IDs, never synthesize live availability
        # from history. A storage problem must not block normal playback.
        if isinstance(result, dict) and isinstance(result.get('devices'), list) and self.authorization_id:
            try:
                from curnt.services.spotify_connect import remember
                remember(self, rows)
            except (OSError, ValueError, TypeError, RuntimeError):
                import logging
                logging.getLogger(__name__).debug('Spotify Connect inventory not saved', exc_info=True)
        return rows

    def sources(self):
        return sorted({d['name'] for d in self._devices() if d.get('name') and not d.get('is_restricted')})

    def state(self, sources=None):
        # Explicit empty list is valid. Polling does not request the device list
        # with every playback update; interactive clients may ask for it.
        player = self._api('/me/player?additional_types=track,episode') or {}
        item = player.get('item') or {}
        album = item.get('album') or {}
        artists = item.get('artists') or []
        device = player.get('device') or {}
        playing = bool(player.get('is_playing') and item.get('name'))
        if sources is None:
            sources = self.sources()
        artist = ', '.join(a.get('name','') for a in artists)
        if not artist and item.get('show'):
            artist = item['show'].get('name', '')
        actions = player.get('actions') or {}
        disallowed = actions.get('disallows') or actions
        available = bool(device.get('id') and not device.get('is_restricted'))
        volume = device.get('volume_percent')
        shuffle = player.get('shuffle_state')
        repeat = player.get('repeat_state')
        return {'shuffle':shuffle if type(shuffle) is bool else None,
                'repeat':repeat if repeat in ('off','context','track') else None,
                'volume':volume if type(volume) is int and 0 <= volume <= 100 else None,
                'can_shuffle':available and type(shuffle) is bool and not disallowed.get('toggling_shuffle'),
                'can_repeat':available and repeat in ('off','context','track') and not (disallowed.get('toggling_repeat_context') or disallowed.get('toggling_repeat_track')),
                'can_volume':available and device.get('supports_volume') is True and type(volume) is int and 0 <= volume <= 100,
                'device_id':device.get('id'),
                'spotify_context_uri':(player.get('context') or {}).get('uri'), 'spotify_album_uri':album.get('uri'),
                'can_pause':available and not disallowed.get('pausing'),
                'title':item.get('name') or '', 'artist':artist,
                'album':album.get('name') or '', 'source':device.get('name') or '',
                'playing':playing, 'track_id':item.get('uri') or item.get('id') or '',
                'content_url':(item.get('external_urls') or {}).get('spotify', ''),
                'release_year':str(album.get('release_date') or '')[:4],
                'duration':(item.get('duration_ms') or 0)/1000 if item else None,
                'position':player['progress_ms']/1000 if isinstance(player.get('progress_ms'), (int,float)) else None,
                'position_updated_at':time.time(), 'sources':list(sources),
                'playlists':[], 'cover_reference':(album.get('images') or item.get('images') or [{}])[0].get('url',''),
                'ha_state':'playing' if playing else ('paused' if item else 'idle'),
                'context_missing':not item and not player.get('is_playing') and player.get('currently_playing_type') not in ('ad', 'unknown'),
                'supported_features':0,
                'bookmark_sample': {'album_uri':album.get('uri'), 'track_uri':item.get('uri'),
                                    'album':album.get('name'), 'chapter':item.get('name'),
                                    'context_uri':(player.get('context') or {}).get('uri'),
                                    'disc_number':item.get('disc_number'), 'track_number':item.get('track_number'),
                                    'position_ms':player.get('progress_ms'), 'duration_ms':item.get('duration_ms'),
                                    'playing':playing, 'sample_at':time.time()} if available and item and not item.get('is_local') else None,
                'library_uris': [(player.get('context') or {}).get('uri'), item.get('uri'),
                                 album.get('uri'), (item.get('show') or {}).get('uri')] +
                                [a.get('uri') for a in artists if isinstance(a,dict)]}

    def _device_id(self, name):
        # Only the native Raumfeld transaction may resolve a group from its verified topology.
        devices=[d for d in self._devices() if d.get('id') and not d.get('is_restricted')]
        matches = [d['id'] for d in devices if d.get('name') == name and name]
        if len(matches) != 1: raise ValueError('Spotify device missing or ambiguous')
        return matches[0]

    def command(self, action, value=None, *, device_id=None):
        paths = {'play':('/me/player/play','PUT'),'pause':('/me/player/pause','PUT'),
                 'next':('/me/player/next','POST'),'previous':('/me/player/previous','POST')}
        if action == 'select_source':
            self._api('/me/player','PUT',{'device_ids':[self._device_id(value)],'play':self.state()['playing']})
        elif action in ('shuffle','repeat','volume'):
            # Explicit setters, not toggles: never retry a write as a toggle.
            if action == 'shuffle' and type(value) is bool:
                query = {'state':str(value).lower()}
            elif action == 'repeat' and value in ('off','context','track'):
                query = {'state':value}
            elif action == 'volume' and type(value) is int and 0 <= value <= 100:
                query = {'volume_percent':value}
            else:
                raise ValueError('Invalid playback control value')
            if device_id:
                query['device_id'] = device_id
            self._api('/me/player/'+action+'?'+urllib.parse.urlencode(query),'PUT')
        elif action in paths:
            path,method=paths[action]
            if device_id:path+='?'+urllib.parse.urlencode({'device_id':device_id})
            self._api(path,method)
        else: raise ValueError('Unsupported Spotify command')
        return {'accepted':True,'confirmed':False}

    def playlist_pages(self):
        """Follow only the current-user playlist endpoint, with cycle detection."""
        path = '/me/playlists?limit=50'
        seen = set()
        while path:
            if path in seen:
                raise RuntimeError('Spotify playlist pagination loop')
            seen.add(path)
            page = self._api(path)
            if not isinstance(page, dict) or not isinstance(page.get('items'), list):
                raise RuntimeError('Invalid Spotify playlist response')
            yield page
            next_url = page.get('next')
            if next_url is None:
                return
            if not isinstance(next_url, str) or not next_url.startswith(API + '/me/playlists?'):
                raise RuntimeError('Invalid Spotify playlist pagination URL')
            path = next_url[len(API):]

    @staticmethod
    def playlist_items(page):
        return [{'id': item['uri'], 'name': item['name'], 'media_type': 'playlist'}
                for item in page.get('items', []) if isinstance(item, dict)
                and item.get('uri') and item.get('name')]

    def playlists(self):
        results = []
        for page in self.playlist_pages():
            results.extend(self.playlist_items(page))
            if len(results) >= 200:
                break
        return results[:200]

    def play_media(self, media_id, media_type):
        if media_type != 'playlist' or not isinstance(media_id,str) or not media_id.startswith('spotify:playlist:'):
            raise ValueError('Invalid Spotify playlist')
        self._api('/me/player/play','PUT',{'context_uri':media_id})
        return {'accepted':True,'confirmed':False}


def ordered_start(music,device_id,body):
    """Start an album only after target and dependent settings are confirmed."""
    from urllib.parse import urlencode
    from curnt.services import raumfeld_live
    # Spotify does not guarantee execution order across endpoints.
    # Activate a new target in paused state first, then confirm each
    # setting before sending the album/offset start.
    def sample():
        return raumfeld_live.playback_sample(music)
    current=sample()
    if current.get('device_id')!=device_id:
        music._api('/me/player','PUT',{'device_ids':[device_id],'play':False})
        def transferred():
            state=sample()
            return state if state.get('device_id')==device_id and not state.get('playing') else None
        current=raumfeld_live.wait_for(transferred,timeout=6,interval=1,stage='Spotify ordered album target')
    def set_and_confirm(action,value):
        last=sample()
        if last.get('device_id')!=device_id:raise ValueError('Spotify target changed')
        if last.get(action)!=value:
            if not last.get('can_'+action):raise ValueError('Spotify '+action+' state unavailable')
            music.command(action,value,device_id=device_id)
            def confirmed():
                state=sample()
                if state.get('device_id')!=device_id:raise ValueError('Spotify target changed')
                return state.get(action)==value
            raumfeld_live.wait_for(confirmed,timeout=6,interval=1,stage='Spotify '+action)
    set_and_confirm('shuffle',False)
    set_and_confirm('repeat','off')
    final=sample()
    if final.get('device_id')!=device_id or final.get('shuffle') is not False or final.get('repeat')!='off':raise ValueError('Ordered playback not confirmed')
    music._api('/me/player/play?'+urlencode({'device_id':device_id}),'PUT',body)
