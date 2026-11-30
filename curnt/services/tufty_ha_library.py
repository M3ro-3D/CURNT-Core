"""Home Assistant Spotify entity media browser adapter. Only on-demand calls.
The entity-scoped browser (not the global HA media browser) selects the account.
"""
import hashlib
import json
import threading
import time
from collections import OrderedDict
from urllib.parse import urlparse
from curnt.services import tufty_library as lib

FOLDERS = {'playlists':'current_user_playlists','artists':'current_user_followed_artists',
           'albums':'current_user_saved_albums','tracks':'current_user_saved_tracks',
           'podcasts':'current_user_saved_shows'}
KINDS = {'playlists':'playlist','artists':'artist','albums':'album','tracks':'track','podcasts':'show','episodes':'episode'}
# Each HA server/credential/entity is a distinct provider/account boundary.
_cache = OrderedDict()
_history = OrderedDict()
_lock = threading.RLock()

def identity(music):
    return (music.ha.base_url, hashlib.sha256(music.ha.token.encode()).hexdigest(), music.entity_id)

def browse(music, media_id=None, media_type=None):
    import websocket
    parsed = urlparse(music.ha.base_url)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Invalid Home Assistant URL')
    url = ('wss' if parsed.scheme == 'https' else 'ws')+'://'+parsed.netloc+parsed.path.rstrip('/')+'/api/websocket'
    conn = None
    try:
        conn = websocket.create_connection(url, timeout=8, redirect_limit=0)
        if json.loads(conn.recv()).get('type') != 'auth_required':
            raise RuntimeError('Unexpected HA authentication handshake')
        conn.send(json.dumps({'type':'auth','access_token':music.ha.token}))
        if json.loads(conn.recv()).get('type') != 'auth_ok':
            raise RuntimeError('HA authentication failed')
        request = {'id':1,'type':'media_player/browse_media','entity_id':music.entity_id}
        if media_id is not None:
            request.update(media_content_id=media_id,media_content_type=media_type)
        conn.send(json.dumps(request))
        response = json.loads(conn.recv())
        if response.get('id') != 1 or not response.get('success') or not isinstance(response.get('result'),dict):
            raise RuntimeError('HA media browsing unavailable')
        return response['result']
    except websocket.WebSocketException as exc:
        raise RuntimeError('HA media browsing connection failed') from exc
    finally:
        if conn is not None:
            conn.close()

def children(tree):
    rows = tree.get('children')
    if not isinstance(rows,list):
        raise RuntimeError('Invalid HA media browser response')
    return [r for r in rows if isinstance(r,dict)]

def kind_of(value):
    return value.removeprefix('spotify://').removeprefix('spotify:') if isinstance(value,str) else ''

def fetch(music, category, show=None):
    kind = KINDS.get(category)
    if kind is None:
        raise ValueError('Unknown media category')
    if category == 'episodes':
        if not lib.uri_valid(show,'show'):
            raise ValueError('Invalid podcast')
        parent = next((row for row in items(music,'podcasts') if row['id']==show),None)
        if parent is None:
            raise ValueError('Podcast not advertised')
        tree = browse(music,show,parent['_ha_type'])
    else:
        if show is not None:
            raise ValueError('Unexpected podcast reference')
        folder = FOLDERS[category]
        root = browse(music)
        def matches(row):
            identifier = row.get('media_content_id')
            if not row.get('can_expand') or not isinstance(identifier,str) or kind_of(row.get('media_content_type'))!=identifier:
                return False
            # Official Spotify library uses a dedicated saved-tracks constant;
            # its unlocalized title is Liked songs, not Recently played/Top Tracks.
            return identifier==folder or (category=='tracks' and (identifier=='user_saved_tracks' or (row.get('title')=='Liked songs' and row.get('children_media_class')=='track')))
        node = next((r for r in children(root) if matches(r)),None)
        if node is None:
            raise RuntimeError('HA Spotify library category not available: '+category)
        tree = browse(music,node['media_content_id'],node['media_content_type'])
    result, seen = [], set()
    for row in children(tree):
        uri, title, typ = row.get('media_content_id'),row.get('title'),row.get('media_content_type')
        if not lib.uri_valid(uri,kind) or uri in seen or not isinstance(title,str) or not title or kind_of(typ)!=kind:
            continue
        if not row.get('can_expand' if kind=='show' else 'can_play'):
            continue
        seen.add(uri)
        result.append({'id':uri,'name':title,'media_type':kind,'_ha_type':typ})
    return result

def items(music,category,show=None):
    key = (*identity(music),category,show)
    with _lock:
        now = time.monotonic()
        for stale in list(_cache):
            if now-_cache[stale][0]>=lib.CACHE_SECONDS:
                del _cache[stale]
        if key not in _cache:
            _cache[key]=(time.monotonic(),fetch(music,category,show))
        _cache.move_to_end(key)
        while len(_cache)>128: _cache.popitem(last=False)
        return _cache[key][1]

def observe(music,state):
    # HA exposes an exact current track/episode URI, but not the context URI.
    # Do not attribute plays to albums/artists/playlists by guessing names.
    uri=state.get('track_id')
    if not state.get('playing') or not any(lib.uri_valid(uri,k) for k in ('track','episode')): return
    with _lock:
        key=identity(music)
        old=_history.get(key,[])
        if not old or old[0]!=uri:
            _history[key]=[uri]+[x for x in old if x!=uri][:lib.HISTORY_MAX-1]
        _history.move_to_end(key)
        while len(_history)>64: _history.popitem(last=False)

def sorted_items(music,rows,mode):
    if mode=='alphabetical': return sorted(rows,key=lambda r:r['name'].casefold())
    if mode=='recent':
        with _lock:
            ranks={x:i for i,x in enumerate(_history.get(identity(music),[]))}
        return sorted(rows,key=lambda r:ranks.get(r['id'],lib.HISTORY_MAX))
    return list(rows)
