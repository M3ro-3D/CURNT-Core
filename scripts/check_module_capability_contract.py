#!/usr/bin/env python3
"""Regression checks for module-owned runtime capabilities.

Built-in payload relevance and notification source timestamps must be owned by
module definitions. Core rendering must not grow module-id switches again.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from curnt.models import EntityState
from curnt.module_runtime import ModuleRuntimeCatalog
from curnt.modules.manager import ModuleManager
from curnt.modules.registry import builtin_modules, module_definition


def state(entity_id: str, value: str, *, attrs=None, updated: str = "") -> EntityState:
    return EntityState(
        entity_id=entity_id,
        state=value,
        attributes=dict(attrs or {}),
        last_changed=updated,
        last_updated=updated,
    )


def main() -> int:
    now = datetime(2026, 9, 7, 20, 0, tzinfo=timezone.utc)
    config = {
        "modules": {m.id: {"enabled": True, "visibility": ["day"]} for m in builtin_modules()},
        "entities": {"spotify_entity": "media_player.spotify", "nina_1": "binary_sensor.warning"},
    }
    states = {
        "media_player.spotify": state("media_player.spotify", "playing"),
        "binary_sensor.warning": state(
            "binary_sensor.warning", "on", updated="2026-09-07T19:55:00+00:00"
        ),
    }
    manager = ModuleManager.build(builtin_modules(), config["modules"], context_config=config)
    catalog = ModuleRuntimeCatalog(
        data=config,
        states=states,
        now=now,
        view="day",
        design="overview",
        manager=manager,
    )

    spotify = module_definition("spotify")
    assert spotify is not None
    original = type(spotify).overview_has_content
    calls = 0

    def counted(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original(self, *args, **kwargs)

    with patch.object(type(spotify), "overview_has_content", counted):
        assert catalog.builtin_overview_has_content("spotify", config["entities"]) is True
        assert catalog.builtin_overview_has_content("spotify", config["entities"]) is True
    assert calls == 1, f"overview content capability evaluated {calls} times"

    stamp = catalog.builtin_notification_updated_at("warnings", config["entities"])
    assert stamp is not None and stamp.isoformat() == "2026-09-07T19:55:00+00:00"
    assert catalog.builtin_notification_updated_at("weather", config["entities"]) is None

    renderer = (Path(__file__).resolve().parents[1] / "curnt" / "content_renderer.py").read_text(encoding="utf-8")
    relevance = renderer[renderer.index("def _overview_has_content("):renderer.index("def _render_context_for_display(")]
    timestamps = renderer[renderer.index("def _builtin_notification_updated_at("):renderer.index("def _newest_notification(")]
    for module_id in ("weather", "printer", "football", "spotify", "public_transport", "warnings"):
        assert f'module_id == "{module_id}"' not in relevance
        assert f'module_id == "{module_id}"' not in timestamps

    print("module capability contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
