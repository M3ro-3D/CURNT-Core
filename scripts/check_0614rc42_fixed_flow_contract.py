from pathlib import Path
root=Path(__file__).resolve().parents[1]
loading=(root/'curnt/web_loading.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
version=(root/'curnt/version.py').read_text()
checks={
 'version':'0.6.14rc45' in version,
 'loader_brand':'<div class="curnt-loader-logo">CURNT.</div>' in loading,
 'flow_scoped':"classList.add('curnt-flow-ui')" in loading and "classList.remove('curnt-flow-ui')" in loading,
 'no_pseudo_frame':'main::before{content:none!important' in loading,
 'fixed_svg':'.curnt-flow-links{position:fixed' in loading,
 'fixed_bracket':'curnt-flow-side' in loading and "top.setAttribute('d',`M ${frameLeft} ${frameTop} H ${frameRight}`)" in loading,
 'device_page_link':'M ${x1} ${y1} V ${yMid} H ${x2} V ${y2}' in loading,
 'page_frame_link':'M ${x2} ${Math.round(p.bottom)} V ${frameTop}' in loading,
 'main_scroll':'overflow-y:auto!important' in loading,
 'diagnostics_active':"active_page == 'diagnostics'" in view,
}
failed=[k for k,v in checks.items() if not v]
if failed: raise SystemExit('FAILED: '+', '.join(failed))
print('fixed flow contract: OK')
