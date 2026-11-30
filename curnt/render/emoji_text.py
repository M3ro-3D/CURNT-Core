from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import unicodedata

from PIL import Image, ImageDraw, ImageFont

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
_EMOJI_SIZE = 109


def _emoji_base(cp: int) -> bool:
    return (
        0x1F000 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x2300 <= cp <= 0x23FF
        or 0x2B00 <= cp <= 0x2BFF
        or cp in {0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D, 0x3297, 0x3299}
    )


def _is_modifier(cp: int) -> bool:
    return cp in {0xFE0E, 0xFE0F, 0x200D, 0x20E3} or 0x1F3FB <= cp <= 0x1F3FF


def split_runs(text: str):
    """Yield (is_emoji, text) runs, keeping ZWJ/variation emoji clusters intact."""
    value = str(text or "")
    i = 0
    plain = []
    while i < len(value):
        cp = ord(value[i])
        if not _emoji_base(cp):
            # Stray variation selectors must not become visible tofu boxes.
            if cp not in {0xFE0E, 0xFE0F}:
                plain.append(value[i])
            i += 1
            continue
        if plain:
            yield False, "".join(plain)
            plain = []
        cluster = [value[i]]
        i += 1
        while i < len(value):
            cp2 = ord(value[i])
            if _is_modifier(cp2):
                cluster.append(value[i])
                i += 1
                # A ZWJ joins the following emoji into this cluster.
                if cp2 == 0x200D and i < len(value):
                    cluster.append(value[i])
                    i += 1
                continue
            break
        yield True, "".join(cluster)
    if plain:
        yield False, "".join(plain)


@lru_cache(maxsize=1)
def _emoji_font():
    if not Path(EMOJI_FONT).exists():
        return None
    try:
        return ImageFont.truetype(EMOJI_FONT, _EMOJI_SIZE)
    except Exception:
        return None


@lru_cache(maxsize=512)
def _emoji_mask(cluster: str, size: int):
    font = _emoji_font()
    if font is None:
        return None
    try:
        box = font.getbbox(cluster)
        width = max(1, box[2] - box[0])
        height = max(1, box[3] - box[1])
        rgba = Image.new("RGBA", (width + 12, height + 12), (255, 255, 255, 0))
        draw = ImageDraw.Draw(rgba)
        draw.text((6 - box[0], 6 - box[1]), cluster, font=font, embedded_color=True)
        alpha = rgba.getchannel("A")
        crop = alpha.getbbox()
        if crop is None:
            return None
        rgba = rgba.crop(crop)
        # Emoji are colour glyphs; e-paper needs a strong monochrome silhouette.
        alpha = rgba.getchannel("A")
        target_h = max(8, int(size * 1.05))
        target_w = max(1, round(alpha.width * target_h / max(1, alpha.height)))
        alpha = alpha.resize((target_w, target_h), Image.Resampling.LANCZOS)
        mask = alpha.point(lambda p: 255 if p >= 72 else 0, mode="1")
        return mask
    except Exception:
        return None


def text_width(draw: ImageDraw.ImageDraw, text: str, font, size: int) -> int:
    total = 0.0
    for is_emoji, run in split_runs(text):
        if is_emoji:
            mask = _emoji_mask(run, size)
            if mask is not None:
                total += mask.width + max(1, size // 8)
            else:
                total += draw.textlength("□", font=font)
        else:
            total += draw.textlength(run, font=font)
    return int(round(total))


def draw_text(image: Image.Image, draw: ImageDraw.ImageDraw, xy, text: str, font, size: int, *, fill=0) -> int:
    x, y = int(xy[0]), int(xy[1])
    start = x
    for is_emoji, run in split_runs(text):
        if is_emoji:
            mask = _emoji_mask(run, size)
            if mask is None:
                draw.text((x, y), "□", font=font, fill=fill)
                x += int(round(draw.textlength("□", font=font)))
            else:
                # Align the pictogram with the text cap/body area.
                yy = y + max(0, (size - mask.height) // 2)
                ink = Image.new("1", mask.size, 0 if fill == 0 else 1)
                image.paste(ink, (x, yy), mask)
                x += mask.width + max(1, size // 8)
        else:
            draw.text((x, y), run, font=font, fill=fill)
            x += int(round(draw.textlength(run, font=font)))
    return x - start
