from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

SCHEMA = 1


def _path(private_dir: Path) -> Path:
    return Path(private_dir) / "esp32-ota-deliveries.json"


def _fingerprint(target: dict[str, Any] | None) -> str:
    if not isinstance(target, dict):
        return ""
    sha = str(target.get("sha256", "")).strip().lower()
    uploaded = str(target.get("uploaded_at", "")).strip()
    version = str(target.get("version", "")).strip()
    return f"{sha}:{uploaded}:{version}" if sha else ""


def load(private_dir: Path) -> dict[str, Any]:
    try:
        raw = json.loads(_path(private_dir).read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    devices = raw.get("devices", {}) if isinstance(raw, dict) else {}
    return {"schema": SCHEMA, "devices": devices if isinstance(devices, dict) else {}}


def _write(private_dir: Path, payload: dict[str, Any]) -> None:
    path = _path(private_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush(); os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try: os.unlink(tmp)
        except FileNotFoundError: pass


def delivered_for_target(private_dir: Path, device_id: str, target: dict[str, Any] | None) -> bool:
    fp = _fingerprint(target)
    if not fp:
        return False
    entry = load(private_dir).get("devices", {}).get(str(device_id), {})
    return isinstance(entry, dict) and str(entry.get("target_fingerprint", "")) == fp and str(entry.get("status", "")) == "delivered"


def record_delivered(private_dir: Path, device_id: str, target: dict[str, Any], *, reported_version: str, boot_id: str = "") -> None:
    data = load(private_dir)
    data["devices"][str(device_id)] = {
        "status": "delivered",
        "target_fingerprint": _fingerprint(target),
        "target_version": str(target.get("version", "")),
        "target_sha256": str(target.get("sha256", "")),
        "reported_version_before": str(reported_version or ""),
        "boot_id_before": str(boot_id or ""),
    }
    _write(private_dir, data)
