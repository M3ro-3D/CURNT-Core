#!/usr/bin/env python3
"""First paint must already contain the actual module form and priority state.
No live device, HA connection, or Chromium HTTP required.
"""
import os, sys, tempfile, argparse
from pathlib import Path
from types import SimpleNamespace
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);out=p.parse_args().output;out.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory(prefix='curnt-initial-module-') as td:
 cfg=Path(td)/'config.toml';cfg.write_text('[features]\nhome_assistant = true\n');os.environ['CURNT_PRIVATE_CONFIG']=str(cfg)
 from curnt.gen2.state import Generation2Store, ClusterState, ClusterMember
 from curnt.web_setup_server_impl import Handler
 from playwright.sync_api import sync_playwright
 from curnt.web_setup_cache import save_ha_entity_cache
 from curnt.modules.registry import module_definition
 from curnt.module_outputs import builtin_output_capabilities
 s=Generation2Store(cfg.parent);i,hw,*_=s.ensure_node(name='Master',room='Flur');master=i.device_id
 members={master:ClusterMember(master,'Master',role='active',capabilities=hw.capabilities(),reachable='reachable',secret='test')}
 s.save_cluster(ClusterState('fixture',master,members=members))
 class Fake:
  headers={}
  def session(self):return SimpleNamespace(username='test',csrf_token='test')
 def render(page,editor=''):
  h=Fake();h.path=f'/?page={page}&device={master}'+('&edit_module='+editor if editor else '')
  return Handler.current_page(h,active_page=page,current_device_id=master)
 save_ha_entity_cache([{'entity_id':f'sensor.available_{n}','state':'20','attributes':{'friendly_name':f'Available sensor {n}'}} for n in range(1000)])
 weather={'enabled':True,'outputs':['curnt'],'visibility':['morning'],'condition_logic':'or','conditions':[{'entity_id':'sensor.missing_from_ha_cache','attribute':'state','operator':'gt','value':'0'},{'entity_id':'sensor.special&value','attribute':'test.path','operator':'eq','value':'<test> & "quoted"'}]}
 s.save_display(master,{'display':{'enabled':True},'display_design':{'mode':'overview','overview_slots':[['weather','printer'],['spotify']]},'curnt_mode':{'default_module':'printer','module_order':['printer','weather','spotify']},'modules':{'weather':weather,'spotify':{'enabled':True}}})
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
  no=b.new_page(java_script_enabled=False,viewport={'width':1440,'height':900});yes=b.new_page(viewport={'width':1440,'height':900});errs=[];yes.on('pageerror',lambda e:errs.append(str(e)))
  for pg in (no,yes):pg.route('**/*',lambda r:r.abort())
  def snapshot(pg,mid):
   section=pg.locator(f'.module-config[data-module="{mid}"]');assert section.is_visible(),mid
   return section.locator('.module-output-targets input,.module-view-targets input,.module-conditions input,.module-conditions select').evaluate_all('es=>es.map(e=>[e.name,e.value,e.checked,e.disabled,!!e.closest("[hidden]")])')
  for mid in ('weather','public_transport','football','warnings','printer','spotify','meshcoretastic'):
   body=render('modules',mid);no.goto('about:blank');yes.goto('about:blank');no.set_content(body,wait_until='domcontentloaded');yes.set_content(body,wait_until='domcontentloaded');assert snapshot(no,mid)==snapshot(yes,mid),mid
   sec=no.locator(f'.module-config[data-module="{mid}"]')
   assert sec.locator('.module-output-targets').count()==1
   assert sec.locator('.module-view-targets').count()==1
   assert sec.locator('.module-conditions [data-condition-index]').count()==10
   if mid=='weather':
    assert sec.locator('[name="module_outputs_weather"][value="curnt"]').is_checked()
    assert not sec.locator('[name="module_outputs_weather"][value="overview"]').is_checked()
    assert sec.locator('.module-view-targets').is_hidden()
    assert sec.locator('[name="module_visibility_weather"][value="morning"]').is_checked()
    assert sec.locator('[name="module_condition_logic_weather"]').input_value()=='or'
    assert sec.locator('[name="module_condition_weather_1_entity"]').input_value()=='sensor.missing_from_ha_cache'
    assert sec.locator('[name="module_condition_weather_1_value"]').input_value()=='0'
    assert sec.locator('[name="module_condition_weather_2_value"]').input_value()=='<test> & "quoted"'
    no.screenshot(path=str(out/'weather_firstpaint.png'))
    edit=yes.locator('.module-config[data-module="weather"]');edit.locator('[name="module_outputs_weather"][value="overview"]').check();assert edit.locator('.module-view-targets').is_visible()
    assert no.locator('#module-condition-entities').count()==1
    assert no.locator('[data-condition-entity] option[value="sensor.available_999"]').count()==0
    assert no.evaluate("document.querySelector('#module-condition-entities').content.querySelectorAll('option[value=\"sensor.available_999\"]').length")==1
    edit.locator('[data-condition-add]').click();assert edit.locator('[data-condition-index="3"]').is_visible()
    select=edit.locator('[name=module_condition_weather_3_entity]');select.focus();select.select_option('sensor.available_999');assert select.input_value()=='sensor.available_999'
    print('PASS cached HA entities: shared catalog, explicit selection, 1000 sensors',flush=True)
    edit.locator('[data-condition-index="1"] [data-condition-remove]').click();assert edit.locator('[data-condition-index="1"]').is_hidden();assert edit.locator('[name="module_condition_weather_1_entity"]').input_value()=='';assert edit.locator('[name="module_conditions_explicit_weather"]').input_value()=='1'
   print('PASS initial form / JavaScript form equality:',mid,flush=True)
  def priority_snapshot(pg):
   return pg.evaluate('''()=>({order:document.querySelector('#module-priority-order').value,rows:[...document.querySelectorAll('#module-priority-list .priority-item')].map(e=>[e.dataset.priorityModule,e.draggable,e.classList.contains('priority-default'),e.querySelector('.priority-rank').textContent,e.querySelector('.priority-default-label').hidden,e.querySelector('.priority-up').disabled,e.querySelector('.priority-down').disabled]),slots:[...document.querySelectorAll('[data-overview-slot]')].map(e=>[e.querySelector('[data-overview-slot-rank]').textContent,[...e.querySelectorAll('[data-overview-role-copy]')].map(v=>[v.hidden,v.textContent])]),mode:[...document.querySelectorAll('[data-mode-only]')].map(e=>[e.dataset.modeOnly,e.hidden]),preview:document.querySelector('#screen-preview').dataset.mode})''')
  for mode in ('overview','curnt'):
   d={'display':{'enabled':True},'display_design':{'mode':mode,'overview_slots':[['weather','printer'],['spotify']]},'curnt_mode':{'default_module':'printer','module_order':['printer','weather','spotify']},'modules':{'weather':weather}}
   s.save_display(master,d);body=render('display');no.goto('about:blank');yes.goto('about:blank');no.set_content(body,wait_until='domcontentloaded');yes.set_content(body,wait_until='domcontentloaded');a=priority_snapshot(no);c=priority_snapshot(yes);assert a==c,(mode,a,c);assert a['rows'][-1][0]=='printer' and a['rows'][-1][2];assert all(hidden==(branch!=mode) for branch,hidden in a['mode']);assert a['slots'][0][0]=='01' and a['slots'][0][1][1][0] is False;assert a['preview']==mode
   print('PASS first-paint priorities, groups, mode and preview:',mode,flush=True)
   no.screenshot(path=str(out/f'{mode}_firstpaint.png'))
  assert not errs,errs
  b.close()
