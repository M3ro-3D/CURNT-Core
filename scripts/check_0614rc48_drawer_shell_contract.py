from pathlib import Path

root = Path(__file__).resolve().parents[1]
view = (root / "curnt/web_setup_view_impl.py").read_text()
client = (root / "curnt/web_setup_client.py").read_text()
ver = (root / "curnt/version.py").read_text()
assert 'VERSION = "0.6.14"' in ver
# Drawer is a fixed overlay above the app shell/header; its header owns Done and content scrolls below it.
assert '.drawer-backdrop{{position:fixed;inset:0;background:rgba(0,0,0,.34);z-index:300}}' in view
assert '.module-config.drawer-active{{display:block!important;position:fixed;z-index:310;top:68px;right:0;bottom:0' in view
assert 'overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain' in view
assert '.drawer-header{{position:fixed;z-index:320;top:0;right:0' in view
assert 'id="module-drawer-title">Konfiguration</strong>' in view
assert 'id="module-drawer-close">Fertig</button>' in view
assert "title.textContent=heading?.textContent?.trim()||'Konfiguration'" in client
assert 'body.module-drawer-open{{overflow:hidden}}' in view
# Opening/closing uses one shared header/backdrop lifecycle.
assert "document.body.classList.toggle('module-drawer-open',open)" in client
assert "document.getElementById('module-drawer-close')?.addEventListener('click',closeModule)" in client
# Header controls are intentionally subordinate/compact.
assert 'font-size:.82rem;font-weight:700;line-height:1.15' in view
assert 'min-height:34px;height:34px' in view
print('rc48 drawer/shell contract: OK')
