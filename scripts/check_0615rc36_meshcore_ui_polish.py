from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
runtime=(root/'curnt/modules/meshcoretastic/runtime.py').read_text()
get=(root/'curnt/web_get.py').read_text()
assert 'max-height:62vh' not in view
# rc41 intentionally moved scrolling into the message history viewport.
assert '.mesh-history-scroll' in view and 'scrollbar-gutter:stable' in view
assert '.mesh-app-title-actions' in view and 'data-mesh-options-toggle' not in view
assert 'Zuletzt abgerufen:' in view and 'last_success' in view
assert "strftime(\"%d.%m.%Y · %H:%M\")" in view
assert 'm.received_at or m.timestamp' in view
assert "<time>'+html.escape(_app_time(m))" in view
assert 'lstrip("#")' in view
# rc41 supersedes page-scroll pagination with history-container pagination.
assert "h.addEventListener('scroll'" in view and 'document.documentElement.scrollHeight' not in view
assert "'last_success':datetime.now(timezone.utc).isoformat()" in runtime
assert "'last_attempt':datetime.now(timezone.utc).isoformat()" in runtime
assert 'display_time' in get
print('rc36 MeshCore UI polish contract: OK')
