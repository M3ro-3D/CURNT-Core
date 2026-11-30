from __future__ import annotations

from typing import Mapping

from curnt.modules.base import ModuleSettings
from curnt.modules.refresh import ModuleRefreshPolicy, configured_entity


class PrinterModule:
    id = "printer"
    entity_keys = (
        "printer", "printer_material", "printer_progress", "printer_finish",
        "printer_nozzle_temperature", "printer_bed_temperature",
    )
    entity_prefixes: tuple[str, ...] = ()
    default_visibility_seconds = 30
    refresh_policy = ModuleRefreshPolicy(cadence_minutes=3)
    refresh_summary = "Während der aktiven Druckeranzeige wird alle 3 Minuten neu bewertet; Status-/Phasenwechsel werden sofort ausgewertet."
    conditional_display = True

    def settings(self, config: Mapping[str, object]) -> ModuleSettings:
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        values.setdefault("interruptible", True)
        values.setdefault("resume_after_interrupt", True)
        return ModuleSettings.from_mapping(values)

    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now, render_context=None) -> bool:
        from curnt.services.data import printer_data

        timezone_name = getattr(render_context, "timezone", "UTC")
        provider = getattr(render_context, "printer_provider", "prusalink")
        material_entities = getattr(render_context, "printer_material_entities", ())
        if render_context is not None:
            return render_context.payloads.printer(
                states, entities, str(timezone_name), str(provider), material_entities
            ) is not None
        return printer_data(
            states, entities, str(timezone_name), provider=str(provider), material_entities=material_entities
        ) is not None

    def auto_foreground_active(self, states, entities: Mapping[str, object], *, now, render_context=None) -> bool:
        return self.overview_has_content(states, entities, view="day", now=now, render_context=render_context)

    def event_refresh_fingerprint(self, states, entities: Mapping[str, object]):
        """Refresh immediately only when the visible printer phase/status can change.

        Ongoing progress remains cadence-owned. Crossing 1 % changes CURNT's
        presentation from VORBEREITUNG to DRUCKT and therefore must not wait
        for the five-minute cadence.
        """
        state = configured_entity(states, entities, "printer")
        progress_state = configured_entity(states, entities, "printer_progress")
        raw_status = str(state.state if state else "").strip().lower()
        try:
            progress_raw = progress_state.state if progress_state is not None else ((state.attributes or {}).get("progress", 0) if state is not None else 0)
            printing_phase = float(progress_raw or 0) >= 1.0
        except (TypeError, ValueError):
            printing_phase = False
        return (raw_status, printing_phase)

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview"):
        state = configured_entity(states, entities, "printer")
        progress_state = configured_entity(states, entities, "printer_progress")
        progress = None
        try:
            raw = progress_state.state if progress_state is not None else ((state.attributes or {}).get("progress", 0) if state is not None else 0)
            progress = int(float(raw) // 5) * 5
        except Exception:
            progress = None
        return ("printer", str(state.state if state else ""), progress)

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        state = configured_entity(states, entities, "printer")
        progress_state = configured_entity(states, entities, "printer_progress")
        if trigger == "status":
            return (trigger, str(state.state if state else ""))
        if trigger == "progress_bucket":
            try:
                value = progress_state.state if progress_state else (state.attributes or {}).get("progress", 0)
                bucket = int(float(value) // 5) * 5
            except Exception:
                bucket = None
            return (trigger, bucket)
        if trigger == "finished":
            return (trigger, str(state.state if state else "").lower() in {"finished", "complete", "completed", "idle"})
        return None
