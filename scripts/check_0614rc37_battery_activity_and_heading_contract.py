from pathlib import Path
from tempfile import TemporaryDirectory
from curnt.battery_history import append_measurement, load, transition_activity, csv_bytes

with TemporaryDirectory() as td:
    root=Path(td)
    base={"measured_this_wake":True,"battery_voltage_v":4.10,"estimated_battery_percent":93,"cycle_capacity_mah":1000,"wake_count":10,"refresh_count":2,"full_refresh_count":1,"fast_refresh_count":1,"awake_seconds":50,"sleep_seconds":3000}
    assert append_measurement(root,"pink",base,firmware_version="esp50",timestamp=1000)
    same=dict(base,battery_voltage_v=4.09,wake_count=12,awake_seconds=60)
    assert append_measurement(root,"pink",same,firmware_version="esp50",timestamp=1600)
    changed=dict(base,battery_voltage_v=4.07,estimated_battery_percent=92,wake_count=15,refresh_count=4,full_refresh_count=2,fast_refresh_count=2,awake_seconds=80,sleep_seconds=6000)
    assert append_measurement(root,"pink",changed,firmware_version="esp50",timestamp=2200)
    rows=load(root,"pink"); activity=transition_activity(rows)
    assert activity[0] is None and activity[1] is None
    assert activity[2]["elapsed_seconds"] == 1200
    assert activity[2]["wake_count"] == 5
    assert activity[2]["refresh_count"] == 2
    assert activity[2]["awake_seconds"] == 30
    header=csv_bytes(root,"pink").decode("utf-8-sig").splitlines()[0]
    assert "wake_count" in header and "refresh_count" in header and "awake_seconds" in header

view=Path("curnt/web_setup_view_impl.py").read_text()
diag=Path("curnt/web_setup_aux_views.py").read_text()
assert 'page_heading_html = ""' in view
assert '<h1>Diagnose</h1>' not in diag
assert 'seit %-Wechsel' in diag and 'Wakes' in diag and 'Refreshes' in diag and 'wach ' in diag
assert 'section:first-of-type{{border-top:0}}' in view
print("rc37 battery activity / heading contract: ok")
