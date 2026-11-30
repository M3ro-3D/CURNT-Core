from pathlib import Path
s=Path('curnt/web_setup_view_impl.py').read_text()
assert 'box-shadow:inset 0 0 0 2px var(--ink)' in s
assert 'reply-selected{border-color:var(--ink)' not in s
assert '_own_mesh_name = str(_mesh_device.get("adv_name") or _mesh_device.get("name") or "").strip()' in s
assert 'mesh-own-mention' in s and '_message_html(display_text)' in s
assert '.mesh-composer-controls{display:grid;' in s
assert '.mesh-compose{display:contents}' in s
assert '.mesh-send-menu{grid-column:4;' in s
print('rc71 MeshCore chat polish contract: OK')
