#!/usr/bin/env python3
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
runtime=(ROOT/'curnt/modules/meshcoretastic/runtime.py').read_text(encoding='utf-8')
post=(ROOT/'curnt/web_post_system.py').read_text(encoding='utf-8')
backend=(ROOT/'curnt/modules/meshcoretastic/backend.py').read_text(encoding='utf-8')
version=(ROOT/'curnt/version.py').read_text(encoding='utf-8')

# App visibility is a master/paired-MeshCore concern, never a display-module switch.
app_block=view[view.index('_paired_meshcore_companions ='):view.index('apps_nav_html =')]
assert 'enabled("meshcoretastic"' not in app_block
assert '_all_paired_companions' in app_block and 'protocol' in app_block and 'meshcore' in app_block
# Pull runtime keeps communication alive independently of the local display module.
assert "if not bool(cfg.get('enabled',False))" not in runtime
assert "protocol','')).lower()=='meshcore'" in runtime
# Sending from the app is not rejected because the local display module is off.
assert 'MeshCoreTastic ist nicht aktiviert.' not in post
# rc76 bundle: old 133-char mechanism is gone everywhere relevant.
for text in (view,post,backend):
    assert 'maxlength="133"' not in text
    assert '133 Zeichen' not in text
assert 'data-mesh-byte-limit="160"' in view
assert 'TextEncoder()' in view
assert 'len(text_value.encode("utf-8"))' in post
assert 'len(message.encode("utf-8"))' in backend
# Both own-mention spellings share the same renderer in initial + live paths.
assert 'r"@\\[" + re.escape(_own_mesh_name)' in view
assert "new RegExp('@\\\\['+reEscape(ownMeshName)+'\\\\]|@'" in view
assert "<p>'+messageHtml(txt)+'</p>" in view
print('rc77 MeshCore app/companion + rc76 bundle contract: OK')
