from __future__ import annotations

from datetime import datetime, timedelta
from typing import Mapping

from curnt.modules.base import ModuleSettings
from curnt.models import Notification


def recent_warning_notification(states, entities: Mapping[str, object], now: datetime, visibility_seconds: int = 300) -> Notification | None:
    """Return an active NINA notification only inside its display window.

    This is used where no in-memory event Notification exists (boot and browser
    preview). HA timestamps are the shared reconstruction source, so an entity
    that remains "on" for hours cannot become an indefinitely visible warning.
    """
    for key, entity_id in entities.items():
        if not str(key).startswith("nina_"):
            continue
        entity = states.get(str(entity_id))
        if entity is None or str(entity.state).strip().lower() != "on":
            continue
        stamp = str(entity.last_updated or entity.last_changed or "").strip()
        try:
            changed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if changed.tzinfo is None:
                changed = changed.replace(tzinfo=now.tzinfo)
            else:
                changed = changed.astimezone(now.tzinfo)
        except Exception:
            continue
        expires = changed + timedelta(seconds=max(30, int(visibility_seconds or 300)))
        if expires <= now:
            continue
        attrs = entity.attributes if isinstance(entity.attributes, dict) else {}
        warning_id = str(attrs.get("id") or entity.entity_id)
        return Notification(
            key=f"warning-{warning_id}",
            title=str(attrs.get("headline") or "Warnung"),
            body=str(attrs.get("recommended_actions") or attrs.get("description") or "Neue Warnung."),
            created=changed, expires=expires, severity=str(attrs.get("severity") or "warning"),
            module_id="warnings",
        )
    return None


class WarningsModule:
    # Warnungen sind kein eigener visueller Inhaltskanal. Sie verwenden den
    # gemeinsamen Notification-Kanal, der im Overview im Warnbereich und im
    # CURNT Mode als Overlay dargestellt wird.
    supports_overview = False
    supports_curnt = False
    supports_notification = True
    id = "warnings"
    entity_keys: tuple[str, ...] = ()
    entity_prefixes = ("nina_",)
    default_visibility_seconds = 300

    def settings(self, config: Mapping[str, object]) -> ModuleSettings:
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        values.setdefault("interrupts", True)
        values.setdefault("interruptible", False)
        values.setdefault("resume_after_interrupt", True)
        return ModuleSettings.from_mapping(values)


    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now, render_context=None) -> bool:
        # Warnings use the independent notification output channel. This
        # capability is still useful for forced previews and diagnostics.
        return any(
            state is not None and str(state.state).strip().lower() == "on"
            for key, entity_id in entities.items()
            if str(key).startswith("nina_")
            for state in (states.get(str(entity_id)),)
        )

    def notification_updated_at(self, states, entities: Mapping[str, object], now: datetime):
        timestamps = []
        for key, entity_id in entities.items():
            if not str(key).startswith("nina_"):
                continue
            entity = states.get(str(entity_id))
            if entity is None or str(entity.state).strip().lower() != "on":
                continue
            raw = str(entity.last_updated or entity.last_changed or "").strip()
            if not raw:
                continue
            try:
                stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=now.tzinfo)
            elif now.tzinfo is not None:
                try:
                    stamp = stamp.astimezone(now.tzinfo)
                except Exception:
                    pass
            timestamps.append(stamp)
        return max(timestamps) if timestamps else None

    def notification(self, states, entities: Mapping[str, object], now, *, data=None, design="overview", view="day"):
        """Resolve NINA through the same shared notification contract everywhere.

        HA timestamps own the five-minute visibility window so browser preview,
        local Overview, remote Overview and CURNT overlay cannot diverge merely
        because one adapter happens to have an in-memory event object.
        """
        from curnt.models import OverviewNotification

        visibility_seconds = self.default_visibility_seconds
        if isinstance(data, Mapping):
            try:
                visibility_seconds = int(dict(dict(data).get("modules", {})).get("warnings", {}).get("visibility_seconds", visibility_seconds))
            except (TypeError, ValueError, AttributeError):
                visibility_seconds = self.default_visibility_seconds
        # Der kleine gemeinsame Notification-Bereich (Overview/CURNT-Overlay)
        # folgt der fachlichen Aktivität der Warnung und NICHT dem historischen
        # 5-Minuten-Lifecycle der früheren Vollbild-Benachrichtigung.
        # Solange Home Assistant die Warnung als aktiv meldet, bleibt sie hier
        # sichtbar. Die 5-Minuten-Grenze bleibt ausschließlich beim transienten
        # Vollbild-/Event-Notification-Objekt erhalten.
        candidates = []
        for key, entity_id in entities.items():
            if not str(key).startswith("nina_"):
                continue
            entity = states.get(str(entity_id))
            if entity is None or str(entity.state).strip().lower() != "on":
                continue
            raw_stamp = str(entity.last_updated or entity.last_changed or "").strip()
            try:
                stamp = datetime.fromisoformat(raw_stamp.replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=now.tzinfo)
                elif now.tzinfo is not None:
                    stamp = stamp.astimezone(now.tzinfo)
            except (TypeError, ValueError):
                stamp = None
            attrs = entity.attributes if isinstance(entity.attributes, dict) else {}
            headline = " ".join(str(attrs.get("headline") or "Warnung").split()).strip() or "Warnung"
            detail = " ".join(str(attrs.get("recommended_actions") or attrs.get("description") or "Neue Warnung.").split()).strip()
            text = headline if not detail else f"{headline}: {detail}"
            candidates.append((stamp, OverviewNotification(kind="warning", source="NINA", text=text)))
        if not candidates:
            return None
        stamped = [item for item in candidates if item[0] is not None]
        return max(stamped, key=lambda item: item[0])[1] if stamped else candidates[0][1]

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview"):
        values = []
        for entity_key, entity_id in entities.items():
            if not str(entity_key).startswith("nina_"):
                continue
            state = states.get(str(entity_id))
            values.append((str(entity_id), str(state.state if state else ""), repr((state.attributes if state else {}) or {})))
        return ("warnings", *values)

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        if trigger != "warning_state":
            return None
        values = []
        for entity_key, entity_id in entities.items():
            if not str(entity_key).startswith("nina_"):
                continue
            state = states.get(str(entity_id))
            values.append((str(entity_id), str(state.state if state else ""), repr((state.attributes if state else {}) or {})))
        return (trigger, *values)
