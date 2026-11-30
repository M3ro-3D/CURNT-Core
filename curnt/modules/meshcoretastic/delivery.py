from __future__ import annotations

LABELS = {
    "pending": "Ausstehend",
    "waiting_contact": "Wartet auf Kontakt",
    "sent": "Gesendet",
    "delivered": "Zugestellt",
    "unconfirmed": "Nicht bestätigt",
    "failed": "Fehlgeschlagen",
}

def delivery_view(protocol_data: dict | None) -> dict[str, object]:
    """Single UI contract for persisted outgoing transport state."""
    pdata = dict(protocol_data or {})
    state = str(pdata.get("delivery_status", "pending") or "pending")
    if state not in LABELS:
        state = "pending"
    attempts = max(0, int(pdata.get("send_attempts", 0) or 0)) if int(pdata.get("attempt_counter_version", 0) or 0) >= 2 else 0
    label = LABELS[state]
    if state == "pending" and attempts:
        label += f" · Versuch {attempts}"
    return {
        "state": state,
        "label": label,
        "attempts": attempts,
        "error": str(pdata.get("last_send_error", "") or ""),
    }
