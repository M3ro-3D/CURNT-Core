"""Master-only bounded cache for Spotify artwork-derived LED palettes."""
from threading import Lock
import logging
from curnt.lighting.color_utils import cover_palette, _luminance

_LOCK = Lock()
LOG = logging.getLogger(__name__)


def spotify_palette(owner, entity, *, count=None):
    attrs = entity.attributes or {}
    key = (str(getattr(entity, "entity_id", "")),
           str(attrs.get("media_content_id") or attrs.get("media_track_id") or attrs.get("media_title") or ""),
           str(attrs.get("media_artist") or ""), str(attrs.get("media_album_name") or ""),
           str(attrs.get("entity_picture") or ""))
    if attrs.get('audio_source') == 'radio':
        # A station logo can serve many subtitles; a changed artwork reference
        # must nevertheless always invalidate the palette for the live stream.
        key = (key[0], 'radio', '', '', key[-1])
    shared = getattr(owner, 'ha', None)
    cache_owner = shared if getattr(shared, '_shared_artwork_cache', False) is True else owner
    with _LOCK:
        cache = getattr(cache_owner, "_spotify_palette_cache", None)
        if cache is None:
            cache = cache_owner._spotify_palette_cache = {}
        ranked = cache.get(key)
    hit = ranked is not None
    if ranked is None:
        cover = owner._spotify_cover(entity)
        if cover is None:
            return None
        ranked = tuple(cover_palette(cover, count=5, ranked=True))
        if not ranked:
            return None
        actual = getattr(cover, 'info', {}).get('_curnt_cover_reference')
        # If decoding the requested cover failed and the station logo was used,
        # do not poison the primary artwork key with that fallback palette.
        cacheable = attrs.get('audio_source') != 'radio' or not actual or actual == key[-1]
        if cacheable:
            with _LOCK:
                if key not in cache and len(cache) >= 8:
                    cache.pop(next(iter(cache)))
                cache[key] = ranked
    with _LOCK:
        seen = getattr(cache_owner, '_spotify_palette_seen', None)
        if seen is None:
            seen = cache_owner._spotify_palette_seen = {}
        log = seen.get(key[0]) != key
        if log:
            if len(seen)>=32 and key[0] not in seen:
                seen.pop(next(iter(seen)))
            seen[key[0]]=key
    full = tuple(sorted(ranked, key=_luminance))
    if log:
        LOG.info("Spotify Ambient Titel=%r Album=%r Cache=%s | Spotify Ambient-Palette: %s", attrs.get('media_title'), attrs.get('media_album_name'), hit, " ".join("#%02x%02x%02x" % c for c in full))
    # Hue consumes real family anchors first, never interpolated colours.
    return (full if count is None else ranked[:max(1,min(5,int(count)))]), ranked[0]
