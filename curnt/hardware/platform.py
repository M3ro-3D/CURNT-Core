from __future__ import annotations

import json
import os
from pathlib import Path

PLATFORM_FILE = Path(os.environ.get("CURNT_PLATFORM_FILE", "/opt/curnt/private/platform.json"))


def raspberry_model() -> str:
    for path in (Path('/proc/device-tree/model'), Path('/sys/firmware/devicetree/base/model')):
        try:
            if path.exists():
                return path.read_bytes().rstrip(b'\x00').decode('utf-8', errors='replace')
        except OSError:
            pass
    return ''


def platform_id() -> str:
    """Return CURNT's persisted host platform.

    The installer writes this local system fact. If it is absent we retain the
    historic Raspberry-Pi default so tests, migrations and uninstalled tooling
    do not silently reinterpret hardware merely because they run on an x86
    development machine.
    """
    override = os.environ.get("CURNT_PLATFORM", "").strip().lower()
    if override:
        return override
    try:
        raw = json.loads(PLATFORM_FILE.read_text(encoding="utf-8"))
        value = str(raw.get("platform", "")).strip().lower() if isinstance(raw, dict) else ""
        if value:
            return value
    except (OSError, ValueError, TypeError):
        pass
    if 'raspberry pi' in raspberry_model().lower():
        return 'raspberry_pi'
    return 'raspberry_pi'


def supports_local_pi_hardware() -> bool:
    return platform_id() == 'raspberry_pi'
