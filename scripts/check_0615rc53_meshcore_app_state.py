#!/usr/bin/env python3
from pathlib import Path
import hashlib, sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
post=(ROOT/'curnt/web_post_system.py').read_text(encoding='utf-8')
backend=(ROOT/'curnt/modules/meshcoretastic/backend.py').read_text(encoding='utf-8')
# Send options live at the active chat composer; the obsolete top Options view is gone.
assert '<div class="mesh-chat" data-mesh-chat>' in view
assert 'class="mesh-send-menu"' in view and 'data-mesh-options-toggle' not in view
# Composer is a separate grid row without the old artificial top border/padding.
assert 'row-gap:12px' in view
assert 'padding:0;margin:0;border:0;outline:0' in view
# Channel creation: hashtag needs no entered secret; private does.
assert '<option value="hashtag" selected>Hashtag-Channel</option>' in view
assert 'data-mesh-channel-secret hidden' in view
assert "channel_type == \"hashtag\"" in post
assert 'hashlib.sha256(canonical.encode("utf-8")).digest()[:16].hex()' in post
expected=hashlib.sha256('#essen'.encode()).digest()[:16].hex()
assert len(expected)==32 and expected=='80174f513e9099612b537bc1cd450a41'
# Human contact names are persisted with newly received DMs and contact cache wins in rendering.
assert 'p["contact_name"]=sender_for(prefix)' in backend
assert 'pdata.get("contact_name") or m.sender' in view
assert 'def _resolve_contact(_prefix):' in view and '_entry["name"]=_resolved["name"]' in view
print('rc53 MeshCore app state/channel/contact contract: OK')
