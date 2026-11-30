from pathlib import Path
root=Path(__file__).resolve().parents[1]
node=(root/'curnt/gen2/node_server.py').read_text()
runtime=(root/'curnt/app_runtime.py').read_text()
remote=(root/'curnt/remote_output.py').read_text()
assert 'blocking_reason' in node and 'barrier_age_ms' in node
for phase in ('presentation_evaluation_requested','waiting_for_render_queue'):
    assert phase in runtime
for phase in ('presentation_evaluation_start','presentation_evaluation_end','waiting_for_render','desired_committed'):
    assert phase in remote
assert 'events.insert(0, item)' in remote
assert 'if request.get("trigger_reason") in {"hello", "hello_resync", "night_start", "night_end"}:' in remote
assert 'render_pending protocol' in node
print('OK: rc6 battery wake barrier timing + priority contract')
