from __future__ import annotations

import json
import os
import socket
from pathlib import Path
from typing import Any

SOCKET_PATH = Path(os.environ.get("CURNT_LIGHTING_SOCKET", "/run/curnt-lighting/lighting.sock"))


class LightingHardwareClient:
    def __init__(self, socket_path: Path | str = SOCKET_PATH, timeout: float = 1.5):
        self.socket_path = str(socket_path)
        self.timeout = float(timeout)

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(self.timeout)
            sock.connect(self.socket_path)
            sock.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))
            file = sock.makefile("rb")
            raw = file.readline(1024 * 1024)
        response = json.loads(raw.decode("utf-8")) if raw else {}
        if not bool(response.get("ok")):
            raise RuntimeError(str(response.get("error", "LED-Hardwaredienst meldet einen Fehler")))
        return response

    def ping(self) -> bool:
        try:
            return bool(self._request({"action": "ping"}).get("ok"))
        except Exception:
            return False

    def pixels(self, pixels: list[tuple[int, int, int, int]]) -> dict[str, Any]:
        return self._request({"action": "pixels", "pixels": [list(item) for item in pixels]})

    def off(self) -> None:
        self._request({"action": "off"})
