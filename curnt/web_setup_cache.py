from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from curnt.atomic_io import atomic_write_json

CONFIG_PATH = Path(os.environ.get("CURNT_PRIVATE_CONFIG", "/opt/curnt/private/config.toml"))
HA_ENTITY_CACHE_PATH = Path(os.environ.get("CURNT_HA_ENTITY_CACHE", str(CONFIG_PATH.with_name("ha_entities.json"))))
HA_RUNTIME_STATUS_PATH = Path(os.environ.get("CURNT_HA_RUNTIME_STATUS", str(CONFIG_PATH.with_name("ha_status.json"))))


def save_ha_runtime_status(connected: bool, last_contact: str = "") -> None:
    payload = {"connected": bool(connected), "last_contact": str(last_contact), "updated_at": int(time.time())}
    atomic_write_json(HA_RUNTIME_STATUS_PATH, payload, mode=0o600, preserve_owner=True)


def load_ha_runtime_status(max_age_seconds: int = 90) -> dict:
    try:
        payload = json.loads(HA_RUNTIME_STATUS_PATH.read_text(encoding="utf-8"))
        age = time.time() - float(payload.get("updated_at", 0) or 0)
        last_contact = str(payload.get("last_contact", ""))
        recent_contact = False
        if last_contact:
            try:
                parsed = datetime.fromisoformat(last_contact)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                recent_contact = (datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds() <= 300
            except Exception:
                recent_contact = False
        fresh = age <= max_age_seconds
        return {
            "connected": (bool(payload.get("connected", False)) and fresh) or recent_contact,
            "last_contact": last_contact,
            "updated_at": int(payload.get("updated_at", 0) or 0),
            "fresh": fresh or recent_contact,
        }
    except Exception:
        return {"connected": False, "last_contact": "", "updated_at": 0, "fresh": False}


def ha_entity_cache_recent(max_age_seconds: int = 300) -> bool:
    """Cheap proof that the runtime has recently received HA state data.

    Uses only the cache file mtime; it deliberately does not parse/load the
    entity cache just to paint the Start health indicator.
    """
    try:
        age = time.time() - HA_ENTITY_CACHE_PATH.stat().st_mtime
        return 0 <= age <= max(1, int(max_age_seconds))
    except OSError:
        return False


def save_ha_entity_cache(states: list[dict]) -> None:
    HA_ENTITY_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Runtime state updates do not carry HA registry metadata. Preserve the last
    # successfully fetched registry context so device-aware search remains useful.
    previous_meta: dict[str, dict] = {}
    try:
        previous = json.loads(HA_ENTITY_CACHE_PATH.read_text(encoding="utf-8"))
        for item in previous.get("states", []):
            if isinstance(item, dict) and isinstance(item.get("_curnt"), dict):
                previous_meta[str(item.get("entity_id", ""))] = dict(item["_curnt"])
    except Exception:
        pass
    merged = []
    for raw in states:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        entity_id = str(item.get("entity_id", ""))
        if not isinstance(item.get("_curnt"), dict) and entity_id in previous_meta:
            item["_curnt"] = previous_meta[entity_id]
        merged.append(item)
    payload = {"updated_at": int(time.time()), "states": merged}
    atomic_write_json(HA_ENTITY_CACHE_PATH, payload, mode=0o600, preserve_owner=True)


def load_ha_entity_cache() -> tuple[list[dict], int | None]:
    try:
        payload = json.loads(HA_ENTITY_CACHE_PATH.read_text(encoding="utf-8"))
        states = payload.get("states", [])
        updated_at = int(payload.get("updated_at", 0) or 0)
        return (states if isinstance(states, list) else []), (updated_at or None)
    except Exception:
        return [], None


HA_AREA_CACHE_PATH = Path(os.environ.get("CURNT_HA_AREA_CACHE", str(CONFIG_PATH.with_name("ha_areas.json"))))

def save_ha_area_cache(areas: dict[str, str]) -> None:
    """Persist public HA Area IDs/names only; never HA auth data."""
    clean = {k: v for k, v in areas.items() if isinstance(k, str) and k and len(k) <= 128 and isinstance(v, str) and v and len(v) <= 128}
    atomic_write_json(HA_AREA_CACHE_PATH, {"updated_at": int(time.time()), "areas": clean}, mode=0o600, preserve_owner=True)

def load_ha_area_cache() -> dict[str, str]:
    try:
        payload = json.loads(HA_AREA_CACHE_PATH.read_text(encoding="utf-8"))
        areas = payload.get('areas', {})
        if isinstance(areas, dict):
            return {k: v for k, v in areas.items() if isinstance(k, str) and k and len(k) <= 128 and isinstance(v, str) and v and len(v) <= 128}
    except (OSError, ValueError, TypeError):
        pass
    return {}
