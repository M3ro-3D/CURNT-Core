from pathlib import Path
root=Path(__file__).resolve().parents[1]
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
runtime=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'cached_contacts=()' in backend
assert 'if not contacts:' in backend
assert 'if unknown_direct_prefixes:' in backend
# get_contacts remains for first/unknown sync and explicit discovery, not unconditional normal pull
block=backend.split('async def _fetch',1)[1]
assert 'await refresh_contacts_if_needed(force=True)' in block
assert 'cached_contacts=cached_contacts' in runtime
assert view.count('class="secondary mesh-emoji-toggle"') == 2
assert 'mesh-emoji-panel' in view and 'setSelectionRange' in view
assert '/meshcore/contacts/refresh' in view
post=(root/'curnt/web_post_system.py').read_text()
assert 'discover_contacts()' in post
print('rc67 contact-cache/emoji contract OK')
