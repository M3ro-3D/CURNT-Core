from pathlib import Path
root=Path(__file__).resolve().parents[1]
loading=(root/'curnt/web_loading.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
aux=(root/'curnt/web_setup_aux_views.py').read_text()
assert 'curnt-loader-brand' not in loading
assert 'curnt-skeleton-card' in loading
assert 'page-first' in view
assert 'controls-intro>p.hint' in view
assert 'background:#deded6' in view
assert 'max-width:none;margin:0;flex:1 1 auto;min-height:0;overflow-y:auto' in aux
assert '<h1>System</h1>' not in aux
print('rc39 web polish contract: ok')
