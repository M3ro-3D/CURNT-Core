from pathlib import Path
from tempfile import TemporaryDirectory
from curnt.gen2.battery_delta import create_delta, apply_delta, save_confirmed_cursor, cursor_from_snapshot, cursor_after_delta
from curnt.gen2.disaster_recovery import create_snapshot, restore_snapshot, DisasterRecoveryError
import json

with TemporaryDirectory() as td:
    root = Path(td); master = root/'master'; standby = root/'standby'
    master.mkdir(); standby.mkdir()
    for r in (master, standby):
        (r/'config.toml').write_text('test=1')
        (r/'cluster.json').write_text(json.dumps({'cluster_id':'abc','active_master_id':'mod','standby_master_id':'jarvis','members':[]}))
    p=master/'battery_history'/'pink.jsonl';p.parent.mkdir()
    p.write_bytes(b'{"v":1}\n')
    snapshot=create_snapshot(master,revision=1,version='test')
    restore_snapshot(snapshot,standby,local_device_id='jarvis')
    save_confirmed_cursor(master,cursor_from_snapshot(snapshot))
    p.open('ab').write(b'{"v":2}\n')
    payload=create_delta(master,revision=2)
    assert b'"v":1' not in payload
    assert apply_delta(standby,payload,revision=2,received_revision=1)==2
    assert (standby/'battery_history'/'pink.jsonl').read_bytes()==p.read_bytes()
    assert apply_delta(standby,payload,revision=2,received_revision=2)==2
    save_confirmed_cursor(master,cursor_after_delta(master,payload))
    p.open('ab').write(b'{"v":3}\n')
    payload2=create_delta(master,revision=3)
    assert apply_delta(standby,payload2,revision=3,received_revision=2)==3
    assert (standby/'battery_history'/'pink.jsonl').read_bytes()==p.read_bytes()
    try:
        apply_delta(standby,payload,revision=2,received_revision=3)
        raise AssertionError('old delta accepted')
    except DisasterRecoveryError: pass
    (standby/'battery_history'/'pink.jsonl').write_bytes(b'conflict\n')
    try:
        apply_delta(standby,payload2,revision=4,received_revision=3)
        raise AssertionError('conflict accepted')
    except DisasterRecoveryError: pass
print('battery incremental smoke: OK')
