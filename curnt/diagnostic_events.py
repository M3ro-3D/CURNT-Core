from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import threading
from typing import Any, Iterator

from curnt.atomic_io import atomic_write_json

_MAX_EVENTS = 100
_LOCK = threading.Lock()


def _event_path() -> Path:
    private_dir = Path(os.environ.get("CURNT_PRIVATE_DIR", "/opt/curnt/private"))
    return Path(os.environ.get("CURNT_DIAGNOSTIC_EVENTS", str(private_dir / "diagnostic_events.json")))


def _read(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or _event_path()
    try:
        value = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(value, list):
            return [dict(item) for item in value if isinstance(item, dict)][-_MAX_EVENTS:]
    except (OSError, ValueError, TypeError):
        pass
    return []


@contextmanager
def _file_lock(target: Path) -> Iterator[None]:
    """Serialize read-modify-write across CURNT's separate systemd processes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_suffix(target.suffix + ".lock")
    with lock_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def list_events(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or _event_path()
    with _LOCK, _file_lock(target):
        return list(reversed(_read(target)))


def record_event(*, severity: str, component: str, message: str,
                 module_id: str = "", device_id: str = "", details: str = "",
                 dedupe_key: str = "", path: Path | None = None) -> None:
    severity = str(severity).lower().strip()
    if severity not in {"info", "warning", "error"}:
        severity = "info"
    event = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "severity": severity,
        "component": str(component)[:64],
        "message": str(message)[:500],
        "module_id": str(module_id)[:64],
        "device_id": str(device_id)[:128],
        "details": str(details)[:1200],
        "dedupe_key": str(dedupe_key)[:160],
    }
    target = path or _event_path()
    with _LOCK, _file_lock(target):
        events = _read(target)
        key = event["dedupe_key"]
        if key:
            # Collapse only an unchanged state. If a recovery event with the
            # same key was written in between, a later failure is visible again.
            for previous in reversed(events):
                if str(previous.get("dedupe_key", "")) != key:
                    continue
                if (str(previous.get("severity", "")) == severity
                        and str(previous.get("message", "")) == event["message"]
                        and str(previous.get("details", "")) == event["details"]):
                    return
                break
        events.append(event)
        events = events[-_MAX_EVENTS:]
        try:
            os.chmod(target.parent, 0o700)
        except OSError:
            pass
        atomic_write_json(target, events, mode=0o600, preserve_owner=True)


def clear_events(path: Path | None = None) -> None:
    target = path or _event_path()
    with _LOCK, _file_lock(target):
        try:
            target.unlink()
        except FileNotFoundError:
            pass
