from pathlib import Path
p=Path(__file__).resolve().parents[1]/'curnt'/'web_setup_view_impl.py'
s=p.read_text(encoding='utf-8')
assert 'class="mesh-send-menu"' in s and 'data-mesh-options-toggle' not in s
assert '<form class="mesh-channel-add"' in s
assert "+_channel_add+_dm_add+'<div class=\"mesh-chat\"" in s
assert "body:new URLSearchParams(new FormData(form))" in s
assert '.mesh-compose>*{box-sizing:border-box;min-width:0;max-width:100%}' in s
print('rc50 MeshCore compose/options contract: OK')
