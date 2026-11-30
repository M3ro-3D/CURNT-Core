from __future__ import annotations

from curnt.lighting.base import LightingController


class NoLighting(LightingController):
    kind = "none"

    @property
    def enabled(self) -> bool:
        return False

    def set(self, logical: float) -> None:
        return

    def off(self) -> None:
        return

    def fade_to(self, logical: float, seconds: float = 0.8, start: float = 25.0) -> None:
        return

    def notification_pulse(self, seconds: int = 20, restore_brightness: float | None = None) -> None:
        return

    def touch_feedback(self, duration_ms: int = 300, restore_brightness: float | None = None) -> None:
        return

    def cleanup(self) -> None:
        return
