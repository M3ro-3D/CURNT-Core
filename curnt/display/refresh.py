from __future__ import annotations

from datetime import datetime
from typing import Any

from curnt.display.profiles import PANEL_PROFILES

DEFAULT_REFRESH_SECONDS = 300
DEFAULT_MINIMUM_REFRESH_SECONDS = 180
MAX_REFRESH_SECONDS = 3600


def _panel_profile(panel: str):
    return PANEL_PROFILES.get(str(panel).strip())


def panel_minimum_refresh_seconds(panel: str) -> int:
    profile = _panel_profile(panel)
    return int(profile.minimum_refresh_seconds if profile is not None else DEFAULT_MINIMUM_REFRESH_SECONDS)


def panel_default_refresh_seconds(panel: str) -> int:
    profile = _panel_profile(panel)
    return int(profile.default_refresh_seconds if profile is not None else DEFAULT_REFRESH_SECONDS)


def configured_refresh_seconds(display: dict[str, Any], panel: str) -> int:
    """Return the master-owned regular Overview cadence for one display.

    Cadence is desired-state timing. Physical waveform/full-vs-fast policy is
    exclusively node/display-owned.
    """
    minimum = panel_minimum_refresh_seconds(panel)
    default = panel_default_refresh_seconds(panel)
    raw = display.get("refresh_interval_seconds", default)
    try:
        seconds = int(raw)
    except (TypeError, ValueError):
        seconds = default
    return max(minimum, min(MAX_REFRESH_SECONDS, seconds))


def wall_slot_id(now: datetime, interval_seconds: int) -> int:
    """Stable identifier for the current fixed cadence slot."""
    return int(now.timestamp()) // max(1, int(interval_seconds))


def next_wall_slot_boundary(now: datetime, interval_seconds: int) -> datetime:
    """Return the next boundary of the same wall-slot clock used by schedulers.

    ``wall_slot_id`` is the cadence authority for remote/module and Overview
    scheduling.  RefreshGate must use that exact clock too; reimplementing the
    boundary with minute modulo arithmetic diverges for valid cadences such as
    seven minutes.
    """
    seconds = max(1, int(interval_seconds))
    timestamp = now.timestamp()
    current_slot = int(timestamp) // seconds
    boundary_timestamp = current_slot * seconds
    if timestamp == boundary_timestamp:
        return now.replace(microsecond=0)
    return datetime.fromtimestamp((current_slot + 1) * seconds, tz=now.tzinfo)
