from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from curnt.models import EntityState
from curnt.module_sdk.config_store import effective_module_config
from curnt.module_sdk.renderer import (
    custom_module_is_eligible,
    custom_module_notification_is_eligible,
    _resolve_raw,
    _compare_relevance_value,
    custom_module_visibility,
)


def builtin_visual_candidate(manager: Any, module_id: str, *, now: datetime, design: str, view: str) -> bool:
    """Static visual/event gate shared by frame and transition evaluation.

    Conditions are deliberately excluded: transition evaluation must be able to
    observe a change from false to true (and back). Output capability is also
    excluded because HA event routing is output-agnostic and may feed a
    notification even when the visual channel is disabled.
    """
    return bool(
        manager.is_active(str(module_id), now)
        and (str(design) == "curnt" or manager.visible_in(str(module_id), str(view)))
    )


def custom_visual_candidate(manifest: Any, effective: Mapping[str, object], *, design: str, view: str) -> bool:
    """Static API-module gate shared by frame and transition evaluation.

    Relevance/conditions remain dynamic and are intentionally not checked here
    so an HA transition can request reevaluation when eligibility changes.
    """
    if manifest is None or not bool(effective.get("enabled", False)):
        return False
    if int(getattr(manifest, "api_version", 1) or 1) >= 2 and str(design) != "curnt":
        if str(view) not in set(custom_module_visibility(manifest, effective)):
            return False
    return True


@dataclass
class ModuleRuntimeCatalog:
    """Per-frame module evaluation cache shared by presentation and rendering.

    The catalog is deliberately ephemeral: it is built from one DisplayConfig,
    one HA state snapshot and one timestamp, then reused for every decision that
    belongs to that frame. It never delays an HA event and never owns scheduler
    or hardware state.

    Built-in and API-2 modules keep their existing eligibility implementations;
    this object only prevents the same work from being repeated by presentation,
    renderer and optional enrichment paths during one frame.
    """

    data: dict[str, Any]
    states: Mapping[str, EntityState]
    now: datetime
    view: str
    design: str
    manager: Any
    custom_manifests: tuple[Any, ...] = ()
    custom_configs: Mapping[str, Mapping[str, object]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.manifests_by_id = {str(item.id): item for item in self.custom_manifests}
        self._effective_custom: dict[str, dict[str, Any]] = {}
        self._builtin_visual: dict[str, bool] = {}
        self._builtin_notification: dict[str, bool] = {}
        self._builtin_overview_content: dict[str, bool] = {}
        self._builtin_notification_updated: dict[str, datetime | None] = {}
        self._custom_visual: dict[str, bool] = {}
        self._custom_notification: dict[str, bool] = {}

    def custom_config(self, module_id: str) -> dict[str, Any]:
        module_id = str(module_id)
        cached = self._effective_custom.get(module_id)
        if cached is not None:
            return cached
        manifest = self.manifests_by_id.get(module_id)
        if manifest is None:
            value: dict[str, Any] = {}
        else:
            raw = self.custom_configs.get(module_id, {})
            value = effective_module_config(manifest, raw if isinstance(raw, Mapping) else {})
        self._effective_custom[module_id] = value
        return value

    def builtin_visual_eligible(self, module_id: str) -> bool:
        module_id = str(module_id)
        if module_id not in self._builtin_visual:
            channel = "curnt" if self.design == "curnt" else "overview"
            value = (
                builtin_visual_candidate(
                    self.manager, module_id, now=self.now, design=self.design, view=self.view
                )
                and self.manager.conditions_match(module_id, self.states)
                and self.manager.output_enabled(module_id, channel)
            )
            self._builtin_visual[module_id] = bool(value)
        return self._builtin_visual[module_id]

    def builtin_notification_eligible(self, module_id: str) -> bool:
        module_id = str(module_id)
        if module_id not in self._builtin_notification:
            value = (
                self.manager.is_active(module_id, self.now)
                and self.manager.conditions_match(module_id, self.states)
                and self.manager.output_enabled(module_id, "notification")
            )
            self._builtin_notification[module_id] = bool(value)
        return self._builtin_notification[module_id]

    def builtin_overview_has_content(self, module_id: str, entities: Mapping[str, object], *, render_context=None) -> bool:
        """Return a built-in module's payload relevance for this frame.

        Content relevance is a module capability, not a core policy switch. The
        result is memoized because Overview ranking, preview and rendering may
        ask the same question during one frame. Modules without the capability
        retain the historical default: eligible means renderable.
        """
        module_id = str(module_id)
        if module_id not in self._builtin_overview_content:
            from curnt.modules.registry import module_definition

            definition = module_definition(module_id)
            resolver = getattr(definition, "overview_has_content", None) if definition is not None else None
            value = True if not callable(resolver) else bool(
                resolver(self.states, entities, view=self.view, now=self.now, render_context=render_context)
            )
            self._builtin_overview_content[module_id] = value
        return self._builtin_overview_content[module_id]

    def builtin_notification_updated_at(self, module_id: str, entities: Mapping[str, object]):
        """Return source-owned notification time without core module cases."""
        module_id = str(module_id)
        if module_id not in self._builtin_notification_updated:
            from curnt.modules.registry import module_definition

            definition = module_definition(module_id)
            resolver = getattr(definition, "notification_updated_at", None) if definition is not None else None
            self._builtin_notification_updated[module_id] = (
                resolver(self.states, entities, self.now) if callable(resolver) else None
            )
        return self._builtin_notification_updated[module_id]


    def builtin_auto_foreground_active(self, module_id: str, entities: Mapping[str, object], *, render_context=None) -> bool:
        """Return whether an eligible built-in currently has foreground-worthy content.

        Presentation owns the foreground election. Module definitions may only
        answer their technical/content predicate (for example football is live
        only while Team Tracker state is IN). Modules without a special
        predicate reuse their normal content-validity capability.
        """
        module_id = str(module_id)
        if not self.builtin_visual_eligible(module_id):
            return False
        from curnt.modules.registry import module_definition

        definition = module_definition(module_id)
        resolver = getattr(definition, "auto_foreground_active", None) if definition is not None else None
        if callable(resolver):
            return bool(resolver(self.states, entities, now=self.now, render_context=render_context))
        return self.builtin_overview_has_content(module_id, entities, render_context=render_context)


    def builtin_live_active(self, module_id: str, entities: Mapping[str, object]) -> bool:
        """Return LIVE power intent for one normally eligible built-in module.

        LIVE is a power overlay, not a second eligibility engine.  The normal
        visual contract must succeed first; the module may then contribute only
        its technical live predicate.
        """
        module_id = str(module_id)
        if not self.builtin_visual_eligible(module_id):
            return False
        from curnt.modules.registry import module_definition

        definition = module_definition(module_id)
        if definition is None or not bool(getattr(definition, "live_capable", False)):
            return False
        resolver = getattr(definition, "live_active", None)
        return bool(callable(resolver) and resolver(self.states, entities))

    def custom_live_active(self, module_id: str) -> bool:
        """Return LIVE power intent for one normally eligible API module."""
        module_id = str(module_id)
        manifest = self.manifests_by_id.get(module_id)
        if manifest is None or not bool(getattr(manifest, "live_capable", False)):
            return False
        if not self.custom_visual_eligible(module_id):
            return False
        rule = getattr(manifest, "live_rule", None)
        if rule is None:
            return False
        effective = self.custom_config(module_id)
        actual = _resolve_raw(rule.source, effective, self.states, None)
        return bool(_compare_relevance_value(actual, rule.operator, rule.value))

    def custom_visual_eligible(self, module_id: str) -> bool:
        module_id = str(module_id)
        if module_id not in self._custom_visual:
            manifest = self.manifests_by_id.get(module_id)
            effective = self.custom_config(module_id)
            value = bool(
                custom_visual_candidate(manifest, effective, design=self.design, view=self.view)
                and custom_module_is_eligible(
                    manifest, effective, self.states, design=self.design, view=self.view,
                )
            )
            self._custom_visual[module_id] = value
        return self._custom_visual[module_id]

    def custom_notification_eligible(self, module_id: str) -> bool:
        module_id = str(module_id)
        if module_id not in self._custom_notification:
            manifest = self.manifests_by_id.get(module_id)
            value = bool(
                manifest is not None
                and custom_module_notification_is_eligible(
                    manifest,
                    self.custom_config(module_id),
                    self.states,
                    design=self.design,
                    view=self.view,
                )
            )
            self._custom_notification[module_id] = value
        return self._custom_notification[module_id]
