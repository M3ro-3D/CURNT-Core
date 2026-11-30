from pathlib import Path
root=Path(__file__).resolve().parents[1]
ver=(root/'curnt/version.py').read_text()
flow=(root/'curnt/web_loading.py').read_text()
diag=(root/'curnt/web_setup_aux_views.py').read_text()
hist=(root/'curnt/battery_history.py').read_text()
assert 'VERSION = "0.6.14"' in ver
assert "margin-top:14px!important" in flow
assert "a:hover:not(.active)" in flow and "background:transparent!important" in flow
assert "25%,transparent 62%,transparent 100%" in flow
assert ".curnt-workspace" in flow and "background-image:linear-gradient" in flow
assert "document.querySelector('.shell > .curnt-workspace')" in flow
assert "vergangen · {awake} wach" in diag
for key in ('wake_count','refresh_count','awake_seconds'):
    assert key in hist
print('rc43 flow/battery contract: OK')
