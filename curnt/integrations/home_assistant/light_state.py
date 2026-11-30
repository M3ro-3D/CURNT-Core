from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

from curnt.atomic_io import atomic_write_json

LOG = logging.getLogger(__name__)


class HALightStateStore:
    """Durable user-selected HA light baselines, keyed by CURNT device id."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._states: dict[str, dict[str, float]] = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            values = raw.get("brightness", {}) if isinstance(raw, dict) else {}
            if isinstance(values, dict):
                for device_id, value in values.items():
                    if not str(device_id).strip():
                        continue
                    if isinstance(value, dict):
                        current = max(0.0, min(100.0, float(value.get("current", 0))))
                        last_on = max(1.0, min(100.0, float(value.get("last_on", current or 0) or 0))) if (value.get("last_on") or current) else 0.0
                    else:
                        current = max(0.0, min(100.0, float(value)))
                        last_on = current if current > 0 else 0.0
                    self._states[str(device_id)] = {"current": current, "last_on": last_on}
        except (FileNotFoundError, OSError, ValueError, TypeError, json.JSONDecodeError):
            self._states = {}

    def get(self, device_id: str) -> float | None:
        with self._lock:
            value = self._states.get(str(device_id))
            return None if value is None else float(value["current"])

    def last_on(self, device_id: str) -> float | None:
        with self._lock:
            value = self._states.get(str(device_id))
            if value is None or float(value.get("last_on", 0)) <= 0:
                return None
            return float(value["last_on"])

    def set(self, device_id: str, brightness: Any) -> float:
        normalized = max(0.0, min(100.0, float(brightness)))
        with self._lock:
            previous = self._states.get(str(device_id), {})
            last_on = normalized if normalized > 0 else float(previous.get("last_on", 0) or 0)
            self._states[str(device_id)] = {"current": normalized, "last_on": last_on}
            try:
                atomic_write_json(
                    self.path,
                    {"version": 2, "brightness": self._states},
                    mode=0o600,
                    preserve_owner=self.path.exists(),
                )
            except OSError:
                # A storage fault must be visible, but it must not suppress the
                # live light command. The in-memory state remains authoritative
                # until a later command can persist it successfully.
                LOG.exception("HA-Licht-Sollzustand konnte nicht dauerhaft gespeichert werden")
        return normalized

    def command(self, device_id: str, *, on: bool, brightness: Any = None, default: float = 40.0) -> float:
        if not on:
            return self.set(device_id, 0.0)
        if brightness is None:
            brightness = self.last_on(device_id)
        if brightness is None or float(brightness) <= 0:
            brightness = max(1.0, min(100.0, float(default)))
        return self.set(device_id, brightness)
