#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
b=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
assert 'transport_lost' not in b
assert 'client.subscribe(EventType.DISCONNECTED' not in b
assert 'if reason == "no_event_received":\n                        break' in b
assert 'bool(getattr(client, "is_connected", False))' not in b
assert 'await asyncio.wait_for(' in b
assert 'MeshCore Nachrichtenabruf fehlgeschlagen' in b
print('0.6.15rc89 dead-client abort contract: OK')
