from pathlib import Path
s=Path('curnt/web_setup_view_impl.py').read_text()
checks={
 'compact refresh controls':'class="refresh-controls"' in s and 'class="refresh-policy-controls"' in s,
 'single refresh explanation':'Legt fest, wann Module regulär neu geprüft werden.' in s,
 'preview selector renamed':'<label>Vorschau für<select id="preview-module"' in s,
 'conditions semantics preserved':'name="module_auto_foreground_' in s and 'data-condition-logic' in s,
 'refresh names preserved':'name="module_refresh_minutes_' in s and 'name="module_refresh_trigger_' in s,
 'responsive rc9 css':'.refresh-controls{{display:grid' in s and '.preview-toolbar{{grid-template-columns:minmax(0,420px)' in s,
}
bad=[k for k,v in checks.items() if not v]
if bad: raise SystemExit('0.6.14rc9 display layout contract failed: '+', '.join(bad))
print('0.6.14rc9 display layout contract: OK')
