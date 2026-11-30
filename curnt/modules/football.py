from __future__ import annotations

from typing import Mapping

from curnt.modules.base import ModuleSettings
from curnt.modules.refresh import ModuleRefreshPolicy, configured_entity, entity_snapshot


class FootballModule:
    id = "football"
    entity_keys = ("football_primary", "football_secondary")
    entity_prefixes: tuple[str, ...] = ()
    default_visibility_seconds = 30
    refresh_policy = ModuleRefreshPolicy()
    live_capable = True
    refresh_summary = "Spielstands- und Matchstatusänderungen lösen immer eine Neuauswertung aus."

    def live_active(self, states, entities: Mapping[str, object]) -> bool:
        for key in self.entity_keys:
            state = configured_entity(states, entities, key)
            if state is None:
                continue
            # Team Tracker's canonical match phase is the entity state.  Keep
            # LIVE on the same source of truth as the existing football
            # presentation/trigger logic; an unrelated `status` attribute must
            # not override an entity state of IN.
            if str(state.state or "").strip().upper() == "IN":
                return True
        return False

    def auto_foreground_active(self, states, entities: Mapping[str, object], *, now, render_context=None) -> bool:
        # Automatic foreground is intentionally narrower than Overview content:
        # PRE/POST stay informative Overview states; only a live match displaces
        # the configured CURNT baseline.
        return self.live_active(states, entities)

    def settings(self, config: Mapping[str, object]) -> ModuleSettings:
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        return ModuleSettings.from_mapping(values)

    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now, render_context=None) -> bool:
        from curnt.screens.common import football_lines

        lines = (
            render_context.payloads.football_lines(
                states, entities, include_post=True, timezone_name=render_context.timezone
            )
            if render_context is not None
            else football_lines(states, entities, include_post=True)
        )
        if not lines:
            return False
        if view == "day":
            # Keep the existing Overview pause contract: football survives short
            # gaps around matches, but not long summer/winter breaks.
            from curnt.screens.day import football_within_fourteen_days
            return football_within_fourteen_days(states, entities, now)
        return True

    def event_refresh_fingerprint(self, states, entities: Mapping[str, object]):
        result = []
        for key in self.entity_keys:
            state = configured_entity(states, entities, key)
            result.append(entity_snapshot(state, "team_score", "opponent_score", "status"))
        return tuple(result)

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview"):
        values = []
        for key in self.entity_keys:
            state = configured_entity(states, entities, key)
            if state is not None:
                attrs = state.attributes or {}
                values += [
                    str(state.state), str(attrs.get("date") or ""),
                    str(attrs.get("team_score") or ""), str(attrs.get("opponent_score") or ""),
                ]
        return ("football", *values)

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        values = []
        for key in self.entity_keys:
            state = configured_entity(states, entities, key)
            attrs = (state.attributes if state else {}) or {}
            if trigger == "match_state":
                values.append((str(state.state if state else ""), str(attrs.get("date") or "")))
            elif trigger == "score":
                values.append((str(attrs.get("team_score") or ""), str(attrs.get("opponent_score") or "")))
            else:
                return None
        return (trigger, *values)
