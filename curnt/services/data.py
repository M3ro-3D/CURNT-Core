from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from curnt.models import EntityState


def timezone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(str(name or "UTC"))
    except Exception:
        return ZoneInfo("UTC")


def state_value(states: Mapping[str, EntityState], entity_id: str | None,
                default: str = "–") -> str:
    if not entity_id:
        return default
    item = states.get(entity_id)
    if not item or item.state.lower() in {"unknown", "unavailable", "none", ""}:
        return default
    return item.state


def number(states: Mapping[str, EntityState], entity_id: str | None) -> float | None:
    raw = state_value(states, entity_id, "")
    try:
        value = float(str(raw).replace(",", "."))
        return None if math.isnan(value) or math.isinf(value) else value
    except (TypeError, ValueError):
        return None


def format_temp(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}°C".replace(".0°C", "°C")


def format_speed(value: float | None) -> str:
    return "–" if value is None else f"{value:.0f} km/h"


def load_json(path: str) -> dict[str, Any]:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            result = json.load(handle)
            return result if isinstance(result, dict) else {}
    except Exception:
        return {}


def parse_datetime(value: Any, tz_name: str = "UTC") -> datetime | None:
    if value in (None, "", "unknown", "unavailable"):
        return None
    tz = timezone(tz_name)
    try:
        if isinstance(value, (int, float)):
            timestamp = value / 1000 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(timestamp, tz)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=tz)
        return parsed.astimezone(tz)
    except Exception:
        return None


def hourly_text_values(entity: EntityState | None, tz_name: str) -> list[tuple[datetime, str]]:
    """Return an entity's hourly ``data`` series without coercing values to numbers."""
    if not entity:
        return []
    result: list[tuple[datetime, str]] = []
    for item in entity.attributes.get("data", []):
        if not isinstance(item, dict):
            continue
        when = parse_datetime(item.get("datetime"), tz_name)
        value = str(item.get("value") or "").strip()
        if when is not None and value:
            result.append((when, value))
    return sorted(result, key=lambda item: item[0])


def hourly_values(entity: EntityState | None, tz_name: str) -> list[tuple[datetime, float]]:
    if not entity:
        return []
    result: list[tuple[datetime, float]] = []
    for item in entity.attributes.get("data", []):
        if not isinstance(item, dict):
            continue
        when = parse_datetime(item.get("datetime"), tz_name)
        try:
            value = float(item.get("value"))
        except (TypeError, ValueError):
            continue
        if when is not None:
            result.append((when, value))
    return sorted(result, key=lambda item: item[0])


def daily_min_max(
    entity: EntityState | None,
    target_date,
    tz_name: str = "UTC",
    start_hour: int = 6,
    end_hour: int = 22,
) -> tuple[float | None, float | None]:
    """Ermittelt Tiefst- und Höchstwert eines Tages aus dem DWD-data-Attribut.

    Das Zeitfenster umfasst standardmäßig 06:00 bis einschließlich 22:00 Uhr
    in der lokalen Zeitzone.
    """
    values = [
        value
        for when, value in hourly_values(entity, tz_name)
        if when.date() == target_date
        and start_hour <= when.hour <= end_hour
    ]
    if not values:
        return None, None
    return min(values), max(values)


def min_max_between(
    entity: EntityState | None,
    start: datetime,
    end: datetime,
    tz_name: str = "UTC",
) -> tuple[float | None, float | None]:
    """Ermittelt Tiefst- und Höchstwert in einem lokalen, auch tagesübergreifenden Zeitfenster."""
    tz = timezone(tz_name)
    local_start = start if start.tzinfo is not None else start.replace(tzinfo=tz)
    local_end = end if end.tzinfo is not None else end.replace(tzinfo=tz)
    local_start = local_start.astimezone(tz)
    local_end = local_end.astimezone(tz)
    values = [
        value
        for when, value in hourly_values(entity, tz_name)
        if local_start <= when <= local_end
    ]
    if not values:
        return None, None
    return min(values), max(values)


def rain_summary(
    states: dict[str, EntityState],
    probability_entity: str | None,
    precipitation_entity: str | None,
    now: datetime,
    tz_name: str = "UTC",
    target_date=None,
    condition_entity: str | None = None,
    condition_values: object | None = None,
) -> str:
    """Fasst die Regenprognose für einen bestimmten Kalendertag zusammen."""

    if target_date is None:
        target_date = now.date()

    is_today = target_date == now.date()
    day_label = "Heute" if is_today else "Morgen"

    probability = hourly_values(
        states.get(probability_entity or ""),
        tz_name,
    )
    precipitation = hourly_values(
        states.get(precipitation_entity or ""),
        tz_name,
    )
    if isinstance(condition_values, list):
        conditions = {}
        zone = ZoneInfo(tz_name)
        for item in condition_values:
            if not isinstance(item, dict):
                continue
            raw_when = item.get("datetime")
            value = item.get("condition")
            if not raw_when or value is None:
                continue
            try:
                when = datetime.fromisoformat(str(raw_when).replace("Z", "+00:00")).astimezone(zone)
                conditions[when.replace(minute=0, second=0, microsecond=0)] = str(value)
            except (TypeError, ValueError):
                continue
    else:
        conditions = dict(hourly_text_values(states.get(condition_entity or ""), tz_name))

    def is_thunderstorm(when: datetime) -> bool:
        value = conditions.get(when, "").strip().lower().replace("_", "-")
        return value == "lightning-rainy" or "gewitter" in value

    def classified_window_text(windows: list[tuple[datetime, datetime]]) -> str | None:
        # Thunderstorms never create precipitation windows. They only split an
        # already-valid rain window into rain/thunder/rain segments.
        segments: list[tuple[str, datetime, datetime]] = []
        has_thunder = False
        for window_start, window_end in windows:
            cursor = window_start
            while cursor < window_end:
                kind = "Gewitter" if is_thunderstorm(cursor) else "Regen"
                has_thunder = has_thunder or kind == "Gewitter"
                segment_end = min(cursor + timedelta(hours=1), window_end)
                if segments and segments[-1][0] == kind and segments[-1][2] == cursor:
                    previous_kind, previous_start, _ = segments[-1]
                    segments[-1] = (previous_kind, previous_start, segment_end)
                else:
                    segments.append((kind, cursor, segment_end))
                cursor = segment_end
        if not has_thunder:
            return None
        return " · ".join(
            f"{kind} {start:%H:%M}–{end:%H:%M}"
            for kind, start, end in segments
        )

    probability_for_day = sorted(
        (item for item in probability if item[0].date() == target_date),
        key=lambda item: item[0],
    )
    precipitation_for_day = sorted(
        (item for item in precipitation if item[0].date() == target_date),
        key=lambda item: item[0],
    )

    if probability_for_day:
        # Hysterese gegen flackernde Mini-Fenster:
        # - ein Fenster startet erst bei >= 60 %
        # - 50..59 % halten ein laufendes Fenster offen
        # - unter 50 % endet es
        # - danach startet erst >= 60 % wieder ein neues Fenster
        windows: list[tuple[datetime, datetime, float]] = []
        start: datetime | None = None
        last_when: datetime | None = None
        maximum = 0.0

        for when, value in probability_for_day:
            if start is None:
                if value >= 60:
                    start = when
                    last_when = when
                    maximum = value
                continue

            if value < 50:
                windows.append((start, when, maximum))
                start = None
                last_when = None
                maximum = 0.0
                continue

            last_when = when
            maximum = max(maximum, value)

        if start is not None and last_when is not None:
            windows.append((start, last_when + timedelta(hours=1), maximum))

        if not windows:
            return f"{day_label} bleibt es trocken."

        classified = classified_window_text([(start, end) for start, end, _ in windows])
        window_text = classified or " · ".join(
            f"{window_start:%H:%M}–{window_end:%H:%M}"
            for window_start, window_end, _ in windows
        )
        maximum = max(item[2] for item in windows)
        return f"{window_text}, bis {maximum:.0f}%." if classified else f"Regen {window_text}, bis {maximum:.0f}%."

    # Fallback für Integrationen ohne Wahrscheinlichkeitsreihe: positive
    # Niederschlagsmengen ebenfalls als getrennte zusammenhängende Fenster.
    rainy = [(when, value) for when, value in precipitation_for_day if value > 0]
    if not rainy:
        return f"{day_label} bleibt es trocken."

    windows: list[tuple[datetime, datetime]] = []
    start = rainy[0][0]
    previous = rainy[0][0]
    for when, _ in rainy[1:]:
        if when - previous > timedelta(hours=1):
            windows.append((start, previous + timedelta(hours=1)))
            start = when
        previous = when
    windows.append((start, previous + timedelta(hours=1)))

    classified = classified_window_text(windows)
    window_text = classified or " · ".join(
        f"{window_start:%H:%M}–{window_end:%H:%M}"
        for window_start, window_end in windows
    )
    return f"{window_text}." if classified else f"Regen {window_text}."


def football_display_abbr(value: object) -> str:
    text = str(value or "").strip()
    return "BVB" if text.upper() == "DOR" else text

def football_summary(
    entity: EntityState | None,
    team_label: str,
    tz_name: str = "UTC",
    include_date: bool = False,
) -> str | None:
    if not entity:
        return None
    state = entity.state.upper()
    attrs = entity.attributes
    opponent = football_display_abbr(attrs.get("opponent_abbr") or attrs.get("opponent_name") or attrs.get("opponent") or "Gegner")
    team_score = attrs.get("team_score", "–")
    opponent_score = attrs.get("opponent_score", "–")
    team_is_away = str(attrs.get("team_homeaway") or "").strip().lower() == "away"
    home_label, away_label = (opponent, team_label) if team_is_away else (team_label, opponent)
    home_score, away_score = (opponent_score, team_score) if team_is_away else (team_score, opponent_score)
    if state == "IN":
        return f"{home_label} {home_score}:{away_score} {away_label} (LIVE)"
    if state == "POST":
        return f"{home_label} {home_score}:{away_score} {away_label}"
    if state == "PRE":
        when = parse_datetime(attrs.get("date"), tz_name)
        if when:
            weekdays = (
                "Montag", "Dienstag", "Mittwoch", "Donnerstag",
                "Freitag", "Samstag", "Sonntag",
            )

            if include_date:
                short_weekdays = (
                    "Mo.", "Di.", "Mi.", "Do.",
                    "Fr.", "Sa.", "So.",
                )
                return (
                    f"{home_label} – {away_label}, "
                    f"{short_weekdays[when.weekday()]} "
                    f"{when:%d.%m. %H:%M}"
                )

            return (
                f"{home_label} – {away_label}, "
                f"{weekdays[when.weekday()]} {when:%H:%M}"
            )
        return f"{home_label} – {away_label}"
    return None


def printer_data(states: Mapping[str, EntityState], entities: Mapping[str, object],
                 tz_name: str = "UTC", *, provider: str | None = None,
                 material_entities: tuple[str, ...] | list[str] | None = None) -> dict[str, Any] | None:
    main = states.get(entities.get("printer", ""))
    if not main:
        return None
    raw_status = str(main.state or "").strip().lower()
    provider = str(provider or "prusalink").strip().lower()
    # Provider selection is a runtime input, not just documentation.  All
    # providers map into the same internal printer schema but may expose
    # different native status vocabulary.
    status_map = {
        "printing": "printing", "running": "printing", "run": "printing",
        "prepare": "printing", "preparing": "printing", "slicing": "printing",
        "paused": "paused", "pause": "paused",
    }
    if provider == "bambu_lab":
        status_map.update({"running": "printing", "prepare": "printing", "pause": "paused"})
    elif provider == "snapmaker_u1":
        status_map.update({"working": "printing", "starting": "printing", "pausing": "paused"})
    elif provider in {"prusalink", "prusalink_direct"}:
        status_map.update({"busy": "printing"})
    status = status_map.get(raw_status)
    if status is None:
        return None
    attrs = main.attributes
    material = state_value(states, entities.get("printer_material"), str(attrs.get("material") or "–"))
    if provider == "bambu_lab":
        candidates = material_entities or ()
        if isinstance(candidates, (list, tuple)):
            material_states = [states.get(str(entity_id)) for entity_id in candidates]
            material_states = [item for item in material_states if item is not None]
            active_material = next((item for item in material_states if item.attributes.get("active") is True), None)
            selected_material = active_material
            if selected_material is None:
                # At idle no slot may be active. Keep the configured/manual
                # material instead of guessing a random AMS slot.
                selected_material = states.get(str(entities.get("printer_material", "")))
            if selected_material is not None:
                material = str(
                    selected_material.attributes.get("name")
                    or selected_material.attributes.get("type")
                    or selected_material.state
                    or material
                )
    progress = number(states, entities.get("printer_progress"))
    if progress is None:
        try:
            progress = float(attrs.get("progress", 0))
        except (TypeError, ValueError):
            progress = 0
    nozzle = number(states, entities.get("printer_nozzle_temperature"))
    if nozzle is None:
        for key in ("nozzle_temperature", "temp_nozzle", "nozzle"):
            try:
                nozzle = float(attrs[key])
                break
            except Exception:
                continue
    bed = number(
        states,
        entities.get("printer_bed_temperature"),
    )

    if bed is None:
        for key in (
            "bed_temperature",
            "heatbed_temperature",
            "heated_bed_temperature",
            "temp_bed",
            "bed",
        ):
            try:
                bed = float(attrs[key])
                break
            except Exception:
                continue

    finish_raw = state_value(states, entities.get("printer_finish"), "")
    finish = parse_datetime(finish_raw, tz_name) or parse_datetime(attrs.get("estimated_finish"), tz_name)
    if finish is None:
        # Some integrations expose remaining time rather than an absolute finish timestamp.
        remaining_raw = finish_raw or attrs.get("remaining_time") or attrs.get("time_remaining")
        try:
            remaining = float(remaining_raw)
            # Snapmaker U1 documents seconds remaining; Bambu-style sensors often
            # expose minutes. Entity/unit metadata is preferred when available.
            remaining_entity = states.get(entities.get("printer_finish", ""))
            unit = str((remaining_entity.attributes if remaining_entity else {}).get("unit_of_measurement", "")).lower()
            if unit in {"min", "minute", "minutes"}:
                seconds = remaining * 60
            elif unit in {"h", "hr", "hour", "hours", "stunde", "stunden"}:
                seconds = remaining * 3600
            elif unit in {"d", "day", "days", "tag", "tage"}:
                seconds = remaining * 86400
            else:
                seconds = remaining
            if seconds >= 0:
                finish = datetime.now(ZoneInfo(tz_name)) + timedelta(seconds=seconds)
        except Exception:
            pass
    return {
        "status": status, "material": material, "progress": max(0.0, min(100.0, progress or 0)),
        "nozzle": nozzle, "bed": bed, "finish": finish,
    }
