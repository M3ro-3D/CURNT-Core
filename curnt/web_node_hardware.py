from __future__ import annotations

from typing import Any, Mapping

from curnt.gen2.state import NodeHardware, normalize_lighting_segments, GOODDISPLAY_PANEL, normalize_refresh_policy, FULL_REFRESH_DRIVERS, normalize_full_refresh_driver


def _first(form: Mapping[str, list[str]], *names: str, default: str = "") -> str:
    for name in names:
        values = form.get(name)
        if values:
            return str(values[0])
    return str(default)


def _present(form: Mapping[str, list[str]], *names: str) -> bool:
    return any(name in form for name in names)


def _checked(form: Mapping[str, list[str]], *names: str, default: bool = False) -> bool:
    for name in names:
        if name in form:
            values = form.get(name) or []
            value = str(values[0]).strip().lower() if values else ""
            return value in {"1", "true", "yes", "on", "checked"}
    return bool(default)


def node_hardware_from_web_form(
    form: Mapping[str, list[str]],
    previous: NodeHardware,
) -> NodeHardware:
    """Parse local physical hardware from either full-master or node-local UI.

    Physical hardware has one contract regardless of the current role.  The
    active-master form historically used unprefixed field names while the
    Satellite/Standby form used ``node_*`` names; this parser deliberately
    accepts both and preserves fields that a smaller role-specific form does
    not expose.
    """
    panel = _first(form, "node_display_panel", "display_panel", default=previous.panel).strip() or previous.panel
    if panel not in {"waveshare_7in5_v2", "waveshare_7in5b_v1", "waveshare_7in5b_v2", "waveshare_7in5b_v3_bwr", "gooddisplay_gdey075t7"}:
        raise ValueError("Unbekanntes E-Ink-Panel.")

    refresh_policy = _first(form, "node_refresh_policy", "display_refresh_policy", default=previous.refresh_policy if previous.panel == panel else "mixed")
    if panel == GOODDISPLAY_PANEL and refresh_policy not in {"mixed", "full_only"}:
        raise ValueError("Ungültiger Refresh-Modus.")
    refresh_policy = normalize_refresh_policy(panel, refresh_policy)
    full_refresh_driver = _first(form, "node_full_refresh_driver", "display_full_refresh_driver", default=previous.full_refresh_driver if previous.panel == panel else "waveshare")
    if panel == GOODDISPLAY_PANEL and full_refresh_driver not in FULL_REFRESH_DRIVERS:
        raise ValueError("Ungültiger Full-Refresh-Treiber.")
    full_refresh_driver = normalize_full_refresh_driver(panel, full_refresh_driver)

    hat_revision = _first(form, "node_display_hat_revision", "display_hat_revision", default=previous.hat_revision).strip() or previous.hat_revision
    if hat_revision not in {"2.2", "2.3"}:
        raise ValueError("Unbekannte HAT-Revision.")

    requested_orientation = _first(form, "node_display_orientation", "display_orientation", default=previous.orientation).strip().lower()
    if requested_orientation not in {"", "portrait"}:
        raise ValueError("Querformat ist in dieser CURNT-Version noch nicht verfügbar.")
    orientation = "portrait"

    previous_lighting = dict(previous.lighting or {})
    light_type = _first(form, "node_lighting_type", "lighting_type", default=str(previous_lighting.get("type", "none"))).strip().lower() or "none"
    if light_type not in {"none", "cob", "ws2812", "sk6812"}:
        raise ValueError("Ungültiger Beleuchtungstyp.")

    if light_type == "none":
        lighting: dict[str, Any] = {"type": "none"}
    elif light_type == "cob":
        gpio = int(_first(form, "node_lighting_gpio", "cob_gpio", default=str(previous_lighting.get("gpio", 13))) or 13)
        lighting = {"type": "cob", "gpio": gpio}
    else:
        gpio = int(_first(form, "node_lighting_gpio", "addressable_gpio", default=str(previous_lighting.get("gpio", 12))) or 12)
        led_count = max(1, int(_first(form, "node_led_count", "led_count", default=str(previous_lighting.get("led_count", 60))) or 60))
        pixel_order = _first(
            form,
            "node_pixel_order",
            "pixel_order",
            default=str(previous_lighting.get("pixel_order", "GRB" if light_type == "ws2812" else "GRBW")),
        ).strip().upper() or ("GRB" if light_type == "ws2812" else "GRBW")
        old_segments = dict(previous_lighting.get("segments", {})) if isinstance(previous_lighting.get("segments", {}), dict) else {}
        raw_segments: dict[str, dict[str, int]] = {}
        segment_fields_present = False
        for side in ("right", "top", "left", "bottom"):
            previous_side = dict(old_segments.get(side, {})) if isinstance(old_segments.get(side, {}), dict) else {}
            start_names = (f"node_segment_{side}_start", f"segment_{side}_start")
            end_names = (f"node_segment_{side}_end", f"segment_{side}_end")
            segment_fields_present = segment_fields_present or _present(form, *start_names, *end_names)
            raw_segments[side] = {
                "start": int(_first(form, *start_names, default=str(previous_side.get("start", 0))) or 0),
                "end": int(_first(form, *end_names, default=str(previous_side.get("end", 0))) or 0),
            }
        lighting = {
            "type": light_type,
            "gpio": gpio,
            "led_count": led_count,
            "pixel_order": pixel_order,
            "segments": normalize_lighting_segments(raw_segments, led_count, require_complete=segment_fields_present),
            # Both hardware forms own this physical switch. An unchecked HTML
            # checkbox is intentionally absent from the POST and therefore means
            # Pi-powered LEDs / limiter enabled.
            "external_power": _checked(form, "node_external_power", "external_power", default=False),
        }

    previous_by_side: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(previous.inputs or []):
        if not isinstance(item, dict):
            continue
        side = str(item.get("id", "")).lower().replace("_touch", "").strip()
        if side not in {"left", "right"}:
            side = "left" if index == 0 else "right"
        previous_by_side[side] = dict(item)

    count_default = len(previous.inputs or [])
    touch_count = max(0, min(2, int(_first(form, "node_touch_count", "touch_count", default=str(count_default)) or 0)))
    side_order = ["left", "right"]
    if touch_count == 1:
        chosen = _first(form, "touch_side", default=(next(iter(previous_by_side), "left"))).strip().lower()
        side_order = [chosen if chosen in {"left", "right"} else "left"]

    inputs: list[dict[str, Any]] = []
    for side in side_order[:touch_count]:
        old = previous_by_side.get(side, {})
        gpio_default = 22 if side == "left" else 23
        gpio = int(_first(form, f"node_touch_{side}_gpio", f"touch_{side}_gpio", default=str(old.get("gpio", gpio_default))) or gpio_default)
        sensor = {
            "id": side,
            "type": "ttp223",
            "enabled": True,
            "gpio": gpio,
            "active_state": _first(form, f"touch_{side}_active_state", default=str(old.get("active_state", "high"))).strip().lower() or "high",
            "debounce_ms": int(_first(form, f"touch_{side}_debounce_ms", default=str(old.get("debounce_ms", 80))) or 80),
            "double_tap_ms": int(_first(form, f"touch_{side}_double_tap_ms", default=str(old.get("double_tap_ms", 450))) or 450),
            "hold_enabled": (
                _checked(form, f"touch_{side}_hold_enabled", default=False)
                if _present(form, f"touch_{side}_hold_enabled", f"touch_{side}_hold_ms", f"touch_{side}_hold_feedback_ms")
                else bool(old.get("hold_enabled", True))
            ),
            "hold_ms": int(_first(form, f"touch_{side}_hold_ms", default=str(old.get("hold_ms", 1500))) or 1500),
            "hold_feedback_ms": int(_first(form, f"touch_{side}_hold_feedback_ms", default=str(old.get("hold_feedback_ms", 1000))) or 1000),
        }
        old_feedback = dict(old.get("feedback", {})) if isinstance(old.get("feedback", {}), dict) else {}
        feedback_present = _present(form, f"touch_{side}_feedback") or _present(form, f"touch_{side}_feedback_ms")
        if feedback_present or "feedback" in old:
            sensor["feedback"] = {
                "enabled": (
                    _checked(form, f"touch_{side}_feedback", default=False)
                    if feedback_present else bool(old_feedback.get("enabled", True))
                ),
                "duration_ms": max(50, int(_first(
                    form, f"touch_{side}_feedback_ms",
                    default=str(old_feedback.get("duration_ms", 300)),
                ) or 300)),
            }
        if sensor["active_state"] not in {"high", "low"}:
            raise ValueError("Ungültige Signalart für TTP223.")
        inputs.append(sensor)

    battery_operation = (
        _checked(form, "node_battery_operation", "battery_operation", default=False)
        if _present(form, "node_battery_operation", "battery_operation", "power_settings_present")
        else bool(dict(previous.power or {}).get("battery_operation", False))
    )

    return NodeHardware(
        panel=panel,
        orientation=orientation,
        adapter=previous.adapter,
        hat_revision=hat_revision,
        lighting=lighting,
        inputs=inputs,
        power={"battery_operation": battery_operation},
        revision=previous.revision,
        refresh_policy=refresh_policy,
        full_refresh_driver=full_refresh_driver,
    )


REFRESH_POLICY_CSS = r"""
.gooddisplay-refresh-policy{display:none}
.grid:has(>label>select:is([name="display_panel"],[name="node_display_panel"])>option[value="gooddisplay_gdey075t7"]:checked):not(:has(input[name="local_display_enabled"]:not(:checked)))>.gooddisplay-refresh-policy{display:block}
"""


def render_refresh_policy(policy: str, *, local: bool, prefix: str = "display", label: str = "Refresh-Modus") -> str:
    disabled = "" if local else " disabled"
    mixed = " selected" if policy != "full_only" else ""
    full = " selected" if policy == "full_only" else ""
    return (
        f'<label class="gooddisplay-refresh-policy">{label}'
        f'<select name="{prefix}_refresh_policy" data-save-scope="hardware"{disabled}>'
        f'<option value="mixed"{mixed}>Fast + Full Refresh</option>'
        f'<option value="full_only"{full}>Nur Full Refresh</option></select>'
        '<small>Fast + Full: Nach fünf Fast Refreshs folgt ein Full Refresh. '
        'Nur Full: Jede tatsächliche Aktualisierung verwendet einen Full Refresh. '
        'Die Mindestintervalle bleiben unverändert.</small></label>'
    )


def render_full_refresh_driver(driver: str, *, local: bool, prefix: str = "display", label: str = "Full-Refresh-Treiber") -> str:
    disabled = "" if local else " disabled"
    options = "".join(
        f'<option value="{key}"{" selected" if driver == key else ""}>{name}</option>'
        for key, name in (("waveshare", "Waveshare-kompatibel (bisher)"), ("gooddisplay", "Good Display Native (Test)"), ("gxepd2", "GxEPD2-inspiriert (Test)"))
    )
    return (
        f'<label class="gooddisplay-refresh-policy">{label}'
        f'<select name="{prefix}_full_refresh_driver" data-save-scope="hardware"{disabled}>{options}</select>'
        '<small>Nur für GDEY075T7. Alternative Full-Refresh-Ansteuerungen sind experimentell. '
        'Fast Refresh und Mindestintervalle bleiben unverändert.</small></label>'
    )
