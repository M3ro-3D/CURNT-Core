from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from curnt.models import EntityState
from curnt.modules.base import ModuleSettings
from curnt.services.data import daily_min_max, hourly_values, min_max_between, number, rain_summary


class WeatherModule:
    id = "weather"
    entity_keys = (
        "temperature", "outside_temperature", "indoor_temperature", "temperature_today_min", "temperature_today_max",
        "temperature_tomorrow_min", "temperature_tomorrow_max",
        "precipitation", "precipitation_probability", "weather_forecast", "wind_speed", "wind_gusts",
    )
    entity_prefixes: tuple[str, ...] = ()
    default_visibility_seconds = 30

    def settings(self, config: Mapping[str, object]) -> ModuleSettings:
        values = dict(config)
        values.setdefault("visibility_seconds", self.default_visibility_seconds)
        return ModuleSettings.from_mapping(values)

    def overview_has_content(self, states, entities: Mapping[str, object], *, view: str, now: datetime, render_context=None) -> bool:
        # Weather is CURNT's stable Overview base. Missing individual values are
        # rendered by the weather screen itself and therefore must not evict the
        # module from a configured slot.
        return True

    def visible_fingerprint(self, states, entities: Mapping[str, object], *, display_design="overview", kind="weather"):
        values = []
        rounded_keys = {"outside_temperature", "temperature", "temperature_today_min", "temperature_today_max", "indoor_temperature"}
        for key in (
            "outside_temperature", "temperature", "temperature_today_min", "temperature_today_max",
            "temperature_tomorrow_min", "temperature_tomorrow_max",
            "precipitation", "precipitation_probability", "wind_speed", "wind_gusts", "indoor_temperature",
        ):
            entity_id = str(entities.get(key, "")).strip()
            state = states.get(entity_id) if entity_id else None
            value = str(state.state if state else "")
            if display_design == "curnt" and key in rounded_keys:
                try:
                    value = str(int(round(float(value.replace(",", ".")))))
                except Exception:
                    pass
            values.append(value)
        return (str(kind), display_design, *values)

    def configured_trigger_fingerprint(self, trigger: str, states, entities: Mapping[str, object], *, display_design="overview"):
        def state_value(name: str) -> str:
            entity_id = str(entities.get(name, "")).strip()
            state = states.get(entity_id) if entity_id else None
            return str(state.state if state else "")

        if trigger == "temperature":
            entity_id = str(entities.get("outside_temperature") or entities.get("temperature") or "").strip()
            state = states.get(entity_id) if entity_id else None
            raw = str(state.state if state else "").strip()
            try:
                visible = f"{float(raw):.0f}"
            except (TypeError, ValueError):
                visible = raw.lower() if raw.lower() not in {"unknown", "unavailable", "none"} else ""
            return (trigger, visible)
        if trigger == "weather_statement":
            names = ("precipitation", "precipitation_probability", "wind_speed", "wind_gusts",
                     "temperature_today_min", "temperature_today_max", "temperature_tomorrow_min", "temperature_tomorrow_max")
            return (trigger, *(state_value(name) for name in names))
        if trigger == "ventilation":
            names = ("indoor_temperature", "outside_temperature", "temperature", "precipitation_probability", "wind_speed", "wind_gusts")
            return (trigger, *(state_value(name) for name in names))
        return None


def weather_values(
    states: Mapping[str, EntityState],
    entities: Mapping[str, Any],
    now: datetime,
    timezone_name: str = "UTC",
    hourly_forecast: tuple[Mapping[str, Any], ...] | list[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Liefert normalisierte Wetterwerte ohne Lüftungsentscheidung."""
    # Live outdoor temperature may come from a precise local sensor. The forecast
    # entity remains authoritative for hourly forecast/min-max. Configurations
    # without a dedicated outside_temperature use the forecast entity's live state.
    outside = number(states, entities.get("outside_temperature") or entities.get("temperature"))
    inside = number(states, entities.get("indoor_temperature"))
    wind = number(states, entities.get("wind_speed"))
    rain_probability = number(states, entities.get("precipitation_probability"))
    timezone = str(timezone_name or "UTC")

    temperature_entity = states.get(str(entities.get("temperature", "")))
    temperature_id = str(entities.get("temperature", ""))
    today_min_id = str(entities.get("temperature_today_min", ""))
    today_max_id = str(entities.get("temperature_today_max", ""))
    tomorrow_min_id = str(entities.get("temperature_tomorrow_min", ""))
    tomorrow_max_id = str(entities.get("temperature_tomorrow_max", ""))

    def forecast_or_state(entity_id: str, target_date, start_hour: int = 6, end_hour: int = 22):
        entity = states.get(entity_id) if entity_id else None
        if entity is not None and isinstance(entity.attributes.get("data"), list):
            low, high = daily_min_max(entity, target_date, timezone, start_hour=start_hour, end_hour=end_hour)
            if low is not None and high is not None:
                return low, high
        if entity_id and entity_id == temperature_id:
            return None, None
        value = number(states, entity_id)
        return value, value

    local_now = now.astimezone(ZoneInfo(timezone)) if now.tzinfo is not None else now.replace(tzinfo=ZoneInfo(timezone))
    today_low, _ = forecast_or_state(today_min_id, local_now.date())
    _, today_high = forecast_or_state(today_max_id, local_now.date())
    tomorrow_date = local_now.date() + timedelta(days=1)
    tomorrow_low, _ = forecast_or_state(tomorrow_min_id, tomorrow_date)
    _, tomorrow_high = forecast_or_state(tomorrow_max_id, tomorrow_date)

    # Ab 20:00 zeigt Min/Max die bevorstehende Nacht bis 06:00 Uhr. Zwischen
    # Mitternacht und 05:59 bleibt dasselbe Nachtfenster (seit 20:00 des
    # Vortags) maßgeblich. So endet die Temperaturbetrachtung nicht künstlich
    # am Kalenderwechsel und aktuelle/min/max konvergieren abends nicht.
    night_window = local_now.hour >= 20 or local_now.hour < 6
    if night_window:
        night_start_date = local_now.date() if local_now.hour >= 20 else local_now.date() - timedelta(days=1)
        night_start = datetime.combine(night_start_date, datetime.min.time(), tzinfo=local_now.tzinfo).replace(hour=20)
        night_end = night_start + timedelta(hours=10)
        night_low, night_high = min_max_between(temperature_entity, night_start, night_end, timezone)
        if night_low is not None and night_high is not None:
            today_low, today_high = night_low, night_high

    if today_low is None or today_high is None:
        calculated_low, calculated_high = daily_min_max(
            temperature_entity, now.date(), timezone, start_hour=6, end_hour=22,
        )
        today_low = calculated_low if today_low is None else today_low
        today_high = calculated_high if today_high is None else today_high

    if tomorrow_low is None or tomorrow_high is None:
        calculated_low, calculated_high = daily_min_max(
            temperature_entity, tomorrow_date, timezone, start_hour=6, end_hour=22,
        )
        tomorrow_low = calculated_low if tomorrow_low is None else tomorrow_low
        tomorrow_high = calculated_high if tomorrow_high is None else tomorrow_high

    rain_today = rain_summary(
        states, entities.get("precipitation_probability"), entities.get("precipitation"),
        now, timezone, target_date=now.date(), condition_values=hourly_forecast,
    )
    rain_tomorrow = rain_summary(
        states, entities.get("precipitation_probability"), entities.get("precipitation"),
        now, timezone, target_date=tomorrow_date, condition_values=hourly_forecast,
    )

    return {
        "outside": outside,
        "inside": inside,
        "low": today_low,
        "high": today_high,
        "tomorrow_low": tomorrow_low,
        "tomorrow_high": tomorrow_high,
        "wind": wind,
        "gusts": number(states, entities.get("wind_gusts")),
        "rain_probability": rain_probability,
        "rain": rain_today,
        "rain_today": rain_today,
        "rain_tomorrow": rain_tomorrow,
        "temperature_forecast": hourly_values(temperature_entity, timezone),
        "wind_forecast": hourly_values(states.get(str(entities.get("wind_speed", ""))), timezone),
        "precipitation_forecast": hourly_values(
            states.get(str(entities.get("precipitation_probability", ""))), timezone,
        ),
    }
