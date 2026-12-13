"""Small, authenticated Tufty artwork response; no Spotify API calls."""
import base64
import io
import re
import threading
import urllib.request
from collections import OrderedDict
from PIL import Image, ImageOps, ImageDraw

_CACHE = OrderedDict()
_LOCK = threading.Lock()
_MAX_DOWNLOAD = 1024 * 1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def cover_data(reference, *, ha=None, entity_id=None, raw_reference=None, size="small"):
    # Public Spotify CDN or exact HA entity image proxy. Never forward HA credentials externally.
    # Exactly two sizes: 125x125 legacy cover or pre-cropped 320x240 backdrop.
    if size not in ('small', 'full', 'presto', 'presto_full','presto_large'):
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
        cache_key=(ha.base_url,entity_id,reference)
    elif not isinstance(reference, str) or not re.fullmatch(r'https://i\.scdn\.co/image/[a-fA-F0-9]{20,128}', reference):
        return None
    cache_key = (cache_key, size)
    with _LOCK:
        if cache_key in _CACHE:
            _CACHE.move_to_end(cache_key)
            return _CACHE[cache_key]
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(urllib.request.Request(url, headers=headers), timeout=5) as response:
            raw = response.read(_MAX_DOWNLOAD + 1)
        if len(raw) > _MAX_DOWNLOAD:
            raise ValueError('Artwork too large')
        palette=None
        with Image.open(io.BytesIO(raw)) as original:
            if original.width * original.height > 2048 * 2048:
                raise ValueError('Artwork dimensions too large')
            if size == 'small':
                original.thumbnail((125, 125), Image.Resampling.LANCZOS)
                prepared = original.convert('RGB')
                quality = 88
            elif size in ('presto','presto_full','presto_large'):
                from curnt.lighting.color_utils import cover_palette
                palette=cover_palette(original.convert('RGB'),count=5)
                n=400 if size=='presto_large' else 480 if size=='presto_full' else 240
                prepared=ImageOps.fit(original.convert('RGB'),(n,n),Image.Resampling.LANCZOS)
                if size=='presto_full':
                    # Header, information and controls float over
                    # the artwork. Smooth opacity ramp, never a hard opaque bar.
                    veil=Image.new('RGBA',(n,n));pen=ImageDraw.Draw(veil)
                    for y in range(n):
                        t=max(0,min(1,(y-180)/260));t=t*t*(3-2*t)
                        top=max(0,min(1,(132-y)/132));top=top*top*(3-2*top)
                        pen.line((0,y,n-1,y),fill=(18,18,18,round(max(35+185*t,205*top))))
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
        result=(jpeg,palette) if size in ('presto','presto_full','presto_large') else jpeg
        _CACHE[cache_key] = result
        if len(_CACHE) > 8:
            _CACHE.popitem(last=False)
        return result


def handle_cover(handler, private, size="small"):
    from curnt.services.tufty_music_api import authenticated_config, settings, get_state
    config = authenticated_config(handler.headers.get('Authorization'), settings())
    if config is None:
        handler.send_json({'error':'unauthorized'}, 401)
        return
    try:
        reference = get_state(config, private).get('cover_reference', '')
        if reference.startswith('ha-cover:'):
            from curnt.services.tufty_music_api import bridge
            music=bridge(config,private)
            image=cover_data(reference,ha=music.ha,entity_id=music.entity_id,raw_reference=music.cover_source(),size=size)
        else:
            image=cover_data(reference,size=size)
        if size in ('presto','presto_full','presto_large'):
            jpeg,palette=image if image is not None else (None,[])
            data={'cover_reference':reference,'jpeg':jpeg,'palette':palette}
            if size=='presto_full' and jpeg:
                # Small identical-position backdrop for local elapsed-time ticks;
                # avoid a full JPEG decode just to replace four digits.
                with Image.open(io.BytesIO(base64.b64decode(jpeg))) as backdrop:
                    patch=backdrop.crop((16,378,144,418));out=io.BytesIO();patch.save(out,'JPEG',quality=95,subsampling=0)
                data['time_patch']=base64.b64encode(out.getvalue()).decode('ascii')
            handler.send_json(data)
        else: handler.send_json({'cover_reference': reference, 'jpeg': image})
    except (OSError, ValueError, RuntimeError) as exc:
        handler.send_json({'error':str(exc)}, 503)
