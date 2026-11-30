#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from curnt.lighting.intents import (
    LightingIntent,
    ha_baseline_intent,
    night_blackout_intent,
    off_intent,
    overview_event_intent,
    resolve_lighting_intents,
    temporary_intent,
)
from curnt.models import EntityState


def main() -> int:
    now = datetime(2026, 9, 7, 21, 0, tzinfo=ZoneInfo("Europe/Berlin"))
    config = {
        "display_design": {"mode": "overview"},
        "display": {"night_start": "23:00", "night_end": "06:00", "leds_disabled_in_night_mode": True},
        "overview": {
            "refresh_mode": "event",
            "refresh_event_entity": "binary_sensor.motion",
            "refresh_event_edge": "activation",
            "event_light_enabled": True,
            "event_light_start": "06:00",
            "event_light_end": "23:00",
        },
        "backlight": {"logical_brightness": 40, "baseline_led_pattern": "corners"},
    }
    states = {"binary_sensor.motion": EntityState("binary_sensor.motion", "on")}

    event = overview_event_intent(config, states, now, night_active=False)
    assert event is not None and event.owner == "overview_event"
    assert event.command["brightness"] == 40
    assert event.command["baseline_led_pattern"] == "corners"

    # Event/motion activation controls only whether baseline lighting is active.
    # Its brightness must follow the durable user dimmer, not the static config.
    dimmed_event = overview_event_intent(
        config, states, now, night_active=False, baseline_brightness=12.0
    )
    assert dimmed_event is not None
    assert dimmed_event.command["brightness"] == 12.0
    assert dimmed_event.command["baseline_led_pattern"] == "corners"

    baseline = ha_baseline_intent(config, 65)
    assert baseline is not None
    resolved = resolve_lighting_intents(event, baseline, off_intent())
    assert resolved.owner == "overview_event", resolved

    temp = temporary_intent({"command": "solid", "brightness": 60})
    resolved = resolve_lighting_intents(temp, event, baseline, off_intent())
    assert resolved.owner == "temporary"
    assert resolved.command.get("_skip_presentation_transition") is True

    night_now = datetime(2026, 9, 7, 23, 30, tzinfo=ZoneInfo("Europe/Berlin"))
    night = night_blackout_intent(config, night_now)
    assert night is not None and night.priority > temp.priority
    assert resolve_lighting_intents(night, temp, event, baseline).owner == "night_blackout"

    # Equal priority must keep caller order to avoid creating a second hidden tie-break contract.
    first = LightingIntent("first", 500, {"command": "off"})
    second = LightingIntent("second", 500, {"command": "off"})
    assert resolve_lighting_intents(first, second).owner == "first"

    print("✓ Lighting-Intent-Vertrag: night > temporary > presentation/notification > event > HA baseline > off.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
