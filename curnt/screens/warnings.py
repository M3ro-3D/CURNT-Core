from __future__ import annotations

import re

from curnt.models import EntityState, OverviewNotification
from curnt.render.canvas import Canvas
from curnt.screens.overview_notification import notification_heading


def active_nina(states: dict[str, EntityState], e: dict[str, str]) -> list[dict[str, str]]:
    warnings: dict[str, dict[str, str]] = {}
    for key, entity_id in e.items():
        if not key.startswith("nina_"):
            continue
        entity = states.get(entity_id)
        if not entity or entity.state.lower() != "on":
            continue
        attrs = entity.attributes
        warning_id = str(attrs.get("id") or entity_id)
        warnings[warning_id] = {
            "headline": str(attrs.get("headline") or "Warnung"),
            "description": str(attrs.get("recommended_actions")
                               or attrs.get("description") or ""),
            "severity": str(attrs.get("severity") or ""),
        }
    return list(warnings.values())


def _clean_warning_title(headline: str) -> str:
    """
    Kürzt typische NINA-/DWD-Überschriften auf die eigentliche Warnart.
    """
    title = str(headline or "Wetterwarnung").strip()

    prefixes = (
        "Amtliche WARNUNG vor ",
        "Amtliche Warnung vor ",
        "AMTLICHE WARNUNG VOR ",
        "Warnung vor ",
        "WARNUNG VOR ",
    )

    for prefix in prefixes:
        if title.startswith(prefix):
            title = title[len(prefix):].strip()
            break

    # Häufig angehängte Gebietsangaben entfernen.
    title = re.sub(
        r"\s+für\s+(?:die\s+)?(?:Stadt|Region|Kreis|Gemeinde)\b.*$",
        "",
        title,
        flags=re.IGNORECASE,
    )

    title = re.sub(r"\s+", " ", title).strip(" .:-")

    if not title:
        return "WETTERWARNUNG"

    return title.upper()


def _warning_sentences(value: str) -> list[str]:
    """
    Zerlegt Warntexte in kurze, bereinigte Aussagen.
    """
    raw = str(value or "").replace("\r", "\n")

    # HTML-Reste und Aufzählungszeichen entfernen.
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = raw.replace("•", "\n")
    raw = raw.replace("·", "\n")
    raw = raw.replace("\t", " ")
    raw = re.sub(r"[ ]+", " ", raw)

    parts = re.split(
        r"(?:\n+|(?<=[.!?;])\s+)",
        raw,
    )

    result: list[str] = []

    for part in parts:
        sentence = part.strip(" \n\r\t-–•")

        if not sentence:
            continue

        sentence = re.sub(r"\s+", " ", sentence)

        if sentence not in result:
            result.append(sentence)

    return result


def _short_warning_sentence(sentence: str) -> str:
    """
    Kürzt typische amtliche Formulierungen für die Displayanzeige.
    """
    text = str(sentence or "").strip()

    replacements = (
        (
            r"^Gefahr durch\s+",
            "",
        ),
        (
            r"^Es besteht Gefahr durch\s+",
            "",
        ),
        (
            r"^Mögliche Gefahren(?: sind)?:?\s*",
            "",
        ),
        (
            r"^Es können\s+",
            "",
        ),
        (
            r"^Es kann\s+",
            "",
        ),
        (
            r"^Bitte beachten Sie(?: außerdem)?:?\s*",
            "",
        ),
        (
            r"^Handlungsempfehlungen?:?\s*",
            "",
        ),
        (
            r"^Empfehlung(?:en)?:?\s*",
            "",
        ),
    )

    for pattern, replacement in replacements:
        text = re.sub(
            pattern,
            replacement,
            text,
            flags=re.IGNORECASE,
        )

    text = text.strip(" .:-")

    # Besonders lange Standardsätze vereinfachen.
    substitutions = (
        (
            r"Blitzschlag(?: besteht)?(?: Lebensgefahr)?",
            "Blitzschlag",
        ),
        (
            r"umherfliegende Gegenstände",
            "Umherfliegende Gegenstände",
        ),
        (
            r"herabstürzende Äste",
            "Herabstürzende Äste",
        ),
        (
            r"örtlich(?:e|en)? Überflutungen",
            "Örtliche Überflutungen",
        ),
        (
            r"vollgelaufene Keller",
            "Vollgelaufene Keller",
        ),
    )

    for pattern, replacement in substitutions:
        text = re.sub(
            pattern,
            replacement,
            text,
            flags=re.IGNORECASE,
        )

    # Die Zeilen sollen auf dem schmalen Display gut lesbar bleiben.
    if len(text) > 62:
        text = text[:61].rstrip(" .,:;-") + "…"

    return text


def _is_warning_recommendation(sentence: str) -> bool:
    lower = sentence.lower()

    recommendation_words = (
        "meiden sie",
        "halten sie",
        "suchen sie",
        "schließen sie",
        "sichern sie",
        "achten sie",
        "verhalten sie",
        "bleiben sie",
        "stellen sie",
        "fahren sie",
        "verlassen sie",
        "nehmen sie",
        "bringen sie",
        "informieren sie",
        "empfehl",
    )

    return any(word in lower for word in recommendation_words)


def _prepare_warning_details(
    description: str,
) -> tuple[list[str], list[str]]:
    """
    Liefert kompakte Gefahren- und Empfehlungstexte.
    """
    hazards: list[str] = []
    recommendations: list[str] = []

    for sentence in _warning_sentences(description):
        shortened = _short_warning_sentence(sentence)

        if not shortened:
            continue

        if _is_warning_recommendation(sentence):
            if shortened not in recommendations:
                recommendations.append(shortened)
        else:
            if shortened not in hazards:
                hazards.append(shortened)

    return hazards[:3], recommendations[:2]


def draw_nina(
    canvas: Canvas,
    warnings: list[dict[str, str]],
    full: bool = False,
    leading_rule: bool = True,
) -> None:
    """
    Zeigt aktive Warnungen kompakt und für E-Paper optimiert an.
    """
    if not warnings:
        return

    warning = warnings[0]

    title = _clean_warning_title(
        warning.get("headline", "Wetterwarnung")
    )

    description = warning.get("description", "")
    hazards, recommendations = _prepare_warning_details(description)

    heading = notification_heading(OverviewNotification(kind="warning", source="NINA", text=title))
    if leading_rule:
        canvas.centered_section(heading, size=22, gap=4)
    else:
        # Kopf und Notification bilden in den Report-/Tagesansichten einen
        # gemeinsamen Block. Deshalb hier nur Absatz, keine Trennlinie.
        canvas.y += 12
        canvas.centered_text(heading, size=22, bold=True, spacing=14, max_lines=1)

    # Die Warnart wird abhängig von ihrer Länge skaliert.
    if len(title) <= 20:
        title_size = 29
    elif len(title) <= 31:
        title_size = 25
    else:
        title_size = 21

    canvas.centered_text(
        title,
        size=title_size,
        bold=True,
        spacing=6,
        max_lines=2,
    )

    if full:
        if hazards:
            canvas.text(
                "Gefahren",
                size=19,
                bold=True,
                max_lines=1,
            )

            for hazard in hazards:
                canvas.text(
                    f"– {hazard}",
                    size=18,
                    bold=False,
                    max_lines=2,
                )

        if recommendations:
            canvas.text(
                "Empfehlung",
                size=19,
                bold=True,
                max_lines=1,
            )

            for recommendation in recommendations:
                canvas.text(
                    f"– {recommendation}",
                    size=18,
                    bold=False,
                    max_lines=2,
                )

        # Falls keine sinnvolle Zerlegung möglich war, wenigstens einen
        # kurzen Ausschnitt des Originaltexts darstellen.
        if not hazards and not recommendations and description:
            fallback = _short_warning_sentence(description)

            canvas.text(
                fallback,
                size=18,
                bold=False,
                max_lines=3,
            )

    elif hazards:
        # Auf kompakten Seiten nur den wichtigsten Gefahrenhinweis zeigen.
        canvas.text(
            hazards[0],
            size=18,
            bold=False,
            max_lines=2,
        )

    if len(warnings) > 1:
        additional_titles = [
            _clean_warning_title(item.get("headline", "Warnung"))
            for item in warnings[1:3]
        ]

        additional_text = " · ".join(additional_titles)

        if len(warnings) > 3:
            additional_text += f" · +{len(warnings) - 3}"

        canvas.text(
            f"Weitere: {additional_text}",
            size=16,
            bold=False,
            max_lines=2,
        )
