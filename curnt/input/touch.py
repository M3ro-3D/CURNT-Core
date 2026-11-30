from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class TouchEvent:
    sensor_id: str
    gesture: str
    action: str


class TouchGestureRecognizer:
    """Entprellt TTP223-Signale und erkennt Tipp, Doppeltipp und Halten."""

    def __init__(self, sensor_id: str, single_action: str, double_action: str,
                 hold_action: str = "none", debounce_ms: int = 80,
                 double_tap_ms: int = 450, hold_ms: int = 1500,
                 hold_feedback_ms: int = 1000, hold_enabled: bool = True,
                 emit: Callable[[TouchEvent], None] | None = None) -> None:
        self.sensor_id = sensor_id
        self.single_action = single_action
        self.double_action = double_action
        self.hold_action = hold_action
        self.debounce_seconds = max(0.02, debounce_ms / 1000)
        self.double_tap_seconds = max(0.1, double_tap_ms / 1000)
        self.hold_seconds = max(0.5, hold_ms / 1000)
        self.hold_feedback_seconds = min(self.hold_seconds, max(0.2, hold_feedback_ms / 1000))
        self.hold_enabled = hold_enabled
        self.emit = emit or (lambda event: None)
        self._last_edge = 0.0
        self._single_timer: threading.Timer | None = None
        self._hold_timer: threading.Timer | None = None
        self._feedback_timer: threading.Timer | None = None
        self._pressed = False
        self._press_started: float | None = None
        self._second_tap = False
        self._hold_emitted = False
        self._feedback_emitted = False
        self._lock = threading.RLock()

    def press(self, now: float | None = None) -> bool:
        stamp = time.monotonic() if now is None else now
        with self._lock:
            if stamp - self._last_edge < self.debounce_seconds:
                return False
            self._last_edge = stamp
            if self._pressed:
                return False
            self._pressed = True
            self._press_started = stamp
            self._hold_emitted = False
            self._feedback_emitted = False
            self._second_tap = self._single_timer is not None
            if self._second_tap and self._single_timer is not None:
                self._single_timer.cancel()
                self._single_timer = None
            if self.hold_enabled:
                self._feedback_timer = self._timer(self.hold_feedback_seconds, self._emit_hold_feedback)
                self._hold_timer = self._timer(self.hold_seconds, self._emit_hold)
            return True

    def release(self, now: float | None = None) -> bool:
        stamp = time.monotonic() if now is None else now
        emit_feedback = False
        emit_hold = False
        emit_double = False
        with self._lock:
            if not self._pressed:
                return False
            started = self._press_started if self._press_started is not None else stamp
            held_seconds = max(0.0, stamp - started)
            self._press_started = None
            self._last_edge = stamp
            self._pressed = False
            self._cancel_hold_timers()

            # Timers provide live feedback while the finger is down, but the
            # gesture decision must never depend on timer-thread scheduling.
            # On a loaded Pi the hold timer may run a few milliseconds late;
            # release() therefore derives the authoritative gesture from the
            # measured monotonic press duration as well.
            if self.hold_enabled and held_seconds >= self.hold_seconds:
                emit_feedback = held_seconds >= self.hold_feedback_seconds and not self._feedback_emitted
                emit_hold = not self._hold_emitted
                self._hold_emitted = True
                self._feedback_emitted = self._feedback_emitted or emit_feedback
                self._second_tap = False
                if self._single_timer is not None:
                    self._single_timer.cancel()
                    self._single_timer = None
            elif self._hold_emitted:
                self._second_tap = False
            elif self._second_tap:
                self._second_tap = False
                emit_double = True
            else:
                self._single_timer = self._timer(self.double_tap_seconds, self._emit_single)

        if emit_feedback:
            self.emit(TouchEvent(self.sensor_id, "hold_feedback", "none"))
        if emit_hold:
            self.emit(TouchEvent(self.sensor_id, "hold", self.hold_action))
        if emit_double:
            self.emit(TouchEvent(self.sensor_id, "double_tap", self.double_action))
        return True

    @staticmethod
    def _timer(seconds: float, callback: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(seconds, callback)
        timer.daemon = True
        timer.start()
        return timer

    def _emit_single(self) -> None:
        with self._lock:
            self._single_timer = None
        self.emit(TouchEvent(self.sensor_id, "single_tap", self.single_action))

    def _emit_hold_feedback(self) -> None:
        with self._lock:
            self._feedback_timer = None
            if not self._pressed or self._hold_emitted or self._feedback_emitted:
                return
            self._feedback_emitted = True
        self.emit(TouchEvent(self.sensor_id, "hold_feedback", "none"))

    def _emit_hold(self) -> None:
        with self._lock:
            self._hold_timer = None
            if not self._pressed:
                return
            self._hold_emitted = True
            self._second_tap = False
            if self._single_timer is not None:
                self._single_timer.cancel()
                self._single_timer = None
        self.emit(TouchEvent(self.sensor_id, "hold", self.hold_action))

    def _cancel_hold_timers(self) -> None:
        for name in ("_hold_timer", "_feedback_timer"):
            timer = getattr(self, name)
            if timer is not None:
                timer.cancel()
                setattr(self, name, None)

    def close(self) -> None:
        with self._lock:
            self._cancel_hold_timers()
            if self._single_timer is not None:
                self._single_timer.cancel()
                self._single_timer = None


class TTP223InputManager:
    """Initialisiert optionale TTP223-Sensoren über gpiozero.Button."""

    def __init__(self, config: dict[str, object], callback: Callable[[TouchEvent, dict[str, object]], None]) -> None:
        self.config = config
        self.callback = callback
        self._buttons: list[object] = []
        self._recognizers: list[TouchGestureRecognizer] = []
        self.available = False

    def start(self) -> None:
        if not bool(self.config.get("enabled", False)):
            return
        sensors = self.config.get("touch_sensors", [])
        if not isinstance(sensors, list):
            return
        try:
            from gpiozero import Button
        except Exception:
            LOG.warning("TTP223 ist konfiguriert, aber gpiozero ist nicht verfügbar.")
            return

        for sensor in sensors:
            if not isinstance(sensor, dict) or not bool(sensor.get("enabled", True)):
                continue
            sensor_id = str(sensor.get("id", "touch"))
            actions = dict(sensor.get("actions", {}))
            feedback = dict(sensor.get("feedback", {}))
            recognizer = TouchGestureRecognizer(
                sensor_id=sensor_id,
                single_action=str(actions.get("single_tap", "context_action")),
                double_action=str(actions.get("double_tap", "show_wifi_qr")),
                hold_action=str(actions.get("hold", "none")),
                debounce_ms=int(sensor.get("debounce_ms", 80)),
                double_tap_ms=int(sensor.get("double_tap_ms", 450)),
                hold_ms=int(sensor.get("hold_ms", 1500)),
                hold_feedback_ms=int(sensor.get("hold_feedback_ms", 1000)),
                hold_enabled=bool(sensor.get("hold_enabled", True)),
                emit=lambda event, feedback=feedback: self.callback(event, feedback),
            )
            active_high = str(sensor.get("active_state", "high")) == "high"
            button = Button(
                int(sensor["gpio"]),
                pull_up=not active_high,
                bounce_time=max(0.02, int(sensor.get("debounce_ms", 80)) / 1000),
            )
            button.when_pressed = recognizer.press
            button.when_released = recognizer.release
            self._buttons.append(button)
            self._recognizers.append(recognizer)
            LOG.info("TTP223 initialisiert: %s auf GPIO %s", sensor_id, sensor["gpio"])
        self.available = bool(self._buttons)

    def simulate(self, sensor_id: str = "main_touch") -> None:
        self.callback(TouchEvent(sensor_id, "single_tap", "context_action"), {"enabled": True, "duration_ms": 300})

    def stop(self) -> None:
        for recognizer in self._recognizers:
            recognizer.close()
        for button in self._buttons:
            try:
                button.close()
            except Exception:
                LOG.exception("TTP223 konnte nicht sauber geschlossen werden.")
        self._buttons.clear()
        self._recognizers.clear()
        self.available = False
