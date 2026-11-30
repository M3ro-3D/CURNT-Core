from pathlib import Path
root=Path(__file__).resolve().parents[1]
main=(root/'curnt/web_setup_view_impl.py').read_text()
aux=(root/'curnt/web_setup_aux_views.py').read_text()
assert 'class="topbar"' in main
assert 'class="primary-nav"' in main
assert 'class="device-tabs"' in main
assert '<aside><a class="brand"' not in main
# Device-aware diagnostics and standalone master System use the same two-level top navigation.
diag=aux[aux.index('def render_diagnostics'):aux.index('def system_timezone')]
system=aux[aux.index('def render_master_system_page'):]
for block in (diag, system):
    assert 'class="topbar"' in block
    assert 'class="primary-nav"' in block
    assert 'class="device-tabs"' in block
assert 'curnt-display-switch' not in system
print('rc35 top navigation contract: OK')
