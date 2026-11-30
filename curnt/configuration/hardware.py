from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AdapterProfile:
    id: str
    label: str
    interface: str
    reserved_gpio: frozenset[int]


ADAPTER_PROFILES = {
    "waveshare_universal_raw_panel_hat": AdapterProfile(
        id="waveshare_universal_raw_panel_hat",
        label="Waveshare Universal E-Ink Raw Panel Driver HAT (SPI)",
        interface="spi",
        # Union of the Raspberry-Pi BCM pins used by the supported HAT
        # revisions. selected_adapter() narrows this for the chosen revision.
        reserved_gpio=frozenset({8, 10, 11, 17, 18, 24, 25}),
    )
}


def selected_adapter(display: dict[str, Any]) -> AdapterProfile | None:
    adapter_id = str(display.get("adapter", "waveshare_universal_raw_panel_hat"))
    base = ADAPTER_PROFILES.get(adapter_id)
    if base is None:
        return None
    revision = str(display.get("hat_revision", "2.3")).strip()
    if revision == "2.3":
        # Rev2.3: RST=17, BUSY=24, DC=25, PWR=18, CE0=8, MOSI=10, SCLK=11.
        pins = frozenset({8, 10, 11, 17, 18, 24, 25})
    else:
        # Older HATs do not expose the separate Rev2.3 PWR line.
        pins = frozenset({8, 10, 11, 17, 24, 25})
    return AdapterProfile(base.id, f"{base.label} Rev{revision}", base.interface, pins)


def claimed_gpio(config: dict[str, Any]) -> dict[int, list[str]]:
    claims: dict[int, list[str]] = {}

    def add(pin: int, owner: str) -> None:
        claims.setdefault(pin, []).append(owner)

    display = dict(config.get("display", {}))
    adapter = selected_adapter(display)
    if adapter:
        revision = str(display.get("hat_revision", "2.3"))
        for pin in adapter.reserved_gpio:
            add(pin, f"display.adapter:{adapter.id}:rev{revision}")

    lighting = dict(config.get("backlight", {}))
    kind = str(lighting.get("type", "none"))
    if kind in {"cob", "ws2812", "sk6812"}:
        try:
            add(int(lighting.get("gpio", 13 if kind == "cob" else 12)), f"lighting:{kind}")
        except (TypeError, ValueError):
            pass

    input_config = dict(config.get("input", {}))
    if bool(input_config.get("enabled", False)):
        sensors = input_config.get("touch_sensors", [])
        if isinstance(sensors, list):
            for index, sensor in enumerate(sensors):
                if not isinstance(sensor, dict) or not bool(sensor.get("enabled", True)):
                    continue
                try:
                    add(int(sensor.get("gpio")), f"input.touch_sensors[{index}]")
                except (TypeError, ValueError):
                    pass
    return claims


def claimed_gpio_for_node_hardware(hardware: Any) -> dict[int, list[str]]:
    """Return physical GPIO claims for one node-owned hardware definition."""
    return claimed_gpio({
        "display": {
            "adapter": str(getattr(hardware, "adapter", "waveshare_universal_raw_panel_hat")),
            "hat_revision": str(getattr(hardware, "hat_revision", "2.3")),
        },
        "backlight": dict(getattr(hardware, "lighting", {}) or {}),
        "input": {
            "enabled": bool(getattr(hardware, "inputs", []) or []),
            "touch_sensors": [dict(item) for item in (getattr(hardware, "inputs", []) or []) if isinstance(item, dict)],
        },
    })


def node_hardware_gpio_conflicts(hardware: Any) -> dict[int, list[str]]:
    return {pin: owners for pin, owners in claimed_gpio_for_node_hardware(hardware).items() if len(owners) > 1}
