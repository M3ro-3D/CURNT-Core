from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Iterable

from curnt.module_sdk.config_store import effective_module_config
from curnt.overview_refresh import OVERVIEW_EVENT_DEPENDENCY, overview_event_enabled, overview_event_entity, overview_event_light_enabled


@dataclass(frozen=True)
class DisplayDependencyIndex:
    """Entity -> module dependency map for one effective DisplayConfig.

    The index is intentionally about dependency routing only. It does not decide
    eligibility, priority or refresh policy; those remain in the existing module
    and presentation contracts. The goal is to avoid evaluating unrelated
    modules for every Home-Assistant state_changed event.
    """

    by_entity: dict[str, frozenset[str]]

    def modules_for(self, entity_id: str) -> frozenset[str]:
        return self.by_entity.get(str(entity_id), frozenset())

    @property
    def entity_ids(self) -> frozenset[str]:
        return frozenset(self.by_entity)


@dataclass(frozen=True)
class DisplayDependencyPlan:
    """Compiled HA dependency/read plan for one effective DisplayConfig.

    Event routing and state reads are derived together so hot paths do not scan
    module/config metadata twice for the same display revision.  The plan owns
    no timing semantics: an event is still evaluated immediately once routed.
    """

    index: DisplayDependencyIndex
    state_entity_ids: frozenset[str]


def _add(mapping: dict[str, set[str]], entity_id: Any, module_id: str) -> None:
    entity = str(entity_id or "").strip()
    if entity:
        mapping.setdefault(entity, set()).add(str(module_id))


def build_display_dependency_index(config: dict[str, Any], manifests: Iterable[Any] = ()) -> DisplayDependencyIndex:
    from curnt.modules.registry import modules_for_entity

    mapping: dict[str, set[str]] = {}
    entities = dict(config.get("entities", {}))

    # Overview may use one arbitrary HA entity purely as its refresh clock. It
    # is a display dependency, not a module condition/trigger, so route it with
    # a reserved internal consumer marker.
    if overview_event_enabled(config) or overview_event_light_enabled(config):
        _add(mapping, overview_event_entity(config), OVERVIEW_EVENT_DEPENDENCY)

    # Built-ins: reuse the canonical registry resolver rather than a second
    # hard-coded entity list. Resolve each configured entity once while building
    # the index, not once per incoming HA event.
    for entity_id in {str(value).strip() for value in entities.values() if str(value).strip()}:
        for module_id in modules_for_entity(entities, entity_id):
            _add(mapping, entity_id, module_id)

    # Radio arrives via the master music snapshot, also for HA-backed displays.
    if entities.get('spotify_entity') and config.get('spotify',{}).get('source'):
        from curnt.services.spotify_direct import DIRECT_ENTITY_ID
        _add(mapping,DIRECT_ENTITY_ID,'spotify')
    # User conditions may point at arbitrary entities outside module data.
    for module_id, raw in dict(config.get("modules", {})).items():
        if not isinstance(raw, dict):
            continue
        conditions = raw.get("conditions", [])
        if isinstance(conditions, list):
            for item in conditions:
                if isinstance(item, dict):
                    _add(mapping, item.get("entity_id"), str(module_id))

    custom = config.get("custom_modules", {})
    if isinstance(custom, dict):
        by_id = {str(item.id): item for item in manifests or ()}
        for module_id, raw in custom.items():
            if not isinstance(raw, dict) or not bool(raw.get("enabled", False)):
                continue
            manifest = by_id.get(str(module_id))
            if manifest is None:
                continue
            effective = effective_module_config(manifest, raw)
            field_keys: set[str] = set()
            field_keys.update(str(item) for item in (getattr(manifest, "refresh_on_event", ()) or ()))
            for key in ("refresh_triggers",):
                values = raw.get(key, [])
                if isinstance(values, (list, tuple)):
                    field_keys.update(str(item) for item in list(values)[:2])
            for field_key in field_keys:
                _add(mapping, effective.get(field_key), str(module_id))
            conditions = raw.get("conditions", [])
            if isinstance(conditions, list):
                for item in conditions[:10]:
                    if isinstance(item, dict):
                        _add(mapping, item.get("entity_id"), str(module_id))

    return DisplayDependencyIndex({key: frozenset(value) for key, value in mapping.items()})


def dependency_signature(config: dict[str, Any], manifests: Iterable[Any] = ()) -> str:
    """Stable cache key for the dependency-relevant parts of one display."""
    payload = {
        "entities": config.get("entities", {}),
        "spotify": config.get("spotify", {}),
        "modules": config.get("modules", {}),
        "custom_modules": config.get("custom_modules", {}),
        "overview": config.get("overview", {}),
        "manifest_versions": [
            (str(getattr(item, "id", "")), str(getattr(item, "version", "")))
            for item in manifests or ()
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_HA_ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")

def _collect_entity_like_strings(value: Any, result: set[str]) -> None:
    if isinstance(value, dict):
        for item in value.values():
            _collect_entity_like_strings(item, result)
        return
    if isinstance(value, (list, tuple, set)):
        for item in value:
            _collect_entity_like_strings(item, result)
        return
    text = str(value or "").strip()
    if _HA_ENTITY_ID.match(text):
        result.add(text)


def build_display_dependency_plan(config: dict[str, Any], manifests: Iterable[Any] = ()) -> DisplayDependencyPlan:
    """Compile event routing and the minimal HA read-set in one pass."""
    materialized = tuple(manifests or ())
    index = build_display_dependency_index(config, materialized)
    result: set[str] = set()
    entities = config.get("entities", {})
    if isinstance(entities, dict):
        _collect_entity_like_strings(entities, result)
    result.update(index.entity_ids)

    custom = config.get("custom_modules", {})
    if isinstance(custom, dict):
        by_id = {str(item.id): item for item in materialized}
        for module_id, raw in custom.items():
            if not isinstance(raw, dict) or not bool(raw.get("enabled", False)):
                continue
            manifest = by_id.get(str(module_id))
            if manifest is not None:
                _collect_entity_like_strings(effective_module_config(manifest, raw), result)
            _collect_entity_like_strings(raw.get("conditions", []), result)
    return DisplayDependencyPlan(index=index, state_entity_ids=frozenset(result))


def display_state_entity_ids(config: dict[str, Any], manifests: Iterable[Any] = ()) -> frozenset[str]:
    """Return every HA entity needed to evaluate/render one DisplayConfig."""
    return build_display_dependency_plan(config, manifests).state_entity_ids


def displays_state_entity_ids(targets: Iterable[Any], manifests: Iterable[Any] = ()) -> frozenset[str]:
    """Union of relevant HA entities for a set of display targets."""
    result: set[str] = set()
    materialized = tuple(manifests or ())
    for target in targets:
        config = getattr(target, "config", target)
        if isinstance(config, dict):
            result.update(display_state_entity_ids(config, materialized))
    return frozenset(result)
