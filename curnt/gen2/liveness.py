from __future__ import annotations

# A tiny authenticated HELLO is the regular liveness signal. It carries only
# identity/version/revisions/current-frame metadata; no HA state or render data.
HELLO_INTERVAL_SECONDS = 60

# Three missed HELLO opportunities plus 30 s scheduling/network tolerance.
OFFLINE_AFTER_SECONDS = 210

# ESP e-paper nodes may legitimately spend tens of seconds inside a full
# tri-color refresh. Their liveness grace is deliberately longer so a healthy
# display is not shown offline while its node-owned hardware worker is busy.
ESP32_OFFLINE_AFTER_SECONDS = 420


def member_liveness_threshold(member) -> float:
    """Return the hardware-aware UI liveness grace for a cluster member."""
    caps = dict(getattr(member, "capabilities", {}) or {})
    system_caps = dict(caps.get("system", {}) or {}) if isinstance(caps.get("system", {}), dict) else {}
    return float(ESP32_OFFLINE_AFTER_SECONDS if str(system_caps.get("platform", "")).lower() == "esp32" else OFFLINE_AFTER_SECONDS)


def member_ui_reachability(member, *, now: float | None = None) -> str:
    """Single presentation truth for Start and CURNT-Verbund.

    Recent authenticated communication wins over a stale cached reachability flag.
    This prevents two web views from disagreeing while the node is inside its
    hardware-specific liveness grace period.
    """
    import time as _time
    current = float(_time.time() if now is None else now)
    last = float(getattr(member, "last_authenticated_contact", 0.0) or 0.0)
    if last > 0:
        return "reachable" if current - last <= member_liveness_threshold(member) else "unreachable"
    state = str(getattr(member, "reachable", "unknown") or "unknown").strip().lower()
    return state if state in {"reachable", "unreachable", "unknown"} else "unknown"
