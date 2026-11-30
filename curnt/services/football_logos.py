from __future__ import annotations

from io import BytesIO
import hashlib
import os
from pathlib import Path
import urllib.request

from PIL import Image

from curnt.version import VERSION


def _cache_directory() -> Path:
    private_config = Path(os.environ.get("CURNT_PRIVATE_CONFIG", "/opt/curnt/private/config.toml"))
    return Path(os.environ.get("CURNT_FOOTBALL_LOGO_CACHE", str(private_config.with_name("football_logos"))))


def load_football_logo(url: str):
    """Load a Team Tracker logo using one cache shared by runtime and web preview."""
    if not url or not str(url).startswith(("http://", "https://")):
        return None
    cache_dir = _cache_directory()
    cache_dir.mkdir(parents=True, exist_ok=True)
    filename = hashlib.sha256(str(url).encode("utf-8")).hexdigest() + ".png"
    path = cache_dir / filename
    try:
        if path.exists():
            with Image.open(path) as cached:
                return cached.convert("RGBA")
        req = urllib.request.Request(str(url), headers={"User-Agent": f"CURNT/{VERSION}"})
        with urllib.request.urlopen(req, timeout=6) as response:
            payload = response.read(2_000_000)
        with Image.open(BytesIO(payload)) as source:
            image = source.convert("RGBA")
        image.save(path, format="PNG")
        return image
    except Exception:
        return None
