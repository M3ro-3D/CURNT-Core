from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from curnt.models import EntityState
from curnt.render.canvas import Canvas
from curnt.render.context import RenderContext
from curnt.modules.weather import weather_values
from curnt.modules.ventilation import VentilationCriteria, ventilation_hint
from curnt.services.data import (
    football_summary, football_display_abbr, format_speed, format_temp,
)

WEEKDAYS = ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"]
MONTHS = ["Januar","Februar","März","April","Mai","Juni","Juli","August",
          "September","Oktober","November","Dezember"]


def german_date(now: datetime) -> str:
    return f"{WEEKDAYS[now.weekday()]}, {now.day}. {MONTHS[now.month - 1]} {now.year}"



def combined_weather_values(states: Mapping[str, EntityState], e: Mapping[str, str], now: datetime, context: RenderContext) -> dict[str, Any]:
    values = dict(context.payloads.weather(states, e, now, context.timezone, context.weather_hourly_forecast))
    if context.enabled("ventilation", True):
        criteria = VentilationCriteria.from_mapping(context.ventilation_config)
        values["ventilation"] = ventilation_hint(values, now, criteria)
    else:
        values["ventilation"] = None
    return values

def draw_weather(canvas: Canvas, w: dict[str, Any], tomorrow: bool = False) -> None:
    canvas.centered_section("Wetter", size=22, gap=3)
    canvas.row("Innen / außen", f"{format_temp(w['inside'])} / {format_temp(w['outside'])}", 21)
    if tomorrow:
        canvas.row("Morgen:",
                   f"{format_temp(w['tomorrow_low'])} / {format_temp(w['tomorrow_high'])}", 20)
    else:
        canvas.row("Heute tief / hoch", f"{format_temp(w['low'])} / {format_temp(w['high'])}", 20)
    wind = format_speed(w["wind"])
    if w["gusts"] is not None:
        wind += f" · Böen {format_speed(w['gusts'])}"
    canvas.centered_text(f"Wind: {wind}", size=19, bold=False, max_lines=1)
    rain_text = (
        w.get("rain_tomorrow", w.get("rain", ""))
        if tomorrow
        else w.get("rain_today", w.get("rain", ""))
    )
    canvas.centered_text(rain_text, size=19, bold=False, max_lines=2)
    if w["ventilation"]:
        canvas.centered_text(w["ventilation"], size=20, bold=False, max_lines=2)


def football_lines(
    states: Mapping[str, EntityState],
    e: Mapping[str, object],
    include_post: bool = True,
    include_date: bool = False,
    *,
    timezone_name: str = "UTC",
) -> list[str]:
    result: list[str] = []

    for entity_key, fallback in (
        ("football_primary", "Team"),
        ("football_secondary", "Team"),
    ):
        entity = states.get(e.get(entity_key, ""))
        if not entity:
            continue
        if not include_post and entity.state.upper() == "POST":
            continue
        attrs = entity.attributes
        label = football_display_abbr(
            attrs.get("team_abbr")
            or attrs.get("team_long_name")
            or attrs.get("friendly_name")
            or fallback
        )
        line = football_summary(
            entity, label, timezone_name,
            include_date=include_date,
        )
        if line:
            result.append(line)
    return result




