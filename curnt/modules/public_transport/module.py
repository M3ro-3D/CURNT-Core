from __future__ import annotations

from typing import Mapping

from curnt.modules.base import ModuleSettings


class PublicTransportModule:
    id = "public_transport"
    entity_keys = ("public_transport",)
    entity_prefixes: tuple[str, ...] = ()
    default_visibility_seconds = 30

    def settings(
        self,
        config: Mapping[str, object],
    ) -> ModuleSettings:
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        return ModuleSettings.from_mapping(values)

    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now, render_context=None) -> bool:
        from curnt.modules.public_transport.models import DepartureItem
        from curnt.modules.public_transport.service import build_transport_items

        config = getattr(render_context, "public_transport_config", {})
        if render_context is not None:
            items = render_context.payloads.transport(
                states, entities, max_minutes=30, max_items=6, config=config,
            )
        else:
            items = build_transport_items(
                states, entities, max_minutes=30, max_items=6, config=config,
            )
        # Fallback strings such as "Keine Daten" are not real payload and must
        # not reserve one of the scarce Overview module slots.
        return any(isinstance(item, DepartureItem) for item in items)

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview"):
        entity_id = str(entities.get("public_transport", "")).strip()
        state = states.get(entity_id) if entity_id else None
        return ("public_transport", str(state.state if state else ""), repr((state.attributes or {}).get("departures") if state else None))

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        if trigger != "departures":
            return None
        entity_id = str(entities.get("public_transport", "")).strip()
        state = states.get(entity_id) if entity_id else None
        return (trigger, str(state.state if state else ""), repr((state.attributes or {}).get("departures") if state else None))
