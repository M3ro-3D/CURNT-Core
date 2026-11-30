from __future__ import annotations

from datetime import datetime

from curnt.render.canvas import Canvas
from curnt.version import VERSION


def render(
    canvas: Canvas,
    now: datetime,
    next_update: str,
    text: str = "Ich schlafe.",
    design: str = "overview",
) -> None:
    """Ruhiger, globaler Nachtmodus für Overview und CURNT Mode."""
    message = (text or "").strip()

    if design == "curnt":
        canvas.y = 280
        if message:
            canvas.centered_text(
                message,
                size=42,
                bold=True,
                spacing=18,
                max_lines=6,
            )
        return

    canvas.y = 185
    if message:
        canvas.centered_text(
            message,
            size=38,
            bold=True,
            spacing=25,
            max_lines=6,
        )

    canvas.centered_text(
        "Das nächste Update gibt es",
        size=24,
        bold=False,
        spacing=35,
        max_lines=1,
    )
    try:
        end_hour, end_minute = (int(part) for part in str(next_update).split(":", 1))
        end_minutes = end_hour * 60 + end_minute
        now_minutes = now.hour * 60 + now.minute
        next_is_tomorrow = now_minutes >= end_minutes
    except (TypeError, ValueError):
        next_is_tomorrow = False
    update_line = f"morgen früh um {next_update} Uhr." if next_is_tomorrow else f"um {next_update} Uhr."
    canvas.centered_text(
        update_line,
        size=25,
        bold=True,
        spacing=10,
        max_lines=1,
    )
    canvas.y = 700
    canvas.centered_text(
        f"Version {VERSION}",
        size=17,
        bold=False,
        spacing=4,
        max_lines=1,
    )
