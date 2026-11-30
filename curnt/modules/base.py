from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any, Mapping, Protocol, Sequence

from curnt.services.backlight import parse_time
from curnt.condition_engine import MAX_USER_CONDITIONS, evaluate_condition


@dataclass(frozen=True)
class ModuleTimeWindow:
    """Optionales Sichtbarkeitsfenster eines Moduls.

    ``days`` verwendet die Python-Wochentage Montag=0 bis Sonntag=6.
    Zeiträume über Mitternacht werden unterstützt.
    """

    start: time
    end: time
    days: tuple[int, ...] = tuple(range(7))

    def active(self, now: datetime) -> bool:
        if now.weekday() not in self.days:
            return False
        current = now.time()
        if self.start == self.end:
            return False
        if self.start < self.end:
            return self.start <= current < self.end
        return current >= self.start or current < self.end

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "ModuleTimeWindow":
        raw_days = value.get("days", tuple(range(7)))
        if isinstance(raw_days, Sequence) and not isinstance(raw_days, (str, bytes)):
            days = tuple(sorted({int(day) for day in raw_days if 0 <= int(day) <= 6}))
        else:
            days = tuple(range(7))
        return cls(
            start=parse_time(str(value.get("start", "00:00"))),
            end=parse_time(str(value.get("end", "00:00"))),
            days=days or tuple(range(7)),
        )


@dataclass(frozen=True)
class ModuleCondition:
    """One optional Home-Assistant condition controlling module eligibility."""

    entity_id: str
    attribute: str = "state"
    operator: str = "eq"
    value: str = ""

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> "ModuleCondition | None":
        entity_id = str(value.get("entity_id", "")).strip()
        if not entity_id:
            return None
        attribute = str(value.get("attribute", "state")).strip() or "state"
        operator = str(value.get("operator", "eq")).strip().lower()
        if operator not in {"eq", "ne", "gt", "gte", "lt", "lte", "contains"}:
            operator = "eq"
        return cls(entity_id=entity_id, attribute=attribute, operator=operator, value=str(value.get("value", "")).strip())

    def matches(self, states: Mapping[str, Any]) -> bool:
        # Compatibility facade: every caller now uses the central condition engine.
        result = evaluate_condition({
            "entity_id": self.entity_id, "attribute": self.attribute,
            "operator": self.operator, "value": self.value,
        }, states)
        return bool(result and result.matched)



@dataclass(frozen=True)
class ModuleSettings:
    enabled: bool = True
    priority: int = 50
    visibility_seconds: int = 30
    time_windows: tuple[ModuleTimeWindow, ...] = field(default_factory=tuple)
    interrupts: bool = False
    interruptible: bool = True
    resume_after_interrupt: bool = True
    visibility: tuple[str, ...] = ("morning", "day", "evening")
    conditions: tuple[ModuleCondition, ...] = field(default_factory=tuple)
    condition_logic: str = "and"

    def active(self, now: datetime) -> bool:
        return self.enabled and (
            not self.time_windows
            or any(window.active(now) for window in self.time_windows)
        )

    @classmethod
    def from_mapping(
        cls,
        value: Mapping[str, object] | None,
    ) -> "ModuleSettings":
        data = value or {}
        windows_raw = data.get("time_windows", [])
        windows: list[ModuleTimeWindow] = []
        if isinstance(windows_raw, list):
            for item in windows_raw:
                if isinstance(item, Mapping):
                    windows.append(ModuleTimeWindow.from_mapping(item))
        return cls(
            enabled=bool(data.get("enabled", True)),
            priority=50,
            visibility_seconds=max(1, int(data.get("visibility_seconds", 30))),
            time_windows=tuple(windows),
            interrupts=bool(data.get("interrupts", False)),
            interruptible=bool(data.get("interruptible", True)),
            resume_after_interrupt=bool(data.get("resume_after_interrupt", True)),
            visibility=tuple(
                view for view in data.get("visibility", ("morning", "day", "evening"))
                if str(view) in {"morning", "day", "evening"}
            ) or ("morning", "day", "evening"),
            conditions=tuple(
                condition for condition in (
                    ModuleCondition.from_mapping(item)
                    for item in (data.get("conditions", []) if isinstance(data.get("conditions", []), list) else [])
                    if isinstance(item, Mapping)
                )
                if condition is not None
            )[:MAX_USER_CONDITIONS],
            condition_logic="or" if str(data.get("condition_logic", "and")).lower() == "or" else "and",
        )


class ModuleDefinition(Protocol):
    id: str
    entity_keys: tuple[str, ...]
    entity_prefixes: tuple[str, ...]
    default_visibility_seconds: int

    def settings(self, config: Mapping[str, object]) -> ModuleSettings:
        ...

    # Optional runtime capabilities intentionally live on the module definition
    # instead of in central ``if module_id == ...`` policy tables. Core callers
    # use ``getattr`` fallbacks, so existing/third-party built-ins do not need to
    # implement every capability at once.
    #
    # overview_has_content(states, entities, *, view, now) -> bool
    # notification_updated_at(states, entities, now) -> datetime | None
    # auto_foreground_active(states, entities, *, now, render_context=None) -> bool
