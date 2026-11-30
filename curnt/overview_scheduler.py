from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from curnt.display.refresh import configured_refresh_seconds, wall_slot_id
from curnt.models import EntityState
from curnt.overview_refresh import overview_event_repeat_active, overview_time_enabled


@dataclass
class OverviewScheduleState:
    regular_slot: int | None = None
    runtime_view: str | None = None
    last_event_refresh_at: float | None = None


@dataclass(frozen=True)
class OverviewScheduleDecision:
    key: str
    current_slot: int
    runtime_view: str
    regular_due: bool = False
    event_repeat_due: bool = False
    view_transition_due: bool = False

    @property
    def should_recompute(self) -> bool:
        return self.regular_due or self.event_repeat_due or self.view_transition_due


class OverviewScheduler:
    """One master-side truth for Overview recomputation timing.

    This component owns only *when a new desired Overview frame should be
    recomputed*. It deliberately knows nothing about physical E-Paper safety;
    local/remote output adapters and ultimately the node remain responsible for
    framebuffer de-duplication and panel minimum intervals.

    The configured Overview interval has exactly three timing roles:
      * regular wall-clock cadence when enabled,
      * cooldown for explicit HA Overview events,
      * repeat cadence while an activation-owned event entity remains ``on``.
    """

    def __init__(self) -> None:
        self._states: dict[str, OverviewScheduleState] = {}

    def discard(self, key: str) -> None:
        self._states.pop(str(key), None)

    def state(self, key: str) -> OverviewScheduleState:
        return self._states.setdefault(str(key), OverviewScheduleState())

    @staticmethod
    def _interval_seconds(config: dict, panel: str) -> int:
        return configured_refresh_seconds(dict(config.get("display", {})), panel)

    def seed(
        self,
        key: str,
        config: dict,
        panel: str,
        now: datetime,
        runtime_view: str,
        states: Mapping[str, EntityState],
    ) -> None:
        current = self.state(key)
        interval = self._interval_seconds(config, panel)
        current.regular_slot = wall_slot_id(now, interval)
        current.runtime_view = str(runtime_view)
        if overview_event_repeat_active(config, states) and current.last_event_refresh_at is None:
            # The currently visible/boot frame already represents the active
            # room. Start the repeat clock instead of immediately writing again.
            current.last_event_refresh_at = now.timestamp()

    def explicit_event_allowed(
        self,
        key: str,
        config: dict,
        panel: str,
        now: datetime,
        *,
        commit: bool = False,
    ) -> bool:
        current = self.state(key)
        interval = self._interval_seconds(config, panel)
        last = current.last_event_refresh_at
        allowed = last is None or (now.timestamp() - float(last)) >= interval
        if allowed and commit:
            current.last_event_refresh_at = now.timestamp()
        return allowed

    def evaluate_tick(
        self,
        key: str,
        config: dict,
        panel: str,
        now: datetime,
        runtime_view: str,
        states: Mapping[str, EntityState],
    ) -> OverviewScheduleDecision:
        key = str(key)
        current = self.state(key)
        interval = self._interval_seconds(config, panel)
        slot = wall_slot_id(now, interval)
        view = str(runtime_view)

        # First observation establishes the baseline and never creates a second
        # boot write merely because the scheduler itself was not initialized yet.
        if current.regular_slot is None or current.runtime_view is None:
            self.seed(key, config, panel, now, view, states)
            return OverviewScheduleDecision(key=key, current_slot=slot, runtime_view=view)

        regular_due = bool(overview_time_enabled(config) and slot != current.regular_slot)
        view_transition_due = bool(view != current.runtime_view)

        event_repeat_due = False
        if overview_event_repeat_active(config, states):
            if current.last_event_refresh_at is None:
                current.last_event_refresh_at = now.timestamp()
            elif now.timestamp() - float(current.last_event_refresh_at) >= interval:
                event_repeat_due = True

        return OverviewScheduleDecision(
            key=key,
            current_slot=slot,
            runtime_view=view,
            regular_due=regular_due,
            event_repeat_due=event_repeat_due,
            view_transition_due=view_transition_due,
        )

    def commit(self, decision: OverviewScheduleDecision, now: datetime) -> None:
        current = self.state(decision.key)
        if decision.regular_due:
            current.regular_slot = decision.current_slot
        if decision.view_transition_due:
            current.runtime_view = decision.runtime_view
        if decision.event_repeat_due:
            current.last_event_refresh_at = now.timestamp()
