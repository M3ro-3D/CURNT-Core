from __future__ import annotations

import json
import logging
import os
import socketserver
import threading
from pathlib import Path
from typing import Any

from curnt.gen2.state import Generation2Store

LOG = logging.getLogger(__name__)
SOCKET_PATH = Path(os.environ.get("CURNT_LIGHTING_SOCKET", "/run/curnt-lighting/lighting.sock"))
CONFIG_PATH = Path(os.environ.get("CURNT_PRIVATE_CONFIG", "/opt/curnt/private/config.toml"))
from curnt.lighting.power_budget import PI_POWER_BUDGET_MA, clamp_channel as _clamp_channel, limit_pixels



class _Driver:
    def __init__(self) -> None:
        self._strip = None
        self._signature: tuple[Any, ...] | None = None
        self._lock = threading.RLock()

    def _lighting(self) -> dict[str, Any]:
        store = Generation2Store(CONFIG_PATH.parent)
        _, hardware, _, _ = store.require_node()
        return dict(hardware.lighting)

    @staticmethod
    def _driver_profile(kind: str, pin: int, pixel_order: str):
        from rpi_ws281x import ws

        if pin in {12, 18}:
            channel = 0
        elif pin in {13, 19}:
            channel = 1
        else:
            raise RuntimeError(f"GPIO {pin} wird vom PWM-LED-Treiber nicht unterstützt.")

        order = str(pixel_order or "").strip().upper()
        if kind == "ws2812":
            aliases = {"": "GRB", "RGBWW": "GRB"}
            order = aliases.get(order, order)
            mapping = {
                "GRB": getattr(ws, "WS2811_STRIP_GRB"),
                "RGB": getattr(ws, "WS2811_STRIP_RGB"),
            }
        else:
            # RGBWW describes the white colour temperature, not a fifth wire
            # channel. Existing configs using that old UI value are migrated to
            # the project's physical GRBW ordering.
            aliases = {"": "GRBW", "RGBWW": "GRBW"}
            order = aliases.get(order, order)
            mapping = {
                "GRBW": getattr(ws, "SK6812_STRIP_GRBW"),
                "RGBW": getattr(ws, "SK6812_STRIP_RGBW"),
            }
        if order not in mapping:
            raise RuntimeError(f"Nicht unterstützte Pixelreihenfolge für {kind.upper()}: {order}")
        return channel, mapping[order], order

    def _ensure_strip(self, lighting: dict[str, Any]):
        kind = str(lighting.get("type", "none")).strip().lower()
        if kind not in {"ws2812", "sk6812"}:
            self.off_if_ready()
            raise RuntimeError("Adressierbare Beleuchtung ist lokal nicht aktiviert.")
        pin = int(lighting.get("gpio", 12) or 12)
        count = int(lighting.get("led_count", 0) or 0)
        if count <= 0:
            self.off_if_ready()
            raise RuntimeError("LED-Anzahl muss größer als 0 sein.")
        from rpi_ws281x import PixelStrip
        channel, strip_type, normalized_order = self._driver_profile(
            kind, pin, str(lighting.get("pixel_order", ""))
        )
        signature = (kind, pin, count, normalized_order, channel, int(strip_type))
        if self._strip is not None and signature == self._signature:
            return self._strip, kind
        self.off_if_ready()
        strip = PixelStrip(
            count, pin, 800000, 10, False, 255, channel, strip_type
        )
        strip.begin()
        self._strip = strip
        self._signature = signature
        LOG.info(
            "LED-Treiber initialisiert: type=%s gpio=%d count=%d order=%s channel=%d",
            kind, pin, count, normalized_order, channel,
        )
        return strip, kind

    @staticmethod
    def _color(kind: str, pixel: tuple[int, int, int, int]):
        from rpi_ws281x import Color
        r, g, b, w = pixel
        return Color(r, g, b, w) if kind == "sk6812" else Color(r, g, b)

    def pixels(self, raw_pixels: list[Any]) -> dict[str, Any]:
        with self._lock:
            return self._pixels_locked(raw_pixels)

    def _pixels_locked(self, raw_pixels: list[Any]) -> dict[str, Any]:
        lighting = self._lighting()
        strip, kind = self._ensure_strip(lighting)
        count = max(1, int(lighting.get("led_count", 0) or 0))
        pixels: list[tuple[int, int, int, int]] = []
        for item in list(raw_pixels or [])[:count]:
            values = tuple(item) if isinstance(item, (list, tuple)) else (0, 0, 0, 0)
            pixels.append(tuple(_clamp_channel(v) for v in (values + (0, 0, 0, 0))[:4]))
        if len(pixels) < count:
            pixels.extend([(0, 0, 0, 0)] * (count - len(pixels)))
        external_power = bool(lighting.get("external_power", False))
        limited, scale, estimated_ma = limit_pixels(pixels, kind, external_power=external_power)
        for index, pixel in enumerate(limited):
            strip.setPixelColor(index, self._color(kind, pixel))
        strip.show()
        active_pixels = sum(1 for pixel in limited if any(pixel))
        return {
            "ok": True,
            "driver_initialized": True,
            "type": kind,
            "gpio": int(lighting.get("gpio", 12) or 12),
            "led_count": count,
            "pixel_order": str(lighting.get("pixel_order", "")),
            "active_pixels": active_pixels,
            "power_limiter": not external_power,
            "power_scale": round(scale, 5),
            "estimated_unlimited_ma": round(estimated_ma, 2),
            "budget_ma": None if external_power else PI_POWER_BUDGET_MA,
        }

    def off_if_ready(self) -> None:
        """Clear an already opened strip during shutdown without opening hardware."""
        with self._lock:
            self._off_locked()

    def off(self) -> dict[str, Any]:
        """Write a physical zero frame even when this daemon has just started."""
        with self._lock:
            if self._strip is None:
                lighting = self._lighting()
                strip, kind = self._ensure_strip(lighting)
            else:
                strip = self._strip
                kind = str(self._signature[0]) if self._signature else "none"
            count = int(strip.numPixels())
            for index in range(count):
                strip.setPixelColor(index, 0)
            strip.show()
            # Keep the initialized driver available. A following frame should
            # not have to reconstruct it, and success now means show() returned.
            return {
                "ok": True,
                "driver_initialized": True,
                "type": kind,
                "led_count": count,
                "active_pixels": 0,
            }

    def _off_locked(self) -> None:
        strip = self._strip
        if strip is None:
            return
        try:
            for index in range(int(strip.numPixels())):
                strip.setPixelColor(index, 0)
            strip.show()
        except Exception:
            LOG.exception("LED-Ausgabe konnte beim Stoppen nicht ausgeschaltet werden")
        self._strip = None
        self._signature = None


DRIVER = _Driver()


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        try:
            raw = self.rfile.readline(4 * 1024 * 1024)
            request = json.loads(raw.decode("utf-8")) if raw else {}
            action = str(request.get("action", ""))
            if action == "pixels":
                response = DRIVER.pixels(list(request.get("pixels", [])))
            elif action == "off":
                response = DRIVER.off()
            elif action == "ping":
                response = {"ok": True}
            else:
                raise ValueError("Unbekannte Lighting-Aktion")
        except Exception as exc:
            LOG.exception("Lokale LED-Hardwareaktion fehlgeschlagen")
            response = {"ok": False, "error": str(exc)}
        self.wfile.write((json.dumps(response, separators=(",", ":")) + "\n").encode("utf-8"))


class _Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    SOCKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        SOCKET_PATH.unlink()
    except FileNotFoundError:
        pass
    server = _Server(str(SOCKET_PATH), _Handler)
    os.chmod(SOCKET_PATH, 0o660)
    # The service is root; curnt.service needs group access to the local socket.
    try:
        import grp
        os.chown(SOCKET_PATH, 0, grp.getgrnam("curnt").gr_gid)
    except Exception:
        LOG.exception("Lighting-Socket konnte nicht der Gruppe curnt zugeordnet werden")
    LOG.info("CURNT LED-Hardwaredienst hört auf %s", SOCKET_PATH)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        DRIVER.off_if_ready()
        server.server_close()
        try:
            SOCKET_PATH.unlink()
        except FileNotFoundError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
