from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
import unicodedata
from typing import Any, Iterable


@dataclass(frozen=True)
class EntityCandidate:
    entity_id: str
    name: str
    score: int
    reason: str


@dataclass
class DiscoveryResult:
    candidates: dict[str, list[EntityCandidate]] = field(default_factory=dict)
    detected_modules: dict[str, str] = field(default_factory=dict)

    def best(self, field_name: str) -> EntityCandidate | None:
        values = self.candidates.get(field_name, [])
        return values[0] if values else None


FIELD_RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "outside_temperature": {"include": ("außen", "aussen", "outside", "outdoor", "temperatur", "temperature"), "units": ("°c", "c")},
    "indoor_temperature": {"include": ("innen", "indoor", "raum", "room", "temperatur", "temperature"), "units": ("°c", "c")},
    "temperature": {"include": ("außen", "aussen", "outside", "outdoor", "temperatur", "temperature"), "units": ("°c", "c")},
    "temperature_today_min": {"include": ("heute", "today", "min", "minimum", "tiefst"), "units": ("°c", "c")},
    "temperature_today_max": {"include": ("heute", "today", "max", "maximum", "höchst", "hoechst"), "units": ("°c", "c")},
    "temperature_tomorrow_min": {"include": ("morgen", "tomorrow", "min", "minimum", "tiefst"), "units": ("°c", "c")},
    "temperature_tomorrow_max": {"include": ("morgen", "tomorrow", "max", "maximum", "höchst", "hoechst"), "units": ("°c", "c")},
    "precipitation": {"include": ("niederschlag", "precipitation", "regen", "rain"), "units": ("mm",)},
    "precipitation_probability": {"include": ("wahrscheinlichkeit", "probability", "regen", "rain", "precipitation"), "units": ("%",)},
    "weather_forecast": {"include": ("wetter", "weather", "forecast", "vorhersage")},
    "wind_speed": {"include": ("windgeschwindigkeit", "wind speed", "wind"), "units": ("km/h", "m/s")},
    "wind_gusts": {"include": ("böe", "boee", "gust", "wind"), "units": ("km/h", "m/s")},
    "public_transport": {"include": ("departure", "abfahrt", "public transport", "öpnv", "oepnv", "station", "haltestelle")},
    "football_primary": {"include": ("team tracker", "team_tracker", "football", "soccer", "fußball", "fussball")},
    "football_secondary": {"include": ("team tracker", "team_tracker", "football", "soccer", "fußball", "fussball")},
    "printer": {"include": ("prusa", "bambu", "snapmaker", "printer", "drucker", "print status", "print state")},
    "printer_progress": {"include": ("prusa", "bambu", "snapmaker", "printer", "druck", "progress", "fortschritt"), "units": ("%",)},
    "printer_material": {"include": ("prusa", "bambu", "snapmaker", "printer", "material", "filament", "active tray", "external spool")},
    "printer_finish": {"include": ("prusa", "bambu", "snapmaker", "printer", "finish", "fertig", "ende", "remaining", "time remaining", "end time")},
    "printer_nozzle_temperature": {"include": ("prusa", "bambu", "snapmaker", "nozzle", "düse", "duese", "extruder"), "units": ("°c", "c")},
    "printer_bed_temperature": {"include": ("prusa", "bambu", "snapmaker", "bed", "heizbett", "druckbett"), "units": ("°c", "c")},
    "nina_entity": {"include": ("nina", "warning", "warnung", "katwarn")},
    "music_player": {"include": ("spotify", "music assistant", "mass", "media player", "musik")},
    "spotify_entity": {"include": ("spotify", "music assistant", "mass", "media player", "musik")},
}


def _text(state: dict[str, Any]) -> str:
    attrs = state.get("attributes") or {}
    values = [
        state.get("entity_id", ""),
        attrs.get("friendly_name", ""),
        attrs.get("device_class", ""),
        attrs.get("state_class", ""),
        attrs.get("attribution", ""),
        attrs.get("integration", ""),
    ]
    return " ".join(str(value) for value in values if value).lower()


def _score(state: dict[str, Any], field_name: str) -> tuple[int, str]:
    rule = FIELD_RULES[field_name]
    attrs = state.get("attributes") or {}
    text = _text(state)
    entity_id = str(state.get("entity_id", ""))
    domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
    unit = str(attrs.get("unit_of_measurement", "")).lower()
    device_class = str(attrs.get("device_class", "")).lower()
    score = 0
    reasons: list[str] = []

    matches = [term for term in rule.get("include", ()) if term in text]
    if matches:
        score += min(50, len(matches) * 12)
        reasons.append("Name passt")
    units = tuple(unit_name.lower() for unit_name in rule.get("units", ()))
    if units and unit in units:
        score += 25
        reasons.append(f"Einheit {attrs.get('unit_of_measurement')}")
    if field_name in {"indoor_temperature", "outside_temperature", "temperature", "temperature_today_min", "temperature_today_max", "temperature_tomorrow_min", "temperature_tomorrow_max", "printer_nozzle_temperature", "printer_bed_temperature"} and device_class == "temperature":
        score += 25
        reasons.append("Temperatursensor")
    if field_name == "weather_forecast":
        if domain == "weather":
            score += 70
            reasons.append("Weather-Entity")
        else:
            score -= 80
    if field_name == "precipitation_probability" and unit == "%":
        score += 20
    if field_name == "nina_entity" and domain == "binary_sensor":
        score += 20
        reasons.append("Warnsensor")
    if field_name == "public_transport" and any(key in attrs for key in ("departures", "next_departures", "data")):
        score += 35
        reasons.append("Abfahrtsdaten erkannt")
    if field_name in {"music_player", "spotify_entity"} and domain == "media_player":
        score += 35
        reasons.append("Media-Player")
        if any(key in attrs for key in ("media_title", "media_artist", "media_album_name")):
            score += 20
            reasons.append("Now-Playing-Daten")
    if field_name.startswith("football_") and any(key in attrs for key in ("team_abbr", "opponent_abbr", "team_score", "opponent_score")):
        score += 40
        reasons.append("Team-Tracker-Daten erkannt")
    if field_name.startswith("printer") and any(term in text for term in ("prusa", "bambu", "snapmaker", "printer", "drucker")):
        score += 20
    if domain not in {"sensor", "binary_sensor", "weather", "media_player"}:
        score -= 20
    return score, ", ".join(reasons) or "Namensähnlichkeit"


def analyze_states(states: Iterable[dict[str, Any]], limit: int = 8) -> DiscoveryResult:
    states = [state for state in states if state.get("entity_id")]
    result = DiscoveryResult()
    for field_name in FIELD_RULES:
        candidates: list[EntityCandidate] = []
        for state in states:
            score, reason = _score(state, field_name)
            if score < 20:
                continue
            attrs = state.get("attributes") or {}
            candidates.append(EntityCandidate(
                entity_id=str(state["entity_id"]),
                name=str(attrs.get("friendly_name") or state["entity_id"]),
                score=score,
                reason=reason,
            ))
        candidates.sort(key=lambda item: (-item.score, item.entity_id))
        result.candidates[field_name] = candidates[:limit]

    module_fields = {
        "weather": ("temperature", "precipitation", "wind_speed"),
        "ventilation": ("indoor_temperature", "temperature"),
        "public_transport": ("public_transport",),
        "football": ("football_primary",),
        "warnings": ("nina_entity",),
        "printer": ("printer", "printer_progress"),
        "spotify": ("spotify_entity",),
    }
    labels = {
        "weather": "Wetterdaten erkannt",
        "ventilation": "Innen- und Außentemperatur erkannt",
        "public_transport": "Abfahrtsdaten erkannt",
        "football": "Team Tracker erkannt",
        "warnings": "Warnsensor erkannt",
        "printer": "3D-Drucker erkannt",
        "spotify": "Musikplayer erkannt",
    }
    for module_id, fields in module_fields.items():
        if all(result.best(field_name) is not None for field_name in fields):
            result.detected_modules[module_id] = labels[module_id]
    return result

ROLE_DOMAINS: dict[str, tuple[str, ...]] = {
    # Bambu Lab exposes the print-stage/status role as a select on current HA
    # integrations, while Prusa/Snapmaker commonly expose a sensor. Both are
    # semantically valid CURNT printer status sources.
    "printer": ("sensor", "select"), "printer_progress": ("sensor",), "printer_material": ("sensor",),
    "printer_finish": ("sensor",), "printer_nozzle_temperature": ("sensor",), "printer_bed_temperature": ("sensor",),
    "football_primary": ("sensor",), "football_secondary": ("sensor",), "public_transport": ("sensor",),
    "spotify_entity": ("media_player",), "music_player": ("media_player",), "nina_entity": ("binary_sensor", "sensor"),
}

# Terms here describe the semantic role, not a concrete integration/model.  They
# are used for ranking only; a manual HA entity always remains possible.
ROLE_ALIASES: dict[str, tuple[str, ...]] = {
    "printer": ("druckstatus", "druck status", "print status", "print state", "job status", "gcode state"),
    "printer_progress": ("druckfortschritt", "fortschritt", "print progress", "progress", "completion", "completed"),
    "printer_material": ("material", "filament", "spule", "spool", "slot", "tray", "ams"),
    "printer_finish": ("verbleibende zeit", "restzeit", "remaining time", "time remaining", "endzeit", "end time", "finish", "fertig"),
    "printer_nozzle_temperature": ("temperatur der duse", "dusentemperatur", "nozzle temperature", "hotend temperature", "extruder temperature"),
    "printer_bed_temperature": ("druckbetttemperatur", "betttemperatur", "bed temperature", "heatbed temperature", "heated bed temperature"),
    "football_primary": ("team tracker", "teamtracker", "fussball", "football", "soccer"),
    "football_secondary": ("team tracker", "teamtracker", "fussball", "football", "soccer"),
    "public_transport": ("abfahrt", "departure", "haltestelle", "station"),
    "spotify_entity": ("spotify", "music assistant", "media player", "musik"),
    "music_player": ("spotify", "music assistant", "media player", "musik"),
    "nina_entity": ("nina", "warnung", "warning"),
}


def _normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii").casefold()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _tokens(value: object) -> tuple[str, ...]:
    return tuple(part for part in _normalize(value).split() if part)


def _fuzzy_term_match(term: str, blob: str, tokens: tuple[str, ...]) -> tuple[bool, int]:
    normalized = _normalize(term)
    if not normalized:
        return True, 0
    if normalized in blob:
        return True, 40
    term_tokens = tuple(normalized.split())
    if len(term_tokens) > 1:
        # Multi-word queries should not turn a broad installation into a match
        # merely because one generic word is present.
        matched = 0
        bonus = 0
        for query_token in term_tokens:
            if query_token in tokens:
                matched += 1; bonus += 18
                continue
            best = max((SequenceMatcher(None, query_token, token).ratio() for token in tokens), default=0.0)
            if best >= 0.78:
                matched += 1; bonus += 12
        return matched == len(term_tokens), bonus
    query_token = term_tokens[0]
    if query_token in tokens:
        return True, 28
    best = max((SequenceMatcher(None, query_token, token).ratio() for token in tokens), default=0.0)
    if best >= 0.78:
        return True, 18
    return False, 0


def entity_metadata(state: dict[str, Any]) -> dict[str, Any]:
    meta = state.get("_curnt")
    return dict(meta) if isinstance(meta, dict) else {}


def entity_device_key(state: dict[str, Any]) -> str:
    meta = entity_metadata(state)
    return str(meta.get("root_device_id") or meta.get("device_id") or "").strip()


def entity_device_name(state: dict[str, Any]) -> str:
    meta = entity_metadata(state)
    return str(meta.get("root_device_name") or meta.get("device_name") or "").strip()


def _search_blob(state: dict[str, Any]) -> str:
    attrs = state.get("attributes") or {}
    meta = entity_metadata(state)
    values = [
        state.get("entity_id", ""), attrs.get("friendly_name", ""), attrs.get("device_class", ""),
        attrs.get("unit_of_measurement", ""), meta.get("entity_name", ""), meta.get("device_name", ""),
        meta.get("root_device_name", ""), meta.get("integration", ""), meta.get("manufacturer", ""),
        meta.get("model", ""), meta.get("area_id", ""),
    ]
    return _normalize(" ".join(str(value) for value in values if value))


def _printer_role_score(state: dict[str, Any], field_name: str) -> tuple[int, list[str]]:
    if not field_name.startswith("printer"):
        return 0, []
    attrs = state.get("attributes") or {}
    blob = _search_blob(state)
    unit = _normalize(attrs.get("unit_of_measurement", ""))
    device_class = _normalize(attrs.get("device_class", ""))
    score = 0
    reasons: list[str] = []
    aliases = ROLE_ALIASES.get(field_name, ())
    alias_hits = [alias for alias in aliases if _normalize(alias) in blob]
    if alias_hits:
        score += min(110, 58 + 16 * (len(alias_hits) - 1))
        reasons.append("Rolle erkannt")
    if field_name == "printer":
        if device_class == "enum" and any(x in blob for x in ("status", "state")):
            score += 45; reasons.append("Statussensor")
    elif field_name == "printer_progress":
        if unit == "%": score += 35; reasons.append("Prozentwert")
    elif field_name == "printer_material":
        if any(key in attrs for key in ("active", "type", "name", "filament_id", "slot")):
            score += 45; reasons.append("Filamentdaten")
        if attrs.get("active") is True:
            score += 80; reasons.append("aktives Material")
    elif field_name == "printer_finish":
        if device_class in {"timestamp", "duration"}:
            score += 40; reasons.append("Zeitwert")
        if unit in {"s", "sec", "min", "h", "hour", "hours"}:
            score += 20
    elif field_name in {"printer_nozzle_temperature", "printer_bed_temperature"}:
        if device_class == "temperature":
            score += 35; reasons.append("Temperatursensor")
        # Target/setpoint temperatures are valid HA entities but not the current
        # temperature CURNT wants to render.
        if any(term in blob for term in ("zieltemperatur", "target temperature", "setpoint")):
            score -= 95; reasons.append("Zielwert verworfen")
    return score, reasons


def search_entities(states: Iterable[dict[str, Any]], query: str = "", *, field_name: str = "", preferred_device: str = "", domain: str = "", limit: int = 25) -> list[dict[str, Any]]:
    """Rank HA entities for the web picker without shipping the full registry to the browser.

    Search is intentionally tolerant of spelling/umlaut differences.  Ranking
    combines semantic role, HA domain/device class/unit, device membership and
    user text.  No candidate is silently persisted; the user confirms a value.
    """
    raw_query_terms = [term for term in re.split(r"\s+", str(query or "").strip()) if term]
    allowed_domains = (str(domain).strip(),) if str(domain).strip() else ROLE_DOMAINS.get(field_name, ())
    results: list[tuple[int, str, dict[str, Any]]] = []
    for state in states:
        entity_id = str(state.get("entity_id", "")).strip()
        if not entity_id:
            continue
        entity_domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
        attrs = state.get("attributes") or {}
        meta = entity_metadata(state)
        blob = _search_blob(state)
        blob_tokens = _tokens(blob)
        query_bonus = 0
        matched_query = True
        for term in raw_query_terms:
            matched, bonus = _fuzzy_term_match(term, blob, blob_tokens)
            if not matched:
                matched_query = False; break
            query_bonus += bonus
        if raw_query_terms and not matched_query:
            continue
        score = query_bonus
        reasons: list[str] = []
        if field_name in FIELD_RULES:
            role_score, role_reason = _score(state, field_name)
            score += role_score
            if role_score > 0:
                reasons.append(role_reason)
        printer_score, printer_reasons = _printer_role_score(state, field_name)
        score += printer_score; reasons.extend(printer_reasons)
        if allowed_domains:
            if entity_domain in allowed_domains:
                score += 20; reasons.append("passende Domain")
            else:
                score -= 45
        device_key = entity_device_key(state)
        if preferred_device and device_key == preferred_device:
            score += 100; reasons.append("gleiches Gerät")
        friendly = str(attrs.get("friendly_name") or meta.get("entity_name") or entity_id)
        if raw_query_terms:
            # Explain context-aware hits without exposing implementation scores.
            if any(_normalize(term) in _normalize(friendly) for term in raw_query_terms): reasons.append("Name passt")
            if any(_normalize(term) in _normalize(entity_id) for term in raw_query_terms): reasons.append("Entity-ID passt")
            if any(_normalize(term) in _normalize(entity_device_name(state)) for term in raw_query_terms): reasons.append("Gerät passt")
        # Without user text we deliberately show only plausible role candidates.
        # Global/manual search with text may return any HA entity.
        if not raw_query_terms and field_name and score < 30:
            continue
        results.append((score, entity_id, {
            "entity_id": entity_id,
            "name": friendly,
            "state": str(state.get("state", "")),
            "unit": str(attrs.get("unit_of_measurement", "")),
            "device_class": str(attrs.get("device_class", "")),
            "device_id": device_key,
            "device_name": entity_device_name(state),
            "integration": str(meta.get("integration", "")),
            "manufacturer": str(meta.get("manufacturer", "")),
            "model": str(meta.get("model", "")),
            "score": score,
            "reason": ", ".join(dict.fromkeys(reason for reason in reasons if reason)),
        }))
    results.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in results[:max(1, min(int(limit), 50))]]



def validate_entity_reference(states: Iterable[dict[str, Any]], entity_id: str, *, field_name: str = "", domain: str = "", catalog_available: bool | None = None) -> dict[str, Any]:
    """Validate a manually entered HA entity against the current cache.

    An empty cache is reported as unchecked rather than as a false negative.
    This keeps existing configurations usable during a temporary HA outage.
    """
    requested = str(entity_id or "").strip()
    if not requested:
        return {"ok": True, "exists": False, "checked": True, "message": ""}
    state_list = [state for state in states if isinstance(state, dict) and state.get("entity_id")]
    if not state_list and not catalog_available:
        return {"ok": True, "exists": False, "checked": False, "message": "Home-Assistant-Daten sind momentan nicht verfügbar."}
    state = next((item for item in state_list if str(item.get("entity_id", "")) == requested), None)
    if state is None:
        return {"ok": False, "exists": False, "checked": True, "message": "Entity wurde im aktuellen Home-Assistant-Datenstand nicht gefunden."}
    expected = (str(domain).strip(),) if str(domain).strip() else ROLE_DOMAINS.get(field_name, ())
    actual = requested.split(".", 1)[0] if "." in requested else ""
    if expected and actual not in expected:
        return {"ok": False, "exists": True, "checked": True, "message": "Entity hat nicht die erwartete Domain: " + ", ".join(expected)}
    attrs = state.get("attributes") or {}
    return {
        "ok": True, "exists": True, "checked": True,
        "message": str(attrs.get("friendly_name") or requested) + " · gefunden",
        "entity_id": requested, "domain": actual,
    }

def printer_device_groups(states: Iterable[dict[str, Any]], *, limit: int = 12) -> list[dict[str, Any]]:
    """Resolve printer roles by HA device membership; model/serial prefixes are never required."""
    states = [state for state in states if isinstance(state, dict) and state.get("entity_id")]
    by_device: dict[str, list[dict[str, Any]]] = {}
    for state in states:
        key = entity_device_key(state)
        if key:
            by_device.setdefault(key, []).append(state)
    groups: list[dict[str, Any]] = []
    fields = ("printer", "printer_progress", "printer_material", "printer_finish", "printer_nozzle_temperature", "printer_bed_temperature")
    for device_id, family in by_device.items():
        metadata = [entity_metadata(state) for state in family]
        provider_text = " ".join(
            str(value) for meta in metadata for value in (meta.get("integration"), meta.get("manufacturer"), meta.get("model"), meta.get("root_device_name")) if value
        ).casefold()
        # Generic printer support stays possible, but known providers get a strong confidence boost.
        provider = ""
        if "bambu" in provider_text:
            provider = "bambu_lab"
        elif "prusa" in provider_text:
            provider = "prusalink"
        elif "snapmaker" in provider_text:
            provider = "snapmaker_u1"
        mapped: dict[str, str] = {}
        total_score = 0
        material_entities: list[str] = []
        for field in fields:
            ranked = search_entities(family, field_name=field, preferred_device=device_id, limit=20 if field == "printer_material" else 8)
            if ranked:
                if field == "printer_material":
                    # Keep the full tray/spool family for runtime selection.  Bambu
                    # may switch AMS slots after configuration, so binding one
                    # currently active slot would be incorrect.
                    eligible: list[dict[str, Any]] = []
                    active: list[dict[str, Any]] = []
                    for candidate in ranked:
                        raw = next((s for s in family if s.get("entity_id") == candidate["entity_id"]), None)
                        attrs = (raw or {}).get("attributes") or {}
                        text = _search_blob(raw or {})
                        is_material = any(key in attrs for key in ("type", "filament_id", "slot")) or any(x in text for x in ("spool", "slot", "tray", "filament", "ams"))
                        if not is_material:
                            continue
                        eligible.append(candidate)
                        if attrs.get("active") is True:
                            active.append(candidate)
                    if eligible:
                        ranked = active + [item for item in eligible if item not in active]
                        material_entities = [str(item["entity_id"]) for item in eligible]
                mapped[field] = str(ranked[0]["entity_id"])
                total_score += int(ranked[0]["score"])
        if "printer" not in mapped or "printer_progress" not in mapped:
            continue
        label = next((entity_device_name(state) for state in family if entity_device_name(state)), device_id)
        groups.append({
            "id": device_id, "label": label, "fields": mapped, "provider": provider,
            "score": total_score, "device_based": True, "material_entities": material_entities,
        })
    groups.sort(key=lambda item: (-len(item["fields"]), -int(item["score"]), str(item["label"])))
    return groups[:limit]
