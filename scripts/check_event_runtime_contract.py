#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from curnt.models import EntityState
from curnt.state_transition import StateTransition
from curnt.evaluation_context import EvaluationContext


def state(entity_id: str, value: str) -> EntityState:
    return EntityState(entity_id=entity_id, state=value, attributes={}, last_changed="", last_updated="")


def main() -> int:
    old = state("sensor.changed", "old")
    new = state("sensor.changed", "new")
    after = {"sensor.changed": new, "sensor.other": state("sensor.other", "x")}
    transition = StateTransition.from_after(old, new, after)
    assert transition.after["sensor.changed"].state == "new"
    assert transition.before["sensor.changed"].state == "old"
    assert transition.before["sensor.other"] is transition.after["sensor.other"]

    config = {
        "display_design": {"mode": "overview"},
        "modules": {"weather": {"enabled": True, "visibility": ["day"]}},
        "entities": {"outside_temperature": "sensor.changed"},
    }
    evaluator = EvaluationContext.for_event(config, transition, view="day", now=datetime.now(timezone.utc))
    with patch("curnt.trigger_policy.event_changes_module", return_value=True) as wrapped:
        assert evaluator.changes_module("weather") is True
        assert evaluator.changes_module("weather") is True
        assert wrapped.call_count == 1, "same module must be evaluated at most once per event/display"

    print("event runtime contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
