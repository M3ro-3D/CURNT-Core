#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path

NODE_PATH = Path(os.environ.get("CURNT_NODE_STATE", "/opt/curnt/private/node.json"))

def main() -> int:
    try:
        raw = json.loads(NODE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return 1
    hardware = raw.get("hardware", {}) if isinstance(raw, dict) else {}
    lighting = hardware.get("lighting", {}) if isinstance(hardware, dict) else {}
    light_type = str(lighting.get("type", "none")).strip().lower() if isinstance(lighting, dict) else "none"
    return 0 if light_type in {"sk6812", "ws2812"} else 1

if __name__ == "__main__":
    raise SystemExit(main())
