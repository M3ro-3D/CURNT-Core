#!/usr/bin/env python3
from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]
aux=(root/'curnt/web_setup_aux_views.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
loading=(root/'curnt/web_loading.py').read_text()
assert 'def _render_master_shell' in aux
assert 'active_page="system", body_html=body' in aux
assert 'active_page="diagnostics", body_html=diagnostic_body' in aux
assert 'system_device_tabs' not in aux
assert 'diagnostic_device_tabs' not in aux
assert 'diagnostic_system_nav' not in aux
assert 'transparent 62%,transparent 100%' in loading
assert 'var(--ink,#0c0c0b) 25%' in loading
# Buttons must remain one structurally balanced content stream through Wi-Fi QR.
a=view.index('<section id="controls"'); b=view.index('<section id="wifi"',a)
buttons=view[a:b]
assert buttons.count('<div') == buttons.count('</div>'), (buttons.count('<div'),buttons.count('</div>'))
assert '"diagnostics"} else "start"' in view
print('rc47 single-shell contract: OK')
