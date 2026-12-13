from __future__ import annotations

from datetime import datetime, time as clock_time
from typing import Any, Mapping

from curnt.models import EntityState

VALID_OVERVIEW_REFRESH_MODES = {"time", "event", "time_and_event"}
VALID_OVERVIEW_EVENT_EDGES = {"activation", "deactivation", "change"}
OVERVIEW_EVENT_DEPENDENCY = "__overview_refresh_event__"


def overview_refresh_config(config: dict[str, Any]) -> dict[str, Any]:
    raw = config.get("overview", {})
    return dict(raw) if isinstance(raw, dict) else {}


def overview_refresh_mode(config: dict[str, Any]) -> str:
    value = str(overview_refresh_config(config).get("refresh_mode", "time")).strip().lower()
    return value if value in VALID_OVERVIEW_REFRESH_MODES else "time"


def overview_time_enabled(config: dict[str, Any]) -> bool:
    return overview_refresh_mode(config) in {"time", "time_and_event"}


def overview_event_enabled(config: dict[str, Any]) -> bool:
    return overview_refresh_mode(config) in {"event", "time_and_event"}


def overview_event_entity(config: dict[str, Any]) -> str:
    return str(overview_refresh_config(config).get("refresh_event_entity", "") or "").strip()


def overview_event_light_enabled(config: dict[str, Any]) -> bool:
    return bool(overview_refresh_config(config).get("event_light_enabled", False))


def overview_event_light_start(config: dict[str, Any]) -> clock_time:
    raw = str(overview_refresh_config(config).get("event_light_start", "06:00") or "06:00").strip()
    try:
        return clock_time.fromisoformat(raw)
    except ValueError:
        return clock_time(6, 0)


def overview_event_light_end(config: dict[str, Any]) -> clock_time:
    raw = str(overview_refresh_config(config).get("event_light_end", "23:00") or "23:00").strip()
    try:
        return clock_time.fromisoformat(raw)
    except ValueError:
        return clock_time(23, 0)


def overview_event_light_time_active(config: dict[str, Any], now: datetime) -> bool:
    start = overview_event_light_start(config)
    end = overview_event_light_end(config)
    current = now.time().replace(tzinfo=None)
    # The checkbox owns enable/disable. Equal times therefore intentionally
    # mean an all-day window rather than another hidden disable switch.
    if start == end:
        return True
    if start < end:
        return start <= current < end
    return current >= start or current < end


def overview_event_light_active(
    config: dict[str, Any], states: Mapping[str, EntityState], now: datetime, *, night_active: bool = False
) -> bool:
    """Return whether the shared HA event entity currently owns baseline light.

    Lighting follows the selected event entity's active ``on`` level, not the
    event-refresh cooldown. This keeps presence lighting responsive while E-Ink
    writes remain rate limited independently. The active night presentation is
    an unconditional veto for this owner.
    """
    design = str(dict(config.get("display_design", {})).get("mode", "overview")).strip().lower()
    if design not in {"overview", "curnt"}:
        return False
    # CURNT Mode is already change-driven; its light must not depend on
    # the stored Overview refresh mode. Preserve the existing Overview rule.
    if night_active or not overview_event_light_enabled(config) or (design == "overview" and not overview_event_enabled(config)):
        return False
    entity_id = overview_event_entity(config)
    entity = states.get(entity_id) if entity_id else None
    return _state(entity) == "on"


def overview_event_edge(config: dict[str, Any]) -> str:
    value = str(overview_refresh_config(config).get("refresh_event_edge", "activation")).strip().lower()
    return value if value in VALID_OVERVIEW_EVENT_EDGES else "activation"


def _state(value: EntityState | None) -> str:
    return str(value.state if value is not None else "").strip().lower()


def overview_event_matches(config: dict[str, Any], old: EntityState | None, new: EntityState) -> bool:
    """Return whether one HA state_changed event owns an Overview refresh.

    The event contract is deliberately independent from module eligibility and
    trigger semantics: this setting only says *when to recompute the Overview*.
    Physical E-Paper minimum intervals and framebuffer de-duplication remain
    later output gates.
    """
    if not overview_event_enabled(config):
        return False
    entity_id = overview_event_entity(config)
    if not entity_id or str(new.entity_id) != entity_id:
        return False

    before = _state(old)
    after = _state(new)
    edge = overview_event_edge(config)
    if edge == "change":
        # Home Assistant may emit state_changed for attribute-only changes. The
        # user-facing option says Zustandsänderung, so only the state string owns
        # this trigger; attributes stay module data and do not create motion-like
        # refresh storms.
        return old is None or before != after
    if edge == "activation":
        return after == "on" and before != "on"
    if edge == "deactivation":
        return before == "on" and after != "on"
    return False


def overview_event_repeat_active(config: dict[str, Any], states: Mapping[str, EntityState]) -> bool:
    """Return whether an activation-owned Overview clock is still active.

    For the common motion/presence use case the existing display refresh
    interval doubles as both event cooldown and repeat interval while the
    selected binary sensor remains ``on``. Other edge modes still use the
    same interval as a cooldown, but they do not create a level-triggered
    repeat because there is no unambiguous active level to own.
    """
    if not overview_event_enabled(config) or overview_event_edge(config) != "activation":
        return False
    entity_id = overview_event_entity(config)
    entity = states.get(entity_id) if entity_id else None
    return _state(entity) == "on"
