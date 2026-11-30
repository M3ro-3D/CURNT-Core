from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class DestinationSample:
    destination: str
    lines: tuple[str, ...]
    departures: int
    descriptions: tuple[str, ...] = ()


@dataclass
class TransportSetupAnalysis:
    entity_id: str = ""
    samples: list[DestinationSample] = field(default_factory=list)
    message: str = ""

    @property
    def available(self) -> bool:
        return bool(self.entity_id and self.samples)


def _departures(attributes: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("departures", "next_departures", "data"):
        value = attributes.get(key)
        if isinstance(value, list) and any(isinstance(item, dict) for item in value):
            return [item for item in value if isinstance(item, dict)]
    return []


def analyze_transport_states(states: Iterable[dict[str, Any]], entity_id: str) -> TransportSetupAnalysis:
    if not entity_id:
        return TransportSetupAnalysis(message="Wähle zuerst eine Abfahrtsentität aus und lade die Daten erneut.")
    state = next((item for item in states if str(item.get("entity_id", "")) == entity_id), None)
    if not state:
        return TransportSetupAnalysis(entity_id=entity_id, message="Die ausgewählte Entität wurde in Home Assistant nicht gefunden.")
    raw = _departures(dict(state.get("attributes") or {}))
    if not raw:
        return TransportSetupAnalysis(entity_id=entity_id, message="Die Entität enthält derzeit keine erkennbaren Abfahrten.")

    grouped: dict[str, dict[str, set[str] | int]] = {}
    for departure in raw:
        destination = str(departure.get("destination") or departure.get("direction") or "").strip()
        if not destination:
            continue
        bucket = grouped.setdefault(destination, {"lines": set(), "descriptions": set(), "count": 0})
        line = str(departure.get("line") or departure.get("route") or "").strip()
        description = str(departure.get("description") or "").strip()
        if line:
            bucket["lines"].add(line)  # type: ignore[union-attr]
        if description:
            bucket["descriptions"].add(description)  # type: ignore[union-attr]
        bucket["count"] = int(bucket["count"]) + 1

    samples = [
        DestinationSample(
            destination=destination,
            lines=tuple(sorted(value["lines"])),  # type: ignore[arg-type]
            departures=int(value["count"]),
            descriptions=tuple(sorted(value["descriptions"]))[:3],  # type: ignore[arg-type]
        )
        for destination, value in grouped.items()
    ]
    samples.sort(key=lambda item: (-item.departures, item.destination.casefold()))
    return TransportSetupAnalysis(entity_id=entity_id, samples=samples[:30])
