from __future__ import annotations

import json
from collections.abc import Mapping


def _first(form: Mapping[str, object], name: str, default: str = "") -> str:
    value = form.get(name, default)
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else str(default)
    return str(value if value is not None else default)


def _quote(value: object) -> str:
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ') + '"'


PRINTER_FIELDS = ("printer", "printer_material", "printer_progress", "printer_finish", "printer_nozzle_temperature", "printer_bed_temperature")

def printer_configuration_lines(form: Mapping[str, object], old: Mapping[str, object]) -> list[str]:
    """Build the small global [printer] section from the web form.

    The list of material entities is deliberately provider metadata rather than
    an HA entity field itself: Bambu can switch AMS slots during a job.
    """
    previous = dict(old.get("printer", {})) if isinstance(old.get("printer", {}), Mapping) else {}
    raw = _first(form, "printer_material_entities", "")
    if raw:
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = []
    else:
        parsed = previous.get("material_entities", [])
    materials = [str(value).strip() for value in parsed if str(value).strip()] if isinstance(parsed, list) else []
    lines = [
        "", "[printer]",
        f"display_name = {_quote(_first(form, 'printer_display_name', '3D-Drucker'))}",
        f"provider = {_quote(_first(form, 'printer_provider', str(previous.get('provider', 'prusalink'))))}",
    ]
    # Keep HA sensor mappings when selecting the alternative native source.
    backup = dict(previous.get("ha_entities", {}) or {})
    old_entities = dict(old.get("entities", {}) or {})
    if previous.get("provider") != "prusalink_direct":
        backup = {k: str(old_entities[k]) for k in PRINTER_FIELDS if old_entities.get(k)}
    if _first(form, "printer_provider", str(previous.get("provider", "prusalink"))) == "prusalink_direct":
        for k in PRINTER_FIELDS:
            value = _first(form, k)
            if value and not value.startswith("curnt.prusalink_"):
                backup[k] = value
        if backup:
            lines.append("ha_entities = { " + ", ".join(k + " = " + _quote(v) for k,v in backup.items() if k in PRINTER_FIELDS) + " }")
    native_id = _first(form, "printer_native_id", str(previous.get("native_id", "")))
    if native_id:
        lines.append("native_id = " + _quote(native_id))
    if materials:
        lines.append("material_entities = [" + ", ".join(_quote(value) for value in dict.fromkeys(materials)) + "]")
    return lines
