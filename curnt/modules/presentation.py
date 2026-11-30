from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable


@dataclass(frozen=True)
class PresentationRequest:
    """Ein renderbares Anzeigeangebot für die zentrale Konfliktsteuerung."""

    key: str
    kind: str
    priority: int
    visibility_seconds: int = 30
    interrupts: bool = False
    interruptible: bool = True
    created: datetime | None = None
    expires: datetime | None = None

    def available(self, now: datetime) -> bool:
        return self.expires is None or self.expires > now


@dataclass(frozen=True)
class PresentationSelection:
    request: PresentationRequest
    selected_at: datetime

    def minimum_visibility_reached(self, now: datetime) -> bool:
        return now >= self.selected_at + timedelta(
            seconds=self.request.visibility_seconds
        )


class PresentationController:
    """Wählt zentral die sichtbare Anzeige und behandelt Unterbrechungen.

    Eine laufende Anzeige bleibt mindestens für ihre Sichtbarkeitsdauer aktiv.
    Nur ein höher priorisiertes Angebot mit ``interrupts = true`` darf sie
    vorher ablösen. Abgelaufene oder nicht mehr angebotene Anzeigen werden
    sofort ersetzt.
    """

    def __init__(self) -> None:
        self._selection: PresentationSelection | None = None

    @property
    def current(self) -> PresentationSelection | None:
        return self._selection


    def select(
        self,
        requests: Iterable[PresentationRequest],
        now: datetime,
    ) -> PresentationSelection | None:
        available = [request for request in requests if request.available(now)]
        if not available:
            self._selection = None
            return None

        available.sort(
            key=lambda request: (
                -request.priority,
                -(request.created.timestamp() if request.created else 0.0),
                request.key,
            )
        )
        best = available[0]
        current = self._selection

        if current is None:
            self._selection = PresentationSelection(best, now)
            return self._selection

        current_request = next(
            (item for item in available if item.key == current.request.key),
            None,
        )
        if current_request is None:
            self._selection = PresentationSelection(best, now)
            return self._selection

        # Aktualisierte Metadaten derselben Anzeige übernehmen, ohne deren
        # Mindestanzeigezeit neu zu starten.
        current = PresentationSelection(current_request, current.selected_at)
        self._selection = current

        if best.key == current.request.key:
            return current

        minimum_reached = current.minimum_visibility_reached(now)
        can_preempt = (
            best.kind == "system"
            or (
                best.priority > current.request.priority
                and best.interrupts
                and current.request.interruptible
            )
        )
        if minimum_reached or can_preempt:
            self._selection = PresentationSelection(best, now)

        return self._selection
