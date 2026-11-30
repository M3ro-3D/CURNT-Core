from __future__ import annotations

from typing import Any

from curnt.hardware.platform import supports_local_pi_hardware


def normalize_initial_hardware(hardware: dict[str, Any], requested_role: str) -> tuple[dict[str, Any], str]:
    result = dict(hardware)
    role = str(requested_role or "master").strip().lower() or "master"
    if supports_local_pi_hardware():
        return result, role
    result["local_display_enabled"] = False
    result["lighting"] = "none"
    result["touch_count"] = 0
    if role == "satellite":
        raise ValueError("Debian x86_64 wird als headless CURNT-Master betrieben, nicht als Display-Satellite.")
    return result, role


def normalize_web_hardware(local_display_enabled: bool, lighting: str, touch_count: int) -> tuple[bool, str, int]:
    if supports_local_pi_hardware():
        return local_display_enabled, lighting, touch_count
    return False, "none", 0
