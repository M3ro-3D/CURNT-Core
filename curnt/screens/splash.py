from __future__ import annotations

from PIL import Image, ImageDraw

from curnt.render.canvas import Canvas, WIDTH
from curnt.version import VERSION


LOGO_BASE = "CURNT"

# Final DoubleheavenMono definition from the M3ro logo design.
# Both complete Heaven modules keep their geometry unchanged.
# The only change from Doubleheaven is the horizontal separation:
# gap = 0.25 × stroke width. Nothing is cropped or stretched.
_DOUBLEHEAVENMONO_GAP_STROKE_RATIO = 0.25


def _center(canvas: Canvas, text: str, y: int, font, fill: int) -> tuple[int, int, int, int]:
    box = canvas.draw.textbbox((0, 0), text, font=font)
    width = box[2] - box[0]
    x = (WIDTH - width) // 2
    canvas.draw.text((x, y), text, font=font, fill=fill)
    return (x + box[0], y + box[1], x + box[2], y + box[3])


def _heaven_module(size: int) -> Image.Image:
    """Render one Heaven from the canonical 500×500 master geometry.

    Building one canonical module and rotating that exact bitmap for the left
    side prevents the two marks from drifting in bar thickness.
    """
    size = max(16, int(size))
    scale = 8
    work = size * scale
    stroke = round(work * 112 / 500)
    middle = round(work * 340 / 500)
    # Build in 8-bit grayscale so antialiased downscaling preserves the exact
    # canonical geometry. Drawing 1 into a 1-bit supersampled image would be
    # thresholded away when resized.
    image = Image.new("L", (work, work), 0)
    draw = ImageDraw.Draw(image)

    # Canonical horizontal Heaven: top/bottom full bars + centered 68% middle.
    draw.rectangle((0, 0, work - 1, stroke - 1), fill=255)
    draw.rectangle((0, work - stroke, work - 1, work - 1), fill=255)
    middle_left = (work - middle) // 2
    middle_y = (work - stroke) // 2
    draw.rectangle(
        (middle_left, middle_y, middle_left + middle - 1, middle_y + stroke - 1),
        fill=255,
    )
    return image.resize((size, size), Image.Resampling.LANCZOS).point(
        lambda value: 1 if value >= 128 else 0,
        mode="1",
    )


def draw_doubleheaven(
    canvas: Canvas,
    center_y: int,
    size: int = 40,
    fill: int = 0,
) -> tuple[int, int, int, int]:
    """Draw final DoubleheavenMono from one shared canonical Heaven geometry."""
    size = max(16, int(size))
    module = _heaven_module(size)
    left = module.transpose(Image.Transpose.ROTATE_90)
    stroke = size * 112 / 500
    gap = max(1, round(stroke * _DOUBLEHEAVENMONO_GAP_STROKE_RATIO))
    total_width = size * 2 + gap
    x = (WIDTH - total_width) // 2
    y = round(center_y - size / 2)

    # Paste through the module masks so black and inverted white versions share
    # exactly the same geometry.
    solid = Image.new("1", (size, size), 1 if fill else 0)
    canvas.image.paste(solid, (x, y), left)
    canvas.image.paste(solid, (x + size + gap, y), module)
    canvas.draw = ImageDraw.Draw(canvas.image)
    return (x, y, x + total_width, y + size)


def render(canvas: Canvas, inverted: bool = False, setup_hint: str = "", device_name: str = "CURNT") -> None:
    if inverted:
        canvas.image.paste(0, (0, 0, canvas.image.width, canvas.image.height))
        canvas.draw = ImageDraw.Draw(canvas.image)
        fill = 1
    else:
        fill = 0

    curnt_box = _center(
        canvas,
        LOGO_BASE + ".",
        250,
        canvas.fonts.extrabold(96),
        fill,
    )
    name_box = _center(
        canvas,
        str(device_name or "CURNT"),
        620,
        canvas.fonts.medium(22),
        fill,
    )
    version_box = _center(
        canvas,
        f"Version {VERSION}",
        654,
        canvas.fonts.regular(18),
        fill,
    )

    # DoubleheavenMono is deliberately detached from the identity/version block:
    # it works as a small signature beneath it, not as part of the text block.
    signature_top = version_box[3] + 28
    logo_center_y = signature_top + 16
    draw_doubleheaven(canvas, logo_center_y, size=40, fill=fill)

    if setup_hint:
        _center(canvas, setup_hint, 520, canvas.fonts.medium(28), fill)
