from pathlib import Path
root=Path(__file__).resolve().parents[1]
b=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
r=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
c=(root/'curnt/integrations/bluetooth/companions.py').read_text()
assert 'Path("/tmp") / f"curnt-meshcore-' not in b
assert '.meshcore-{token}.lock' in b and 'CURNT_PRIVATE_CONFIG' in b
assert 'min(32' not in b
assert 'transport_lost' not in b
assert 'client.subscribe(EventType.DISCONNECTED' not in b
assert 'cached_channels' in b and 'refresh_metadata' in b
assert 'metadata_age >= 900' in r
assert "cached_channels=cached_channels" in r
segment=c[c.index('def reconnect('):c.index('def disconnect(', c.index('def reconnect('))]
assert 'self._run("disconnect", item.address, timeout=8)' in segment
print('MeshCore session contract: OK')
