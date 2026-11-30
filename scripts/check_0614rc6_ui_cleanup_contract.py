from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
assets=(root/'curnt/web_setup_assets.py').read_text()
assert '<h2>KNOWN BUG</h2>' not in view
assert 'trixie-feedback/issues/24' not in view
assert '<h2>Darstellung</h2>' in view
for de,en in [
 ('"Darstellung": "Presentation"', 'presentation'),
 ('"Technische Details": "Technical details"', 'technical'),
 ('"Diagnosehistorie": "Diagnostic history"', 'history'),
 ('"Node-Diagnose": "Node diagnostics"', 'node'),
]: assert de in assets, en
# Product semantics must remain present.
assert 'data-auto-foreground=' in view
assert 'data-auto-foreground-dependent=' in view
assert 'module-condition-template' in view
assert 'overview_refresh_html' in view
print('0.6.14rc6 UI cleanup contract: OK')
