from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Iterable, Mapping

from curnt.modules.base import ModuleDefinition, ModuleSettings
from curnt.modules.presentation import PresentationRequest

DEFAULT_MODULE_ORDER = ("printer", "football", "spotify", "meshcoretastic", "public_transport", "weather")




def module_playlist(module_order: Iterable[str], available_ids: Iterable[str]) -> list[str]:
    """Return the current user-visible module order, excluding fixed warnings."""
    available = [str(x).strip() for x in available_ids if str(x).strip() and str(x).strip() != "warnings"]
    available_set = set(available)
    ordered: list[str] = []
    seen: set[str] = set()
    for raw_id in module_order:
        module_id = str(raw_id).strip()
        if module_id in available_set and module_id not in seen:
            ordered.append(module_id); seen.add(module_id)
    for module_id in DEFAULT_MODULE_ORDER:
        if module_id in available_set and module_id not in seen:
            ordered.append(module_id); seen.add(module_id)
    for module_id in available:
        if module_id not in seen:
            ordered.append(module_id); seen.add(module_id)
    return ordered


def module_priority_map(module_order: Iterable[str], available_ids: Iterable[str]) -> dict[str, int]:
    order = module_playlist(module_order, available_ids)
    return {module_id: max(1, 99 - index) for index, module_id in enumerate(order)}


@dataclass(frozen=True)
class RegisteredModule:
    definition: ModuleDefinition
    settings: ModuleSettings

    @property
    def id(self) -> str:
        return self.definition.id


class ModuleManager:
    """Zentrale, renderunabhängige Verwaltung aller CURNT-Module."""

    def __init__(self, modules: Iterable[RegisteredModule], context_config: Mapping[str, object] | None = None) -> None:
        registered = list(modules)
        ids = [module.id for module in registered]
        if len(ids) != len(set(ids)):
            raise ValueError("Modul-IDs müssen eindeutig sein.")
        self._modules = {module.id: module for module in registered}
        self._context_config = dict(context_config or {})

    @classmethod
    def build(
        cls,
        definitions: Iterable[ModuleDefinition],
        modules_config: Mapping[str, object],
        module_order: Iterable[str] = (),
        context_config: Mapping[str, object] | None = None,
    ) -> "ModuleManager":
        result: list[RegisteredModule] = []
        for definition in definitions:
            raw = modules_config.get(definition.id, {})
            section = raw if isinstance(raw, Mapping) else {}
            # Generation 2 has no feature fallback: modules.<id>.enabled is the
            # sole activation truth. Definitions keep their own defaults for an
            # entirely missing section, but no second configuration map can
            # override a present section.
            result.append(RegisteredModule(
                definition=definition,
                settings=replace(definition.settings(section), priority=50),
            ))

        by_id = {module.id: module for module in result}
        ordered_ids = module_playlist(module_order, by_id.keys())
        priorities = module_priority_map(module_order, by_id.keys())

        normalized: dict[str, RegisteredModule] = {}
        for module_id in ordered_ids:
            module = by_id[module_id]
            normalized[module_id] = RegisteredModule(
                definition=module.definition,
                settings=replace(module.settings, priority=priorities[module_id]),
            )
        result = [
            RegisteredModule(definition=module.definition, settings=replace(module.settings, priority=100))
            if module.id == "warnings" else normalized[module.id]
            for module in result
        ]
        return cls(result, context_config=context_config)

    def get(self, module_id: str) -> RegisteredModule | None:
        return self._modules.get(module_id)

    def enabled(self, module_id: str) -> bool:
        module = self.get(module_id)
        return bool(module and module.settings.enabled)

    def is_active(self, module_id: str, now: datetime) -> bool:
        module = self.get(module_id)
        return bool(module and module.settings.active(now))

    def conditions_match(self, module_id: str, states: Mapping[str, object]) -> bool:
        module = self.get(module_id)
        if module is None:
            return False
        if self._context_config:
            from curnt.module_policy import intrinsic_eligibility_match
            if not intrinsic_eligibility_match(self._context_config, module_id, states):
                return False
        from curnt.condition_engine import evaluate_conditions
        conditions = [
            {"entity_id": item.entity_id, "attribute": item.attribute, "operator": item.operator, "value": item.value}
            for item in module.settings.conditions
        ]
        return evaluate_conditions(conditions, states, logic=module.settings.condition_logic).matched

    def eligible(self, module_id: str, now: datetime, states: Mapping[str, object]) -> bool:
        return self.is_active(module_id, now) and self.conditions_match(module_id, states)

    def visible_in(self, module_id: str, view: str) -> bool:
        module = self.get(module_id)
        if module is None:
            return False
        return str(view) in set(module.settings.visibility)

    def output_enabled(self, module_id: str, channel: str) -> bool:
        module = self.get(module_id)
        if module is None:
            return False
        from curnt.module_outputs import builtin_output_capabilities, output_enabled
        raw_modules = self._context_config.get("modules", {}) if isinstance(self._context_config, Mapping) else {}
        raw = raw_modules.get(module_id, {}) if isinstance(raw_modules, Mapping) else {}
        cfg = raw if isinstance(raw, Mapping) else {}
        return output_enabled(cfg, builtin_output_capabilities(module.definition), channel)

    def active(self, now: datetime) -> list[RegisteredModule]:
        return sorted(
            (module for module in self._modules.values() if module.settings.active(now)),
            key=lambda module: (-module.settings.priority, module.id),
        )


    def presentation_request(
        self,
        module_id: str,
        *,
        key: str,
        kind: str,
        now: datetime,
        created: datetime | None = None,
        expires: datetime | None = None,
    ) -> PresentationRequest | None:
        module = self.get(module_id)
        if module is None or not module.settings.active(now):
            return None
        settings = module.settings
        return PresentationRequest(
            key=key,
            kind=kind,
            priority=settings.priority,
            visibility_seconds=settings.visibility_seconds,
            interrupts=settings.interrupts,
            interruptible=settings.interruptible,
            created=created,
            expires=expires,
        )

    def required_entity_ids(self, entities: Mapping[str, object]) -> set[str]:
        result: set[str] = set()
        for module in self._modules.values():
            if not module.settings.enabled:
                continue
            for key in module.definition.entity_keys:
                value = str(entities.get(key, "")).strip()
                if value:
                    result.add(value)
            for prefix in getattr(module.definition, "entity_prefixes", ()):
                for key, raw_value in entities.items():
                    if str(key).startswith(prefix):
                        value = str(raw_value).strip()
                        if value:
                            result.add(value)
        return result
