"""Small, authenticated Tufty artwork response; no Spotify API calls."""
import base64
import io
import hashlib
import json
import time
import fcntl
import logging
from pathlib import Path
from contextlib import contextmanager
import re
import threading
import urllib.request
from collections import OrderedDict
from PIL import Image, ImageOps, ImageDraw

_CACHE = OrderedDict()
_LOCK = threading.Lock()
_MAX_DOWNLOAD = 1024 * 1024
_RAM = Path('/run/curnt-spotify') / 'artwork'
_PUBLIC = re.compile(r'https://(?:i\.scdn\.co/image/[a-fA-F0-9]{20,128}|cdn-profiles\.tunein\.com/s[0-9]+/images/[A-Za-z0-9_.-]+(?:\?t=[0-9]+)?)\Z')
_LOG = logging.getLogger(__name__)
_KEY_LOCKS = tuple(threading.Lock() for _ in range(32))
_GRANTS = OrderedDict()
_PATCHES = OrderedDict()

def _scope(config):
    from curnt.services.spotify_profiles import scope
    return (hashlib.sha256(str(config.get('token','')).encode()).digest(), scope(config), config.get('presto_music_target'))

def remember_cover(config, reference, music=None):
    if config.get('hardware') not in ('presto','android'): return
    raw = getattr(music,'sample_cover_source',None) if music is not None else None
    if not isinstance(reference,str) or not reference: raw=None
    # Only a successfully read state can authorize a cover; scope includes
    # configured provider, entity and room, never a URL supplied by the device.
    with _LOCK:
        key=_scope(config)
        _GRANTS[key]=(time.monotonic(),reference,raw)
        _GRANTS.move_to_end(key)
        while len(_GRANTS)>64: _GRANTS.popitem(last=False)

def remembered_cover(config):
    with _LOCK:
        row=_GRANTS.get(_scope(config))
        if row and time.monotonic()-row[0]<=30: return row[1:]
    return None



def _disk_path(reference, size):
    return _RAM / (hashlib.sha256(reference.encode()).hexdigest() + '-' + size + '.json')


@contextmanager
def _art_lock(key, public):
    # No global lock across network or PIL work. Public covers additionally
    # share the same bounded lock buckets across the runtime and web process.
    index = int(hashlib.sha256(repr(key).encode()).hexdigest()[:8], 16) % len(_KEY_LOCKS)
    with _KEY_LOCKS[index]:
        fd = None
        if public:
            try:
                _RAM.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = open(_RAM / ('lock-%d' % index), 'a')
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError:
                if fd is not None: fd.close()
                fd = None
        try:
            yield
        finally:
            if fd is not None: fd.close()


def _disk_get(reference, size):
    try:
        value = json.loads(_disk_path(reference, size).read_text())
        return tuple(value) if isinstance(value, list) else value
    except (OSError, ValueError):
        return None


def _disk_put(reference, size, result):
    from curnt.atomic_io import atomic_write_json
    try:
        atomic_write_json(_disk_path(reference, size), result, mode=0o600)
        # Bounded RAM disk, no persistent cover writes to the SD card.
        files = sorted(_RAM.glob('*.json'), key=lambda p:p.stat().st_mtime, reverse=True)
        for path in files[16:]: path.unlink(missing_ok=True)
    except OSError:
        pass


def _read_original(url, headers):
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=5) as response:
        raw = response.read(_MAX_DOWNLOAD + 1)
    if len(raw) > _MAX_DOWNLOAD: raise ValueError('Artwork too large')
    return raw


# One latest-job worker per process; no unbounded executor queue. Never
# prefetch a client-supplied URL or an authenticated HA image on disk.
_PREFETCH = threading.Condition()
_JOB = None
_WORKER = None
_LAST_JOB = None


def prefetch(reference, sizes):
    global _JOB, _WORKER, _LAST_JOB
    if not isinstance(reference,str) or not (_PUBLIC.fullmatch(reference) or reference.startswith("curnt-radio-cover:")): return
    sizes = tuple(sorted(set(sizes) & {'small','full','presto','presto_full','presto_large','presto_clean','presto_velvet_full'}))
    if not sizes: return
    job = (reference,sizes)
    with _PREFETCH:
        if job == _LAST_JOB: return
        _LAST_JOB = job
        _JOB = job
        if _WORKER is None or not _WORKER.is_alive():
            _WORKER = threading.Thread(target=_prefetch_loop, name='curnt-artwork', daemon=True)
            _WORKER.start()
        _PREFETCH.notify()


def _prefetch_loop():
    global _JOB
    while True:
        with _PREFETCH:
            while _JOB is None: _PREFETCH.wait()
            reference,sizes = _JOB
            _JOB = None
        for size in sizes:
            with _PREFETCH:
                if _JOB is not None and _JOB[0] != reference: break
            try:
                image=cover_data(reference,size=size)
                if size=='presto_full' and image: time_patch(image[0],reference)
            except Exception as exc: _LOG.debug('Cover prefetch failed: %s',type(exc).__name__)


def presto_art_size(config,mode):
    from curnt.services.theme_extensions import canonical_theme
    if config.get('hardware')=='presto' and canonical_theme(config.get('presto_theme'))=='velvet':
        return 'presto_velvet_full' if mode=='full_cover' else 'presto_clean'
    return {'full_cover':'presto_full','contour_large':'presto_large'}.get(mode,'presto')


def configured_sizes(path):
    from curnt.services import badgeware
    doc=badgeware.load(path)
    sizes=set()
    for key,item in badgeware.entries(doc).items():
        if item.get('application')!='curnt_music' or item.get('provider')!='spotify_direct': continue
        mode=badgeware.display_mode(doc,key)
        if badgeware.hardware_type(item) in ('presto','android'):
            if mode!='text' or item.get('caselights_enabled') is True:
                sizes.add(presto_art_size(item,mode))
        elif mode!='text': sizes.add('full' if mode=='full_cover' else 'small')
    return sizes


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def cover_data(reference, *, ha=None, entity_id=None, raw_reference=None, size="small"):
    # Public Spotify CDN or exact HA entity image proxy. Never forward HA credentials externally.
    # Exactly two sizes: 125x125 legacy cover or pre-cropped 320x240 backdrop.
    if size not in ('small', 'full', 'presto', 'presto_full','presto_large','presto_clean','presto_velvet_full'):
        raise ValueError('Invalid artwork size')
    headers={'User-Agent':'CURNT Music Remote'}
    url=reference
    cache_key=reference
    if isinstance(reference,str) and reference.startswith('ha-cover:'):
        from urllib.parse import urlparse
        from curnt.services.tufty_music_bridge import MusicBridge
        if not ha or MusicBridge.cover_reference(raw_reference)!=reference:
            return None
        parsed=urlparse(raw_reference)
        if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path != '/api/media_player_proxy/'+str(entity_id):
            return None
        url=ha.base_url+raw_reference
        headers['Authorization']='Bearer '+ha.token
        cache_key=(ha.base_url,entity_id,reference,hashlib.sha256(ha.token.encode()).digest())
    elif isinstance(reference,str) and reference.startswith('curnt-radio-cover:'):
        from curnt.services.radio_artwork import local_file
        local=local_file(reference)
        if local is None or not local.is_file():return None
    elif not isinstance(reference, str) or not _PUBLIC.fullmatch(reference):
        return None
    public = bool(isinstance(reference,str) and (_PUBLIC.fullmatch(reference) or reference.startswith('curnt-radio-cover:')))
    cache_key = (cache_key, size)
    with _art_lock(cache_key[0], public):
        with _LOCK:
            if cache_key in _CACHE:
                _CACHE.move_to_end(cache_key)
                return _CACHE[cache_key]
        if public:
            cached = _disk_get(reference,size)
            if cached is not None:
                return cached
        raw_cached = _disk_get(reference,'raw') if public else None
        started=time.monotonic()
        raw = base64.b64decode(raw_cached) if raw_cached else (local.read_bytes() if isinstance(reference,str) and reference.startswith("curnt-radio-cover:") else _read_original(url, headers))
        downloaded=time.monotonic()

        palette=None
        with Image.open(io.BytesIO(raw)) as original:
            if original.width * original.height > 2048 * 2048:
                raise ValueError('Artwork dimensions too large')
            if public and not raw_cached: _disk_put(reference,'raw',base64.b64encode(raw).decode('ascii'))
            if size == 'small':
                original.thumbnail((125, 125), Image.Resampling.LANCZOS)
                prepared = original.convert('RGB')
                quality = 88
            elif size in ('presto','presto_full','presto_large','presto_clean','presto_velvet_full'):
                from curnt.lighting.color_utils import cover_palette
                palette=cover_palette(original.convert('RGB'),count=5)
                n=400 if size in ('presto_large','presto_clean') else 480 if size in ('presto_full','presto_velvet_full') else 240
                prepared=ImageOps.pad(original.convert('RGB'),(n,n),Image.Resampling.LANCZOS,color=(10,10,10)) if size=='presto_clean' else ImageOps.fit(original.convert('RGB'),(n,n),Image.Resampling.LANCZOS)
                if size=='presto_full':
                    # Header, information and controls float over
                    # the artwork. Smooth opacity ramp, never a hard opaque bar.
                    veil=Image.new('RGBA',(n,n));pen=ImageDraw.Draw(veil)
                    for y in range(n):
                        t=max(0,min(1,(y-180)/260));t=t*t*(3-2*t)
                        top=max(0,min(1,(132-y)/132));top=top*top*(3-2*top)
                        pen.line((0,y,n-1,y),fill=(18,18,18,round(max(35+185*t,205*top))))
                    prepared=Image.alpha_composite(prepared.convert('RGBA'),veil).convert('RGB')
                if size=='presto_velvet_full':
                    # Native Velvet retains the room picker/navigation and
                    # native key bank. Keep the centre artwork full-bleed
                    # while the header is readable and the lower region
                    # blends exactly to the Presto matte chassis.
                    veil=Image.new('RGBA',(n,n));pen=ImageDraw.Draw(veil)
                    for y in range(n):
                        top=max(0,min(1,(120-y)/64));top=top*top*(3-2*top)
                        tail=max(0,min(1,(y-165)/159));tail=tail*tail*(3-2*tail)
                        pen.line((0,y,n-1,y),fill=(12,13,15,round(max(.12,.90*top,tail)*255)))
                    prepared=Image.alpha_composite(prepared.convert('RGBA'),veil).convert('RGB')
                if size=='presto_large':
                    # Fade into the client's exact background by y=304; local time ticks can repaint the solid region.
                    veil=Image.new('RGBA',(n,n));pen=ImageDraw.Draw(veil)
                    for y in range(n):
                        f=max(0,min(1,(y-155)/149));f=f*f*(3-2*f)
                        pen.line((0,y,n-1,y),fill=(18,18,18,round(f*255)))
                    prepared=Image.alpha_composite(prepared.convert('RGBA'),veil).convert('RGB')
                quality=83
            else:
                # Crop square artwork to a 4:3 screen on the master, not on the MCU.
                prepared = ImageOps.fit(original.convert('RGB'), (320, 240), Image.Resampling.LANCZOS)
                # Non-opaque contrast gradient, baked into JPEG. No per-frame
                # alpha blending or extra framebuffer required on Tufty.
                veil = Image.new('RGBA', (320, 240), (0, 0, 0, 0))
                pen = ImageDraw.Draw(veil)
                for y in range(240):
                    edge = max(0, 1 - y / 92, (y - 137) / 103)
                    opacity = int(60 + 87 * min(1, edge))
                    pen.line((0, y, 319, y), fill=(0, 0, 0, opacity))
                prepared = Image.alpha_composite(prepared.convert('RGBA'), veil).convert('RGB')
                quality = 68
            out = io.BytesIO()
            prepared.save(out, 'JPEG', quality=quality)
            jpeg = base64.b64encode(out.getvalue()).decode('ascii')
        result=(jpeg,palette) if size in ('presto','presto_full','presto_large','presto_clean','presto_velvet_full') else jpeg
        with _LOCK:
            _CACHE[cache_key] = result
            if len(_CACHE) > 8:
                _CACHE.popitem(last=False)
        if public: _disk_put(reference,size,result)
        _LOG.info('Cover prepared size=%s download_ms=%d prepare_ms=%d source=%s',size,round((downloaded-started)*1000),round((time.monotonic()-downloaded)*1000),'cache' if raw_cached else 'network')
        return result


def time_patch(jpeg, reference):
    # The patch uses the exact JPEG shown on Presto, not a second render.
    key=hashlib.sha256(jpeg.encode()).hexdigest()
    with _LOCK:
        if key in _PATCHES: return _PATCHES[key]
    cached=_disk_get(reference,'patch') if isinstance(reference,str) and _PUBLIC.fullmatch(reference) else None
    if isinstance(cached,dict) and cached.get('key')==key: return cached['patch']
    with Image.open(io.BytesIO(base64.b64decode(jpeg))) as backdrop:
        patch=backdrop.crop((16,378,144,418));out=io.BytesIO();patch.save(out,'JPEG',quality=95,subsampling=0)
    result=base64.b64encode(out.getvalue()).decode('ascii')
    with _LOCK:
        _PATCHES[key]=result
        while len(_PATCHES)>8: _PATCHES.popitem(last=False)
    if isinstance(reference,str) and _PUBLIC.fullmatch(reference): _disk_put(reference,'patch',{'key':key,'patch':result})
    return result


def binary_artwork(data):
    # Length-prefixed metadata, then raw JPEG + optional time patch. One TLS
    # request; no additional roundtrip and no base64 overhead on the device.
    jpeg=base64.b64decode(data.get('jpeg') or '')
    patch=base64.b64decode(data.get('time_patch') or '')
    meta=json.dumps({'cover_reference':data['cover_reference'],'palette':data.get('palette') or [],
                     'jpeg_length':len(jpeg),'patch_length':len(patch)},separators=(',',':')).encode()
    return len(meta).to_bytes(4,'big')+meta+jpeg+patch


def handle_cover(handler, private, size="small", binary=False):
    from curnt.services.tufty_music_api import authenticated_config, settings, get_state
    from curnt.services.tufty_music_api import _android_uid
    config = authenticated_config(handler.headers.get('Authorization'), settings(), handler.headers.get('X-CURNT-Room',''), _android_uid(handler))
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        if binary and config.get('hardware') not in ('presto','android'):
            return handler.send_json({'error':'invalid_device'},403)
        cached=remembered_cover(config) if binary else None
        if cached is None:
            reference = get_state(config, private).get('cover_reference', '')
            cached=remembered_cover(config) if binary else None
        if cached is not None: reference,raw_reference=cached
        else: raw_reference=None
        if reference.startswith('ha-cover:'):
            from curnt.services.tufty_music_api import bridge
            music=bridge(config,private)
            image=cover_data(reference,ha=music.ha,entity_id=music.entity_id,raw_reference=raw_reference if raw_reference is not None else music.cover_source(),size=size)
        else:
            image=cover_data(reference,size=size)
        if size in ('presto','presto_full','presto_large','presto_clean','presto_velvet_full'):
            jpeg,palette=image if image is not None else (None,[])
            data={'cover_reference':reference,'jpeg':jpeg,'palette':palette}
            if size=='presto_full' and jpeg:
                # Small identical-position backdrop for local elapsed-time ticks;
                # avoid a full JPEG decode just to replace four digits.
                data['time_patch']=time_patch(jpeg,reference)
            if binary:
                body=binary_artwork(data)
                handler.send_response(200)
                handler.send_header('Content-Type','application/octet-stream')
                handler.send_header('Content-Length',str(len(body)))
                handler.send_header('Cache-Control','no-store')
                handler.end_headers()
                try: handler.wfile.write(body)
                except (BrokenPipeError,ConnectionResetError): pass
            else: handler.send_json(data)
        else: handler.send_json({'cover_reference': reference, 'jpeg': image})
    except (OSError, ValueError, RuntimeError) as exc:
        handler.send_json({'error':str(exc)}, 503)
