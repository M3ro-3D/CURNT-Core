from __future__ import annotations
from curnt.condition_engine import evaluate_conditions

from datetime import datetime
from zoneinfo import ZoneInfo

from curnt.models import EntityState, Notification
from curnt.modules.manager import ModuleManager, module_playlist, module_priority_map, DEFAULT_MODULE_ORDER
from curnt.modules.layout import curnt_module_order, flatten_overview_slots
from curnt.modules.base import ModuleCondition
from curnt.modules.presentation import PresentationController, PresentationRequest, PresentationSelection
from curnt.module_sdk.renderer import _resolve_nested_value, _compare_relevance_value
from curnt.module_outputs import custom_output_capabilities, output_enabled
from curnt.module_runtime import ModuleRuntimeCatalog
from curnt.modules.registry import builtin_modules
from curnt.screens import curnt_mode
from curnt.view_containers import ViewContainerManager, DEFAULT_MORNING_WINDOWS, DEFAULT_EVENING_WINDOWS
from curnt.time_windows import night_mode_active




def view_schedule_from_config(data: dict) -> dict[str, str]:
    containers = ViewContainerManager.from_config(data)
    morning_windows = list(containers.get("morning").time_windows) or list(DEFAULT_MORNING_WINDOWS)
    evening_windows = list(containers.get("evening").time_windows) or list(DEFAULT_EVENING_WINDOWS)
    weekday = next((item for item in morning_windows if any(day in item.get("days", []) for day in [0,1,2,3,4])), DEFAULT_MORNING_WINDOWS[0])
    weekend = next((item for item in morning_windows if any(day in item.get("days", []) for day in [5,6])), DEFAULT_MORNING_WINDOWS[1])
    evening_window = evening_windows[0]
    return {
        "weekday_morning_start": str(weekday.get("start", "00:00")),
        "weekday_morning_end": str(weekday.get("end", "00:00")),
        "weekend_morning_start": str(weekend.get("start", "00:00")),
        "weekend_morning_end": str(weekend.get("end", "00:00")),
        "evening_start": str(evening_window.get("start", "00:00")),
        "evening_end": str(evening_window.get("end", "00:00")),
    }


def module_manager_for_config(data: dict) -> ModuleManager:
    definitions = builtin_modules()
    from curnt.features import home_assistant_enabled, HA_MODULE_IDS, spotify_direct_enabled
    if not home_assistant_enabled(data):
        definitions = tuple(module for module in definitions if module.id not in HA_MODULE_IDS or (module.id == "spotify" and spotify_direct_enabled(data)) or (module.id == "printer" and dict(data.get("printer", {})).get("provider") == "prusalink_direct"))
    modules = {key: dict(value) if isinstance(value, dict) else {} for key, value in dict(data.get("modules", {})).items()}
    builtin_ids = tuple(module.id for module in definitions if module.id != "warnings")
    design = str(dict(data.get("display_design", {})).get("mode", "overview")).strip().lower()
    module_order = (
        curnt_module_order(data, builtin_ids)
        if design == "curnt"
        else flatten_overview_slots(data, builtin_ids)
    )
    return ModuleManager.build(
        definitions=definitions,
        modules_config=modules,
        module_order=module_order,
        context_config=data,
    )


def regular_view_for_manager(
    now: datetime,
    manager: ModuleManager,
    *,
    data: dict | None = None,
    night_active: bool = False,
    vacation_mode: bool = False,
) -> str:
    if night_active:
        return "night"
    if vacation_mode:
        return "day"
    return ViewContainerManager.from_config(data or {}).regular_view(now)


def regular_view(data: dict, now: datetime, manager: ModuleManager | None = None) -> str:
    manager = manager or module_manager_for_config(data)
    return regular_view_for_manager(
        now, manager, data=data, night_active=night_mode_active(data, now),
        vacation_mode=bool(dict(data.get("system", {})).get("vacation_mode", False)),
    )


def normalize_states(states_raw: list[dict] | dict[str, EntityState]) -> dict[str, EntityState]:
    if isinstance(states_raw, dict):
        return states_raw
    return {
        item.entity_id: item
        for item in (EntityState.from_ha(raw) for raw in states_raw)
        if item.entity_id
    }




def module_runtime_catalog_for_config(
    data: dict,
    states_raw: list[dict] | dict[str, EntityState],
    *,
    now: datetime | None = None,
    custom_manifests=(),
    custom_configs: dict[str, dict] | None = None,
) -> ModuleRuntimeCatalog:
    """Build the one per-frame module evaluation context for a display."""
    tz = ZoneInfo(str(dict(data.get("local", {})).get("timezone", "UTC")))
    now = now or datetime.now(tz)
    states = normalize_states(states_raw)
    # Module-owned runtime facts join the same condition engine as HA states.
    # MeshCoreTastic exposes "Neue Nachricht" without a second eligibility engine.
    try:
        from pathlib import Path
        from curnt.modules.meshcoretastic.module import MeshCoreTasticModule, SYNTHETIC_STATE_ID
        definition = MeshCoreTasticModule()
        recent = definition._recent(data, now)
        active = bool(recent)
        attrs = {"friendly_name": "MeshCoreTastic · Neue Nachricht"}
        if recent:
            stamp = recent[0].received_at or recent[0].timestamp
            attrs["latest_received_at"] = stamp.isoformat()
        states = dict(states)
        states[SYNTHETIC_STATE_ID] = EntityState(SYNTHETIC_STATE_ID, "on" if active else "off", attrs)
    except Exception:
        pass
    manager = module_manager_for_config(data)
    view = regular_view(data, now, manager)
    design = str(dict(data.get("display_design", {})).get("mode", "overview")).strip().lower()
    return ModuleRuntimeCatalog(
        data=data, states=states, now=now, view=view, design=design, manager=manager,
        custom_manifests=tuple(custom_manifests or ()), custom_configs=custom_configs or {},
    )

def presentation_requests_for_config(
    data: dict,
    states_raw: list[dict] | dict[str, EntityState],
    *,
    now: datetime | None = None,
    ha_available: bool = True,
    notification: Notification | None = None,
    override: str | None = None,
    custom_manifests=(),
    custom_configs: dict[str, dict] | None = None,
    runtime_catalog: ModuleRuntimeCatalog | None = None,
) -> tuple[list[PresentationRequest], str]:
    """Build all competing presentation offers for exactly one DisplayConfig.

    This is the single fachlicher presentation input path for local runtime,
    remote nodes, browser preview and tests.  It has no transport/hardware
    effects and owns no persistent state.  A caller may keep one
    ``PresentationController`` per display to preserve minimum visibility.
    """
    if runtime_catalog is None:
        runtime_catalog = module_runtime_catalog_for_config(
            data, states_raw, now=now, custom_manifests=custom_manifests, custom_configs=custom_configs
        )
    data = runtime_catalog.data
    states = runtime_catalog.states
    now = runtime_catalog.now
    manager = runtime_catalog.manager
    view = runtime_catalog.view
    design = runtime_catalog.design
    custom_manifests = runtime_catalog.custom_manifests
    custom_configs = runtime_catalog.custom_configs
    available_priority_ids = list(DEFAULT_MODULE_ORDER) + [manifest.id for manifest in custom_manifests]
    raw_module_order = (
        curnt_module_order(data, available_priority_ids)
        if design == "curnt"
        else flatten_overview_slots(data, available_priority_ids)
    )
    playlist_priorities = module_priority_map(raw_module_order, available_priority_ids)

    if not ha_available:
        return [PresentationRequest(
            key="home-assistant-offline", kind="system", priority=10_000,
            visibility_seconds=1, interrupts=True, interruptible=False,
            created=now,
        )], view

    requests: list[PresentationRequest] = []
    curnt_focus_candidates: list[tuple[int, str]] = []
    if notification is not None:
        module_id = notification.module_id
        if module_id is None:
            if notification.key.startswith("warning-"):
                module_id = "warnings"
            elif notification.key.startswith("printer-"):
                module_id = "printer"
        if module_id:
            # MeshCore's focused direct-message event belongs to the shared CURNT
            # output switch. A global master event must not leak onto another
            # display that only selected Overview or notifications.
            if notification.key.startswith("meshcore-curnt:") and not manager.output_enabled(module_id, "curnt"):
                module_id = None
        if module_id:
            # NINA always remains a shared notification layer instead of becoming
            # its own full-screen presentation: Overview draws it in the warning
            # header area, CURNT Mode draws the standard bottom overlay. The event
            # still forces an immediate render through show_notification().
            warning_enabled = module_id != "warnings" or manager.output_enabled("warnings", "notification")
            warning_overlay = module_id == "warnings"
            if warning_enabled and not warning_overlay:
                request = manager.presentation_request(
                    module_id,
                    key=notification.key,
                    kind="notification",
                    now=now,
                    created=notification.created,
                    expires=notification.expires,
                )
                if request is not None:
                    requests.append(request)

    entities = dict(data.get("entities", {}))
    from curnt.module_policy import auto_foreground_enabled
    # One foreground election for every built-in. Eligibility comes from the
    # shared runtime catalog; the module definition owns only technical/content
    # validity, while the user-visible auto_foreground flag owns displacement.
    for definition in builtin_modules():
        module_id = str(definition.id)
        if not auto_foreground_enabled(data, module_id):
            continue
        if not runtime_catalog.builtin_auto_foreground_active(module_id, entities):
            continue
        if design == "curnt":
            curnt_focus_candidates.append((playlist_priorities.get(module_id, 1), module_id))

    custom_configs = custom_configs or {}
    for manifest in custom_manifests or ():
        cfg = runtime_catalog.custom_config(manifest.id)
        if not bool(cfg.get("enabled", False)):
            continue
        custom_kind = f"custom_module:{manifest.id}"
        custom_priority = playlist_priorities.get(manifest.id, 1)
        if not runtime_catalog.custom_visual_eligible(manifest.id):
            continue
        if design == "curnt":
            # rc16: normal Conditions/Relevance decide eligibility; this single
            # user-visible presentation flag decides whether an eligible custom
            # module may displace the configured CURNT baseline.
            if bool(cfg.get("auto_foreground", False)):
                curnt_focus_candidates.append((custom_priority, custom_kind))
        elif manifest.api_version < 2:
            # API-1 modules keep their established standalone Overview contract.
            # API-2 modules own layouts.overview and participate in the shared
            # Overview container instead of creating a parallel fullscreen request.
            requests.append(PresentationRequest(
                key=f"custom-{manifest.id}", kind=custom_kind, priority=custom_priority,
                visibility_seconds=int(manifest.default_visibility_seconds),
                interruptible=True, created=now,
            ))

    if design == "curnt":
        default_module = str(dict(data.get("curnt_mode", {})).get("default_module", "weather")).strip() or "weather"
        if default_module not in available_priority_ids:
            default_module = "weather"
        candidate_kinds = {kind for _, kind in curnt_focus_candidates}
        default_kind = default_module if default_module in {"printer", "football", "spotify", "meshcoretastic", "public_transport", "weather"} else f"custom_module:{default_module}"
        if default_kind not in candidate_kinds:
            # The configured default is the persistent baseline and therefore
            # does not need to be "relevant". It must only still be enabled.
            # Its priority is always the lowest playlist priority, so every
            # relevant normal module can overtake it.
            if default_module in {"printer", "football", "spotify", "meshcoretastic", "public_transport", "weather"}:
                if default_module == "meshcoretastic":
                    cfg = dict(dict(data.get("modules", {})).get("meshcoretastic", {}))
                    definition = next((item for item in builtin_modules() if item.id == "meshcoretastic"), None)
                    if bool(cfg.get("enabled", False)) and definition is not None and output_enabled(cfg, {"overview": True, "curnt": True, "notification": True}, "curnt"):
                        curnt_focus_candidates.append((playlist_priorities.get(default_module, 1), default_module))
                elif runtime_catalog.builtin_visual_eligible(default_module):
                    curnt_focus_candidates.append((playlist_priorities.get(default_module, 1), default_module))
            else:
                manifest = next((item for item in custom_manifests if item.id == default_module), None)
                cfg = dict(custom_configs.get(default_module, {})) if manifest is not None else {}
                if manifest is not None and bool(cfg.get("enabled", False)) and output_enabled(cfg, custom_output_capabilities(manifest), "curnt"):
                    raw_conditions = cfg.get("conditions", [])
                    if evaluate_conditions(
                        raw_conditions if isinstance(raw_conditions, (list, tuple)) else (), states,
                        logic=str(cfg.get("condition_logic", "and")),
                    ).matched:
                        curnt_focus_candidates.append((playlist_priorities.get(default_module, 1), f"custom_module:{default_module}"))

    if override:
        requests.append(PresentationRequest(
            key=f"override-{override}", kind=str(override), priority=5_000,
            visibility_seconds=1, interrupts=True, interruptible=False,
            created=now,
        ))
    elif view == "night":
        requests.append(PresentationRequest(
            key="night", kind="night", priority=20,
            visibility_seconds=30, interruptible=True,
        ))
    else:
        containers = ViewContainerManager.from_config(data)
        container_id = "curnt" if design == "curnt" else view
        container = containers.get(container_id)
        container_kind = view if container.active(now) else "inactive_view"
        if design == "curnt" and container.active(now):
            if curnt_focus_candidates:
                container_kind = max(curnt_focus_candidates, key=lambda item: item[0])[1]
        requests.append(PresentationRequest(
            key=f"view-{container_id}",
            kind=container_kind,
            priority=container.priority,
            visibility_seconds=30,
            interruptible=True,
        ))
    return requests, view


def select_runtime_presentation(
    data: dict,
    states_raw: list[dict] | dict[str, EntityState],
    *,
    now: datetime | None = None,
    controller: PresentationController | None = None,
    ha_available: bool = True,
    notification: Notification | None = None,
    override: str | None = None,
    custom_manifests=(),
    custom_configs: dict[str, dict] | None = None,
    runtime_catalog: ModuleRuntimeCatalog | None = None,
) -> tuple[PresentationSelection | None, str]:
    # presentation_requests_for_config() is the single migration/normalization
    # boundary. Do not deep-copy/migrate the complete DisplayConfig a second
    # time in this thin selection wrapper.
    tz = ZoneInfo(str(dict(data.get("local", {})).get("timezone", "UTC")))
    now = now or datetime.now(tz)
    requests, view = presentation_requests_for_config(
        data, states_raw, now=now, ha_available=ha_available,
        notification=notification, override=override,
        custom_manifests=custom_manifests, custom_configs=custom_configs,
        runtime_catalog=runtime_catalog,
    )
    selection = (controller or PresentationController()).select(requests, now)
    return selection, view


def select_runtime_kind(data: dict, states_raw: list[dict] | dict[str, EntityState], *, now: datetime | None = None) -> tuple[str, str]:
    """Pure helper backed by the common presentation path."""
    selection, view = select_runtime_presentation(data, states_raw, now=now)
    return (selection.request.kind if selection else view), view
