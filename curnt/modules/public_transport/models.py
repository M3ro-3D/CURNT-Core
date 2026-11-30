from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DirectionHeading:
    """Überschrift einer frei konfigurierten Fahrtrichtung."""

    direction_id: str
    label: str


@dataclass(frozen=True)
class DepartureItem:
    """Eine vollständig strukturierte, darstellungsneutrale Abfahrt."""

    line: str
    destination: str
    departure_time: str
    delay_minutes: int
    minutes_until_departure: float
    direction_id: str

    @property
    def delay_text(self) -> str:
        if self.delay_minutes > 0:
            return f"+{self.delay_minutes}"
        if self.delay_minutes < 0:
            return str(self.delay_minutes)
        return ""


@dataclass(frozen=True)
class DepartureMessage:
    """Hinweis, wenn keine verwertbaren Abfahrtsdaten vorliegen."""

    text: str
    detail: str = ""


TransportItem = DirectionHeading | DepartureItem | DepartureMessage
