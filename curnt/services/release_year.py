from __future__ import annotations

import json
import logging
import time
import threading
import urllib.parse
import urllib.request
from pathlib import Path

from curnt.version import VERSION

CACHE = Path("/opt/curnt/cache/discogs_cache.json")
DISCOGS = "https://api.discogs.com/database/search"
MUSICBRAINZ = "https://musicbrainz.org/ws/2/recording/"
MUSICBRAINZ_RELEASE = "https://musicbrainz.org/ws/2/release/"
NEGATIVE_TTL_SECONDS = 7 * 24 * 60 * 60
_MEMORY_CACHE: dict[str, object] | None = None
_PENDING_LOOKUPS: dict[str, tuple[str, str, str, str]] = {}
_PENDING_LOCK = threading.Lock()
_WORKER: threading.Thread | None = None
_LOG = logging.getLogger(__name__)


def _load_cache() -> dict[str, object]:
    global _MEMORY_CACHE
    if _MEMORY_CACHE is not None:
        return _MEMORY_CACHE
    try:
        value = json.loads(CACHE.read_text(encoding="utf-8"))
        _MEMORY_CACHE = value if isinstance(value, dict) else {}
    except Exception:
        _MEMORY_CACHE = {}
    return _MEMORY_CACHE


def _save_cache(data: dict[str, object]) -> None:
    global _MEMORY_CACHE
    _MEMORY_CACHE = data
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CACHE)
    except Exception:
        pass


def _discogs(artist: str, title: str, token: str, album: bool = False) -> str:
    if not token:
        return "na"
    params = {
        "artist": artist,
        ("release_title" if album else "track"): title,
        "type": "release",
        "per_page": "5",
        "token": token,
    }
    req = urllib.request.Request(
        DISCOGS + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": f"CURNT/{VERSION} (+local-eink-dashboard)"},
    )
    with urllib.request.urlopen(req, timeout=7) as response:
        payload = json.loads(response.read().decode("utf-8"))
    years = [str(x.get("year")) for x in payload.get("results", []) if x.get("year")]
    return years[0] if years else "na"


def _musicbrainz(artist: str, title: str) -> str:
    query = f'recording:"{title}" AND artist:"{artist}"'
    url = MUSICBRAINZ + "?" + urllib.parse.urlencode({"query": query, "fmt": "json", "limit": "5"})
    req = urllib.request.Request(url, headers={"User-Agent": f"CURNT/{VERSION} (local-eink-dashboard)"})
    with urllib.request.urlopen(req, timeout=7) as response:
        payload = json.loads(response.read().decode("utf-8"))
    dates = [
        str(x.get("first-release-date", ""))[:4]
        for x in payload.get("recordings", [])
        if str(x.get("first-release-date", ""))[:4].isdigit()
    ]
    return min(dates) if dates else "na"


def _musicbrainz_release(artist: str, album: str) -> str:
    query = f'release:"{album}" AND artist:"{artist}"'
    url = MUSICBRAINZ_RELEASE + "?" + urllib.parse.urlencode({"query": query, "fmt": "json", "limit": "5"})
    req = urllib.request.Request(url, headers={"User-Agent": f"CURNT/{VERSION} (local-eink-dashboard)"})
    with urllib.request.urlopen(req, timeout=7) as response:
        payload = json.loads(response.read().decode("utf-8"))
    dates = [
        str(x.get("date", ""))[:4]
        for x in payload.get("releases", [])
        if str(x.get("date", ""))[:4].isdigit()
    ]
    return min(dates) if dates else "na"



def _lookup_key(artist: str, title: str, album: str = "") -> tuple[str, str, str, str]:
    artist, title, album = artist.strip(), title.strip(), album.strip()
    lookup = album or title
    key = f"{artist} - {lookup}".lower()
    return artist, title, album, key


def get_release_year_nonblocking(artist: str, title: str, token: str = "", album: str = "") -> str:
    """Use cached data immediately and warm a missing lookup in the background.

    Rendering must never wait on Discogs/MusicBrainz. A later normal render can
    use the warmed cache without introducing an extra presentation trigger.
    """
    artist, title, album, key = _lookup_key(artist, title, album)
    lookup = album or title
    if not artist or not lookup:
        return "na"

    cache = _load_cache()
    cached = cache.get(key)
    if isinstance(cached, str) and cached != "na":
        return cached
    if isinstance(cached, dict):
        value = str(cached.get("value", "na"))
        checked_at = float(cached.get("checked_at", 0) or 0)
        if value != "na":
            return value
        if time.time() - checked_at < NEGATIVE_TTL_SECONDS:
            return "na"

    global _WORKER
    with _PENDING_LOCK:
        if key in _PENDING_LOOKUPS:
            return "na"
        _PENDING_LOOKUPS[key] = (artist, title, token, album)
        if _WORKER is None:
            _WORKER = threading.Thread(target=_warm_pending, name="curnt-release-year", daemon=True)
            try:
                _WORKER.start()
            except RuntimeError:
                _WORKER = None
                _PENDING_LOOKUPS.pop(key, None)
                _LOG.warning("Release-year worker could not start")
    return "na"


def _warm_pending() -> None:
    """Drain the existing serialized lookups with just one transient worker."""
    global _WORKER
    while True:
        with _PENDING_LOCK:
            if not _PENDING_LOOKUPS:
                _WORKER = None
                return
            key = next(iter(_PENDING_LOOKUPS))
            args = _PENDING_LOOKUPS[key]
        try:
            get_release_year(*args)
        except Exception:
            # Keep draining if a malformed cache entry or unexpected error
            # affects a single lookup. Do not log lookup credentials.
            _LOG.warning("Release-year lookup failed")
        finally:
            with _PENDING_LOCK:
                _PENDING_LOOKUPS.pop(key, None)


def get_release_year(artist: str, title: str, token: str = "", album: str = "") -> str:
    artist, title, album, key = _lookup_key(artist, title, album)
    lookup = album or title
    if not artist or not lookup:
        return "na"

    cache = _load_cache()
    cached = cache.get(key)
    if isinstance(cached, str) and cached != "na":
        return cached
    if isinstance(cached, dict):
        value = str(cached.get("value", "na"))
        checked_at = float(cached.get("checked_at", 0) or 0)
        if value != "na":
            return value
        if time.time() - checked_at < NEGATIVE_TTL_SECONDS:
            return "na"

    result = "na"
    try:
        result = _discogs(artist, lookup, token, bool(album))
    except Exception:
        pass
    if result == "na":
        try:
            result = _musicbrainz_release(artist, album) if album else _musicbrainz(artist, title)
        except Exception:
            pass

    cache[key] = result if result != "na" else {"value": "na", "checked_at": int(time.time())}
    _save_cache(cache)
    return result
