from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from curnt.modules.base import ModuleCondition
from curnt.condition_engine import MAX_USER_CONDITIONS, evaluate_conditions
from curnt.modules.registry import module_definition

# User-configurable refresh controls are generic additions. Intrinsic refresh
# behaviour belongs to each module's own contract, never to this policy layer.
DEFAULT_CURNT_SCREEN_TRIGGERS: tuple[str, ...] = ("visible_content",)


DEFAULT_AUTO_FOREGROUND: dict[str, bool] = {
    "printer": True,
    "football": True,
    "spotify": True,
    "public_transport": False,
    "weather": False,
    "warnings": False,
}

def auto_foreground_enabled(config: dict[str, Any], module_id: str, *, default: bool | None = None) -> bool:
    """Return the user-owned CURNT auto-foreground switch.

    Missing keys preserve the pre-rc14 behaviour. Once saved, DisplayConfig is
    authoritative; module defaults never overwrite an explicit user choice.
    """
    section = _module_section(config, module_id)
    if "auto_foreground" in section:
        return bool(section.get("auto_foreground"))
    if default is not None:
        return bool(default)
    return bool(DEFAULT_AUTO_FOREGROUND.get(str(module_id), False))



@dataclass(frozen=True)
class EffectiveRefreshPolicy:
    """One runtime refresh contract for built-in and declarative modules."""
    cadence_minutes: int | None
    trigger_keys: tuple[str, ...] = ()

def effective_refresh_policy(config: dict[str, Any], module_id: str, *, fallback: int = 5, manifest=None, custom_config: Mapping[str, Any] | None = None, technical_only: bool = False) -> EffectiveRefreshPolicy:
    """Resolve the active module refresh contract exactly once.

    Manifest ``refresh.every_minutes`` is a module technical cadence for legacy
    API-2 manifests. Otherwise the stored DisplayConfig value is user-owned.
    Built-ins use their registered technical cadence when one exists.
    """
    if manifest is not None:
        stored = dict(custom_config or {})
        declared = getattr(manifest, "refresh_every_minutes", None)
        if technical_only and declared is None:
            return EffectiveRefreshPolicy(None, ())
        raw = declared if declared is not None else stored.get("refresh_minutes", fallback)
        try:
            cadence = max(1, min(60, int(raw)))
        except (TypeError, ValueError):
            cadence = max(1, min(60, int(fallback)))
        raw_triggers = stored.get("refresh_triggers", ())
        values = raw_triggers if isinstance(raw_triggers, (list, tuple)) else ()
        return EffectiveRefreshPolicy(cadence, tuple(str(v).strip() for v in values if str(v).strip())[:2])
    if technical_only:
        cadence = intrinsic_refresh_minutes(module_id)
        return EffectiveRefreshPolicy(cadence, ())
    return EffectiveRefreshPolicy(refresh_minutes(config, module_id, fallback), refresh_triggers(config, module_id))

def _module_section(config: dict[str, Any], module_id: str) -> dict[str, Any]:
    raw = dict(config.get("modules", {})).get(module_id, {})
    return dict(raw) if isinstance(raw, dict) else {}


def intrinsic_refresh_minutes(module_id: str) -> int | None:
    definition = module_definition(module_id)
    policy = getattr(definition, "refresh_policy", None) if definition is not None else None
    value = getattr(policy, "cadence_minutes", None)
    try:
        return max(1, min(60, int(value))) if value is not None else None
    except (TypeError, ValueError):
        return None


def refresh_minutes(config: dict[str, Any], module_id: str, fallback: int = 5) -> int:
    intrinsic = intrinsic_refresh_minutes(module_id)
    section = _module_section(config, module_id)
    raw = intrinsic if intrinsic is not None else section.get("refresh_minutes", fallback)
    try:
        return max(1, min(60, int(raw)))
    except (TypeError, ValueError):
        return max(1, min(60, int(fallback)))


def refresh_triggers(config: dict[str, Any], module_id: str) -> tuple[str, ...]:
    section = _module_section(config, module_id)
    value = section.get("refresh_triggers", ())
    raw: Iterable[Any] = value if isinstance(value, (list, tuple)) else ()
    return tuple(str(item).strip() for item in raw if str(item).strip())[:2]


def curnt_screen_refresh_triggers(config: dict[str, Any]) -> tuple[str, ...]:
    section = dict(config.get("curnt_mode", {}))
    if "default_refresh_triggers" in section:
        value = section.get("default_refresh_triggers", ())
        raw = value if isinstance(value, (list, tuple)) else ()
    else:
        raw = DEFAULT_CURNT_SCREEN_TRIGGERS
    return tuple(str(item).strip() for item in raw if str(item).strip())[:2]


def intrinsic_conditions(config: dict[str, Any], module_id: str) -> tuple[dict[str, str], ...]:
    """Mandatory module-owned eligibility predicates.

    They are not user conditions and cannot be weakened by user AND/OR logic.
    Spotify owns its playing/source requirement here; core policy code only
    consumes the generic hook.
    """
    definition = module_definition(module_id)
    resolver = getattr(definition, "intrinsic_conditions", None) if definition is not None else None
    if not callable(resolver):
        return ()
    result = resolver(config)
    return tuple(dict(item) for item in result if isinstance(item, Mapping))


def intrinsic_eligibility_match(config: dict[str, Any], module_id: str, states: Mapping[str, Any]) -> bool:
    definition = module_definition(module_id)
    resolver = getattr(definition, "intrinsic_eligible", None) if definition is not None else None
    if callable(resolver):
        return bool(resolver(config, states))
    return _matches_group(intrinsic_conditions(config, module_id), states, logic="and")


def configured_conditions(config: dict[str, Any], module_id: str) -> tuple[dict[str, str], ...]:
    section = _module_section(config, module_id)
    raw = section.get("conditions", ())
    if not isinstance(raw, (list, tuple)):
        return ()
    return tuple(dict(item) for item in raw if isinstance(item, dict))[:MAX_USER_CONDITIONS]


def module_conditions(config: dict[str, Any], module_id: str) -> tuple[dict[str, str], ...]:
    """Conditions shown/edited by the web assistant.

    Existing explicit user conditions remain exactly as stored. If no explicit
    conditions exist, the module-owned intrinsic defaults are exposed read-only
    through the established UI contract.
    """
    explicit = configured_conditions(config, module_id)
    return explicit if "conditions" in _module_section(config, module_id) else intrinsic_conditions(config, module_id)




def conditional_display_sources(config: dict[str, Any], module_id: str) -> tuple[str, ...]:
    """Describe why a built-in module is only conditionally eligible for display.

    This is presentation metadata only. It derives from the module contract and
    already configured user conditions; it never changes condition evaluation.
    """
    sources: list[str] = []
    definition = module_definition(module_id)
    if definition is not None and bool(getattr(definition, "conditional_display", False)):
        sources.append("module")
    if configured_conditions(config, module_id):
        sources.append("condition")
    return tuple(sources)

def module_condition_logic(config: dict[str, Any], module_id: str) -> str:
    return "or" if str(_module_section(config, module_id).get("condition_logic", "and")).lower() == "or" else "and"


def _matches_group(conditions: Iterable[dict[str, str]], states: Mapping[str, Any], *, logic: str) -> bool:
    return evaluate_conditions(conditions, states, logic=logic, limit=MAX_USER_CONDITIONS).matched


def conditions_match(config: dict[str, Any], module_id: str, states: Mapping[str, Any]) -> bool:
    """Evaluate mandatory module eligibility AND optional user conditions.

    This preserves the established semantics while removing the previous second
    Spotify-specific eligibility path in presentation/lighting code.
    """
    if not intrinsic_eligibility_match(config, module_id, states):
        return False
    from curnt.services.music_display_state import raw_states
    return _matches_group(configured_conditions(config, module_id), raw_states(states), logic=module_condition_logic(config, module_id))
