from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from curnt.gen2.capabilities import NodeCapabilities
import copy


# Physical facts never belong to the master's DisplayConfig. These paths are
# overlaid only in RAM from the node's advertised capabilities.
PHYSICAL_DISPLAY_KEYS = {"adapter", "panel", "orientation", "hat_revision", "refresh_policy", "full_refresh_driver"}


@dataclass(frozen=True)
class DisplayContext:
    device_id: str
    config: dict[str, Any]
    capabilities: dict[str, Any]
    live_data: dict[str, Any]


def merge_config(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_config(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def build_display_context(
    *,
    device_id: str,
    global_config: dict[str, Any],
    display_config: dict[str, Any],
    capabilities: dict[str, Any],
    live_data: dict[str, Any] | None = None,
    module_defaults: dict[str, Any] | None = None,
) -> DisplayContext:
    """Build the only effective configuration, in RAM.

    Master-owned global/display choices are merged first. Node-owned physical
    capabilities win only for physical facts. No result is persisted.
    """
    from curnt.module_defaults import apply_module_defaults
    display_config = apply_module_defaults(display_config, module_defaults)
    effective = merge_config(global_config, display_config)
    # Normalize current per-display contracts in RAM as well. DisplayConfig is
    # intentionally stored separately from config.toml, so runtime migrations
    # must apply after the two master-owned sources are merged.
    from curnt.configuration.migration import migrate_config
    effective = migrate_config(effective)
    capability_view = NodeCapabilities.from_raw(capabilities)
    display_caps = capability_view.display.raw
    display = effective.setdefault("display", {})
    for key in PHYSICAL_DISPLAY_KEYS:
        if key in display_caps and display_caps[key] not in {None, ""}:
            display[key] = copy.deepcopy(display_caps[key])

    lighting_caps = capability_view.lighting.raw
    if lighting_caps:
        lighting = effective.setdefault("backlight", {})
        for key in ("type", "gpio", "led_count", "pixel_order", "segments", "effects", "external_power"):
            if key in lighting_caps:
                lighting[key] = copy.deepcopy(lighting_caps[key])
        lighting["hardware_present"] = bool(lighting_caps.get("present", False))
        lighting["addressable"] = bool(lighting_caps.get("addressable", False))

    input_caps = capability_view.input.raw
    if input_caps:
        effective.setdefault("input", {})["hardware_inputs"] = copy.deepcopy(input_caps.get("inputs", []))

    return DisplayContext(
        device_id=str(device_id),
        config=effective,
        capabilities=copy.deepcopy(capabilities),
        live_data=copy.deepcopy(live_data or {}),
    )


def build_local_display_context(store, base_config: dict[str, Any]) -> tuple[DisplayContext, Any, Any]:
    """Build the local CURNT context from the four Gen-2 owners.

    `config.toml` may contain public defaults for display fields, but those are
    never physical truth.  Local NodeHardware supplies physical facts and the
    local per-device DisplayConfig supplies presentation/behaviour.
    """
    from curnt.gen2.config_partition import global_config_only

    identity, hardware, _, _ = store.require_node()
    role = store.local_role()
    if role in {"satellite", "standby"}:
        display_config = {}
    else:
        display_config = store.require_display_config(identity.device_id)
    context = build_display_context(
        device_id=identity.device_id,
        global_config=global_config_only(base_config),
        display_config=display_config,
        capabilities=hardware.capabilities(),
        module_defaults=store.load_module_defaults(),
    )
    return context, identity, hardware


def local_effective_data(config) -> dict[str, Any]:
    """Return the local effective config without persisting a merged copy."""
    from pathlib import Path
    from curnt.gen2.state import Generation2Store

    store = Generation2Store(Path(str(config.path)).parent)
    context, _, _ = build_local_display_context(store, config.data)
    return context.config
