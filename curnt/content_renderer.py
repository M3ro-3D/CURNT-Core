from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Mapping

from PIL import Image

from curnt.models import EntityState, Notification, OverviewNotification
from curnt.module_sdk.renderer import render_declarative_module, custom_module_is_eligible, resolve_module_notification, module_notification_updated_at
from curnt.modules.public_transport.models import DepartureItem
from curnt.modules.public_transport.service import build_transport_items
from curnt.services.data import printer_data
from curnt.modules.public_transport.render import draw_transport_items, draw_curnt_transport
from curnt.modules.wifi_qr import load_wifi_qr_config, is_ready as wifi_qr_ready
from curnt.presentation_runtime import module_manager_for_config
from curnt.module_runtime import ModuleRuntimeCatalog
from curnt.modules.registry import module_definition
from curnt.modules.manager import module_priority_map, DEFAULT_MODULE_ORDER
from curnt.modules.layout import overview_slots, curnt_module_order
from curnt.view_containers import ViewContainerManager
from curnt.render.canvas import Canvas, CONTENT_BOTTOM
from curnt.render.fonts import Fonts, fonts_from_config
from curnt.render.context import RenderContext, FramePayloadCache
from curnt.evaluation_context import EvaluationContext
from curnt.screens import day, evening, morning, night, notification, spotify, wifi_qr, curnt_mode
from curnt.screens.overview_notification import draw_overview_notification, draw_curnt_notification_overlay


from curnt.time_windows import DEFAULT_NIGHT_END
@dataclass(frozen=True)
class RenderServices:
    spotify_cover: Callable[[EntityState], Image.Image | None] | None = None
    spotify_release_year: Callable[[EntityState], str] | None = None
    football_logo_loader: Callable[[str], Image.Image | None] | None = None
    custom_manifests: Mapping[str, Any] | None = None
    custom_configs: Mapping[str, Mapping[str, object]] | None = None
    # Runtime-only render inputs. These never belong in persisted config or in
    # the HA entity-id mapping. Local, remote and preview therefore share the
    # same renderer contract without smuggling adapter state through config.
    active_override: str = ""
    weather_hourly_forecast: tuple[Mapping[str, Any], ...] = ()
    evaluation_context: EvaluationContext | None = None
    # Node-owned last-known battery estimate for remote battery displays.
    # None means no trustworthy percentage is available; renderers never derive
    # a percentage from voltage themselves.
    battery_percent: float | None = None



def fonts_for_config(data: dict[str, Any]) -> Fonts:
    return fonts_from_config(data)


def _overview_has_content(
    module_id: str,
    states: Mapping[str, EntityState],
    entities: Mapping[str, Any],
    *,
    view: str,
    now: datetime,
    runtime_catalog: ModuleRuntimeCatalog | None = None,
    render_context: RenderContext | None = None,
) -> bool:
    """Whether an eligible built-in contributes real Overview payload.

    The decision belongs to the module definition. Core rendering intentionally
    has no printer/football/Spotify/etc. switch here anymore. Modules without a
    relevance capability retain the historical default of ``True``.
    """
    if runtime_catalog is not None:
        return runtime_catalog.builtin_overview_has_content(module_id, entities, render_context=render_context)
    definition = module_definition(module_id)
    resolver = getattr(definition, "overview_has_content", None) if definition is not None else None
    if not callable(resolver):
        return True
    return bool(resolver(states, entities, view=view, now=now, render_context=render_context))


def _render_context_for_display(
    data: dict[str, Any],
    states: Mapping[str, EntityState],
    *,
    view: str,
    now: datetime,
    force_module: str | None = None,
    custom_manifests=(),
    custom_configs: Mapping[str, Mapping[str, object]] | None = None,
    services: RenderServices | None = None,
) -> tuple[RenderContext, Any]:
    """Build the one structured rendering context for this logical frame.

    HA entity IDs and runtime/presentation metadata deliberately stay separate.
    Configuration slices are read once, then reused for ranking and rendering.
    This replaces the historical ``_module_*``/``_timezone`` pseudo-entity
    adapter that made screens depend on hidden dictionary keys.
    """
    services = services or RenderServices()
    if services.evaluation_context is None:
        evaluation = EvaluationContext.for_frame(
            data, states, now=now,
            custom_manifests=tuple(custom_manifests or ()),
            custom_configs=custom_configs or {},
        )
        services = replace(services, evaluation_context=evaluation)
        data = evaluation.data
        states = evaluation.states
        now = evaluation.now
    raw_entities = dict(data.get("entities", {}))
    entities = {str(k): str(v) for k, v in raw_entities.items() if str(v).strip()}

    local_cfg = dict(data.get("local", {}))
    ventilation_cfg = dict(data.get("ventilation", {}))
    transport_cfg = dict(data.get("public_transport", {}))
    football_cfg = dict(data.get("football", {}))
    spotify_cfg = dict(data.get("spotify", {}))
    curnt_cfg = dict(data.get("curnt_mode", {}))
    printer_cfg = dict(data.get("printer", {}))
    day_view_cfg = dict(dict(data.get("views", {})).get("day", {}))
    input_cfg = dict(data.get("input", {}))

    timezone_name = str(local_cfg.get("timezone", "Europe/Berlin"))
    language = str(local_cfg.get("language", "de"))
    evaluation = services.evaluation_context
    runtime_catalog = evaluation.modules
    manager = runtime_catalog.manager
    design = runtime_catalog.design
    if design not in {"overview", "curnt"}:
        design = "overview"

    content_ids = ("weather", "public_transport", "football", "printer", "spotify", "meshcoretastic")
    eligibility: dict[str, bool] = {}
    for module_id in content_ids:
        output_channel = "curnt" if design == "curnt" else "overview"
        active = runtime_catalog.builtin_visual_eligible(module_id)
        if force_module:
            active = module_id == force_module
        eligibility[module_id] = bool(active)

    warning_enabled = (
        manager.is_active("warnings", now)
        and manager.conditions_match("warnings", states)
        and manager.output_enabled("warnings", "notification")
        and (design == "curnt" or manager.visible_in("warnings", view))
    )
    if force_module:
        warning_enabled = force_module == "warnings"

    eligibility["warnings"] = bool(warning_enabled)
    eligibility["ventilation"] = bool(eligibility.get("weather")) and bool(ventilation_cfg.get("enabled", True))

    material_values = printer_cfg.get("material_entities", [])
    material_entities = tuple(str(v) for v in material_values if str(v).strip()) if isinstance(material_values, list) else ()
    hardware_inputs = input_cfg.get("hardware_inputs")
    if not isinstance(hardware_inputs, list):
        hardware_inputs = input_cfg.get("touch_sensors", [])
    touch_sides = tuple(
        str(item.get("id", "")).lower().replace("_touch", "")
        for item in hardware_inputs
        if isinstance(item, dict) and bool(item.get("enabled", True))
    )

    context = RenderContext(
        entities=entities,
        timezone=timezone_name,
        language=language,
        design=design,
        module_enabled=eligibility,
        overview_selected_ids=tuple(mid for mid, active in eligibility.items() if active and mid in content_ids),
        overview_warning_visible=False,
        day_show_time=bool(day_view_cfg.get("show_time", day_view_cfg.get("show_datetime", True))),
        ventilation_config=ventilation_cfg,
        public_transport_config=transport_cfg,
        football_config=football_cfg,
        spotify_config=spotify_cfg,
        curnt_mode_config=curnt_cfg,
        printer_provider=str(printer_cfg.get("provider", "prusalink")),
        printer_display_name=str(printer_cfg.get("display_name", "3D-Drucker")),
        printer_material_entities=material_entities,
        weather_hourly_forecast=tuple(services.weather_hourly_forecast or ()),
        active_override=str(services.active_override or ""),
        runtime_data=data,
        meshcore_overview_lines=tuple(
            getattr(module_definition("meshcoretastic"), "overview_lines")(data, now)
            if callable(getattr(module_definition("meshcoretastic"), "overview_lines", None)) else ()
        ),
        meshcore_overview_entries=tuple(
            getattr(module_definition("meshcoretastic"), "overview_entries")(data, now)
            if callable(getattr(module_definition("meshcoretastic"), "overview_entries", None)) else ()
        ),
        touch_sides=touch_sides,
        payloads=(evaluation.payloads if evaluation is not None else FramePayloadCache()),
    )

    custom_configs = custom_configs or {}
    custom_eligibility: dict[str, bool] = {}
    for manifest in tuple(custom_manifests or ()):
        if manifest.api_version < 2:
            continue
        eligible = runtime_catalog.custom_visual_eligible(manifest.id)
        custom_eligibility[manifest.id] = bool(eligible)

    if design != "curnt" and not force_module and view in {"morning", "day", "evening"}:
        container = ViewContainerManager.from_config(data).get(view)
        renderable = {
            mid: bool(context.enabled(mid, False)) and _overview_has_content(
                mid, states, entities, view=view, now=now, runtime_catalog=runtime_catalog, render_context=context,
            )
            for mid in content_ids
        }
        all_priority_ids = list(DEFAULT_MODULE_ORDER) + list(custom_eligibility)
        candidates = {mid for mid, has_content in renderable.items() if has_content}
        candidates.update(mid for mid, active in custom_eligibility.items() if active)
        ranked: list[str] = []
        capacity = max(0, int(container.max_visible_modules))
        for slot in overview_slots(data, all_priority_ids):
            if len(ranked) >= capacity:
                break
            winner = next((mid for mid in slot if mid in candidates), None)
            if winner is not None:
                ranked.append(winner)
        allowed = set(ranked)
        ranked_eligibility = dict(eligibility)
        for mid in content_ids:
            ranked_eligibility[mid] = bool(renderable.get(mid)) and mid in allowed
        ranked_eligibility["ventilation"] = bool(ranked_eligibility.get("weather")) and bool(ventilation_cfg.get("enabled", True))
        context = replace(
            context,
            module_enabled=ranked_eligibility,
            overview_selected_ids=tuple(ranked),
            overview_custom_ids=tuple(mid for mid in ranked[:capacity] if mid in custom_eligibility),
        )

    return context, manager


def _resolve_builtin_module_notification(module_id: str, data: dict[str, Any], states: Mapping[str, EntityState],
                                         entities: Mapping[str, Any], manager, now: datetime, *, design: str, view: str,
                                         runtime_catalog: ModuleRuntimeCatalog | None = None) -> OverviewNotification | None:
    definition = module_definition(module_id)
    resolver = getattr(definition, "notification", None) if definition is not None else None
    if not callable(resolver):
        return None
    if runtime_catalog is not None:
        if not runtime_catalog.builtin_notification_eligible(module_id):
            return None
    else:
        if not manager.output_enabled(module_id, "notification"):
            return None
        if not manager.is_active(module_id, now) or not manager.conditions_match(module_id, states):
            return None
    # Der Notification-Ausgabekanal ist unabhängig vom visuellen Overview-/
    # CURNT-Kanal. Eine aktive Notification darf daher nicht zusätzlich an
    # visible_in() des Inhaltsmoduls gekoppelt werden. Genau diese Kopplung
    # unterdrückte u.a. warnings, seit warnings keinen visuellen Overview-
    # Kanal mehr besitzt.
    notice = resolver(states, entities, now, data=data, design=design, view=view)
    return notice if isinstance(notice, OverviewNotification) else None


def _builtin_notification_updated_at(
    module_id: str,
    states: Mapping[str, EntityState],
    entities: Mapping[str, Any],
    now: datetime,
    *,
    runtime_catalog: ModuleRuntimeCatalog | None = None,
):
    if runtime_catalog is not None:
        return runtime_catalog.builtin_notification_updated_at(module_id, entities)
    definition = module_definition(module_id)
    resolver = getattr(definition, "notification_updated_at", None) if definition is not None else None
    return resolver(states, entities, now) if callable(resolver) else None


def _newest_notification(candidates: list[tuple[datetime | None, int, OverviewNotification]]) -> OverviewNotification | None:
    if not candidates:
        return None
    # A real source timestamp wins. If a module cannot provide one, preserve the
    # established module order as a deterministic fallback rather than inventing
    # a fake "now" timestamp.
    stamped = [item for item in candidates if item[0] is not None]
    if stamped:
        return max(stamped, key=lambda item: (item[0], -item[1]))[2]
    return min(candidates, key=lambda item: item[1])[2]


def _shared_module_notification_for_curnt(
    data: dict[str, Any],
    states: Mapping[str, EntityState],
    services: RenderServices,
    entities: Mapping[str, Any], manager, now: datetime,
    *,
    view: str,
) -> OverviewNotification | None:
    """Return the newest simultaneously active compact notification.

    Module order is no longer the selection rule. It is retained only as a
    deterministic fallback when a notification source exposes no HA timestamp.
    """
    manifests = services.custom_manifests or {}
    configs = services.custom_configs or {}
    builtin_ids = [mid for mid in (*DEFAULT_MODULE_ORDER, "warnings") if getattr(module_definition(mid), "supports_notification", False)]
    available = builtin_ids + [mid for mid, manifest in manifests.items() if getattr(manifest, "notification", None) is not None]
    if not available:
        return None
    order = (["warnings"] if "warnings" in available else []) + curnt_module_order(data, available)
    timezone_name = str(dict(data.get("local", {})).get("timezone", "Europe/Berlin"))
    language = str(dict(data.get("local", {})).get("language", "de"))
    candidates: list[tuple[datetime | None, int, OverviewNotification]] = []
    for index, module_id in enumerate(order):
        if module_id in builtin_ids:
            notice = _resolve_builtin_module_notification(module_id, data, states, entities, manager, now, design="curnt", view=view, runtime_catalog=services.evaluation_context.modules)
            if notice is not None:
                candidates.append((_builtin_notification_updated_at(
                    module_id, states, entities, now, runtime_catalog=services.evaluation_context.modules
                ), index, notice))
            continue
        manifest = manifests.get(module_id)
        if manifest is None or getattr(manifest, "notification", None) is None:
            continue
        cfg = services.evaluation_context.modules.custom_config(module_id)
        if not services.evaluation_context.modules.custom_notification_eligible(module_id):
            continue
        notice = resolve_module_notification(manifest, cfg, states, timezone_name=timezone_name, language=language)
        if notice is not None:
            candidates.append((module_notification_updated_at(manifest, cfg, states, timezone_name=timezone_name), index, notice))
    return _newest_notification(candidates)


def _shared_module_notification_for_overview(
    data: dict[str, Any], states: Mapping[str, EntityState], services: RenderServices,
    entities: Mapping[str, Any], manager, now: datetime, *, view: str
) -> OverviewNotification | None:
    """Return the newest simultaneously active compact notification.

    The notification channel remains independent from visual Overview slots.
    """
    manifests = services.custom_manifests or {}
    configs = services.custom_configs or {}
    builtin_ids = [mid for mid in (*DEFAULT_MODULE_ORDER, "warnings") if getattr(module_definition(mid), "supports_notification", False)]
    available = builtin_ids + [mid for mid, manifest in manifests.items() if getattr(manifest, "notification", None) is not None]
    if not available:
        return None
    from curnt.modules.layout import flatten_overview_slots
    order = (["warnings"] if "warnings" in available else []) + flatten_overview_slots(data, available)
    timezone_name = str(dict(data.get("local", {})).get("timezone", "Europe/Berlin"))
    language = str(dict(data.get("local", {})).get("language", "de"))
    candidates: list[tuple[datetime | None, int, OverviewNotification]] = []
    for index, module_id in enumerate(order):
        if module_id in builtin_ids:
            notice = _resolve_builtin_module_notification(module_id, data, states, entities, manager, now, design="overview", view=view, runtime_catalog=services.evaluation_context.modules)
            if notice is not None:
                candidates.append((_builtin_notification_updated_at(
                    module_id, states, entities, now, runtime_catalog=services.evaluation_context.modules
                ), index, notice))
            continue
        manifest = manifests.get(module_id)
        if manifest is None or getattr(manifest, "notification", None) is None:
            continue
        cfg = services.evaluation_context.modules.custom_config(module_id)
        if not services.evaluation_context.modules.custom_notification_eligible(module_id):
            continue
        notice = resolve_module_notification(manifest, cfg, states, timezone_name=timezone_name, language=language)
        if notice is not None:
            candidates.append((module_notification_updated_at(manifest, cfg, states, timezone_name=timezone_name), index, notice))
    return _newest_notification(candidates)


def _draw_curnt_overlay_if_present(
    canvas: Canvas, notification: OverviewNotification | None
) -> None:
    if notification is not None:
        draw_curnt_notification_overlay(canvas, notification)


def _spotify_service_label(data: dict[str, Any]) -> str:
    return "Music Assistant" if str(dict(data.get("spotify", {})).get("provider", "spotify")) == "music_assistant" else "Spotify"


def _spotify_assets(entity: EntityState, services: RenderServices) -> tuple[Image.Image | None, str]:
    cover = services.spotify_cover(entity) if services.spotify_cover else None
    year = services.spotify_release_year(entity) if services.spotify_release_year else "na"
    return cover, year



def _overview_external_renderer(
    canvas: Canvas, data: dict[str, Any], states: Mapping[str, EntityState],
    context: RenderContext, services: RenderServices, now: datetime,
):
    """Return a callback for modules not natively drawn by a report renderer."""
    entities = context.entities
    def draw(module_id: str) -> None:
        if module_id == "spotify":
            entity = states.get(str(entities.get("spotify_entity", "")))
            if entity is None or str(entity.state).strip().lower() != "playing":
                return
            attrs = entity.attributes or {}
            canvas.section("Musik", compact=True)
            canvas.text(str(attrs.get("media_title", "")).strip() or "–", size=20, bold=True, spacing=4, max_lines=1)
            canvas.text(str(attrs.get("media_artist", "")).strip() or "–", size=18, bold=False, spacing=5, max_lines=1)
            return
        if module_id == "printer":
            info = context.payloads.printer(states, entities, context.timezone, context.printer_provider, context.printer_material_entities)
            if not info:
                return
            canvas.section(context.printer_display_name, compact=True)
            canvas.text(f"{info['material']} · {int(info['progress'])}%", size=19, bold=True, spacing=5, max_lines=1)
            if info.get("finish"):
                canvas.text(f"Fertig ca. {info['finish']:%H:%M}", size=18, spacing=4, max_lines=1)
            return
        if module_id == "public_transport":
            items = context.payloads.transport(states, entities, max_minutes=30, max_items=6, config=context.public_transport_config)
            if not any(isinstance(item, DepartureItem) for item in items):
                return
            draw_transport_items(canvas, items, size=18)
            return
        manifest = (services.custom_manifests or {}).get(module_id)
        if manifest is None:
            return

        # CURNT owns the outer boundaries between Overview modules. API-2
        # modules therefore get the same separator as built-in modules when
        # another selected module precedes them. The date/time header remains
        # one uninterrupted block; this separator is only a module boundary.
        selected_ids = list(context.overview_selected_ids)
        try:
            module_position = selected_ids.index(module_id)
        except ValueError:
            module_position = 0
        if module_position > 0:
            canvas.y += 12
            if canvas.y + 18 <= CONTENT_BOTTOM:
                canvas.rule()
                canvas.y += 14

        cfg = dict((services.custom_configs or {}).get(module_id, {}))
        timezone_name = context.timezone
        language = context.language
        render_declarative_module(canvas, manifest, cfg, states, "overview", timezone_name=timezone_name, language=language)
    return draw

def _render_overview_extras(
    canvas: Canvas, data: dict[str, Any], states: Mapping[str, EntityState],
    context: RenderContext, services: RenderServices, now: datetime,
) -> None:
    """Render selected non-legacy Overview slots after the built-in view content."""
    entities = context.entities
    spotify_rendered = False
    if context.enabled("spotify", False):
        entity = states.get(str(entities.get("spotify_entity", "")))
        if entity is not None and str(entity.state).strip().lower() == "playing":
            attrs = entity.attributes or {}
            title = str(attrs.get("media_title", "")).strip() or "–"
            artist = str(attrs.get("media_artist", "")).strip() or "–"
            canvas.section("Musik", compact=True)
            canvas.text(title, size=20, bold=True, spacing=4, max_lines=1)
            canvas.text(artist, size=18, bold=False, spacing=5, max_lines=1)
            spotify_rendered = True

    manifests = services.custom_manifests or {}
    configs = services.custom_configs or {}
    selected_ids = list(context.overview_selected_ids)
    # Outer module boundaries belong to CURNT, not to an individual built-in
    # or community module. Built-ins already enter through Canvas.section()/
    # centered_section(); custom/API-2 modules need the same single boundary
    # before their own layout starts. Never draw one before the first module.
    previous_module_rendered = any(
        mid in {"warnings", "weather", "football", "printer", "public_transport"}
        for mid in selected_ids
    )
    previous_module_rendered = previous_module_rendered or spotify_rendered
    for module_id in context.overview_custom_ids:
        manifest = manifests.get(module_id)
        if manifest is None:
            continue
        if previous_module_rendered:
            canvas.y += 12
            if canvas.y + 18 <= CONTENT_BOTTOM:
                canvas.rule()
                canvas.y += 14
        cfg = dict(configs.get(module_id, {}))
        render_declarative_module(canvas, manifest, cfg, states, "overview", timezone_name=context.timezone, language=context.language)
        previous_module_rendered = True


def render_content(
    canvas: Canvas,
    data: dict[str, Any],
    states: Mapping[str, EntityState],
    *,
    kind: str,
    view: str,
    now: datetime,
    force_module: str | None = None,
    current_notification: Notification | None = None,
    system_notification: Notification | None = None,
    services: RenderServices | None = None,
) -> None:
    """Single fachlicher content renderer for local, remote, preview and tests.

    This function decides only what pixels belong on the logical CURNT canvas.
    It never writes hardware, talks to a node, persists config or changes
    scheduler state. Output adapters are deliberately outside this module.
    """
    services = services or RenderServices()
    evaluation = services.evaluation_context
    if evaluation is None:
        evaluation = EvaluationContext.for_frame(
            data, states, now=now,
            custom_manifests=tuple((services.custom_manifests or {}).values()),
            custom_configs=services.custom_configs or {},
        )
        services = replace(services, evaluation_context=evaluation)
    else:
        # The EvaluationContext is the frame truth. Adapters may pass their
        # original references too, but presentation and rendering consume the
        # exact same normalized config/state/timestamp owned by this lifetime.
        services = replace(services, evaluation_context=evaluation)
    data = evaluation.data
    states = evaluation.states
    now = evaluation.now
    context, manager = _render_context_for_display(
        data, states, view=view, now=now, force_module=force_module,
        custom_manifests=tuple((services.custom_manifests or {}).values()),
        custom_configs=services.custom_configs or {},
        services=services,
    )
    design = context.design
    entities = context.entities
    curnt_cfg = dict(context.curnt_mode_config)
    curnt_overlay_notification = (
        _shared_module_notification_for_curnt(data, states, services, entities, manager, now, view=view)
        if design == "curnt"
        else None
    )
    # Resolve the one shared Overview notification before the report renderer
    # runs. Built-ins and API-2/community modules, including NINA, use this same
    # path so preview and physical outputs cannot depend on adapter-local state.
    overview_notification = (
        _shared_module_notification_for_overview(data, states, services, entities, manager, now, view=view)
        if design == "overview"
        else None
    )
    context = context.with_notification(overview_notification)

    if kind == "system":
        if system_notification is None:
            raise ValueError("system renderer requires system_notification")
        notification.render(canvas, system_notification, now)
        return

    if kind == "notification":
        if current_notification is None:
            raise ValueError("notification renderer requires current_notification")
        if design == "curnt" and current_notification.key.startswith("printer-"):
            curnt_mode.render_printer_finished(canvas)
        elif design == "curnt" and current_notification.module_id == "meshcoretastic" and current_notification.key.startswith("meshcore-curnt:"):
            mesh_cfg = dict(dict(data.get("modules", {})).get("meshcoretastic", {}))
            screen = str(mesh_cfg.get("curnt_default_screen", "art")).strip().lower()
            if screen in {"channel", "mixed"} and str(current_notification.title).startswith("#"):
                from pathlib import Path as _Path
                from curnt.modules.meshcoretastic.store import MeshMessageStore as _MeshMessageStore
                private=data.get("_private_dir"); all_messages=[]
                if private:
                    definition=module_definition("meshcoretastic")
                    all_messages=[m for m in _MeshMessageStore(_Path(str(private))).load() if definition._matching(m,mesh_cfg) and m.type=="channel"]
                event_id=str(current_notification.key).split(":",1)[1] if ":" in str(current_notification.key) else ""
                event=next((m for m in all_messages if str(m.message_id)==event_id),None)
                if screen=="channel" and event is not None:
                    pool=[m for m in all_messages if str(m.channel_id)==str(event.channel_id)]
                    heading="#"+str(event.channel_name or event.channel_id).lstrip("#")
                else:
                    pool=all_messages; heading="Channels"
                curnt_mode.render_meshcore_channel_history(canvas,pool,heading=heading,max_messages=6)
            else:
                curnt_mode.render_meshcore_message(
                    canvas, current_notification.title, current_notification.body, current_notification.created,
                    touch_sides=context.touch_sides,
                    acknowledge=(bool(mesh_cfg.get("message_ack_enabled", False))),
                )
        else:
            notification.render(canvas, current_notification, now)
        return

    if kind == "wifi_qr" or force_module == "wifi_qr":
        wifi = load_wifi_qr_config(data)
        if wifi_qr_ready(wifi):
            wifi_qr.render(canvas, wifi, now)
        else:
            canvas.centered_text("WLAN-ZUGANG", size=28, bold=True, spacing=10, max_lines=1)
            canvas.centered_text("Nicht konfiguriert", size=30, bold=False, spacing=10, max_lines=2)
        return

    preview_module = force_module
    if kind.startswith("module_preview:"):
        preview_module = kind.split(":", 1)[1]
    if preview_module:
        kind = preview_module
        # Preview has one product-wide empty-state contract. A forced module
        # with no current payload must never render an accidental blank screen
        # or a module-specific pseudo state.
        if module_definition(preview_module) is not None and not (design == "curnt" and preview_module == "meshcoretastic") and not _overview_has_content(
            preview_module, states, entities, view=view, now=now, runtime_catalog=services.evaluation_context.modules, render_context=context
        ):
            canvas.centered_text("Keine Daten", size=36, bold=True, spacing=10, max_lines=2)
            if design == "curnt":
                curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
                _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
            else:
                canvas.footer(now)
            return

    if kind == "spotify":
        entity = states.get(str(entities.get("spotify_entity", "")))
        if entity is not None:
            cover, year = _spotify_assets(entity, services)
            renderer = spotify.render_curnt if design == "curnt" else spotify.render
            renderer(canvas, entity, now, cover, year, _spotify_service_label(data))
            if design == "curnt":
                curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
                _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        elif preview_module:
            canvas.centered_text("MUSIK", size=24, bold=True, spacing=10, max_lines=1)
            canvas.centered_text("Keine Wiedergabedaten", size=34, bold=True, spacing=10, max_lines=2)
            if design == "curnt":
                curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
                _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        else:
            # Runtime selection should not choose Spotify without an entity, but
            # a safe ordinary view is preferable to a fabricated splash.
            day.render(canvas, states, entities, now, context)
        return

    if kind == "public_transport":
        items = context.payloads.transport(states, entities, max_minutes=60, max_items=(6 if design == "curnt" else 10), config=context.public_transport_config)
        if design == "curnt":
            draw_curnt_transport(canvas, items, now)
            curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
            _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        elif items:
            canvas.centered_text("Abfahrten", size=34, bold=True, spacing=18, max_lines=1)
            draw_transport_items(canvas, items, size=22, heading_spacing=8)
            canvas.footer(now)
        else:
            canvas.centered_text("Keine Abfahrten.", size=28, bold=False, spacing=8, max_lines=1)
            canvas.footer(now)
        return

    if kind.startswith("custom_module:"):
        module_id = kind.split(":", 1)[1]
        manifest = (services.custom_manifests or {}).get(module_id)
        if manifest is None:
            raise RuntimeError(f"Zusatzmodul nicht gefunden: {module_id}")
        cfg = dict((services.custom_configs or {}).get(module_id, {}))
        if preview_module and not custom_module_is_eligible(manifest, cfg, states, design=design, view=view):
            canvas.centered_text("Keine Daten", size=36, bold=True, spacing=10, max_lines=2)
            if design == "curnt":
                curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
                _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
            else:
                canvas.footer(now)
            return
        timezone_name = context.timezone
        language = context.language
        if design == "overview":
            module_notice = resolve_module_notification(
                manifest, cfg, states, timezone_name=timezone_name, language=language
            )
        else:
            module_notice = None
        if module_notice is not None:
            draw_overview_notification(canvas, module_notice)
        else:
            render_declarative_module(canvas, manifest, cfg, states, design, timezone_name=timezone_name, language=language)
        # The global "Aktualisiert HH:MM" footer belongs to Overview/report
        # presentation. CURNT Mode is a full single-focus screen for both
        # built-in and community modules and must not add product chrome below
        # the module layout.
        if design != "curnt":
            canvas.footer(now)
        else:
            _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        return

    if kind == "warnings" and preview_module:
        canvas.centered_text("WARNUNGEN", size=26, bold=True, spacing=10, max_lines=1)
        canvas.centered_text("Keine aktive Warnung", size=34, bold=True, spacing=10, max_lines=2)
        if design == "curnt":
            curnt_mode.draw_softkeys(canvas, curnt_cfg, touch_sides=context.touch_sides, active_override=context.active_override)
            _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        return

    if kind == "inactive_view":
        canvas.centered_text("Keine aktive Ansicht.", size=34, bold=True, spacing=10, max_lines=2)
        return

    if kind == "night":
        display = dict(data.get("display", {}))
        night.render(
            canvas,
            now,
            next_update=str(display.get("night_end", DEFAULT_NIGHT_END)),
            text=str(display.get("night_text", "Ich schlafe.")),
            design=design,
        )
        return

    if design == "curnt" and kind == "meshcoretastic":
        from pathlib import Path as _Path
        from curnt.modules.meshcoretastic.store import MeshMessageStore as _MeshMessageStore
        mesh_cfg = dict(dict(data.get("modules", {})).get("meshcoretastic", {}))
        private = data.get("_private_dir")
        messages = []
        if private:
            definition = module_definition("meshcoretastic")
            messages = [m for m in _MeshMessageStore(_Path(str(private))).load() if definition._matching(m, mesh_cfg)]
        default_screen = str(mesh_cfg.get("curnt_default_screen", "art" if str(mesh_cfg.get("curnt_display_style", "art")).lower() == "art" else "latest")).strip().lower()
        if default_screen in {"channel", "mixed"}:
            channel_messages=[m for m in messages if m.type=="channel"]
            if channel_messages:
                if default_screen=="channel":
                    newest=channel_messages[-1]
                    pool=[m for m in channel_messages if str(m.channel_id)==str(newest.channel_id)]
                    heading="#"+str(newest.channel_name or newest.channel_id).lstrip("#")
                else:
                    pool=channel_messages; heading="Channels"
                curnt_mode.render_meshcore_channel_history(canvas,pool,heading=heading,max_messages=6)
            else:
                canvas.centered_text("Keine Channel-Nachrichten", size=32, bold=True, spacing=10, max_lines=2)
        elif default_screen == "latest" and messages:
            msg = messages[-1]
            source = ("#" + str(msg.channel_name or msg.channel_id).lstrip("#")) if msg.type == "channel" else (msg.sender or "Direkt")
            curnt_mode.render_meshcore_message(canvas, source, str(msg.text or ""), msg.received_at or msg.timestamp, touch_sides=context.touch_sides, acknowledge=False)
        elif default_screen == "latest":
            canvas.centered_text("Keine Nachrichten", size=34, bold=True, spacing=10, max_lines=2)
        else:
            count=max(5, min(100, int(mesh_cfg.get("art_message_count", 25) or 25)))
            pool=messages[-count:]
            curnt_mode.render_meshcore_art(canvas, pool, seed_text="|".join(str(m.message_id) for m in pool))
        _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        return

    if design == "curnt":
        selected_builtin = kind if kind in {"printer", "football", "weather", "ventilation"} else None
        curnt_mode.render(
            canvas,
            states,
            entities,
            now,
            curnt_cfg,
            manager,
            force_module=preview_module or selected_builtin,
            football_logo_loader=services.football_logo_loader,
            render_context=context,
        )
        _draw_curnt_overlay_if_present(canvas, curnt_overlay_notification)
        return

    external_renderer = _overview_external_renderer(canvas, data, states, context, services, now)
    if kind == "morning":
        morning.render(canvas, states, entities, now, context, external_renderer=external_renderer)
    elif kind == "evening":
        evening.render(canvas, states, entities, now, context, external_renderer=external_renderer)
    else:
        day.render(canvas, states, entities, now, context, external_renderer=external_renderer)


def render_image(
    data: dict[str, Any],
    states: Mapping[str, EntityState],
    *,
    kind: str,
    view: str,
    now: datetime,
    force_module: str | None = None,
    current_notification: Notification | None = None,
    system_notification: Notification | None = None,
    services: RenderServices | None = None,
    fonts: Fonts | None = None,
) -> Image.Image:
    """Return the logical CURNT bitmap for every output adapter.

    Local E-Paper, remote nodes, browser preview and tests must call this
    function.  Hardware/transport decisions happen strictly afterwards.
    """
    canvas = Canvas(fonts or fonts_for_config(data))
    render_content(
        canvas, data, states, kind=kind, view=view, now=now,
        force_module=force_module,
        current_notification=current_notification,
        system_notification=system_notification, services=services,
    )
    # Remote battery chrome is deliberately presentation-only. The node owns
    # measurement and reports its original estimate; the Master only renders
    # the selected presentation value without triggering any extra wake.
    render_services = services or RenderServices()
    design = str(dict(data.get("display_design", {})).get("mode", "overview")).strip().lower()
    if design == "curnt" and render_services.battery_percent is not None:
        try:
            battery_percent = float(render_services.battery_percent)
        except (TypeError, ValueError):
            battery_percent = -1.0
        if 0.0 <= battery_percent <= 100.0:
            # Render the battery directly on the final 1-bit canvas, exactly like
            # the surrounding CURNT typography.  The former supersample ->
            # LANCZOS -> threshold path re-rasterised the tiny percentage glyphs
            # and made them visibly coarser than the rest of the physical screen.
            from PIL import ImageDraw
            label = f"{int(round(battery_percent))} %"
            badge_w, badge_h = 84, 30
            terminal_w, terminal_h = 5, 12
            body_w = badge_w - terminal_w - 2
            overlay = Image.new("1", (badge_w, badge_h), 1)
            od = ImageDraw.Draw(overlay)
            body_box = (0, 0, body_w - 1, badge_h - 1)
            od.rounded_rectangle(body_box, radius=4, outline=0, width=1)
            terminal_x = body_w + 1
            terminal_y = (badge_h - terminal_h) // 2
            od.rounded_rectangle(
                (terminal_x, terminal_y, badge_w - 1, badge_h - terminal_y - 1),
                radius=2, fill=0,
            )
            # Outline-only battery: the charge percentage is information,
            # not a progress bar. Keep the established geometry and position.
            font = canvas.fonts.semibold(15)
            tbox = od.textbbox((0, 0), label, font=font)
            tw, th = tbox[2] - tbox[0], tbox[3] - tbox[1]
            tx = (body_w - tw) // 2 - tbox[0]
            ty = (badge_h - th) // 2 - tbox[1]
            od.text((tx, ty), label, font=font, fill=0)
            x = (canvas.image.width - badge_w) // 2
            y = canvas.image.height - 10 - badge_h
            canvas.image.paste(overlay, (x, y))
    return canvas.image
