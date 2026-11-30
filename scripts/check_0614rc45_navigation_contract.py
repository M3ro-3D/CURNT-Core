from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
loading=(root/'curnt/web_loading.py').read_text()
version=(root/'curnt/version.py').read_text()
checks={
 'server_flow_class':'<html lang="de" class="curnt-flow-ui">' in view,
 'server_workspace':'<div class="curnt-workspace"><main>{PAGE_LOADER_HTML}' in view,
 'no_legacy_gray':'#deded6' not in view and '#e9e9e3' not in view,
 'base_active_black':'.primary-nav a.active{{font-weight:700;border-bottom-color:transparent;background:var(--ink);color:var(--paper)!important}}' in view,
 'base_hover_transparent':'.primary-nav a:hover:not(.active){{border-bottom-color:transparent;background:transparent}}' in view,
 'compact_nav':'height:42px;min-height:42px' in view and 'padding:9px 10px' in view,
 'shared_hover_transparent':'a:hover:not(.active),' in loading and 'background:transparent!important' in loading,
 'workspace_gap':'margin:14px auto 0' in loading,
 'flow_to_workspace':'V ${frameTop}' in loading,
}
failed=[k for k,v in checks.items() if not v]
if failed: raise SystemExit('FAILED: '+', '.join(failed))
print('rc45 navigation contract: OK')
