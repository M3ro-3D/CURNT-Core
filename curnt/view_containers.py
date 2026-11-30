from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

DEFAULT_MORNING_WINDOWS = (
    {"start": "00:00", "end": "00:00", "days": [0, 1, 2, 3, 4]},
    {"start": "00:00", "end": "00:00", "days": [5, 6]},
)
DEFAULT_EVENING_WINDOWS = (
    {"start": "00:00", "end": "00:00", "days": [0, 1, 2, 3, 4, 5, 6]},
)


def _parse_hm(value: str) -> tuple[int, int]:
    hh, mm = str(value).split(":", 1)
    return int(hh), int(mm)


def _window_active(window: Mapping[str, Any], now: datetime) -> bool:
    days = [int(day) for day in window.get("days", [])]
    if days and now.weekday() not in days:
        return False
    try:
        sh, sm = _parse_hm(str(window.get("start", "00:00")))
        eh, em = _parse_hm(str(window.get("end", "00:00")))
    except Exception:
        return False
    current = now.hour * 60 + now.minute
    start = sh * 60 + sm
    end = eh * 60 + em
    if start == end:
        return False
    return start <= current < end if start < end else (current >= start or current < end)


@dataclass(frozen=True)
class ViewContainer:
    id: str
    enabled: bool
    priority: int
    max_visible_modules: int
    time_windows: tuple[Mapping[str, Any], ...] = ()
    implicit: bool = False

    def active(self, now: datetime) -> bool:
        if not self.enabled:
            return False
        if self.implicit or not self.time_windows:
            return True
        return any(_window_active(window, now) for window in self.time_windows)


class ViewContainerManager:
    """Presentation containers. They schedule/limit views, never module relevance."""

    def __init__(self, containers: Mapping[str, ViewContainer]) -> None:
        self._containers = dict(containers)

    @classmethod
    def from_config(cls, data: Mapping[str, Any]) -> "ViewContainerManager":
        views = dict(data.get("views", {})) if isinstance(data.get("views", {}), Mapping) else {}

        def cfg(view_id: str) -> dict[str, Any]:
            raw = views.get(view_id, {})
            return dict(raw) if isinstance(raw, Mapping) else {}

        morning = cfg("morning")
        evening = cfg("evening")
        day = cfg("day")

        morning_windows = morning.get("time_windows") or DEFAULT_MORNING_WINDOWS
        evening_windows = evening.get("time_windows") or DEFAULT_EVENING_WINDOWS

        containers = {
            "morning": ViewContainer(
                id="morning",
                enabled=bool(morning.get("enabled", False)),
                priority=int(morning.get("priority", 30)),
                max_visible_modules=max(1, min(6, int(morning.get("max_visible_modules", 3)))),
                time_windows=tuple(item for item in morning_windows if isinstance(item, Mapping)),
            ),
            "day": ViewContainer(
                id="day",
                enabled=bool(day.get("enabled", True)),
                priority=int(day.get("priority", 10)),
                max_visible_modules=max(1, min(6, int(day.get("max_visible_modules", 3)))),
            ),
            "evening": ViewContainer(
                id="evening",
                enabled=bool(evening.get("enabled", False)),
                priority=int(evening.get("priority", 30)),
                max_visible_modules=max(1, min(6, int(evening.get("max_visible_modules", 3)))),
                time_windows=tuple(item for item in evening_windows if isinstance(item, Mapping)),
            ),
            # Internal architecture-only container. CURNT Mode never requires a
            # user-configured report container to remain eligible.
            "curnt": ViewContainer(
                id="curnt", enabled=True, priority=1, max_visible_modules=1, implicit=True,
            ),
        }
        return cls(containers)

    def get(self, view_id: str) -> ViewContainer:
        return self._containers[view_id]

    def active(self, view_id: str, now: datetime) -> bool:
        container = self._containers.get(view_id)
        return bool(container and container.active(now))

    def regular_view(self, now: datetime) -> str:
        # Explicit temporal views win over day. Priority breaks overlaps.
        candidates = [
            self._containers[view_id]
            for view_id in ("morning", "evening")
            if self.active(view_id, now)
        ]
        if candidates:
            return max(candidates, key=lambda item: (item.priority, item.id)).id
        return "day" if self.active("day", now) else "day"
