from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class EntityState:
    entity_id: str
    state: str = "unknown"
    attributes: dict[str, Any] = field(default_factory=dict)
    last_changed: str | None = None
    last_updated: str | None = None

    @classmethod
    def from_ha(cls, value: dict[str, Any]) -> "EntityState":
        return cls(
            entity_id=value.get("entity_id", ""),
            state=str(value.get("state", "unknown")),
            attributes=dict(value.get("attributes") or {}),
            last_changed=value.get("last_changed"),
            last_updated=value.get("last_updated"),
        )


@dataclass
class Notification:
    key: str
    title: str
    body: str
    created: datetime
    expires: datetime
    severity: str = "info"
    module_id: str | None = None


@dataclass(frozen=True)
class OverviewNotification:
    """Shared compact module notification used by Overview and CURNT Mode.

    The data contract is deliberately presentation-neutral: Overview renders it
    inside the normal content flow, while CURNT Mode may render the same object
    as a compact overlay. Eligibility/relevance stays module-owned and shared.
    """
    kind: str
    source: str
    text: str
    lines: tuple[str, ...] = ()
