from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw


_ASSET_ROOT = Path(__file__).resolve().parents[2] / "assets" / "icons" / "lucide"


def _f(node: ET.Element, name: str, default: float = 0.0) -> float:
    try:
        return float(node.attrib.get(name, default))
    except (TypeError, ValueError):
        return float(default)


def render_lucide_icon(name: str, *, height: int, rotate: int = 0) -> Image.Image:
    """Rasterize a vendored Lucide SVG as a crisp monochrome bitmap.

    CURNT deliberately vendors only icons it uses.  The tiny renderer supports
    Lucide's primitive geometry needed by the bundled E-Paper icons and keeps
    SVG/network/browser dependencies out of the Raspberry Pi render path.
    """
    path = _ASSET_ROOT / f"{name}.svg"
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    view_box = [float(v) for v in root.attrib.get("viewBox", "0 0 24 24").split()]
    if len(view_box) != 4:
        raise ValueError(f"invalid Lucide viewBox: {path}")
    vx, vy, vw, vh = view_box

    scale = 4.0
    size = max(32, int(round(max(vw, vh) * scale)))
    image = Image.new("L", (size, size), 255)
    draw = ImageDraw.Draw(image)
    sx = size / vw
    sy = size / vh
    stroke = max(2, int(round(_f(root, "stroke-width", 2.0) * (sx + sy) / 2.0)))

    def xy(x: float, y: float) -> tuple[int, int]:
        return (int(round((x - vx) * sx)), int(round((y - vy) * sy)))

    for node in root:
        tag = node.tag.rsplit("}", 1)[-1]
        if tag == "line":
            draw.line((xy(_f(node, "x1"), _f(node, "y1")), xy(_f(node, "x2"), _f(node, "y2"))), fill=0, width=stroke)
        elif tag == "rect":
            x, y = _f(node, "x"), _f(node, "y")
            w, h = _f(node, "width"), _f(node, "height")
            radius = int(round(max(_f(node, "rx"), _f(node, "ry")) * (sx + sy) / 2.0))
            draw.rounded_rectangle((*xy(x, y), *xy(x + w, y + h)), radius=radius, outline=0, width=stroke)
        elif tag == "circle":
            cx, cy, r = _f(node, "cx"), _f(node, "cy"), _f(node, "r")
            draw.ellipse((*xy(cx-r, cy-r), *xy(cx+r, cy+r)), outline=0, width=stroke)
        elif tag in {"polyline", "polygon"}:
            raw = node.attrib.get("points", "").replace(",", " ").split()
            points = [xy(float(raw[i]), float(raw[i+1])) for i in range(0, len(raw)-1, 2)]
            if tag == "polygon" and points:
                points.append(points[0])
            if points:
                draw.line(points, fill=0, width=stroke, joint="curve")
        else:
            raise ValueError(f"unsupported Lucide SVG primitive {tag!r} in {path.name}")

    if rotate:
        image = image.rotate(rotate, expand=True, fillcolor=255)
    bbox = image.getbbox()
    # getbbox() sees the white background; invert logically by finding dark pixels.
    dark = image.point(lambda p: 255 if p < 128 else 0)
    bbox = dark.getbbox()
    if bbox:
        image = image.crop(bbox)
    target_h = max(1, int(height))
    target_w = max(1, int(round(image.width * target_h / max(1, image.height))))
    image = image.resize((target_w, target_h), Image.Resampling.LANCZOS)
    return image.point(lambda p: 0 if p < 160 else 255, mode="1").convert("L")
