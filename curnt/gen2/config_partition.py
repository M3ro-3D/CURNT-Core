from __future__ import annotations

import copy
from typing import Any

# Master-owned configuration that is scoped to exactly one physical CURNT.
DISPLAY_CONFIG_ROOTS = {
    "display_design", "curnt_mode", "typography", "modules", "ventilation",
    "public_transport", "wifi_qr", "spotify", "custom_modules", "entities", "views",
    "notifications", "printer", "football", "nerd_mode", "overview",
}

# Physical/identity roots never belong to GlobalConfig either.
NON_GLOBAL_ROOTS = DISPLAY_CONFIG_ROOTS | {"device", "display", "backlight", "input", "power"}


def display_config_from_effective(data: dict[str, Any]) -> dict[str, Any]:
    """Extract master-owned per-device behaviour, never physical hardware."""
    result = {key: copy.deepcopy(data[key]) for key in DISPLAY_CONFIG_ROOTS if key in data}

    display = dict(data.get("display", {}))
    desired_display_keys = {
        "enabled", "refresh_interval_seconds", "night_start", "night_end",
        "night_weekend_start", "night_weekend_end",
        "night_text", "leds_disabled_in_night_mode", "preview_directory", "visible_width_pixels",
    }
    desired_display = {
        key: copy.deepcopy(display[key])
        for key in desired_display_keys
        if key in display
    }
    if desired_display:
        result["display"] = desired_display

    backlight = dict(data.get("backlight", {}))
    desired_light = {
        key: copy.deepcopy(value)
        for key, value in backlight.items()
        if key not in {
            "type", "gpio", "led_count", "pixel_order", "segments", "effects", "external_power",
        }
    }
    if desired_light:
        result["backlight"] = desired_light

    input_cfg = dict(data.get("input", {}))
    semantic_input: dict[str, Any] = {}
    action_map: dict[str, dict[str, str]] = {}
    sensors = input_cfg.get("touch_sensors", [])
    if isinstance(sensors, list):
        for item in sensors:
            if not isinstance(item, dict):
                continue
            input_id = str(item.get("id", "")).strip()
            actions = item.get("actions", {})
            if input_id and isinstance(actions, dict):
                action_map[input_id] = {
                    str(gesture): str(action)
                    for gesture, action in actions.items()
                    if str(action).strip()
                }
    explicit = input_cfg.get("actions", {})
    if isinstance(explicit, dict):
        for input_id, actions in explicit.items():
            if str(input_id).strip() and isinstance(actions, dict):
                action_map.setdefault(str(input_id), {}).update({
                    str(gesture): str(action) for gesture, action in actions.items()
                    if isinstance(action, str) and action.strip()
                })
    if action_map:
        semantic_input["actions"] = action_map
    if semantic_input:
        result["input"] = semantic_input
    return result


def global_config_only(data: dict[str, Any]) -> dict[str, Any]:
    """Return an isolated GlobalConfig without copying discarded display roots.

    The previous implementation deep-copied the complete effective config and
    then removed every per-display/physical root.  On a module-heavy setup that
    meant cloning the largest sections only to throw them away immediately.
    Copy only the roots that can actually survive the partition.
    """
    return {
        key: copy.deepcopy(value)
        for key, value in data.items()
        if key not in NON_GLOBAL_ROOTS
    }


def _toml_root(line: str) -> str:
    stripped = line.strip()
    if not stripped.startswith("["):
        return ""
    return stripped.lstrip("[").rstrip("]").split(".", 1)[0].strip()


def global_toml_only(text: str) -> str:
    """Filter a validated materialized TOML document down to GlobalConfig."""
    out: list[str] = []
    current: list[str] = []
    current_root = ""

    def flush() -> None:
        nonlocal current
        if not current:
            return
        if not current_root or current_root not in NON_GLOBAL_ROOTS:
            if out and out[-1] != "":
                out.append("")
            out.extend(current)
        current = []

    for line in text.splitlines():
        root = _toml_root(line)
        if root:
            flush()
            current_root = root
            current = [line]
        else:
            current.append(line)
    flush()
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"
