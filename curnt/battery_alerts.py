from __future__ import annotations
from curnt.gen2.handover_guard import statistics_write

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

LOW_PERCENT = 15.0
REARM_PERCENT = 20.0


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@statistics_write(global_file=True)
def evaluate(private_dir: Path, device_id: str, estimated_percent: float) -> bool:
    """Persist hysteresis and return True exactly once per low-battery episode."""
    percent = max(0.0, min(100.0, float(estimated_percent)))
    path = Path(private_dir) / "battery_alerts.json"
    root = _read(path)
    devices = root.get("devices") if isinstance(root.get("devices"), dict) else {}
    entry = devices.get(device_id) if isinstance(devices.get(device_id), dict) else {}
    armed = bool(entry.get("armed", True))
    notify = False
    if percent >= REARM_PERCENT:
        armed = True
    elif percent < LOW_PERCENT and armed:
        armed = False
        notify = True
    entry.update({"armed": armed, "last_percent": percent, "updated_at": time.time()})
    if notify:
        entry["last_warning_at"] = time.time()
    devices[device_id] = entry
    root.update({"schema": 1, "low_percent": LOW_PERCENT, "rearm_percent": REARM_PERCENT, "devices": devices})
    _write(path, root)
    return notify
