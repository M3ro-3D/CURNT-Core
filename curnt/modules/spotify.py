from __future__ import annotations
from curnt.condition_engine import evaluate_conditions

from typing import Mapping

from curnt.modules.refresh import ModuleRefreshPolicy, configured_entity, entity_snapshot


class SpotifyModule:
    id = "spotify"
    entity_keys = ("spotify_entity",)
    entity_prefixes: tuple[str, ...] = ()
    default_visibility_seconds = 30
    refresh_policy = ModuleRefreshPolicy()
    refresh_summary = "Trackwechsel lösen immer eine Neuauswertung aus."
    conditional_display = True

    def settings(self, config):
        from curnt.modules.base import ModuleSettings
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        return ModuleSettings.from_mapping(values)

    def intrinsic_conditions(self, config: Mapping[str, object]):
        """Mandatory Spotify playback/room eligibility, owned by Spotify itself."""
        entities = dict(config.get("entities", {})) if isinstance(config.get("entities", {}), Mapping) else {}
        entity_id = str(entities.get("spotify_entity", "")).strip()
        if not entity_id:
            return ()
        result = [
            {"entity_id": entity_id, "attribute": "state", "operator": "eq", "value": "playing"}
        ]
        spotify = dict(config.get("spotify", {})) if isinstance(config.get("spotify", {}), Mapping) else {}
        provider = str(spotify.get("provider", "spotify")).strip().lower()
        if provider in {"spotify", "spotify_direct"}:
            source = str(spotify.get("source", "")).strip()
            if provider == "spotify_direct" and not source:
                return ()
            if source and source.casefold() != "all":
                result.append({"entity_id": entity_id, "attribute": "source", "operator": "eq", "value": source})
        return tuple(result)

    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now, render_context=None) -> bool:
        state = configured_entity(states, entities, "spotify_entity")
        return bool(state is not None and str(state.state).strip().lower() == "playing")

    def intrinsic_eligible(self, config: Mapping[str, object], states) -> bool:
        conditions = self.intrinsic_conditions(config)
        if not conditions:
            return False
        from curnt.services import raumfeld_multiroom as multiroom
        if multiroom.enabled():
            for condition in conditions:
                if condition.get('attribute')=='source':
                    state=states.get(condition['entity_id'])
                    if not multiroom.matches((getattr(state,'attributes',{}) or {}).get('source'),condition['value'],True):return False
                elif not evaluate_conditions((condition,),states,logic="and",limit=None).matched:return False
            return True
        return evaluate_conditions(conditions, states, logic="and", limit=None).matched

    def event_refresh_fingerprint(self, states, entities: Mapping[str, object]):
        state = configured_entity(states, entities, "spotify_entity")
        fingerprint=entity_snapshot(state,"media_content_id","media_title","media_artist","media_album_name")
        if state and state.attributes.get('audio_source')=='radio':
            return fingerprint+(str(state.attributes.get('entity_picture') or ''),str(state.attributes.get('radio_service') or ''))
        return fingerprint

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview"):
        state = configured_entity(states, entities, "spotify_entity")
        if state is None:
            return ("spotify", "missing")
        attrs = (state.attributes or {})
        return (
            "spotify", display_design, str(state.state),
            str(attrs.get("media_content_id") or ""), str(attrs.get("media_title") or ""),
            str(attrs.get("media_artist") or ""), str(attrs.get("media_album_name") or ""),
            str(attrs.get("entity_picture") or ""), str(attrs.get("source") or ""), str(attrs.get("radio_service") or ""),
        )

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        state = configured_entity(states, entities, "spotify_entity")
        attrs = (state.attributes if state else {}) or {}
        if trigger == "track":
            return (trigger, str(attrs.get("media_content_id") or ""), str(attrs.get("media_title") or ""), str(attrs.get("media_artist") or ""))
        if trigger == "playback":
            return (trigger, str(state.state if state else ""))
        if trigger == "source":
            return (trigger, str(attrs.get("source") or ""))
        return None
