#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
get=(root/'curnt/web_get.py').read_text()
ver=(root/'curnt/version.py').read_text()
assert 'VERSION = "0.6.14"' in ver
assert 'firmware_target_key(member.capabilities, member.version)' in view
assert 'firmware_target_key(selected_member.capabilities, selected_member.version)' not in view
assert 'def _do_GET(self) -> None:' in get
assert 'Webseite %s konnte nicht gerendert werden' in get
assert 'self.send_html(' in get and '500,' in get
print('rc29 authenticated web regression contract: ok')
