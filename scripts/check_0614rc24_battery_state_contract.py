from pathlib import Path
import tempfile

from curnt.node_diagnostics import ingest_battery, load

root = Path(__file__).resolve().parents[1]
server = (root / 'curnt/gen2/node_server.py').read_text(encoding='utf-8')
remote = (root / 'curnt/remote_output.py').read_text(encoding='utf-8')
renderer = (root / 'curnt/content_renderer.py').read_text(encoding='utf-8')
web = (root / 'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')

# Missing/empty wake telemetry must not clear last-known state.
assert 'merged_stats = dict(current_member.battery_stats or {})' in server
assert 'if isinstance(stats, dict) and stats:' in server
assert 'ingest_node_battery' in server

# Remote rendering consumes persisted Node telemetry, optionally projects an
# explicitly versioned EE04 presentation reference, and never schedules a wake.
assert 'display_estimate(battery_stats)' in remote
assert 'reference_for_legacy_ee04' in (root / 'curnt/battery_calibration.py').read_text(encoding='utf-8')
assert 'battery_percent=battery_percent' in remote
assert 'battery_voltage_v' not in remote
assert 'battery_percent: float | None = None' in renderer
assert 'label = f"{int(round(battery_percent))} %"' in renderer
assert 'od.rounded_rectangle(body_box' in renderer
assert 'design == "curnt"' in renderer

# UI semantics distinguish measured voltage from estimated capacity values.
for marker in ('Ladezustand ≈', 'Spannung', 'Restkapazität ≈', 'Nennkapazität', 'Messquelle EE04 ADC'):
    assert marker in web, marker

# Diagnostics preserve last-known battery fields by merge.
with tempfile.TemporaryDirectory() as td:
    private = Path(td)
    ingest_battery(private, 'node-test', {
        'battery_voltage_v': 3.97,
        'estimated_battery_percent': 83.0,
        'estimated_remaining_mah': 3320.0,
        'cycle_capacity_mah': 4000,
        'estimate_source': 'ee04_voltage_curve',
        'measured_this_wake': True,
    })
    ingest_battery(private, 'node-test', {
        'measurement_age_seconds': 600,
        'measured_this_wake': False,
    })
    battery = load(private, 'node-test')['battery']
    assert battery['estimated_battery_percent'] == 83.0
    assert battery['battery_voltage_v'] == 3.97
    assert battery['measurement_age_seconds'] == 600
    assert battery['measured_this_wake'] is False

print('rc24 battery state contract: OK')
