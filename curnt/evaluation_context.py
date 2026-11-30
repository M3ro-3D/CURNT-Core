from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from curnt.models import EntityState
from curnt.render.context import FramePayloadCache
from curnt.state_transition import StateTransition


@dataclass
class EvaluationContext:
    """One ephemeral evaluation lifetime for a frame or HA state transition.

    The context is deliberately synchronous and short-lived. It owns no timer,
    queue, scheduler or hardware state. Its purpose is to make one immutable
    input set explicit and to share the expensive derived values produced while
    that input set is evaluated.

    Frame evaluation reuses one ModuleRuntimeCatalog and one FramePayloadCache
    across presentation selection and rendering. Event evaluation reuses one
    StateTransition, dependency plan and per-module trigger decision cache.
    """

    data: dict[str, Any]
    states: Mapping[str, EntityState]
    now: datetime
    custom_manifests: tuple[Any, ...] = ()
    custom_configs: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    module_runtime: Any | None = None
    payloads: FramePayloadCache = field(default_factory=FramePayloadCache)
    transition: StateTransition | None = None
    dependency_plan: Any | None = None
    view: str = ""
    custom_manifest_map: Mapping[str, Any] | None = None
    _event_results: dict[str, bool] = field(default_factory=dict, init=False, repr=False)

    @classmethod
    def for_frame(
        cls,
        data: dict[str, Any],
        states_raw,
        *,
        now: datetime,
        custom_manifests=(),
        custom_configs: Mapping[str, Mapping[str, object]] | None = None,
    ) -> "EvaluationContext":
        # Import lazily to keep the context as a leaf-level runtime primitive and
        # avoid creating a presentation_runtime -> evaluation_context cycle.
        from curnt.presentation_runtime import module_runtime_catalog_for_config

        manifests = tuple(custom_manifests or ())
        configs = custom_configs or {}
        runtime = module_runtime_catalog_for_config(
            data,
            states_raw,
            now=now,
            custom_manifests=manifests,
            custom_configs=dict(configs),
        )
        return cls(
            data=runtime.data,
            states=runtime.states,
            now=runtime.now,
            custom_manifests=runtime.custom_manifests,
            custom_configs=runtime.custom_configs,
            module_runtime=runtime,
            view=runtime.view,
            custom_manifest_map=runtime.manifests_by_id,
        )

    @classmethod
    def for_event(
        cls,
        data: dict[str, Any],
        transition: StateTransition,
        *,
        view: str,
        now: datetime,
        dependency_plan=None,
        custom_manifests=(),
        custom_manifest_map: Mapping[str, Any] | None = None,
    ) -> "EvaluationContext":
        manifests = tuple(custom_manifests or ())
        manifest_map = custom_manifest_map or {str(item.id): item for item in manifests}
        return cls(
            data=data,
            states=transition.after,
            now=now,
            custom_manifests=manifests,
            transition=transition,
            dependency_plan=dependency_plan,
            view=str(view),
            custom_manifest_map=manifest_map,
        )

    @property
    def modules(self):
        """Canonical per-frame module runtime catalog."""
        if self.module_runtime is None:
            raise RuntimeError("module runtime is only available for frame evaluation")
        return self.module_runtime

    def changes_module(self, module_id: str) -> bool:
        """Evaluate one event candidate once within this context."""
        if self.transition is None:
            raise RuntimeError("event transition is only available for event evaluation")
        module_id = str(module_id)
        if module_id not in self._event_results:
            from curnt.trigger_policy import event_changes_module

            self._event_results[module_id] = event_changes_module(
                self.data,
                module_id,
                self.transition.old,
                self.transition.new,
                self.transition.after,
                view=self.view,
                now=self.now,
                custom_manifests=self.custom_manifests,
                custom_manifest_map=self.custom_manifest_map,
                transition=self.transition,
            )
        return self._event_results[module_id]
