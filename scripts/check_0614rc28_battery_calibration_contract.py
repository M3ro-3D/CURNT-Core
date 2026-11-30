#!/usr/bin/env python3
from pathlib import Path
import tempfile
from curnt.battery_history import append_measurement, load, csv_bytes
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    p=Path(td)
    cached={"measured_this_wake":False,"battery_voltage_v":3.91,"estimated_battery_percent":80,"cycle_capacity_mah":4000}
    measured={"measured_this_wake":True,"battery_voltage_v":3.90,"estimated_battery_percent":79,"cycle_capacity_mah":4000}
    assert not append_measurement(p,"pink",cached,firmware_version="esp50",timestamp=1000)
    assert append_measurement(p,"pink",measured,firmware_version="esp50",timestamp=1100)
    assert not append_measurement(p,"pink",measured,firmware_version="esp50",timestamp=1150)
    rows=load(p,"pink"); assert len(rows)==1 and rows[0]["battery_voltage_v"]==3.90
    assert b"battery_voltage_v" in csv_bytes(p,"pink")
src=(root/'curnt/gen2/node_server.py').read_text()
ui=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'append_battery_measurement' in src and 'measured_this_wake' in (root/'curnt/battery_history.py').read_text()
assert ('Akkuhistorie / Kalibrierung' in ui or 'Akku &amp; Kalibrierung' in ui) and ('CSV exportieren' in ui or 'Kalibrierungsdaten als CSV exportieren' in ui)
print('rc28 battery calibration contract: ok')
