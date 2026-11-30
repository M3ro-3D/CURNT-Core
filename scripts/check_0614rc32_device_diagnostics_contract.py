#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
diag=(root/'curnt/web_setup_aux_views.py').read_text(encoding='utf-8')
assert 'selected_is_local_master' in diag
assert 'Never label local MoD probes as diagnostics of a selected remote node.' in diag
assert 'selected_platform == "esp32"' in diag
assert '<h2>Akku &amp; Kalibrierung</h2>' in diag
for key in ('estimated_battery_percent','battery_voltage_v','estimated_remaining_mah','cycle_capacity_mah','measurement_interval_seconds','measurement_age_seconds','measured_this_wake'):
    assert key in diag
assert 'Kalibrierungsdaten als CSV exportieren' in diag
assert 'ESP / Power-Diagnose' in diag
assert 'if selected_is_local_master else' in diag
print('rc32 device diagnostics contract: OK')
