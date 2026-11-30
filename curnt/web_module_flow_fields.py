"""Server-owned initial form controls for built-in module FLOW editors.

Browser code handles edits and disclosure, never constructs the initial fields.
Names and presence markers are the existing save/preview contract.
"""
from html import escape


def _attr(value):
    return escape(str(value), quote=True)


def render_module_outputs(module_id, spec, language="de"):
    en = language == "en"
    caps = spec["capabilities"]
    selected = spec["selected"]
    controls = []
    for channel, label in (("overview", "Overview"), ("curnt", "CURNT Mode"), ("notification", "Notifications" if en else "Benachrichtigungen")):
        available = bool(caps.get(channel))
        controls.append(f'<label class="view-checkbox"{"" if available else " hidden"}><input type="checkbox" name="module_outputs_{_attr(module_id)}" value="{channel}"{" checked" if channel in selected else ""}{"" if available else " disabled"}> {label}</label>')
    title = "Output" if en else "Ausgabe"
    hint = "Views and notifications can be combined independently. Only supported channels are shown." if en else "Ansichten und Benachrichtigungen sind unabhängig kombinierbar. Nur verfügbare Kanäle werden angezeigt."
    help_text = "ⓘ How do notifications work?" if en else "ⓘ Wie funktionieren Benachrichtigungen?"
    help_button = f'<button type="button" class="context-help-link" data-help-topic="notifications" aria-haspopup="dialog">{help_text}</button>' if caps.get("notification") else ""
    return f'<fieldset class="module-output-targets"><legend>{title}</legend><small>{hint}</small><input type="hidden" name="module_outputs_present_{_attr(module_id)}" value="1"><div class="view-checkboxes">{"".join(controls)}</div>{help_button}</fieldset>'


def render_module_views(module_id, views, spec, language="de"):
    en = language == "en"
    visible = bool(spec["capabilities"].get("overview")) and "overview" in spec["selected"]
    labels = ("Morning report", "Day view", "Evening report") if en else ("Morgenreport", "Tagesansicht", "Abendreport")
    controls = ''.join(f'<label class="view-checkbox"><input type="checkbox" name="module_visibility_{_attr(module_id)}" value="{view}"{" checked" if view in views else ""}> {label}</label>' for view, label in zip(("morning", "day", "evening"), labels))
    title = "Show in" if en else "Anzeigen in"
    hint = "Applies to Morning report, Day view and Evening report. CURNT Mode is independent of these views." if en else "Gilt für Morgenreport, Tagesansicht und Abendreport. CURNT Mode ist davon unabhängig."
    return f'<fieldset class="module-view-targets"{"" if visible else " hidden"}><legend>{title}</legend><small>{hint}</small><input type="hidden" name="module_visibility_present_{_attr(module_id)}" value="1"><div class="view-checkboxes">{controls}</div></fieldset>'


def condition_entities(ha_states):
    entities = {"": "Keine Bedingung", "curnt.meshcoretastic_new_message": "MeshCoreTastic · Neue Nachricht"}
    for item in ha_states:
        key = str(item.get("entity_id") or "").strip()
        if key and key not in entities:
            entities[key] = str((item.get("attributes") or {}).get("friendly_name") or key)
    return entities


def render_condition_catalog(entities):
    # One inert catalog; no repeated thousands of options per condition row.
    return '<template id="module-condition-entities">' + ''.join(f'<option value="{_attr(key)}">{escape(label)}</option>' for key, label in entities.items()) + '</template>'


def render_module_conditions(module_id, cfg, entities):
    """Native saved form values on first paint; full choice catalog on edit."""
    module_id = _attr(module_id)
    operators = (("eq", "ist"), ("ne", "ist nicht"), ("gt", "größer als"), ("gte", "größer/gleich"), ("lt", "kleiner als"), ("lte", "kleiner/gleich"), ("contains", "enthält"))
    def options(items, selected):
        return ''.join(f'<option value="{_attr(key)}"{" selected" if key == selected else ""}>{escape(label)}</option>' for key, label in items)
    logic = "or" if cfg["logic"] == "or" else "and"
    rows = []
    conditions = cfg["conditions"]
    for index in range(1, 11):
        current = conditions[index - 1] if index <= len(conditions) else {}
        entity = str(current.get("entity_id") or "")
        attribute = str(current.get("attribute") or "state")
        operator = str(current.get("operator") or "eq")
        value = current.get("value", "")
        value = "" if value is None else str(value)
        choices = [("", entities[""]), ("curnt.meshcoretastic_new_message", entities["curnt.meshcoretastic_new_message"])]
        if entity and entity not in dict(choices):
            choices.append((entity, entities.get(entity, entity)))
        prefix = f"module_condition_{module_id}_{index}_"
        rows.append(f'<div class="condition-row" data-condition-index="{index}"{"" if entity else " hidden"}><label>Entity<select data-condition-entity name="{prefix}entity">{options(choices, entity)}</select></label><div data-condition-fields><label>Attribut<input data-condition-attribute name="{prefix}attribute" value="{_attr(attribute)}" placeholder="state oder z. B. session.status"></label><label>Vergleich<select data-condition-operator name="{prefix}operator">{options(operators,operator)}</select></label><label>Wert<input data-condition-value name="{prefix}value" value="{_attr(value)}"></label><button type="button" class="secondary" data-condition-remove>Entfernen</button></div></div>')
    return (f'<fieldset class="module-conditions"><legend>Modul anzeigen, wenn …</legend><small>Optional. Bis zu zehn Bedingungen; Attribute dürfen Pfade wie <b>session.status</b> verwenden.</small><input type="hidden" data-condition-present name="module_conditions_present_{module_id}" value="1"><label>Bedingungen erfüllen<select data-condition-logic name="module_condition_logic_{module_id}">{options((("and", "Alle"), ("or", "Mindestens eine")),logic)}</select></label>' + ''.join(rows) + f'<button type="button" class="secondary" data-condition-add>+ Bedingung hinzufügen</button><small class="condition-room-hint">Für ein Raum-/source-Feld ist <b>all</b> möglich und bedeutet: alle Räume.</small><input type="hidden" name="module_conditions_explicit_{module_id}" value="{int(cfg["explicit"])}"></fieldset>')
