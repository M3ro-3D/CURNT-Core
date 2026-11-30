from __future__ import annotations
from curnt.i18n import t

from datetime import datetime, timedelta
from typing import Any, Callable
from PIL import Image

from curnt.models import EntityState
from curnt.render.canvas import Canvas, WIDTH, HEIGHT, CONTENT_BOTTOM
from curnt.render.emoji_text import text_width as emoji_text_width, draw_text as draw_emoji_text
from curnt.render.context import RenderContext
from curnt.modules.weather import weather_values
from curnt.modules.ventilation import VentilationCriteria, ventilation_compact
from curnt.modules.manager import ModuleManager
from curnt.services.data import number, printer_data, parse_datetime


def _center(canvas: Canvas, text: str, y: int, size: int, weight: str = "medium") -> None:
    loader = {
        "regular": canvas.fonts.regular,
        "medium": canvas.fonts.medium,
        "semibold": canvas.fonts.semibold,
        "bold": canvas.fonts.bold,
        "extrabold": canvas.fonts.extrabold,
    }.get(weight, canvas.fonts.medium)
    font = loader(size)
    box = canvas.draw.textbbox((0, 0), text, font=font)
    x = (WIDTH - (box[2] - box[0])) // 2
    canvas.draw.text((x, y), text, font=font, fill=0)


def _fmt_temp(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "–°"
    return f"{number:.0f}°"


def _compact_rain_lines(text: str) -> list[str]:
    """Compact rain/thunder segments without changing the established type scale."""
    raw = str(text or "").strip().rstrip(".")
    if not raw:
        return []
    if raw.lower().startswith("heute "):
        raw = raw[6:]

    probability = ""
    if ", bis " in raw:
        raw, probability = raw.rsplit(", bis ", 1)
        probability = f"bis {probability.strip()}"

    parts = [part.strip() for part in raw.split(" · ") if part.strip()]
    lines: list[str] = []
    for index, part in enumerate(parts):
        lower = part.lower()
        kind = ""
        if lower.startswith("regen "):
            kind, part = t("Regen"), part[6:]
        elif lower.startswith("gewitter "):
            kind, part = "", part[9:]
            # A bolt replaces the time dash. The renderer draws it as a tiny
            # vector in exactly the dash's reserved width, so font metrics and
            # line wrapping remain unchanged.
            part = part.replace("–", "{bolt}", 1)
        elif index == 0:
            kind = t("Regen")

        part = part.replace(":00–", "–").replace(":00{bolt}", "{bolt}").replace(":00", "")
        lines.append(f"{kind} {part}".strip())

    if not lines:
        return [text.strip()]
    if probability:
        lines.append(probability)
    return lines


def _weather_detail_layout(
    line_count: int,
    *,
    has_ventilation: bool,
) -> tuple[int, int, int, int, int]:
    """Return rain_top, font_size, gap, minmax_y, ventilation_y.

    The upper hierarchy is stable: outside temperature -> daily min/max.
    Ventilation is optional. If no recommendation exists, rain takes its slot
    instead of leaving a large visual hole in the middle of the screen.
    """
    count = max(1, int(line_count or 1))
    if count <= 5:
        size, gap = 27, 6
    elif count <= 8:
        size, gap = 23, 5
    else:
        size, gap = 19, 4
    minmax_y = 365
    ventilation_y = 440
    rain_top = 505 if has_ventilation else 440
    return rain_top, size, gap, minmax_y, ventilation_y


def _draw_top_centered_lines(
    canvas: Canvas,
    lines: list[str],
    top_y: int,
    size: int,
    weight: str = "regular",
    gap: int = 6,
) -> None:
    y = top_y
    loader = {
        "regular": canvas.fonts.regular,
        "medium": canvas.fonts.medium,
        "semibold": canvas.fonts.semibold,
        "bold": canvas.fonts.bold,
        "extrabold": canvas.fonts.extrabold,
    }.get(weight, canvas.fonts.regular)
    font = loader(size)
    for line in lines:
        if "{bolt}" not in line:
            _center(canvas, line, y, size, weight)
            y += size + gap
            continue

        left, right = line.split("{bolt}", 1)
        dash_box = canvas.draw.textbbox((0, 0), "–", font=font)
        dash_width = max(8, dash_box[2] - dash_box[0])
        left_box = canvas.draw.textbbox((0, 0), left, font=font)
        right_box = canvas.draw.textbbox((0, 0), right, font=font)
        left_width = left_box[2] - left_box[0]
        right_width = right_box[2] - right_box[0]
        total_width = left_width + dash_width + right_width
        x = (WIDTH - total_width) // 2
        canvas.draw.text((x, y), left, font=font, fill=0)
        bolt_x = x + left_width
        canvas.draw.text((bolt_x + dash_width, y), right, font=font, fill=0)

        # Small vector lightning bolt, bounded by the width formerly occupied
        # by the en dash. It therefore cannot enlarge the line or its font.
        cx = bolt_x + dash_width // 2
        top = y + max(2, size // 8)
        bottom = y + max(10, int(size * 0.82))
        half = max(2, min(dash_width // 3, size // 7))
        mid = (top + bottom) // 2
        points = [
            (cx + half, top), (cx - 1, mid - 1), (cx + half // 2, mid - 1),
            (cx - half, bottom), (cx, mid + 2), (cx - half // 2, mid + 2),
        ]
        canvas.draw.polygon(points, fill=0)
        y += size + gap



def _printer_temperature_line(printer: dict[str, Any]) -> str:
    nozzle = _fmt_temp(printer.get("nozzle"))
    bed = printer.get("bed")
    return f"{nozzle} | {_fmt_temp(bed)}" if bed is not None else nozzle


def _printer_status(printer: dict[str, Any]) -> str:
    raw_status = str(printer.get("status") or "").lower()
    if raw_status == "printing":
        try:
            progress = float(printer.get("progress", 0) or 0)
        except (TypeError, ValueError):
            progress = 0.0
        return t("DRUCKT.") if progress >= 1.0 else t("VORBEREITUNG.")
    if raw_status == "paused":
        return t("PAUSIERT.")
    return raw_status.upper().rstrip(".") + "." if raw_status else "–"


def _corner_text(canvas: Canvas, left: str, right: str) -> None:
    font = canvas.fonts.small_regular(19)
    if left:
        canvas.draw.text((24, 24), left, font=font, fill=0)
    if right:
        box = canvas.draw.textbbox((0, 0), right, font=font)
        canvas.draw.text((WIDTH - 24 - (box[2] - box[0]), 24), right, font=font, fill=0)

def draw_softkeys(canvas: Canvas, config: dict[str, Any], *, touch_sides=(), active_override: str = "") -> None:
    """Draw only softkeys backed by actually configured physical sensors."""
    font = canvas.fonts.small_regular(21)
    sides = {str(v).lower() for v in touch_sides}
    left = str(config.get("left_label") or config.get("left_action") or "").strip() if "left" in sides else ""
    right = str(config.get("right_label") or config.get("right_action") or "").strip() if "right" in sides else ""
    labels = {"public_transport":t("Abfahrten"), "spotify":t("Musik"), "weather":t("Wetter"), "printer":t("Drucker"), "football":t("Fußball")}
    active_override = str(active_override or "").strip()
    y = HEIGHT - 38
    if active_override:
        hint = t("Automatische Rückkehr")
        box = canvas.draw.textbbox((0, 0), hint, font=font)
        canvas.draw.text(((WIDTH - (box[2] - box[0])) // 2, y), hint, font=font, fill=0)
        return
    left = labels.get(left, left)
    right = labels.get(right, right)
    left = f"< {left}" if left else ""
    right = f"{right} >" if right else ""
    if left:
        canvas.draw.text((24, y), left, font=font, fill=0)
    if right:
        box = canvas.draw.textbbox((0, 0), right, font=font)
        canvas.draw.text((WIDTH - 24 - (box[2] - box[0]), y), right, font=font, fill=0)


def _minmax(canvas: Canvas, low: Any, high: Any, y: int = 450) -> None:
    if low is None or high is None:
        return
    font = canvas.fonts.medium(38)
    left = _fmt_temp(low)
    right = _fmt_temp(high)
    gap = 58
    lw = canvas.draw.textbbox((0, 0), left, font=font)[2]
    rw = canvas.draw.textbbox((0, 0), right, font=font)[2]
    total = lw + gap + rw
    x = (WIDTH - total) // 2
    canvas.draw.text((x, y), left, font=font, fill=0)
    ax = x + lw + 14
    ay = y + 23
    # eigener Pfeil statt Unicode-Glyph: funktioniert unabhängig vom Font.
    canvas.draw.line((ax, ay + 10, ax + 26, ay - 16), fill=0, width=3)
    canvas.draw.line((ax + 15, ay - 16, ax + 26, ay - 16), fill=0, width=3)
    canvas.draw.line((ax + 26, ay - 16, ax + 26, ay - 5), fill=0, width=3)
    canvas.draw.text((x + lw + gap, y), right, font=font, fill=0)


def _football_matches(
    states: dict[str, EntityState],
    entities: dict[str, Any],
    now: datetime,
    *,
    pre_hours: float = 6.0,
    post_hours: float = 2.0,
    ignore_time_windows: bool = False,
    timezone_name: str = "UTC",
) -> list[dict[str, Any]]:
    """Return up to two relevant Team Tracker matches, deduplicating a derby."""
    tz_name = timezone_name
    matches: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for key in ("football_primary", "football_secondary"):
        item = states.get(str(entities.get(key, "")))
        if item is None:
            continue
        attrs = item.attributes or {}
        state = str(item.state or "").upper()
        if state not in {"IN", "PRE", "POST"}:
            continue
        when = parse_datetime(attrs.get("date"), tz_name)
        if state == "PRE":
            if when is None:
                continue
            if not ignore_time_windows and not (timedelta(0) <= when - now <= timedelta(hours=pre_hours)):
                continue
        elif state == "POST":
            # Team Tracker intentionally keeps the finished match in POST until
            # it rolls over to the next PRE event.  POST therefore remains
            # relevant for the same lifetime as the source state; no local
            # post-match timer is allowed to hide the result early.
            pass
        team_id = str(attrs.get("team_id") or attrs.get("team_abbr") or attrs.get("team_long_name") or attrs.get("team_name") or "team")
        opponent_id = str(attrs.get("opponent_id") or attrs.get("opponent_abbr") or attrs.get("opponent_long_name") or attrs.get("opponent_name") or "opponent")
        stamp = when.isoformat() if when else "live"
        dedupe = tuple(sorted((team_id.casefold(), opponent_id.casefold()))) + (stamp,)
        if dedupe in seen:
            continue
        seen.add(dedupe)
        team_side = str(attrs.get("team_homeaway") or "").strip().lower()
        team_data = {
            "name": str(attrs.get("team_long_name") or attrs.get("team_name") or attrs.get("team_abbr") or "Team"),
            "abbr": str(attrs.get("team_abbr") or "").upper(),
            "logo": str(attrs.get("team_logo") or ""),
            "score": str(attrs.get("team_score", "–")),
        }
        opponent_data = {
            "name": str(attrs.get("opponent_long_name") or attrs.get("opponent_name") or attrs.get("opponent_abbr") or t("Gegner")),
            "abbr": str(attrs.get("opponent_abbr") or "").upper(),
            "logo": str(attrs.get("opponent_logo") or ""),
            "score": str(attrs.get("opponent_score", "–")),
        }
        home, away = (opponent_data, team_data) if team_side == "away" else (team_data, opponent_data)
        matches.append({
            "state": state,
            "when": when,
            "team": home["name"],
            "opponent": away["name"],
            "team_abbr": home["abbr"],
            "opponent_abbr": away["abbr"],
            "team_logo": home["logo"],
            "opponent_logo": away["logo"],
            "team_score": home["score"],
            "opponent_score": away["score"],
            "league": str(attrs.get("league") or "Bundesliga"),
        })
    return matches[:2]


def _football_focus(states: dict[str, EntityState], entities: dict[str, Any], now: datetime, *, pre_hours: float = 6.0, post_hours: float = 2.0, timezone_name: str = "UTC"):
    matches = _football_matches(states, entities, now, pre_hours=pre_hours, post_hours=post_hours, timezone_name=timezone_name)
    if not matches:
        return None
    match = matches[0]
    when = match["when"]
    if match["state"] == "PRE" and when is not None:
        weekdays = ("Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So.")
        middle = f"{weekdays[when.weekday()]} · {when:%H:%M}"
        return match["team"], middle, match["opponent"], False
    return match["team"], f'{match["team_score"]} : {match["opponent_score"]}', match["opponent"], True


def _draw_logo_or_abbr(canvas: Canvas, logo_loader: Callable[[str], Any] | None, url: str, abbr: str, center_x: int, center_y: int, max_size: int = 118) -> None:
    image = logo_loader(url) if logo_loader and url else None
    if image is not None:
        image = image.copy().convert("RGBA")
        image.thumbnail((max_size, max_size))
        # Logos werden monochromisiert; Transparenz bleibt erhalten.
        alpha = image.getchannel("A")
        gray = image.convert("L").point(lambda p: 0 if p < 190 else 255, mode="1").convert("L")
        mono = Image.new("1", image.size, 1)
        mono.paste(gray.convert("1"), mask=alpha)
        canvas.image.paste(mono, (center_x - mono.width // 2, center_y - mono.height // 2))
        return
    _center_at(canvas, abbr or "?", center_x, center_y - 24, 38, "extrabold")


def _center_at(canvas: Canvas, text: str, center_x: int, y: int, size: int, weight: str = "medium") -> None:
    loader = {"regular":canvas.fonts.regular,"medium":canvas.fonts.medium,"semibold":canvas.fonts.semibold,"bold":canvas.fonts.bold,"extrabold":canvas.fonts.extrabold}.get(weight, canvas.fonts.medium)
    font = loader(size); box = canvas.draw.textbbox((0,0), text, font=font)
    canvas.draw.text((center_x-(box[2]-box[0])//2, y), text, font=font, fill=0)


def _draw_football_matches(canvas: Canvas, matches: list[dict[str, Any]], logo_loader: Callable[[str], Any] | None = None) -> None:
    """CURNT-Fußball Variante 3: große Logos, kompakte Spielinfo in einer Zeile."""
    _center(canvas, "BUNDESLIGA", 48, 27, "bold")
    canvas.draw.line((184, 86, 296, 86), fill=0, width=1)

    def draw_match(match: dict[str, Any], logo_y: int, info_y: int, logo_size: int) -> None:
        _draw_logo_or_abbr(canvas, logo_loader, match["team_logo"], match["team_abbr"], 115, logo_y, logo_size)
        _draw_logo_or_abbr(canvas, logo_loader, match["opponent_logo"], match["opponent_abbr"], 365, logo_y, logo_size)

        if match["state"] == "PRE" and match["when"] is not None:
            when = match["when"]
            date_text = "HEUTE" if when.date() == datetime.now(when.tzinfo).date() else when.strftime("%d.%m.")
            # Datum und Uhrzeit bilden bewusst nur noch eine Informationsebene.
            # Als eine optische Zeile; der Trenner hält Datum und Uhrzeit kompakt zusammen.
            _center_at(canvas, f'{date_text}  |  {when.strftime("%H:%M")}', 240, info_y, 31, "bold")
        else:
            _center_at(canvas, f'{match["team_score"]}:{match["opponent_score"]}', 240, info_y-10, 58, "extrabold")
            _center_at(canvas, "LÄUFT" if match["state"] == "IN" else "ENDE", 240, info_y+58, 20, "medium")

    if len(matches) == 1:
        draw_match(matches[0], logo_y=300, info_y=500, logo_size=176)
        return

    # Zwei Spiele: Geometrie bezieht sich auf den tatsächlich nutzbaren Canvas
    # (CONTENT_BOTTOM), nicht auf die volle 800-px-Höhe. So sitzt besonders das
    # zweite Spiel mittig zwischen Trenner und unterem Inhaltsrand/Softkeyzone.
    content_top = 96
    divider_y = (content_top + CONTENT_BOTTOM) // 2
    upper_center = (content_top + divider_y) // 2
    lower_center = (divider_y + CONTENT_BOTTOM) // 2

    # Keep a deliberate quiet zone around the centre divider. The upper match
    # moves its info closer to the logos; the lower block moves down by the same
    # visual amount without pushing its info into the softkey area. This fixes
    # the cramped two-match CURNT layout without changing the single-match view.
    upper_logo_y = upper_center - 50
    lower_logo_y = lower_center - 22
    upper_info_offset = 100
    lower_info_offset = 100

    draw_match(matches[0], logo_y=upper_logo_y, info_y=upper_logo_y + upper_info_offset, logo_size=150)
    canvas.draw.line((52, divider_y, WIDTH-52, divider_y), fill=0, width=1)
    draw_match(matches[1], logo_y=lower_logo_y, info_y=lower_logo_y + lower_info_offset, logo_size=150)

def render_printer_finished(canvas: Canvas) -> None:
    """Minimal CURNT completion message; warning/system screens remain separate."""
    _center(canvas, t("Druck fertig."), 330, 56, "semibold")


def _module_priority(modules: ModuleManager | None, module_id: str) -> int:
    """Read the playlist-derived priority owned by the frame ModuleManager."""
    if modules is None:
        return 0
    module = modules.get(module_id)
    return module.settings.priority if module is not None else 0


def render(
    canvas: Canvas,
    states: dict[str, EntityState],
    entities: dict[str, Any],
    now: datetime,
    config: dict[str, Any] | None = None,
    modules: ModuleManager | None = None,
    force_module: str | None = None,
    football_logo_loader: Callable[[str], Any] | None = None,
    render_context: RenderContext | None = None,
) -> None:
    """CURNT Mode: choose one currently relevant signal by module priority."""
    config = config or {}
    candidates: list[tuple[int, Callable[[], None]]] = []

    timezone_name = render_context.timezone if render_context is not None else "UTC"
    provider = render_context.printer_provider if render_context is not None else "prusalink"
    material_entities = render_context.printer_material_entities if render_context is not None else ()
    if force_module in {None, "printer"} and (render_context.enabled("printer", True) if render_context is not None else True):
        printer = (render_context.payloads.printer(states, entities, timezone_name, provider, material_entities) if render_context is not None else printer_data(states, entities, timezone_name, provider=provider, material_entities=material_entities))
        if printer:
            def draw_printer() -> None:
                progress = max(0, min(100, int(round(float(printer.get("progress", 0))))))

                # Drucker-Metadaten gehören in die oberen Ecken.
                # Unten bleibt der komplette Softkey-/Buttonbereich frei.
                meta_font = canvas.fonts.small_regular(22)
                temperatures = _printer_temperature_line(printer)
                material = str(printer.get("material") or "–").strip()
                canvas.draw.text((24, 24), temperatures, font=meta_font, fill=0)
                material_box = canvas.draw.textbbox((0, 0), material, font=meta_font)
                canvas.draw.text((WIDTH - 24 - (material_box[2] - material_box[0]), 24), material, font=meta_font, fill=0)

                _center(canvas, f"{progress}%", 215, 112, "extrabold")
                status = _printer_status(printer)
                _center(canvas, status, 365, 42, "medium")

                finish = printer.get("finish")
                if isinstance(finish, datetime):
                    remaining = max(timedelta(0), finish - now)
                    total_minutes = max(0, int(remaining.total_seconds() // 60))
                    hours, minutes = divmod(total_minutes, 60)
                    if hours:
                        remaining_text = f"{t('RESTZEIT')} {hours} H {minutes:02d} MIN"
                    else:
                        remaining_text = f"{t('RESTZEIT')} {minutes} MIN"
                    _center(canvas, remaining_text, 435, 24, "regular")
            candidates.append((_module_priority(modules, "printer"), draw_printer))
        elif force_module == "printer":
            def draw_printer_empty() -> None:
                _center(canvas, t("Drucker"), 245, 32, "bold")
                _center(canvas, "Keine Druckdaten", 335, 36, "semibold")
            candidates.append((_module_priority(modules, "printer"), draw_printer_empty))

    if force_module in {None, "football"} and (render_context.enabled("football", True) if render_context is not None else True):
        football = _football_matches(
            states, entities, now,
            pre_hours=float(config.get("football_pre_hours", 6)),
            post_hours=float(config.get("football_post_hours", 2)),
            ignore_time_windows=(force_module == "football"),
            timezone_name=timezone_name,
        )
        if force_module is None:
            football = [match for match in football if match.get("state") == "IN"]
        if football:
            def draw_football() -> None:
                _draw_football_matches(canvas, football, football_logo_loader)
            candidates.append((_module_priority(modules, "football"), draw_football))
        elif force_module == "football":
            def draw_football_empty() -> None:
                _center(canvas, "BUNDESLIGA", 110, 27, "bold")
                canvas.draw.line((168, 148, 312, 148), fill=0, width=1)
                _center(canvas, t("Keine Spieldaten"), 345, 36, "semibold")
            candidates.append((_module_priority(modules, "football"), draw_football_empty))

    if force_module in {None, "weather", "ventilation"} and (render_context.enabled("weather", True) if render_context is not None else True):
        weather = (render_context.payloads.weather(states, entities, now, timezone_name, render_context.weather_hourly_forecast) if render_context is not None else weather_values(states, entities, now, timezone_name, ()))
        if weather.get("outside") is not None:
            def draw_weather() -> None:
                inside = weather.get("inside")
                wind = weather.get("wind")
                wind_corner = ""
                try:
                    if wind is not None:
                        wind_corner = f"{t('Wind')} {float(wind):.0f}"
                except (TypeError, ValueError):
                    pass
                _corner_text(
                    canvas,
                    f"{t('Innen')} {_fmt_temp(inside)}" if inside is not None else "",
                    wind_corner,
                )
                _center(canvas, _fmt_temp(weather.get("outside")), 210, 128, "extrabold")
                rain = str(weather.get("rain_today") or weather.get("rain") or "").strip()
                statement = t("trocken.").rstrip(".") if "trocken" in rain.lower() else rain.replace("Heute ", "").rstrip(".")
                threshold = float(config.get("wind_threshold_kmh", 50))
                wind_relevant = False
                try:
                    wind_relevant = bool(config.get("relevance_wind", True)) and wind is not None and float(wind) >= threshold
                except (TypeError, ValueError):
                    pass
                if wind_relevant:
                    statement = f"{t('Wind')} {float(wind):.0f} km/h"
                elif not bool(config.get("relevance_rain", True)) and "trocken" not in rain.lower():
                    statement = "Wetter"
                if not statement:
                    statement = "Wetter"
                # Wetterinformationen haben feste, voneinander getrennte
                # vertikale Zonen. Dadurch können Status und Tages-Min/Max
                # unabhängig von Softkeys oder Textbreite nicht überlappen.
                criteria = VentilationCriteria.from_mapping(render_context.ventilation_config if render_context is not None else {})
                vent = ventilation_compact(weather, now, criteria)
                rain_lines = (
                    _compact_rain_lines(rain)
                    if not wind_relevant and bool(config.get("relevance_rain", True))
                    and "trocken" not in rain.lower() and rain
                    else []
                )
                rain_top, rain_size, rain_gap, minmax_y, ventilation_y = _weather_detail_layout(
                    len(rain_lines) or 1,
                    has_ventilation=bool(vent),
                )
                _minmax(canvas, weather.get("low"), weather.get("high"), minmax_y)
                if vent:
                    vent_text, strike = vent
                    font = canvas.fonts.regular(24)
                    box = canvas.draw.textbbox((0,0), vent_text, font=font)
                    vx=(WIDTH-(box[2]-box[0]))//2; vy=ventilation_y
                    canvas.draw.text((vx,vy),vent_text,font=font,fill=0)
                    if strike:
                        mid=vy+(box[3]-box[1])//2+7
                        canvas.draw.line((vx,mid,vx+(box[2]-box[0]),mid),fill=0,width=2)
                if rain_lines:
                    _draw_top_centered_lines(canvas, rain_lines, rain_top, rain_size, "regular", gap=rain_gap)
                else:
                    _center(canvas, statement.rstrip(".") + ".", rain_top, 38, "medium")
            candidates.append((_module_priority(modules, "weather"), draw_weather))
        elif force_module in {"weather", "ventilation"}:
            def draw_weather_empty() -> None:
                _center(canvas, t("Wetter"), 245, 32, "bold")
                _center(canvas, "Keine Wetterdaten", 335, 36, "semibold")
            candidates.append((_module_priority(modules, "weather"), draw_weather_empty))

    if candidates:
        max(candidates, key=lambda item: item[0])[1]()
        draw_softkeys(canvas, config, touch_sides=(render_context.touch_sides if render_context else ()), active_override=(render_context.active_override if render_context else ""))
        return

    # The CURNT. logo is a boot splash, never a runtime fallback. If no module
    # is currently eligible, keep the runtime state explicit instead of making
    # the display look as if it rebooted.
    _center(canvas, "Keine aktuellen Daten.", 330, 38, "semibold")
    draw_softkeys(canvas, config, touch_sides=(render_context.touch_sides if render_context else ()), active_override=(render_context.active_override if render_context else ""))


def render_meshcore_message(canvas: Canvas, sender: str, text: str, received_at: datetime, *, touch_sides=(), acknowledge: bool = False) -> None:
    """Focused CURNT-mode card for one matching MeshCore message.

    No module label, separator or chat chrome: sender top-left, local receipt
    time top-right, complete message optically centered in the remaining field.
    """
    sender = " ".join(str(sender or "Direktnachricht").split())
    message = " ".join(str(text or "").split())
    stamp = received_at.strftime("%H:%M")
    meta_font = canvas.fonts.medium(22)
    sender_font = canvas.fonts.bold(22)
    # Keep sender and time on one quiet metadata line; the sender is the visual anchor.
    time_box = canvas.draw.textbbox((0, 0), stamp, font=meta_font)
    time_width = time_box[2] - time_box[0]
    max_sender_width = WIDTH - 48 - time_width - 18
    shown_sender = sender
    if canvas.draw.textbbox((0, 0), shown_sender, font=sender_font)[2] > max_sender_width:
        while shown_sender and canvas.draw.textbbox((0, 0), shown_sender + "…", font=sender_font)[2] > max_sender_width:
            shown_sender = shown_sender[:-1]
        shown_sender = shown_sender.rstrip() + "…"
    canvas.draw.text((24, 24), shown_sender, font=sender_font, fill=0)
    canvas.draw.text((WIDTH - 24 - time_width, 24), stamp, font=meta_font, fill=0)

    # Fit the complete <=160-character message. Prefer a large CURNT-style type
    # scale and only step down when width/height require it.
    usable_width = WIDTH - 64
    top = 92
    sides = {str(value).lower().replace("_touch", "") for value in touch_sides}
    show_ack = bool(acknowledge and sides.intersection({"left", "right"}))
    bottom = HEIGHT - (88 if show_ack else 72)
    available_height = bottom - top

    def wrap(value: str, font) -> list[str]:
        words = value.split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if emoji_text_width(canvas.draw, candidate, font, int(getattr(font, "size", 22))) <= usable_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            # MeshCore text can contain URLs/long tokens. Split only when a
            # single token cannot fit; never drop message content.
            rest = word
            while rest and emoji_text_width(canvas.draw, rest, font, int(getattr(font, "size", 22))) > usable_width:
                cut = len(rest)
                while cut > 1 and emoji_text_width(canvas.draw, rest[:cut], font, int(getattr(font, "size", 22))) > usable_width:
                    cut -= 1
                lines.append(rest[:cut])
                rest = rest[cut:]
            current = rest
        if current:
            lines.append(current)
        return lines

    chosen_size = 30
    chosen_lines: list[str] = [message] if message else ["–"]
    chosen_gap = 10
    for size in (42, 38, 34, 30, 27, 24, 22):
        font = canvas.fonts.medium(size)
        lines = wrap(message or "–", font)
        gap = max(6, size // 4)
        total = len(lines) * size + max(0, len(lines) - 1) * gap
        if total <= available_height:
            chosen_size, chosen_lines, chosen_gap = size, lines, gap
            break
    font = canvas.fonts.medium(chosen_size)
    total = len(chosen_lines) * chosen_size + max(0, len(chosen_lines) - 1) * chosen_gap
    y = top + max(0, (available_height - total) // 2)
    for line in chosen_lines:
        line_width = emoji_text_width(canvas.draw, line, font, chosen_size)
        x = max(24, (WIDTH - line_width) // 2)
        draw_emoji_text(canvas.image, canvas.draw, (x, y), line, font, chosen_size, fill=0)
        y += chosen_size + chosen_gap

    if show_ack:
        hint_font = canvas.fonts.small_regular(20)
        label = "Bestätigen"
        hint_y = HEIGHT - 38
        if "left" in sides:
            canvas.draw.text((24, hint_y), f"< {label}", font=hint_font, fill=0)
        if "right" in sides:
            shown = f"{label} >"
            box = canvas.draw.textbbox((0, 0), shown, font=hint_font)
            canvas.draw.text((WIDTH - 24 - (box[2] - box[0]), hint_y), shown, font=hint_font, fill=0)

def render_meshcore_art(canvas: Canvas, messages, *, seed_text: str = "") -> None:
    """Fast editorial MeshCore typography.

    The former random collision packer became slower as the page filled and
    visually collapsed into a conventional word cloud.  This renderer uses a
    bounded set of deterministic editorial zones: no collision search, no
    unbounded retries, and every selected term is drawn at most once.
    """
    import hashlib, random, re
    from PIL import Image, ImageDraw

    stop={
        "der","die","das","den","dem","des","ein","eine","einer","einem","einen","und","oder","aber","ist","sind","war","wie","mit","für","von","zu","im","in","am","an","auf","ich","du","er","sie","es","wir","ihr","nicht","noch","auch","so","ja","nein",
        "mir","mich","mein","meine","nur","mal","jetzt","hat","haben","wird","werden","wurde","wurden","hier","da","dann","doch","schon","sehr","mehr","wieder","immer","vor","nach","bei","aus","bis","als","wenn","dass","dies","diese","dieser","was","wer","wo","warum","kann","können","muss","müssen","soll","sollte","geht","gehen","gibt","ganz","etwas","eher","eben","wohl","also","zum","zur","vom","beim","über","unter","durch","gegen","ohne","euch","uns","ihm","ihn","ihnen","man","einem","einer","einen","eines",
    }
    weights={}; display={}; first_order=[]
    def add(token: str, weight: int) -> None:
        token=" ".join(str(token or "").split()).strip(".,;!?()[]{}<>\"'")
        if len(token)<2 or token.lower() in stop or token.lower().startswith("http"): return
        key=token.casefold()
        if key not in weights:
            first_order.append(key); display[key]=token; weights[key]=0
        weights[key]+=weight
    for msg in messages:
        sender=" ".join(str(getattr(msg,"sender","") or "").split())
        if sender: add(sender,3)
        for word in re.findall(r"[\wÄÖÜäöüß@#.+:/-]{2,}",str(getattr(msg,"text","") or ""),flags=re.UNICODE):
            add(word,1)
    if not weights:
        canvas.centered_text("Noch nicht genug Nachrichten",size=26,max_lines=2); return

    digest=hashlib.sha256((seed_text+"|"+"|".join(first_order)).encode("utf-8")).digest()
    rng=random.Random(int.from_bytes(digest[:8],"big"))
    ranked=list(first_order)
    ranked.sort(key=lambda k:(weights[k],rng.random()),reverse=True)
    # Cap the vocabulary deliberately. White space is part of the composition;
    # the art must not spend CPU trying to fill every last pixel.
    ranked=ranked[:34]

    margin=12; gap=7
    W,H=WIDTH,HEIGHT
    # Normalized editorial bands. The first seven zones are large horizontal
    # anchors. Later zones become progressively smaller. Two narrow side zones
    # are eligible for vertical text, keeping vertical accents well below 20%.
    specs=[
        (.00,.00,1.00,.105,False),
        (.00,.115,.62,.105,False),(.64,.115,.36,.105,False),
        (.00,.230,1.00,.115,False),
        (.00,.355,.79,.105,False),(.81,.355,.19,.105,True),
        (.00,.470,1.00,.115,False),
        (.00,.595,.30,.075,False),(.32,.595,.38,.075,False),(.72,.595,.28,.075,False),
        (.00,.680,.79,.075,False),(.81,.680,.19,.075,True),
        (.00,.765,.25,.065,False),(.27,.765,.44,.065,False),(.73,.765,.27,.065,False),
        (.00,.840,.55,.065,False),(.57,.840,.43,.065,False),
        (.00,.915,.32,.060,False),(.34,.915,.36,.060,False),(.72,.915,.28,.060,False),
    ]
    # The fixed zones do not overlap, so rendering cost stays bounded.

    def fit(word: str, rect, vertical: bool, anchor: bool) -> tuple[object,Image.Image]|None:
        x,y,w,h=rect
        max_size=68 if anchor else 34
        min_size=13 if anchor else 10
        for size in range(max_size,min_size-1,-1):
            font=canvas.fonts.bold(size) if anchor or size>=28 else canvas.fonts.regular(size)
            box=canvas.draw.textbbox((0,0),word,font=font)
            tw=max(1,box[2]-box[0]); th=max(1,box[3]-box[1])
            rw,rh=(th,tw) if vertical else (tw,th)
            if rw<=w and rh<=h:
                layer=Image.new("1",(tw+4,th+4),1); d=ImageDraw.Draw(layer)
                d.text((2-box[0],2-box[1]),word,font=font,fill=0)
                if vertical: layer=layer.rotate(90,expand=True,fillcolor=1)
                return font,layer
        return None

    for index,(key,spec) in enumerate(zip(ranked,specs)):
        nx,ny,nw,nh,vertical=spec
        x=margin+int(nx*(W-2*margin)); y=margin+int(ny*(H-2*margin))
        w=max(1,int(nw*(W-2*margin))-gap); h=max(1,int(nh*(H-2*margin))-gap)
        anchor=index<7
        result=fit(display[key],(x,y,w,h),vertical,anchor)
        if not result: continue
        _,layer=result
        # Horizontal terms get a little deterministic alignment variety while
        # remaining inside their zone; vertical terms stay edge-aligned.
        if vertical:
            px=x+(w-layer.width)//2; py=y+(h-layer.height)//2
        else:
            mode=rng.choice(("left","left","center","right"))
            px=x if mode=="left" else x+(w-layer.width)//2 if mode=="center" else x+w-layer.width
            py=y+(h-layer.height)//2
        canvas.image.paste(layer,(max(margin,px),max(margin,py)))

def render_meshcore_channel_history(canvas: Canvas, messages, *, heading: str = "Channels", max_messages: int = 6) -> None:
    """CURNT-mode channel transcript: heading + newest complete messages that fit."""
    heading = str(heading or "Channels").strip()
    if heading and heading != "Channels" and not heading.startswith("#"):
        heading = "#" + heading
    title_font = canvas.fonts.bold(30)
    title_box = canvas.draw.textbbox((0, 0), heading, font=title_font)
    canvas.draw.text(((WIDTH - (title_box[2]-title_box[0]))//2, 22), heading, font=title_font, fill=0)
    left, right, top, bottom = 28, WIDTH-28, 78, HEIGHT-24
    width = right-left
    selected = list(messages)[-max(1, int(max_messages)):]

    def layout(size: int):
        normal=canvas.fonts.regular(size); bold=canvas.fonts.bold(size)
        line_h=size+5; gap=max(7,size//2)
        blocks=[]; total=0
        for msg in selected:
            sender=" ".join(str(getattr(msg,"sender","") or "Unbekannt").split())
            text=" ".join(str(getattr(msg,"text","") or "").split())
            prefix=sender+": "
            words=text.split(); lines=[]; current=prefix
            for word in words:
                candidate=current+word if current.endswith(" ") else current+" "+word
                if canvas.draw.textbbox((0,0),candidate,font=normal)[2] <= width:
                    current=candidate
                else:
                    lines.append(current.rstrip()); current=word
            if current.strip(): lines.append(current.rstrip())
            blocks.append((sender,lines))
            total += len(lines)*line_h + gap
        if blocks: total-=gap
        return normal,bold,line_h,gap,blocks,total
    chosen=None
    for size in (25,24,23,22,21,20,19,18):
        candidate=layout(size)
        if candidate[-1] <= bottom-top:
            chosen=candidate; break
    if chosen is None:
        # Preserve readability: drop oldest complete messages rather than shrink further.
        while len(selected)>1:
            selected=selected[1:]
            candidate=layout(18)
            if candidate[-1] <= bottom-top: chosen=candidate; break
        chosen=chosen or layout(18)
    normal,bold,line_h,gap,blocks,total=chosen
    y=top
    for sender,lines in blocks:
        for idx,line in enumerate(lines):
            if idx==0 and line.startswith(sender+":"):
                prefix=sender+":"
                draw_emoji_text(canvas.image,canvas.draw,(left,y),prefix,bold,int(getattr(bold,"size",20)),fill=0)
                px=canvas.draw.textbbox((0,0),prefix+" ",font=bold)[2]
                rest=line[len(prefix):].lstrip()
                if rest: draw_emoji_text(canvas.image,canvas.draw,(left+px,y),rest,normal,int(getattr(normal,"size",20)),fill=0)
            else:
                draw_emoji_text(canvas.image,canvas.draw,(left,y),line,normal,int(getattr(normal,"size",20)),fill=0)
            y+=line_h
        y+=gap
