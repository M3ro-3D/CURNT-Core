"""Entity validation authority for scoped configuration saves.

Only validate submitted fields owned by the scopes being saved. A stale field
from another drawer must never block an unrelated module save.
"""
from __future__ import annotations

from curnt.web_save import MODULE_ENTITY_KEYS


def entity_fields_for_scopes(scopes: list[str], all_fields: tuple[str, ...]) -> set[str]:
    if "display" in scopes:
        return set(all_fields)
    allowed: set[str] = set()
    for scope in scopes:
        if scope.startswith("module:"):
            allowed.update(MODULE_ENTITY_KEYS.get(scope.partition(":")[2], ()))
    return allowed.intersection(all_fields)


def validate_warning_entities(scopes: list[str]) -> bool:
    return "display" in scopes or "module:warnings" in scopes
