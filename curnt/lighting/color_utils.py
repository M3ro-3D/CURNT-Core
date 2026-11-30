from __future__ import annotations


def dominant_rgb(image) -> tuple[int, int, int]:
    """Return a stable, characteristic RGB colour for artwork.

    This deliberately avoids a 1x1 arithmetic average: dark backgrounds and
    neutral whites otherwise wash out the actual artwork colour.  Pixels are
    quantized first; the most common sufficiently colourful bucket wins.  If an
    image is genuinely neutral, fall back to the most common non-extreme tone.
    """
    rgb = image.convert("RGB")
    rgb.thumbnail((96, 96))
    quantized = rgb.quantize(colors=24, method=2).convert("RGB")
    colours = quantized.getcolors(maxcolors=96 * 96) or []
    if not colours:
        return (255, 255, 255)

    def metrics(item):
        count, colour = item
        r, g, b = colour
        maximum, minimum = max(colour), min(colour)
        chroma = maximum - minimum
        brightness = (maximum + minimum) / 2.0
        # Prefer visible chromatic colours, while still respecting frequency.
        colourful = chroma >= 24 and 18 <= brightness <= 238
        score = count * (1.0 + chroma / 96.0) if colourful else -1.0
        return score, count

    colourful = [item for item in colours if metrics(item)[0] >= 0]
    if colourful:
        return max(colourful, key=metrics)[1]

    neutral = [item for item in colours if 12 <= min(item[1]) and max(item[1]) <= 245]
    return max(neutral or colours, key=lambda item: item[0])[1]


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (max(0, min(255, int(v))) / 255.0 for v in rgb)
    def linear(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def cover_palette(image, count: int = 5) -> list[tuple[int, int, int]]:
    """Extract a compact LED-friendly artwork palette, dark to light.

    Quantization supplies stable colour buckets. Near-black background pixels and
    neutral white/grey areas are de-emphasised while colourful, frequent buckets
    are preferred. The returned order is by perceived luminance so a node can
    place dark tones at the lower frame edges and light tones toward the top.
    Genuine monochrome artwork remains monochrome instead of inventing colour.
    """
    wanted=max(1, min(8, int(count or 5)))
    rgb=image.convert("RGB")
    rgb.thumbnail((128, 128))
    quantized=rgb.quantize(colors=32, method=2).convert("RGB")
    buckets=quantized.getcolors(maxcolors=128*128) or []
    if not buckets:
        return [(255,255,255)]

    candidates=[]
    for freq, colour in buckets:
        r,g,b=colour
        mx,mn=max(colour),min(colour)
        chroma=mx-mn
        lum=_luminance(colour)
        if mx < 18 or mn > 245:
            continue
        saturation=chroma/max(1,mx)
        # Frequency still matters, but saturated visible colours should beat
        # huge dark/neutral backgrounds for ambient lighting.
        score=float(freq) * (0.30 + 1.70*saturation) * (0.45 + min(1.0, lum*2.0))
        candidates.append((score, int(freq), colour, chroma))

    colourful=[item for item in candidates if item[3] >= 20]
    pool=colourful or candidates
    if not pool:
        pool=[(float(freq), int(freq), colour, max(colour)-min(colour)) for freq,colour in buckets]
    pool.sort(key=lambda item:(item[0],item[1]), reverse=True)

    def near_white(colour: tuple[int, int, int]) -> bool:
        # Treat bright, weakly saturated tones as white-family colours.  This
        # includes white, light grey and cream/pastel highlights without
        # penalising genuinely bright chromatic colours such as yellow/cyan.
        mx,mn=max(colour),min(colour)
        saturation=(mx-mn)/max(1,mx)
        return _luminance(colour) >= 0.72 and saturation <= 0.18

    selected=[]
    white_family_count=0
    # At most one white-family entry is allowed. With the normal five-colour
    # Spotify palette that is 20% (and therefore below the requested 25% cap).
    max_white_family=1
    for _,_,colour,_ in pool:
        colour=tuple(map(int, colour))
        # Avoid near-duplicate buckets; they add no visible value to a gradient.
        if any(sum((a-b)**2 for a,b in zip(colour, prev)) < 24**2 for prev in selected):
            continue
        if near_white(colour) and white_family_count >= max_white_family:
            continue
        selected.append(colour)
        if near_white(colour):
            white_family_count += 1
        if len(selected) >= wanted:
            break
    if not selected:
        selected=[tuple(map(int, pool[0][2]))]

    # If an artwork genuinely only yields one/two useful hues, keep those hues
    # and let spatial interpolation create the smooth gradient; do not fabricate
    # unrelated colours.
    return sorted(selected, key=_luminance)
