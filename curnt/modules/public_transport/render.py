from __future__ import annotations

from curnt.modules.public_transport.models import (
    DepartureItem,
    DepartureMessage,
    DirectionHeading,
    TransportItem,
)
from curnt.render.canvas import Canvas


def draw_transport_items(
    canvas: Canvas,
    items: list[TransportItem],
    size: int,
    heading_spacing: int = 8,
) -> None:
    """Zeichnet alle Abfahrtsansichten aus demselben strukturierten Modell."""
    for item in items:
        if isinstance(item, DirectionHeading):
            canvas.centered_text(
                item.label,
                size=size,
                bold=True,
                spacing=heading_spacing,
                max_lines=1,
            )
        elif isinstance(item, DepartureItem):
            canvas.departure_row(
                line=item.line,
                destination=item.destination,
                delay=item.delay_text,
                departure_time=item.departure_time,
                size=size,
            )
        elif isinstance(item, DepartureMessage):
            canvas.row(item.text, item.detail, size)


def draw_curnt_transport(canvas: Canvas, items: list[TransportItem], now) -> None:
    """Reduzierte CURNT-Abfahrtsansicht: absolute Zeiten, klare Hierarchie."""
    from curnt.render.canvas import WIDTH, HEIGHT, MARGIN

    groups: list[tuple[str, list[DepartureItem]]] = []
    current_label = ""
    current: list[DepartureItem] = []
    messages: list[DepartureMessage] = []
    for item in items:
        if isinstance(item, DirectionHeading):
            if current:
                groups.append((current_label, current))
            current_label, current = item.label, []
        elif isinstance(item, DepartureItem):
            current.append(item)
        elif isinstance(item, DepartureMessage):
            messages.append(item)
    if current:
        groups.append((current_label, current))

    if not groups:
        text = messages[0].text if messages else "Keine Abfahrtsdaten"
        detail = messages[0].detail if messages else ""
        canvas.centered_text(text, size=36, bold=True, spacing=10, max_lines=1)
        if detail:
            canvas.centered_text(detail, size=22, bold=False, spacing=8, max_lines=2)
        return

    def centered(text: str, y: int, size: int, bold: bool = True, cx: int = WIDTH // 2) -> None:
        font = canvas.fonts.bold(size) if bold else canvas.fonts.regular(size)
        box = canvas.draw.textbbox((0, 0), text, font=font)
        canvas.draw.text((cx-(box[2]-box[0])//2, y), text, font=font, fill=0)

    def fit_destination(text: str, size: int = 42) -> str:
        destination = text.upper()
        font = canvas.fonts.bold(size)
        maxw = WIDTH - 2*MARGIN
        if canvas.draw.textbbox((0,0), destination, font=font)[2] <= maxw:
            return destination
        words = destination.split()
        if len(words) > 1:
            kept: list[str] = []
            for word in words:
                candidate = " ".join(kept + [word])
                if canvas.draw.textbbox((0,0), candidate, font=font)[2] <= maxw:
                    kept.append(word)
                else:
                    break
            if kept:
                return " ".join(kept)
        while destination and canvas.draw.textbbox((0,0), destination+"…", font=font)[2] > maxw:
            destination = destination[:-1]
        return destination.rstrip()+"…"

    blocks = groups[:2]
    # The visible panel is partitioned into real slots. Every y coordinate is
    # derived from the slot bounds, so secondary departures can never drift
    # below the 800px framebuffer when typography/layout changes.
    divider_y = HEIGHT // 2
    slots = (
        [(24, divider_y - 12), (divider_y + 12, HEIGHT - 24)]
        if len(blocks) > 1 else [(max(24, HEIGHT // 2 - 190), min(HEIGHT - 24, HEIGHT // 2 + 190))]
    )
    for idx, ((_label, departures), (slot_top, slot_bottom)) in enumerate(zip(blocks, slots)):
        slot_h = slot_bottom - slot_top
        first = departures[0]
        line_y = slot_top + int(slot_h * 0.07)
        underline_y = line_y + 43
        destination_y = slot_top + int(slot_h * 0.24)
        main_time_y = slot_top + int(slot_h * 0.43)
        later_line_y = min(slot_bottom - 74, slot_top + int(slot_h * 0.72))
        later_time_y = min(slot_bottom - 38, later_line_y + 31)

        centered(first.line, line_y, 31)
        canvas.draw.line((184, underline_y, 296, underline_y), fill=0, width=1)
        centered(fit_destination(first.destination), destination_y, 42)
        centered(first.departure_time, main_time_y, 76)

        # Up to two following departures fit side by side in every slot.
        later = departures[1:3]
        centers = (155, 325) if len(later) == 2 else (WIDTH // 2,)
        for dep, cx in zip(later, centers):
            centered(dep.line, later_line_y, 21, True, cx)
            centered(dep.departure_time, later_time_y, 29, True, cx)

        if idx == 0 and len(blocks) > 1:
            canvas.draw.line((MARGIN, divider_y, WIDTH-MARGIN, divider_y), fill=0, width=1)

