#!/usr/bin/env python3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
version=(ROOT/'curnt/version.py').read_text(encoding='utf-8')
assert 'VERSION = "0.6.15rc79"' in version
# The byte counter must live inside the message-field wrapper, not as a fifth
# direct child of the four-column composer grid (rc76/78 regression).
assert view.count('class="mesh-message-field"') == 2
assert view.count('<span class="mesh-byte-count" data-mesh-byte-count></span></span><div class="mesh-emoji">') == 2
assert '.mesh-message-field{grid-column:1;position:relative;' in view
assert '.mesh-byte-count{position:absolute;' in view
assert '.mesh-byte-count{grid-column:1;' not in view
assert 'grid-template-columns:minmax(0,1fr) 48px max-content 48px' in view
assert 'grid-template-columns:minmax(0,1fr) 44px max-content 44px' in view
# Preserve the byte-budget behavior itself.
assert 'data-mesh-byte-limit="160"' in view
assert '160-len(_own_mesh_name.encode("utf-8"))-2' in view
assert 'TextEncoder()' in view
print('rc79 MeshCore composer byte-counter layout contract: OK')
