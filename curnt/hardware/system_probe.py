from __future__ import annotations

import importlib.util
import platform
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from curnt.configuration.hardware import claimed_gpio
from curnt.display.profiles import PANEL_PROFILES
from curnt.hardware.platform import platform_id, supports_local_pi_hardware


@dataclass(frozen=True)
class CheckResult:
    id: str
    label: str
    state: str
    detail: str


@dataclass
class SystemStatus:
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return all(item.state != "error" for item in self.checks)

    def add(self, id: str, label: str, state: str, detail: str) -> None:
        self.checks.append(CheckResult(id, label, state, detail))

    def as_dict(self) -> dict[str, Any]:
        return {"ready": self.ready, "checks": [item.__dict__ for item in self.checks]}


class SystemProbe:
    def __init__(self, root: Path = Path("/opt/curnt")) -> None:
        self.root = root

    @staticmethod
    def _model() -> str:
        path = Path("/proc/device-tree/model")
        if path.exists():
            return path.read_text(errors="ignore").strip("\x00\n ")
        return platform.machine()

    @staticmethod
    def _spi_enabled() -> bool:
        return Path("/dev/spidev0.0").exists() or Path("/dev/spidev0.1").exists()

    @staticmethod
    def _font_exists(names: tuple[str, ...]) -> bool:
        roots = (Path("/opt/curnt/assets/fonts"), Path("/usr/local/share/fonts"), Path("/usr/share/fonts"), Path.home() / ".fonts", Path.home() / ".local/share/fonts")
        wanted = tuple(name.lower() for name in names)
        for root in roots:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if path.is_file() and any(name in path.name.lower() for name in wanted):
                    return True
        return False

    def inspect(self, config: dict[str, Any]) -> SystemStatus:
        status = SystemStatus()
        local_pi_hardware = supports_local_pi_hardware()
        status.add("platform", "Plattform", "ok", self._model() if local_pi_hardware else platform_id())
        status.add("architecture", "Architektur", "ok", platform.machine())
        status.add("python", "Python", "ok", platform.python_version())

        free = shutil.disk_usage(self.root if self.root.exists() else Path("/"))
        free_mb = free.free // (1024 * 1024)
        status.add("storage", "Freier Speicher", "ok" if free_mb >= 500 else "warning", f"{free_mb} MB")

        if local_pi_hardware:
            status.add("spi", "SPI", "ok" if self._spi_enabled() else "error", "aktiv" if self._spi_enabled() else "nicht aktiv")
        else:
            status.add("spi", "SPI", "ok", "nicht erforderlich (headless)")
        sora = self._font_exists(("sora",))
        status.add("sora", "Sora", "ok" if sora else "error", "installiert – CURNT-Hausschrift" if sora else "nicht gefunden; Installer erneut ausführen")
        status.add("dejavu", "DejaVu Sans", "ok" if self._font_exists(("dejavu",)) else "warning", "als technischer Fallback installiert" if self._font_exists(("dejavu",)) else "nicht gefunden")

        panel_id = str(dict(config.get("display", {})).get("panel", "waveshare_7in5_v2"))
        local_display_enabled = bool(dict(config.get("display", {})).get("enabled", True))
        if not local_pi_hardware or not local_display_enabled:
            status.add("panel", "E-Ink-Panel", "ok", "kein lokales Display (headless)")
        else:
            panel = PANEL_PROFILES.get(panel_id)
            if panel is None:
                status.add("panel", "E-Ink-Panel", "error", f"unbekanntes Panel: {panel_id}")
            elif panel.driver_ready:
                available = bool(panel.default_driver and importlib.util.find_spec(panel.default_driver.split(".")[0]))
                status.add("panel", "E-Ink-Panel", "ok" if available else "error", f"{panel.label}; Treiber {'gefunden' if available else 'fehlt'}")
            else:
                status.add("panel", "E-Ink-Panel", "warning", f"{panel.label}; Treiber noch nicht freigegeben")

        lighting = str(dict(config.get("backlight", {})).get("type", "none"))
        if lighting == "sk6812":
            available = importlib.util.find_spec("rpi_ws281x") is not None
            status.add("sk6812", "SK6812-Treiber", "ok" if available else "warning", "installiert" if available else "noch nicht installiert/freigegeben")

        qr_available = importlib.util.find_spec("qrcode") is not None
        status.add("qrcode", "WLAN-QR-Unterstützung", "ok" if qr_available else "error", "installiert" if qr_available else "Python-Paket qrcode fehlt")

        conflicts = {pin: owners for pin, owners in claimed_gpio(config).items() if len(owners) > 1}
        status.add("gpio", "GPIO-Belegung", "error" if conflicts else "ok", "; ".join(f"GPIO {pin}: {', '.join(owners)}" for pin, owners in conflicts.items()) if conflicts else "keine Konflikte")
        return status
