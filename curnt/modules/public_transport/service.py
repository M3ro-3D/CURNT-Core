from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Mapping

from curnt.models import EntityState
from curnt.modules.public_transport.models import (
    DepartureItem,
    DepartureMessage,
    DirectionHeading,
    TransportItem,
)


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _direction_definitions(config: dict[str, Any]) -> list[dict[str, Any]]:
    raw = config.get("directions", [])
    if not isinstance(raw, list):
        return []

    result = [
        item
        for item in raw
        if isinstance(item, dict) and str(item.get("id", "")).strip()
    ]

    def order(item: dict[str, Any]) -> int:
        try:
            return int(item.get("order", 999))
        except (TypeError, ValueError):
            return 999

    return sorted(result, key=order)


def _short_destination(destination: Any, config: dict[str, Any]) -> str:
    text = str(
        destination or config.get("unknown_destination", "Unbekanntes Ziel")
    ).strip()

    aliases = config.get("destination_aliases", {})
    if isinstance(aliases, dict) and text in aliases:
        text = str(aliases[text]).strip()

    for prefix in _string_list(config.get("strip_destination_prefixes", [])):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break

    replacements = config.get("destination_replacements", {})
    if isinstance(replacements, dict):
        for old, new in replacements.items():
            text = text.replace(str(old), str(new))
        text = text.strip()

    try:
        maximum = int(config.get("max_destination_length", 22))
    except (TypeError, ValueError):
        maximum = 22
    maximum = max(4, maximum)

    if len(text) > maximum:
        words = text.split()
        if len(words) > 1:
            kept: list[str] = []
            for word in words:
                candidate = " ".join(kept + [word])
                if len(candidate) <= maximum:
                    kept.append(word)
                else:
                    break
            text = " ".join(kept) or words[0][:maximum - 1].rstrip(" .,-") + "…"
        else:
            text = text[:maximum - 1].rstrip(" .,-") + "…"
    return text


def _normalize_route_text(value: Any) -> str:
    text = str(value or "").casefold()
    replacements = {
        "ä": "a", "ö": "o", "ü": "u", "ß": "ss", ".": "", ",": " ",
        "/": " ", "–": " ", "—": " ", "-": " ",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return " ".join(text.split())


def _first_route_position(text: str, terms: list[str]) -> int | None:
    positions: list[int] = []
    for term in terms:
        normalized = _normalize_route_text(term)
        position = text.find(normalized) if normalized else -1
        if position >= 0:
            positions.append(position)
    return min(positions) if positions else None


def _departure_direction(
    description: Any,
    destination: Any,
    config: dict[str, Any],
) -> str | None:
    route = _normalize_route_text(description)
    order_rules = config.get("order_rules", [])

    if isinstance(order_rules, list):
        for rule in order_rules:
            if not isinstance(rule, dict):
                continue
            direction = str(rule.get("direction", "")).strip()
            if not direction:
                continue
            before = _first_route_position(
                route, _string_list(rule.get("before_terms", []))
            )
            after = _first_route_position(
                route, _string_list(rule.get("after_terms", []))
            )
            if before is not None and after is not None and before < after:
                return direction

    target = _normalize_route_text(destination)
    for direction in _direction_definitions(config):
        terms = _string_list(direction.get("destination_terms", []))
        if any(_normalize_route_text(term) in target for term in terms):
            return str(direction["id"]).strip()
    return None


def _expected_departure_time(planned_time: str, delay: int) -> str:
    value = str(planned_time or "").strip()
    for time_format in ("%H:%M", "%H:%M:%S"):
        try:
            planned = datetime.strptime(value, time_format)
            return (planned + timedelta(minutes=delay)).strftime("%H:%M")
        except ValueError:
            continue
    return value or "–"


def _direction_limit(direction: dict[str, Any]) -> int:
    try:
        return max(0, int(direction.get("max_items", 3)))
    except (TypeError, ValueError):
        return 3


def build_transport_items(
    states: Mapping[str, EntityState],
    entities: Mapping[str, object],
    max_minutes: int = 30,
    max_items: int = 4,
    *,
    config: Mapping[str, Any] | None = None,
) -> list[TransportItem]:
    """Erzeugt strukturierte Abfahrtsdaten ohne Render-Trennzeichen."""
    config = dict(config or {})
    entity_id = str(entities.get("public_transport", ""))
    entity = states.get(entity_id)

    if not entity or str(entity.state or "").strip().lower() in {"unknown", "unavailable", "none", ""}:
        return [DepartureMessage("Keine Daten")]

    raw_departures = entity.attributes.get("departures", [])
    if not isinstance(raw_departures, list) or not raw_departures:
        return [DepartureMessage("Keine Daten")]

    parsed: list[DepartureItem] = []
    valid_records = 0
    for raw in raw_departures:
        if not isinstance(raw, dict):
            continue
        try:
            minutes = float(raw.get("minutes_until_departure"))
        except (TypeError, ValueError):
            continue
        valid_records += 1
        if minutes < 0 or minutes > max_minutes:
            continue

        direction_id = _departure_direction(
            raw.get("description"), raw.get("destination"), config
        ) or "other"
        try:
            delay = int(round(float(raw.get("delay") or 0)))
        except (TypeError, ValueError):
            delay = 0

        planned_time = str(
            raw.get("planned_time") or raw.get("departure_time") or "–"
        ).strip()
        parsed.append(DepartureItem(
            line=str(raw.get("line") or "?").strip(),
            destination=_short_destination(raw.get("destination"), config),
            departure_time=_expected_departure_time(planned_time, delay),
            delay_minutes=delay,
            minutes_until_departure=minutes,
            direction_id=direction_id,
        ))

    parsed.sort(key=lambda item: item.minutes_until_departure)
    directions = _direction_definitions(config)

    if max_items >= 6:
        # CURNT/Overview layouts can show several configured directions. Select
        # fairly across them instead of concatenating one direction first and
        # truncating globally; otherwise a direction configured for many items
        # can starve the next visible block completely.
        buckets: list[list[DepartureItem]] = []
        for direction in directions:
            direction_id = str(direction["id"]).strip()
            matching = [item for item in parsed if item.direction_id == direction_id]
            buckets.append(matching[:_direction_limit(direction)])
        unmatched = [item for item in parsed if item.direction_id == "other"]
        if unmatched:
            buckets.append(unmatched[:max_items])

        selected = []
        depth = 0
        while len(selected) < max_items:
            added = False
            for bucket in buckets:
                if depth < len(bucket):
                    selected.append(bucket[depth])
                    added = True
                    if len(selected) >= max_items:
                        break
            if not added:
                break
            depth += 1
    else:
        selected = parsed[:max_items]

    if not selected:
        if valid_records == 0:
            return [DepartureMessage("Keine Daten")]
        return [DepartureMessage("Keine Abfahrt", f"≤ {max_minutes} Min.")]

    groups = [
        (str(item["id"]).strip(), str(item.get("label", item["id"])).strip())
        for item in directions
    ]
    groups.append(("other", str(config.get("unmatched_heading", "Weitere Fahrten"))))

    result: list[TransportItem] = []
    for direction_id, label in groups:
        matching = [item for item in selected if item.direction_id == direction_id]
        if not matching:
            continue
        result.append(DirectionHeading(direction_id=direction_id, label=label))
        result.extend(matching)
    return result
