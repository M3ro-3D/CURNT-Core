from pathlib import Path
root=Path(__file__).resolve().parents[1]
css=(root/'curnt'/'web_loading.py').read_text()
ver=(root/'curnt'/'version.py').read_text()
assert '.curnt-workspace{' in css
assert 'overflow:hidden;border-top:1px solid' in css
assert '25%,transparent' in css and 'transparent 100%' in css
assert '.curnt-workspace>main' in css and 'overflow-y:auto!important' in css
assert 'a:hover:not(.active)' in css and 'background:transparent!important' in css
assert "document.querySelector('.shell > .curnt-workspace')" in css
assert "loader.removeAttribute('style')" in css
assert "position='fixed'" not in css
assert 'stroke:url(#curnt-flow-fade)' not in css
print('rc44 app-shell contract: OK')
