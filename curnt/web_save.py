from __future__ import annotations

from curnt import web_setup as _ws
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.config_partition import NON_GLOBAL_ROOTS

# Stable 0.6.14 semantics: a built-in module drawer is its own dirty scope.
# This prevents unrelated, currently hidden form controls from overwriting the
# selected device when one module is saved. MeshCoreTastic is Gen-2 native and
# owns only modules.meshcoretastic, so it needs no parallel entity/root schema.
MODULE_SCOPE_ROOTS = {
    "weather": {"modules", "ventilation"},
    "public_transport": {"modules", "public_transport"},
    "football": {"modules"},
    "warnings": {"modules"},
    "printer": {"modules", "printer"},
    "spotify": {"modules", "spotify"},
    "meshcoretastic": {"modules"},
}
SEPARATE_FORM_ROOTS = {"custom_modules"}

MODULE_ENTITY_KEYS = {
    "weather": {key for key, _, _ in _ws.WEATHER_FIELDS},
    "public_transport": {"public_transport"},
    "football": {"football_primary", "football_secondary"},
    "warnings": {"nina_1", "nina_2", "nina_3", "nina_4"},
    "printer": {"printer", "printer_material", "printer_progress", "printer_finish", "printer_nozzle_temperature", "printer_bed_temperature"},
    "spotify": {"spotify_entity"},
    "meshcoretastic": set(),
}

def merge_scope(base: dict, generated: dict, scope: str) -> dict:
    if not scope.startswith("module:"):
        return generated
    module_id = scope.split(":", 1)[1]
    result = deep_merge(base, {})
    generated_modules = dict(generated.get("modules", {}))
    if module_id in generated_modules:
        result.setdefault("modules", {})[module_id] = generated_modules[module_id]
    for root in MODULE_SCOPE_ROOTS.get(module_id, set()) - {"modules"}:
        if root in generated:
            result[root] = generated[root]
    keys = MODULE_ENTITY_KEYS.get(module_id, set())
    if keys:
        target = result.setdefault("entities", {})
        source = dict(generated.get("entities", {}))
        for key in keys:
            if key in source:
                target[key] = source[key]
            else:
                target.pop(key, None)
    return result

# Save scopes are an authority boundary: an unknown scope must not silently
# become a full-form write through merge_scopes().
KNOWN_SAVE_SCOPES = frozenset({"display", "system", "device", "hardware", "buttons", "display_geometry", "display_enabled"})

def parse_scopes(raw: str) -> list[str]:
    result = []
    for item in str(raw or "").split(","):
        scope = item.strip()
        if not scope or scope in result:
            continue
        if scope not in KNOWN_SAVE_SCOPES and not (
            scope.partition(":")[0] in {"module", "module_switch"}
            and bool(scope.partition(":")[2])
            and all(ch.isascii() and (ch.isalnum() or ch in "_-") for ch in scope.partition(":")[2])
        ):
            raise ValueError(f"Unbekannter Speicherbereich: {scope}")
        result.append(scope)
    return result or ["display"]

def merge_button_settings(base: dict, generated: dict) -> dict:
    """Only semantic controls; never copy physical inputs or other form defaults."""
    result = deep_merge(base, {})
    actions = generated.get("input", {}).get("actions")
    if isinstance(actions, dict) and actions:
        result.setdefault("input", {})["actions"] = deep_merge(result.get("input", {}).get("actions", {}), actions)
    if "wifi_qr" in generated:
        result["wifi_qr"] = deep_merge(result.get("wifi_qr", {}), generated["wifi_qr"])
    mode = generated.get("curnt_mode", {})
    if "temporary_screen_lighting" in mode:
        result.setdefault("curnt_mode", {})["temporary_screen_lighting"] = mode["temporary_screen_lighting"]
    return result


def merge_narrow_display_settings(base: dict, generated: dict, scopes: list[str]) -> dict:
    result = merge_button_settings(base, generated) if "buttons" in scopes else deep_merge(base, {})
    for scope, key in (("display_geometry", "visible_width_pixels"), ("display_enabled", "enabled")):
        if scope in scopes and key in generated.get("display", {}):
            result.setdefault("display", {})[key] = generated["display"][key]
    return result


def merge_scopes(base: dict, generated: dict, scopes: list[str]) -> dict:
    clean=[scope for scope in scopes if scope] or ["display"]
    # Explicit system/device/module combinations are narrow authority scopes.
    # Never let a mixed request fall through to a full generated-form rewrite.
    # Hardware is Node-owned. Buttons own only semantic input/QR/temporary light.
    # In mixed Flow saves they must not authorize unrelated form defaults.
    narrow = {"system", "device", "hardware", "buttons", "display_geometry", "display_enabled"}
    if all(scope in narrow or scope.startswith(("module:", "module_switch:")) for scope in clean):
        result = deep_merge(base, {})
        if "system" in clean:
            for root, value in generated.items():
                if root not in NON_GLOBAL_ROOTS:
                    result[root] = deep_merge({}, {root: value})[root]
        if "device" in clean and "device" in generated:
            result["device"] = deep_merge({}, {"device": generated["device"]})["device"]
        result = merge_narrow_display_settings(result, generated, clean)
        for scope in clean:
            if scope.startswith("module:"):
                result = merge_scope(result, generated, scope)
        return result
    if any(not scope.startswith("module:") for scope in clean):
        preserved=[root for root in SEPARATE_FORM_ROOTS if root not in generated and root in base]
        if not preserved:
            return generated
        result=deep_merge({},generated)
        for root in preserved:
            result[root]=deep_merge({}, {root:base[root]})[root]
        return result
    result=deep_merge(base,{})
    for scope in clean:
        result=merge_scope(result,generated,scope)
    return result


def validate_module_scopes(scopes: list[str], registered_module_ids: set[str]) -> None:
    """Reject non-existent module targets before any persistence side effect."""
    requested = {scope.partition(":")[2] for scope in scopes if scope.startswith("module:")}
    switches = {scope.partition(":")[2] for scope in scopes if scope.startswith("module_switch:")}
    unknown = (requested - set(MODULE_SCOPE_ROOTS) - set(registered_module_ids)) | (switches - set(registered_module_ids))
    if unknown:
        raise ValueError("Unbekannte Module im Speicherauftrag: " + ", ".join(sorted(unknown)))
