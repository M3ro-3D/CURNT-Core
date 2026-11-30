#!/usr/bin/env python3
from pathlib import Path
root = Path(__file__).resolve().parents[1]
view = (root / 'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
diag = (root / 'curnt/web_setup_aux_views.py').read_text(encoding='utf-8')
selected = view.index('selected_device = by_device_id[current_device_id]')
role = view.index('role = gen2_store.local_role()', selected)
context = view.index('selected_context_bits.append("Master" if role == "active"', selected)
assert selected < role < context
assert view.count('role = gen2_store.local_role()') == 1
assert "f'{system_nav_html}'" not in view
assert 'if selected_device.local else ""' in view
assert "f'{diagnostic_system_nav}'" not in diag
assert '{diagnostic_system_nav}' in diag
assert 'if selected_is_local_master else ""' in diag
print('rc34 device-context scope/navigation contract: OK')
