#!/usr/bin/env python3
from __future__ import annotations
import tempfile
from pathlib import Path
from types import SimpleNamespace
from curnt.gen2.state import Generation2Store
from curnt.module_defaults import apply_module_defaults, learn_module_defaults, compact_display_overrides, portable_display_profile
from curnt.configuration.migration import migrate_config
from curnt.gen2.context import build_display_context
from curnt.module_sdk.config_store import migrate_module_config


def main() -> int:
    fields=(SimpleNamespace(key="temp_entity"), SimpleNamespace(key="room_entity"))
    manifest=SimpleNamespace(id="demo_module", config_fields=fields)
    first={"entities":{"temperature":"sensor.outside"},"custom_modules":{"demo_module":{"enabled":True,"temp_entity":"sensor.a"}},"display":{"enabled":False,"night_start":"23:00"}}
    defaults=learn_module_defaults({}, first, (manifest,))
    assert defaults["entities"]["temperature"] == "sensor.outside"
    assert defaults["custom_modules"]["demo_module"]["temp_entity"] == "sensor.a"
    second=apply_module_defaults({"custom_modules":{"demo_module":{"enabled":True}}}, defaults)
    ctx=build_display_context(device_id="x",global_config={},display_config={"custom_modules":{"demo_module":{"enabled":True}}},capabilities={"display":{"panel":"waveshare_7in5_v2","width":800,"height":480}},module_defaults=defaults)
    assert ctx.config["entities"]["temperature"] == "sensor.outside"
    assert second["entities"]["temperature"] == "sensor.outside"
    assert second["custom_modules"]["demo_module"]["temp_entity"] == "sensor.a"
    overridden=apply_module_defaults({"entities":{"temperature":"sensor.inside"},"custom_modules":{"demo_module":{"temp_entity":"sensor.b"}}}, defaults)
    assert overridden["entities"]["temperature"] == "sensor.inside"
    assert overridden["custom_modules"]["demo_module"]["temp_entity"] == "sensor.b"
    compact=compact_display_overrides(second, defaults, (manifest,))
    assert "entities" not in compact
    assert "temp_entity" not in compact["custom_modules"]["demo_module"]
    profile=portable_display_profile(first,(manifest,))
    assert "entities" not in profile
    assert "enabled" not in profile["display"]
    assert "temp_entity" not in profile["custom_modules"]["demo_module"]
    assert profile["custom_modules"]["demo_module"]["enabled"] is True
    module_migrated,_=migrate_module_config(SimpleNamespace(config_fields=(SimpleNamespace(key="temp_entity",default="sensor.manifest"),),auto_foreground_default=False,live_capable=False), {}, {"temp_entity":"sensor.cluster"})
    assert "temp_entity" not in module_migrated
    migrated=migrate_config({"views":{"day":{"show_datetime":False}}})
    assert migrated["views"]["day"]["show_time"] is False
    assert "show_datetime" not in migrated["views"]["day"]
    with tempfile.TemporaryDirectory() as d:
        store=Generation2Store(Path(d)); store.save_module_defaults(defaults)
        assert store.load_module_defaults()==defaults
    print("0.6.16rc1 provisioning/defaults contract: OK")
    return 0
if __name__ == "__main__": raise SystemExit(main())
