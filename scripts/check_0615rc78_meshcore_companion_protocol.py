from pathlib import Path
import tempfile
from curnt.integrations.bluetooth.companions import BluetoothCompanion, BluetoothManager
from curnt.version import VERSION


ADDR='AA:BB:CC:DD:EE:FF'
MESH='6e400001-b5a3-f393-e0a9-e50e24dcca9e'

class Fake(BluetoothManager):
    @staticmethod
    def _run(*args: str, timeout: float = 12.0) -> str:
        if args and args[0]=='info':
            return f'Device {ADDR}\n\tName: Test Mesh\n\tPaired: yes\n\tConnected: no\n\tUUID: Nordic UART ({MESH})\n'
        return ''

with tempfile.TemporaryDirectory() as td:
    m=Fake(Path(td))
    # Regression: rc77 status() destroyed a persisted meshcore protocol.
    m.store.upsert(BluetoothCompanion('ble-test', ADDR, 'Test Mesh', paired=True, protocol='meshcore'))
    s=m.status()[0]
    assert s.protocol=='meshcore', s
    assert m.store.load()[0].protocol=='meshcore'

with tempfile.TemporaryDirectory() as td:
    m=Fake(Path(td))
    # Migration: records already damaged by older versions recover via UUID.
    m.store.upsert(BluetoothCompanion('ble-test', ADDR, 'Test Mesh', paired=True, protocol='unknown'))
    s=m.status()[0]
    assert s.protocol=='meshcore', s
    assert m.store.load()[0].protocol=='meshcore'

with tempfile.TemporaryDirectory() as td:
    m=Fake(Path(td))
    # Pausing/disconnecting must not erase capability metadata either.
    m.store.upsert(BluetoothCompanion('ble-test', ADDR, 'Test Mesh', paired=True, protocol='meshcore'))
    m.disconnect('ble-test', pause=True)
    assert m.store.load()[0].protocol=='meshcore'

print('rc78 MeshCore companion protocol persistence: OK')
