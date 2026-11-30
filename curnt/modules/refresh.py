from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from curnt.models import EntityState


@dataclass(frozen=True)
class ModuleRefreshPolicy:
    """Module-owned refresh contract.

    The CURNT core only consumes this contract. It does not know why a module
    wants a refresh. Built-ins can provide a semantic event fingerprint and/or
    a fixed cadence. Community modules expose the same capability declaratively.
    """

    cadence_minutes: int | None = None


def entity_snapshot(state: EntityState | None, *attributes: str) -> tuple[Any, ...]:
    if state is None:
        return (None,)
    attrs = getattr(state, "attributes", {}) or {}
    return (str(getattr(state, "state", "")), *(str(attrs.get(name, "")) for name in attributes))


def configured_entity(states: Mapping[str, EntityState], entities: Mapping[str, object], key: str) -> EntityState | None:
    entity_id = str(entities.get(key, "")).strip()
    return states.get(entity_id) if entity_id else None
