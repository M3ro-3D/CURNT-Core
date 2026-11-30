#!/usr/bin/env python3
from pathlib import Path
from curnt.integrations.bluetooth.companions import BluetoothManager, _SCAN_MIN_RSSI_DBM, detect_protocol_from_uuids

sample = """
[NEW] Device 9C:13:9E:E9:98:49 MeshCore-DE-NW-M3r0
[CHG] Device 5D:3C:D4:48:D7:A7 RSSI: 0xffffffb2 (-78)
[CHG] Device 7F:EE:0F:2F:33:B4 RSSI: 0xffffffa2 (-94)
"""
obs=BluetoothManager._scan_observations(sample)
assert obs['9C:13:9E:E9:98:49']['name']=='MeshCore-DE-NW-M3r0'
assert obs['9C:13:9E:E9:98:49']['rssi'] is None
assert obs['5D:3C:D4:48:D7:A7']['rssi']==-78
assert obs['7F:EE:0F:2F:33:B4']['rssi']==-94
assert _SCAN_MIN_RSSI_DBM == -80
assert detect_protocol_from_uuids(['6E400001-B5A3-F393-E0A9-E50E24DCCA9E']) == 'meshcore'
source=Path(BluetoothManager._scan_session.__code__.co_filename).read_text(encoding='utf-8')
assert '["bluetoothctl", "--timeout", str(duration), "scan", "on"]' in source
assert 'scan.duplicate-data on' not in source
assert 'scan.rssi {_SCAN_MIN_RSSI_DBM}' not in source
# Weak live RSSI must be rejected before the info lookup.
scan_src=source[source.index('    def scan(self, seconds: int = 15)'):source.index('    @staticmethod\n    def _validate_pin') if '    @staticmethod\n    def _validate_pin' in source else len(source)]
assert scan_src.index('if isinstance(rssi, int) and rssi < _SCAN_MIN_RSSI_DBM') < scan_src.index('info_output = self._run("info"')
print('0.6.15rc18 Bluetooth discovery contract: OK')
