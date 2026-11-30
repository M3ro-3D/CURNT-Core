#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timezone

from curnt.evaluation_context import EvaluationContext
from curnt.models import EntityState
from curnt.render.context import FramePayloadCache
from curnt.content_renderer import RenderServices, _render_context_for_display
from curnt.state_transition import StateTransition
import curnt.trigger_policy as trigger_policy


def _state(entity_id: str, value: str) -> EntityState:
    return EntityState(entity_id=entity_id, state=value, attributes={}, last_changed=None, last_updated=None)


def main() -> None:
    now = datetime(2026, 9, 7, 20, 0, tzinfo=timezone.utc)
    data = {
        "local": {"timezone": "UTC", "language": "de"},
        "display_design": {"mode": "overview"},
        "entities": {"temperature_outdoor": "sensor.outdoor"},
        "modules": {"weather": {"enabled": True}},
    }
    states = {"sensor.outdoor": _state("sensor.outdoor", "18")}

    frame = EvaluationContext.for_frame(data, states, now=now)
    assert frame.modules.states is frame.states
    assert frame.modules.data is frame.data
    assert isinstance(frame.payloads, FramePayloadCache)

    render_context, manager = _render_context_for_display(
        frame.data,
        frame.states,
        view=frame.view,
        now=frame.now,
        services=RenderServices(evaluation_context=frame),
    )
    assert render_context.payloads is frame.payloads, "renderer created a second per-frame payload cache"
    assert manager is frame.modules.manager, "renderer rebuilt the module manager"

    old = _state("sensor.outdoor", "17")
    new = _state("sensor.outdoor", "18")
    transition = StateTransition.from_after(old, new, states)
    plan = object()
    event = EvaluationContext.for_event(data, transition, view="day", now=now, dependency_plan=plan)
    assert event.transition is transition
    assert event.dependency_plan is plan
    assert event.states is transition.after

    calls = []
    original = trigger_policy.event_changes_module
    try:
        def fake(*args, **kwargs):
            calls.append(args[1])
            return True
        trigger_policy.event_changes_module = fake
        assert event.changes_module("weather") is True
        assert event.changes_module("weather") is True
    finally:
        trigger_policy.event_changes_module = original
    assert calls == ["weather"], "event module decision was evaluated more than once"

    print("evaluation context contract: OK")


if __name__ == "__main__":
    main()
