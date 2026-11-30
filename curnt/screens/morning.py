from __future__ import annotations

from datetime import datetime
from curnt.models import EntityState
from curnt.modules.public_transport.render import draw_transport_items
from curnt.modules.public_transport.service import build_transport_items
from curnt.render.canvas import Canvas
from curnt.render.context import RenderContext
from curnt.screens.common import (
    combined_weather_values,
    draw_weather,
    football_lines,
    german_date,
)
from curnt.screens.warnings import active_nina, draw_nina
from curnt.screens.overview_notification import draw_overview_notification
from curnt.modules.meshcoretastic.render import draw_overview as draw_meshcore_overview


def render(
    canvas: Canvas,
    states: dict[str, EntityState],
    entities: dict[str, str],
    now: datetime,
    context: RenderContext,
    external_renderer=None,
) -> None:
    canvas.title("Guten Morgen!", 34, centered=True)
    canvas.centered_text(german_date(now), size=21, bold=False, max_lines=1)
    selected = list(context.overview_selected_ids)
    if not selected:
        selected = [mid for mid in ("warnings", "weather", "public_transport", "football") if context.enabled(mid, False)]
    warnings = active_nina(states, entities) if bool(context.overview_warning_visible) else []
    overview_notification = context.overview_notification
    if warnings:
        draw_nina(canvas, warnings, full=False, leading_rule=False)
    elif overview_notification is not None:
        draw_overview_notification(canvas, overview_notification, leading_rule=False)
    departures = context.payloads.transport(states, entities, max_minutes=30, max_items=6, config=context.public_transport_config) if context.enabled("public_transport", True) else []
    football = context.payloads.football_lines(states, entities, include_post=True, timezone_name=context.timezone) if context.enabled("football", True) else []
    for module_id in selected:
        if module_id == "weather" and context.enabled("weather", True):
            draw_weather(canvas, combined_weather_values(states, entities, now, context))
        elif module_id == "public_transport" and context.enabled("public_transport", True):
            canvas.centered_section("Nächste Abfahrten", size=21, gap=3); draw_transport_items(canvas, departures, size=18)
        elif module_id == "football" and football:
            canvas.centered_section("Fußball", size=22, gap=3)
            for line in football[:2]: canvas.text(line, size=19, bold="(LIVE)" in line, spacing=5, max_lines=1)
        elif module_id == "meshcoretastic" and context.meshcore_overview_entries:
            draw_meshcore_overview(canvas, context.meshcore_overview_entries, compact_screen=True)
        elif external_renderer is not None:
            external_renderer(module_id)
