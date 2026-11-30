#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
loading=(root/'curnt/web_loading.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert "document.querySelector('.shell > .curnt-workspace')" in loading
assert "workspace?.querySelector(':scope > main')" in loading
assert "ensureWorkspace" not in loading
assert "classList.remove('curnt-flow-ui')" not in loading
assert '<div class="curnt-workspace"><main>' in view
assert 'width:calc(100% - 24px)!important' in loading
assert 'margin:0 12px!important' in loading
assert '.primary-nav a:hover:not(.active)' in view
assert '.primary-nav a.active:hover' in view
print('rc46 app shell runtime contract: OK')
