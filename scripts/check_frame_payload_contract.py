#!/usr/bin/env python3
"""Regression checks for per-frame normalized payload memoization."""
from __future__ import annotations

from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from curnt.models import EntityState
from curnt.render.context import FramePayloadCache, RenderContext
from curnt.modules.printer import PrinterModule
from curnt.modules.public_transport.module import PublicTransportModule
from curnt.modules.football import FootballModule


def main() -> int:
    now = datetime(2026, 9, 7, 12, 0, tzinfo=ZoneInfo("Europe/Berlin"))
    states = {
        "sensor.printer": EntityState(entity_id="sensor.printer", state="printing", attributes={"progress": 42}),
        "sensor.departures": EntityState(entity_id="sensor.departures", state="ok", attributes={"departures": []}),
    }
    entities = {"printer": "sensor.printer", "public_transport": "sensor.departures"}
    cache = FramePayloadCache()
    context = RenderContext(
        entities=entities,
        timezone="Europe/Berlin",
        printer_provider="prusalink",
        public_transport_config={},
        payloads=cache,
    )

    printer_calls = 0
    from curnt.services import data as data_service
    original_printer = data_service.printer_data

    def counted_printer(*args, **kwargs):
        nonlocal printer_calls
        printer_calls += 1
        return original_printer(*args, **kwargs)

    with patch.object(data_service, "printer_data", counted_printer):
        first = cache.printer(states, entities, context.timezone, context.printer_provider, ())
        second = cache.printer(states, entities, context.timezone, context.printer_provider, ())
        assert first is second
        assert printer_calls == 1, f"printer payload normalized {printer_calls} times"

    transport_calls = 0
    from curnt.modules.public_transport import service as transport_service
    original_transport = transport_service.build_transport_items

    def counted_transport(*args, **kwargs):
        nonlocal transport_calls
        transport_calls += 1
        return original_transport(*args, **kwargs)

    with patch.object(transport_service, "build_transport_items", counted_transport):
        first = cache.transport(states, entities, max_minutes=30, max_items=6, config={})
        second = cache.transport(states, entities, max_minutes=30, max_items=6, config={})
        assert first is second
        assert transport_calls == 1, f"transport payload normalized {transport_calls} times"

    # Relevance uses the same per-frame cache as rendering. These calls must not
    # create a second normalized payload when the renderer asks for it next.
    PrinterModule().overview_has_content(states, entities, view="day", now=now, render_context=context)
    cache.printer(states, entities, context.timezone, context.printer_provider, ())
    assert printer_calls == 1

    PublicTransportModule().overview_has_content(states, entities, view="day", now=now, render_context=context)
    cache.transport(states, entities, max_minutes=30, max_items=6, config={})
    assert transport_calls == 1

    football_states = {
        "sensor.football": EntityState(
            entity_id="sensor.football", state="PRE",
            attributes={"team_name": "A", "opponent_name": "B", "date": "2026-09-08T18:00:00+00:00"},
        )
    }
    football_entities = {"football_primary": "sensor.football"}
    football_context = RenderContext(entities=football_entities, timezone="Europe/Berlin", payloads=FramePayloadCache())
    from curnt.screens import common as common_screen
    original_football = common_screen.football_lines
    football_calls = 0

    def counted_football(*args, **kwargs):
        nonlocal football_calls
        football_calls += 1
        return original_football(*args, **kwargs)

    with patch.object(common_screen, "football_lines", counted_football):
        FootballModule().overview_has_content(
            football_states, football_entities, view="morning", now=now, render_context=football_context
        )
        football_context.payloads.football_lines(
            football_states, football_entities, include_post=True, timezone_name=football_context.timezone
        )
        assert football_calls == 1, f"football payload normalized {football_calls} times"

    print("frame payload contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
