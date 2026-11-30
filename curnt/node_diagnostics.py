from __future__ import annotations
from curnt.gen2.handover_guard import statistics_write

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping

SCHEMA = 1
MAX_EVENTS = 40
MAX_WAKE_TIMINGS = 50
_MAX_TEXT = 240
_ALLOWED_TOP = {"schema", "boot", "network", "hello", "pull", "ota", "power", "battery", "events", "wake_timings"}
_SECRET_WORDS = ("secret", "token", "hmac", "pairing", "password", "frame_b64", "sealed_frame")


def _clean(value: Any, *, depth: int = 0) -> Any:
    if depth > 4:
        return "…"
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            name = str(key)[:80]
            if any(word in name.lower() for word in _SECRET_WORDS):
                continue
            out[name] = _clean(item, depth=depth + 1)
        return out
    if isinstance(value, list):
        return [_clean(item, depth=depth + 1) for item in value[-MAX_EVENTS:]]
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    return str(value)[:_MAX_TEXT]


def _path(private_dir: Path, device_id: str) -> Path:
    safe = "".join(ch for ch in str(device_id) if ch.isalnum() or ch in "-_")
    return Path(private_dir) / "node_diagnostics" / f"{safe}.json"


def load(private_dir: Path, device_id: str) -> dict[str, Any]:
    path = _path(private_dir, device_id)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (FileNotFoundError, OSError, ValueError, TypeError):
        return {}


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@statistics_write(global_file=False)
def ingest(private_dir: Path, device_id: str, incoming: Mapping[str, Any] | None, *, firmware_version: str = "", boot_id: str = "") -> dict[str, Any]:
    current = load(private_dir, device_id)
    current.setdefault("schema", SCHEMA)
    current.setdefault("events", [])
    if isinstance(incoming, Mapping):
        cleaned = _clean(incoming)
        for key in _ALLOWED_TOP - {"events"}:
            if key in cleaned:
                current[key] = cleaned[key]
        events = cleaned.get("events", [])
        if isinstance(events, list):
            current["events"].extend(item for item in events if isinstance(item, dict))
    if firmware_version:
        current.setdefault("boot", {})["firmware_version"] = str(firmware_version)[:120]
    if boot_id:
        current.setdefault("boot", {})["boot_id"] = str(boot_id)[:120]
    current["received_at"] = time.time()
    current["events"] = list(current.get("events", []))[-MAX_EVENTS:]
    _write(_path(private_dir, device_id), current)
    return current


@statistics_write(global_file=False)
def ingest_battery(private_dir: Path, device_id: str, battery_stats: Mapping[str, Any]) -> dict[str, Any]:
    """Persist the last-known authenticated battery telemetry independently of wake diagnostics."""
    current = load(private_dir, device_id)
    current.setdefault("schema", SCHEMA)
    previous = current.get("battery", {})
    merged = dict(previous) if isinstance(previous, Mapping) else {}
    merged.update(_clean(battery_stats))
    current["battery"] = merged
    current["received_at"] = time.time()
    current.setdefault("events", [])
    current["events"] = list(current.get("events", []))[-MAX_EVENTS:]
    _write(_path(private_dir, device_id), current)
    return current


@statistics_write(global_file=False)
def record_event(private_dir: Path, device_id: str, category: str, stage: str, result: str, **details: Any) -> None:
    current = load(private_dir, device_id)
    events = list(current.get("events", []))
    event = {"timestamp": time.time(), "category": str(category), "stage": str(stage), "result": str(result)}
    event.update(_clean(details))
    events.append(event)
    current["schema"] = SCHEMA
    current["events"] = events[-MAX_EVENTS:]
    current["received_at"] = time.time()
    _write(_path(private_dir, device_id), current)


def support_text(private_dir: Path, device_id: str) -> str:
    data = load(private_dir, device_id)
    if not data:
        return "Keine Node-Diagnose empfangen."
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


_WAKE_TIMING_FIELDS = (
    "wake_total_ms", "wifi_connected_ms", "hello_total_ms", "hello_calls",
    "pull_total_ms", "pull_calls", "render_wait_ms", "refresh_ms", "refreshes",
)

def normalize_wake_timing(value: Any) -> dict[str, int] | None:
    if not isinstance(value, Mapping):
        return None
    try:
        schema = int(value.get("schema", 0) or 0)
    except (TypeError, ValueError):
        return None
    if schema != 1:
        return None
    out: dict[str, int] = {"schema": 1}
    for key in _WAKE_TIMING_FIELDS:
        try:
            number = int(value.get(key, 0) or 0)
        except (TypeError, ValueError):
            number = 0
        out[key] = max(0, number)
    return out

@statistics_write(global_file=False)
def record_wake_timing(private_dir: Path, device_id: str, timing: Mapping[str, Any] | None, *,
                       reason: str = "", sleep_seconds: int = 0, frame_id: str = "",
                       timestamp: float | None = None) -> bool:
    normalized = normalize_wake_timing(timing)
    if normalized is None:
        return False
    current = load(private_dir, device_id)
    rows = list(current.get("wake_timings", [])) if isinstance(current.get("wake_timings", []), list) else []
    row = {
        "timestamp": float(timestamp if timestamp is not None else time.time()),
        "reason": str(reason or "")[:120],
        "sleep_seconds": max(0, int(sleep_seconds or 0)),
        "frame_id": str(frame_id or "")[:160],
        **normalized,
    }
    rows.append(row)
    current["schema"] = SCHEMA
    current["wake_timings"] = rows[-MAX_WAKE_TIMINGS:]
    current.setdefault("power", {})["wake_timing"] = normalized
    current["received_at"] = time.time()
    current.setdefault("events", [])
    _write(_path(private_dir, device_id), current)
    return True

def wake_timing_csv_bytes(private_dir: Path, device_id: str) -> bytes:
    import csv, io
    fields = ["timestamp", "device_id", "reason", "sleep_seconds", "frame_id", "schema", *_WAKE_TIMING_FIELDS]
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    data = load(private_dir, device_id)
    for row in data.get("wake_timings", []) if isinstance(data.get("wake_timings", []), list) else []:
        if isinstance(row, dict):
            writer.writerow({"device_id": str(device_id), **row})
    return out.getvalue().encode("utf-8-sig")
