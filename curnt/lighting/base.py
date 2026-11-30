from __future__ import annotations

from abc import ABC, abstractmethod


class LightingController(ABC):
    """Hardwareunabhängige Schnittstelle für die optionale Rahmenbeleuchtung."""

    kind = "none"
    supports_color = False
    supports_effects = False

    @property
    @abstractmethod
    def enabled(self) -> bool: ...

    @abstractmethod
    def set(self, logical: float) -> None: ...

    @abstractmethod
    def off(self) -> None: ...

    @abstractmethod
    def fade_to(self, logical: float, seconds: float = 0.8, start: float = 25.0) -> None: ...

    @abstractmethod
    def notification_pulse(self, seconds: int = 20, restore_brightness: float | None = None) -> None: ...

    def touch_feedback(self, duration_ms: int = 300, restore_brightness: float | None = None) -> None:
        """Kurzes optisches Feedback für Touch-Eingaben."""
        self.notification_pulse(max(1, int(round(duration_ms / 1000))), restore_brightness)

    @abstractmethod
    def cleanup(self) -> None: ...
