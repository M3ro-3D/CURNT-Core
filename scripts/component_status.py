#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from curnt.config import load_config
from curnt.gen2.context import local_effective_data
from curnt.hardware.system_probe import SystemProbe


def main() -> int:
    parser = argparse.ArgumentParser(description="Prüft CURNT-Hardware und installierte Komponenten.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    loaded = load_config()
    config = local_effective_data(loaded)
    status = SystemProbe(Path("/opt/curnt")).inspect(config)
    if args.json:
        print(json.dumps(status.as_dict(), ensure_ascii=False, indent=2))
    else:
        for item in status.checks:
            icon = {"ok": "✓", "warning": "⚠", "error": "✗"}[item.state]
            print(f"{icon} {item.label}: {item.detail}")
    return 0 if status.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
