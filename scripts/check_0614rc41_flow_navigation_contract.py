from pathlib import Path
root=Path(__file__).resolve().parents[1]
loading=(root/'curnt/web_loading.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
checks={
'old_loader_brand':'<div class="curnt-loader-logo">CURNT.</div>' in loading,
'flow_svg':'curnt-flow-links' in loading and 'M ${x1} ${y1} V ${yMid} H ${x2} V ${y2}' in loading,
'no_header_rule':'.topbar{border-bottom:0!important' in loading,
'visual_first':'normalizeFirstSection' in loading and '.page-section.curnt-visual-first{border-top:0!important}' in loading,
'display_first':'display-context page-first' in view,
'diagnostics_mobile_shell':'.shell{width:100%!important;max-width:none!important;height:100dvh!important' in loading,
}
failed=[k for k,v in checks.items() if not v]
if failed: raise SystemExit('FAILED: '+', '.join(failed))
print('rc41 flow navigation baseline contract: OK')
