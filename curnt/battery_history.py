from __future__ import annotations
from curnt.gen2.handover_guard import statistics_write

import csv
import io
import json
import os
import time
from pathlib import Path
from typing import Any, Mapping

_FIELDS = ("timestamp", "device_id", "battery_voltage_v", "estimated_battery_percent", "cycle_capacity_mah", "firmware_version", "wake_count", "refresh_count", "full_refresh_count", "fast_refresh_count", "awake_seconds", "sleep_seconds")


def _dir(private_dir: Path) -> Path:
    return Path(private_dir) / "battery_history"


def _path(private_dir: Path, device_id: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(device_id))[:160]
    return _dir(private_dir) / f"{safe}.jsonl"


@statistics_write(global_file=False)
def append_measurement(private_dir: Path, device_id: str, stats: Mapping[str, Any], *, firmware_version: str = "", timestamp: float | None = None) -> bool:
    """Append one *real* node measurement. Cached HELLO telemetry is ignored."""
    if stats.get("measured_this_wake") is not True:
        return False
    try:
        voltage = float(stats["battery_voltage_v"])
    except (KeyError, TypeError, ValueError):
        return False
    if not (0.0 < voltage < 10.0):
        return False
    point: dict[str, Any] = {
        "timestamp": float(timestamp if timestamp is not None else time.time()),
        "device_id": str(device_id),
        "battery_voltage_v": voltage,
        "firmware_version": str(firmware_version or "")[:120],
    }
    for key in ("estimated_battery_percent", "cycle_capacity_mah"):
        try:
            point[key] = float(stats[key])
        except (KeyError, TypeError, ValueError):
            point[key] = None
    # These are cumulative, node-owned counters from the ESP. Persist only what
    # the node actually reports; older samples intentionally remain blank.
    for key in ("wake_count", "refresh_count", "full_refresh_count", "fast_refresh_count", "awake_seconds", "sleep_seconds"):
        try:
            value = int(stats[key])
            point[key] = value if value >= 0 else None
        except (KeyError, TypeError, ValueError):
            point[key] = None
    # Never infer charging/external power. Persist only explicit trustworthy values.
    for key in ("charging", "external_power"):
        if key in stats and isinstance(stats[key], bool):
            point[key] = stats[key]
    path = _path(private_dir, device_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Read only the last complete record for deduplication. Never truncate
    # historical samples: long-running calibration data is permanent.
    last = _last_measurement(path)
    if last is not None:
        try:
            duplicate = (abs(float(point["timestamp"]) - float(last.get("timestamp", 0))) < 120
                         and abs(voltage - float(last.get("battery_voltage_v", -99))) < 1e-6
                         and str(last.get("firmware_version", "")) == point["firmware_version"])
        except (TypeError, ValueError):
            duplicate = False
        if duplicate:
            return False
    line = json.dumps(point, ensure_ascii=False, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())
    return True


def _last_measurement(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            pos = handle.tell()
            buffer = b""
            while pos > 0:
                take = min(4096, pos)
                pos -= take
                handle.seek(pos)
                buffer = handle.read(take) + buffer
                lines = buffer.splitlines()
                # A trailing incomplete write is not a valid record.
                if not buffer.endswith(b"\n"):
                    lines = lines[:-1]
                for line in reversed(lines):
                    try:
                        item = json.loads(line)
                        if isinstance(item, dict):
                            return item
                    except (ValueError, UnicodeDecodeError):
                        continue
                if pos == 0:
                    break
    except OSError:
        return None
    return None


def load(private_dir: Path, device_id: str) -> list[dict[str, Any]]:
    path = _path(private_dir, device_id)
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        rows.append(item)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return []
    return rows


def _counter_snapshot(row: Mapping[str, Any]) -> dict[str, int] | None:
    """Return a trustworthy cumulative activity snapshot or None.

    A percentage transition must never be anchored to a legacy calibration row
    that predates activity counters.  Requiring the three counters used by the
    UI keeps the baseline explicit and prevents a single old row from making
    all later transitions blank.
    """
    snapshot: dict[str, int] = {}
    for key in ("wake_count", "refresh_count", "awake_seconds"):
        try:
            value = int(row[key])
        except (KeyError, TypeError, ValueError):
            return None
        if value < 0:
            return None
        snapshot[key] = value
    for key in ("full_refresh_count", "fast_refresh_count"):
        try:
            value = int(row[key])
        except (KeyError, TypeError, ValueError):
            continue
        if value >= 0:
            snapshot[key] = value
    return snapshot


def transition_activity(rows: list[dict[str, Any]]) -> list[dict[str, Any] | None]:
    """Return node-owned activity deltas at estimated percentage transitions.

    Legacy calibration rows may not contain activity counters.  The baseline
    for a percentage level therefore becomes the *first trustworthy counter
    snapshot observed while that level is active*, rather than blindly the
    first row for that percentage.  Once a trustworthy baseline exists it is
    kept until the percentage changes, so the next transition remains usable.

    If CURNT starts collecting counters part-way through a percentage level,
    the next transition is explicitly marked as a partial interval instead of
    inventing activity for the missing earlier part.
    """
    result: list[dict[str, Any] | None] = [None] * len(rows)

    # ADC estimates can briefly sag under load and recover on the next real
    # measurement.  A transient sag does not necessarily return to the exact
    # previous rounded percentage (for example 91 -> 84 -> 90).  Treat a
    # one-sample *local minimum* as an isolated excursion for transition
    # accounting whenever both neighbouring real measurements are higher.
    # The raw measurement remains visible in history/CSV; only the percentage
    # state machine ignores it.  Genuine discharge such as 91 -> 84 -> 83 or
    # a sustained 91 -> 84 -> 84 is therefore left untouched.
    raw_pct: list[int | None] = []
    for item in rows:
        try:
            raw_pct.append(int(round(float(item.get("estimated_battery_percent")))))
        except (TypeError, ValueError):
            raw_pct.append(None)
    effective_pct = list(raw_pct)
    for pos in range(1, len(raw_pct) - 1):
        before, here, after = raw_pct[pos - 1], raw_pct[pos], raw_pct[pos + 1]
        if before is not None and here is not None and after is not None and here < before and here < after:
            # Bridge the sag to the previous stable level.  If the recovered
            # value differs (91 -> 84 -> 90), the real transition is then
            # accounted at the recovered sample using the original baseline.
            effective_pct[pos] = before

    current_pct: int | None = None
    level_started_at: float | None = None
    baseline_index: int | None = None
    baseline_is_partial = False

    for idx, row in enumerate(rows):
        pct = effective_pct[idx]
        if pct is None:
            continue

        try:
            row_timestamp = float(row["timestamp"])
        except (KeyError, TypeError, ValueError):
            row_timestamp = None
        snapshot = _counter_snapshot(row)

        if current_pct is None:
            current_pct = pct
            level_started_at = row_timestamp
            if snapshot is not None:
                baseline_index = idx
            continue

        if pct == current_pct:
            # Critical migration behaviour: an old first row without counters
            # must not poison this percentage level forever.  Adopt the first
            # later trustworthy snapshot as the baseline.
            if baseline_index is None and snapshot is not None:
                baseline_index = idx
                baseline_is_partial = True
            continue

        delta: dict[str, Any] = {}
        if baseline_index is not None and snapshot is not None:
            base = rows[baseline_index]
            base_snapshot = _counter_snapshot(base)
            if base_snapshot is not None:
                counters_valid = True
                for key in ("wake_count", "refresh_count", "awake_seconds", "full_refresh_count", "fast_refresh_count"):
                    if key not in base_snapshot or key not in snapshot:
                        continue
                    before, after = base_snapshot[key], snapshot[key]
                    if after < before:
                        counters_valid = False
                        break
                    delta[key] = after - before
                if not counters_valid:
                    delta = {}
                elif row_timestamp is not None:
                    try:
                        base_ts = float(base["timestamp"])
                        delta["elapsed_seconds"] = int(round(max(0.0, row_timestamp - base_ts)))
                    except (KeyError, TypeError, ValueError):
                        pass
                if delta and baseline_is_partial:
                    delta["partial_interval"] = True

        result[idx] = delta or None

        # Start the new percentage level.  The transition row itself is the
        # ideal baseline because it carries counters from the exact wake in
        # which the new ADC estimate became visible.
        current_pct = pct
        level_started_at = row_timestamp
        baseline_index = idx if snapshot is not None else None
        baseline_is_partial = False

    return result


def csv_bytes(private_dir: Path, device_id: str, *, reference_curve: str = "", full_voltage_v: float | None = None) -> bytes:
    """Raw CSV by default; opt-in versioned comparisons, never modifying rows."""
    from curnt.battery_calibration import CURVE_ID, NODE_CURVE_ID, reference_percent, node_full_voltage, FULL_REFERENCE_KEY
    if reference_curve not in ("", CURVE_ID, NODE_CURVE_ID):
        raise ValueError("Unbekannte Akku-Referenzkurve")
    if reference_curve == NODE_CURVE_ID and node_full_voltage({FULL_REFERENCE_KEY: full_voltage_v}) is None:
        raise ValueError("Nodekalibrierung nicht verfügbar")
    out = io.StringIO(newline="")
    fields = list(_FIELDS) + ["charging", "external_power"]
    if reference_curve:
        fields += ["reference_percent", "reference_curve"]
        if reference_curve == NODE_CURVE_ID:
            fields += ["reference_full_voltage_v", "reference_zero_voltage_v"]
    writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for original in load(private_dir, device_id):
        if not reference_curve:
            writer.writerow(original)
        else:
            row = dict(original)
            dynamic = full_voltage_v if reference_curve == NODE_CURVE_ID else None
            derived = reference_percent(row.get("battery_voltage_v"), full_voltage_v=dynamic)
            row["reference_percent"] = round(derived, 2) if derived is not None else None
            row["reference_curve"] = reference_curve if derived is not None else ""
            if reference_curve == NODE_CURVE_ID:
                row["reference_full_voltage_v"] = full_voltage_v
                row["reference_zero_voltage_v"] = 3.10
            writer.writerow(row)
    return out.getvalue().encode("utf-8-sig")
