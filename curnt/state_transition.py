from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from curnt.models import EntityState


@dataclass(frozen=True)
class StateTransition:
    """One immutable HA state_changed view shared by all event consumers.

    ``after`` is the current HA snapshot required by the routed displays.
    ``before`` differs at exactly the changed entity.  Building this pair once
    per HA event avoids reconstructing/copying the same state map for every
    candidate module while preserving the exact old/new trigger semantics.
    """

    old: EntityState | None
    new: EntityState
    before: Mapping[str, EntityState]
    after: Mapping[str, EntityState]

    @classmethod
    def from_after(
        cls,
        old: EntityState | None,
        new: EntityState,
        after: Mapping[str, EntityState],
    ) -> "StateTransition":
        before = dict(after)
        if old is None:
            before.pop(new.entity_id, None)
        else:
            before[new.entity_id] = old
        return cls(old=old, new=new, before=before, after=after)
