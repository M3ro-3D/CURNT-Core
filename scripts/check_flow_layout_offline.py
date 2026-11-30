#!/usr/bin/env python3
"""Regression against server-owned route output, isolated four-device test store.
Requires Chromium, Python Playwright and Pillow. Does not start a server, access
user hardware, call HA or modify the production configuration.
"""
import os, sys, argparse, tempfile
from pathlib import Path
parser=argparse.ArgumentParser(description='Offline FLOW browser regression (no live HTTP or hardware).')
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args(); w=args.output.resolve(); w.mkdir(parents=True,exist_ok=True)
fixture=tempfile.TemporaryDirectory(prefix='curnt-flow-test-'); cfg=Path(fixture.name)/'config.toml'; cfg.write_text('[features]\nhome_assistant = true\n')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['CURNT_PRIVATE_CONFIG']=str(cfg)
from curnt.gen2.state import Generation2Store,ClusterState,ClusterMember
s=Generation2Store(cfg.parent); i,hw,*_=s.ensure_node(name='MoD',room='Flur')
names=[('a-overwatch','Overwatch','raspberry_pi'),(i.device_id,'MoD','raspberry_pi'),('z-jarvis','J.A.R.V.I.S.','raspberry_pi'),('zz-pink','Pink','esp32')]
mem={}
for id,name,p in names:
 caps=hw.capabilities(); caps['system']={'platform':p,'architecture':'esp32s3' if p=='esp32' else 'aarch64'}
 if name in {"Pink","J.A.R.V.I.S."}:
  count=3 if name=="Pink" else 2
  caps["input"]={"present":True,"count":count,"inputs":[{"id":f"button_{b+1}","type":"button","enabled":True,"hold_enabled":True} for b in range(count)]}
 mem[id]=ClusterMember(device_id=id,name=name,role='active' if id==i.device_id else 'satellite',capabilities=caps,reachable='reachable',secret='test')
 s.save_display(id,{'display':{'enabled':True},'modules':{}})
s.save_cluster(ClusterState(cluster_id='fixture',active_master_id=i.device_id,members=mem))
from curnt.web_setup_server_impl import Handler
from curnt.web_setup_aux_views import render_diagnostics
from curnt.web_setup import read_private
from types import SimpleNamespace
class Fake:
 headers={}
 def session(self): return SimpleNamespace(username='test',csrf_token='test')
for id,name,p in names:
 for page in (['start','display','modules','device','hardware','multi','system','diagnostics'] if id==i.device_id else ['display','modules','device','hardware','multi','diagnostics']+(['buttons'] if name in {'Pink','J.A.R.V.I.S.'} else [])):
  h=Handler.current_page(Fake(),active_page=page,current_device_id=id)
  (w/f'{name}_{page}.html').write_text(h)
  assert h.count('<div class="flow-register-frame">')==1 and h.count('<div class="curnt-frame-top">')==1,(name,page)

from pathlib import Path
from playwright.sync_api import sync_playwright
import json
out=w/'shots';out.mkdir(exist_ok=True)
js='''() => {const q=s=>document.querySelector(s), r=s=>{let e=q(s);if(!e)return null;let a=e.getBoundingClientRect();return {x:a.x,y:a.y,w:a.width,h:a.height,right:a.right,bottom:a.bottom,cx:a.x+a.width/2}};let m=q('.curnt-workspace>main'),f=q('.flow-register-frame');return {device:r('.device-tab.active'),page:r('.primary-nav a.active'),tab:r('.frame-tabs a.active'),main:r('.curnt-workspace>main'),frame:r('.curnt-frame-top'),content:r('.flow-register-frame'),d1:r('.device-to-page .from'),d2:r('.device-to-page .across'),d3:r('.device-to-page .to'),t1:r('.page-to-tab .from'),t2:r('.page-to-tab .across'),t3:r('.page-to-tab .to'),p1:r('.page-to-frame'),rail:getComputedStyle(m,'::before').backgroundImage,overflow:document.documentElement.scrollWidth>innerWidth, scrollHeight:f.scrollHeight,clientHeight:f.clientHeight,active:[...document.querySelectorAll('.page-section.page-active:not([hidden])')].filter(e=>e.getBoundingClientRect().height>0).map(x=>[x.id,x.dataset.page]),aux:!!q('.page-content-column'),tabs:[...document.querySelectorAll('.frame-tabs a')].map(x=>[x.getBoundingClientRect().x,x.getBoundingClientRect().right]),deviceTabs:r('.device-tabs'),allDevices:[...document.querySelectorAll('.device-tab')].map(e=>[e.textContent,e.getBoundingClientRect().x,e.getBoundingClientRect().right])}}'''
results={}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
 # Inspect the first paint with JavaScript disabled, not just the final DOM.
 for file in sorted(w.glob('*_*.html')):
  route=file.stem.rsplit('_',1)[-1]
  if route not in ('display','modules'): continue
  p=b.new_page(viewport={'width':1440,'height':900},java_script_enabled=False)
  p.route('**/*',lambda route: route.abort())
  p.set_content(file.read_text(),wait_until='domcontentloaded')
  visible=p.evaluate("""() => [...document.querySelectorAll('.page-section.page-active:not([hidden])')].filter(e=>e.getBoundingClientRect().height>0).map(e=>[e.id,e.dataset.page])""")
  assert visible and all(pair[1]==route for pair in visible),(file.name,visible)
  expected='modules' if route=='modules' else 'display-design'
  assert [expected,route] in visible,(file.name,visible)
  if route=='display':
   assert visible.index(['display-design','display'])<visible.index(['display-preview','display'])<visible.index(['display-presentation','display']),visible
  assert p.locator('#display-config-form input[name=return_page]').input_value()==route
  assert p.locator('#display-config-form input[name=save_scope]').input_value()=='display'
  p.screenshot(path=str(out/f'firstpaint_{file.stem}.png'))
  p.close()
 print('8 first-paint route checks passed with JavaScript disabled.',flush=True)
 for width in [390,800,1440]:
  for file in sorted(w.glob('*_*.html')):
   p=b.new_page(viewport={'width':width,'height':900})
   errs=[]
   cb=lambda e:errs.append(str(e));p.on('pageerror',cb)
   p.route('**/*',lambda route: route.abort())
   p.set_content(file.read_text(),wait_until='domcontentloaded');p.wait_for_timeout(40)
   if file.stem.endswith('_buttons'):
    assert p.locator('#touch-options').is_visible(),file.stem
    assert p.locator('#touch-count').input_value()==('3' if file.stem.startswith('Pink') else '2'),file.stem
    assert p.locator('[name=input_button_id]').count()==(3 if file.stem.startswith('Pink') else 2),file.stem
    assert p.locator('#touch-flow-state').inner_text().startswith('3 Tasten' if file.stem.startswith('Pink') else '2 Tasten'),file.stem
   if file.stem.endswith(('_device','_hardware')):
    assert p.locator('#save-scope').input_value()=='hardware',file.stem
   if file.stem=='MoD_system':
    p.locator('[name=device_name]').fill('MoD test')
    assert p.locator('#system-config-form [name=save_scope]').input_value()=='device'
    p.locator('[name=device_name]').fill('MoD')
    p.locator('[name=timezone]').select_option('Europe/Berlin')
    assert 'device' in p.locator('#system-config-form [name=save_scope]').input_value()
    # Reload clean source for screenshots after actual trusted edit.
    p.set_content(file.read_text(),wait_until='domcontentloaded');p.wait_for_timeout(40)
   d=p.evaluate(js);d['errors']=errs
   p.remove_listener('pageerror',cb)
   results[f'{width}/{file.stem}']=d
   p.screenshot(path=str(out/f'{width}_{file.stem}.png'))
   print(width,file.stem, 'frame',round(d['main']['x'],1),round(d['main']['w'],1),'gap',round(d['page']['y']-d['device']['bottom'],1),round((d['tab'] or d['frame'])['y']-d['page']['bottom'],1),'overflow',d['overflow'],'errors',errs,'active',d['active'][:3],flush=True)
   if file.stem=='MoD_device':
    before=p.evaluate(js); host=p.evaluate('()=>window.CURNTScrollHost().className')
    p.evaluate('()=>window.CURNTScrollHost().scrollTo({top:300,behavior:"instant"})')
    p.wait_for_timeout(80); after=p.evaluate(js)
    shift=p.evaluate('()=>window.CURNTScrollHost().scrollTop')
    assert shift>0, (width,host,shift)
    if width<=780:
     assert abs(before['device']['y']-after['device']['y']-shift)<1.1,(width,before,after)
     assert abs(before['d1']['y']-after['d1']['y']-shift)<1.1,(width,before,after)
    else:
     assert host=='flow-register-frame' and before['device']['y']==after['device']['y'] and before['d1']['y']==after['d1']['y'],width
   p.close()
 b.close()
(w/'metrics.json').write_text(json.dumps(results,indent=2))

from pathlib import Path
from PIL import Image
import json

def near(a,b,tol=1.1):return abs(a-b)<=tol
def verify_path(d,src,dst,f,h,t):
 mid=(src['bottom']+dst['y'])/2
 return (near(f['x'],src['cx']) and near(f['y'],src['bottom']) and near(f['bottom'],mid) and near(h['x'],min(src['cx'],dst['cx'])) and near(h['right'],max(src['cx'],dst['cx'])+1) and near(h['y'],mid) and near(t['x'],dst['cx']) and near(t['y'],mid) and near(t['bottom'],dst['y']))
for k,d in results.items():
 width=int(k.split('/')[0]); assert not d['errors'],k; assert not d['overflow'],k; assert near(d['main']['cx'],width/2),k; assert d['main']['x']>=11,k
 assert verify_path(d,d['device'],d['page'],d['d1'],d['d2'],d['d3']),k
 if d['tab']:
  assert verify_path(d,d['page'],d['tab'],d['t1'],d['t2'],d['t3']),k
  assert near((d['tabs'][0][0]+d['tabs'][-1][1])/2,width/2),k
  for a,b in zip(d['tabs'],d['tabs'][1:]):assert abs(a[1]-b[0])<=1.1,k
  assert d['tab']['y']-d['page']['bottom'] <= d['page']['y']-d['device']['bottom']+1.1,k
 else:
  assert near(d['page']['cx'],d['p1']['x']) and near(d['page']['bottom'],d['p1']['y']) and near(d['frame']['y'],d['p1']['bottom']),k
 route=k.split('_')[-1]
 if route in ('device','hardware'):assert ['hardware','hardware'] in d['active'],k
 if route in ('system','diagnostics'):assert d['aux'],k
 if route=='modules':assert ['modules','modules'] in d['active'],k
 if route=='display':assert ['display-preview','display'] in d['active'] and not any(section[1]=='modules' for section in d['active']),k
 if route=='buttons':assert ['controls','buttons'] in d['active'],k
 if route=='multi':assert ['curnt-multi','multi'] in d['active'],k
 # Pixel checks sample the actually drawn, visible rails at both edges, after the frame header.
 f=w/'shots'/(k.replace('/','_')+'.png')
 assert f.exists(),f
 if f.exists():
  im=Image.open(f).convert('RGB'); a=d['main']; x1=round(a['x']);x2=round(a['right'])-1; y1=round(d['frame']['bottom']+20); y2=im.height-4
  lum=lambda xy: sum(im.getpixel(xy))/3
  for x in (x1,x2):
   top=lum((x,y1));bottom=lum((x,y2));assert top<60 and bottom>200 and bottom-top>140,(k,x,top,bottom)
  # top rule must render in the blank between frame edge and centered tabs.
  y=round(d['frame']['bottom'])-1
  for x in (x1+10,x2-10): assert lum((x,y))<60,(k,x,y,lum((x,y)))
print(f'{len(results)} rendered layouts; all geometry, content and available screenshot pixel checks passed.')
