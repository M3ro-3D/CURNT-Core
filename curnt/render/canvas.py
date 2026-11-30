from __future__ import annotations

from datetime import datetime
import unicodedata
from PIL import Image, ImageDraw

from curnt.render.fonts import Fonts

WIDTH = 480
HEIGHT = 800
MARGIN = 24
CONTENT_BOTTOM = 752


class Canvas:
    def __init__(self, fonts: Fonts) -> None:
        self.fonts = fonts
        self.image = Image.new("1", (WIDTH, HEIGHT), 1)
        self.draw = ImageDraw.Draw(self.image)
        self.y = 22

    def remaining(self) -> int:
        return CONTENT_BOTTOM - self.y

    def rule(self, y: int | None = None, width: int = 2) -> None:
        yy = self.y if y is None else y
        self.draw.line((MARGIN, yy, WIDTH - MARGIN, yy), fill=0, width=width)

    def title(self, text: str, size: int = 34, centered: bool = False) -> None:
        font = self.fonts.bold(size)
        if centered:
            box = self.draw.textbbox((0, 0), text, font=font)
            x = (WIDTH - (box[2] - box[0])) // 2
        else:
            x = MARGIN
        self.draw.text((x, self.y), text, font=font, fill=0)
        self.y += size + 12

    def text(
        self,
        text: str,
        size: int = 22,
        bold: bool = False,
        indent: int = 0,
        spacing: int = 6,
        max_lines: int | None = None,
    ) -> int:
        if not text:
            return 0
        font = (self.fonts.small_bold(size) if bold else self.fonts.small_regular(size)) if size <= 16 else (self.fonts.bold(size) if bold else self.fonts.regular(size))
        usable = WIDTH - 2 * MARGIN - indent
        lines: list[str] = []
        current = ""
        for word in str(text).split():
            candidate = f"{current} {word}".strip()
            if self.draw.textbbox((0, 0), candidate, font=font)[2] <= usable:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        if max_lines is not None:
            lines = lines[:max_lines]
        for line in lines:
            if self.y + size + spacing > CONTENT_BOTTOM:
                break
            self.draw.text((MARGIN + indent, self.y), line, font=font, fill=0)
            self.y += size + spacing
        return len(lines)

    def row(
        self,
        left: str,
        right: str,
        size: int = 22,
        bold_right: bool = True,
    ) -> None:
        if self.y + size + 7 > CONTENT_BOTTOM:
            return
        lf = self.fonts.regular(size)
        rf = self.fonts.bold(size) if bold_right else self.fonts.regular(size)
        self.draw.text((MARGIN, self.y), left, font=lf, fill=0)
        box = self.draw.textbbox((0, 0), right, font=rf)
        self.draw.text((WIDTH - MARGIN - box[2], self.y), right, font=rf, fill=0)
        self.y += size + 8

    def departure_row(
        self,
        line: str,
        destination: str,
        delay: str,
        departure_time: str,
        size: int = 22,
    ) -> None:
        """
        Zeichnet eine Abfahrtszeile:

        - Liniennummer fett
        - Ziel normal
        - Verspätung normal vor der Uhrzeit
        - Uhrzeit fett und immer ganz rechts
        """
        if self.y + size + 7 > CONTENT_BOTTOM:
            return

        bold_font = self.fonts.bold(size)
        regular_font = self.fonts.regular(size)

        def clean_departure_text(value: object) -> str:
            """Entfernt nicht darstellbare Steuer- und Leerzeichen."""
            text = str(value or "")

            replacements = {
                "\u00a0": " ",
                "\u2007": " ",
                "\u2009": " ",
                "\u202f": " ",
                "\u200b": "",
                "\u200c": "",
                "\u200d": "",
                "\ufeff": "",
                "\t": " ",
                "\r": " ",
                "\n": " ",
                "□": "",
                "�": "",
            }

            for old, new in replacements.items():
                text = text.replace(old, new)

            text = "".join(
                character
                for character in text
                if unicodedata.category(character)
                not in {"Cc", "Cf", "Cs", "Co"}
            )

            return " ".join(text.split()).strip()

        line = clean_departure_text(line)
        destination = clean_departure_text(destination)
        delay = clean_departure_text(delay)
        departure_time = (
            clean_departure_text(departure_time)
            or "–"
        )

        def text_width(value: str, font) -> int:
            box = self.draw.textbbox((0, 0), value, font=font)
            return box[2] - box[0]

        # Uhrzeit ganz rechts.
        time_width = text_width(departure_time, bold_font)
        time_x = WIDTH - MARGIN - time_width

        self.draw.text(
            (time_x, self.y),
            departure_time,
            font=bold_font,
            fill=0,
        )

        # Verspätung unmittelbar links vor der Uhrzeit.
        if delay:
            delay_width = text_width(delay, regular_font)
            delay_x = time_x - delay_width - 8

            self.draw.text(
                (delay_x, self.y),
                delay,
                font=regular_font,
                fill=0,
            )

            destination_limit = delay_x - 8
        else:
            destination_limit = time_x - 8

        # Liniennummer links und fett.
        self.draw.text(
            (MARGIN, self.y),
            line,
            font=bold_font,
            fill=0,
        )

        line_width = text_width(line, bold_font)
        destination_x = MARGIN + line_width + 10
        available_width = max(0, destination_limit - destination_x)

        # Mehrwortige Ziele niemals mitten im Wort abschneiden. Passt das
        # nächste Wort nicht mehr vor die reservierte Zeit-/Verspätungsspalte,
        # wird es komplett weggelassen. Nur ein einzelnes überlanges Wort darf
        # ellipsiert werden.
        visible_destination = destination
        if text_width(visible_destination, regular_font) > available_width:
            words = visible_destination.split()
            if len(words) > 1:
                kept: list[str] = []
                for word in words:
                    candidate = " ".join(kept + [word])
                    if text_width(candidate, regular_font) <= available_width:
                        kept.append(word)
                    else:
                        break
                visible_destination = " ".join(kept)
            else:
                suffix = "…"
                word = visible_destination
                while word:
                    candidate = word.rstrip(" .,-") + suffix
                    if text_width(candidate, regular_font) <= available_width:
                        visible_destination = candidate
                        break
                    word = word[:-1].rstrip()
                else:
                    visible_destination = ""

        if visible_destination:
            self.draw.text(
                (destination_x, self.y),
                visible_destination,
                font=regular_font,
                fill=0,
            )

        self.y += size + 8

    def section(self, heading: str, compact: bool = False) -> None:
        """
        Zeichnet einen Abschnitt mit einheitlichen Abständen:

        - Absatz vor der Trennlinie
        - Absatz nach der Trennlinie
        - Absatz nach der Überschrift
        """
        gap_before_rule = 12 if compact else 14
        gap_after_rule = 14
        gap_after_heading = 12

        self.y += gap_before_rule

        if self.y + 34 > CONTENT_BOTTOM:
            return

        self.rule()
        self.y += gap_after_rule

        self.text(
            heading,
            size=22,
            bold=True,
            spacing=gap_after_heading,
            max_lines=1,
        )

    def centered_section(
        self,
        heading: str,
        size: int = 24,
        gap: int = 6,
    ) -> None:
        """
        Zentrierter Abschnitt nach den globalen Layoutregeln:

        - Leerraum vor der Trennlinie
        - Leerraum nach der Trennlinie
        - Leerraum nach der Überschrift
        """
        gap_before_rule = max(gap, 12)
        gap_after_rule = 14
        gap_after_heading = 14

        self.y += gap_before_rule

        if self.y + size + gap_after_rule + gap_after_heading > CONTENT_BOTTOM:
            return

        self.rule()
        self.y += gap_after_rule

        self.centered_text(
            heading,
            size=size,
            bold=True,
            spacing=gap_after_heading,
            max_lines=1,
        )

    def progress(self, percent: float, height: int = 22) -> None:
        if self.y + height + 8 > CONTENT_BOTTOM:
            return
        percent = max(0.0, min(100.0, float(percent)))
        x1, x2 = MARGIN, WIDTH - MARGIN
        y1, y2 = self.y, self.y + height
        self.draw.rectangle((x1, y1, x2, y2), outline=0, width=2)
        inner = int((x2 - x1 - 6) * percent / 100)
        if inner > 0:
            self.draw.rectangle((x1 + 3, y1 + 3, x1 + 3 + inner, y2 - 3), fill=0)
        self.y += height + 9

    def progress_labeled(
        self,
        percent: float,
        height: int = 30,
        text_size: int = 18,
    ) -> None:
        """Fortschrittsbalken mit zentrierter Prozentangabe."""
        if self.y + height + 9 > CONTENT_BOTTOM:
            return

        percent = max(
            0.0,
            min(100.0, float(percent)),
        )

        x1 = MARGIN
        x2 = WIDTH - MARGIN
        y1 = self.y
        y2 = self.y + height

        self.draw.rectangle(
            (x1, y1, x2, y2),
            outline=0,
            width=2,
        )

        inner_width = x2 - x1 - 6
        filled_width = int(
            inner_width * percent / 100.0
        )

        if filled_width > 0:
            self.draw.rectangle(
                (
                    x1 + 3,
                    y1 + 3,
                    x1 + 3 + filled_width,
                    y2 - 3,
                ),
                fill=0,
            )

        label = f"{percent:.0f}%"
        font = self.fonts.bold(text_size)

        box = self.draw.textbbox(
            (0, 0),
            label,
            font=font,
        )

        label_width = box[2] - box[0]
        label_height = box[3] - box[1]

        label_x = (
            x1 + (x2 - x1 - label_width) // 2
        )
        label_y = (
            y1 + (height - label_height) // 2 - box[1]
        )

        self.draw.rectangle(
            (
                label_x - 7,
                label_y + box[1] - 2,
                label_x + label_width + 7,
                label_y + box[3] + 2,
            ),
            fill=1,
        )

        self.draw.text(
            (label_x, label_y),
            label,
            font=font,
            fill=0,
        )

        self.y += height + 9


    def centered_segments(
        self,
        segments: list[tuple[str, bool]],
        size: int = 22,
        spacing: int = 6,
    ) -> None:
        """
        Zeichnet mehrere Textsegmente gemeinsam zentriert.

        Jedes Segment besteht aus:
        (Text, fett)
        """
        if not segments:
            return

        if self.y + size + spacing > CONTENT_BOTTOM:
            return

        prepared: list[tuple[str, object, int]] = []
        total_width = 0

        for text, bold in segments:
            value = str(text)

            if not value:
                continue

            font = (
                self.fonts.bold(size)
                if bold
                else self.fonts.regular(size)
            )

            box = self.draw.textbbox(
                (0, 0),
                value,
                font=font,
            )

            width = box[2] - box[0]

            prepared.append(
                (value, font, width)
            )

            total_width += width

        if not prepared:
            return

        x = (WIDTH - total_width) // 2

        for value, font, width in prepared:
            self.draw.text(
                (x, self.y),
                value,
                font=font,
                fill=0,
            )
            x += width

        self.y += size + spacing

    def centered_text(
        self,
        text: str,
        size: int = 22,
        bold: bool = False,
        spacing: int = 6,
        max_lines: int | None = None,
        usable_width: int | None = None,
    ) -> int:
        if not text:
            return 0

        font = self.fonts.bold(size) if bold else self.fonts.regular(size)
        usable = usable_width or (WIDTH - 2 * MARGIN)

        lines: list[str] = []
        current = ""

        for word in str(text).split():
            candidate = f"{current} {word}".strip()
            box = self.draw.textbbox((0, 0), candidate, font=font)

            if box[2] - box[0] <= usable:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word

        if current:
            lines.append(current)

        if max_lines is not None:
            lines = lines[:max_lines]

        drawn = 0

        for line in lines:
            if self.y + size + spacing > CONTENT_BOTTOM:
                break

            box = self.draw.textbbox((0, 0), line, font=font)
            width = box[2] - box[0]
            x = (WIDTH - width) // 2

            self.draw.text((x, self.y), line, font=font, fill=0)
            self.y += size + spacing
            drawn += 1

        return drawn

    def footer(self, updated: datetime) -> None:
        text = f"Aktualisiert {updated:%H:%M}"
        font = self.fonts.small_regular(17)
        box = self.draw.textbbox((0, 0), text, font=font)
        x = (WIDTH - (box[2] - box[0])) // 2
        self.draw.text((x, HEIGHT - 33), text, font=font, fill=0)

    def centered(self, text: str, y: int, size: int, bold: bool = True) -> None:
        font = self.fonts.bold(size) if bold else self.fonts.regular(size)
        box = self.draw.textbbox((0, 0), text, font=font)
        self.draw.text(((WIDTH - box[2]) // 2, y), text, font=font, fill=0)
