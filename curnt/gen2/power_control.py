from __future__ import annotations
import json, os, time
from pathlib import Path
from typing import Any
from curnt.atomic_io import atomic_write_json

LIVE_LEASE_SECONDS = 600
MAINTENANCE_LEASE_SECONDS = 3600

def _path(private_dir: Path) -> Path:
    return Path(private_dir) / "power_control.json"

def load(private_dir: Path) -> dict[str, dict[str, Any]]:
    try:
        raw=json.loads(_path(private_dir).read_text(encoding="utf-8"))
        return dict(raw) if isinstance(raw,dict) else {}
    except (OSError,ValueError,TypeError): return {}

def set_maintenance(private_dir: Path, device_id: str, requested: bool) -> None:
    data=load(private_dir); item=dict(data.get(device_id,{}) or {})
    item["maintenance_requested"]=bool(requested); item["updated_at"]=int(time.time()); data[device_id]=item
    atomic_write_json(_path(private_dir),data,mode=0o600,preserve_owner=True)

def set_live(private_dir: Path, device_id: str, active: bool, module: str="") -> bool:
    data=load(private_dir); item=dict(data.get(device_id,{}) or {})
    active = bool(active); module = str(module if active else "")
    changed = bool(item.get("live_active", False)) != active or str(item.get("live_module", "") or "") != module
    item["live_active"]=active; item["live_module"]=module
    if changed:
        item["updated_at"]=int(time.time())
    data[device_id]=item
    if changed:
        atomic_write_json(_path(private_dir),data,mode=0o600,preserve_owner=True)
    return changed

def response(private_dir: Path, device_id: str) -> dict[str, Any]:
    item=dict(load(private_dir).get(device_id,{}) or {})
    return {
      "maintenance_requested": bool(item.get("maintenance_requested",False)),
      "maintenance_lease_seconds": MAINTENANCE_LEASE_SECONDS,
      "live_active": bool(item.get("live_active",False)),
      "live_module": str(item.get("live_module","") or ""),
      "live_lease_seconds": LIVE_LEASE_SECONDS,
    }
