#!/usr/bin/env python3
"""Narrow, idempotent migrations for already-installed private module manifests."""
from __future__ import annotations

import os
from pathlib import Path

from curnt.atomic_io import atomic_write_text


def migrate_f1_relevance(root: Path) -> bool:
    manifest = root / "f1_next_race" / "module.toml"
    if not manifest.is_file():
        return False
    text = manifest.read_text(encoding="utf-8")
    # This migration intentionally matches only the CURNT-built F1 legacy
    # contract. Never rewrite arbitrary community relevance rules.
    required = (
        'id = "f1_next_race"',
        'key = "race_week_entity"',
        '[relevance]\nwhen = "entity.next_race_entity"',
    )
    if not all(token in text for token in required):
        return False
    relevance = '[relevance]\nwhen = "entity.next_race_entity"'
    upgraded = relevance + '\noverview = "entity.next_race_entity"\ncurnt = "entity.race_week_entity"'
    if 'curnt = "entity.race_week_entity"' in text:
        return False
    stat = manifest.stat()
    atomic_write_text(
        manifest,
        text.replace(relevance, upgraded, 1),
        mode=stat.st_mode & 0o777,
        preserve_owner=True,
    )
    return True


def main() -> int:
    root = Path(os.environ.get("CURNT_MODULE_REGISTRY", "/opt/curnt/private/modules"))
    if migrate_f1_relevance(root):
        print("✓ Installiertes Formel-1-Modul auf getrennte Overview-/CURNT-Relevanz migriert.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
