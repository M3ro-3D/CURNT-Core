#!/usr/bin/env python3
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'curnt'/'web_setup_view_impl.py'
s=p.read_text()
checks={
 'full-width scroll container':'main{{min-width:0;width:100%;max-width:none;margin:0;flex:1 1 auto;min-height:0;overflow-y:auto;overflow-x:hidden' in s,
 'centered 1050px content':'main>*{{width:100%;max-width:1050px;margin-left:auto!important;margin-right:auto!important}}' in s,
 'narrow desktop header breakpoint':'@media(max-width:1100px)' in s,
 'tabs move to second row':'.device-tabs{{grid-column:1/-1;grid-row:2;width:100%;overflow:visible' in s,
 'tabs can shrink':'min-width:0!important;max-width:none' in s,
 'mobile keeps shell fixed': '@media(max-width:780px){{body{{overflow:hidden}}.shell{{width:100%;height:100dvh;overflow:hidden' in s,
}
failed=[k for k,v in checks.items() if not v]
if failed: raise SystemExit('FAILED: '+', '.join(failed))
print('rc38 content-frame contract: ok')
