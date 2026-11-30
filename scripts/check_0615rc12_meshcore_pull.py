from pathlib import Path
import ast
root=Path(__file__).resolve().parents[1]
assert (root/'curnt/integrations/bluetooth/companions.py').is_file()
assert (root/'curnt/modules/meshcoretastic/backend.py').is_file()
assert (root/'curnt/modules/meshcoretastic/runtime.py').is_file()
req=(root/'requirements.txt').read_text()
assert 'meshcore>=' in req and 'meshtastic' not in req
app=(root/'curnt/app.py').read_text()
assert 'add_event_listener("meshcore_message"' not in app
runtime=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
assert "name='meshcore-pull'" in runtime and 'MeshCorePoller' in runtime
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
assert 'client.disconnect()' in backend and 'start_auto_message_fetching' in backend
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'Prüfintervall (Sekunden)' in view and 'Bluetooth-Geräte suchen' in view and 'meshcore_companion_id' in view
for path in [root/'curnt/modules/meshcoretastic/backend.py',root/'curnt/modules/meshcoretastic/runtime.py',root/'curnt/integrations/bluetooth/companions.py']:
    ast.parse(path.read_text())
print('0.6.15rc13 MeshCore pull contract: OK')
