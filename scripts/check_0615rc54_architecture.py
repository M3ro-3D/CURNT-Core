#!/usr/bin/env python3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
backend=(ROOT/'curnt/modules/meshcoretastic/backend.py').read_text()
view=(ROOT/'curnt/web_setup_view_impl.py').read_text()
client=(ROOT/'curnt/web_setup_client.py').read_text()
post=(ROOT/'curnt/web_post_system.py').read_text()
# Manual discovery is read-only and cannot accidentally reference the runtime management queue.
discover=backend.split('async def _discover_channels',1)[1].split('async def _fetch',1)[0]
assert 'for op in management' not in discover
assert 'send_device_query' in discover and 'get_channel' in discover
# Browser uses one native Display form transaction, not a second FormData shadow serializer.
assert "addEventListener('formdata'" not in client
assert 'persisted_display != display_cfg' in post
# MeshCore chat has first-class add actions and pending channel state.
for token in ('data-mesh-open-channel','data-mesh-open-dm','data-mesh-start-dm','mesh-pending-channel','def _resolve_contact'):
    assert token in view, token
# Composer is bounded by its thread and only history scrolls vertically.
assert 'width:auto;max-width:100%;min-width:0' in view
assert '.mesh-history-scroll{min-height:0;min-width:0;max-width:100%;overflow-y:auto;overflow-x:hidden' in view
print('rc54 architecture regression: OK')
