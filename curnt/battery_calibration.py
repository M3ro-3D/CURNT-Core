"""Versioned display/notification estimate for legacy Seeed EE04 telemetry.

The ESP32 owns its measured voltage and original reported percentage. Never
rewrite a node's battery_stats, historical JSONL, or the original CSV column.
This *reference* estimate is a Master-owned presentation policy, not a fuel
gauge, a hardware shutdown threshold, or an ADC calibration.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

# Explicit source gate: only legacy EE04 ADC voltage estimates are projected.
# Nodes advertising a newer/different estimation scheme remain authoritative.
LEGACY_SOURCE = "ee04_voltage_curve"
CURVE_ID = "ee04_ocv_reference_v1"
CURVE_LABEL = "EE04-Referenzkurve V1 (3,00–4,20 V)"
NODE_CURVE_ID = "ee04_ocv_node_full_v2"
NODE_CURVE_LABEL = "EE04-Nodekalibrierung V2"
NODE_ZERO_V = 3.10  # Software-Anzeigenullpunkt, KEIN Hardware-Abschaltwert.
FULL_REFERENCE_KEY = "battery_full_voltage_v"
FULL_REFERENCE_MIN_V = 3.60
FULL_REFERENCE_MAX_V = 4.50

# Selected typical LiPo open-circuit reference curve (V, estimated SOC %).
# This is NOT an EE04-specific cell characterization. The lowest point is a
# user-chosen display endpoint, not an experimentally determined board limit.
POINTS = (
    (3.00, 0.0),
    (3.30, 2.0),
    (3.40, 5.0),
    (3.50, 12.0),
    (3.60, 22.0),
    (3.70, 38.0),
    (3.80, 52.0),
    (3.90, 65.0),
    (4.00, 78.0),
    (4.10, 90.0),
    (4.20, 100.0),
)


def node_full_voltage(stats: Mapping[str, Any] | None) -> float | None:
    """Explicit, validated Node-owned full-voltage reference (1S LiPo only).

    Never infer full voltage from a reported 100% or a historical maximum.
    Invalid and absent values are not calibrations.
    """
    if not isinstance(stats, Mapping):
        return None
    try:
        full = float(stats.get(FULL_REFERENCE_KEY))
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(full) or not FULL_REFERENCE_MIN_V <= full <= FULL_REFERENCE_MAX_V:
        return None
    return full


def merge_node_battery_stats(previous: Mapping[str, Any] | None,
                             incoming: Mapping[str, Any] | None) -> tuple[dict[str, Any], bool]:
    """Merge last-known authenticated HELLO telemetry without losing calibration.

    A missing/invalid full-voltage value must not silently undo a stored,
    valid Node-owned calibration. Returns (merged, calibration_changed).
    Caller is responsible for marking cluster state for a full standby backup.
    """
    merged = dict(previous or {})
    if not isinstance(incoming, Mapping) or not incoming:
        return merged, False
    fields = dict(incoming)
    before = node_full_voltage(merged)
    if FULL_REFERENCE_KEY in fields and node_full_voltage(fields) is None:
        fields.pop(FULL_REFERENCE_KEY)
    merged.update(fields)
    after = node_full_voltage(merged)
    return merged, before != after


def curve_id_for(stats: Mapping[str, Any] | None) -> str | None:
    if not isinstance(stats, Mapping) or str(stats.get("estimate_source", "")) != LEGACY_SOURCE:
        return None
    return NODE_CURVE_ID if node_full_voltage(stats) is not None else CURVE_ID


def curve_label_for(stats: Mapping[str, Any] | None) -> str:
    full = node_full_voltage(stats)
    if full is not None and curve_id_for(stats) == NODE_CURVE_ID:
        return f"EE04-Nodekalibrierung V2 (3,100–{full:.3f} V)"
    return CURVE_LABEL


def reference_percent(voltage: Any, *, full_voltage_v: Any = None) -> float | None:
    """Versioned 1S-LiPo reference estimate; original V1 stays reproducible.

    Supplying a *validated* Node full voltage maps the V1 shape to
    [3.100 V, node_full_voltage] without claiming measured cell capacity.
    """
    try:
        v = float(voltage)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(v) or not 2.5 <= v <= 4.5:
        return None
    if full_voltage_v is not None:
        full = node_full_voltage({FULL_REFERENCE_KEY: full_voltage_v})
        if full is None:
            return None
        if v <= NODE_ZERO_V:
            return 0.0
        if v >= full:
            return 100.0
        # Interpolate the same non-linear LiPo shape, normalized to the
        # individual, explicitly calibrated 100% endpoint.
        v = POINTS[0][0] + (v - NODE_ZERO_V) * (
            POINTS[-1][0] - POINTS[0][0]) / (full - NODE_ZERO_V)
    if v <= POINTS[0][0]:
        return 0.0
    for (low_v, low_pct), (high_v, high_pct) in zip(POINTS, POINTS[1:]):
        if v <= high_v:
            fraction = (v - low_v) / (high_v - low_v)
            return low_pct + fraction * (high_pct - low_pct)
    return 100.0


def reported_percent(stats: Mapping[str, Any] | None) -> float | None:
    try:
        pct = float((stats or {}).get("estimated_battery_percent"))
    except (TypeError, ValueError, OverflowError):
        return None
    return pct if math.isfinite(pct) and 0 <= pct <= 100 else None


def reference_for_legacy_ee04(stats: Mapping[str, Any] | None) -> float | None:
    if not isinstance(stats, Mapping) or str(stats.get("estimate_source", "")) != LEGACY_SOURCE:
        return None
    full = node_full_voltage(stats)
    return reference_percent(stats.get("battery_voltage_v"), full_voltage_v=full)


def display_estimate(stats: Mapping[str, Any] | None) -> tuple[float | None, str | None]:
    """Return presentation-only estimate and its derivation label.

    Raw node data is never mutated. A device-reported newer curve/measurement
    overrides this legacy migration rule automatically.
    """
    ref = reference_for_legacy_ee04(stats)
    if ref is not None:
        active_curve = curve_id_for(stats)
        if active_curve == NODE_CURVE_ID:
            # The ESP owns the calibrated estimate. Do not create a second,
            # conflicting percent curve on the Master. This reference remains
            # available for explicitly labelled diagnostic/CSV comparisons.
            node_percent = reported_percent(stats)
            return (node_percent if node_percent is not None else ref), active_curve
        return ref, active_curve
    return reported_percent(stats), None


def history_reference_percent(voltage: Any, stats: Mapping[str, Any] | None) -> float | None:
    """Opt-in comparison using the *current* calibration, not retroactive raw edits."""
    if curve_id_for(stats) is None:
        return None
    return reference_percent(voltage, full_voltage_v=node_full_voltage(stats))
