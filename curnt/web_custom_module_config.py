from __future__ import annotations

from typing import Any, Mapping

from curnt.integrations.home_assistant.discovery import validate_entity_reference
from curnt.module_outputs import custom_output_capabilities


def _first(form: Mapping[str, list[str]], key: str, default: str = "") -> str:
    values = form.get(key)
    return str(values[0]) if values else default


def _checked(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def name_not_present(form: Mapping[str, list[str]], module_id: str, field_key: str) -> bool:
    """Partial forms must mark checkbox presence explicitly to allow false."""
    name = f"field_{module_id}_{field_key}"
    return name not in form and name + "_present" not in form


def build_custom_module_config(
    manifest: Any,
    form: Mapping[str, list[str]],
    existing: Mapping[str, object],
    *,
    module_enabled: bool,
    setting_prefix: str,
    entity_states: list[dict] | None = None,
    partial: bool = False,
    allow_disabled_edit: bool = False,
) -> dict[str, object]:
    """Build one declarative module's per-display configuration from a web form.

    ``setting_prefix`` distinguishes the legacy dedicated module endpoint
    (``custom_``) from the Display page's namespaced controls
    (``custom_<module-id>_``). Manifest config fields are already namespaced by
    module id and therefore keep their existing field names.
    """
    result: dict[str, object] = dict(existing) if partial else {}
    # A sparse Flow form must not silently disable a module when the
    # activation control is not part of the submitted section.
    if not partial or setting_prefix + "enabled_present" in form:
        result["enabled"] = bool(module_enabled)
    if setting_prefix + "auto_foreground_present" in form:
        result["auto_foreground"] = _checked(_first(form, setting_prefix + "auto_foreground"))
    elif "auto_foreground" in existing:
        result["auto_foreground"] = bool(existing.get("auto_foreground"))
    else:
        result["auto_foreground"] = bool(getattr(manifest, "auto_foreground_default", False))
    if bool(getattr(manifest, "live_capable", False)):
        if not partial or setting_prefix + "live_enabled_present" in form:
            result["live_enabled"] = _checked(_first(form, setting_prefix + "live_enabled"))

    capabilities = custom_output_capabilities(manifest)
    if setting_prefix + "outputs_present" in form:
        requested_outputs = {str(value) for value in form.get(setting_prefix + "outputs", [])}
        # A disabled checkbox is not submitted. Only channels actually offered
        # by the manifest can ever become active.
        result["outputs"] = [
            channel for channel in ("overview", "curnt", "notification")
            if capabilities.get(channel, False) and channel in requested_outputs
        ]
    elif "outputs" in existing:
        result["outputs"] = list(existing.get("outputs", []))

    if getattr(manifest, "refresh_every_minutes", None) is None and (not partial or setting_prefix + "refresh_minutes" in form):
        raw_refresh = _first(
            form,
            setting_prefix + "refresh_minutes",
            str(existing.get("refresh_minutes", 5)),
        ) or "5"
        result["refresh_minutes"] = max(1, min(60, int(float(raw_refresh))))

    if not partial or setting_prefix + "refresh_triggers_present" in form:
        result["refresh_triggers"] = [
        value
        for value in (
            _first(form, setting_prefix + "refresh_trigger_1"),
            _first(form, setting_prefix + "refresh_trigger_2"),
        )
        if value
    ][:2]


    requested_visibility = {
        str(view) for view in form.get(setting_prefix + "visibility", [])
    }
    if not partial or setting_prefix + "visibility_present" in form:
        result["visibility"] = [
        view for view in ("morning", "day", "evening") if view in requested_visibility
    ]

    conditions = []
    for index in range(1, 11):
        entity_id = _first(form, setting_prefix + f"condition_{index}_entity").strip()
        attribute = _first(
            form, setting_prefix + f"condition_{index}_attribute", "state"
        ).strip() or "state"
        operator = _first(
            form, setting_prefix + f"condition_{index}_operator", "eq"
        ).strip()
        value = _first(form, setting_prefix + f"condition_{index}_value").strip()
        if entity_id:
            conditions.append(
                {
                    "entity_id": entity_id,
                    "attribute": attribute,
                    "operator": operator,
                    "value": value,
                }
            )
    if not partial or setting_prefix + "conditions_present" in form:
        result["conditions"] = conditions[:10]
        result["condition_logic"] = (
        "or"
        if _first(form, setting_prefix + "condition_logic", "and").lower() == "or"
        else "and"
    )

    for field in manifest.config_fields:
        if partial and name_not_present(form, manifest.id, field.key):
            continue
        if not module_enabled and not allow_disabled_edit:
            if field.key in existing:
                result[field.key] = existing[field.key]
            continue

        name = f"field_{manifest.id}_{field.key}"
        if field.type == "boolean":
            field_value: object = _checked(_first(form, name))
        elif field.type == "number":
            raw = _first(form, name)
            field_value = float(raw) if raw else field.default
        else:
            field_value = _first(form, name)

        if field.required and (module_enabled or not allow_disabled_edit) and (field_value is None or str(field_value).strip() == ""):
            raise ValueError(f"{field.label}: Bitte einen Wert angeben.")
        if (
            field.type == "entity"
            and field_value
            and field.entity_domain
            and not str(field_value).startswith(field.entity_domain + ".")
        ):
            raise ValueError(
                f"{field.label}: Entität muss mit {field.entity_domain}. beginnen."
            )
        if field.type == "entity" and field_value and entity_states is not None:
            check = validate_entity_reference(
                entity_states, str(field_value), domain=field.entity_domain or ""
            )
            if check.get("checked") and not check.get("ok"):
                raise ValueError(
                    f"{field.label}: {check.get('message', 'Ungültige Home-Assistant-Entity.')}"
                )
        result[field.key] = field_value

    return result
