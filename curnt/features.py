from __future__ import annotations
from typing import Mapping, Any

HA_MODULE_IDS = frozenset({"weather", "public_transport", "football", "warnings", "printer", "spotify"})


def home_assistant_enabled(data: Mapping[str, Any] | None) -> bool:
    """Whether this CURNT installation uses Home Assistant.

    Backwards compatibility is intentional: configurations created before the
    feature flag existed are full/HA installations and therefore default True.
    """
    raw = dict(data or {})
    features = raw.get("features", {})
    if not isinstance(features, Mapping):
        return True
    return bool(features.get("home_assistant", True))


def spotify_direct_enabled(data: Mapping[str, Any] | None) -> bool:
    return str(dict((data or {}).get("spotify", {}) or {}).get("provider", "spotify")) == "spotify_direct"


def installation_profile(data: Mapping[str, Any] | None) -> str:
    return "home_assistant" if home_assistant_enabled(data) else "meshcore"
