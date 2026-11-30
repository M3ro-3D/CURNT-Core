"""Prepare and validate GlobalConfig without mutating any persistent owner."""
from __future__ import annotations

import tomllib
from curnt.web_global_preserve import preserve_unknown_global_sections


def prepare_global_text(existing: str, generated: str, *, system_scope: bool, exists: bool) -> str:
    if exists and not system_scope:
        return existing  # preserve bytes and unknown fields for unrelated saves
    result = preserve_unknown_global_sections(existing, generated)
    tomllib.loads(result)  # reject invalid combined TOML before any writes
    return result
