from __future__ import annotations
from typing import Mapping, Sequence
from curnt.render.canvas import Canvas, WIDTH, MARGIN
from curnt.render.emoji_text import text_width as emoji_text_width, draw_text as draw_emoji_text


def _clip(canvas: Canvas, text: str, font, width: int) -> str:
    value = " ".join(str(text or "").split())
    if emoji_text_width(canvas.draw, value, font, int(getattr(font, "size", 18))) <= width:
        return value
    ellipsis = "…"
    words = value.split()
    out = ""
    for word in words:
        candidate = f"{out} {word}".strip()
        shown = candidate + ellipsis
        if emoji_text_width(canvas.draw, shown, font, int(getattr(font, "size", 18))) > width:
            break
        out = candidate
    if out:
        return out + ellipsis
    # Last resort for a single unusually long token.
    out = value
    while out and emoji_text_width(canvas.draw, out + ellipsis, font, int(getattr(font, "size", 18))) > width:
        out = out[:-1]
    return (out + ellipsis) if out else ellipsis


def _wrap_two_lines(canvas: Canvas, prefix: str, text: str, font, width: int) -> tuple[str, str]:
    """Flow text after a first-line prefix; line two starts at the full left edge."""
    words = " ".join(str(text or "").split()).split()
    first = str(prefix or "").strip()
    second = ""
    line = first
    while words:
        candidate = f"{line} {words[0]}".strip()
        if emoji_text_width(canvas.draw, candidate, font, int(getattr(font, "size", 18))) <= width:
            line = candidate
            words.pop(0)
        else:
            break
    first = line
    line = ""
    while words:
        candidate = f"{line} {words[0]}".strip()
        # Reserve ellipsis if more text remains after this word.
        probe = candidate + ("…" if len(words) > 1 else "")
        if emoji_text_width(canvas.draw, probe, font, int(getattr(font, "size", 18))) <= width:
            line = candidate
            words.pop(0)
        else:
            break
    if words:
        second = _clip(canvas, " ".join(([line] if line else []) + words), font, width)
    else:
        second = line
    return first, second


def draw_overview(canvas: Canvas, entries: Sequence[Mapping[str, object]], *, compact_screen: bool = False) -> None:
    items = list(entries or ())
    if not items:
        return
    layout = str(items[0].get("layout", "compact")).lower()
    canvas.centered_section("MeshCore", size=21 if compact_screen else 24, gap=3)
    usable = WIDTH - 2 * MARGIN
    if layout == "detailed":
        font_size = 17 if compact_screen else 19
        font = canvas.fonts.regular(font_size)
        for item in items[:3]:
            if canvas.y + (font_size * 2) + 12 > 760:
                break
            source = str(item.get("source") or "Direkt")
            stamp = str(item.get("time") or "")
            prefix = f"{stamp} {source} ·".strip()
            first, second = _wrap_two_lines(canvas, prefix, str(item.get("text") or ""), font, usable)
            draw_emoji_text(canvas.image, canvas.draw, (MARGIN, canvas.y), first, font, font_size, fill=0)
            canvas.y += font_size + 3
            if second:
                draw_emoji_text(canvas.image, canvas.draw, (MARGIN, canvas.y), second, font, font_size, fill=0)
                canvas.y += font_size + 7
            else:
                # A one-line message must not reserve an empty second line.
                canvas.y += 4
        return

    font_size = 18 if compact_screen else 20
    font = canvas.fonts.regular(font_size)
    for item in items[:5]:
        source = str(item.get("source") or "Direkt")
        text = str(item.get("text") or "")
        line = _clip(canvas, f"{source} · {text}", font, usable)
        draw_emoji_text(canvas.image, canvas.draw, (MARGIN, canvas.y), line, font, font_size, fill=0)
        canvas.y += font_size + 4
