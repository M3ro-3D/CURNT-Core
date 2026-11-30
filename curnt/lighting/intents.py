from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from curnt.overview_refresh import overview_event_light_active
from curnt.time_windows import night_window_status
from curnt.lighting.patterns import normalize_baseline_led_pattern


@dataclass(frozen=True)
class LightingIntent:
    """One semantic owner of runtime lighting.

    Intents are deliberately tiny and transport-neutral.  They describe *who*
    owns the light and the command that should win; local and remote adapters
    remain responsible for applying/serializing the command to their hardware.
    """

    owner: str
    priority: int
    command: Mapping[str, Any]


def resolve_lighting_intents(*intents: LightingIntent | None) -> LightingIntent:
    """Return the highest-priority non-null runtime lighting owner.

    Equal-priority intents preserve call order.  This lets callers express an
    existing tie-break without another side table while all cross-owner
    precedence lives in one generic resolver.
    """

    candidates = [(index, intent) for index, intent in enumerate(intents) if intent is not None]
    if not candidates:
        return LightingIntent("off", 0, {"command": "off"})
    return max(candidates, key=lambda item: (item[1].priority, -item[0]))[1]


def baseline_pattern(config: Mapping[str, Any]) -> str:
    backlight = dict(config.get("backlight", {})) if isinstance(config, Mapping) else {}
    return normalize_baseline_led_pattern(backlight.get("baseline_led_pattern"))


def night_blackout_intent(config: Mapping[str, Any], now: datetime) -> LightingIntent | None:
    display = dict(config.get("display", {})) if isinstance(config, Mapping) else {}
    if bool(display.get("leds_disabled_in_night_mode", False)) and night_window_status(config, now).active:
        return LightingIntent("night_blackout", 1000, {"command": "off", "_sync_key": "night-leds-off"})
    return None


def overview_event_intent(
    config: Mapping[str, Any],
    states: Mapping[str, Any],
    now: datetime,
    *,
    night_active: bool | None = None,
    baseline_brightness: float | None = None,
) -> LightingIntent | None:
    active_night = night_window_status(config, now).active if night_active is None else bool(night_active)
    if not overview_event_light_active(config, states, now, night_active=active_night):
        return None
    backlight = dict(config.get("backlight", {})) if isinstance(config, Mapping) else {}
    source_brightness = (
        baseline_brightness
        if baseline_brightness is not None
        else backlight.get("logical_brightness", backlight.get("report_brightness", 40))
    )
    brightness = max(0.0, min(100.0, float(source_brightness or 0.0)))
    if brightness <= 0:
        return None
    return LightingIntent(
        "overview_event",
        300,
        {
            "command": "solid",
            "brightness": brightness,
            "baseline_led_pattern": baseline_pattern(config),
            "_sync_key": f"overview_event_light|{brightness:.3f}",
        },
    )


def ha_baseline_intent(config: Mapping[str, Any], brightness: float) -> LightingIntent | None:
    value = max(0.0, min(100.0, float(brightness or 0.0)))
    if value <= 0:
        return None
    return LightingIntent(
        "ha_baseline",
        200,
        {
            "command": "solid",
            "brightness": value,
            "baseline_led_pattern": baseline_pattern(config),
        },
    )


def notification_intent(config: Mapping[str, Any]) -> LightingIntent | None:
    backlight = dict(config.get("backlight", {})) if isinstance(config, Mapping) else {}
    brightness = max(0.0, min(100.0, float(backlight.get("report_brightness", 40) or 40)))
    if brightness <= 0:
        return None
    return LightingIntent("notification", 700, {"command": "solid", "brightness": brightness})


def presentation_effect_intent(command: Mapping[str, Any], *, owner: str = "presentation") -> LightingIntent:
    return LightingIntent(owner, 800, dict(command))


def temporary_intent(command: Mapping[str, Any]) -> LightingIntent:
    data = dict(command)
    data["_skip_presentation_transition"] = True
    return LightingIntent("temporary", 900, data)


def off_intent() -> LightingIntent:
    return LightingIntent("off", 0, {"command": "off"})
