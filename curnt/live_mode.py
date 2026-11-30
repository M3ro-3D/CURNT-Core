from __future__ import annotations

from typing import Any, Mapping

from curnt.module_sdk.config_store import load_module_configs
from curnt.module_runtime import ModuleRuntimeCatalog
from curnt.presentation_runtime import module_runtime_catalog_for_config
from curnt.modules.registry import builtin_modules


def live_modules_for_display(
    config: dict[str, Any],
    states: Mapping[str, Any],
    manifests,
    *,
    now,
    runtime_catalog: ModuleRuntimeCatalog | None = None,
) -> tuple[str, ...]:
    """Return enabled LIVE reasons from the normal per-frame module contract.

    LIVE owns only the power/transport lease.  Eligibility, conditions, output
    membership and the current view are supplied by ModuleRuntimeCatalog, so
    this function cannot become a second module-policy engine.

    """
    manifests = tuple(manifests or ())
    if runtime_catalog is None:
        custom_configs = load_module_configs(config)
        runtime_catalog = module_runtime_catalog_for_config(
            config, states, now=now, custom_manifests=manifests, custom_configs=custom_configs
        )

    entities = dict(config.get("entities", {}))
    modules_cfg = dict(config.get("modules", {}))
    result: list[str] = []

    for definition in builtin_modules():
        module_id = str(definition.id)
        if not bool(getattr(definition, "live_capable", False)):
            continue
        cfg = dict(modules_cfg.get(module_id, {}) or {})
        if bool(cfg.get("live_enabled", False)) and runtime_catalog.builtin_live_active(module_id, entities):
            result.append(module_id)

    for manifest in manifests:
        module_id = str(manifest.id)
        if not bool(getattr(manifest, "live_capable", False)):
            continue
        effective = runtime_catalog.custom_config(module_id)
        if bool(effective.get("live_enabled", False)) and runtime_catalog.custom_live_active(module_id):
            result.append(module_id)

    return tuple(dict.fromkeys(result))
