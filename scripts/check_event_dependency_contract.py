#!/usr/bin/env python3
"""Regression checks for one-pass HA dependency work per state_changed event."""
from __future__ import annotations

from types import SimpleNamespace

from curnt.app_events import AppEventsMixin, _DisplayEventEvaluation
from curnt.dependency_index import DisplayDependencyIndex, DisplayDependencyPlan
from curnt.models import EntityState


def state(entity_id: str, value: str) -> EntityState:
    return EntityState(entity_id=entity_id, state=value, attributes={}, last_changed="", last_updated="")


class FakeHA:
    def __init__(self):
        self.calls = []
        self.values = {
            "sensor.changed": state("sensor.changed", "new"),
            "sensor.shared": state("sensor.shared", "x"),
            "sensor.light_only": state("sensor.light_only", "on"),
        }

    def snapshot(self, ids=None):
        wanted = set(ids or self.values)
        self.calls.append(wanted)
        return {key: self.values[key] for key in wanted if key in self.values}


class Harness(AppEventsMixin):
    def __init__(self):
        self.ha = FakeHA()
        self.plan_calls = []

    def _dependency_plan_for_target(self, target, manifests):
        self.plan_calls.append(str(target.device_id))
        ids = frozenset({"sensor.changed", "sensor.shared"} if target.device_id == "a" else {"sensor.shared", "sensor.light_only"})
        return DisplayDependencyPlan(DisplayDependencyIndex({}), ids)


def main() -> int:
    app = Harness()
    targets = (SimpleNamespace(device_id="a"), SimpleNamespace(device_id="b"))
    plans = app._dependency_plans_for_targets(targets, ())
    assert app.plan_calls == ["a", "b"], app.plan_calls

    all_ids = app._state_entity_ids_for_targets(targets, plans)
    assert all_ids == frozenset({"sensor.changed", "sensor.shared", "sensor.light_only"})

    # Event routing already captured changed/shared. Lighting must fetch only
    # the one remaining entity instead of taking a second complete snapshot.
    evaluation = _DisplayEventEvaluation(
        referenced=True,
        states={"sensor.changed": app.ha.values["sensor.changed"], "sensor.shared": app.ha.values["sensor.shared"]},
    )
    merged = app._lighting_states_for_evaluation(evaluation, all_ids)
    assert set(merged) == set(all_ids)
    assert app.ha.calls == [{"sensor.light_only"}], app.ha.calls

    # If the event snapshot is already complete, lighting must reuse the exact
    # same mapping instead of allocating an identical dictionary.
    complete = _DisplayEventEvaluation(referenced=True, states=merged)
    reused = app._lighting_states_for_evaluation(complete, all_ids)
    assert reused is merged
    assert app.ha.calls == [{"sensor.light_only"}], app.ha.calls

    print("event dependency contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
