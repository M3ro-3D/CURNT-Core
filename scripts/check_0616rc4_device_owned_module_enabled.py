#!/usr/bin/env python3
"""Regression for device-owned declarative-module enabled state."""
from types import SimpleNamespace
from curnt.module_defaults import apply_module_defaults, compact_display_overrides, learn_module_defaults
from curnt.module_sdk.config_store import load_module_configs, replace_module_config

manifest = SimpleNamespace(id="f1_next_race", config_fields=(SimpleNamespace(key="next_race_entity"),))

# Historical/prerelease poison must never make runtime state inheritable.
poisoned_defaults = {"custom_modules": {"f1_next_race": {
    "enabled": True,
    "auto_foreground": True,
    "live_enabled": True,
    "next_race_entity": "sensor.f1_next_race",
}}}
effective = apply_module_defaults({"custom_modules": {"f1_next_race": {}}}, poisoned_defaults)
f1 = load_module_configs(effective)["f1_next_race"]
assert "enabled" not in f1
assert "auto_foreground" not in f1
assert "live_enabled" not in f1
assert f1["next_race_entity"] == "sensor.f1_next_race"

# A complete Display form's switch is persisted as per-device truth.
display = effective
cfg = dict(load_module_configs(display).get("f1_next_race", {}))
cfg["enabled"] = True
replace_module_config(display, "f1_next_race", cfg)
compact = compact_display_overrides(display, poisoned_defaults, (manifest,))
f1 = load_module_configs(compact)["f1_next_race"]
assert f1["enabled"] is True
assert "next_race_entity" not in f1

# Learning new defaults must never learn runtime state.
learned = learn_module_defaults({}, {"custom_modules": {"f1_next_race": {
    "enabled": True, "auto_foreground": True, "next_race_entity": "sensor.other"
}}}, (manifest,))
assert learned["custom_modules"]["f1_next_race"] == {"next_race_entity": "sensor.other"}
print("rc4 device-owned custom-module enabled contract: OK")

# Persistence verification must compare against canonical post-compaction state.
from pathlib import Path
webctx = Path('curnt/web_context.py').read_text(encoding='utf-8')
post = Path('curnt/web_post_system.py').read_text(encoding='utf-8')
assert 'def save_display_config(config_path: Path, base_data: dict[str, Any], current_device_id: str, display_config: dict[str, Any]) -> dict[str, Any]:' in webctx
assert 'return display_config' in webctx
assert 'canonical_display_cfg = save_display_config(' in post
assert 'persisted_display != canonical_display_cfg' in post
