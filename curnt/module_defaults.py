from __future__ import annotations

import copy
from typing import Any, Iterable, Mapping

from curnt.modules.registry import builtin_modules
from curnt.module_sdk.config_store import RUNTIME_CONFIG_KEYS


def _nonempty(value: Any) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def apply_module_defaults(display_config: Mapping[str, Any] | None, defaults: Mapping[str, Any] | None) -> dict[str, Any]:
    """Build effective per-display module/entity configuration.

    Defaults are cluster-owned seed values. A DisplayConfig only needs to store
    values that differ for that display. Nothing here mutates either owner.
    """
    result = copy.deepcopy(dict(display_config or {}))
    source = dict(defaults or {})
    default_entities = source.get("entities", {})
    if isinstance(default_entities, Mapping):
        entities = copy.deepcopy(dict(default_entities))
        own = result.get("entities", {})
        if isinstance(own, Mapping):
            entities.update(copy.deepcopy(dict(own)))
        if entities:
            result["entities"] = entities
    from curnt.services.spotify_direct import DIRECT_ENTITY_ID
    own_spotify = result.get("spotify", {})
    if isinstance(own_spotify, Mapping):
        # Credentials are master-owned, not part of per-display defaults.
        inherited_spotify = source.get("spotify", {})
        if isinstance(inherited_spotify, Mapping) and not own_spotify.get("provider") and not own_spotify.get("entity") and not dict(display_config or {}).get("entities", {}).get("spotify_entity"):
            own_spotify = dict(inherited_spotify) | dict(own_spotify)
            if own_spotify:
                result["spotify"] = own_spotify
        if own_spotify.get("provider") == "spotify_direct":
            result.setdefault("entities", {})["spotify_entity"] = DIRECT_ENTITY_ID
    own_printer = result.get("printer", {})
    if not dict(display_config or {}).get("printer") and not dict(display_config or {}).get("entities", {}).get("printer") and isinstance(source.get("printer"), Mapping):
        result["printer"] = copy.deepcopy(source["printer"])
    if dict(result.get("printer", {}) or {}).get("provider") == "prusalink_direct":
        from curnt.services.prusa_runtime import entity_id
        from curnt.web_entity_config import PRINTER_FIELDS
        native_id = result["printer"].get("native_id")
        for field in PRINTER_FIELDS:
            result.setdefault("entities", {})[field] = entity_id(native_id) if field == "printer" and native_id else ""
    default_custom = source.get("custom_modules", {})
    if isinstance(default_custom, Mapping):
        custom = result.setdefault("custom_modules", {})
        if not isinstance(custom, dict):
            custom = {}
            result["custom_modules"] = custom
        for module_id, values in default_custom.items():
            if not isinstance(values, Mapping):
                continue
            # Cluster defaults may contain only manifest configuration data.
            # Runtime/presentation state (especially ``enabled``) is always
            # owned by the individual DisplayConfig.  Filtering here also
            # neutralizes stale defaults written by older prereleases.
            merged = {
                key: copy.deepcopy(value)
                for key, value in dict(values).items()
                if str(key) not in RUNTIME_CONFIG_KEYS
            }
            own = custom.get(str(module_id), {})
            if isinstance(own, Mapping):
                merged.update(copy.deepcopy(dict(own)))
            custom[str(module_id)] = merged
    return result


def learn_module_defaults(defaults: Mapping[str, Any] | None, display_config: Mapping[str, Any] | None, manifests: Iterable[Any] = ()) -> dict[str, Any]:
    """Fill only missing cluster defaults from one explicitly saved display.

    Existing defaults are immutable through ordinary display saves. This makes
    "first configured anywhere in the cluster" deterministic and prevents a
    later per-device override from silently becoming everybody's default.
    """
    result = copy.deepcopy(dict(defaults or {}))
    entities_default = result.setdefault("entities", {})
    if not isinstance(entities_default, dict):
        entities_default = {}
        result["entities"] = entities_default
    own_entities = dict(display_config.get("entities", {})) if isinstance(display_config, Mapping) and isinstance(display_config.get("entities", {}), Mapping) else {}
    owned_keys: set[str] = set()
    for module in builtin_modules():
        owned_keys.update(str(key) for key in getattr(module, "entity_keys", ()) if str(key))
        prefixes = tuple(str(p) for p in getattr(module, "entity_prefixes", ()) if str(p))
        for key in own_entities:
            if any(str(key).startswith(prefix) for prefix in prefixes):
                owned_keys.add(str(key))
    from curnt.services.spotify_direct import DIRECT_ENTITY_ID
    spotify = dict((display_config or {}).get("spotify", {}) or {})
    if "spotify" not in result and "spotify_entity" not in entities_default and spotify.get("provider") == "spotify_direct" and spotify.get("source"):
        result["spotify"] = {"provider":"spotify_direct", "source":spotify["source"]}
    printer = dict((display_config or {}).get("printer", {}) or {})
    if "printer" not in result and "printer" not in entities_default and printer.get("provider") == "prusalink_direct" and printer.get("native_id"):
        result["printer"] = {"provider":"prusalink_direct", "native_id":printer["native_id"], "display_name":printer.get("display_name","3D-Drucker")}
    for key in sorted(owned_keys):
        value = own_entities.get(key)
        if key == "spotify_entity" and value == DIRECT_ENTITY_ID:
            continue
        if key not in entities_default and _nonempty(value):
            entities_default[key] = copy.deepcopy(value)

    custom_default = result.setdefault("custom_modules", {})
    if not isinstance(custom_default, dict):
        custom_default = {}
        result["custom_modules"] = custom_default
    own_custom = dict(display_config.get("custom_modules", {})) if isinstance(display_config, Mapping) and isinstance(display_config.get("custom_modules", {}), Mapping) else {}
    for manifest in manifests or ():
        module_id = str(getattr(manifest, "id", "") or "")
        own = own_custom.get(module_id, {})
        if not module_id or not isinstance(own, Mapping):
            continue
        target = custom_default.setdefault(module_id, {})
        if not isinstance(target, dict):
            target = {}
            custom_default[module_id] = target
        field_keys = {str(getattr(field, "key", "") or "") for field in getattr(manifest, "config_fields", ())}
        for key in sorted(field_keys):
            value = own.get(key)
            if key and key not in RUNTIME_CONFIG_KEYS and key not in target and _nonempty(value):
                target[key] = copy.deepcopy(value)
    return result


def compact_display_overrides(display_config: Mapping[str, Any] | None, defaults: Mapping[str, Any] | None, manifests: Iterable[Any] = ()) -> dict[str, Any]:
    """Drop per-display values equal to inherited defaults; keep real overrides."""
    result = copy.deepcopy(dict(display_config or {}))
    source = dict(defaults or {})
    default_entities = source.get("entities", {})
    entities = result.get("entities", {})
    if isinstance(default_entities, Mapping) and isinstance(entities, dict):
        for key in list(entities):
            if key in default_entities and entities[key] == default_entities[key]:
                entities.pop(key, None)
        if not entities:
            result.pop("entities", None)
    default_custom = source.get("custom_modules", {})
    custom = result.get("custom_modules", {})
    manifests_by_id = {str(getattr(m, "id", "")): m for m in manifests or ()}
    if isinstance(default_custom, Mapping) and isinstance(custom, dict):
        for module_id, cfg in list(custom.items()):
            if not isinstance(cfg, dict):
                continue
            inherited = default_custom.get(module_id, {})
            manifest = manifests_by_id.get(str(module_id))
            field_keys = {str(getattr(f, "key", "") or "") for f in getattr(manifest, "config_fields", ())} if manifest else set()
            if isinstance(inherited, Mapping):
                for key in list(cfg):
                    if key not in RUNTIME_CONFIG_KEYS and key in field_keys and key in inherited and cfg[key] == inherited[key]:
                        cfg.pop(key, None)
    return result


def portable_display_profile(display_config: Mapping[str, Any] | None, manifests: Iterable[Any] = ()) -> dict[str, Any]:
    """Copy presentation behaviour, never source hardware or sensor overrides."""
    result = copy.deepcopy(dict(display_config or {}))
    display = result.get("display")
    if isinstance(display, dict):
        display.pop("enabled", None)
    result.pop("entities", None)
    manifests_by_id = {str(getattr(m, "id", "")): m for m in manifests or ()}
    custom = result.get("custom_modules", {})
    if isinstance(custom, dict):
        for module_id, cfg in custom.items():
            if not isinstance(cfg, dict):
                continue
            manifest = manifests_by_id.get(str(module_id))
            if manifest is None:
                continue
            for field in getattr(manifest, "config_fields", ()):
                cfg.pop(str(getattr(field, "key", "") or ""), None)
    return result
