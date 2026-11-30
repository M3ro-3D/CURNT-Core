#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
assert (root/'VERSION').read_text().strip() == '0.6.15'
assert 'VERSION = "0.6.15"' in (root/'curnt/version.py').read_text()
manager=(root/'curnt/integrations/bluetooth/companions.py').read_text()
app=(root/'curnt/app.py').read_text()
doc=(root/'DEBIAN_X86_64.md').read_text()
assert '/sys/class/bluetooth' in manager
assert 'kernel_controllers' in manager
assert 'if bluetooth_state.get("available")' in app
assert 'kein Bluetooth-Controller gefunden' in app
assert 'CURNT 0.6.15' in doc and 'ohne Bluetooth-Controller' in doc
assert 'CURNT_FIRMWARE_VERSION = "0.2"' in (root/'firmware/esphome/components/curnt_node/version.py').read_text()
print('0.6.15 stable Debian/Bluetooth/ESPHome contract: OK')
