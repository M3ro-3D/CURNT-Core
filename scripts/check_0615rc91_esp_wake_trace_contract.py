from pathlib import Path
root=Path(__file__).resolve().parents[1]
node=(root/'curnt/gen2/node_server.py').read_text()
runtime=(root/'curnt/app_runtime.py').read_text()
remote=(root/'curnt/remote_output.py').read_text()
for needle in ('barrier_created','barrier_wait','barrier_satisfied'):
    assert needle in node, needle
for needle in ('render_request','render_queued'):
    assert needle in runtime, needle
for needle in ('worker_start','render_finished','desired_committed'):
    assert needle in remote, needle
assert 'wake_sync_required = bool(actionable and battery_pull_mode)' in node
esph=(root/'firmware/esphome/components/curnt_node/version.py').read_text()
assert 'CURNT_FIRMWARE_VERSION = "0.2"' in esph
print('ESP wake trace contract: OK')
