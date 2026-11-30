#!/usr/bin/env python3
from pathlib import Path
import ast, json
root=Path(__file__).resolve().parents[1]
source=(root/'curnt/app_runtime.py').read_text(encoding='utf-8')
ast.parse(source)
assert '_schedule_node_reconcile_after_hello(device_id)' in source
assert 'self._reconcile_node_after_hello(device_id)\n                            is_resync' not in source
assert 'latest_hello_index' in source
assert 'wake not in {"night_start", "night_end", "input"}' in source
# Behavioral mirror of the queue compaction contract: latest ordinary HELLO wins,
# semantic edges survive.
events=[
 {'type':'hello','device_id':'romeo','resync_id':'old','resync_requested':True},
 {'type':'hello','device_id':'romeo','resync_id':'new','resync_requested':True},
 {'type':'hello','device_id':'romeo','wake_reason':'input','input_action':'next'},
 {'type':'hello','device_id':'romeo','wake_reason':'night_end'},
 {'type':'power_sleep','device_id':'romeo','event_id':'sleep:1'},
]
latest={}
for i,e in enumerate(events):
 if e.get('type')=='hello' and e.get('wake_reason','') not in {'night_start','night_end','input'}:
  latest[e['device_id']]=i
kept=[]
for i,e in enumerate(events):
 if e.get('type')=='hello' and e.get('wake_reason','') not in {'night_start','night_end','input'} and latest.get(e.get('device_id')) != i:
  continue
 kept.append(e)
assert [e.get('resync_id') for e in kept if e.get('type')=='hello' and e.get('resync_id')] == ['new']
assert any(e.get('wake_reason')=='input' for e in kept)
assert any(e.get('wake_reason')=='night_end' for e in kept)
assert any(e.get('type')=='power_sleep' for e in kept)
print('rc20 hello event contract: OK')
