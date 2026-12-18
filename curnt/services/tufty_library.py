"""On-demand Spotify library for Badgeware. No polling or persistent media cache."""
import re
import json
from datetime import date
import threading
import time
from curnt.services import spotify_direct as direct

CATEGORIES = ('playlists', 'podcasts', 'artists', 'albums', 'tracks')
SORT_MODES = ('spotify', 'alphabetical', 'recent')
PODCAST_MODES = ('episodes', 'latest')
HISTORY_MAX = 5000
SPEC = {
    'playlists': ('/me/playlists', None, None, 'playlist'),
    'podcasts': ('/me/shows', None, 'show', 'show'),
    'artists': ('/me/following', 'artists', None, 'artist'),
    'albums': ('/me/albums', None, 'album', 'album'),
    'tracks': ('/me/tracks', None, 'track', 'track'),
}
CACHE_SECONDS = 300
EMPTY_SECONDS = 10
STALE_SECONDS = 900
_retry = {}
_cache = {}
_lock = threading.RLock()


def uri_valid(uri, kind):
    return isinstance(uri, str) and re.fullmatch(r'spotify:' + kind + r':[A-Za-z0-9]+', uri) is not None


def playback_body(uri, kind):
    if kind not in ('playlist', 'artist', 'album', 'track', 'episode') or not uri_valid(uri, kind):
        raise ValueError('Invalid Spotify media URI')
    # Episode playback is experimental: Spotify documents only track URIs,
    # so any rejection is passed through, never replaced by another command.
    return {'uris': [uri]} if kind in ('track', 'episode') else {'context_uri': uri}


def fetch(provider, category, show=None):
    if category == 'episodes':
        if not uri_valid(show, 'show'):
            raise ValueError('Invalid podcast')
        endpoint, wrapper, item_key, kind = '/shows/' + show.split(':')[-1] + '/episodes', None, None, 'episode'
    else:
        if category not in SPEC or show is not None:
            raise ValueError('Unknown media category')
        endpoint, wrapper, item_key, kind = SPEC[category]
    path = endpoint + '?limit=50' + ('&type=artist' if category == 'artists' else '')
    seen, ids, result = set(), set(), []
    # Keep only the bounded newest saved-track pages for bookmark reconciliation.
    # The existing library request remains the sole source of this data.
    saved_pages=[] if category=='tracks' and getattr(provider,'authorization_id',None) else None
    while path:
        if path in seen:
            raise RuntimeError('Spotify library pagination loop')
        seen.add(path)
        page = provider._api(path)
        if wrapper and isinstance(page, dict):
            page = page.get(wrapper)
        if not isinstance(page, dict) or not isinstance(page.get('items'), list):
            raise RuntimeError('Invalid Spotify library response')
        if saved_pages is not None and len(saved_pages)<10:saved_pages.append(page)
        for raw in page['items']:
            item = raw.get(item_key) if item_key and isinstance(raw, dict) else raw
            if not isinstance(item, dict):
                continue
            uri, name = item.get('uri'), item.get('name')
            if not uri_valid(uri, kind) or not isinstance(name, str) or not name or uri in ids:
                continue
            ids.add(uri)
            row = {'id': uri, 'name': name, 'media_type': kind}
            if kind == 'episode':
                for field in ('release_date', 'release_date_precision', 'is_playable'):
                    if field in item:
                        row[field] = item[field]
                if item.get('restrictions'):
                    row['is_playable'] = False
            result.append(row)
        next_url = page.get('next')
        if next_url is None:
            break
        if not isinstance(next_url, str) or not next_url.startswith(direct.API + endpoint + '?'):
            raise RuntimeError('Invalid Spotify library pagination URL')
        path = next_url[len(direct.API):]
    if saved_pages:
        from curnt.services import spotify_bookmarks
        spotify_bookmarks.sync_best_effort(provider,saved_pages=saved_pages)
    return result


def items(provider, category, show=None):
    # A different authorization must never inherit another account's lists.
    auth_id = direct.credentials(provider.token_path).get('authorization_id')
    if not auth_id:
        raise ValueError('Spotify authorization required')
    key = (str(provider.token_path), auth_id, category, show)
    with _lock:
        now = time.monotonic()
        for stale in list(_cache):
            if now - _cache[stale][0] >= STALE_SECONDS or (stale[0] == key[0] and stale[1] != auth_id):
                del _cache[stale]; _retry.pop(stale, None)
        cached = _cache.get(key)
        due = cached is None or now-cached[0] >= (CACHE_SECONDS if cached[1] else EMPTY_SECONDS)
        if due and (cached is None or now >= _retry.get(key, (0,False))[0]):
            try:
                rows = fetch(provider, category, show)
            except (OSError, RuntimeError, ValueError):
                if cached is None: raise
                _retry[key] = (time.monotonic()+EMPTY_SECONDS,False)
            else:
                if direct.credentials(provider.token_path).get('authorization_id') != auth_id:
                    raise RuntimeError('Spotify authorization changed; reconnect')
                # One unexpected empty response does not erase a populated list.
                if not rows and cached and cached[1] and not _retry.get(key,(0,False))[1]:
                    _retry[key] = (time.monotonic()+EMPTY_SECONDS,True)
                else:
                    _cache[key] = (time.monotonic(), rows); _retry.pop(key,None)
        if direct.credentials(provider.token_path).get('authorization_id') != auth_id:
            raise RuntimeError('Spotify authorization changed; reconnect')
        rows = _cache[key][1]
        if category == 'playlists':
            from curnt.services.spotify_extra_playlists import merge
            return merge(rows, provider.token_path)
        return rows


# The existing playback poll is the only source of history. Account-scoped,
# bounded RAM data; no additional Spotify calls or persistent SD writes.
def history_path(private_dir):
    from curnt.services.spotify_runtime import runtime_dir
    return runtime_dir(private_dir) / 'spotify_library_recent.json'


def recent_ids(private_dir, auth_id):
    if not auth_id:
        return []
    try:
        data = json.loads(history_path(private_dir).read_text())
        values = data.get('ids')
        if data.get('authorization_id') == auth_id and isinstance(values, list):
            return [x for x in values[:HISTORY_MAX] if isinstance(x, str)]
    except (OSError, ValueError, AttributeError):
        pass
    return []


def record_playback(private_dir, auth_id, payload):
    if not auth_id or not payload.get('playing'):
        return
    from curnt.atomic_io import atomic_write_json
    incoming = payload.get('library_uris', [])
    if not isinstance(incoming, list):
        return
    new = list(dict.fromkeys(x for x in incoming if any(uri_valid(x, k) for k in ('playlist','show','artist','album','track','episode'))))
    if not new:
        return
    old = recent_ids(private_dir, auth_id)
    seen = set(new)
    merged = (new + [x for x in old if x not in seen])[:HISTORY_MAX]
    if merged != old:
        atomic_write_json(history_path(private_dir), {'authorization_id':auth_id,'ids':merged}, mode=0o600)


def sorted_items(provider, rows, mode):
    if mode == 'alphabetical':
        return sorted(rows, key=lambda row: row['name'].casefold())
    if mode == 'recent':
        auth_id = direct.credentials(provider.token_path).get('authorization_id')
        ranks = {uri:i for i,uri in enumerate(recent_ids(provider.token_path.parent, auth_id))}
        return sorted(rows, key=lambda row: ranks.get(row['id'], HISTORY_MAX))
    return list(rows)


def latest_episode(rows):
    # Spotify documents release_date, but not the ordering of episode pages.
    # Never assume the first row is latest. Exclude explicitly unavailable items.
    candidates = []
    for row in rows:
        if row.get('is_playable') is False:
            continue
        value = row.get('release_date')
        if not isinstance(value,str) or not re.fullmatch(r'\d{4}(?:-\d{2}(?:-\d{2})?)?',value):
            raise ValueError('Podcast episode release date missing')
        try:
            key = date.fromisoformat(value + ('-01-01' if len(value)==4 else '-01' if len(value)==7 else ''))
        except ValueError:
            raise ValueError('Invalid podcast episode release date')
        candidates.append((key,row))
    if not candidates:
        raise ValueError('No playable podcast episode available')
    # Dates of reduced precision do not establish an exact order; reject
    # ambiguous top candidates rather than asserting an invented release date.
    newest = max(candidates,key=lambda pair:pair[0])
    def end_of_period(row, key):
        import calendar
        value = row['release_date']
        if len(value)==4: return date(key.year,12,31)
        if len(value)==7: return date(key.year,key.month,calendar.monthrange(key.year,key.month)[1])
        return key
    if any(row is not newest[1] and end_of_period(row,key)>=newest[0] and (len(row['release_date'])<10 or len(newest[1]['release_date'])<10) for key,row in candidates):
        raise ValueError('Latest podcast episode cannot be determined from imprecise release dates')
    return newest[1]
