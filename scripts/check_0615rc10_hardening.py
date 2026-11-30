from pathlib import Path
import tempfile, json
from curnt.atomic_io import atomic_write_text
from curnt.backup import create_backup, restore_backup
from curnt.battery_history import append_measurement, load

with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    p=root/'same.txt'; atomic_write_text(p,'same\n'); first=p.stat().st_mtime_ns; atomic_write_text(p,'same\n'); assert p.stat().st_mtime_ns==first

with tempfile.TemporaryDirectory() as srcd, tempfile.TemporaryDirectory() as dstd:
    src=Path(srcd); dst=Path(dstd)
    (src/'config.toml').write_text('config_version = 6\n'); (src/'web_auth.toml').write_text('x=1\n')
    (src/'node.json').write_text('{"device_id":"old"}\n'); (src/'cluster.json').write_text('{"cluster_id":"old"}\n')
    payload=create_backup(src,'test')
    (dst/'node.json').write_text('{"device_id":"new"}\n'); (dst/'cluster.json').write_text('{"cluster_id":"new"}\n')
    restore_backup(payload,dst)
    assert json.loads((dst/'node.json').read_text())['device_id']=='new'
    assert json.loads((dst/'cluster.json').read_text())['cluster_id']=='new'
    assert (dst/'config.toml').exists()

with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    stats={'measured_this_wake':True,'battery_voltage_v':3.9,'estimated_battery_percent':80,'wake_count':1,'refresh_count':1,'awake_seconds':2}
    assert append_measurement(root,'pink',stats,firmware_version='esp59',timestamp=1)
    assert len(load(root,'pink'))==1
    stats=dict(stats,wake_count=2,battery_voltage_v=3.89)
    assert append_measurement(root,'pink',stats,firmware_version='esp59',timestamp=200)
    assert len(load(root,'pink'))==2
print('rc10 hardening contract: OK')
