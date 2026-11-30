#!/usr/bin/env python3
"""Regression checks for the structured per-frame RenderContext."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from curnt.content_renderer import RenderServices, _render_context_for_display
from curnt.models import EntityState


def main() -> int:
    cfg = {
        "local": {"timezone": "Europe/Berlin", "language": "de"},
        "display_design": {"mode": "overview"},
        "views": {"day": {"enabled": True, "max_visible_modules": 3, "show_time": False}},
        "modules": {
            "weather": {"enabled": True, "visibility": ["day"], "outputs": ["overview", "curnt"]},
            "warnings": {"enabled": False}, "printer": {"enabled": False},
            "football": {"enabled": False}, "spotify": {"enabled": False},
            "public_transport": {"enabled": False},
        },
        "entities": {"temperature": "sensor.temp"},
        "ventilation": {"enabled": True},
        "printer": {"provider": "bambu_lab", "display_name": "A1", "material_entities": ["sensor.ams_1"]},
        "public_transport": {"max_destination_length": 18},
        "curnt_mode": {"left_action": "weather"},
        "input": {"hardware_inputs": [{"id": "left_touch", "enabled": True}]},
    }
    states = {"sensor.temp": EntityState(entity_id="sensor.temp", state="21", attributes={})}
    context, _manager = _render_context_for_display(
        cfg, states, view="day", now=datetime(2026, 9, 7, 12, 0, tzinfo=ZoneInfo("Europe/Berlin")),
        services=RenderServices(active_override="weather"),
    )
    assert dict(context.entities) == {"temperature": "sensor.temp"}
    assert not any(str(key).startswith("_") for key in context.entities)
    assert context.timezone == "Europe/Berlin"
    assert context.printer_provider == "bambu_lab"
    assert context.printer_display_name == "A1"
    assert context.printer_material_entities == ("sensor.ams_1",)
    assert context.public_transport_config["max_destination_length"] == 18
    assert context.day_show_time is False
    assert context.active_override == "weather"
    assert context.touch_sides == ("left",)

    root = Path(__file__).resolve().parents[1]
    active_files = [
        root / "curnt" / "content_renderer.py",
        root / "curnt" / "screens" / "common.py",
        root / "curnt" / "screens" / "day.py",
        root / "curnt" / "screens" / "morning.py",
        root / "curnt" / "screens" / "evening.py",
        root / "curnt" / "screens" / "curnt_mode.py",
        root / "curnt" / "services" / "data.py",
        root / "curnt" / "modules" / "weather.py",
        root / "curnt" / "modules" / "public_transport" / "service.py",
    ]
    banned = (
        '"_timezone"', '"_module_', '"_printer_provider"',
        '"_printer_material_entities"', '"_ventilation_config"',
        '"_public_transport_config"', '"_weather_hourly_forecast"',
        '"_overview_selected_ids"', '"_overview_custom_ids"',
        '"_overview_notification"', '"_day_show_time"',
        '"_active_override"', '"_touch_sides"',
    )
    for path in active_files:
        text = path.read_text(encoding="utf-8")
        for token in banned:
            assert token not in text, f"legacy render pseudo-field {token} remains in {path.name}"

    print("render context contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
