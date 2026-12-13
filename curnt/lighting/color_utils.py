from __future__ import annotations

from colorsys import rgb_to_hsv

def hue_distance(a, b):
    """Shortest hue distance in turns, independent of brightness."""
    h1 = rgb_to_hsv(*a[:3])[0]
    h2 = rgb_to_hsv(*b[:3])[0]
    d = abs(h1 - h2)
    return min(d, 1.0 - d)


def dominant_rgb(image) -> tuple[int, int, int]:
    """Use the same artwork weighting for the fallback colour and palette."""
    return cover_palette(image, count=1)[0]


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (max(0, min(255, int(v))) / 255.0 for v in rgb)
    def linear(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def near_white(rgb) -> bool:
    """Bright low-chroma RGB tones that read as white on an LED strip."""
    mx, mn = max(rgb[:3]), min(rgb[:3])
    saturation = (mx - mn) / max(1, mx)
    return mx >= 145 and saturation <= 0.30


def _boost_chroma(rgb):
    # Keep hue and peak channel (value); do not brighten the strip or invent hue.
    mx, mn = max(rgb), min(rgb)
    if mx - mn < 24 or (mx - mn) / max(1, mx) < 0.25:
        return rgb
    return tuple(max(0, round(mx - (mx - v) * 1.18)) for v in rgb)


def _balanced(colours):
    """Moderate perceptual balance, preserving hue with bounded channel gain.

    This is an sRGB heuristic, not a physical calibration of the LEDs.
    Only mixed hue families use it; dark colours remain darker.
    """
    if len(colours) < 2 or not any(hue_distance(a,b) >= 35/360 for a in colours for b in colours):
        return colours
    levels = sorted(_luminance(c) for c in colours)
    target = max(0.012, levels[len(levels)//2])
    result=[]
    for colour in colours:
        lum=max(0.0001,_luminance(colour))
        # Bounded compression, not equal luminance. Dark hues can gain at
        # most 50% in channel value; the brightest can lose at most 28%.
        gain=max(.72,min(1.50,(target/lum)**.22))
        gain=min(gain,255/max(1,max(colour)))
        result.append(tuple(round(v*gain) for v in colour))
    return result


def cover_palette(image, count: int = 5, *, ranked=False) -> list[tuple[int, int, int]]:
    """Rank hue families by area first, then fill with real cover shades.

    Preserve meaningful small accents without rewarding a family merely for
    having many quantization buckets. Return luminance order for LED gradients
    or family-first order for a limited number of discrete Hue lights.
    """
    wanted=max(1,min(8,int(count or 5)))
    rgb=image.convert('RGB')
    rgb.thumbnail((128,128))
    buckets=rgb.quantize(colors=32,method=2).convert('RGB').getcolors(maxcolors=128*128) or []
    if not buckets:
        return [(255,255,255)]
    area=rgb.width*rgb.height
    minimum=max(2,area*.003)
    chromatic=[]; neutral=[]
    for freq,c in buckets:
        if freq<minimum: continue
        mx,mn=max(c),min(c)
        sat=(mx-mn)/max(1,mx)
        neutral.append((freq,c))
        if mx>=30 and mx-mn>=24 and sat>=.25 and not near_white(c):
            chromatic.append((freq,c))
    if not chromatic:
        selected=[]
        for freq,c in sorted(neutral or buckets,reverse=True):
            if all(sum((a-b)**2 for a,b in zip(c,prev))>=24**2 for prev in selected):
                selected.append(c)
            if len(selected)>=wanted: break
        return selected if ranked else sorted(selected,key=_luminance)
    families=[]
    for freq,c in sorted(chromatic,reverse=True):
        # A fixed representative avoids chaining red through orange into yellow.
        nearest=min(families,key=lambda f:hue_distance(c,f[0][1]),default=None)
        if nearest is not None and hue_distance(c,nearest[0][1])<35/360:
            nearest.append((freq,c))
        else:
            families.append([(freq,c)])
    def family_area(f): return sum(freq for freq,_ in f)
    families.sort(key=family_area,reverse=True)
    meaningful=[f for f in families if family_area(f)>=area*.01] or families[:1]
    chosen=[]
    def add(c):
        if len(chosen)<wanted and all(sum((a-b)**2 for a,b in zip(c,old))>=24**2 for old in chosen):
            chosen.append(c)
    # Family representatives are actual quantized colours, not invented blends.
    for f in meaningful:
        add(_boost_chroma(f[0][1]))
    # Remaining slots follow area with modest saturation preference.
    # Round-robin across families prevents multiple almost identical tones
    # from crowding out the other characteristic family.
    for i in range(1,max(map(len,meaningful))):
        for f in meaningful:
            if i<len(f): add(_boost_chroma(f[i][1]))
    if len(chosen)>1:
        chosen=_balanced(chosen)
    return chosen if ranked else sorted(chosen,key=_luminance)
