from __future__ import annotations

from typing import Iterable, Mapping

from curnt.modules.manager import module_playlist


def curnt_module_order(data: Mapping[str, object], available_ids: Iterable[str]) -> list[str]:
    """Return the flat CURNT-Mode priority order.

    The current configuration contract stores this independently under
    ``curnt_mode.module_order``. Legacy shared ordering is materialized at the
    configuration input boundary, never interpreted here.
    """
    available = list(available_ids)
    curnt = dict(data.get("curnt_mode", {})) if isinstance(data.get("curnt_mode", {}), Mapping) else {}
    raw = curnt.get("module_order", [])
    order = module_playlist(raw, available)
    default_module = str(curnt.get("default_module", "weather") or "weather").strip()
    if default_module in order:
        order = [mid for mid in order if mid != default_module] + [default_module]
    return order


def overview_slots(data: Mapping[str, object], available_ids: Iterable[str]) -> list[list[str]]:
    """Return normalized Overview positions and their ordered fallback candidates.

    Every inner list is one visual Overview position. The first currently
    renderable member wins that position. Warnings are system-owned and are
    deliberately excluded from the configurable slots.
    """
    available = [str(mid).strip() for mid in available_ids if str(mid).strip() and str(mid).strip() != "warnings"]
    available_set = set(available)
    display = dict(data.get("display_design", {})) if isinstance(data.get("display_design", {}), Mapping) else {}
    raw_slots = display.get("overview_slots")
    result: list[list[str]] = []
    seen: set[str] = set()
    if isinstance(raw_slots, list):
        for raw_slot in raw_slots:
            if not isinstance(raw_slot, list):
                continue
            slot: list[str] = []
            for raw_id in raw_slot:
                mid = str(raw_id).strip()
                if mid in available_set and mid not in seen:
                    slot.append(mid)
                    seen.add(mid)
            if slot:
                result.append(slot)

    if not result:
        result = []
        seen = set()

    # Newly installed community modules must remain reachable without rewriting
    # existing user groups. Append them as independent positions.
    for mid in module_playlist([], available):
        if mid not in seen:
            result.append([mid])
            seen.add(mid)
    return result


def flatten_overview_slots(data: Mapping[str, object], available_ids: Iterable[str]) -> list[str]:
    available = list(available_ids)
    return [mid for slot in overview_slots(data, available) for mid in slot]


def overview_slots_from_serialized(raw: str, allowed_ids: Iterable[str], data: Mapping[str, object]) -> list[list[str]]:
    """Parse the compact web-form representation without creating a second contract."""
    allowed = [str(mid).strip() for mid in allowed_ids if str(mid).strip() and str(mid).strip() != "warnings"]
    if not str(raw or "").strip():
        return overview_slots(data, allowed)
    allowed_set = set(allowed)
    result: list[list[str]] = []
    seen: set[str] = set()
    for raw_slot in str(raw).split(";"):
        slot: list[str] = []
        for raw_id in raw_slot.split(","):
            mid = raw_id.strip()
            if mid in allowed_set and mid not in seen:
                slot.append(mid); seen.add(mid)
        if slot:
            result.append(slot)
    for mid in allowed:
        if mid not in seen:
            result.append([mid]); seen.add(mid)
    return result


def serialize_overview_slots_toml(slots: Iterable[Iterable[str]], quote_fn) -> str:
    return "[" + ", ".join(
        "[" + ", ".join(quote_fn(str(mid)) for mid in slot) + "]"
        for slot in slots
    ) + "]"
