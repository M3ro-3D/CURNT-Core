from __future__ import annotations
from curnt.modules.meshcoretastic.render import draw_overview as draw_meshcore_overview

from datetime import datetime, timedelta

from curnt.models import EntityState
from curnt.render.canvas import Canvas
from curnt.render.context import RenderContext
from curnt.modules.public_transport.render import draw_transport_items
from curnt.modules.public_transport.service import build_transport_items
from curnt.screens.common import football_lines, combined_weather_values
from curnt.screens.warnings import active_nina, draw_nina
from curnt.screens.overview_notification import draw_overview_notification
from curnt.services.data import format_temp, printer_data


WEEKDAYS = (
    "Montag",
    "Dienstag",
    "Mittwoch",
    "Donnerstag",
    "Freitag",
    "Samstag",
    "Sonntag",
)

MONTHS = (
    "",
    "Jan.",
    "Feb.",
    "März",
    "Apr.",
    "Mai",
    "Juni",
    "Juli",
    "Aug.",
    "Sep.",
    "Okt.",
    "Nov.",
    "Dez.",
)


def formatted_date(now: datetime) -> str:
    """Erzeugt kompakt zum Beispiel: Donnerstag 3. Sep. 26."""
    weekday = WEEKDAYS[now.weekday()]
    month = MONTHS[now.month]
    return f"{weekday} {now.day}. {month} {now:%y}"



def parse_match_date(value: object) -> datetime | None:
    """Liest ein ISO-Datum aus einem Team-Tracker-Attribut."""
    if value is None:
        return None

    text = str(value).strip()

    if not text:
        return None

    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def football_within_fourteen_days(
    states: dict[str, EntityState],
    entities: dict[str, str],
    now: datetime,
) -> bool:
    """Prüft Team-Tracker-Sensoren auf Live- oder baldige Spiele."""
    candidates: list[EntityState] = []

    # Zuerst gezielt alle passend benannten Entity-Zuordnungen prüfen.
    for key, entity_id in entities.items():
        key_text = str(key).lower()

        if not any(
            word in key_text
            for word in (
                "football",
                "team",
                "bvb",
                "dortmund",
                "freiburg",
            )
        ):
            continue

        entity = states.get(str(entity_id))

        if entity is not None and entity not in candidates:
            candidates.append(entity)

    # Fallback für Team-Tracker-Sensoren, falls die Mapping-Namen
    # anders lauten. Es werden nur Entitäten mit typischen
    # Team-Tracker-Attributen berücksichtigt.
    for entity in states.values():
        attributes = entity.attributes or {}

        if (
            "date" in attributes
            and (
                "team_abbr" in attributes
                or "opponent_abbr" in attributes
            )
            and entity not in candidates
        ):
            candidates.append(entity)

    fourteen_days = timedelta(days=14)

    for entity in candidates:
        state = str(entity.state or "").upper()

        # Ein laufendes oder von Team Tracker noch als POST geführtes Spiel
        # bleibt relevant. POST ist fachlich das zuletzt beendete Spiel und
        # bleibt sichtbar, bis die Integration selbst wieder auf PRE wechselt.
        if state in {"IN", "POST"}:
            return True

        # Nicht angesetzte Spiele ignorieren.
        if state not in {"PRE", "SCHEDULED"}:
            continue

        match_date = parse_match_date(
            (entity.attributes or {}).get("date")
        )

        if match_date is None:
            continue

        comparison_now = now

        # Beide Werte für den Vergleich auf dieselbe
        # Zeitzonenbehandlung bringen.
        if match_date.tzinfo is not None:
            if comparison_now.tzinfo is None:
                comparison_now = datetime.now(
                    match_date.tzinfo
                )
            else:
                comparison_now = comparison_now.astimezone(
                    match_date.tzinfo
                )
        elif comparison_now.tzinfo is not None:
            match_date = match_date.replace(
                tzinfo=comparison_now.tzinfo
            )

        remaining = match_date - comparison_now

        if timedelta(0) <= remaining <= fourteen_days:
            return True

    return False


def render(
    canvas: Canvas,
    states: dict[str, EntityState],
    entities: dict[str, str],
    now: datetime,
    context: RenderContext,
    external_renderer=None,
) -> None:
    show_time = bool(context.day_show_time)
    # The date is structural Overview context and is always shown. Only the
    # clock is optional. Notifications remain independent from both.
    canvas.centered(formatted_date(now), 25, 30)
    if show_time:
        canvas.centered(f"{now:%H:%M}", 60, 67)

    weather_enabled = context.enabled("weather", True)
    weather = combined_weather_values(states, entities, now, context)
    warnings = active_nina(states, entities) if bool(context.overview_warning_visible) else []
    overview_notification = context.overview_notification
    football = context.payloads.football_lines(states, entities, include_post=True, timezone_name=context.timezone) if context.enabled("football", True) else []
    printer = context.payloads.printer(states, entities, context.timezone, context.printer_provider, context.printer_material_entities) if context.enabled("printer", True) else None
    transport_enabled = context.enabled("public_transport", True)
    departures = context.payloads.transport(states, entities, max_minutes=30, max_items=6, config=context.public_transport_config) if transport_enabled else []
    selected = list(context.overview_selected_ids)
    if not selected:
        selected = [mid for mid in ("warnings", "weather", "football", "printer", "public_transport") if context.enabled(mid, False)]

    compact = bool(printer or warnings or overview_notification is not None or ("football" in selected and football))
    label_size, value_size, info_size, block_gap = ((21, 30, 22, 3) if compact else (24, 38, 26, 7))
    # With the clock hidden, reclaim only its vertical space; the date remains.
    # A NINA notification is still drawn first and remains a separate layer.
    canvas.y = (146 if compact else 151) if show_time else (78 if compact else 86)

    def draw_weather_block():
        if not weather_enabled:
            return
        canvas.centered_text("Innen / Außen", size=label_size, bold=False, spacing=3, max_lines=1)
        canvas.centered_text(f"{format_temp(weather['inside'])} / {format_temp(weather['outside'])}", size=value_size, bold=True, spacing=block_gap, max_lines=1)
        canvas.centered_text("Heute min / max", size=label_size, bold=False, spacing=3, max_lines=1)
        canvas.centered_text(f"{format_temp(weather['low'])} / {format_temp(weather['high'])}", size=value_size, bold=True, spacing=block_gap + 2, max_lines=1)
        canvas.y += 12
        if weather["ventilation"]:
            canvas.centered_text(weather["ventilation"], size=info_size, bold=True, spacing=6, max_lines=2)
            canvas.y += 14
        canvas.centered_text(weather["rain"], size=info_size, bold=False, spacing=5, max_lines=2)
        canvas.y += 12

    def draw_football_block():
        live = [line for line in football if "(LIVE)" in line]
        upcoming = [line for line in football if "(LIVE)" not in line]
        if not (live or upcoming):
            return
        canvas.centered_section("Fußball", size=22 if compact else 26, gap=3 if compact else 7)
        for line in (live + upcoming)[:2]:
            canvas.centered_text(line, size=21 if compact else 27, bold="(LIVE)" in line, spacing=8, max_lines=1)
        canvas.y += 12

    def draw_printer_block():
        if not printer:
            return
        canvas.centered_section(context.printer_display_name, size=22, gap=3)
        nozzle = "–" if printer["nozzle"] is None else f"{printer['nozzle']:.0f}°"
        bed = "–" if printer.get("bed") is None else f"{printer['bed']:.0f}°"
        canvas.centered_segments([("Material: ", True), (str(printer["material"]), False), ("   Düse: ", True), (nozzle, False), ("   Bett: ", True), (bed, False)], size=19, spacing=8)
        if printer["status"] == "paused":
            canvas.centered_text("Pausiert", size=22, bold=True, spacing=6, max_lines=1)
        elif printer["progress"] < 1:
            canvas.centered_text("Vorbereitung", size=22, bold=True, spacing=6, max_lines=1)
        canvas.progress_labeled(printer["progress"], height=30, text_size=18)
        if printer["finish"]:
            canvas.centered_text(f"Fertig ca. {printer['finish']:%H:%M}", size=20, bold=True, spacing=4, max_lines=1)


    def draw_meshcore_block():
        entries = tuple(context.meshcore_overview_entries or ())
        if not entries:
            return
        draw_meshcore_overview(canvas, entries, compact_screen=compact)
        canvas.y += 6

    def draw_transport_block():
        if not transport_enabled:
            return
        # Keep the module boundary visible even though the old heading was removed.
        canvas.y += 8
        canvas.rule()
        canvas.y += 12
        draw_transport_items(canvas, departures, size=21 if compact else 27)

    # NINA is a notification layer, not a visual Overview module. Draw it once
    # below the optional date/time header and keep all visual slots available.
    notification_drawn = False
    if warnings:
        draw_nina(canvas, warnings, full=False, leading_rule=False)
        notification_drawn = True
    elif overview_notification is not None:
        draw_overview_notification(canvas, overview_notification, leading_rule=False)
        notification_drawn = True

    for module_id in selected:
        if module_id == "weather":
            if notification_drawn and weather_enabled:
                # Optionaler Datum/Uhrzeit-Kopf + Notification bilden den Kopfblock;
                # erst zum Wetter hin wird optisch getrennt.
                canvas.y += 12
                canvas.rule()
                canvas.y += 14
            draw_weather_block()
        elif module_id == "football": draw_football_block()
        elif module_id == "printer": draw_printer_block()
        elif module_id == "public_transport": draw_transport_block()
        elif module_id == "meshcoretastic": draw_meshcore_block()
        elif external_renderer is not None: external_renderer(module_id)
