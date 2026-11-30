from __future__ import annotations

from datetime import datetime

from curnt.models import Notification
from curnt.render.canvas import Canvas


def _balanced_title_lines(
    title: str,
) -> tuple[list[str], int]:
    """
    Verteilt einen normalen Benachrichtigungstitel möglichst ausgewogen
    auf höchstens zwei Zeilen und wählt eine passende Schriftgröße.
    """
    cleaned = " ".join(str(title or "Hinweis").split())

    if not cleaned:
        return ["HINWEIS"], 32

    if len(cleaned) <= 18:
        return [cleaned], 34

    words = cleaned.split()

    if len(words) == 1:
        return [cleaned], 26 if len(cleaned) <= 24 else 22

    best_lines: tuple[str, str] | None = None
    best_difference: int | None = None

    for index in range(1, len(words)):
        first = " ".join(words[:index])
        second = " ".join(words[index:])

        difference = abs(len(first) - len(second))

        if best_difference is None or difference < best_difference:
            best_lines = (first, second)
            best_difference = difference

    assert best_lines is not None

    longest = max(len(best_lines[0]), len(best_lines[1]))

    if longest <= 18:
        size = 31
    elif longest <= 23:
        size = 27
    elif longest <= 29:
        size = 24
    else:
        size = 21

    return [best_lines[0], best_lines[1]], size


def _notification_heading(
    notification: Notification,
) -> tuple[str, list[str], int]:
    """
    Liefert Kategorie, Titelzeilen und Schriftgröße.

    Die Home-Assistant-Offlinemeldung bekommt ein festes, gut lesbares
    Layout. Alle anderen Meldungen werden automatisch formatiert.
    """
    title = str(notification.title or "")
    title_lower = title.lower()
    severity = str(notification.severity or "").lower()

    if (
        "home assistant" in title_lower
        and (
            "nicht erreichbar" in title_lower
            or "offline" in title_lower
        )
    ):
        return (
            "VERBINDUNG",
            ["HOME ASSISTANT", "NICHT ERREICHBAR"],
            30,
        )

    if severity in {"info", "minor"}:
        label = "HINWEIS"
    else:
        label = "WARNUNG"

    lines, size = _balanced_title_lines(title)
    return label, lines, size


def render(
    canvas: Canvas,
    notification: Notification,
    now: datetime,
) -> None:
    label, title_lines, title_size = _notification_heading(
        notification
    )

    # Kleine Kategoriezeile oben.
    canvas.centered(
        label,
        36,
        21,
    )

    # Titel mit automatischer Verteilung auf eine oder zwei Zeilen.
    if len(title_lines) == 1:
        title_positions = [88]
    else:
        title_positions = [76, 112]

    for line, y_position in zip(
        title_lines,
        title_positions,
    ):
        canvas.centered(
            line,
            y_position,
            title_size,
        )

    # Trennlinie unterhalb des Titels.
    rule_y = 136 if len(title_lines) == 1 else 151
    canvas.rule(
        rule_y,
        3,
    )

    # Nachrichtentext. Normale Schrift verhindert eine zu schwere,
    # gedrängte Darstellung längerer Fehlermeldungen.
    canvas.y = rule_y + 25
    canvas.text(
        notification.body,
        size=24,
        bold=False,
        spacing=9,
        max_lines=11,
    )

    canvas.footer(notification.created)
