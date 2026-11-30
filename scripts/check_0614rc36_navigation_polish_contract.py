from pathlib import Path
root=Path(__file__).resolve().parents[1]
main=(root/'curnt/web_setup_view_impl.py').read_text()
aux=(root/'curnt/web_setup_aux_views.py').read_text()
all_src=main+'\n'+aux
assert 'justify-content:center' in all_src
assert '.device-tab:visited' in all_src
assert 'text-decoration:none' in all_src
assert 'position:sticky' in all_src
assert 'height:48px' in all_src
assert 'class="top-logout"' in aux
system=aux[aux.index('def render_master_system_page'):]
diag=aux[aux.index('def render_diagnostics'):aux.index('def system_timezone')]
assert 'class="secondary">Abmelden' not in system
assert '<section class="page-section start-health-section" data-page="start"><h2>CURNT.</h2>' not in main
# All three page families have a single persistent top-level header separator.
assert main.count('class="topbar"') >= 1
assert aux.count('class="topbar"') >= 2
# Diagnostics must expose logout too.
assert 'action="/logout"' in diag
print('rc36 navigation polish contract: OK')
