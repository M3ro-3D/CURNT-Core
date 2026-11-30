from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
client=(root/'curnt/web_setup_client.py').read_text()
post=(root/'curnt/web_post_system.py').read_text()
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
runtime=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
assert "page-active' if active_page == 'start'" in view
assert 'mesh_thread=' in post and "channel:" in post
assert 'One contact resolver owns human-readable DM names' in view
assert '/meshcore/channel/add' in view and '/meshcore/channel/add' in post
assert 'set_channel' in backend and 'meshcoretastic_management.json' in runtime
assert "contact = bytes.fromhex(prefix)" in backend
assert 'Built-in module drawers are children of display-config-form' in client
print('rc47 web/chat/save contract OK')
