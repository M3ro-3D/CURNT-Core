"""Optional non-blocking MusicBrainz / CAA + TheAudioDB radio artwork, RAM-only.
Only exact artist/title matches; no provider credentials sent to the internet.
"""
from collections import OrderedDict
import hashlib
import io
import json
import logging
from email.utils import parsedate_to_datetime
from pathlib import Path
import re
import threading
import time
import unicodedata
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from PIL import Image, ImageOps

REF=re.compile(r'curnt-radio-cover:[a-f0-9]{64}\Z')
UUID=re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z')
ROOT=Path('/run/curnt-spotify/artwork/radio')
_EASTER_REF='curnt-radio-cover:69ba4713113b93368db75f767518e5e4898b91250d078b6b8a8ec9ceb5e0fe6f'
_EASTER_FILE=Path(__file__).with_name("last_christmas.jpg")
UA='CURNT/0.8.0 (https://github.com/M3ro-3D/CURNT-Core)'
_LIMIT=1024*1024
LOG=logging.getLogger(__name__)
_cache=OrderedDict();_pending=OrderedDict();_failures=OrderedDict();_cond=threading.Condition();_worker=None
# Failures are not negative matches. Retry only while the title is still requested.
_RETRY=60
_RETRY_LONG=600
_MAX_ATTEMPTS=3
_RETRY_SECOND=90
_active=set()
_finished={}
_provider_misses={}
_last_mb=0.0
_backoff_until=0.0
_provider_until={}
_last_audio=0.0
_AUDIO_API="https://www.theaudiodb.com/api/v1/json/123/"
_AUDIO_HOSTS={"theaudiodb.com", "www.theaudiodb.com", "r2.theaudiodb.com"}

class SourcesUnavailable(Exception):
    """At least one provider could not give a definitive answer."""


class Redirect(HTTPRedirectHandler):
    max_redirections=4
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl);host=u.hostname or ''
        if u.scheme not in ('http','https') or u.username or u.password or u.port not in (None,443,80) or not (host=='coverartarchive.org' or host=='archive.org' or host.endswith('.archive.org')):
            raise ValueError('Unsafe artwork redirect')
        url=urlunsplit(('https',host,u.path,u.query,''))
        return super().redirect_request(req,fp,code,msg,headers,url)

def _get(url,redirect=False):
    from curnt.services.tufty_cover import NoRedirect
    with build_opener(Redirect() if redirect else NoRedirect()).open(Request(url,headers={'User-Agent':UA}),timeout=5) as r:
        data=r.read(_LIMIT+1)
    if len(data)>_LIMIT:raise ValueError('Artwork response too large')
    return data

def split(text):
    if not isinstance(text,str) or len(text)>240:return None
    parts=re.split(r'\s+[-–—]\s+',text,maxsplit=1)
    if len(parts)!=2 or not all(p.strip() for p in parts):return None
    return tuple(p.strip() for p in parts)

def norm(s):
    s=unicodedata.normalize('NFKC',str(s)).casefold().replace('&',' and ')
    return ' '.join(re.findall(r'\w+',s))

def credit_norm(s):
    # Normalize common credit join phrases, not artist names or song versions.
    return norm(re.sub(r'\b(?:feat(?:uring)?|ft)\.?(?=\s|$)', ' and ', str(s), flags=re.I))

# Only obvious announcements, not broad keyword matching in song titles.
_NON_MUSIC={'nachrichten','wetter','verkehr','wetter und verkehr','verkehr und wetter',
            'werbung','station id','news','traffic','weather','commercial break',
            'wir sind der westen'}

def search_parts(text,station=None):
    # WDR and other stations mark news/promotional text with asterisks.
    if isinstance(text,str) and text.lstrip().startswith('***'):return None
    parts=split(text)
    if not parts:return None
    a,t=map(norm,parts)
    if not a or not t or a==norm(station or '') or a in _NON_MUSIC or t=='wir sind der westen':return None
    return parts

def _key(parts):return (credit_norm(parts[0]),norm(parts[1]))

def set_active(texts):
    """Reconcile the current songs across rooms before requesting artwork.

    Leaving a song ends its retry budget; stale queued jobs are discarded.
    A successful or definitive negative result stays final while active.
    """
    global _active
    keys={_key(parts) for text in texts if (parts:=search_parts(text))}
    with _cond:
        for key in _active-keys:
            _pending.pop(key,None);_failures.pop(key,None)
            _finished.pop(key,None);_provider_misses.pop(key,None)
        _active=keys


def _escape(s):return re.sub(r'([+\-!(){}\[\]^"~*?:\\/]|&&|\|\|)',r'\\\1',s)

def choose(data,artist,title):
    rows=[]
    for rec in data.get('recordings',[]):
        if norm(rec.get('title'))!=norm(title):continue
        credit=''.join(str(c.get('name') or (c.get('artist') or {}).get('name') or '')+str(c.get('joinphrase') or '') for c in rec.get('artist-credit',[]) if isinstance(c,dict))
        if credit_norm(credit)!=credit_norm(artist):continue
        for rel in rec.get('releases',[]):
            rid=rel.get('id','');group=rel.get('release-group') or {}
            if not UUID.fullmatch(rid) or rel.get('status')!='Official' or group.get('secondary-types'):continue
            kind=group.get('primary-type')
            if kind not in ('Album','Single','EP'):continue
            rows.append((0 if kind=='Album' else 1,rel.get('date') or '9999',rid))
    return list(dict.fromkeys(row[2] for row in sorted(rows)))[:3]

def easter_cover(artist, title):
    """Local display-only override for the original Wham! song."""
    if norm(artist)=='wham' and norm(title)=='last christmas' and _EASTER_FILE.is_file():
        return _EASTER_REF
    return None


def local_file(ref):
    if ref==_EASTER_REF:return _EASTER_FILE
    if not isinstance(ref,str) or not REF.fullmatch(ref):return None
    return ROOT/(ref.split(':')[1]+'.jpg')

def _lookup_mb(artist,title):
    global _last_mb
    time.sleep(max(0,1.1-(time.monotonic()-_last_mb)));_last_mb=time.monotonic()
    query='recording:"'+_escape(title)+'" AND artist:"'+_escape(artist)+'"'
    data=json.loads(_get('https://musicbrainz.org/ws/2/recording?'+urlencode({'query':query,'fmt':'json','limit':12})))
    candidates=choose(data,artist,title)
    LOG.info('Radio artwork: %d matching releases for %r / %r',len(candidates),artist,title)
    for rid in candidates:
        try:raw=_get('https://coverartarchive.org/release/'+rid+'/front-500',True)
        except HTTPError as exc:
            if exc.code==404:continue
            raise
        return _store(raw)
    return None


_STORE_LOCK=threading.Lock()

def _store(raw):
    with _STORE_LOCK:return _store_locked(raw)

def _store_locked(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height>2048*2048:raise ValueError('Artwork dimensions too large')
        im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((500,500))
        buffer=io.BytesIO();im.save(buffer,format='JPEG',quality=88)
    encoded=buffer.getvalue()
    ref='curnt-radio-cover:'+hashlib.sha256(encoded).hexdigest()
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=local_file(ref);tmp=path.with_suffix('.tmp');tmp.write_bytes(encoded);tmp.replace(path)
    files=sorted(ROOT.glob('*.jpg'),key=lambda p:p.stat().st_mtime,reverse=True)
    for p in files[64:]:p.unlink(missing_ok=True)
    return ref


def _audio_json(endpoint, params):
    global _last_audio
    time.sleep(max(0,2.1-(time.monotonic()-_last_audio)));_last_audio=time.monotonic()
    data=json.loads(_get(_AUDIO_API+endpoint+'?'+urlencode(params)))
    if not isinstance(data,dict):raise ValueError('Invalid TheAudioDB response')
    return data


def _audio_image(url):
    if not isinstance(url,str):return None
    u=urlsplit(url)
    # Do not follow provider-supplied arbitrary URLs, even via redirects.
    if (u.scheme!='https' or u.hostname not in _AUDIO_HOSTS or u.username or u.password
            or u.port not in (None,443) or u.fragment or not u.path.startswith('/images/media/album/')):
        return None
    return url


def _lookup_audio(artist,title):
    data=_audio_json('searchtrack.php',{'s':artist,'t':title})
    if 'track' not in data:raise ValueError('Missing TheAudioDB track result')
    candidates=[]
    for row in data['track'] or []:
        if not isinstance(row,dict) or norm(row.get('strTrack'))!=norm(title):continue
        if credit_norm(row.get('strArtist'))!=credit_norm(artist):continue
        aid=str(row.get('idAlbum') or '')
        if re.fullmatch(r'[0-9]{1,16}',aid) and aid not in candidates:candidates.append(aid)
    for aid in candidates[:3]:
        albums=_audio_json('album.php',{'m':aid})
        if 'album' not in albums:raise ValueError('Missing TheAudioDB album result')
        for album in albums['album'] or []:
            if not isinstance(album,dict) or str(album.get('idAlbum'))!=aid:continue
            url=_audio_image(album.get('strAlbumThumb'))
            if not url:continue
            try:return _store(_get(url))
            except HTTPError as exc:
                if exc.code==404:continue
                raise
    return None


def lookup(artist,title):
    """Try both independent providers; a temporary error is not a negative hit."""
    unavailable=False
    key=_key((artist,title))
    with _cond:
        job=_pending.get(key)
        misses=set(_provider_misses.get(key,())) if job is not None else set()
    for name,fn in (('MusicBrainz/CAA',_lookup_mb),('TheAudioDB',_lookup_audio)):
        if name in misses:continue
        with _cond:
            if job is not None and _pending.get(key) is not job:return None
        now=time.monotonic()
        if now<_provider_until.get(name,0):
            unavailable=True
            continue
        try:
            ref=fn(artist,title)
        except Exception as exc:
            unavailable=True
            delay=_retry_after(exc) if isinstance(exc,HTTPError) and exc.code in (429,503) else _RETRY
            if isinstance(exc,HTTPError) and exc.code in (401,403):delay=_RETRY_LONG
            _provider_until[name]=time.monotonic()+delay
            LOG.warning('Radio artwork: %s %s; provider cooldown %.0fs',name,
                        'HTTP '+str(exc.code) if isinstance(exc,HTTPError) else type(exc).__name__,delay)
            continue
        if ref:
            LOG.info('Radio artwork: %s cover ready for %r / %r',name,artist,title)
            return ref
        with _cond:
            if job is not None and _pending.get(key) is job:
                _provider_misses.setdefault(key,set()).add(name)
        LOG.info('Radio artwork: %s no matching cover for %r / %r',name,artist,title)
    if unavailable:raise SourcesUnavailable('Cover provider temporarily unavailable')
    return None


def request(text):
    global _worker
    parts=search_parts(text)
    if not parts:return None
    special=easter_cover(*parts)
    if special:return special
    key=_key(parts)
    with _cond:
        if key in _finished:
            ref=_finished[key]
            return ref if ref and local_file(ref).is_file() else None
        hit=_cache.get(key)
        if hit and time.monotonic()-hit[0]<(3600 if hit[1] else 300):
            if not hit[1] or local_file(hit[1]).is_file():
                if key in _active:_finished[key]=hit[1]
                return hit[1]
        now=time.monotonic()
        failure=_failures.get(key)
        if now<_backoff_until or (failure and (failure[1]>=_MAX_ATTEMPTS or now<failure[0])):return None
        remaining={'MusicBrainz/CAA','TheAudioDB'}-_provider_misses.get(key,set())
        if remaining and all(now<_provider_until.get(name,0) for name in remaining):return None
        if key not in _pending:
            if len(_pending)>=12:return None
            _pending[key]=parts
        if _worker is None or not _worker.is_alive():
            _worker=threading.Thread(target=_loop,daemon=True,name='radio-artwork');_worker.start()
        _cond.notify()
    return None

def clear_pending():
    set_active(())
    with _cond:_pending.clear()

def _retry_after(exc):
    """Honor Retry-After (seconds or HTTP date), never retry in a tight loop."""
    value=(exc.headers or {}).get('Retry-After','')
    try:delay=int(value)
    except (ValueError,TypeError):
        try:delay=parsedate_to_datetime(value).timestamp()-time.time()
        except (ValueError,TypeError,OverflowError,AttributeError):delay=_RETRY
    return max(_RETRY,delay)


def _complete(key,parts):
    global _backoff_until
    with _cond:
        if _pending.get(key) is not parts:return
    try:
        ref=lookup(*parts)
    except Exception as exc:
        with _cond:
            if _pending.get(key) is not parts:return  # no longer this playback
            now=time.monotonic()
            prior=_failures.get(key)
            count=(prior[1]+1) if prior else 1
            delay=_RETRY if count==1 else _RETRY_SECOND
            if isinstance(exc,HTTPError) and exc.code in (429,503):
                delay=max(delay,_retry_after(exc))
                _backoff_until=max(_backoff_until,now+delay)
                _pending.clear()
            _pending.pop(key,None)
            _failures[key]=(now+delay,count)
            _failures.move_to_end(key)
            if count>=_MAX_ATTEMPTS and key in _active:_finished[key]=None
            # Active budgets must not be evicted by unrelated completed jobs.
            for old in list(_failures):
                if len(_failures)<=128:break
                if old not in _active:_failures.pop(old,None)
        LOG.warning('Radio artwork: %s for %r / %r; attempt %d/%d; %s; station logo retained',
                    'HTTP '+str(exc.code) if isinstance(exc,HTTPError) else type(exc).__name__,parts[0],parts[1],count,_MAX_ATTEMPTS,
                    'no more attempts until title changes' if count>=_MAX_ATTEMPTS else 'retry after %.0fs if still playing'%delay)
        return
    with _cond:
        if _pending.get(key) is not parts:return
        _pending.pop(key,None);_failures.pop(key,None);_provider_misses.pop(key,None)
        if key in _active:_finished[key]=ref
        _cache[key]=(time.monotonic(),ref);_cache.move_to_end(key)
        while len(_cache)>128:_cache.popitem(last=False)
    LOG.info('Radio artwork: %s for %r / %r', 'cover ready' if ref else 'no matching cover, station logo retained',*parts)


def _loop():
    while True:
        with _cond:
            while not _pending:_cond.wait()
            key,parts=next(iter(_pending.items()))
        _complete(key,parts)


def display_image(reference, station_logo=None):
    """Use a ready local cover or the verified public station-logo path."""
    import base64
    from curnt.services.tufty_cover import cover_data
    for ref in dict.fromkeys((reference,station_logo)):
        if not ref:continue
        try:
            path=local_file(ref)
            if path is not None and path.is_file():
                with Image.open(path) as im: image=im.convert('RGB')
                image.info['_curnt_cover_reference']=ref
                return image
            jpeg=cover_data(ref,size='small')
            if jpeg:
                with Image.open(io.BytesIO(base64.b64decode(jpeg))) as im: image=im.convert('RGB')
                image.info['_curnt_cover_reference']=ref
                return image
        except Exception as exc:
            LOG.debug('Radio artwork decode unavailable: %s',type(exc).__name__)
    return None
