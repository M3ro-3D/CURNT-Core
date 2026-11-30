#!/usr/bin/env python3
"""Regression checks for the per-frame module runtime catalog.

This script is intentionally small enough to run during release verification.
It proves pixel/selection parity for the shared-vs-standalone path and verifies
that expensive eligibility work is memoized within one frame.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from curnt.content_renderer import RenderServices, render_image
from curnt.evaluation_context import EvaluationContext
from curnt.models import EntityState
from curnt.module_sdk.validator import validate_module_directory
from curnt.presentation_runtime import (
    module_runtime_catalog_for_config,
    select_runtime_presentation,
)
import curnt.module_runtime as module_runtime


def _config() -> dict:
    return {
        "local": {"timezone": "Europe/Berlin", "language": "de"},
        "display": {"night_start": "00:00", "night_end": "00:00"},
        "display_design": {"mode": "overview"},
        "views": {
            "day": {"enabled": True, "max_visible_modules": 3},
            "morning": {"enabled": False},
            "evening": {"enabled": False},
        },
        "modules": {
            "weather": {"enabled": True, "visibility": ["day"], "outputs": ["overview", "curnt"]},
            "warnings": {"enabled": False},
            "printer": {"enabled": False},
            "football": {"enabled": False},
            "spotify": {"enabled": False},
            "public_transport": {"enabled": False},
        },
        "entities": {"temperature": "sensor.temp"},
        "typography": {},
    }


def _render(shared: bool) -> tuple[str, str, str]:
    cfg = _config()
    states = {"sensor.temp": EntityState(entity_id="sensor.temp", state="21.4", attributes={})}
    now = datetime(2026, 9, 7, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
    catalog = module_runtime_catalog_for_config(cfg, states, now=now) if shared else None
    selection, view = select_runtime_presentation(cfg, states, now=now, runtime_catalog=catalog)
    kind = selection.request.kind if selection else view
    evaluation = (
        EvaluationContext.for_frame(cfg, states, now=now)
        if shared else None
    )
    image = render_image(
        cfg, states, kind=kind, view=view, now=now,
        services=RenderServices(evaluation_context=evaluation),
    )
    return view, kind, hashlib.sha256(image.tobytes()).hexdigest()


def main() -> None:
    standalone = _render(False)
    shared = _render(True)
    assert shared == standalone, (standalone, shared)

    example = Path(__file__).resolve().parents[1] / "examples" / "modules" / "example_temperature"
    result = validate_module_directory(example)
    assert result.valid and result.manifest is not None
    manifest = result.manifest
    cfg = _config()
    cfg["custom_modules"] = {
        manifest.id: {"enabled": True, "temperature_entity": "sensor.temp", "visibility": ["day"]}
    }
    states = {"sensor.temp": EntityState(entity_id="sensor.temp", state="21.4", attributes={})}
    now = datetime(2026, 9, 7, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
    catalog = module_runtime_catalog_for_config(
        cfg, states, now=now, custom_manifests=(manifest,), custom_configs=cfg["custom_modules"]
    )

    calls = 0
    original = module_runtime.custom_module_is_eligible

    def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    module_runtime.custom_module_is_eligible = counted
    try:
        first = catalog.custom_visual_eligible(manifest.id)
        second = catalog.custom_visual_eligible(manifest.id)
    finally:
        module_runtime.custom_module_is_eligible = original
    assert first == second
    assert calls == 1, f"custom visual eligibility evaluated {calls} times"

    print("module runtime contract: OK")


if __name__ == "__main__":
    main()
