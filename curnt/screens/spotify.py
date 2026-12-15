from __future__ import annotations
from curnt.i18n import t
from datetime import datetime
from PIL import Image, ImageEnhance, ImageOps
from curnt.models import EntityState
from curnt.render.canvas import Canvas, WIDTH

def _prepare_cover(cover: Image.Image,size:int)->Image.Image:
    image=ImageOps.exif_transpose(cover).convert('L'); image.thumbnail((size,size),Image.Resampling.LANCZOS)
    image=ImageOps.autocontrast(image,cutoff=1); image=ImageEnhance.Contrast(image).enhance(1.18); image=ImageEnhance.Sharpness(image).enhance(1.25)
    return image.convert('1',dither=Image.Dither.FLOYDSTEINBERG)

def render(canvas:Canvas,entity:EntityState,now:datetime,cover:Image.Image|None=None,release_year:str='na',service_label:str='Spotify')->None:
    attrs=entity.attributes
    if cover is not None:
        mono=_prepare_cover(cover, WIDTH - 48); canvas.image.paste(mono,((WIDTH-mono.width)//2,canvas.y)); canvas.y+=mono.height+18
    title=str(attrs.get('media_title') or 'Unbekannter Titel'); artist=str(attrs.get('media_artist') or ''); album=str(attrs.get('media_album_name') or ''); source=str(attrs.get('source') or '').strip()
    canvas.text(title,size=30,bold=True,max_lines=2)
    if artist: canvas.text(artist,size=24,max_lines=2)
    if album: canvas.text(album if not release_year or release_year=='na' else f'{album} · {release_year}',size=19,max_lines=1)
    if source and service_label.lower() in ('spotify','tunein','radio browser'): canvas.text(f'{service_label} – {source}',size=16,max_lines=1)
    elif service_label: canvas.text(service_label,size=16,max_lines=1)
    canvas.footer(now)


def _text_width(canvas: Canvas, text: str, font) -> int:
    box = canvas.draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]

def _center(canvas, text, y, size, weight='regular'):
    font=getattr(canvas.fonts,weight,canvas.fonts.regular)(size)
    canvas.draw.text(((WIDTH-_text_width(canvas,text,font))//2,y),text,font=font,fill=0)

def _tracked_center(canvas: Canvas, text: str, y: int, size: int, tracking: int = 3, *, small: bool = False) -> None:
    font=(canvas.fonts.small_bold(size) if small else canvas.fonts.bold(size))
    chars=list(text.upper())
    widths=[_text_width(canvas,ch,font) for ch in chars]
    total=sum(widths)+tracking*max(0,len(chars)-1)
    x=(WIDTH-total)//2
    for ch,w in zip(chars,widths):
        canvas.draw.text((x,y),ch,font=font,fill=0)
        x += w + tracking

def _wrap_words(canvas: Canvas, text: str, font, usable: int, max_lines: int) -> list[str] | None:
    words=str(text).strip().split()
    if not words:
        return [""]
    lines=[]; current=""
    for word in words:
        candidate=(current+" "+word).strip()
        if _text_width(canvas,candidate,font) <= usable:
            current=candidate
        else:
            if current:
                lines.append(current); current=word
            else:
                # Very long single token: split it without letting it leave the panel.
                chunk=""
                for ch in word:
                    if _text_width(canvas,chunk+ch,font) <= usable:
                        chunk += ch
                    else:
                        if chunk: lines.append(chunk)
                        chunk=ch
                current=chunk
            if len(lines) >= max_lines:
                return None
    if current: lines.append(current)
    return lines if len(lines) <= max_lines else None


def _ellipsize_to_width(canvas: Canvas, text: str, font, usable: int) -> str:
    """Kürzt einen Text sicher auf Pixelbreite und hängt genau eine Ellipse an."""
    value=str(text).strip().rstrip(" .,-")
    suffix="…"
    while value and _text_width(canvas, value + suffix, font) > usable:
        value=value[:-1].rstrip()
    return (value + suffix) if value else suffix


def _balanced_album_lines(canvas: Canvas, album: str, font, usable: int) -> list[str]:
    """Albumtitel maximal zweizeilig, mit bewusst kürzerer zweiter Zeile.

    Kurze Albumtitel bleiben einzeilig. Bei langen Mehrworttiteln wird der
    Umbruch so gewählt, dass Zeile 2 sichtbar kürzer als Zeile 1 ist. Reicht
    selbst das nicht, wird ausschließlich Zeile 2 am Ende ellipsiert.
    """
    text=" ".join(str(album).upper().split())
    if not text:
        return []
    if _text_width(canvas, text, font) <= usable:
        return [text]

    words=text.split()
    if len(words) == 1:
        return [_ellipsize_to_width(canvas, text, font, usable)]

    candidates: list[tuple[float, str, str]] = []
    for split in range(1, len(words)):
        first=" ".join(words[:split])
        second=" ".join(words[split:])
        w1=_text_width(canvas, first, font)
        w2=_text_width(canvas, second, font)
        if w1 <= usable and w2 <= usable and w2 < w1:
            # Bevorzugt ausgewogene Zeilen, aber mit klar kürzerer zweiter Zeile.
            # Ein Zielverhältnis um 0,78 wirkt typografisch weniger blockartig.
            ratio=w2 / max(1, w1)
            score=abs(ratio - 0.78)
            candidates.append((score, first, second))
    if candidates:
        _, first, second=min(candidates, key=lambda item: item[0])
        return [first, second]

    # Vollständiger Text passt nicht in zwei Zeilen mit gewünschter Hierarchie.
    # Suche den längsten sinnvollen ersten Block und kürze nur den Rest.
    best_first=""
    best_rest=""
    for split in range(1, len(words)):
        first=" ".join(words[:split])
        rest=" ".join(words[split:])
        w1=_text_width(canvas, first, font)
        if w1 > usable:
            continue
        # Zeile 2 soll nach der Kürzung weiterhin sichtbar kürzer bleiben.
        second_limit=min(usable, max(40, int(w1 * 0.90)))
        shortened=_ellipsize_to_width(canvas, rest, font, second_limit)
        if _text_width(canvas, shortened, font) < w1:
            best_first, best_rest=first, shortened
    if best_first:
        return [best_first, best_rest]

    # Extremfall: schon das erste Wort ist zu breit.
    first=_ellipsize_to_width(canvas, words[0], font, usable)
    if len(words) == 1:
        return [first]
    second_limit=max(40, min(usable, int(_text_width(canvas, first, font) * 0.90)))
    second=_ellipsize_to_width(canvas, " ".join(words[1:]), font, second_limit)
    return [first, second]

def _title_lines(canvas: Canvas, text: str, font, usable: int) -> list[str]:
    """Wrap at words first, splitting only tokens wider than the panel."""
    lines = []
    current = ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if _text_width(canvas, candidate, font) <= usable:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        for char in word:
            if current and _text_width(canvas, current + char, font) > usable:
                lines.append(current)
                current = ""
            current += char
    if current:
        lines.append(current)
    return lines


def _fit_title(canvas: Canvas, title: str) -> tuple[list[str], object, int]:
    title = title.rstrip(".") + "."
    usable = WIDTH - 44
    # Prefer full words at the existing font sizes; split long tokens only
    # when necessary at the minimum size, before considering truncation.
    for size in range(68, 37, -2):
        font = canvas.fonts.semibold(size)
        lines = _wrap_words(canvas, title, font, usable, 3)
        if lines and all(_text_width(canvas, line, font) <= usable for line in lines):
            if " ".join(lines) == " ".join(title.split()):
                return lines, font, size
    lines = _title_lines(canvas, title, font, usable)
    if len(lines) > 3:
        lines = lines[:2] + [_ellipsize_to_width(canvas, lines[2], font, usable)]
    return lines, font, 38

def render_curnt(canvas:Canvas,entity:EntityState,now:datetime,cover:Image.Image|None=None,release_year:str='na',service_label:str='Spotify')->None:
    """CURNT Spotify: final typographic reference, deliberately without cover/progress."""
    attrs=entity.attributes
    title=str(attrs.get('media_title') or service_label or 'Musik')
    artist=str(attrs.get('media_artist') or '')
    album=str(attrs.get('media_album_name') or '')
    source=str(attrs.get('source') or '').strip()

    _tracked_center(canvas,t('JETZT LÄUFT'),126,16,3,small=True)

    lines,title_font,title_size=_fit_title(canvas,title)
    line_h=title_size+6
    title_top=184
    block_h=len(lines)*line_h
    y=title_top
    for line in lines:
        canvas.draw.text(((WIDTH-_text_width(canvas,line,title_font))//2,y),line,font=title_font,fill=0)
        y += line_h

    artist_y=max(330,title_top+block_h+28)
    if artist:
        # Artist is normal display typography (DejaVu), not Sora.
        artist_font=canvas.fonts.bold(26)
        artist_lines=_wrap_words(canvas,artist,artist_font,WIDTH-60,2) or [artist]
        for line in artist_lines:
            canvas.draw.text(((WIDTH-_text_width(canvas,line,artist_font))//2,artist_y),line,font=artist_font,fill=0)
            artist_y += 32

    # Album ist inhaltlich Teil der Musikmetadaten und steht deshalb direkt
    # unter dem Artist. Die Service-/Raumzeile folgt als kleine Quellenangabe
    # unterhalb des gesamten Albumblocks.
    album_y=max(455,artist_y+46)
    if album or attrs.get('audio_source')!='radio':
        _tracked_center(canvas,'ALBUM',album_y,14,3,small=True)
    yy=album_y+34
    if album:
        album_font=canvas.fonts.bold(25)
        album_lines=_balanced_album_lines(canvas,album,album_font,WIDTH-70)
        for line in album_lines:
            canvas.draw.text(((WIDTH-_text_width(canvas,line,album_font))//2,yy),line,font=album_font,fill=0)
            yy += 31
        if release_year and release_year!='na':
            year_font=canvas.fonts.small_bold(16)
            year=str(release_year)
            canvas.draw.text(((WIDTH-_text_width(canvas,year,year_font))//2,yy+8),year,font=year_font,fill=0)
            yy += 30
    elif release_year and release_year!='na':
        year_font=canvas.fonts.small_bold(16)
        year=str(release_year)
        canvas.draw.text(((WIDTH-_text_width(canvas,year,year_font))//2,yy),year,font=year_font,fill=0)
        yy += 28

    context_y=max(yy+24, album_y+82)
    context=((f"{service_label} – {source}" if source else service_label) if service_label.lower() in ('spotify','tunein','radio browser') else service_label).upper()
    context_font=canvas.fonts.small_bold(16)
    context_w=_text_width(canvas,context,context_font)
    canvas.draw.text(((WIDTH-context_w)//2,context_y),context,font=context_font,fill=0)
