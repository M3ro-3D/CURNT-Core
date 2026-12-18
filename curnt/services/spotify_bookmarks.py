"""Account-scoped listening positions and conservatively owned Spotify chapter marks."""
from pathlib import Path
import json, time, threading, hashlib, logging
from urllib.parse import urlencode
from datetime import datetime
from urllib.error import HTTPError
from curnt.atomic_io import atomic_write_json
from curnt.services.spotify_direct import credentials, token_lock
from curnt.services.tufty_library import uri_valid
from curnt.services import raumfeld_multiroom

MAX_BOOKMARKS = 200
# Interactive only; coalesce repeated requests across devices on the same account.
_SYNC_LOCK = threading.Lock()
_SYNC_LAST = {}
_SYNC_ACTIVE = set()
SYNC_SECONDS = 30
MAX_LIKED_PAGES = 10

def chapter_order(item):
    disc, track = item.get('disc_number'), item.get('track_number')
    if type(disc) is int and type(track) is int and disc > 0 and track > 0:
        return disc, track
    return None

def added_timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z','+00:00'))
        return dt.timestamp() if dt.tzinfo is not None else None
    except (AttributeError, ValueError, TypeError, OverflowError):
        return None


def identity(provider):
    auth = credentials(provider.token_path).get('authorization_id')
    if not isinstance(auth,str) or not auth or auth!=provider.authorization_id:
        raise ValueError('Spotify authorization required for bookmarks')
    return auth

def owner(provider):
    auth=identity(provider)
    doc=credentials(provider.token_path)
    if doc.get('authorization_id')!=auth:raise ValueError('Spotify authorization changed')
    return doc.get('bookmark_owner_id') or auth

def write_authorized(provider):
    identity(provider)
    scope=credentials(provider.token_path).get('scope')
    return isinstance(scope,str) and 'user-library-modify' in scope.split()

def _store(path, auth, rows):
    # Preserve a previous account's bookmarks without exposing them to a new grant.
    try:
        old=json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        old={}
    if not isinstance(old,dict):raise ValueError('Invalid bookmark store')
    if old.get('authorization_id') and old['authorization_id']!=auth:
        archive=path.with_name('spotify_bookmarks.archived-'+hashlib.sha256(str(old['authorization_id']).encode()).hexdigest()+'.json')
        if not archive.exists():atomic_write_json(archive,old,mode=0o600)
    atomic_write_json(path,{'authorization_id':auth,'bookmarks':rows},mode=0o600)

def path_for(provider):
    return Path(provider.token_path).parent / 'spotify_bookmarks.json'

def _read(path, auth):
    try:
        doc=json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    if not isinstance(doc,dict):raise ValueError('Invalid bookmark store')
    if doc.get('authorization_id')!=auth:
        return {}
    rows=doc.get('bookmarks')
    if not isinstance(rows,dict):raise ValueError('Invalid bookmark store')
    return rows

def list_items(provider):
    path=path_for(provider); auth=identity(provider)
    with token_lock(path):
        rows=_read(path,owner(provider))
        if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
        return sorted(rows.values(),key=lambda row:row['saved_at'],reverse=True)

def find(provider, album):
    path=path_for(provider); auth=identity(provider)
    with token_lock(path):
        row=_read(path,owner(provider)).get(album)
        if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
        return row

def _change(provider, album, row, expected_auth=None):
    path=path_for(provider); auth=identity(provider)
    if expected_auth is not None and auth!=expected_auth:raise ValueError('Spotify authorization changed')
    if not uri_valid(album,'album'):raise ValueError('Invalid album')
    with token_lock(path):
        rows=_read(path,owner(provider))
        if row is None:rows.pop(album,None)
        else:
            if album not in rows and len(rows)>=MAX_BOOKMARKS:raise ValueError('Bookmark limit reached')
            rows[album]=row
        if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
        _store(path,owner(provider),rows)
    return row

def save(provider, target, expected_track, grouped, auto=None):
    auth=identity(provider)
    if not uri_valid(expected_track,'track'):raise ValueError('No Spotify chapter selected')
    live=provider._api('/me/player')
    if not isinstance(live,dict):raise ValueError('No active Spotify playback')
    item=live.get('item') or {}; album=item.get('album') or {}; device=live.get('device') or {}
    if not raumfeld_multiroom.matches(device.get('name'),target,grouped) or device.get('is_restricted'):
        raise ValueError('Playback target changed')
    uri=album.get('uri'); track=item.get('uri'); pos=live.get('progress_ms'); duration=item.get('duration_ms')
    if track!=expected_track or not uri_valid(track,'track') or not uri_valid(uri,'album'):
        raise ValueError('Chapter changed or album unavailable; refresh playback')
    if type(pos) is not int or type(duration) is not int or not 0<=pos<duration:
        raise ValueError('Playback position unavailable')
    if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
    return save_sample(provider, {'album_uri':uri,'track_uri':track,'album':album.get('name'),
        'chapter':item.get('name'),'position_ms':pos,'duration_ms':duration,
        'disc_number':item.get('disc_number'),'track_number':item.get('track_number'),
        'sample_at':time.time()}, auto=auto)


def save_sample(provider, sample, auto=None, sync=True):
    """Save an explicitly requested, already confirmed local chapter sample."""
    auth=identity(provider)
    uri=sample.get('album_uri');track=sample.get('track_uri')
    pos=sample.get('position_ms');duration=sample.get('duration_ms');stamp=sample.get('sample_at')
    if not uri_valid(uri,'album') or not uri_valid(track,'track') or type(pos) is not int or type(duration) is not int or not 0<=pos<=duration or duration<=0 or type(stamp) not in (int,float):
        raise ValueError('Playback position unavailable')
    path=path_for(provider)
    with token_lock(path):
        rows=_read(path,owner(provider)); old=rows.get(uri,{})
        if old.get('saved_at',0)>stamp:return old
        if uri not in rows and len(rows)>=MAX_BOOKMARKS:raise ValueError('Bookmark limit reached')
        row={**old,'album_uri':uri,'track_uri':track,'album':str(sample.get('album') or '')[:300],
             'chapter':str(sample.get('chapter') or '')[:300],'position_ms':min(pos,duration-1),'duration_ms':duration,
             'saved_at':stamp,'liked_after':stamp,'disc_number':sample.get('disc_number'),'track_number':sample.get('track_number'),
             'auto':old.get('auto',False) if auto is None else auto,
             'sync_status':'pending' if sync and write_authorized(provider) else 'local_only'}
        row.pop('auto_ignore_track',None)
        rows[uri]=row
        if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
        _store(path,owner(provider),rows)
    if row['sync_status']=='pending':schedule(provider,uri)
    return row

def remove(provider, album):
    # Existing callers without a writable grant remain strictly local.
    path=path_for(provider)
    with token_lock(path.with_suffix('.sync')):
        row=find(provider,album)
        if row and write_authorized(provider):
            marker=row.get('marker') or {}
            try:
                if marker.get('owned') and not remove_owned(provider,album,marker):
                    logging.getLogger(__name__).info('Spotify mark retained because ownership could not be verified')
            except (OSError, ValueError, RuntimeError):
                logging.getLogger(__name__).warning('Spotify bookmark kept; cleanup not verified')
                return False
        _change(provider,album,None)
    return True

def playback_body(album, bookmark=None):
    if not uri_valid(album,'album'):raise ValueError('Invalid album')
    body={'context_uri':album}
    if bookmark:
        if bookmark.get('album_uri')!=album or not uri_valid(bookmark.get('track_uri'),'track') or type(bookmark.get('position_ms')) is not int or bookmark['position_ms']<0:
            raise ValueError('Invalid bookmark')
        body.update(offset={'uri':bookmark['track_uri']},position_ms=bookmark['position_ms'])
    return body


def sync_liked(provider, *, saved_pages=None):
    """Import freshly liked chapters into existing bookmarks; queue only safe, separate reconciliation.

    No timer or status-poll trigger. Reuse an existing library read when
    supplied; otherwise read newest saved tracks first with a bounded scan. A manual save resets the cutoff. Imported chapters preserve
    the original cutoff so a subsequent scan can still find a later chapter.
    Concurrent manual edits win over any import based on an older snapshot.
    """
    auth=identity(provider); path=path_for(provider)
    with token_lock(path):
        snapshot=_read(path,owner(provider))
    if not snapshot:return 0
    key=(str(path),auth); now=time.monotonic()
    with _SYNC_LOCK:
        for k,t in list(_SYNC_LAST.items()):
            if now-t>3600:_SYNC_LAST.pop(k,None)
        if key in _SYNC_ACTIVE or (saved_pages is None and now-_SYNC_LAST.get(key,-1e9)<SYNC_SECONDS):return 0
        _SYNC_ACTIVE.add(key);_SYNC_LAST[key]=now
    try:
        cutoff={album:row.get('liked_after',row['saved_at']) for album,row in snapshot.items()}
        oldest=min(cutoff.values()); best={}
        for page_no in range(MAX_LIKED_PAGES):
            if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
            if saved_pages is not None:
                if page_no>=len(saved_pages):break
                data=saved_pages[page_no]
            else:
                data=provider._api('/me/tracks?limit=50&offset='+str(page_no*50))
            if not isinstance(data,dict) or not isinstance(data.get('items'),list):raise ValueError('Invalid saved tracks response')
            items=data['items']; stamps=[]
            for raw in items:
                if not isinstance(raw,dict):continue
                stamp=added_timestamp(raw.get('added_at'));stamps.append(stamp)
                track=raw.get('track') or raw.get('item')
                if not isinstance(track,dict) or stamp is None:continue
                album_data=track.get('album');album=album_data.get('uri') if isinstance(album_data,dict) else None
                uri=track.get('uri'); order=chapter_order(track)
                if album not in snapshot or stamp<=cutoff[album] or not order or not uri_valid(uri,'track') or track.get('is_playable') is False or track.get('restrictions'):continue
                if uri==snapshot[album]['track_uri'] or uri in snapshot[album].get('retained_markers',[]):continue
                if uri==(snapshot[album].get('marker') or {}).get('uri'):continue
                if album not in best or order>best[album][0]:best[album]=(order,track)
            if not data.get('next') or not items or (stamps and all(t is not None and t<=oldest for t in stamps)):break
        updates={}
        for album,(order,track) in best.items():
            row=snapshot[album]; previous=chapter_order(row)
            if previous is None:
                # Reuse must not introduce a new API request. A later explicit
                # interactive synchronization can resolve legacy chapter order.
                if saved_pages is not None:continue
                uri=row.get('track_uri')
                if not uri_valid(uri,'track'):continue
                old=provider._api('/tracks/'+uri.split(':')[-1])
                if not isinstance(old,dict) or old.get('uri')!=uri or (old.get('album') or {}).get('uri')!=album:continue
                previous=chapter_order(old)
            if previous is None or order<=previous:continue
            updates[album]={**row,'track_uri':track['uri'],'chapter':str(track.get('name') or '')[:300], 'position_ms':0,'saved_at':time.time(),'liked_after':cutoff[album],'disc_number':order[0],'track_number':order[1],'duration_ms':track.get('duration_ms'),'auto_ignore_track':row['track_uri'],'sync_status':'pending' if write_authorized(provider) else 'local_only'}
        if not updates:return 0
        with token_lock(path):
            rows=_read(path,owner(provider))
            if identity(provider)!=auth:raise ValueError('Spotify authorization changed')
            # Never recreate a removed bookmark or overwrite a concurrent manual edit.
            changed={album:row for album,row in updates.items() if rows.get(album)==snapshot[album]}
            if changed:
                rows.update(changed)
                _store(path,owner(provider),rows)
        if write_authorized(provider):
            for album in changed:schedule(provider,album)
        return len(changed)
    finally:
        with _SYNC_LOCK:_SYNC_ACTIVE.discard(key)


def sync_best_effort(provider, *, saved_pages=None):
    try:return sync_liked(provider,saved_pages=saved_pages)
    except (OSError,ValueError,RuntimeError,HTTPError):
        # A failed read must not erase a bookmark or prevent ordinary playback.
        import logging
        logging.getLogger(__name__).warning('Spotify bookmark import unavailable')
        return 0

# Spotify's library is a set, not a listening-position store. Ownership is
# established only when a track was absent, our PUT succeeded, and the exact
# saved-track record (including album and added_at) could be read back.
def contains(provider, uri):
    result=provider._api('/me/library/contains?'+urlencode({'uris':uri}))
    if not isinstance(result,list) or len(result)!=1 or type(result[0]) is not bool:
        raise ValueError('Invalid Spotify library response')
    return result[0]

def library_entry(provider, album, uri):
    for page in range(MAX_LIKED_PAGES):
        doc=provider._api('/me/tracks?limit=50&offset='+str(page*50))
        if not isinstance(doc,dict) or not isinstance(doc.get('items'),list):
            raise ValueError('Invalid Spotify library response')
        for raw in doc['items']:
            if not isinstance(raw,dict):continue
            item=raw.get('track') or raw.get('item') or {}
            if isinstance(item,dict) and item.get('uri')==uri and (item.get('album') or {}).get('uri')==album and added_timestamp(raw.get('added_at')) is not None:
                return raw['added_at']
        if not doc.get('next') or not doc['items']:break
    return None

def remove_owned(provider, album, marker):
    uri=marker.get('uri')
    if not marker.get('owned') or not uri_valid(uri,'track') or not marker.get('added_at'):
        return False
    if not contains(provider,uri):return True
    if library_entry(provider,album,uri)!=marker['added_at']:return False
    identity(provider)
    provider._api('/me/library?'+urlencode({'uris':uri}),'DELETE')
    return not contains(provider,uri)

def _update_marker(provider, album, old_marker, marker, status, retained=()):
    path=path_for(provider)
    with token_lock(path):
        rows=_read(path,owner(provider)); current=rows.get(album)
        if current is None or (current.get('marker') or {})!=old_marker:return
        # A newer chapter may have arrived while Spotify was responding.
        if current['track_uri']!=marker.get('uri') and status!='error':status='pending'
        current={**current,'marker':marker,'sync_status':status,
                 'retained_markers':list(dict.fromkeys([*current.get('retained_markers',[]),*retained]))[-200:]}
        rows[album]=current
        _store(path,owner(provider),rows)

def reconcile(provider, album):
    if not write_authorized(provider):return
    path=path_for(provider)
    with token_lock(path.with_suffix('.sync')):
        row=find(provider,album)
        if not row:return
        old=row.get('marker') or {}; track=row['track_uri']
        if not uri_valid(track,'track'):return
        marker=old
        try:
            prior=contains(provider,track)
            if not prior:
                provider._api('/me/library?'+urlencode({'uris':track}),'PUT')
                if not contains(provider,track):raise ValueError('Spotify mark not confirmed')
                stamp=library_entry(provider,album,track)
                # If Spotify provides no verifiable timestamp, never remove it.
                marker={'uri':track,'owned':bool(stamp),'added_at':stamp}
            elif old.get('uri')!=track:
                marker={'uri':track,'owned':False}
            retained=[]
            status='synced'
            if old.get('uri') and old['uri']!=track:
                try:
                    removed=old.get('owned') and remove_owned(provider,album,old)
                except (OSError,ValueError,RuntimeError):
                    removed=False
                if not removed:
                    retained.append(old['uri']);status='external_retained'
            _update_marker(provider,album,old,marker,status,retained)
        except (OSError,ValueError,RuntimeError):
            # Local listening position is authoritative even when Spotify fails.
            _update_marker(provider,album,old,old,'error')
            logging.getLogger(__name__).warning('Spotify bookmark synchronization not confirmed')

_JOBS_LOCK=threading.Lock()
_JOBS={}
def schedule(provider, album):
    key=(str(provider.token_path),identity(provider))
    with _JOBS_LOCK:
        if key in _JOBS:
            _JOBS[key][album]=provider
            return
        _JOBS[key]={album:provider}
    def worker():
        while True:
            with _JOBS_LOCK:
                jobs=_JOBS.get(key,{})
                if not jobs:
                    _JOBS.pop(key,None);return
                uri,p=jobs.popitem()
            try:reconcile(p,uri)
            except (OSError,ValueError,RuntimeError):logging.getLogger(__name__).warning('Spotify bookmark worker unavailable')
    threading.Thread(target=worker,daemon=True,name='spotify-bookmark-sync').start()

def set_auto(provider, album, enabled):
    if type(enabled) is not bool:raise ValueError('Invalid automatic bookmark setting')
    path=path_for(provider)
    with token_lock(path):
        rows=_read(path,owner(provider)); row=rows.get(album)
        if not row:raise ValueError('Bookmark not found')
        rows[album]={**row,'auto':enabled}
        rows[album].pop('auto_ignore_track',None)
        _store(path,owner(provider),rows)
    return rows[album]

def observe(provider, sample):
    """Reuse the existing live player sample. No additional poll or auto-enrollment."""
    if not isinstance(sample,dict):return False
    album=sample.get('album_uri');track=sample.get('track_uri')
    if not uri_valid(album,'album') or not uri_valid(track,'track') or sample.get('context_uri')!=album:return False
    pos=sample.get('position_ms');duration=sample.get('duration_ms');stamp=sample.get('sample_at')
    if type(pos) is not int or type(duration) is not int or not 0<=pos<duration or type(stamp) not in (int,float):return False
    path=path_for(provider)
    if not path.exists():return False
    with token_lock(path):
        rows=_read(path,owner(provider));row=rows.get(album)
        if not row or row.get('auto') is not True or stamp<=row['saved_at']:return False
        # A newly imported liked chapter must not immediately be overwritten
        # by a still-running older chapter. Explicit resume/save clears this guard.
        if track==row.get('auto_ignore_track'):return False
        changed=track!=row['track_uri']
        paused=sample.get('playing') is False and row.get('observed_playing') is not False
        resumed=sample.get('playing') is True and row.get('observed_playing') is False
        if not changed and not paused and not resumed and (stamp-row['saved_at']<30 or pos==row['position_ms']):return False
        pending=changed and write_authorized(provider)
        row={**row,**{k:sample[k] for k in ('track_uri','chapter','position_ms','duration_ms','disc_number','track_number')},
             'saved_at':stamp,'observed_playing':sample.get('playing')}
        if changed:
            row.update(liked_after=stamp,sync_status='pending' if pending else 'local_only')
        row.pop('auto_ignore_track',None)
        rows[album]=row
        _store(path,owner(provider),rows)
    if pending:schedule(provider,album)
    return True

def request_sync(provider):
    # Explicit user request, not the status refresh. Bounded and coalesced.
    auth=identity(provider)
    def run():
        try:
            sync_best_effort(provider)
            if write_authorized(provider):
                for row in list_items(provider):
                    if row.get('sync_status') not in ('synced','external_retained'):schedule(provider,row['album_uri'])
        except (OSError,ValueError,RuntimeError):
            logging.getLogger(__name__).warning('Spotify bookmark sync unavailable')
    threading.Thread(target=run,daemon=True,name='spotify-bookmark-import').start()

def protect_favorite(provider, track):
    path=path_for(provider)
    with token_lock(path):
        rows=_read(path,owner(provider)); changed=False
        for album,row in rows.items():
            marker=row.get('marker') or {}
            if marker.get('uri')==track and marker.get('owned'):
                rows[album]={**row,'marker':{'uri':track,'owned':False}}
                changed=True
        if changed:_store(path,owner(provider),rows)
