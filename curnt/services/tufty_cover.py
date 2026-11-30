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
    if size not in ('small', 'full'):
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
        with Image.open(io.BytesIO(raw)) as original:
            if original.width * original.height > 2048 * 2048:
                raise ValueError('Artwork dimensions too large')
            if size == 'small':
                original.thumbnail((125, 125), Image.Resampling.LANCZOS)
                prepared = original.convert('RGB')
                quality = 88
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
        _CACHE[cache_key] = jpeg
        if len(_CACHE) > 8:
            _CACHE.popitem(last=False)
        return jpeg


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
        handler.send_json({'cover_reference': reference, 'jpeg': image})
    except (OSError, ValueError, RuntimeError) as exc:
        handler.send_json({'error':str(exc)}, 503)
