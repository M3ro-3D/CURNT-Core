from pathlib import Path
p=Path(__file__).resolve().parents[1]/'curnt'/'web_setup_view_impl.py'
s=p.read_text()
checks={
 'dedicated history viewport':'class="mesh-history-scroll" data-mesh-history',
 'full width messages':'.mesh-msg{width:100%;max-width:none',
 'apps main locks page scroll':'.mesh-app-main{overflow:hidden!important',
 'mobile dynamic viewport':'42dvh',
 'mobile breakpoint':'@media(max-width:430px)',
 'history scroll pagination':"h.addEventListener('scroll'",
 'pagination preserves inner scroll':"history.scrollTop=oldTop+(history.scrollHeight-oldHeight)",
 'newest scrolls history only':'h.scrollTop=h.scrollHeight',
 'channel tabs horizontal':'overflow-x:auto;overflow-y:hidden',
}
missing=[name for name,needle in checks.items() if needle not in s]
for forbidden in ('.mesh-msg{max-width:78%', 'document.documentElement.scrollHeight', 'window.scrollTo(0,oldY+delta)', 'scrollIntoView({block:\'end\'})'):
    if forbidden in s: missing.append('stale:'+forbidden)
if missing:
    raise SystemExit('FAIL: '+', '.join(missing))
print('OK rc41 MeshCore responsive layout contract')
