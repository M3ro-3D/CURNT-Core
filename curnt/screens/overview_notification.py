from __future__ import annotations

from curnt.models import OverviewNotification
from curnt.render.canvas import Canvas

_KIND_LABELS = {
    "warning": "WARNUNG",
    "message": "NACHRICHT",
    "info": "HINWEIS",
}

def notification_heading(notification: OverviewNotification) -> str:
    kind = str(notification.kind or "message").strip().lower()
    label = _KIND_LABELS.get(kind, "NACHRICHT")
    source = " ".join(str(notification.source or "CURNT").split()).strip() or "CURNT"
    return f"{label} VON {source}".upper()

def draw_overview_notification(canvas: Canvas, notification: OverviewNotification, *, leading_rule: bool = True) -> None:
    """Draw without changing Overview's existing header geometry.

    The first separator remains exactly where ordinary Overview sections start:
    below date/time, never between date and clock.
    """
    text = " ".join(str(notification.text or "").split()).strip()
    lines = tuple(" ".join(str(line).split()).strip() for line in getattr(notification, "lines", ()) if str(line).strip())[:5]
    if not text and not lines:
        return
    if leading_rule:
        canvas.centered_section(notification_heading(notification), size=22, gap=4)
    else:
        canvas.y += 12
        heading = notification_heading(notification)
        heading_size = 22 if len(heading) <= 22 else 19
        canvas.centered_text(heading, size=heading_size, bold=True, spacing=10, max_lines=2)
    if lines:
        # MeshCore Overview contract: newest five waiting messages, exactly one row each.
        for line in lines:
            canvas.centered_text(line, size=17, bold=False, spacing=4, max_lines=1)
        return
    if len(text) <= 34:
        size = 23
    elif len(text) <= 58:
        size = 20
    else:
        size = 18
    canvas.centered_text(text, size=size, bold=False, spacing=6, max_lines=3)


def _fit_overlay_lines(canvas: Canvas, text: str, font, width: int, max_lines: int = 3) -> list[str]:
    """Wrap compact notification text and ellipsize only the final visible line."""
    clean = " ".join(str(text or "").split()).strip()
    if not clean or width <= 0:
        return []

    def text_width(value: str) -> int:
        box = canvas.draw.textbbox((0, 0), value, font=font)
        return box[2] - box[0]

    # Split oversized individual words as a last resort so text can never leak
    # through the overlay boundary. Ordinary text remains word-wrapped.
    tokens: list[str] = []
    for raw in clean.split():
        word = raw
        while word and text_width(word) > width:
            chunk = ""
            for char in word:
                if text_width(chunk + char) <= width:
                    chunk += char
                else:
                    break
            if not chunk:
                break
            tokens.append(chunk)
            word = word[len(chunk):]
        if word:
            tokens.append(word)

    all_lines: list[str] = []
    current = ""
    for word in tokens:
        candidate = f"{current} {word}".strip()
        if not current or text_width(candidate) <= width:
            current = candidate
        else:
            all_lines.append(current)
            current = word
    if current:
        all_lines.append(current)

    if len(all_lines) <= max_lines:
        return all_lines

    visible = all_lines[:max_lines]
    suffix = "…"
    last = visible[-1].rstrip()
    while last and text_width(last.rstrip(" .,-") + suffix) > width:
        last = last[:-1].rstrip()
    visible[-1] = (last.rstrip(" .,-") + suffix) if last else suffix
    return visible


def draw_curnt_notification_overlay(canvas: Canvas, notification: OverviewNotification) -> None:
    """Render the shared compact notification as a bottom CURNT Mode flag.

    It intentionally overlays the active module instead of relaying out module
    content. The softkey strip remains untouched below it.
    """
    text = " ".join(str(notification.text or "").split()).strip()
    if not text:
        return

    font = canvas.fonts.small_regular(21)
    left, right = 42, 438
    horizontal_padding = 12
    vertical_padding = 9
    line_gap = 4
    usable_width = right - left - (2 * horizontal_padding)
    lines = _fit_overlay_lines(canvas, text, font, usable_width, max_lines=3)
    if not lines:
        return

    # Use real font metrics rather than assuming point size == pixel height.
    sample = canvas.draw.textbbox((0, 0), "Ag", font=font)
    line_height = max(1, sample[3] - sample[1])
    height = (2 * vertical_padding) + (len(lines) * line_height) + ((len(lines) - 1) * line_gap)
    bottom = 738  # fixed above the softkeys at y=762
    top = bottom - height

    # White fill is required because this is an overlay: underlying module
    # pixels must not reduce legibility. A thin outline is the only emphasis.
    canvas.draw.rectangle((left, top, right, bottom), fill=1, outline=0, width=2)
    y = top + vertical_padding - sample[1]
    center_x = (left + right) / 2
    for line in lines:
        line_box = canvas.draw.textbbox((0, 0), line, font=font)
        line_width = line_box[2] - line_box[0]
        x = center_x - (line_width / 2) - line_box[0]
        canvas.draw.text((x, y), line, font=font, fill=0)
        y += line_height + line_gap
