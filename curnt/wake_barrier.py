from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from curnt.atomic_io import atomic_write_json


def _path(private_dir: Path, device_id: str) -> Path:
    return Path(private_dir) / "frame_barriers" / f"{device_id}.json"

def load(private_dir: Path, device_id: str) -> dict[str, Any]:
    path=_path(private_dir, device_id)
    try:
        import json
        raw=json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (FileNotFoundError, OSError, ValueError, TypeError):
        return {}

def phase(private_dir: Path, device_id: str, name: str, **details: Any) -> None:
    current=load(private_dir, device_id)
    if not current:
        return
    now=time.time()
    phases=dict(current.get("phases", {}) or {})
    phases[str(name)]={"at": now, **details}
    current["phases"]=phases
    current["blocking_reason"]=str(name)
    current["last_phase_at"]=now
    atomic_write_json(_path(private_dir, device_id), current, mode=0o600, preserve_owner=True)
