from __future__ import annotations

from typing import Any, Iterable, Mapping
from datetime import datetime

from curnt.models import EntityState
from curnt.refresh_policy import configured_trigger_fingerprint, intrinsic_event_refresh_fingerprint, semantic_fingerprint
from curnt.module_policy import curnt_screen_refresh_triggers, conditions_match, refresh_triggers
from curnt.module_runtime import builtin_visual_candidate, custom_visual_candidate
from curnt.state_transition import StateTransition


def event_changes_module(
    config: dict[str, Any],
    module_id: str,
    old: EntityState | None,
    new: EntityState,
    after: dict[str, EntityState],
    *,
    view: str,
    now: datetime | None = None,
    custom_manifests: Iterable[Any] = (),
    custom_manifest_map: Mapping[str, Any] | None = None,
    transition: StateTransition | None = None,
) -> bool:
    """Return whether an HA event semantically triggers one display/module.

    This is output-agnostic: the same result is used by local and remote CURNTs.
    It requests evaluation, never a physical E-Paper write. Final framebuffer
    equality and node hardware limits remain later output gates.
    """
    design = str(dict(config.get("display_design", {})).get("mode", "overview")).strip().lower()
    is_curnt_default = module_id in {"day", "morning", "evening"} and design == "curnt"

    # API-2 modules use the same candidate/event function as built-ins. The
    # dependency index has already established that this entity is declared by
    # the module, so this branch only preserves the module's existing
    # visibility/enabled semantics. No API-2 side trigger engine is needed.
    custom_by_id = custom_manifest_map if custom_manifest_map is not None else {str(item.id): item for item in custom_manifests or ()}
    custom_manifest = custom_by_id.get(str(module_id))
    if custom_manifest is not None:
        from curnt.module_sdk.config_store import effective_module_config
        custom_raw = dict(config.get("custom_modules", {})).get(str(module_id), {})
        effective = effective_module_config(custom_manifest, custom_raw if isinstance(custom_raw, dict) else {})
        return custom_visual_candidate(custom_manifest, effective, design=design, view=view)
    if not is_curnt_default:
        from curnt.presentation_runtime import module_manager_for_config
        manager = module_manager_for_config(config)
        if not builtin_visual_candidate(manager, module_id, now=now or datetime.now(), design=design, view=view):
            return False
    entities = dict(config.get("entities", {}))
    modules = dict(config.get("modules", {}))
    transition = transition or StateTransition.from_after(old, new, after)
    from curnt.services.music_display_state import display_project as project
    before = project(config,transition.before)
    after = project(config,transition.after)

    # Conditions are part of the generic module contract. A transition into or
    # out of eligibility is itself presentation-relevant; trigger changes while
    # the module is ineligible do not wake the display. Mandatory module-owned eligibility and optional user conditions are both
    # resolved by module_policy without module-specific core branches.
    before_eligible = conditions_match(config, module_id, before)
    after_eligible = conditions_match(config, module_id, after)
    if before_eligible != after_eligible:
        return True
    if after_eligible:
        # Intrinsic event refreshes are owned by the module definition. The
        # generic trigger engine only compares opaque fingerprints; it has no
        # Spotify/football/printer knowledge.
        before_intrinsic = intrinsic_event_refresh_fingerprint(module_id, before, entities)
        after_intrinsic = intrinsic_event_refresh_fingerprint(module_id, after, entities)
        if before_intrinsic != after_intrinsic and (before_intrinsic is not None or after_intrinsic is not None):
            return True

        # User-configured triggers remain generic additions on top of the
        # module-owned contract.
        triggers = refresh_triggers(config, module_id)
        if configured_trigger_fingerprint(module_id, triggers, before, entities) != configured_trigger_fingerprint(
            module_id, triggers, after, entities
        ):
            return True

    # The CURNT default screen uses the same configurable trigger engine. It is
    # not an implicit trigger inherited by whichever content module changed.
    if is_curnt_default:
        default_triggers = curnt_screen_refresh_triggers(config)
        # visible_content means the actual selected CURNT focus, not a hard-coded
        # list of printer/football/weather state fields. This keeps the default
        # screen generic as modules are added or removed.
        if "visible_content" in default_triggers and now is not None:
            from curnt.presentation_runtime import select_runtime_presentation
            custom_configs = dict(config.get("custom_modules", {})) if isinstance(config.get("custom_modules", {}), dict) else {}
            before_selection, _ = select_runtime_presentation(
                config, before, now=now, custom_manifests=tuple(custom_manifests or ()), custom_configs=custom_configs
            )
            after_selection, _ = select_runtime_presentation(
                config, after, now=now, custom_manifests=tuple(custom_manifests or ()), custom_configs=custom_configs
            )
            before_kind = before_selection.request.kind if before_selection else view
            after_kind = after_selection.request.kind if after_selection else view
            if before_kind != after_kind:
                return True
            default_module = str(dict(config.get("curnt_mode", {})).get("default_module", "weather")).strip() or "weather"
            custom_ids = set(custom_by_id)
            default_kind = f"custom_module:{default_module}" if default_module in custom_ids else default_module
            # The default module is the persistent base screen. Its visible
            # content therefore owns the CURNT default status-change trigger;
            # non-default focus modules retain their own trigger/cadence rules.
            if after_kind == default_kind:
                if after_kind.startswith("custom_module:"):
                    module_id = after_kind.split(":", 1)[1]
                    raw_custom = dict(config.get("custom_modules", {})).get(module_id, {})
                    custom_cfg = raw_custom if isinstance(raw_custom, dict) else {}
                    def references(value):
                        if isinstance(value, dict):
                            return any(references(item) for item in value.values())
                        if isinstance(value, (list, tuple)):
                            return any(references(item) for item in value)
                        return str(value).strip() == new.entity_id
                    if references(custom_cfg):
                        return True
                elif semantic_fingerprint(after_kind, before, entities, display_design="curnt") != semantic_fingerprint(
                    after_kind, after, entities, display_design="curnt"
                ):
                    return True
        extra_triggers = tuple(item for item in default_triggers if item != "visible_content")
        if extra_triggers and configured_trigger_fingerprint(
            module_id, extra_triggers, before, entities, display_design="curnt"
        ) != configured_trigger_fingerprint(module_id, extra_triggers, after, entities, display_design="curnt"):
            return True

    return False
