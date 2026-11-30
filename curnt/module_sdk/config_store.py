from __future__ import annotations

from typing import Any, Mapping


CUSTOM_MODULES_KEY = "custom_modules"


def load_module_configs(display_config: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return per-display custom-module configuration.

    Generation 2 keeps no standalone second configuration store. The
    module manifest/definition is global, but every runtime choice belongs to
    the selected DisplayConfig under ``custom_modules``.
    """
    source = display_config if isinstance(display_config, Mapping) else {}
    raw = source.get(CUSTOM_MODULES_KEY, {})
    if not isinstance(raw, Mapping):
        return {}
    return {
        str(module_id): dict(value)
        for module_id, value in raw.items()
        if isinstance(value, Mapping)
    }


def module_config(display_config: Mapping[str, Any] | None, module_id: str) -> dict[str, Any]:
    return dict(load_module_configs(display_config).get(str(module_id), {}))


def effective_module_config(manifest, stored: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return the runtime-effective config for a declarative module.

    Precedence for declarative config fields is:
      explicit stored key -> manifest default -> absent/empty.

    Runtime-only settings (enabled, conditions, refresh, visibility, ...) remain
    owned by the stored DisplayConfig and are not synthesized here.
    """
    result = dict(stored or {})
    for field in getattr(manifest, "config_fields", ()):
        key = str(getattr(field, "key", "") or "")
        if not key or key in result:
            continue
        default = getattr(field, "default", None)
        if default is not None:
            result[key] = default
    return result


def effective_module_configs(manifests, stored_configs: Mapping[str, Mapping[str, Any]] | None) -> dict[str, dict[str, Any]]:
    stored_configs = stored_configs if isinstance(stored_configs, Mapping) else {}
    return {
        str(manifest.id): effective_module_config(manifest, stored_configs.get(str(manifest.id), {}))
        for manifest in manifests or ()
    }

def default_conditions_for_config(manifest, config: Mapping[str, Any] | None) -> tuple[dict[str, str], ...]:
    """Resolve manifest first-install Condition defaults through config fields.

    Returned conditions use the normal user-owned Condition shape. Once saved,
    they are ordinary DisplayConfig and manifest updates never recreate them.
    """
    effective = effective_module_config(manifest, config)
    result: list[dict[str, str]] = []
    for field, attribute, operator, value in getattr(manifest, "default_conditions", ()) or ():
        entity_id = str(effective.get(str(field), "") or "").strip()
        if not entity_id:
            continue
        result.append({"entity_id": entity_id, "attribute": str(attribute or "state"), "operator": str(operator or "eq"), "value": str(value).lower() if isinstance(value, bool) else str(value)})
    return tuple(result[:10])

def replace_module_config(display_config: dict[str, Any], module_id: str, config: Mapping[str, Any] | None) -> None:
    modules = display_config.setdefault(CUSTOM_MODULES_KEY, {})
    if not isinstance(modules, dict):
        modules = {}
        display_config[CUSTOM_MODULES_KEY] = modules
    module_id = str(module_id)
    if config is None:
        modules.pop(module_id, None)
    else:
        modules[module_id] = dict(config)

RUNTIME_CONFIG_KEYS = frozenset({
    "enabled", "refresh_minutes", "refresh_triggers", "visibility",
    "conditions", "condition_logic", "outputs", "auto_foreground", "live_enabled",
})


def migrate_module_config(manifest, stored: Mapping[str, Any] | None, inherited_defaults: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Migrate one stored module config to the currently installed manifest.

    User values for still-declared fields and CURNT-owned runtime settings are
    retained. New fields get their defaults through effective_module_config;
    obsolete manifest field keys are removed deterministically.
    """
    source = dict(stored or {})
    inherited_defaults = dict(inherited_defaults or {})
    allowed = RUNTIME_CONFIG_KEYS | {
        str(getattr(field, "key", "")) for field in getattr(manifest, "config_fields", ())
        if str(getattr(field, "key", ""))
    }
    removed = tuple(sorted(key for key in source if key not in allowed))
    migrated = {key: value for key, value in source.items() if key in allowed}
    # rc14: installation/update defaults are materialized once. Existing user
    # values always win; a later manifest update may only fill a missing key.
    for field in getattr(manifest, "config_fields", ()):
        key = str(getattr(field, "key", "") or "")
        default = getattr(field, "default", None)
        if key and key not in migrated and key not in inherited_defaults and default is not None:
            migrated[key] = default
    if "auto_foreground" not in migrated:
        migrated["auto_foreground"] = bool(getattr(manifest, "auto_foreground_default", False))
    if bool(getattr(manifest, "live_capable", False)) and "live_enabled" not in migrated:
        migrated["live_enabled"] = bool(getattr(manifest, "live_default_enabled", False))
    return migrated, removed


def migrate_installed_module_configs(private_dir, manifest) -> dict[str, tuple[str, ...]]:
    """Apply manifest config migration to every stored DisplayConfig."""
    from pathlib import Path
    from curnt.gen2.state import Generation2Store

    store = Generation2Store(Path(private_dir))
    changes: dict[str, tuple[str, ...]] = {}
    if not store.displays_dir.exists():
        return changes
    defaults = store.load_module_defaults()
    inherited_custom = defaults.get("custom_modules", {}) if isinstance(defaults, Mapping) else {}
    inherited = inherited_custom.get(str(manifest.id), {}) if isinstance(inherited_custom, Mapping) else {}
    inherited = dict(inherited) if isinstance(inherited, Mapping) else {}
    for path in sorted(store.displays_dir.glob("*.json")):
        device_id = path.stem
        display = store.display_config(device_id)
        configs = load_module_configs(display)
        if manifest.id not in configs:
            continue
        migrated, removed = migrate_module_config(manifest, configs[manifest.id], inherited)
        if migrated != configs[manifest.id]:
            replace_module_config(display, manifest.id, migrated)
            store.save_display(device_id, display)
            changes[device_id] = removed
    return changes
