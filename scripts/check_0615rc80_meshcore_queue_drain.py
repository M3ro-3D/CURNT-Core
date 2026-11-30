#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
web=(root/'curnt/web_get.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'client.commands.get_msg' in backend
assert 'EventType.NO_MORE_MSGS' in backend
assert 'await client.start_auto_message_fetching()' not in backend
assert 'await asyncio.sleep(fetch_seconds)' not in backend
assert '120.0' in backend
assert backend.index('EventType.NO_MORE_MSGS') < backend.index('# A new/unknown DM peer')
assert web.count('display_stamp=m.timestamp') == 2
assert web.count('stamp=m.received_at or m.timestamp') == 2
assert 'dt = m.timestamp.astimezone' in view
assert '(m.received_at or m.timestamp).isoformat()' in view
assert (root/'VERSION').read_text().strip().startswith('0.6.15rc')
print('rc80 MeshCore queue drain/timestamp contract: OK')
