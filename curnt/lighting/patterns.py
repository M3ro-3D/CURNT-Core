from __future__ import annotations

from typing import Any

BASELINE_LED_PATTERNS = ("all", "alternate", "corners", "middle")


def normalize_baseline_led_pattern(value: Any) -> str:
    pattern = str(value or "").strip().lower()
    if pattern in BASELINE_LED_PATTERNS:
        return pattern
    return "all"
