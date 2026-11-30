from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
save=(root/'curnt/web_setup.py').read_text()
render=(root/'curnt/content_renderer.py').read_text()
pres=(root/'curnt/presentation_runtime.py').read_text()
assert 'data-meshcore-light-details' in view and 'data-meshcore-light-toggle' in view and 'is-open' in view
assert 'CURNT-Standardscreen' in view and 'meshcore_curnt_default_screen' in view
assert 'CURNT-Darstellung<select name="meshcore_curnt_display_style"' not in view
assert 'Neue Nachrichten erscheinen als Einzelnachricht' in view
assert 'curnt_default_screen' in save
assert '"meshcoretastic", "public_transport"' in save
assert 'kind == "meshcoretastic"' in render
assert 'newly received message is always the focused single-message screen' in render
assert 'default_module == "meshcoretastic"' in pres
print('rc31 MeshCore UI/default-art contract: OK')
