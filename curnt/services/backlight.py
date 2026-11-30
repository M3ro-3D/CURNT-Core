from __future__ import annotations

import logging
import math
import threading
import time
from datetime import time as clock_time

LOG = logging.getLogger(__name__)


def parse_time(value: str) -> clock_time:
    hour, minute = map(int, value.split(":"))
    return clock_time(hour, minute)


class Backlight:
    def __init__(
        self,
        enabled: bool,
        gpio: int,
        frequency_hz: int,
        logical_brightness: float,
        minimum_pwm_percent: float,
    ) -> None:
        self.enabled = enabled
        self.gpio = gpio
        self.frequency_hz = frequency_hz
        self.logical_brightness = logical_brightness
        self.minimum_pwm_percent = minimum_pwm_percent

        self._pwm = None
        self._lock = threading.Lock()

        if enabled:
            try:
                from gpiozero import PWMLED

                self._pwm = PWMLED(
                    gpio,
                    frequency=frequency_hz,
                    initial_value=0,
                )

                LOG.info(
                    "Frontlicht initialisiert: GPIO=%d, Frequenz=%d Hz",
                    gpio,
                    frequency_hz,
                )

            except Exception:
                LOG.exception(
                    "Frontlicht konnte nicht initialisiert werden"
                )
                self.enabled = False
                self._pwm = None

    def _map(self, logical: float) -> float:
        logical = max(0.0, min(100.0, logical))

        if logical <= 0:
            return 0.0

        gamma = (logical / 100.0) ** 2.2

        pwm_percent = self.minimum_pwm_percent + (
            100.0 - self.minimum_pwm_percent
        ) * gamma

        return max(0.0, min(1.0, pwm_percent / 100.0))

    def set(self, logical: float) -> None:
        if not self.enabled or self._pwm is None:
            return

        with self._lock:
            self._pwm.value = self._map(logical)

    def off(self) -> None:
        self.set(0)

    def fade_to(
        self,
        logical: float,
        seconds: float = 0.8,
        start: float = 25.0,
    ) -> None:
        if not self.enabled:
            return

        logical = max(0.0, min(100.0, logical))
        start = max(0.0, min(start, logical))

        steps = max(1, int(seconds * 25))

        for step in range(steps + 1):
            value = start + (logical - start) * step / steps
            self.set(value)
            time.sleep(seconds / steps)

    def notification_pulse(
        self,
        seconds: int = 20,
        restore_brightness: float | None = None,
    ) -> None:
        if not self.enabled:
            return

        restore = (
            self.logical_brightness
            if restore_brightness is None
            else max(0.0, min(100.0, restore_brightness))
        )

        pulse_brightness = max(
            1.0,
            min(100.0, self.logical_brightness),
        )

        def worker() -> None:
            end = time.monotonic() + seconds

            while time.monotonic() < end:
                phase = (
                    time.monotonic() * 2.2
                ) % (2 * math.pi)

                minimum = min(15.0, pulse_brightness)

                value = minimum + (
                    pulse_brightness - minimum
                ) * (
                    (math.sin(phase) + 1) / 2
                )

                self.set(value)
                time.sleep(0.08)

            self.set(restore)

        threading.Thread(
            target=worker,
            name="backlight-pulse",
            daemon=True,
        ).start()


    def touch_feedback(
        self,
        duration_ms: int = 300,
        restore_brightness: float | None = None,
    ) -> None:
        if not self.enabled:
            return
        restore = self.logical_brightness if restore_brightness is None else max(0.0, min(100.0, restore_brightness))
        duration = max(0.05, min(2.0, duration_ms / 1000))

        def worker() -> None:
            self.set(max(20.0, self.logical_brightness))
            time.sleep(duration)
            self.set(restore)

        threading.Thread(target=worker, name="backlight-touch", daemon=True).start()

    def cleanup(self) -> None:
        if self._pwm is None:
            return

        try:
            self._pwm.off()
            self._pwm.close()
        finally:
            self._pwm = None
