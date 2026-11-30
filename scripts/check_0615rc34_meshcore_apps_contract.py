from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
post=(root/'curnt/web_post_system.py').read_text()
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
store=(root/'curnt/modules/meshcoretastic/store.py').read_text()
assert 'data-page="apps"' in view
assert '<span>MeshCore</span>' in view
assert 'mesh_app_available' in view and 'enabled("meshcoretastic", False)' in view
assert 'data-mesh-tab="direct"' in view and 'channel:' in view
assert 'action="/meshcore/send"' in view and 'maxlength="133"' in view
assert 'if self.path == "/meshcore/send"' in post
assert 'send_chan_msg' in backend and 'send_msg' in backend
assert 'auto_reconnect=False' in backend
assert 'limit: int | None = None' in store and '2000' not in store
print('rc34 MeshCore master apps contract: OK')
