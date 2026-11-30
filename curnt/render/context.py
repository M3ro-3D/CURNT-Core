from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Hashable, Mapping

from curnt.models import OverviewNotification


class FramePayloadCache:
    """Ephemeral memoization for normalized module payloads within one frame.

    The cache never survives a logical frame and owns no scheduler state. It
    only prevents relevance, ranking and render stages from normalizing the
    same immutable HA snapshot repeatedly.
    """

    def __init__(self) -> None:
        self._values: dict[Hashable, Any] = {}

    def get(self, key: Hashable, factory: Callable[[], Any]) -> Any:
        if key not in self._values:
            self._values[key] = factory()
        return self._values[key]

    def printer(self, states, entities, timezone: str, provider: str, material_entities=()):
        key = ("printer", str(timezone), str(provider), tuple(material_entities or ()))
        def build():
            from curnt.services.data import printer_data
            return printer_data(states, entities, timezone, provider=provider, material_entities=material_entities)
        return self.get(key, build)

    def transport(self, states, entities, *, max_minutes: int, max_items: int, config):
        # Config is read-only for the frame; repr gives a deterministic local
        # key without requiring config objects to be hashable.
        key = ("public_transport", int(max_minutes), int(max_items), repr(dict(config or {})))
        def build():
            from curnt.modules.public_transport.service import build_transport_items
            return build_transport_items(states, entities, max_minutes=max_minutes, max_items=max_items, config=config)
        return self.get(key, build)

    def weather(self, states, entities, now, timezone: str, hourly_forecast=()):
        key = ("weather", str(timezone), tuple(map(repr, tuple(hourly_forecast or ()))))
        def build():
            from curnt.modules.weather import weather_values
            return weather_values(states, entities, now, timezone, hourly_forecast)
        return self.get(key, build)

    def football_lines(self, states, entities, *, include_post=True, include_date=False, timezone_name="UTC"):
        key = ("football_lines", bool(include_post), bool(include_date), str(timezone_name))
        def build():
            from curnt.screens.common import football_lines
            return football_lines(states, entities, include_post=include_post, include_date=include_date, timezone_name=timezone_name)
        return self.get(key, build)


@dataclass(frozen=True)
class RenderContext:
    """Structured per-frame rendering inputs.

    ``entities`` contains only Home Assistant entity IDs. Presentation/runtime
    metadata lives in explicit fields so screen code cannot accidentally treat
    adapter state as an HA entity mapping. The context is ephemeral and is
    built once per logical frame for local, remote and preview rendering.
    """

    entities: Mapping[str, str]
    timezone: str = "Europe/Berlin"
    language: str = "de"
    design: str = "overview"
    module_enabled: Mapping[str, bool] = field(default_factory=dict)
    overview_selected_ids: tuple[str, ...] = ()
    overview_custom_ids: tuple[str, ...] = ()
    overview_notification: OverviewNotification | None = None
    overview_warning_visible: bool = False
    day_show_time: bool = True
    ventilation_config: Mapping[str, Any] = field(default_factory=dict)
    public_transport_config: Mapping[str, Any] = field(default_factory=dict)
    football_config: Mapping[str, Any] = field(default_factory=dict)
    spotify_config: Mapping[str, Any] = field(default_factory=dict)
    curnt_mode_config: Mapping[str, Any] = field(default_factory=dict)
    printer_provider: str = "prusalink"
    printer_display_name: str = "3D-Drucker"
    printer_material_entities: tuple[str, ...] = ()
    weather_hourly_forecast: tuple[Mapping[str, Any], ...] = ()
    active_override: str = ""
    runtime_data: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)
    meshcore_overview_lines: tuple[str, ...] = ()
    meshcore_overview_entries: tuple[Mapping[str, Any], ...] = ()
    touch_sides: tuple[str, ...] = ()
    payloads: FramePayloadCache = field(default_factory=FramePayloadCache, compare=False, repr=False)

    def enabled(self, module_id: str, default: bool = True) -> bool:
        return bool(self.module_enabled.get(str(module_id), default))

    def with_notification(self, notice: OverviewNotification | None) -> "RenderContext":
        from dataclasses import replace

        return replace(self, overview_notification=notice)
