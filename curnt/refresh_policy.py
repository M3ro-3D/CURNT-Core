from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable
from curnt.models import EntityState
from curnt.display.refresh import next_wall_slot_boundary


def semantic_fingerprint(kind: str, states: dict[str, EntityState], entities: dict[str, Any],
                         *, notification_key: str = "", display_design: str = "overview") -> tuple:
    """Fingerprint only values that can justify changing visible E-Ink content.

    Built-in modules own their visible fingerprint.  The core only retains
    presentation-level fingerprints (offline/notification and the historical
    day/morning/evening containers).  This removes module knowledge from the
    refresh scheduler and lets future built-ins extend refresh semantics without
    another core branch.
    """
    if kind == "system":
        return ("system", "offline")
    if kind == "notification":
        return ("notification", notification_key)

    from curnt.modules.registry import module_definition

    definition = module_definition(kind)
    resolver = getattr(definition, "visible_fingerprint", None) if definition is not None else None
    if callable(resolver):
        return tuple(resolver(states, entities, display_design=display_design))

    # day/morning/evening are presentation containers, not independent modules;
    # their visible data contract is the Weather module's established one.
    if kind in {"day", "morning", "evening"}:
        weather = module_definition("weather")
        weather_resolver = getattr(weather, "visible_fingerprint", None) if weather is not None else None
        if callable(weather_resolver):
            return tuple(weather_resolver(states, entities, display_design=display_design, kind=kind))
    return (kind,)


def intrinsic_event_refresh_fingerprint(kind: str, states: dict[str, EntityState], entities: dict[str, Any]) -> tuple | None:
    """Return a module-owned fingerprint for intrinsic immediate event refreshes.

    This is deliberately distinct from ``semantic_fingerprint``: the latter
    describes visible content for the cadence gate, while this contract is the
    smaller subset whose change is allowed to request immediate reevaluation.
    Keeping registry dispatch here prevents the trigger engine from becoming a
    second owner of module refresh capabilities.
    """
    from curnt.modules.registry import module_definition

    definition = module_definition(kind)
    resolver = getattr(definition, "event_refresh_fingerprint", None) if definition is not None else None
    if not callable(resolver):
        return None
    return tuple(resolver(states, entities))


def configured_trigger_fingerprint(kind: str, triggers: Iterable[str], states: dict[str, EntityState], entities: dict[str, Any], *, display_design: str = "overview") -> tuple:
    """Values for optional user-configured additional refresh triggers.

    Trigger vocabularies belong to module definitions. The core only dispatches
    the configured trigger names and keeps ``visible_content`` as its generic
    presentation-level fallback.
    """
    from curnt.modules.registry import module_definition

    definition = module_definition(kind)
    resolver = getattr(definition, "configured_trigger_fingerprint", None) if definition is not None else None
    out: list[Any] = []
    for trigger in list(triggers)[:2]:
        key = str(trigger or "").strip()
        if not key:
            continue
        value = resolver(key, states, entities, display_design=display_design) if callable(resolver) else None
        if value is not None:
            out.append(value)
        elif key == "visible_content":
            out.append((key, semantic_fingerprint(kind, states, entities, display_design=display_design)))
    return tuple(out)

def night_presentation_transition(previous: str | None, current: str) -> bool:
    """Night entry/exit is a presentation event, not a module cadence."""
    return previous is not None and (previous == "night") != (current == "night")


@dataclass
class RefreshGate:
    minimum_minutes: int = 5
    last_render: datetime | None = None
    last_fingerprint: tuple | None = None
    pending: bool = False
    pending_until: datetime | None = None

    def _next_boundary(self, now: datetime) -> datetime:
        return next_wall_slot_boundary(now, max(1, int(self.minimum_minutes)) * 60)

    def decide(self, now: datetime, fingerprint: tuple, *, night_transition: bool = False) -> bool:
        """Return whether a new software frame should be rendered.

        Fingerprints remain a cheap timing hint, but are deliberately not the final
        authority for E-Paper writes. At each regular boundary a candidate frame is
        rendered so time-derived or previously untracked visible changes cannot be
        missed. EPaperDisplay performs the final pixel-for-pixel equality check.
        """
        if night_transition:
            # This is a new presentation, not a periodic content update.
            self.last_render = now
            self.last_fingerprint = fingerprint
            self.pending = False
            self.pending_until = None
            return True
        changed = fingerprint != self.last_fingerprint
        if self.last_render is None:
            if not self.pending:
                self.pending_until = self._next_boundary(now)
                self.pending = True
        elif changed and not self.pending:
            self.pending_until = self._next_boundary(now)
            self.pending = True
        elif not self.pending:
            # Safety against incomplete semantic fingerprints: calculate one frame
            # on every regular boundary. Pixel-identical frames never touch hardware.
            self.pending_until = self._next_boundary(self.last_render)
            if self.pending_until <= self.last_render:
                # A frame at an exact slot boundary has already consumed it.
                self.pending_until = datetime.fromtimestamp(
                    self.last_render.timestamp() + max(1, int(self.minimum_minutes)) * 60,
                    tz=self.last_render.tzinfo,
                )
            self.pending = True

        if self.pending_until is not None and now < self.pending_until:
            return False

        self.last_fingerprint=fingerprint
        self.last_render=now
        self.pending=False
        self.pending_until=None
        return True
