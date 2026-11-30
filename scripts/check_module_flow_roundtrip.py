#!/usr/bin/env python3
"""Offline production-handler roundtrip. A representative installed API2 module;
not the historical tester's unpublished F1 package. No listening HTTP socket.
"""
import argparse, os, sys, shutil, tempfile
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from types import SimpleNamespace
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
with tempfile.TemporaryDirectory(prefix='curnt-headless-module-') as td:
 cfg=Path(td)/'config.toml';cfg.write_text('[features]\nhome_assistant = true\n');os.environ['CURNT_PRIVATE_CONFIG']=str(cfg)
 from curnt.gen2.state import Generation2Store, ClusterState, ClusterMember
 from curnt.module_sdk.registry import ModuleRegistry
 from curnt.web_setup_server_impl import Handler
 from curnt.web_post_system import handle_system_post
 from curnt.web_http import WebHTTPMixin
 from curnt.web_context import device_context
 from curnt.web_setup import read_private
 from curnt.module_sdk.config_store import load_module_configs
 from curnt.web_setup_aux_views import render_restarting
 from playwright.sync_api import sync_playwright
 mroot=Path(td)/'modules';example=mroot/'example_temperature';shutil.copytree(root/'examples/modules/example_temperature',example);manifest=example/'module.toml';manifest.write_text(manifest.read_text().replace('api_version = 1','api_version = 2').replace('[layout]','[layouts.overview]').replace('[[layout.elements]]','[[layouts.overview.elements]]'))
 mid='example_temperature';assert ModuleRegistry(mroot).list()[0].api_version==2
 s=Generation2Store(cfg.parent);i,hw,*_=s.ensure_node(name='Headless Master',room='')
 sat='device-321ec694660288a5';other='other-satellite';caps=hw.capabilities();caps['display'].update({'width':800,'height':480,'panel':'waveshare_7in5_v2'});caps['system']={'platform':'esp32','architecture':'esp32s3'}
 members={i.device_id:ClusterMember(device_id=i.device_id,name='Headless Master',role='active',capabilities=hw.capabilities(),reachable='reachable',secret='test'),sat:ClusterMember(device_id=sat,name='ESP32 Satellite',role='satellite',capabilities=caps,reachable='reachable',secret='test'),other:ClusterMember(device_id=other,name='Other Satellite',role='satellite',capabilities=caps,reachable='reachable',secret='test')}
 s.save_cluster(ClusterState(cluster_id='fixture',active_master_id=i.device_id,members=members));s.save_display(i.device_id,{'display':{'enabled':False},'custom_modules':{mid:{'enabled':False}}});s.save_display(sat,{'display':{'enabled':True},'curnt_mode':{'module_order':['weather',mid],'default_module':mid},'custom_modules':{},'unknown_extension':{'keep':1}});s.save_display(other,{'display':{'enabled':True},'custom_modules':{mid:{'enabled':False}}})
 s.mutate_module_defaults(lambda t:t.update({'custom_modules':{mid:{}}}))
 master_bytes=(s.displays_dir/f'{i.device_id}.json').read_bytes();other_bytes=(s.displays_dir/f'{other}.json').read_bytes();global_bytes=cfg.read_bytes();defaults_bytes=s.module_defaults_path.read_bytes()
 class Fake(WebHTTPMixin):
  headers={}
  def session(self):return SimpleNamespace(username='test',csrf_token='test')
  def redirect(self,location,**kw):self.location=location
  def send_html(self,body,status=200,**kw):raise AssertionError((status,body[:1000]))
 def render(device=sat,editor=''):
  handler=Fake();handler.path='/?page=modules&device='+device+('&edit_module='+editor if editor else '')
  return Handler.current_page(handler,active_page='modules',current_device_id=device)
 def effective(device=sat):return load_module_configs(device_context(cfg,read_private(),device)[1]).get(mid,{})
 def load(page,dev=sat):
  page.goto('about:blank');page.set_content(render(dev),wait_until='domcontentloaded');assert page.locator('#modules').is_visible()

 def submit(page,dev=sat,expected=None,expect_error=False):
  page.evaluate('''() => {window.addEventListener('submit',e=>{e.preventDefault();window.submission={action:e.target.getAttribute('action'),entries:[...new FormData(e.target).entries()]};},{once:true,capture:true});}''')
  page.locator('#curnt-save-button').click();data=page.evaluate('window.submission');assert data,data
  form={}
  for k,v in data['entries']:form.setdefault(k,[]).append(v)
  if expected:assert set(form['save_scope'][0].split(','))==set(expected),form['save_scope']
  request=Fake();request.path='/save';request._curnt_request_query=parse_qs(urlsplit(data['action']).query);request._curnt_return_page='modules';request._curnt_return_device=dev
  assert request._curnt_request_query['device']==[dev]
  # test authoritative URL even with a stale hidden device id
  form['current_device_id']=[i.device_id]
  request._curnt_edit_module=form.get('editing_module_id',[''])[0]
  before_display=(s.displays_dir/f'{dev}.json').read_bytes();before_defaults=s.module_defaults_path.read_bytes()
  try:
   handle_system_post(request,form,request.session())
  except ValueError as exc:
   if not expect_error:raise
   request.action_redirect(str(exc),kind='error')
   assert request.location=='/?page=modules&device='+dev+'&edit_module='+mid,request.location
   assert (s.displays_dir/f'{dev}.json').read_bytes()==before_display and s.module_defaults_path.read_bytes()==before_defaults
   page.goto('about:blank');page.set_content(render(dev,mid),wait_until='domcontentloaded');assert page.locator(f'#module-inline-slot [data-module="{mid}"]').is_visible();assert page.locator('.module-list').first.is_hidden();return form
  assert not expect_error,'invalid data unexpectedly saved'
  assert request.location=='/?page=modules&device='+dev,request.location
  assert (s.displays_dir/f'{i.device_id}.json').read_bytes()==master_bytes
  assert cfg.read_bytes()==global_bytes
  assert s.require_display_config(sat)['unknown_extension']=={'keep':1}
  assert s.require_display_config(sat)['curnt_mode']['default_module']==mid
  load(page,dev);return form
 assert s.local_role()=='active'
 assert render_restarting('modules',sat).find('/?page=modules&device='+sat)>=0
 assert render_restarting('module_builder',sat).find('/modules?device='+sat)>=0
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900});page.set_default_timeout(5000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',lambda r:r.abort());load(page)
  switch=page.locator(f'[data-custom-module-toggle="{mid}"]');assert not switch.is_checked()
  # required sensor is deliberately empty; activation must not validate untouched module editor
  page.locator(f'[data-module-row="{mid}"] .module-switch-track').click();submit(page,expected=['module_switch:'+mid]);assert switch.is_checked();assert effective()['enabled'] is True;assert s.module_defaults_path.read_bytes()==defaults_bytes;assert (s.displays_dir/f'{other}.json').read_bytes()==other_bytes
  print('PASS headless switch on → persisted → real server re-render; empty required field and stale master ID',flush=True)
  page.locator(f'[data-module-row="{mid}"] .module-switch-track').click();submit(page,expected=['module_switch:'+mid]);assert not switch.is_checked();assert effective()['enabled'] is False;assert s.module_defaults_path.read_bytes()==defaults_bytes
  print('PASS switch off → persisted → real server re-render',flush=True)
  page.locator(f'[data-open-module="{mid}"]').first.click();section=page.locator(f'#module-inline-slot [data-module="{mid}"]');assert section.is_visible();assert page.locator('[data-inline-module-close]').is_visible();assert page.locator('#curnt-save-button').is_hidden();page.screenshot(path=str(out/'1440_custom_clean.png'))
  page.locator('[data-inline-module-close]').click();assert page.locator('.module-list').first.is_visible();assert page.locator('#curnt-save-button').is_hidden()
  page.locator(f'[data-open-module="{mid}"]').first.click();section.locator(f'[name="field_{mid}_temperature_entity"]').fill('sensor.room_temperature');assert page.locator('#curnt-save-button').inner_text()=='Speichern und schließen';assert page.locator('[data-inline-module-close]').is_hidden();page.screenshot(path=str(out/'1440_custom_dirty.png'))
  submit(page,expected=['module:'+mid]);assert not switch.is_checked();assert not effective()['enabled'];assert effective()['temperature_entity']=='sensor.room_temperature';assert effective(other)['temperature_entity']=='sensor.room_temperature';assert not effective(other)['enabled'];assert (s.displays_dir/f'{other}.json').read_bytes()==other_bytes;assert page.locator('.module-list').first.is_visible()
  print('PASS configure while off → save+close → global source reused, device activation independent',flush=True)
  page.locator(f'[data-module-row="{mid}"] .module-switch-track').click();submit(page,expected=['module_switch:'+mid]);assert switch.is_checked();assert effective()['temperature_entity']=='sensor.room_temperature'
  page.locator(f'[data-open-module="{mid}"]').first.click();section.locator(f'[name="field_{mid}_temperature_entity"]').fill('invalid_entity');submit(page,expected=['module:'+mid],expect_error=True);assert effective()['temperature_entity']=='sensor.room_temperature';page.locator('[data-inline-module-close]').click();print('PASS validation failure preserves stored data and reopens same editor',flush=True)
  load(page,other);page.locator(f'[data-open-module="{mid}"]').first.click();section.locator(f'[name="field_{mid}_temperature_entity"]').fill('sensor.other_temperature');submit(page,dev=other,expected=['module:'+mid]);assert effective(other)['temperature_entity']=='sensor.other_temperature';assert effective()['temperature_entity']=='sensor.room_temperature';assert not effective(other)['enabled'];print('PASS second satellite source override, no cross-device activation',flush=True)
  load(page)
  for native in ['weather','public_transport','football','warnings','printer','spotify','meshcoretastic']:
   button=page.locator(f'[data-open-module="{native}"]').first
   if button.count():
    button.click();native_editor=page.locator(f'#module-inline-slot [data-module="{native}"]');assert native_editor.is_visible(),native
    assert native_editor.locator('.module-flow-step').count()==3,native
    page.screenshot(path=str(out/f'1440_{native}.png'));assert page.locator('[data-inline-module-close]').is_visible();page.locator('[data-inline-module-close]').click();assert page.locator('.module-list').first.is_visible()
  clean=b.new_page(viewport={'width':1440,'height':900},java_script_enabled=False);clean.route('**/*',lambda r:r.abort());clean.set_content(render(sat,mid));assert clean.locator(f'#module-inline-slot [data-module="{mid}"]').is_visible();assert clean.locator('.module-list').first.is_hidden();clean.close()
  print('PASS every available native editor, server-first recovery editor without JavaScript',flush=True)
  # Actual mobile layout, no horizontally overflowing editor content.
  mobile=b.new_page(viewport={'width':390,'height':844});mobile.route('**/*',lambda r:r.abort());load(mobile);mobile.locator(f'[data-open-module="{mid}"]').first.click();mobile.screenshot(path=str(out/'390_custom.png'));assert mobile.evaluate('document.documentElement.scrollWidth<=innerWidth');mobile.locator('[data-inline-module-close]').click();assert mobile.locator('.module-list').first.is_visible();assert not errors,errors
  b.close()
 print('PASS native/mobile editor clean close; real browser form scopes and redirects',flush=True)
