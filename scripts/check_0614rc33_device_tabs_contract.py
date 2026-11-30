#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
diag=(root/'curnt/web_setup_aux_views.py').read_text(encoding='utf-8')
assert 'class="device-tabs"' in view and 'class="device-tab' in view
assert '<label>Display<select id="curnt-display-switch">' not in view
assert 'if active_page == "system" and not selected_device.local:' in view
assert 'if selected_device.local else ""' in view
assert 'class="device-tabs"' in diag and 'diagnostic_device_tabs' in diag
assert '<label>Display<select id="curnt-display-switch">{diagnostic_display_options}' not in diag
assert 'if selected_is_local_master else ""' in diag
assert "module_rules_html if selected_is_local_master else" in diag
# Backup/transfer/technical details are guarded by the local-master condition.
marker='if selected_is_local_master else \'\')}'
assert marker in diag
print('rc33 device tabs/master ownership contract: OK')
