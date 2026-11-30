from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WifiQrConfig:
    enabled: bool
    ssid: str
    password: str
    security: str
    hidden: bool
    visibility_seconds: int


def load_wifi_qr_config(data: dict[str, Any]) -> WifiQrConfig:
    raw = dict(data.get("wifi_qr", {}))
    return WifiQrConfig(
        enabled=bool(raw.get("enabled", False)),
        ssid=str(raw.get("ssid", "")).strip(),
        password=str(raw.get("password", "")),
        security=str(raw.get("security", "WPA")).upper(),
        hidden=bool(raw.get("hidden", False)),
        visibility_seconds=max(180, min(300, int(raw.get("visibility_seconds", 180)))),
    )


def _escape(value: str) -> str:
    result = str(value)
    for character in ("\\", ";", ",", ":", '"'):
        result = result.replace(character, "\\" + character)
    return result


def wifi_payload(config: WifiQrConfig) -> str:
    security = "nopass" if config.security == "OPEN" else config.security
    return (
        f"WIFI:T:{security};S:{_escape(config.ssid)};"
        f"P:{_escape(config.password) if security != 'nopass' else ''};"
        f"H:{str(config.hidden).lower()};;"
    )


def is_ready(config: WifiQrConfig) -> bool:
    if not config.enabled or not config.ssid:
        return False
    if config.security == "OPEN":
        return True
    return bool(config.password)
