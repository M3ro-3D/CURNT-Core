from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Mapping


@dataclass(frozen=True)
class VentilationCriteria:
    minimum_temperature_difference: float = 1.0
    maximum_wind_speed: float = 50.0
    maximum_rain_probability: float = 70.0
    consider_rain: bool = False
    forecast_hours: int = 36

    @classmethod
    def from_mapping(cls, value: Mapping[str, object] | None) -> "VentilationCriteria":
        data = value or {}
        return cls(
            minimum_temperature_difference=max(0.0, float(data.get("minimum_temperature_difference", 1.0))),
            maximum_wind_speed=max(0.0, float(data.get("maximum_wind_speed", 50.0))),
            maximum_rain_probability=min(100.0, max(0.0, float(data.get("maximum_rain_probability", 70.0)))),
            consider_rain=bool(data.get("consider_rain", False)),
            forecast_hours=max(1, min(168, int(data.get("forecast_hours", 36)))),
        )


@dataclass(frozen=True)
class VentilationRecommendation:
    """One semantic recommendation shared by Overview and CURNT renderers.

    `kind` is one of:
      - current: ventilating is useful now
      - until: useful now, expected to stop at `when`
      - from: not useful now, expected to become useful at `when`
      - none: forecast exists, but no suitable window was found
    """

    kind: str
    when: datetime | None = None


def _hour_value(values: list[tuple[datetime, float]], target: datetime) -> float | None:
    for when, value in values:
        if when.date() == target.date() and when.hour == target.hour:
            return value
    return None


def _suitable(indoor: float, outdoor: float | None, wind: float | None,
              rain: float | None, criteria: VentilationCriteria) -> bool:
    if outdoor is None or indoor - outdoor < criteria.minimum_temperature_difference:
        return False
    if wind is not None and wind > criteria.maximum_wind_speed:
        return False
    if criteria.consider_rain and rain is not None and rain > criteria.maximum_rain_probability:
        return False
    return True


def ventilation_recommendation(
    weather: Mapping[str, Any],
    now: datetime,
    criteria: VentilationCriteria,
) -> VentilationRecommendation | None:
    """Calculate the ventilation recommendation exactly once.

    Renderers must format this semantic result instead of independently
    interpreting forecast text. This keeps Overview and CURNT Mode consistent.
    """
    indoor = weather.get("inside")
    if indoor is None:
        return None

    temperatures = sorted(weather.get("temperature_forecast") or [], key=lambda item: item[0])
    winds = weather.get("wind_forecast") or []
    rain = weather.get("precipitation_forecast") or []
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    search_start = current_hour + timedelta(hours=1)
    search_end = current_hour + timedelta(hours=criteria.forecast_hours)

    # If the complete forecast horizon remains below 19 °C, CURNT adds no
    # useful timing advice: ventilation is possible throughout the period and
    # the user can choose the moment without a dedicated recommendation.
    forecast_window = [
        (when, float(outdoor))
        for when, outdoor in temperatures
        if search_start <= when <= search_end
    ]
    forecast_hours_present = {
        when.replace(minute=0, second=0, microsecond=0)
        for when, _ in forecast_window
    }
    forecast_covers_horizon = bool(
        len(forecast_hours_present) >= criteria.forecast_hours
        and min(forecast_hours_present) <= search_start
        and max(forecast_hours_present) >= search_end
    )
    if forecast_covers_horizon and all(outdoor < 19.0 for _, outdoor in forecast_window):
        return None

    current_ok = _suitable(
        float(indoor),
        weather.get("outside"),
        weather.get("wind"),
        weather.get("rain_probability"),
        criteria,
    )

    if current_ok:
        if not temperatures:
            return VentilationRecommendation("current")
        for when, outdoor in temperatures:
            if when < search_start:
                continue
            if when > search_end:
                break
            if not _suitable(
                float(indoor),
                outdoor,
                _hour_value(winds, when),
                _hour_value(rain, when),
                criteria,
            ):
                return VentilationRecommendation("until", when)
        # Forecast horizon reached while still suitable: never invent an end.
        return VentilationRecommendation("current")

    for when, outdoor in temperatures:
        if when < search_start:
            continue
        if when > search_end:
            break
        if _suitable(
            float(indoor),
            outdoor,
            _hour_value(winds, when),
            _hour_value(rain, when),
            criteria,
        ):
            return VentilationRecommendation("from", when)

    if temperatures:
        return VentilationRecommendation("none")
    return None


def ventilation_hint(weather: Mapping[str, Any], now: datetime,
                     criteria: VentilationCriteria) -> str | None:
    """Overview wording derived from the shared semantic recommendation."""
    recommendation = ventilation_recommendation(weather, now, criteria)
    if recommendation is None:
        return None
    if recommendation.kind == "current":
        return "Lüften ist aktuell sinnvoll."
    if recommendation.kind == "until" and recommendation.when is not None:
        return f"Lüften bis {recommendation.when:%H:%M} Uhr sinnvoll."
    if recommendation.kind == "from" and recommendation.when is not None:
        when = recommendation.when
        if when.date() == now.date():
            return f"Lüften heute ab {when:%H:%M} Uhr."
        if when.date() == now.date() + timedelta(days=1):
            return f"Lüften morgen ab {when:%H:%M} Uhr."
        weekdays = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
        return f"Lüften ab {weekdays[when.weekday()]} {when:%H:%M} Uhr."
    if recommendation.kind == "none":
        return f"In den nächsten {criteria.forecast_hours} Std. kein Lüftungsfenster."
    return None


def ventilation_compact(weather: Mapping[str, Any], now: datetime,
                        criteria: VentilationCriteria) -> tuple[str, bool] | None:
    """CURNT wording from the same recommendation as Overview.

    bool=True means strike the word 'Lüften.'.
    """
    recommendation = ventilation_recommendation(weather, now, criteria)
    if recommendation is None:
        return None
    if recommendation.kind == "current":
        return ("Lüften.", False)
    if recommendation.kind == "until" and recommendation.when is not None:
        return (f"Lüften bis {recommendation.when:%H}", False)
    if recommendation.kind == "from" and recommendation.when is not None:
        when = recommendation.when
        if when.date() == now.date():
            return (f"Lüften ab {when:%H}", False)
        weekday = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[when.weekday()]
        return (f"Lüften ab {weekday} {when:%H}", False)
    if recommendation.kind == "none":
        return ("Lüften.", True)
    return None
