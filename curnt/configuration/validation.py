from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from curnt.configuration.hardware import ADAPTER_PROFILES, claimed_gpio
from curnt.configuration.migration import CURRENT_CONFIG_VERSION
from curnt.display.profiles import PANEL_PROFILES
from curnt.display.refresh import panel_default_refresh_seconds, panel_minimum_refresh_seconds
from curnt.lighting.factory import VALID_LIGHTING_TYPES
from curnt.lighting.patterns import BASELINE_LED_PATTERNS
from curnt.configuration.schema import SUPPORTED_TOUCH_ACTIONS


@dataclass(frozen=True)
class ConfigIssue:
    level: str
    path: str
    message: str


class ConfigValidationError(ValueError):
    def __init__(self, issues: list[ConfigIssue]):
        self.issues = issues
        text = "; ".join(f"{issue.path}: {issue.message}" for issue in issues if issue.level == "error")
        super().__init__(text or "Ungültige Konfiguration")


def _int(value: Any, path: str, issues: list[ConfigIssue], minimum: int | None = None, maximum: int | None = None) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        issues.append(ConfigIssue("error", path, "muss eine ganze Zahl sein"))
        return None
    if minimum is not None and parsed < minimum:
        issues.append(ConfigIssue("error", path, f"muss mindestens {minimum} sein"))
    if maximum is not None and parsed > maximum:
        issues.append(ConfigIssue("error", path, f"darf höchstens {maximum} sein"))
    return parsed


def validate_config(
    data: dict[str, Any],
    *,
    require_credentials: bool = False,
    validate_display_hardware: bool = True,
) -> list[ConfigIssue]:
    issues: list[ConfigIssue] = []
    version = _int(data.get("config_version", CURRENT_CONFIG_VERSION), "config_version", issues, 1)
    if version and version > CURRENT_CONFIG_VERSION:
        issues.append(ConfigIssue("error", "config_version", "wurde von dieser Programmversion noch nicht unterstützt"))

    timezone = str(dict(data.get("local", {})).get("timezone", "Europe/Berlin"))
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        issues.append(ConfigIssue("error", "local.timezone", "ist keine bekannte IANA-Zeitzone"))

    display = dict(data.get("display", {}))
    adapter_id = str(display.get("adapter", "waveshare_universal_raw_panel_hat"))
    panel_id = str(display.get("panel", "waveshare_7in5_v2"))
    orientation = str(display.get("orientation", "portrait"))
    # Physical panel/adapter validation is meaningful only for hardware owned by
    # this process. Remote nodes advertise their own capabilities and may use a
    # panel that intentionally has no Raspberry-Pi driver on the master (ESP or
    # future Generic Displays). Presentation/config validation must not reject
    # such remote hardware before the existing authenticated frame transport runs.
    if validate_display_hardware:
        if adapter_id not in ADAPTER_PROFILES:
            issues.append(ConfigIssue("error", "display.adapter", "unbekannter Displayadapter"))
        if panel_id not in PANEL_PROFILES:
            issues.append(ConfigIssue("error", "display.panel", "unbekanntes E-Ink-Panel"))
        elif not PANEL_PROFILES[panel_id].driver_ready:
            issues.append(ConfigIssue("warning", "display.panel", "Panelprofil ist vorbereitet, der Raspberry-Pi-Treiber aber noch nicht freigegeben"))
    if orientation not in {"portrait", "landscape"}:
        issues.append(ConfigIssue("error", "display.orientation", "muss portrait oder landscape sein"))
    minimum_refresh = panel_minimum_refresh_seconds(panel_id)
    _int(display.get("refresh_interval_seconds", panel_default_refresh_seconds(panel_id)), "display.refresh_interval_seconds", issues, minimum_refresh, 3600)

    display_design = dict(data.get("display_design", {}))
    design_mode = str(display_design.get("mode", "overview")).strip().lower()
    if design_mode not in {"overview", "curnt"}:
        issues.append(ConfigIssue("error", "display_design.mode", "muss overview oder curnt sein"))

    overview = dict(data.get("overview", {})) if isinstance(data.get("overview", {}), dict) else {}
    overview_refresh_mode = str(overview.get("refresh_mode", "time")).strip().lower()
    if overview_refresh_mode not in {"time", "event", "time_and_event"}:
        issues.append(ConfigIssue("error", "overview.refresh_mode", "muss time, event oder time_and_event sein"))
    overview_edge = str(overview.get("refresh_event_edge", "activation")).strip().lower()
    if overview_edge not in {"activation", "deactivation", "change"}:
        issues.append(ConfigIssue("error", "overview.refresh_event_edge", "muss activation, deactivation oder change sein"))
    if overview_refresh_mode in {"event", "time_and_event"} and not str(overview.get("refresh_event_entity", "")).strip():
        issues.append(ConfigIssue("error", "overview.refresh_event_entity", "wird für ereignisbasierte Overview-Aktualisierung benötigt"))
    if design_mode == "curnt" and bool(overview.get("event_light_enabled", False)) and not str(overview.get("refresh_event_entity", "")).strip():
        issues.append(ConfigIssue("error", "overview.refresh_event_entity", "wird für die Ereignisbeleuchtung benötigt"))
    for key in ("event_light_start", "event_light_end"):
        raw = str(overview.get(key, "06:00" if key.endswith("start") else "23:00") or "").strip()
        try:
            from datetime import time as _time
            _time.fromisoformat(raw)
        except ValueError:
            issues.append(ConfigIssue("error", f"overview.{key}", "muss eine gültige Uhrzeit im Format HH:MM sein"))
    curnt_mode = dict(data.get("curnt_mode", {}))
    try:
        wind_threshold = float(curnt_mode.get("wind_threshold_kmh", 50))
        if wind_threshold < 0 or wind_threshold > 200:
            issues.append(ConfigIssue("error", "curnt_mode.wind_threshold_kmh", "muss zwischen 0 und 200 km/h liegen"))
    except (TypeError, ValueError):
        issues.append(ConfigIssue("error", "curnt_mode.wind_threshold_kmh", "muss eine Zahl sein"))

    modules = dict(data.get("modules", {}))
    spotify_enabled = bool(dict(modules.get("spotify", {})).get("enabled", False))
    if spotify_enabled:
        spotify = dict(data.get("spotify", {}))
        if not str(spotify.get("source", "")).strip() and str(spotify.get("provider", "spotify")) in {"spotify", "spotify_direct"}:
            issues.append(ConfigIssue("warning", "spotify.source", "bitte eine Wiedergabequelle auswählen oder ausdrücklich alle Räume zulassen"))


    wifi_qr = dict(data.get("wifi_qr", {}))
    if bool(wifi_qr.get("enabled", False)):
        ssid = str(wifi_qr.get("ssid", "")).strip()
        security = str(wifi_qr.get("security", "WPA")).upper()
        if not ssid:
            issues.append(ConfigIssue("error", "wifi_qr.ssid", "darf bei aktiviertem WLAN-QR-Code nicht leer sein"))
        if security not in {"WPA", "WEP", "OPEN"}:
            issues.append(ConfigIssue("error", "wifi_qr.security", "muss WPA, WEP oder OPEN sein"))
        if security != "OPEN" and not str(wifi_qr.get("password", "")):
            issues.append(ConfigIssue("error", "wifi_qr.password", "wird für ein geschütztes WLAN benötigt"))
        try:
            qr_seconds = int(wifi_qr.get("visibility_seconds", 180))
            if qr_seconds < 180 or qr_seconds > 300:
                issues.append(ConfigIssue("error", "wifi_qr.visibility_seconds", "muss zwischen 180 und 300 Sekunden liegen"))
        except (TypeError, ValueError):
            issues.append(ConfigIssue("error", "wifi_qr.visibility_seconds", "muss zwischen 180 und 300 Sekunden liegen"))

    lighting = dict(data.get("backlight", {}))
    lighting_type = str(lighting.get("type", "none"))
    if lighting_type not in VALID_LIGHTING_TYPES:
        issues.append(ConfigIssue("error", "backlight.type", "muss none, cob, ws2812 oder sk6812 sein"))
    if lighting_type in {"cob", "ws2812", "sk6812"}:
        _int(lighting.get("gpio", 13 if lighting_type == "cob" else 12), "backlight.gpio", issues, 0, 27)
    if lighting_type in {"ws2812", "sk6812"}:
        _int(lighting.get("led_count", 60), "backlight.led_count", issues, 1, 1000)
        if str(lighting.get("pixel_order", "RGBWW")) not in {"RGB", "GRB", "RGBW", "GRBW", "RGBWW"}:
            issues.append(ConfigIssue("error", "backlight.pixel_order", "nicht unterstützte Pixelreihenfolge"))
        pattern = str(lighting.get("baseline_led_pattern", "all") or "all").strip().lower()
        if pattern not in BASELINE_LED_PATTERNS:
            issues.append(ConfigIssue("error", "backlight.baseline_led_pattern", "muss all, alternate, corners oder middle sein"))
    input_config = dict(data.get("input", {}))
    sensors = input_config.get("touch_sensors", [])
    if not isinstance(sensors, list):
        issues.append(ConfigIssue("error", "input.touch_sensors", "muss eine Liste sein"))
    else:
        ids: set[str] = set()
        for index, sensor in enumerate(sensors):
            path = f"input.touch_sensors[{index}]"
            if not isinstance(sensor, dict):
                issues.append(ConfigIssue("error", path, "muss ein Objekt sein"))
                continue
            sensor_id = str(sensor.get("id", "")).strip()
            if not sensor_id:
                issues.append(ConfigIssue("error", f"{path}.id", "darf nicht leer sein"))
            elif sensor_id in ids:
                issues.append(ConfigIssue("error", f"{path}.id", "muss eindeutig sein"))
            ids.add(sensor_id)
            if str(sensor.get("type", "ttp223")) != "ttp223":
                issues.append(ConfigIssue("error", f"{path}.type", "derzeit wird nur ttp223 unterstützt"))
            _int(sensor.get("gpio"), f"{path}.gpio", issues, 0, 27)
            _int(sensor.get("debounce_ms", 80), f"{path}.debounce_ms", issues, 10, 2000)
            _int(sensor.get("double_tap_ms", 450), f"{path}.double_tap_ms", issues, 100, 2000)
            _int(sensor.get("hold_ms", 1500), f"{path}.hold_ms", issues, 500, 5000)
            _int(sensor.get("hold_feedback_ms", 1000), f"{path}.hold_feedback_ms", issues, 200, 5000)
            try:
                if int(sensor.get("hold_feedback_ms", 1000)) > int(sensor.get("hold_ms", 1500)):
                    issues.append(ConfigIssue("error", f"{path}.hold_feedback_ms", "muss spätestens mit der Haltezeit erreicht sein"))
            except (TypeError, ValueError):
                pass
            if str(sensor.get("active_state", "high")) not in {"high", "low"}:
                issues.append(ConfigIssue("error", f"{path}.active_state", "muss high oder low sein"))
            actions = sensor.get("actions", {})
            if isinstance(actions, dict):
                defaults = {"single_tap": "context_action", "double_tap": "show_wifi_qr", "hold": "none"}
                for action_name in ("single_tap", "double_tap", "hold"):
                    action = str(actions.get(action_name, defaults[action_name]))
                    if action not in SUPPORTED_TOUCH_ACTIONS:
                        issues.append(ConfigIssue("error", f"{path}.actions.{action_name}", "unbekannte Touchaktion"))

    for pin, owners in sorted(claimed_gpio(data).items()):
        if len(owners) > 1:
            issues.append(ConfigIssue("error", f"hardware.gpio.{pin}", "GPIO-Konflikt: " + ", ".join(owners)))

    if require_credentials:
        from curnt.features import home_assistant_enabled
        if not home_assistant_enabled(data):
            return issues
        ha = dict(data.get("home_assistant", {}))
        if not str(ha.get("url", "")).strip():
            issues.append(ConfigIssue("error", "home_assistant.url", "fehlt"))
        if not str(ha.get("token", "")).strip():
            issues.append(ConfigIssue("error", "home_assistant.token", "fehlt"))

    return issues


def raise_for_errors(issues: list[ConfigIssue]) -> None:
    errors = [issue for issue in issues if issue.level == "error"]
    if errors:
        raise ConfigValidationError(errors)
