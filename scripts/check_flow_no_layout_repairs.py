#!/usr/bin/env python3
"""Verify that emitted FLOW pages need no corrective scroll or geometry script.
Run after check_flow_layout_offline.py with its output directory.
"""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('--fixtures',type=Path,required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text();loader=(root/'curnt/web_loading.py').read_text();client=(root/'curnt/web_setup_client.py').read_text()
assert '_activate_page_section' not in view and 'register_path =' not in view
assert '.primary-nav{' not in loader and '.topbar{' not in loader
assert 'toggleScrollTop' not in client and 'requestAnimationFrame(()=>{{restore()' not in client
assert 'FLOW_LAYOUT_CSS' in view
print('PASS server templates and single layout owner; no old repairs',flush=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
 for width in (390,800,1440):
  p=b.new_page(viewport={'width':width,'height':720});p.route('**/*',lambda r:r.abort());p.set_content((args.fixtures/'MoD_modules.html').read_text(),wait_until='domcontentloaded')
  # Test actual trusted clicks on a switch after scrolling that switch into view.
  for key in ('printer','spotify','weather'):
   row=p.locator(f'[data-module-row="{key}"] .module-switch-track');row.scroll_into_view_if_needed();p.wait_for_timeout(100)
   # A fixed save bar can intentionally cover part of the viewport. Do not
   # confuse Playwright's automatic scroll-on-click with a runtime layout jump.
   unobstructed="""e=>{const r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!hit&&e.closest('label').contains(hit)}"""
   if not row.evaluate(unobstructed):
    row.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})");p.wait_for_timeout(100)
   assert row.evaluate(unobstructed),(width,key,'switch obstructed')
   before=p.evaluate('()=>CURNTScrollHost().scrollTop');initial=p.locator(f'[data-module-toggle="{key}"]').is_checked();r=row.bounding_box();p.mouse.click(r["x"]+r["width"]/2,r["y"]+r["height"]/2);p.wait_for_timeout(150)
   after=p.evaluate('()=>CURNTScrollHost().scrollTop');assert p.locator(f'[data-module-toggle="{key}"]').is_checked()!=initial,(width,key);assert abs(after-before)<1.1,(width,key,before,after)
  p.close();print(f'PASS {width}px: 3 module switches retain scroll position without forced scroll restoration',flush=True)
 b.close()
