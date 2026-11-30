from pathlib import Path
s=Path('curnt/web_setup_view_impl.py').read_text()
assert '.mesh-compose{display:contents}' in s
assert 'grid-template-columns:minmax(0,1fr) 48px max-content 48px' in s
assert '.mesh-composer-controls{display:flex!important' not in s
assert '.mesh-compose{flex:1 1 auto!important' not in s
assert s.count('.mesh-composer-controls{display:grid;') == 1
assert '.mesh-send-menu{grid-column:4;' in s
assert '.mesh-msg[data-reply-sender].reply-selected{box-shadow:inset 0 0 0 2px var(--ink)}' in s
assert '.mesh-own-mention{font-weight:800}' in s
print('rc72 MeshCore composer cleanup contract: OK')
