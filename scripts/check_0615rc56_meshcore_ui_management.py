#!/usr/bin/env python3
from pathlib import Path
view=Path('curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
post=Path('curnt/web_post_system.py').read_text(encoding='utf-8')
router=Path('curnt/web_post.py').read_text(encoding='utf-8')
backend=Path('curnt/modules/meshcoretastic/backend.py').read_text(encoding='utf-8')
runtime=Path('curnt/modules/meshcoretastic/runtime.py').read_text(encoding='utf-8')
assert view.count("Wie funktioniert die MeshCore-Beleuchtung?")==1
assert 'meshcore-light-settings{display:block;margin:8px 0 0;padding:0 0 0 28px;border-top:0}' in view
assert ".is-peak [data-meshcore-light-duration]{display:none!important}" in view
assert 'closeAdds();tabs.forEach' in view and "closeAdds();document.querySelectorAll('[data-mesh-dm]')" in view
assert '/meshcore/channel/remove' in view and 'Channel entfernen' in view
assert 'cid != "0"' in view
assert '"/meshcore/channel/remove"' in router and '"/meshcore/options"' in router
assert '"delete_channel"' in post and 'bytes(16) if deleting' in backend
assert 'schema_version' in runtime and 'rc54/rc55' in runtime
assert 'mesh_state["contacts"]' in post and 'contacts_cache' in backend
print('rc56 MeshCore UI/management contract: OK')
