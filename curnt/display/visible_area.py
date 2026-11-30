from __future__ import annotations

from typing import Any
from PIL import Image


def configured_visible_width(config: dict[str, Any], full_width: int) -> int:
    """Return the configured logical visible width, clamped to the render canvas.

    Zero/missing means the complete display. The setting is deliberately stored
    in DisplayConfig: it describes how much of this display's rendered picture is
    intended to remain visible behind a frame/passepartout, not panel electronics.
    """
    full_width = max(1, int(full_width))
    display = dict(config.get("display", {})) if isinstance(config.get("display", {}), dict) else {}
    try:
        requested = int(display.get("visible_width_pixels", 0) or 0)
    except (TypeError, ValueError):
        requested = 0
    if requested <= 0 or requested >= full_width:
        return full_width
    return max(1, requested)


def apply_visible_area(image: Image.Image, config: dict[str, Any]) -> Image.Image:
    """Scale the finished CURNT frame proportionally and center it on white.

    The returned image always keeps the original framebuffer dimensions. This is
    important for Pi, ESP and Generic delivery: only the visible content becomes
    smaller; transport geometry and panel capabilities remain unchanged.
    """
    source = image.convert("1")
    full_width, full_height = source.size
    target_width = configured_visible_width(config, full_width)
    if target_width >= full_width:
        return source
    scale = target_width / float(full_width)
    target_height = max(1, min(full_height, int(round(full_height * scale))))
    # Keep exact aspect ratio as closely as integer pixels permit. LANCZOS is
    # thresholded explicitly so Pillow cannot introduce grayscale/dither noise
    # into the final 1-bpp E-Paper framebuffer.
    resized_l = source.convert("L").resize((target_width, target_height), Image.Resampling.LANCZOS)
    resized = resized_l.point(lambda value: 255 if value >= 128 else 0, mode="1")
    canvas = Image.new("1", (full_width, full_height), 1)
    x = (full_width - target_width) // 2
    y = (full_height - target_height) // 2
    canvas.paste(resized, (x, y))
    return canvas
