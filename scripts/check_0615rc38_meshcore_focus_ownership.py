#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
remote=(root/'curnt/remote_output.py').read_text()
local=(root/'curnt/app.py').read_text()
screen=(root/'curnt/screens/curnt_mode.py').read_text()
assert 'if meshcore_notice:' in remote
assert '"_sync_key": "meshcore-focused-off"' in remote
assert 'meshcore_focused = bool(' in local
assert 'LightingIntent(\n                "meshcore", 800, {"command": "off", "_sync_key": "meshcore-focused-off"}' in local
assert 'sender_font = canvas.fonts.bold(22)' in screen
assert 'shown_sender, font=sender_font' in screen
assert 'stamp, font=meta_font' in screen
print('rc38 MeshCore focused lighting/sender contract: OK')
