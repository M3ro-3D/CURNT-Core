from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

CATALOG_SCHEMA = 1
MAX_FIRMWARE_BYTES = 8 * 1024 * 1024
_PROFILE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,79}$")
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,119}$")


def _release_dir(private_dir: Path) -> Path:
    path = Path(private_dir) / "releases"
    path.mkdir(parents=True, exist_ok=True)
    return path


def catalog_path(private_dir: Path) -> Path:
    return _release_dir(private_dir) / "esp32-firmware.json"


def load(private_dir: Path) -> dict[str, Any]:
    path = catalog_path(private_dir)
    if not path.exists():
        return {"schema": CATALOG_SCHEMA, "profiles": {}}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"schema": CATALOG_SCHEMA, "profiles": {}}
    profiles = raw.get("profiles", {}) if isinstance(raw, dict) else {}
    return {"schema": CATALOG_SCHEMA, "profiles": profiles if isinstance(profiles, dict) else {}}


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush(); os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    finally:
        try: os.unlink(tmp_name)
        except FileNotFoundError: pass


def validate_profile(value: str) -> str:
    value = str(value or "").strip().lower()
    if not _PROFILE_RE.fullmatch(value):
        raise ValueError("Ungültiges ESP32-Firmwareprofil.")
    return value


def validate_version(value: str) -> str:
    value = str(value or "").strip()
    if not _VERSION_RE.fullmatch(value):
        raise ValueError("Ungültige ESP32-Firmwareversion.")
    return value


def stage(private_dir: Path, *, profile: str, version: str, firmware: bytes, original_name: str = "firmware.bin") -> dict[str, Any]:
    profile = validate_profile(profile)
    version = validate_version(version)
    body = bytes(firmware)
    if not body:
        raise ValueError("Die Firmwaredatei ist leer.")
    if len(body) > MAX_FIRMWARE_BYTES:
        raise ValueError("Die Firmwaredatei ist größer als 8 MiB.")
    if not str(original_name or "").lower().endswith(".bin"):
        raise ValueError("Nur kompilierte .bin-Firmware kann hochgeladen werden.")
    digest = hashlib.sha256(body).hexdigest()
    filename = f"curnt-esp32-{profile}-{version}.bin"
    target = _release_dir(private_dir) / filename
    fd, tmp_name = tempfile.mkstemp(prefix=filename + ".", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(body); handle.flush(); os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
    finally:
        try: os.unlink(tmp_name)
        except FileNotFoundError: pass
    catalog = load(private_dir)
    entry = {"profile": profile, "version": version, "filename": filename, "sha256": digest, "size": len(body), "uploaded_at": int(time.time())}
    catalog["profiles"][profile] = entry
    _write(catalog_path(private_dir), catalog)
    return entry



def firmware_target_key(capabilities: Any, reported_version: str = "") -> str:
    """Return the OTA compatibility target for one ESP node.

    Firmware compatibility is a board/MCU property, never a display-panel
    property.  New firmware should report ``system.firmware_target`` (or the
    equivalent hardware_target).  Version/adapter fallbacks keep already
    deployed esp46/esp49 nodes safe while they learn the explicit capability.
    An empty result means that the master cannot prove compatibility and must
    not offer OTA.
    """
    raw = capabilities if isinstance(capabilities, dict) else {}
    system = raw.get("system", {}) if isinstance(raw.get("system", {}), dict) else {}
    display = raw.get("display", {}) if isinstance(raw.get("display", {}), dict) else {}
    explicit = str(system.get("firmware_target", system.get("hardware_target", "")) or "").strip().lower()
    aliases = {
        "waveshare_esp32": "waveshare_esp32",
        "waveshare_epaper_esp32_driver_board": "waveshare_esp32",
        "seeed_ee04_esp32s3": "seeed_ee04_esp32s3",
        "seeed_ee04": "seeed_ee04_esp32s3",
    }
    if explicit:
        return aliases.get(explicit, explicit) if _PROFILE_RE.fullmatch(aliases.get(explicit, explicit)) else ""
    architecture = str(system.get("architecture", system.get("chip", "")) or "").strip().lower().replace("-", "")
    adapter = str(display.get("adapter", system.get("board", "")) or "").strip().lower()
    version = str(reported_version or "").strip().lower()
    if "ee04" in adapter or "xiao" in adapter or "ee04-esp32s3" in version or "ee04_esp32s3" in version:
        return "seeed_ee04_esp32s3"
    if architecture in {"esp32s3", "esp32s3r8"}:
        # An unknown S3 board must never receive the classic ESP32 image.
        return ""
    if "waveshare" in adapter and "esp32" in adapter:
        return "waveshare_esp32"
    if version.endswith("-esp32") and "esp32s3" not in version:
        return "waveshare_esp32"
    return ""

def target_for(private_dir: Path, profile: str) -> dict[str, Any] | None:
    try: profile = validate_profile(profile)
    except ValueError: return None
    entry = load(private_dir).get("profiles", {}).get(profile)
    if not isinstance(entry, dict): return None
    filename = str(entry.get("filename", ""))
    path = _release_dir(private_dir) / filename
    if not filename or path.parent != _release_dir(private_dir) or not path.is_file(): return None
    result = dict(entry); result["path"] = path
    return result


def versions_match(reported: str, configured: str) -> bool:
    """Compare an ESP-reported build version with the catalog expectation.

    Exact match is authoritative. For historical CURNT uploads, tolerate one
    accidental packaging-style ``curnt-`` prefix because it was commonly copied
    from release filenames into the free-text version field. No other fuzzy
    matching is performed.
    """
    left = str(reported or "").strip()
    right = str(configured or "").strip()
    if not left or not right:
        return False
    if left == right:
        return True
    if left.startswith("curnt-") and left[6:] == right:
        return True
    if right.startswith("curnt-") and right[6:] == left:
        return True
    return False
