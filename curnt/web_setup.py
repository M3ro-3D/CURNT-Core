from __future__ import annotations
from curnt.ha_connection import fetch_states, fetch_states_with_registry
from curnt.web_entity_config import printer_configuration_lines, PRINTER_FIELDS
from curnt.module_policy import curnt_screen_refresh_triggers, intrinsic_refresh_minutes, module_conditions, refresh_minutes as module_refresh_minutes, refresh_triggers as module_refresh_triggers
import base64
import html
import hmac
import json
import os
import re
import socket
import tempfile
import time
import tomllib
import urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones
from curnt.configuration.migration import migrate_config
from curnt.configuration.validation import raise_for_errors, validate_config
from curnt.web_auth import LoginRateLimiter, SessionStore, load_auth, verify_password, write_auth
from curnt.integrations.home_assistant.discovery import DiscoveryResult, analyze_states, search_entities, validate_entity_reference, printer_device_groups
from curnt.modules.public_transport.setup_assistant import TransportSetupAnalysis, analyze_transport_states
from curnt.hardware.system_probe import SystemProbe
from curnt.hardware.platform_policy import normalize_initial_hardware, normalize_web_hardware
from curnt.module_sdk.registry import ModuleRegistry
from curnt.module_sdk.config_store import load_module_configs, replace_module_config
from curnt.modules.registry import builtin_modules, module_definition
from curnt.module_outputs import builtin_output_capabilities, configured_outputs
from curnt.gen2.discovery import discover_devices
from curnt.gen2.state import Generation2Store, ClusterState, ClusterMember, hardware_from_config, normalize_lighting_segments
from curnt.gen2.config_partition import display_config_from_effective, global_toml_only
from curnt.presentation_runtime import view_schedule_from_config
from curnt.version import VERSION
from curnt.display.refresh import configured_refresh_seconds, panel_default_refresh_seconds, panel_minimum_refresh_seconds
from curnt.web_setup_cache import load_ha_runtime_status, save_ha_entity_cache, load_ha_entity_cache
from curnt.time_windows import DEFAULT_NIGHT_END
from curnt.lighting.patterns import BASELINE_LED_PATTERNS, normalize_baseline_led_pattern
from curnt.atomic_io import atomic_write_json, atomic_write_text
from curnt.web_setup_assets import (
    EN_REPLACEMENTS, SORA_CSS, CITY_REGISTRY, MODULES,
    REFRESH_TRIGGER_LABELS, WEATHER_FIELDS,
)
CONFIG_PATH = Path(os.environ.get("CURNT_PRIVATE_CONFIG", "/opt/curnt/private/config.toml"))
HOST = os.environ.get("CURNT_CONFIG_HOST", "0.0.0.0")
PORT = int(os.environ.get("CURNT_CONFIG_PORT", "8080"))
AUTH_PATH = Path(os.environ.get("CURNT_WEB_AUTH", str(CONFIG_PATH.with_name("web_auth.toml"))))
SESSIONS = SessionStore()
LOGIN_LIMITER = LoginRateLimiter()
MODULE_REGISTRY_PATH = CONFIG_PATH.parent / "modules"
CLUSTER_PATH = CONFIG_PATH.parent / "cluster.json"
SETUP_COMPLETE_PATH = CONFIG_PATH.with_name("setup_complete")
SETUP_STATE_PATH = CONFIG_PATH.with_name("setup_state.json")
def _browser_display_preview(mode: str, data: dict | None = None, states_raw: list[dict] | None = None, view: str = "day", force_module: str | None = None, battery_percent: float | None = None) -> str:
    """Render the browser preview through the shared preview renderer."""
    from curnt.web_preview import render_browser_preview
    preview_data = dict(data or read_private())
    # Module-owned runtime facts (currently MeshCoreTastic's recent-message state)
    # need the same private runtime context in browser preview as in App runtime.
    # This is presentation input only; preview never writes to the physical panel.
    preview_data.setdefault("_private_dir", str(CONFIG_PATH.parent))
    preview_states = states_raw if states_raw is not None else load_ha_entity_cache()[0]
    from curnt.services.spotify_runtime import read_snapshot
    spotify_snapshot = read_snapshot(CONFIG_PATH.parent)
    native = spotify_snapshot.get("entity")
    if native:
        preview_states = [item for item in preview_states if item.get("entity_id") != native["entity_id"]] + [native]
    from curnt.services.prusa_runtime import read_snapshot as prusa_snapshot
    preview_states = list(preview_states) + prusa_snapshot(CONFIG_PATH.parent)
    from curnt.services.music_display_state import web_states
    preview_states = web_states(CONFIG_PATH.parent, preview_states, preview_data, spotify_snapshot=spotify_snapshot)
    manifests = {item.id: item for item in ModuleRegistry(MODULE_REGISTRY_PATH).list()}
    custom_configs = load_module_configs(preview_data)
    return render_browser_preview(mode, preview_data, preview_states, view, force_module, custom_manifests=manifests, custom_configs=custom_configs, battery_percent=battery_percent)
from curnt.system_time import request_system_timezone as _queue_system_timezone
def request_system_timezone(timezone_name: str) -> None:
    _queue_system_timezone(timezone_name, CONFIG_PATH)
def setup_complete() -> bool:
    return SETUP_COMPLETE_PATH.exists()
def load_setup_state() -> dict:
    if not SETUP_STATE_PATH.exists():
        return {}
    try:
        value = json.loads(SETUP_STATE_PATH.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}
def save_setup_state(state: dict) -> None:
    atomic_write_json(SETUP_STATE_PATH, state, mode=0o600, preserve_owner=True)

def _setup_quote(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'

def write_setup_configuration(state: dict) -> None:
    from curnt.edition import is_core
    if is_core():
        state = {**state, "multi_role": "master", "hardware": {"local_display_enabled": False, "lighting": "none", "touch_count": 0}, "modules": [], "module_settings": {}, "display": {}}
    hardware = dict(state.get("hardware", {}))
    access = dict(state.get("access", {}))
    modules = set(state.get("modules", []))
    module_settings = dict(state.get("module_settings", {}))
    display = dict(state.get("display", {}))
    hardware, requested_role = normalize_initial_hardware(hardware, str(state.get("multi_role", "master")))
    panel = str(hardware.get("panel", "")).strip() or ("waveshare_7in5_v2" if not bool(hardware.get("local_display_enabled", True)) else "")
    if panel not in {"waveshare_7in5_v2", "waveshare_7in5b_v1", "waveshare_7in5b_v2", "waveshare_7in5b_v3_bwr", "gooddisplay_gdey075t7"}:
        raise ValueError("Bitte ein E-Ink-Panel auswählen.")
    lines = [
        "config_version = 6", "schema_generation = 2", "",
        "[device]", f"name = {_setup_quote(state.get('device_name', 'CURNT'))}", f"room = {_setup_quote(state.get('device_room', ''))}", "",
        "[local]", f"timezone = {_setup_quote(access.get('timezone', 'Europe/Berlin'))}", f"language = {_setup_quote(state.get('language', 'de'))}", "",
        "[features]", f"home_assistant = {str(str(state.get('installation_profile', 'home_assistant')) == 'home_assistant').lower()}", "",
        "[home_assistant]", f"url = {_setup_quote(access.get('url', ''))}", f"token = {_setup_quote(access.get('token', ''))}", "reconnect_seconds = 10", "",
        "[display]", f"enabled = {str(bool(hardware.get('local_display_enabled', True))).lower()}", f"adapter = {_setup_quote('waveshare_universal_raw_panel_hat')}", f"hat_revision = {_setup_quote(hardware.get('hat_revision', '2.3'))}",
        f"panel = {_setup_quote(panel)}", f"orientation = {_setup_quote(hardware.get('orientation', 'portrait'))}",
        f"refresh_interval_seconds = {int(display.get('refresh_interval_seconds', panel_default_refresh_seconds(panel)) or panel_default_refresh_seconds(panel))}",
        f"night_start = {_setup_quote(display.get('night_start', '00:00'))}",
        f"night_end = {_setup_quote(display.get('night_end', DEFAULT_NIGHT_END))}",
        f"night_weekend_start = {_setup_quote(display.get('night_weekend_start', ''))}",
        f"night_weekend_end = {_setup_quote(display.get('night_weekend_end', ''))}",
        f"night_text = {_setup_quote(display.get('night_text', 'Ich schlafe.'))}",
        f"leds_disabled_in_night_mode = {str(bool(display.get('leds_disabled_in_night_mode', False))).lower()}", "",
        "[display_design]", f"mode = {_setup_quote(display.get('mode', 'overview'))}", "",
        "[curnt_mode]", f"default_module = {_setup_quote('meshcoretastic' if str(state.get('installation_profile','home_assistant')) == 'meshcore' else 'weather')}", "",
        "[backlight]", f"type = {_setup_quote(hardware.get('lighting', 'none'))}", "",
        "[system]", "daily_reboot_enabled = true", "",
    ]
    for module_id, _, _ in MODULES:
        lines += [f"[modules.{module_id}]", f"enabled = {str(module_id in modules).lower()}"]
        if module_id == "meshcoretastic" and str(state.get("mesh_companion_id", "")).strip():
            lines += [f"companion_id = {_setup_quote(state.get('mesh_companion_id', ''))}", "poll_seconds = 60", "receive_direct = true", "receive_channels = true", "channel_ids = []"]
        lines.append("")
    lines += [
        "[views.morning]", "enabled = false", "priority = 30", "max_visible_modules = 3", "",
        "[[views.morning.time_windows]]", 'start = "00:00"', 'end = "00:00"', "days = [0, 1, 2, 3, 4]", "",
        "[[views.morning.time_windows]]", 'start = "00:00"', 'end = "00:00"', "days = [5, 6]", "",
        "[views.day]", "enabled = true", "priority = 10", "max_visible_modules = 3", "",
        "[views.evening]", "enabled = false", "priority = 30", "max_visible_modules = 3", "",
        "[[views.evening.time_windows]]", 'start = "00:00"', 'end = "00:00"', "days = [0, 1, 2, 3, 4, 5, 6]", "",
    ]
    entity_map = {
        "weather_entity": "weather",
        "indoor_temperature": "indoor_temperature",
        "public_transport_entity": "public_transport",
        "warning_entity": "warnings",
        "football_entity": "football",
        "printer_entity": "printer",
        "spotify_entity": "spotify",
    }
    lines.append("[entities]")
    for form_key, config_key in entity_map.items():
        value = str(module_settings.get(form_key, "")).strip()
        if value:
            lines.append(f"{config_key} = {_setup_quote(value)}")
    lines += ["", "[spotify]",
              f"entity = {_setup_quote(module_settings.get('spotify_entity', ''))}",
              f"source = {_setup_quote(module_settings.get('spotify_source', ''))}", ""]
    touch_count = int(hardware.get("touch_count", 0))
    lines += ["[input]", f"enabled = {str(touch_count > 0).lower()}"]
    if touch_count == 0:
        lines.append("touch_sensors = []")
    else:
        gpios = [22, 23]
        for index in range(touch_count):
            side = "left" if index == 0 else "right"
            lines += ["", "[[input.touch_sensors]]", f'id = "{side}"', 'type = "ttp223"', "enabled = true",
                      f"gpio = {gpios[index]}", 'active_state = "high"', "debounce_ms = 80", "double_tap_ms = 450",
                      "hold_enabled = true", "hold_ms = 1500", "hold_feedback_ms = 1000",
                      "", "[input.touch_sensors.actions]", 'single_tap = "context_action"', 'double_tap = "show_wifi_qr"', 'hold = "none"',
                      "", "[input.touch_sensors.feedback]", "enabled = true", "duration_ms = 300"]
    # The setup form is materialized once for validation, then partitioned by
    # the Generation-2 ownership boundary. No full config copy is persisted.
    materialized = "\n".join(lines) + "\n"
    parsed = tomllib.loads(materialized)
    satellite_setup = requested_role == "satellite"
    raise_for_errors(validate_config(parsed, require_credentials=not satellite_setup))

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    store = Generation2Store(CONFIG_PATH.parent)
    device = dict(parsed.get("device", {}))
    identity, node_hardware, _, _ = store.ensure_node(
        name=str(device.get("name", "CURNT")),
        room=str(device.get("room", "")),
        hardware=hardware_from_config(parsed),
    )
    store.update_node_identity(name=str(device.get("name", "CURNT")), room=str(device.get("room", "")))
    store.update_node_hardware(hardware_from_config(parsed))

    if satellite_setup:
        # A fresh Satellite is deliberately unpaired. It must never create or
        # assume cluster authority and it owns no DisplayConfig. The active
        # master creates that desired display state after authenticated pairing.
        store.update_node_trust(role="satellite", cluster_id="", active_master_id="", master_epoch=0, secret="")
        if store.cluster_path.exists():
            store.cluster_path.unlink()
        store.archive_display(identity.device_id)
    else:
        initial_display = display_config_from_effective(parsed)
        store.save_display(identity.device_id, initial_display)
        from curnt.module_defaults import learn_module_defaults
        defaults = learn_module_defaults(store.load_module_defaults(), initial_display, ())
        if defaults:
            store.save_module_defaults(defaults)
        cluster = ClusterState(
            cluster_id="cluster-" + identity.device_id.removeprefix("device-"),
            active_master_id=identity.device_id,
        )
        cluster.members[identity.device_id] = ClusterMember(
            device_id=identity.device_id, name=identity.name, room=identity.room,
            role="active", secret="local", reachable="reachable", version=VERSION,
            capabilities_revision=node_hardware.revision, capabilities=node_hardware.capabilities(),
            last_authenticated_contact=time.time(),
        )
        store.save_cluster(cluster)
        store.update_node_trust(role="active")

    global_text = global_toml_only(materialized)
    atomic_write_text(CONFIG_PATH, global_text, mode=0o600, preserve_owner=True)

HA_PAGE_STATUS: dict[str, object] = {"connected": None}

def mark_restart_required() -> None:
    path = CONFIG_PATH.with_name("restart_required")
    atomic_write_text(path, "pending\n", mode=0o600, preserve_owner=True)

def patch_private_scalar(section: str, key: str, value: str) -> None:
    """Atomically update one quoted TOML scalar without rewriting unrelated settings."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError("CURNT-Konfiguration fehlt.")
    text = CONFIG_PATH.read_text(encoding="utf-8")
    section_header = f"[{section}]"
    quoted = quote(value)
    section_match = re.search(rf"(?m)^\[{re.escape(section)}\]\s*$", text)
    if section_match:
        next_section = re.search(r"(?m)^\[", text[section_match.end():])
        end = section_match.end() + (next_section.start() if next_section else len(text) - section_match.end())
        block = text[section_match.end():end]
        key_pattern = re.compile(rf"(?m)^[ \\t]*{re.escape(key)}[ \\t]*=.*$")
        if key_pattern.search(block):
            block = key_pattern.sub(f"{key} = {quoted}", block, count=1)
        else:
            block = block.rstrip() + f"\n{key} = {quoted}\n"
        text = text[:section_match.end()] + block + text[end:]
    else:
        text = text.rstrip() + f"\n\n[{section}]\n{key} = {quoted}\n"
    atomic_write_text(CONFIG_PATH, text, mode=0o600, preserve_owner=True)

SESSION_COOKIE = "curnt_session"
def _ui_language() -> str:
    try:
        if not setup_complete():
            from curnt.edition import is_core
            return str(load_setup_state().get("language", "en" if is_core() else "de"))
        return str(dict(read_private().get("local", {})).get("language", "de"))
    except Exception:
        return "de"

def translate_html(body: str, language: str | None = None) -> str:
    from curnt.web_i18n import translate_html as _translate
    selected = "en" if str(language or _ui_language()).lower() == "en" else "de"
    return _translate(body, selected)
def quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'

def checked(value: str | None) -> bool:
    return str(value or "").lower() in {"1", "true", "on", "yes", "ja"}

def read_private() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    with CONFIG_PATH.open("rb") as handle:
        return migrate_config(tomllib.load(handle))

def credentials(data: dict | None = None) -> tuple[str, str]:
    home_assistant = dict((data or read_private()).get("home_assistant", {}))
    url = str(home_assistant.get("url", "")).strip()
    token = str(home_assistant.get("token", "")).strip()
    if not url or not token:
        raise RuntimeError("Home Assistant ist noch nicht eingerichtet.")
    return url, token


def home_assistant_states() -> list[dict]:
    url, token = credentials()
    payload = fetch_states_with_registry(url, token, user_agent=f"CURNT/{VERSION}")
    return sorted(
        [item for item in payload if item.get("entity_id")],
        key=lambda item: str(item.get("entity_id", "")),
    )

def simple_entities(states: list[dict]) -> list[dict[str, str]]:
    return [
        {
            "entity_id": str(item.get("entity_id", "")),
            "name": str((item.get("attributes") or {}).get("friendly_name", "")),
        }
        for item in states
    ]

def _entity_stem(entity_id: str) -> str:
    """Return a stable human-facing group stem for integration-like entity families."""
    if "." not in entity_id:
        return entity_id
    domain, obj = entity_id.split(".", 1)
    # Group a Weather endpoint with the same-named sensor family.
    if domain == "weather": domain = "sensor"
    suffixes = (
        "_temperatur_heute_min", "_temperatur_heute_max", "_temperatur_morgen_min", "_temperatur_morgen_max",
        "_temperature_today_min", "_temperature_today_max", "_temperature_tomorrow_min", "_temperature_tomorrow_max",
        "_niederschlagswahrscheinlichkeit", "_precipitation_probability", "_windgeschwindigkeit", "_wind_speed",
        "_windboen", "_wind_boeen", "_wind_gusts", "_niederschlag", "_precipitation", "_temperatur", "_temperature",
        "_fortschritt", "_progress", "_print_progress", "_material", "_filament", "_active_tray", "_druck_fertig", "_finish",
        "_remaining_time", "_time_remaining", "_estimated_finish", "_dusentemperatur", "_duesentemperatur",
        "_nozzle_temperature", "_t0_nozzle_temperature", "_heizbetttemperatur", "_bed_temperature", "_status", "_print_status", "_print_state",
    )
    lowered=obj.lower()
    for suffix in sorted(suffixes, key=len, reverse=True):
        if lowered.endswith(suffix):
            obj=obj[: -len(suffix)]
            break
    return f"{domain}.{obj.rstrip('_')}"

def _integration_groups(discovery: DiscoveryResult, fields: tuple[str, ...]) -> list[dict[str, object]]:
    groups: dict[str, dict[str, object]] = {}
    for field in fields:
        for candidate in discovery.candidates.get(field, []):
            stem=_entity_stem(candidate.entity_id)
            group=groups.setdefault(stem, {"id": stem, "label": stem, "fields": {}, "score": 0})
            current=group["fields"].get(field)
            if current is None or candidate.score > current[1]:
                group["fields"][field]=(candidate.entity_id, candidate.score, candidate.name)
            group["score"] += candidate.score
    out=[]
    for group in groups.values():
        mapped={k:v[0] for k,v in group["fields"].items()}
        if not mapped:
            continue
        # Prefer a friendly name from the strongest matching entity, but keep the stem for disambiguation.
        strongest=max(group["fields"].values(), key=lambda v:v[1])
        group["label"]=f"{strongest[2]} ({group['id']})"
        group["fields"]=mapped
        out.append(group)
    out.sort(key=lambda g:(-len(g["fields"]), -int(g["score"]), str(g["id"])))
    return out[:12]

def _stored_nina_entities(data: dict) -> list[str]:
    entities=dict(data.get("entities", {}))
    values=[]
    for key,value in sorted(entities.items()):
        if str(key).startswith("nina_") and str(value).strip():
            values.append(str(value).strip())
    return values

def _first(form: dict[str, list[str]], key: str, default: str = "") -> str:
    return form.get(key, [default])[0].strip()

def _module_enabled(form: dict[str, list[str]], module_id: str) -> bool:
    return checked(_first(form, f"module_{module_id}"))

def _parse_module_order(raw: str, allowed: list[str]) -> list[str]:
    """Parse one explicit current module-order field.

    Overview placement and CURNT foreground priority have separate current
    form fields.  This helper only parses the value supplied by its owner; it
    must not consult historical shared-order form keys.
    """
    raw = str(raw or "").strip()
    ordered: list[str] = []
    seen: set[str] = set()
    if raw:
        for module_id in raw.split(","):
            module_id = module_id.strip()
            if module_id in allowed and module_id not in seen:
                seen.add(module_id)
                ordered.append(module_id)
    ordered.extend(module_id for module_id in allowed if module_id not in seen)
    return ordered


def _best_matching_group(groups: list[dict[str, object]], stored: dict[str, object], fields: tuple[str, ...]) -> str:
    wanted = {key: str(stored.get(key, "")).strip() for key in fields if str(stored.get(key, "")).strip()}
    if not wanted:
        return ""
    best_id, best_score = "", 0
    for group in groups:
        mapped = dict(group.get("fields", {}))
        score = sum(1 for key, value in wanted.items() if str(mapped.get(key, "")) == value)
        if score > best_score:
            best_id, best_score = str(group.get("id", "")), score
    return best_id if best_score else ""

def create_configuration(
    form: dict[str, list[str]],
    old_data: dict | None = None,
    save_scope: str = "",
    *,
    validate_display_hardware: bool = True,
) -> str:
    old = migrate_config(old_data or read_private())
    from curnt.features import home_assistant_enabled
    old_ha = dict(old.get("home_assistant", {}))
    old_url = str(old_ha.get("url", ""))
    old_token = str(old_ha.get("token", ""))
    url = _first(form, "home_assistant_url", old_url) or old_url
    token = _first(form, "home_assistant_token") or old_token
    ha_enabled = home_assistant_enabled(old)
    if save_scope == "system" and "home_assistant_feature_present" in form:
        ha_enabled = checked(_first(form, "home_assistant_enabled"))
    elif not ha_enabled and bool(str(url).strip() and str(token).strip()):
        ha_enabled = True
    if not ha_enabled:
        url, token = "", ""
    timezone = _first(form, "timezone", str(dict(old.get("local", {})).get("timezone", "Europe/Berlin")))
    language = _first(form, "language", str(dict(old.get("local", {})).get("language", "de")))
    if language not in {"de", "en"}: language = "de"
    ZoneInfo(timezone)
    lighting = _first(form, "lighting_type", str(dict(old.get("backlight", {})).get("type", "cob")))
    panel = _first(form, "display_panel", str(dict(old.get("display", {})).get("panel", "waveshare_7in5_v2")))
    old_refresh_seconds = configured_refresh_seconds(dict(old.get("display", {})), panel)
    try:
        requested_refresh_seconds = int(_first(form, "refresh_interval_seconds", str(old_refresh_seconds)))
    except (TypeError, ValueError):
        requested_refresh_seconds = old_refresh_seconds
    refresh_seconds = max(panel_minimum_refresh_seconds(panel), min(3600, requested_refresh_seconds))
    local_display_enabled = checked(_first(form, "local_display_enabled", "" if "local_display_enabled_present" in form else "on" if bool(dict(old.get("display", {})).get("enabled", True)) else ""))
    old_visible_width = int(dict(old.get("display", {})).get("visible_width_pixels", 0) or 0)
    try:
        visible_width_pixels = max(0, int(_first(form, "visible_width_pixels", str(old_visible_width)) or 0))
    except (TypeError, ValueError):
        visible_width_pixels = old_visible_width
    # Landscape remains a visible future option in the UI, but CURNT has no
    # production landscape layouts yet. Keep presentation/hardware truth portrait.
    orientation = "portrait"
    hat_revision = _first(form, "display_hat_revision", str(dict(old.get("display", {})).get("hat_revision", "2.3")))
    touch_count = max(0, min(2, int(_first(form, "touch_count", "1" if _module_enabled(form, "touch") else "0"))))
    local_display_enabled, lighting, touch_count = normalize_web_hardware(local_display_enabled, lighting, touch_count)
    touch_enabled = touch_count > 0

    device_name = _first(form, "device_name", str(dict(old.get("device", {})).get("name", "CURNT"))).strip() or "CURNT"
    device_room = _first(form, "device_room", str(dict(old.get("device", {})).get("room", ""))).strip()
    previous_default_triggers = list(curnt_screen_refresh_triggers(old))
    default_screen_triggers = [
        _first(form, "curnt_default_refresh_trigger_1", previous_default_triggers[0] if len(previous_default_triggers) > 0 else ""),
        _first(form, "curnt_default_refresh_trigger_2", previous_default_triggers[1] if len(previous_default_triggers) > 1 else ""),
    ]
    default_screen_triggers = [value for value in default_screen_triggers if value][:2]
    default_screen_trigger_toml = "[" + ", ".join(quote(value) for value in default_screen_triggers) + "]"
    if "curnt_default_refresh_explicit" in form:
        default_refresh_explicit = _first(form, "curnt_default_refresh_explicit") == "1"
    else:
        default_refresh_explicit = "default_refresh_triggers" in dict(old.get("curnt_mode", {}))
    overview_old = dict(old.get("overview", {})) if isinstance(old.get("overview", {}), dict) else {}
    overview_refresh_mode = _first(form, "overview_refresh_mode", str(overview_old.get("refresh_mode", "time"))).strip().lower()
    if overview_refresh_mode not in {"time", "event", "time_and_event"}:
        overview_refresh_mode = "time"
    overview_refresh_event_entity = _first(form, "overview_refresh_event_entity", str(overview_old.get("refresh_event_entity", ""))).strip()
    overview_refresh_event_edge = _first(form, "overview_refresh_event_edge", str(overview_old.get("refresh_event_edge", "activation"))).strip().lower()
    if overview_refresh_event_edge not in {"activation", "deactivation", "change"}:
        overview_refresh_event_edge = "activation"
    # Event lighting is a presentation option and only exists when this display
    # actually reports configured lighting. Removing the physical light also
    # clears the presentation owner instead of leaving a hidden stale switch.
    overview_event_light_enabled = bool(
        lighting != "none" and checked(_first(form, "overview_event_light_enabled"))
    )
    overview_event_light_start = _first(
        form, "overview_event_light_start", str(overview_old.get("event_light_start", "06:00"))
    ).strip() or "06:00"
    overview_event_light_end = _first(
        form, "overview_event_light_end", str(overview_old.get("event_light_end", "23:00"))
    ).strip() or "23:00"

    requested_default_module = _first(form, "curnt_default_module", str(dict(old.get("curnt_mode", {})).get("default_module", "weather"))).strip() or "weather"
    known_default_modules = {"printer", "football", "meshcoretastic", "public_transport", "weather", "spotify"} | {item.id for item in ModuleRegistry(MODULE_REGISTRY_PATH).list()}
    if requested_default_module not in known_default_modules:
        requested_default_module = "weather"
    weekend_config = dict(old.get('display', {}))
    weekend_start = _first(form, 'night_weekend_start', str(weekend_config.get('night_weekend_start', ''))).strip()
    weekend_end = _first(form, 'night_weekend_end', str(weekend_config.get('night_weekend_end', ''))).strip()
    if bool(weekend_start) != bool(weekend_end):
        raise ValueError('Fr.- und Sa.-Nacht: Bitte beide Uhrzeiten ausfüllen oder beide leeren.')
    if weekend_start:
        import re as _night_re
        if not _night_re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', weekend_start) or not _night_re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', weekend_end):
            raise ValueError('Fr.- und Sa.-Nacht: Ungültige Uhrzeit.')
    lines = [
        "config_version = 6", "schema_generation = 2", "", "[device]", f"name = {quote(device_name)}", f"room = {quote(device_room)}", "", "[local]", f"timezone = {quote(timezone)}", f"language = {quote(language)}", "",
        "[features]", f"home_assistant = {str(ha_enabled).lower()}", "",
        "[home_assistant]", f"url = {quote(url)}", f"token = {quote(token)}", "reconnect_seconds = 10", "",
        "[display]", f"enabled = {str(local_display_enabled).lower()}", f"adapter = {quote('waveshare_universal_raw_panel_hat')}", f"hat_revision = {quote(hat_revision)}", f"panel = {quote(panel)}", f"orientation = {quote(orientation)}", f"refresh_interval_seconds = {refresh_seconds}", f"night_start = {quote(_first(form, 'night_start', str(dict(old.get('display', {})).get('night_start', '00:00'))))}", f"night_end = {quote(_first(form, 'night_end', str(dict(old.get('display', {})).get('night_end', DEFAULT_NIGHT_END))))}", f"night_weekend_start = {quote(weekend_start)}", f"night_weekend_end = {quote(weekend_end)}", f"night_text = {quote(_first(form, 'night_text', str(dict(old.get('display', {})).get('night_text', 'Ich schlafe.'))))}", f"leds_disabled_in_night_mode = {str(checked(_first(form, 'leds_disabled_in_night_mode'))).lower()}", f"visible_width_pixels = {visible_width_pixels}", "",
        "[display_design]", f"mode = {quote(_first(form, 'display_design', str(dict(old.get('display_design', {})).get('mode', 'overview'))))}", "",
        "[overview]", f"refresh_mode = {quote(overview_refresh_mode)}", f"refresh_event_entity = {quote(overview_refresh_event_entity)}", f"refresh_event_edge = {quote(overview_refresh_event_edge)}", f"event_light_enabled = {str(overview_event_light_enabled).lower()}", f"event_light_start = {quote(overview_event_light_start)}", f"event_light_end = {quote(overview_event_light_end)}", "",
        "[curnt_mode]", f"wind_threshold_kmh = {float(_first(form, 'curnt_wind_threshold_kmh', '50'))}", f"relevance_rain = {str(checked(_first(form, 'curnt_relevance_rain'))).lower()}", f"relevance_wind = {str(checked(_first(form, 'curnt_relevance_wind'))).lower()}", f"left_action = {quote(_first(form, 'curnt_left_action', ''))}", f"right_action = {quote(_first(form, 'curnt_right_action', ''))}", f"temporary_screen_lighting = {str(checked(_first(form, 'curnt_temporary_screen_lighting'))).lower()}", f"default_module = {quote(requested_default_module)}", "",
        "[system]", f"daily_reboot_enabled = {str(checked(_first(form, 'daily_reboot_enabled'))).lower()}", "",
        "[backlight]", f"type = {quote(lighting)}", f"enabled = {str(lighting != 'none').lower()}", f"expose_to_home_assistant = {str(checked(_first(form, 'backlight_expose_to_ha'))).lower()}",
    ]
    if default_refresh_explicit:
        curnt_index = lines.index("[curnt_mode]")
        insert_at = curnt_index + 1
        while insert_at < len(lines) and lines[insert_at] != "":
            insert_at += 1
        lines.insert(insert_at, f"default_refresh_triggers = {default_screen_trigger_toml}")

    if lighting == "cob":
        lines += [f"gpio = {int(_first(form, 'cob_gpio', '13'))}", f"report_brightness = {int(_first(form, 'report_brightness', '40'))}"]
    elif lighting in {"ws2812", "sk6812"}:
        led_count = max(1, int(_first(form, 'led_count', '60')))
        old_segments = dict(dict(old.get("backlight", {})).get("segments", {})) if isinstance(dict(old.get("backlight", {})).get("segments", {}), dict) else {}
        segment_form_present = any(f"segment_{side}_{edge}" in form for side in ("right", "top", "left", "bottom") for edge in ("start", "end"))
        raw_segments = {}
        for side in ("right", "top", "left", "bottom"):
            previous = dict(old_segments.get(side, {})) if isinstance(old_segments.get(side, {}), dict) else {}
            raw_segments[side] = {
                "start": int(_first(form, f"segment_{side}_start", str(previous.get("start", 0))) or 0),
                "end": int(_first(form, f"segment_{side}_end", str(previous.get("end", 0))) or 0),
            }
        # Every setup page is rendered inside one form. Segment fields therefore
        # exist even when the user saves Display or a module. Only an explicit
        # Hardware save owns and validates the physical perimeter assignment.
        validate_segments = bool(validate_display_hardware and save_scope == "hardware" and segment_form_present)
        segments = normalize_lighting_segments(raw_segments, led_count, require_complete=validate_segments)
        previous_backlight = dict(old.get("backlight", {})) if isinstance(old.get("backlight", {}), dict) else {}
        previous_pattern = normalize_baseline_led_pattern(previous_backlight.get("baseline_led_pattern"))
        requested_pattern = _first(form, "baseline_led_pattern", previous_pattern).strip().lower()
        baseline_led_pattern = requested_pattern if requested_pattern in BASELINE_LED_PATTERNS else previous_pattern
        lines += [f"gpio = {int(_first(form, 'addressable_gpio', '12'))}", f"led_count = {led_count}", f"pixel_order = {quote(_first(form, 'pixel_order', 'GRB' if lighting == 'ws2812' else 'GRBW'))}", f"external_power = {str(checked(_first(form, 'external_power'))).lower()}", f"baseline_led_pattern = {quote(baseline_led_pattern)}"]
        for side in ("right", "top", "left", "bottom"):
            lines += ["", f"[backlight.segments.{side}]", f"start = {segments[side]['start']}", f"end = {segments[side]['end']}"]

    lines += ["", "[entities]"]
    for key, _, _ in WEATHER_FIELDS:
        value = _first(form, key)
        if value:
            lines.append(f"{key} = {quote(value)}")
    printer_direct = _first(form, "printer_provider", str(dict(old.get("printer", {})).get("provider", "prusalink"))) == "prusalink_direct"
    for key in ("public_transport", "football_primary", "football_secondary", "spotify_entity", "printer", "printer_material", "printer_progress", "printer_finish", "printer_nozzle_temperature", "printer_bed_temperature"):
        value = _first(form, key)
        if printer_direct and key in PRINTER_FIELDS:
            if key != "printer":
                lines.append(f'{key} = ""')
                continue
            from curnt.services.prusa_runtime import entity_id, printers
            pid = _first(form, "printer_native_id", str(dict(old.get("printer", {})).get("native_id", "")))
            if pid and pid not in printers(CONFIG_PATH.parent) and (not save_scope or "module:printer" in save_scope):
                raise ValueError("Unbekannter nativer Drucker")
            value = entity_id(pid) if pid else ""
        if key == "spotify_entity" and _first(form, "music_provider", str(dict(old.get("spotify", {})).get("provider", "spotify"))) == "spotify_direct":
            from curnt.services.spotify_direct import DIRECT_ENTITY_ID
            value = DIRECT_ENTITY_ID
        if value:
            lines.append(f"{key} = {quote(value)}")
    for index, value in enumerate(form.get("nina_entity", []), 1):
        if value.strip():
            lines.append(f"nina_{index} = {quote(value.strip())}")

    # Built-in module persistence must use the same registry as rendering/UI.
    # Keeping a second hard-coded list caused newly added standard modules (rc13:
    # MeshCoreTastic) to appear in the UI but silently skip config persistence.
    module_ids = tuple(module.id for module in builtin_modules())
    sortable_module_ids = [module_id for module_id in module_ids if module_id != "warnings"] + [item.id for item in ModuleRegistry(MODULE_REGISTRY_PATH).list()]
    from curnt.modules.layout import overview_slots_from_serialized, serialize_overview_slots_toml, curnt_module_order as _stored_curnt_order
    raw_overview_slots = _first(form, "overview_slots")
    overview_slot_order = overview_slots_from_serialized(raw_overview_slots, sortable_module_ids, old)
    raw_curnt_order = _first(form, "curnt_module_order")
    curnt_order = _parse_module_order(raw_curnt_order, sortable_module_ids) if raw_curnt_order else _stored_curnt_order(old, sortable_module_ids)
    if requested_default_module in curnt_order: curnt_order = [mid for mid in curnt_order if mid != requested_default_module] + [requested_default_module]
    insert_at = lines.index("[display_design]") + 2
    lines.insert(insert_at, "overview_slots = " + serialize_overview_slots_toml(overview_slot_order, quote))
    lines.insert(lines.index("[curnt_mode]") + 1, "module_order = [" + ", ".join(quote(mid) for mid in curnt_order) + "]")

    old_modules = dict(old.get("modules", {}))
    visibility_by_module: dict[str, list[str]] = {}
    for module_id in module_ids:
        previous = list(dict(old_modules.get(module_id, {})).get("visibility", ["morning", "day", "evening"]))
        if _first(form, f"module_visibility_present_{module_id}") == "1":
            selected = [view for view in form.get(f"module_visibility_{module_id}", []) if view in {"morning", "day", "evening"}]
            visibility_by_module[module_id] = selected or ["day"]
        else:
            visibility_by_module[module_id] = previous

    for module_id in module_ids:
        refresh_minutes=max(1,min(60,int(_first(form,f"module_refresh_minutes_{module_id}",str(module_refresh_minutes(old,module_id,5))))))
        intrinsic_refresh_cadence = intrinsic_refresh_minutes(module_id)
        default_triggers=list(module_refresh_triggers(old,module_id))
        triggers=[
            _first(form,f"module_refresh_trigger_{module_id}_1", default_triggers[0] if len(default_triggers)>0 else ""),
            _first(form,f"module_refresh_trigger_{module_id}_2", default_triggers[1] if len(default_triggers)>1 else ""),
        ]
        triggers=[t for t in triggers if t][:2]
        trigger_toml="["+", ".join(quote(t) for t in triggers)+"]"
        visibility_toml="["+", ".join(quote(view) for view in visibility_by_module[module_id])+"]"
        previous_module = dict(old_modules.get(module_id, {}))
        conditions = []
        conditions_present = _first(form, f"module_conditions_present_{module_id}") == "1"
        explicit_field = f"module_conditions_explicit_{module_id}"
        conditions_explicit = (
            _first(form, explicit_field) == "1"
            if explicit_field in form
            else (conditions_present or "conditions" in previous_module)
        )
        for index in range(1, 11):
            entity_id = _first(form, f"module_condition_{module_id}_{index}_entity").strip()
            attribute = _first(form, f"module_condition_{module_id}_{index}_attribute", "state").strip() or "state"
            operator = _first(form, f"module_condition_{module_id}_{index}_operator", "eq").strip()
            value = _first(form, f"module_condition_{module_id}_{index}_value").strip()
            if entity_id:
                conditions.append({"entity_id": entity_id, "attribute": attribute, "operator": operator, "value": value})
        if not conditions_present:
            conditions = list(previous_module.get("conditions", []))[:10]
            conditions_explicit = "conditions" in previous_module
        condition_logic = _first(form, f"module_condition_logic_{module_id}", str(previous_module.get("condition_logic", "and"))).lower()
        if condition_logic not in {"and", "or"}:
            condition_logic = "and"
        condition_toml = "[" + ", ".join(
            "{ entity_id = " + quote(str(item.get("entity_id", ""))) +
            ", attribute = " + quote(str(item.get("attribute", "state"))) +
            ", operator = " + quote(str(item.get("operator", "eq"))) +
            ", value = " + quote(str(item.get("value", ""))) + " }"
            for item in conditions[:10] if isinstance(item, dict)
        ) + "]"
        lines += ["", f"[modules.{module_id}]", f"enabled = {str(_module_enabled(form, module_id)).lower()}", f"visibility = {visibility_toml}"]
        definition = module_definition(module_id)
        output_caps = builtin_output_capabilities(definition) if definition is not None else {"overview": True, "curnt": True, "notification": False}
        if _first(form, f"module_outputs_present_{module_id}") == "1":
            requested_outputs = {str(value) for value in form.get(f"module_outputs_{module_id}", [])}
            selected_outputs = [channel for channel in ("overview", "curnt", "notification") if output_caps.get(channel, False) and channel in requested_outputs]
        else:
            selected_outputs = list(configured_outputs(previous_module, output_caps))
        lines.append("outputs = [" + ", ".join(quote(channel) for channel in selected_outputs) + "]")
        from curnt.module_policy import DEFAULT_AUTO_FOREGROUND
        auto_field = f"module_auto_foreground_{module_id}"
        auto_present = f"module_auto_foreground_present_{module_id}"
        if auto_present in form:
            auto_foreground = checked(_first(form, auto_field))
        else:
            auto_foreground = bool(previous_module.get("auto_foreground", DEFAULT_AUTO_FOREGROUND.get(module_id, False)))
        lines.append(f"auto_foreground = {str(auto_foreground).lower()}")
        if bool(getattr(definition, "live_capable", False)):
            live_enabled = checked(_first(form, f"module_live_enabled_{module_id}")) if f"module_live_enabled_{module_id}" in form else bool(previous_module.get("live_enabled", False))
            lines.append(f"live_enabled = {str(live_enabled).lower()}")
        visibility_marker = f"module_visibility_seconds_explicit_{module_id}"
        if visibility_marker in form:
            visibility_explicit = _first(form, visibility_marker) == "1"
        else:
            visibility_explicit = "visibility_seconds" in previous_module or f"module_visibility_minutes_{module_id}" in form
        if visibility_explicit:
            default_visibility_seconds = 300 if module_id == "warnings" else 30
            raw_visibility_minutes = float(_first(
                form,
                f"module_visibility_minutes_{module_id}",
                str(float(previous_module.get("visibility_seconds", default_visibility_seconds) or default_visibility_seconds) / 60.0),
            ) or (default_visibility_seconds / 60.0))
            visibility_seconds = max(30, min(3600, int(round(raw_visibility_minutes * 60.0))))
            lines.append(f"visibility_seconds = {visibility_seconds}")
        if conditions_explicit:
            lines += [f"conditions = {condition_toml}", f"condition_logic = {quote(condition_logic)}"]
        if module_id == "meshcoretastic":
            companion_id = _first(form, "meshcore_companion_id", str(previous_module.get("companion_id", ""))).strip()
            lines.append(f"companion_id = {quote(companion_id)}")
            poll_seconds = max(30, min(3600, int(_first(form, "meshcore_poll_seconds", str(previous_module.get("poll_seconds", 60))) or 60)))
            lines.append(f"poll_seconds = {poll_seconds}")
            lines.append(f"receive_direct = {str(checked(_first(form, 'meshcore_receive_direct'))).lower()}")
            lines.append(f"receive_channels = {str(checked(_first(form, 'meshcore_receive_channels'))).lower()}")
            channel_ids = [str(v).strip() for v in form.get("meshcore_channel_id", []) if str(v).strip()]
            lines.append("channel_ids = [" + ", ".join(quote(v) for v in channel_ids) + "]")
            overview_message_seconds = max(30, min(3600, int(_first(form, "meshcore_overview_message_seconds", str(previous_module.get("overview_message_seconds", 300))) or 300)))
            lines.append(f"overview_message_seconds = {overview_message_seconds}")
            overview_layout = _first(form, "meshcore_overview_message_layout", str(previous_module.get("overview_message_layout", "compact"))).strip().lower()
            if overview_layout not in {"compact", "detailed"}: overview_layout = "compact"
            lines.append(f"overview_message_layout = {quote(overview_layout)}")
            message_seconds = max(30, min(3600, int(_first(form, "meshcore_message_seconds", str(previous_module.get("message_seconds", 60))) or 60)))
            lines.append(f"message_seconds = {message_seconds}")
            legacy_ack = str(previous_module.get("message_visibility_mode", "timer")).strip().lower() == "ack"
            ack_default = bool(previous_module.get("message_ack_enabled", legacy_ack))
            ack_enabled = checked(_first(form, "meshcore_message_ack_enabled")) if "meshcore_message_ack_enabled" in form else ack_default
            lines.append(f"message_ack_enabled = {str(ack_enabled).lower()}")
            legacy_style = str(previous_module.get("curnt_display_style", "art")).strip().lower()
            default_screen = _first(form, "meshcore_curnt_default_screen", str(previous_module.get("curnt_default_screen", "art" if legacy_style == "art" else "latest"))).strip().lower()
            if default_screen not in {"art", "latest", "channel", "mixed"}: default_screen = "art"
            lines.append(f"curnt_default_screen = {quote(default_screen)}")
            art_count = max(5, min(100, int(_first(form, "meshcore_art_message_count", str(previous_module.get("art_message_count", 25))) or 25)))
            lines.append(f"art_message_count = {art_count}")
            light_rules=[]
            # Lighting belongs to a discovered source, not to the receive checkbox
            # parser. Discover every rendered lighting row from its always-present
            # color field so a checked rule cannot disappear merely because the
            # checkbox value itself is the only optional form field.
            suffixes={"direct"}
            prefix="meshcore_light_color__channel_"
            for key in form:
                if key.startswith(prefix):
                    suffixes.add("channel_"+key[len(prefix):])
            sources=[]
            for suffix in sorted(suffixes):
                source="direct" if suffix=="direct" else "channel:"+suffix[len("channel_"):]
                sources.append((source,suffix))
            allowed_colors={"red","green","blue","yellow","white","purple","cyan"}
            for source,suffix in sources:
                enabled=checked(_first(form, "meshcore_light_enabled__"+suffix))
                color=_first(form, "meshcore_light_color__"+suffix, "white").strip().lower()
                if color not in allowed_colors: color="white"
                effect=_first(form, "meshcore_light_effect__"+suffix, "pulse").strip().lower()
                if effect not in {"pulse","peak"}: effect="pulse"
                priority=max(0,min(100,int(_first(form,"meshcore_light_priority__"+suffix,"0") or 0)))
                overview_seconds=max(1,min(3600,int(_first(form,"meshcore_light_overview_seconds__"+suffix,"60") or 60)))
                curnt_seconds=max(1,min(3600,int(_first(form,"meshcore_light_curnt_seconds__"+suffix,"60") or 60)))
                if enabled:
                    duration_fields = '' if effect == 'peak' else ', overview_seconds = '+str(overview_seconds)+', curnt_seconds = '+str(curnt_seconds)
                    light_rules.append('{ source = '+quote(source)+', enabled = true, effect = '+quote(effect)+', color = '+quote(color)+', priority = '+str(priority)+duration_fields+' }')
            lines.append("lighting_rules = [" + ", ".join(light_rules) + "]")
        refresh_marker = f"module_refresh_explicit_{module_id}"
        if refresh_marker in form:
            refresh_explicit = _first(form, refresh_marker) == "1"
        else:
            refresh_explicit = (
                "refresh_minutes" in previous_module or "refresh_triggers" in previous_module
                or f"module_refresh_minutes_{module_id}" in form
                or f"module_refresh_trigger_{module_id}_1" in form
                or f"module_refresh_trigger_{module_id}_2" in form
            )
        if refresh_explicit:
            if intrinsic_refresh_cadence is None:
                lines.append(f"refresh_minutes = {refresh_minutes}")
            lines.append(f"refresh_triggers = {trigger_toml}")

    # Suspended modules must survive unrelated full-form saves unchanged.
    dormant_mesh = old_modules.get("meshcoretastic")
    if isinstance(dormant_mesh, dict):
        def dormant_value(value):
            if isinstance(value, bool): return str(value).lower()
            if isinstance(value, str): return json.dumps(value, ensure_ascii=False)
            if isinstance(value, (int, float)): return str(value)
            if isinstance(value, (list, tuple)): return "[" + ", ".join(dormant_value(v) for v in value) + "]"
            if isinstance(value, dict): return "{ " + ", ".join(quote(str(k)) + " = " + dormant_value(v) for k, v in value.items()) + " }"
            if hasattr(value, "isoformat"): return value.isoformat()
            raise ValueError("Unsupported dormant MeshCore setting")
        lines += ["", "[modules.meshcoretastic]"]
        lines.extend(quote(str(k)) + " = " + dormant_value(v) for k, v in dormant_mesh.items())

    schedule_old = view_schedule_from_config(old)
    weekday_morning_start = _first(form, "weekday_morning_start", schedule_old["weekday_morning_start"])
    weekday_morning_end = _first(form, "weekday_morning_end", schedule_old["weekday_morning_end"])
    weekend_morning_start = _first(form, "weekend_morning_start", schedule_old["weekend_morning_start"])
    weekend_morning_end = _first(form, "weekend_morning_end", schedule_old["weekend_morning_end"])
    evening_start = _first(form, "evening_start", schedule_old["evening_start"])
    evening_end = _first(form, "evening_end", schedule_old["evening_end"])
    for value in (weekday_morning_start, weekday_morning_end, weekend_morning_start, weekend_morning_end, evening_start, evening_end):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value): raise ValueError(f"Ungültige Uhrzeit: {value}")
    views_old = dict(old.get("views", {}))
    morning_old = dict(views_old.get("morning", {}))
    day_old = dict(views_old.get("day", {}))
    evening_old = dict(views_old.get("evening", {}))
    view_values = {
        "morning": {
            "enabled": checked(_first(form, "view_morning_enabled")) if _first(form, "view_morning_present") == "1" else bool(morning_old.get("enabled", True)),
            "priority": int(_first(form, "view_morning_priority", str(morning_old.get("priority", 30)))),
            "max": int(_first(form, "view_morning_max", str(morning_old.get("max_visible_modules", 3)))),
        },
        "day": {
            "enabled": checked(_first(form, "view_day_enabled")) if _first(form, "view_day_present") == "1" else bool(day_old.get("enabled", True)),
            "priority": int(_first(form, "view_day_priority", str(day_old.get("priority", 10)))),
            "max": int(_first(form, "view_day_max", str(day_old.get("max_visible_modules", 3)))),
            "show_time": checked(_first(form, "view_day_show_time")) if _first(form, "view_day_present") == "1" else bool(day_old.get("show_time", day_old.get("show_datetime", True))),
        },
        "evening": {
            "enabled": checked(_first(form, "view_evening_enabled")) if _first(form, "view_evening_present") == "1" else bool(evening_old.get("enabled", True)),
            "priority": int(_first(form, "view_evening_priority", str(evening_old.get("priority", 30)))),
            "max": int(_first(form, "view_evening_max", str(evening_old.get("max_visible_modules", 3)))),
        },
    }
    for view_id in ("morning", "day", "evening"):
        item = view_values[view_id]
        lines += ["", f"[views.{view_id}]", f"enabled = {str(bool(item['enabled'])).lower()}", f"priority = {max(1, min(100, int(item['priority'])))}", f"max_visible_modules = {max(1, min(6, int(item['max'])))}"]
        if view_id == "day":
            lines.append(f"show_time = {str(bool(item['show_time'])).lower()}")
    lines += ["", "[[views.morning.time_windows]]", f"start = {quote(weekday_morning_start)}", f"end = {quote(weekday_morning_end)}", "days = [0, 1, 2, 3, 4]", "", "[[views.morning.time_windows]]", f"start = {quote(weekend_morning_start)}", f"end = {quote(weekend_morning_end)}", "days = [5, 6]", "", "[[views.evening.time_windows]]", f"start = {quote(evening_start)}", f"end = {quote(evening_end)}", "days = [0, 1, 2, 3, 4, 5, 6]"]

    if _module_enabled(form, "public_transport"):
        old_transport = dict(old.get("public_transport", {}))
        lines += ["", "[public_transport]", 'unmatched_heading = "Weitere Fahrten"', 'unknown_destination = "Unbekanntes Ziel"', f"max_destination_length = {int(_first(form, 'transport_max_destination_length', str(old_transport.get('max_destination_length', 22))))}"]
        direction_count = max(0, min(4, int(_first(form, "transport_direction_count", str(len(old_transport.get('directions', [])) or 2)))))
        posted_any_terms = any(form.get(f"transport_direction_terms_{index}") for index in range(1, direction_count + 1))
        if not posted_any_terms and old_transport.get("directions"):
            # Upgrade-/HA-Ausfall-Schutz: eine bestehende Zuordnung darf niemals
            # durch ein leeres Browserformular zu „Weitere Fahrten“ degradiert werden.
            for index, direction in enumerate(old_transport.get("directions", []), 1):
                if not isinstance(direction, dict):
                    continue
                terms = [str(value).strip() for value in direction.get("destination_terms", []) if str(value).strip()]
                if not terms:
                    continue
                lines += ["", "[[public_transport.directions]]", f'id = {quote(str(direction.get("id", f"direction_{index}")))}', f"label = {quote(str(direction.get('label', f'Fahrtrichtung {index}')))}", f"order = {int(direction.get('order', index))}", f"max_items = {int(direction.get('max_items', 3))}", "destination_terms = [" + ", ".join(quote(term) for term in terms) + "]"]
        else:
            for index in range(1, direction_count + 1):
                label = _first(form, f"transport_direction_label_{index}", f"Fahrtrichtung {index}")
                terms = [value.strip() for value in form.get(f"transport_direction_terms_{index}", []) if value.strip()]
                if not terms:
                    continue
                lines += ["", "[[public_transport.directions]]", f'id = "direction_{index}"', f"label = {quote(label)}", f"order = {index}", f"max_items = {int(_first(form, f'transport_direction_max_{index}', '3'))}", "destination_terms = [" + ", ".join(quote(term) for term in terms) + "]"]

    old_ventilation_enabled = bool(dict(old.get("ventilation", {})).get("enabled", True))
    ventilation_enabled = checked(_first(form, "ventilation_enabled", "on" if old_ventilation_enabled else ""))
    lines += ["", "[ventilation]", f"enabled = {str(ventilation_enabled).lower()}", f"minimum_temperature_difference = {float(_first(form, 'minimum_temperature_difference', '1'))}", f"maximum_wind_speed = {float(_first(form, 'maximum_wind_speed', '50'))}", f"maximum_rain_probability = {float(_first(form, 'maximum_rain_probability', '70'))}", f"consider_rain = {str(checked(_first(form, 'ventilation_consider_rain'))).lower()}", f"forecast_hours = {int(_first(form, 'forecast_hours', '36'))}"]
    lines += printer_configuration_lines(form, old)
    if _module_enabled(form, "spotify") or "music_provider" in form or bool(old.get("spotify")):
        music_provider = _first(form, "music_provider", str(dict(old.get("spotify", {})).get("provider", "spotify")))
        from curnt.services.spotify_direct import DIRECT_ENTITY_ID
        if music_provider not in {"spotify", "music_assistant", "spotify_direct"}:
            raise ValueError("Unbekannte Musik-Datenquelle")
        music_source = _first(form, "spotify_source", str(dict(old.get("spotify", {})).get("source", ""))) if music_provider in {"spotify", "spotify_direct"} else ""
        ha_music_entity = _first(form, "spotify_entity", str(dict(old.get("spotify", {})).get("ha_entity", dict(old.get("entities", {})).get("spotify_entity", ""))))
        if ha_music_entity == DIRECT_ENTITY_ID:
            ha_music_entity = str(dict(old.get("spotify", {})).get("ha_entity", ""))
        music_entity = DIRECT_ENTITY_ID if music_provider == "spotify_direct" else ha_music_entity
        lines += ["", "[spotify]", f"provider = {quote(music_provider)}", f"entity = {quote(music_entity)}", f"source = {quote(music_source)}"]
        subline = checked(_first(form, "spotify_radio_subline", "")) if "spotify_radio_subline_present" in form else bool(dict(old.get("spotify", {})).get("radio_subline", True))
        lines.append(f"radio_subline = {str(subline).lower()}")
        drift = checked(_first(form, "spotify_ambient_drift", "on" if dict(old.get("spotify", {})).get("ambient_drift") is True else ""))
        lines.append(f"ambient_drift = {str(drift).lower()}")
        if ha_music_entity:
            lines.append(f"ha_entity = {quote(ha_music_entity)}")

    old_wifi = dict(old.get("wifi_qr", {}))
    wifi_enabled = checked(_first(form, "wifi_qr_enabled"))
    wifi_password = _first(form, "wifi_password") or str(old_wifi.get("password", ""))
    lines += ["", "[wifi_qr]",
              f"enabled = {str(wifi_enabled).lower()}",
              f"ssid = {quote(_first(form, 'wifi_ssid', str(old_wifi.get('ssid', ''))))}",
              f"security = {quote(_first(form, 'wifi_security', str(old_wifi.get('security', 'WPA'))))}",
              f"password = {quote(wifi_password)}",
              f"hidden = {str(checked(_first(form, 'wifi_hidden'))).lower()}",
              f"visibility_seconds = {int(_first(form, 'wifi_visibility_seconds', str(old_wifi.get('visibility_seconds', 180))))}"]

    lines += ["", "[input]", f"enabled = {str(touch_enabled).lower()}"]
    if not touch_enabled:
        lines.append("touch_sensors = []")
    else:
        side_values = [_first(form, "touch_side", "left")] if touch_count == 1 else ["left", "right"]
        for side in side_values:
            if side not in {"left", "right"}: side = "left"
            prefix = f"touch_{side}"
            lines += ["", "[[input.touch_sensors]]", f'id = "{side}"', 'type = "ttp223"', "enabled = true", f"gpio = {int(_first(form, prefix + '_gpio', _first(form, 'touch_gpio', '22') if side == 'left' else '23'))}", f"active_state = {quote(_first(form, prefix + '_active_state', 'high'))}", f"debounce_ms = {int(_first(form, prefix + '_debounce_ms', '80'))}", f"double_tap_ms = {int(_first(form, prefix + '_double_tap_ms', '450'))}", f"hold_enabled = {str(checked(_first(form, prefix + '_hold_enabled'))).lower()}", f"hold_ms = {int(_first(form, prefix + '_hold_ms', '1500'))}", f"hold_feedback_ms = {int(_first(form, prefix + '_hold_feedback_ms', '1000'))}", "", "[input.touch_sensors.actions]", 'single_tap = "context_action"', f"double_tap = {quote(_first(form, prefix + '_double_tap', 'show_wifi_qr'))}", f"hold = {quote(_first(form, prefix + '_hold_action', 'none'))}", "", "[input.touch_sensors.feedback]", f"enabled = {str(checked(_first(form, prefix + '_feedback'))).lower()}", f"duration_ms = {int(_first(form, prefix + '_feedback_ms', '300'))}"]

    # Semantic button actions are master-owned and independent of the physical
    # input implementation. Remote ESP buttons and local TTP223 sensors use the
    # same map. If this page did not post button controls, preserve the map.
    posted_button_ids = [str(v).strip() for v in form.get("input_button_id", []) if str(v).strip()]
    old_input = dict(old.get("input", {})) if isinstance(old.get("input", {}), dict) else {}
    old_actions = dict(old_input.get("actions", {})) if isinstance(old_input.get("actions", {}), dict) else {}
    action_ids = posted_button_ids or list(old_actions.keys())
    seen_action_ids = set()
    for button_id in action_ids:
        if button_id in seen_action_ids: continue
        seen_action_ids.add(button_id)
        previous = dict(old_actions.get(button_id, {})) if isinstance(old_actions.get(button_id), dict) else {}
        safe_field = button_id
        single = _first(form, f"input_{safe_field}_single_tap", str(previous.get("single_tap", "none"))) if posted_button_ids else str(previous.get("single_tap", "none"))
        double = _first(form, f"input_{safe_field}_double_tap", str(previous.get("double_tap", "none"))) if posted_button_ids else str(previous.get("double_tap", "none"))
        hold = _first(form, f"input_{safe_field}_hold", str(previous.get("hold", "none"))) if posted_button_ids else str(previous.get("hold", "none"))
        lines += ["", f"[input.actions.{quote(button_id)}]", f"single_tap = {quote(single or 'none')}", f"double_tap = {quote(double or 'none')}", f"hold = {quote(hold or 'none')}"]

    text = "\n".join(lines) + "\n"
    parsed = tomllib.loads(text)
    raise_for_errors(validate_config(
        parsed,
        require_credentials=True,
        validate_display_hardware=validate_display_hardware,
    ))
    return text

def _get(data: dict, *path: str, default=""):
    value = data
    for key in path:
        if not isinstance(value, dict):
            return default
        value = value.get(key, default)
    return value

def render_page(message: str="", entities: list[dict[str, str]] | None=None, data: dict | None=None, csrf_token: str="", username: str="", discovery: DiscoveryResult | None=None, transport_setup: TransportSetupAnalysis | None=None, ha_states: list[dict] | None=None, active_page: str="start", ha_connected: bool | None=None, ha_entity_count: int | None=None, ha_cache_updated_at: int | None=None, current_device_id: str="", *, initial_module: str=""):
    from curnt.web_setup_views import render_page as _impl
    return _impl(message, entities, data, csrf_token, username, discovery, transport_setup, ha_states, active_page, ha_connected, ha_entity_count, ha_cache_updated_at, current_device_id, initial_module=initial_module)

def render_module_builder(username: str, csrf_token: str, message: str="", data: dict | None=None, current_device_id: str=""):
    from curnt.web_module_builder import render_module_builder as _impl; return _impl(username, csrf_token, message, data, current_device_id)

def render_restarting(return_page: str="start", current_device_id: str=""):
    from curnt.web_setup_views import render_restarting as _impl; return _impl(return_page, current_device_id)

def render_diagnostics(data: dict, username: str, csrf_token: str, message: str="", current_device_id: str=""):
    from curnt.web_setup_views import render_diagnostics as _impl
    return _impl(data, username, csrf_token, message, current_device_id)

def system_timezone():
    from curnt.web_setup_views import system_timezone as _impl; return _impl()

SETUP_STEPS = ("Dieses CURNT", "Hardware", "Verbindung", "Module", "Fertig")

def render_setup_wizard(step: int=0, message: str="", discovered_nodes: list | None = None):
    from curnt.web_setup_views import render_setup_wizard as _impl; return _impl(step, message, discovered_nodes)

def render_login(message: str=""):
    from curnt.web_setup_views import render_login as _impl; return _impl(message)

def __getattr__(name: str):
    # Resolve the HTTP handler lazily while web_setup itself is initialized.
    if name == "Handler":
        from curnt.web_setup_server import Handler
        return Handler
    raise AttributeError(name)

def main() -> None:
    # Import only after web_setup finished defining the aliases consumed by
    # web_setup_server, avoiding a circular import.
    from curnt.web_setup_server import Handler
    import logging
    # Focused temporary diagnostic logger, without enabling unrelated debug logs.
    diag = logging.getLogger('curnt.music_diag')
    diag.setLevel(logging.INFO if os.environ.get("CURNT_MUSIC_DIAG") == "1" else logging.WARNING)
    if not diag.handlers:
        output = logging.StreamHandler()
        output.setFormatter(logging.Formatter('%(name)s thread=%(thread)d %(message)s'))
        diag.addHandler(output)
    diag.propagate = False
    from curnt.services.tufty_timer import start_worker
    from curnt.web_context import store_for
    start_worker(CONFIG_PATH.parent / 'tufty_music.json',
                 lambda: store_for(CONFIG_PATH).local_role() in {'active', 'standalone'})
    from curnt.services.silk_discovery import start_worker as start_discovery
    start_discovery(CONFIG_PATH.parent,lambda: store_for(CONFIG_PATH).local_role() in {'active','standalone'})
    print(f"CURNT Websetup: http://{socket.gethostname()}.local:{PORT}")
    import threading
    from curnt.tufty_tls import TuftyHTTPSServer, context, PORT as TLS_PORT
    with ThreadingHTTPServer((HOST, PORT), Handler) as web:
        try:
            tls_context=context(CONFIG_PATH.parent)
        except Exception:
            # Keep the browser recovery/restore UI reachable, but never
            # accept an unverified or plain-text Tufty connection.
            import logging
            logging.exception('Tufty TLS unavailable; restore a valid identity or check master clock')
            tls_context=None
        with TuftyHTTPSServer((HOST, TLS_PORT), Handler, tls_context, CONFIG_PATH.parent) as tls:
            print(f"CURNT Tufty HTTPS: port {TLS_PORT}")
            threading.Thread(target=tls.serve_forever, daemon=True).start()
            try:
                web.serve_forever()
            finally:
                tls.shutdown()

if __name__ == "__main__":
    main()
