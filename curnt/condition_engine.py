from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

MAX_USER_CONDITIONS = 10
VALID_OPERATORS = frozenset({"eq", "ne", "gt", "gte", "lt", "lte", "contains"})

@dataclass(frozen=True)
class ConditionCheck:
    entity_id: str
    attribute: str
    operator: str
    expected: str
    actual: Any = None
    matched: bool = False

@dataclass(frozen=True)
class ConditionResult:
    matched: bool
    logic: str
    checks: tuple[ConditionCheck, ...] = ()

def normalize_logic(value: object) -> str:
    return "or" if str(value).lower() == "or" else "and"

def resolve_attribute(state: Any, path: str) -> Any:
    path = str(path or "state").strip() or "state"
    if path == "state":
        return getattr(state, "state", None)
    current: Any = getattr(state, "attributes", {})
    for part in path.split("."):
        if isinstance(current, Mapping):
            if part not in current:
                return None
            current = current[part]
        elif isinstance(current, (list, tuple)) and part.isdigit():
            index = int(part)
            if index >= len(current):
                return None
            current = current[index]
        else:
            return None
    return current

def evaluate_condition(condition: Mapping[str, object], states: Mapping[str, Any]) -> ConditionCheck | None:
    entity_id = str(condition.get("entity_id", "")).strip()
    if not entity_id:
        return None
    attribute = str(condition.get("attribute", "state")).strip() or "state"
    operator = str(condition.get("operator", "eq")).strip().lower()
    if operator not in VALID_OPERATORS:
        operator = "eq"
    expected = str(condition.get("value", "")).strip()
    state = states.get(entity_id)
    actual = resolve_attribute(state, attribute) if state is not None else None
    matched = False
    if actual is not None:
        if expected.casefold() == "all":
            matched = True
        elif operator == "contains":
            matched = expected.casefold() in str(actual).casefold()
        elif operator in {"gt", "gte", "lt", "lte"}:
            try:
                left, right = float(actual), float(expected)
                matched = {"gt": left > right, "gte": left >= right, "lt": left < right, "lte": left <= right}[operator]
            except (TypeError, ValueError):
                matched = False
        else:
            equal = str(actual).strip().casefold() == expected.casefold()
            matched = (not equal) if operator == "ne" else equal
    return ConditionCheck(entity_id, attribute, operator, expected, actual, matched)

def evaluate_conditions(conditions: Iterable[Mapping[str, object]], states: Mapping[str, Any], *, logic: str = "and", limit: int | None = MAX_USER_CONDITIONS) -> ConditionResult:
    normalized = normalize_logic(logic)
    checks=[]
    for item in conditions:
        if not isinstance(item, Mapping):
            continue
        check=evaluate_condition(item, states)
        if check is not None:
            checks.append(check)
        if limit is not None and len(checks) >= limit:
            break
    if not checks:
        return ConditionResult(True, normalized, ())
    values=[item.matched for item in checks]
    return ConditionResult(any(values) if normalized == "or" else all(values), normalized, tuple(checks))
