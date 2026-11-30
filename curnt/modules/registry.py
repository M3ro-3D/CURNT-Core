from __future__ import annotations

from curnt.modules.football import FootballModule
from curnt.modules.printer import PrinterModule
from curnt.modules.public_transport.module import PublicTransportModule
from curnt.modules.spotify import SpotifyModule
from curnt.modules.warnings import WarningsModule
from curnt.modules.weather import WeatherModule
from curnt.modules.meshcoretastic import MeshCoreTasticModule


# Single registry for every built-in display module. Core policy code consumes
# this registry for entity ownership, intrinsic eligibility and refresh hooks;
# it must not maintain parallel hard-coded built-in maps.
_BUILTIN_MODULES = tuple(
    module()
    for module in (
        WarningsModule,
        PrinterModule,
        FootballModule,
        PublicTransportModule,
        SpotifyModule,
        MeshCoreTasticModule,
        WeatherModule,
    )
)
_BY_ID = {module.id: module for module in _BUILTIN_MODULES}


def builtin_modules():
    return _BUILTIN_MODULES


def module_definition(module_id: str):
    # Ventilation is rendered as part of the weather module and shares its
    # configured weather inputs/refresh trigger vocabulary.
    normalized = "weather" if str(module_id) == "ventilation" else str(module_id)
    return _BY_ID.get(normalized)


def modules_for_entity(entities: dict[str, object], entity_id: str) -> set[str]:
    wanted = str(entity_id or "").strip()
    if not wanted:
        return set()
    result: set[str] = set()
    for definition in _BUILTIN_MODULES:
        if any(str(entities.get(key, "")).strip() == wanted for key in definition.entity_keys):
            result.add(definition.id)
            continue
        for prefix in getattr(definition, "entity_prefixes", ()):
            if any(
                str(key).startswith(prefix) and str(value).strip() == wanted
                for key, value in entities.items()
            ):
                result.add(definition.id)
                break
    return result
