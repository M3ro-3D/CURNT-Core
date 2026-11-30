from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
store=(root/'curnt/modules/meshcoretastic/store.py').read_text()
get=(root/'curnt/web_get.py').read_text()
post=(root/'curnt/web_post_system.py').read_text()
assert '<span>MeshCore</span>' in view and '<span>Apps</span>' not in view
assert '%d.%m.%Y · %H:%M' in view
assert '[-50:]' in view and '/api/meshcore/messages' in get
assert 'RETENTION_DAYS' in store and "type!='channel'" in store
assert 'limit: int = 2000' not in store
assert '/meshcore/options' in post and 'Nachrichten aufbewahren' in view
print('rc35 MeshCore history contract: OK')
