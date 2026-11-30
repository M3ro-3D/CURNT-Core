#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from curnt.atomic_io import atomic_write_text


REMOVED_KEYS = {"morning_light_start", "light_off", "quiet_start", "quiet_end"}



def atomic_text(path: Path, text: str) -> None:
    stat = path.stat()
    atomic_write_text(
        path, text, mode=stat.st_mode & 0o777, preserve_owner=True,
    )


def clean_toml(path: Path) -> bool:
    if not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    section = ""
    output: list[str] = []
    changed = False
    for line in lines:
        match = re.match(r"^\s*\[([^]]+)]\s*(?:#.*)?$", line)
        if match:
            section = match.group(1).strip()
        key = re.match(r"^\s*([A-Za-z0-9_-]+)\s*=", line)
        if section == "backlight" and key and key.group(1) in REMOVED_KEYS:
            changed = True
            continue
        output.append(line)
    if changed:
        atomic_text(path, "".join(output))
    return changed


def clean_display(path: Path) -> bool:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    config = raw.get("config", {}) if isinstance(raw, dict) else {}
    backlight = config.get("backlight", {}) if isinstance(config, dict) else {}
    if not isinstance(backlight, dict):
        return False
    changed = False
    for key in REMOVED_KEYS:
        changed = backlight.pop(key, None) is not None or changed
    if changed:
        atomic_text(path, json.dumps(raw, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    return changed


def main() -> int:
    private = Path(sys.argv[1] if len(sys.argv) > 1 else "private")
    changed = int(clean_toml(private / "config.toml"))
    for dirname in ("displays", "archived_displays"):
        for path in sorted((private / dirname).glob("*.json")):
            changed += int(clean_display(path))
    print(f"Legacy-Lichtzeitfelder entfernt: {changed} Datei(en).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
