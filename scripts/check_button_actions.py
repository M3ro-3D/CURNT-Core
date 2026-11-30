#!/usr/bin/env python3
"""Isolated HTTP server and Chromium UI checks. No real device writes
or external services. External boundaries are explicitly substituted; production
routing, actual form bodies, CSRF, flash, file persistence and redirects remain.
"""
import argparse, base64, io, json, os, sys, tempfile, time, shutil
from pathlib import Path
from urllib.parse import urlsplit, urlencode
from unittest.mock import patch
from contextlib import ExitStack
from types import SimpleNamespace
parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
with tempfile.TemporaryDirectory(prefix='curnt-buttons-') as td:
 private=Path(td);cfg=private/'config.toml';cfg.write_text('[features]\nhome_assistant = true\n[home_assistant]\nurl = "http://127.0.0.1:9"\ntoken = "test-token"\n');os.environ['CURNT_PRIVATE_CONFIG']=str(cfg)
 from curnt import web_setup as ws, web_post_system as sy, web_post_cluster as cl, web_post_display as di, web_get as ge
 from curnt.web_setup_server_impl import Handler
 from curnt.gen2.state import Generation2Store, ClusterState, ClusterMember
 from curnt.gen2.power_control import load as load_power
 from curnt.web_auth import write_auth, SessionStore
 from curnt.diagnostic_events import record_event,list_events
 from curnt.device_start_web import preference_path
 from curnt.device_start_preferences import load
 from curnt.gen2 import standby
 from curnt.integrations.bluetooth import BluetoothManager
 from curnt.modules.meshcoretastic.store import MeshMessageStore
 from curnt.modules.meshcoretastic.models import MeshMessage
 from curnt.modules.meshcoretastic.backend import MeshCorePoller
 from curnt import update_release
 from PIL import Image
 from playwright.sync_api import sync_playwright
 from datetime import datetime,timezone
 s=Generation2Store(private); ident,hw,*_=s.ensure_node(name='MoD',room='Flur'); master=ident.device_id
 caps=hw.capabilities(); caps['system'].update({'platform':'raspberry_pi','standby_capable':True});caps['display'].update({'width':800,'height':480,'panel':'waveshare_7in5_v2'});caps['lighting']={'present':True,'type':'sk6812','led_count':36,'addressable':True,'gpio':12,'pixel_order':'GRBW'};caps['input']={'present':True,'count':2,'inputs':[{'id':'button_1','type':'button','enabled':True},{'id':'button_2','type':'button','enabled':True}]}
 pinkcaps=json.loads(json.dumps(caps));pinkcaps['system']={'platform':'esp32','architecture':'esp32s3'};pinkcaps['power']={'battery_operation':True,'deep_sleep_enabled':True}
 members={master:ClusterMember(master,'MoD',role='active',capabilities=caps,reachable='reachable',secret='test'),'jarvis':ClusterMember('jarvis','J.A.R.V.I.S.',role='standby',capabilities=caps,reachable='reachable',secret='test'),'overwatch':ClusterMember('overwatch','Overwatch',capabilities=caps,reachable='reachable',secret='test'),'pink':ClusterMember('pink','Pink',capabilities=pinkcaps,reachable='reachable',secret='test')}
 s.save_cluster(ClusterState('fixture',master,'jarvis',members=members,backup_revision=1,standby_confirmed_backup_revision=1));
 for key in members:s.save_display(key,{'display':{'enabled':True},'display_design':{'mode':'overview','overview_slots':[['weather'],['printer'],['spotify']]},'curnt_mode':{'module_order':['weather','printer','spotify']}})
 write_auth(ws.AUTH_PATH,'audit','test-password-123');ws.SETUP_COMPLETE_PATH.touch();session_id,session=ws.SESSIONS.create('audit')
 calls=[]; requests=[]; checks=[]; errors=[]
 def check(name,fn):
  try:fn();checks.append({'name':name,'status':'PASS'});print('PASS',name,flush=True)
  except Exception as e:checks.append({'name':name,'status':'FAIL','error':repr(e)});print('FAIL',name,repr(e),flush=True)
 def ok(v,msg=None):assert v,msg
 from http.server import ThreadingHTTPServer
 from urllib.request import build_opener, HTTPRedirectHandler, Request
 from urllib.error import HTTPError
 import threading
 class QuietHandler(Handler):
  def log_message(self,*a):pass
 server=ThreadingHTTPServer(('127.0.0.1',0),QuietHandler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 origin=f'http://127.0.0.1:{server.server_port}'
 class NoRedirect(HTTPRedirectHandler):
  def redirect_request(self,*a,**kw):return None
 opener=build_opener(NoRedirect())
 def raw_request(path,body=None,referer=None):
  headers={'Cookie':f'{ws.SESSION_COOKIE}={session_id}','Referer':origin+(referer or '/?page=multi&device='+master),'Content-Type':'application/x-www-form-urlencoded'}
  req=Request(origin+path,data=body,headers=headers)
  try:response=opener.open(req,timeout=6)
  except HTTPError as exc:response=exc
  with response:
   data=response.read();h=SimpleNamespace(status=response.code,response_headers=dict(response.headers),wfile=io.BytesIO(data))
  requests.append({'method':'POST' if body is not None else 'GET','path':path,'status':h.status,'location':h.response_headers.get('Location','')});return h
 def request(path,form=None,referer=None):
  body=urlencode({'csrf_token':session.csrf_token,**(form or {})},doseq=True).encode() if form is not None else None
  return raw_request(path,body,referer)
 def successful(h,target=None):
  ok(h.status in (200,303), (h.status,h.wfile.getvalue()[:500]));flash=ws.SESSIONS.pop_flash(session_id)
  ok(not flash or flash[1]!='error',flash)
  if target:ok(h.response_headers.get('Location','')==target,h.response_headers)
  return h
 im=io.BytesIO();Image.new('1',(480,800),1).save(im,'PNG');png=im.getvalue();uri='data:image/png;base64,'+base64.b64encode(png).decode()
 def local_hw(action,**kw):calls.append(('hw',action));return {'driver_initialized':True,'active_pixels':36,'gpio':12,'power_scale':1}
 def local_test(action,**kw):calls.append(('test',action,kw));return {}
 class RemoteClient:
  def __init__(self,*a,**kw):pass
  def action(self,member,action,payload):calls.append(('remote',member.device_id,action,payload));return {'result':{'driver_initialized':True,'active_pixels':36,'gpio':12,'power_scale':1}}
  def frame(self,member,image,**kw):calls.append(('frame',member.device_id,image.size,kw));return {'frame_id':'frame-test','accepted_id':'action-test'}
 def preflight(store,target):calls.append(('preflight',target));return {'message':'Vorprüfung Test erfolgreich'}
 def replace(store,target):calls.append(('replace',target));return {}
 def remote_calls(action):return [x for x in calls if x[0]==action]
 def state():return s.load_cluster()
 def jsonlines():return [json.loads(x) for x in (private/'master_events.jsonl').read_text().splitlines()]
 def local_action(action):successful(request('/test',{'test_action':action,'current_device_id':master}));ok(remote_calls('hw')[-1]==('hw',action))
 def remote_action(action):successful(request('/test',{'test_action':action,'current_device_id':'pink'}));ok(remote_calls('remote')[-1][1:3]==('pink','hardware_test'));ok(remote_calls('remote')[-1][3]['action']==action)
 def normal_local():successful(request('/test',{'test_action':'normal_display','current_device_id':master}));ok(json.loads((private/'test_request.json').read_text())['action']=='normal_display')
 def normal_remote():successful(request('/test',{'test_action':'normal_display','current_device_id':'pink'}));ok(jsonlines()[-1]['device_id']=='pink' and jsonlines()[-1]['action']=='normal_display')
 def preview_local():successful(request('/test',{'test_action':'preview_current','current_device_id':master,'preview_view':'day'}));ok((private/'preview_image.png').read_bytes()==png);ok(remote_calls('test')[-1][1]=='preview_image')
 def preview_remote():successful(request('/test',{'test_action':'preview_current','current_device_id':'pink','preview_view':'day'}));ok(remote_calls('frame')[-1][1]=='pink');ok(jsonlines()[-1]['device_id']=='pink' and jsonlines()[-1]['action']=='preview_hold')
 def standby_call(path,verb):successful(request(path,{'target_device_id':'overwatch','confirm_replace_standby':'yes','current_device_id':master}));ok(remote_calls(verb)[-1][1]=='overwatch')
 def mesh_delete():
  ms=MeshMessageStore(private);ms.append(MeshMessage(message_id='test-msg',source='test',type='channel',sender='test',text='demo',timestamp=datetime.now(timezone.utc),channel_id='abc'))
  successful(request('/meshcore/chat/delete',{'kind':'channel','target':'abc'}));ok(ms.delete_conversation('channel','abc')==0)
 def contacts_refresh():successful(request('/meshcore/contacts/refresh',{'companion_id':'demo'}));ok(json.loads((private/'meshcoretastic_state.json').read_text())['contacts']==[{'name':'Test'}])
 def marker(route,filename):successful(request(route,{'current_device_id':master,'return_page':'system'}));ok((private/filename).exists())
 def maintenance():
  for value in ('enable','disable'):
   successful(request('/device/maintenance',{'maintenance_action':'pink:'+value,'current_device_id':'pink'}));ok(load_power(private)['pink']['maintenance_requested']==(value=='enable'))
 def clear():record_event(severity='info',component='audit',message='test');ok(list_events());successful(request('/diagnostics/events-clear',{'current_device_id':master}));ok(not list_events())
 def github():
  successful(request('/system/update-token',{'github_update_token':'test-token'}));ok(update_release.load_token(cfg)=='test-token');successful(request('/system/update-check',{}));ok(json.loads((private/'update_available.json').read_text())['newer']);marker('/system/update-install','update_request');successful(request('/system/update-token',{'remove_token':'1'}));ok(not update_release.load_token(cfg))
 with ExitStack() as stack:
  # Substitute only external interfaces. No physical hardware or network used.
  for obj,key,value in [(sy,'_run_local_hardware_test',local_hw),(sy,'_run_local_test_request',local_test),(sy,'_browser_display_preview',lambda *a,**kw:uri),(di,'_browser_display_preview',lambda *a,**kw:uri),(sy,'MasterNodeClient',RemoteClient),(standby,'preflight_standby_replacement',preflight),(standby,'run_standby_replacement',replace),(BluetoothManager,'status',lambda self:[SimpleNamespace(companion_id='demo',paired=True,enabled=True,address='00:00:00:00:00:00',name='Demo',protocol='meshcore')]),(BluetoothManager,'adapter_state',lambda self:{'available':True,'powered':True}),(MeshCorePoller,'discover_contacts',lambda self:[{'name':'Test'}]),(update_release,'latest_release',lambda **kw:{'version':'0.6.17','newer':True,'tag':'v0.6.17','tarball_url':'https://example.invalid'}),(ge,'discovery_payload',lambda *a:{'nodes':[]}),(cl,'probe_devices',lambda *a:{'nodes':[]})]:stack.enter_context(patch.object(obj,key,value))
  for action in ('backlight','touch'):
   check('local '+action,lambda a=action:local_action(a));check('remote '+action,lambda a=action:remote_action(a))
  for name,fn in [('restore normal local',normal_local),('restore normal remote',normal_remote),('epaper local',preview_local),('epaper remote',preview_remote),('standby preflight dispatch',lambda:standby_call('/multi/preflight-standby-replacement','preflight')),('standby replace dispatch',lambda:standby_call('/multi/replace-standby','replace')),('mesh delete',mesh_delete),('mesh contacts refresh',contacts_refresh),('maintenance on/off',maintenance),('diagnostic clear',clear),('apply marker',lambda:marker('/apply','apply_request')),('reboot marker',lambda:marker('/system/reboot','reboot_request')),('github token/check/install/remove',github)]:check(name,fn)
  # Chromium navigation is administratively blocked; use actual HTTP responses
  # as offline documents and submit native browser FormData via the HTTP client.
  def qr_tests():
   successful(request('/test',{'test_action':'wifi_qr','current_device_id':master}));ok(json.loads((private/'test_request.json').read_text())['action']=='wifi_qr')
   successful(request('/test',{'test_action':'wifi_qr','current_device_id':'pink'}));ok(jsonlines()[-1]['device_id']=='pink' and jsonlines()[-1]['action']=='wifi_qr')
  def preferences():
   before=load(preference_path(cfg));h=successful(request('/device-nav/configure',{'device':'pink','mode':'fixed','fixed':'modules'}));ok(load(preference_path(cfg))['devices']['pink']['fixed']=='modules');ok('device=pink' in h.response_headers['Location']);ok(before.get('devices',{}).get(master)==load(preference_path(cfg)).get('devices',{}).get(master))
  def ha_reload():
   with patch.object(sy,'home_assistant_states',lambda:[]):
    successful(request('/reload',{'current_device_id':'pink'}));successful(request('/diagnostics/reload',{'current_device_id':master}));ok(sy.HA_PAGE_STATUS['connected'])
  def backup():
   h=request('/diagnostics/backup');ok(h.status==200 and h.wfile.getvalue()[:2]==b'PK');before=cfg.read_bytes();successful(request('/diagnostics/restore',{'backup_data':base64.b64encode(h.wfile.getvalue()).decode(),'current_device_id':master}));ok(cfg.read_bytes()==before and (private/'apply_request').exists())
  def import_modules():
   import zipfile
   from curnt.module_sdk.registry import ModuleRegistry
   manifest=(root/'examples/modules/example_temperature/module.toml').read_text();registry=ModuleRegistry(private/'modules')
   successful(request('/modules/import-zip',{'zip_data':base64.b64encode(make_zip(manifest)).decode(),'current_device_id':'pink'}));ok(registry.get('example_temperature') is not None)
   h=successful(request('/modules/toggle',{'module_id':'example_temperature','enabled':'on','current_device_id':'pink'}));ok(json.loads(h.wfile.getvalue())['enabled']);ok(s.require_display_config('pink')['custom_modules']['example_temperature']['enabled']);successful(request('/modules/delete',{'module_id':'example_temperature','current_device_id':'pink'}));ok(registry.get('example_temperature') is None)
  def make_zip(manifest):
   import zipfile
   data=io.BytesIO()
   with zipfile.ZipFile(data,'w') as z:z.writestr('module.toml',manifest)
   return data.getvalue()
  for name,fn in [('Wi-Fi QR local and remote',qr_tests),('adaptive start preference',preferences),('HA reload and diagnostic refresh',ha_reload),('module ZIP import, activation, delete',import_modules),('backup export/restore',backup)]:check(name,fn)
  def lighting():
   for on in ('1','0'):
    h=successful(request('/lighting/control',{'current_device_id':'jarvis','light_on':on,'brightness':'37'}));r=json.loads(h.wfile.getvalue());ok(r['on']==(on=='1'));event=jsonlines()[-1];ok(event['device_id']=='jarvis' and event['action']=='light_control' and event['on']==(on=='1') and event['brightness']==37)
  def bluetooth():
   from curnt.integrations.bluetooth.companions import BluetoothCompanion
   item=BluetoothCompanion('demo','00:00:00:00:00:00','Demo',paired=True,protocol='meshcore');actions=[]
   def disconnect(_self,cid,**kwargs):actions.append((cid,kwargs))
   with patch.object(BluetoothManager,'status',lambda self:[item]),patch.object(BluetoothManager,'enable',lambda self:{'available':True,'powered':True}),patch.object(BluetoothManager,'scan',lambda self,*a:[item]),patch.object(BluetoothManager,'connect',lambda self,*a:item),patch.object(BluetoothManager,'disconnect',disconnect):
    for route,form in [('/bluetooth/enable',{}),('/bluetooth/scan',{}),('/bluetooth/connect',{'address':item.address,'name':item.name}),('/bluetooth/disconnect',{'companion_id':'demo'}),('/bluetooth/reconnect',{'companion_id':'demo'}),('/bluetooth/remove',{'companion_id':'demo'})]:
     r=json.loads(successful(request(route,form)).wfile.getvalue());ok(r.get('ok') is True,(route,r))
    ok(actions==[('demo',{'pause':True}),('demo',{'remove_pairing':True})]);ok(BluetoothManager(private).store.load()[0].enabled);ok(BluetoothManager(private).store.load()[0].protocol=="meshcore")
  def mesh_actions():
   from curnt.modules.meshcoretastic.channels import channel_key
   target=channel_key('#audit');channel={'key':target,'name':'#audit','index':1};state_path=private/'meshcoretastic_state.json'
   with patch.object(MeshCorePoller,'discover_channels',lambda self:{'channels_ok':True,'contacts_ok':False,'channels':[channel],'device':{'adv_name':'Audit'}}):
    r=json.loads(successful(request('/meshcore/channels',{'companion_id':'demo'})).wfile.getvalue());ok(r['channels']==[channel]);ok(json.loads(state_path.read_text())['contacts']==[{'name':'Test'}])
   ms=MeshMessageStore(private)
   successful(request('/meshcore/options',{'channel_retention':'month','send_scope':'scope-a','path_hash_size':'2'}));ok(ms.retention()=='month' and ms.global_send_defaults()['path_hash_size']==2)
   successful(request('/meshcore/send-options',{'kind':'channel','target':target,'send_scope':'scope-b','path_hash_size':'3'}));ok(ms.conversation_send_settings('channel',target)['path_hash_size']==3)
   successful(request('/meshcore/send',{'kind':'channel','target':target,'message':'private audit fixture'}));msg=ms.page('channel',target)[-1];ok(msg.text=='private audit fixture' and msg.protocol_data['delivery_status']=='pending');ok((private/'meshcoretastic_outbox.wake').exists())
   successful(request('/meshcore/channel/add',{'channel_name':'other','channel_type':'hashtag'}));op=private/'meshcoretastic_management.json';ok(json.loads(op.read_text())[-1]['op']=='set_channel');successful(request('/meshcore/channel/remove',{'channel_id':target}));ok(json.loads(op.read_text())[-1]['op']=='delete_channel')
  def text_import():
   from curnt.module_sdk.registry import ModuleRegistry
   m=(root/'examples/modules/example_temperature/module.toml').read_text();r=ModuleRegistry(private/'modules');successful(request('/modules/import-text',{'module_text':'CURNT_MODULE_BUNDLE_V1\n---FILE: module.toml---\n'+m,'current_device_id':'pink'}));ok(r.get('example_temperature') is not None);successful(request('/modules/delete',{'module_id':'example_temperature','current_device_id':'pink'}));ok(r.get('example_temperature') is None)
  def cluster_actions():
   with patch.object(cl,'pair_node',lambda path,values:SimpleNamespace(public_dict=lambda:{'device_id':'test-new','host':values['host']})),patch.object(cl,'remove_node',lambda *a:(True,True)),patch.object(cl,'handover_to_standby',lambda st:calls.append(('handover',st.load_cluster().active_master_id))),patch.object(standby,'configure_standby',lambda store,dev:3):
    r=json.loads(successful(request('/multi/pair',{'host':'audit.local','port':'47772','pairing_code':'audit'})).wfile.getvalue());ok(r['node']['host']=='audit.local');successful(request('/multi/remove',{'device_id':'test-new'}));ok(jsonlines()[-1]['action']=='drop_device_runtime');successful(request('/multi/configure-standby',{'target_device_id':'overwatch'}));successful(request('/multi/handover',{'confirm_handover':'yes','current_device_id':master}));ok(remote_calls('handover')[-1][1]==master);ok(json.loads(successful(request('/multi/retry',{})).wfile.getvalue())=={'nodes':[]})
  def spotify():
   from curnt.services import spotify_direct, spotify_oauth_setup, tufty_music_api
   token=private/'spotify-audit.json';settings=private/'tufty-audit.json';redirect='http://127.0.0.1:8866/system/spotify/callback';real_complete=spotify_oauth_setup.complete_from_redirect;real_status=spotify_oauth_setup.status
   with patch.object(spotify_direct,'TOKEN_PATH',token),patch.object(tufty_music_api,'SETTINGS',settings),patch.object(spotify_oauth_setup,'complete_from_redirect',lambda sid,url:real_complete(sid,url,token,exchange=lambda *a:{'access_token':'audit-token','refresh_token':'audit-refresh','expires_in':3600})),patch.object(spotify_oauth_setup,'status',lambda cid:real_status(cid,token,request=lambda *a,**kw:{'id':'audit'})):
    h=successful(request('/system/spotify/start',{'spotify_client_id':'audit123','spotify_redirect_uri':redirect}));ok(h.response_headers.get('Location','').startswith('https://accounts.spotify.com/authorize?'));pending=spotify_oauth_setup.PENDING[session_id];successful(request('/system/spotify/complete',{'spotify_callback_url':redirect+'?'+urlencode({'state':pending['state'],'code':'audit-code'})}));ok(json.loads(token.read_text())['access_token']=='audit-token');h=successful(request('/system/spotify/test',{}));ok('Spotify-Verbindung erfolgreich' in h.wfile.getvalue().decode());successful(request('/system/spotify/disconnect',{}));ok(not token.exists())
  for name,fn in [('master light on/off and brightness',lighting),('all Bluetooth action endpoints',bluetooth),('MeshCore channel/send/settings actions',mesh_actions),('module text import',text_import),('cluster pair/remove/retry/standby/handover dispatch',cluster_actions),('Spotify authorization/test/disconnect',spotify)]:check(name,fn)
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':900});page.set_default_timeout(3000);page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());page.route('**/*',lambda r:r.abort())
   current=['/'];captured=[]
   def browser_fetch(path,method,body):
    h=raw_request(path,body.encode() if body is not None else None,current[0]);captured.append((method,path,h.status));return {'status':h.status,'body':h.wfile.getvalue().decode(errors='replace')}
   page.expose_function('auditHttp',browser_fetch)
   adapter="""<script>window.auditForms=[];function capture(form,button){const data=new URLSearchParams(button?new FormData(form,button):new FormData(form));auditForms.push({path:button?.getAttribute('formaction')||form.getAttribute('action')||'/',body:data.toString()});}document.addEventListener('submit',e=>{e.preventDefault();capture(e.target,e.submitter)},true);HTMLFormElement.prototype.submit=function(){capture(this,null)};window.fetch=async(input,o={})=>{const path=String(input);if(!path.startsWith('/'))throw Error('outside fixture');const r=await auditHttp(path,o.method||'GET',o.body==null?null:String(o.body));return new Response(r.body,{status:r.status});};</script>"""
   def go(route='display',device=master,path=None):
    current[0]=path or '/?page='+route+'&device='+device;h=raw_request(current[0]);ok(h.status==200,h.status);page.goto('about:blank');page.set_content(h.wfile.getvalue().decode().replace('</head>',adapter+'</head>',1),wait_until='domcontentloaded')
   def submit(sel,expected,field=None):
    page.locator(sel).first.click();forms=page.evaluate('window.auditForms.splice(0)');ok(len(forms)==1,forms);f=forms[0];ok(f['path'].split('?')[0]==expected,f['path']);ok(not field or field in f['body'],field);h=successful(raw_request(f['path'],f['body'].encode(),current[0]));target=h.response_headers.get('Location','');
    if target.startswith('/'):go(path=target)
   def modal():
    go('display','pink');page.locator('#preview-epaper-open').click();ok(page.locator('#preview-epaper-modal').is_visible());page.locator('#preview-epaper-cancel').click();ok(page.locator('#preview-epaper-modal').is_hidden());ok(not page.evaluate('auditForms.length'));page.locator('#preview-epaper-open').click();submit('#preview-epaper-confirm','/test','test_action=preview_current');ok(remote_calls('frame')[-1][1]=='pink')
   def help_test():
    go();page.locator('[data-help-topic="display-design"]').first.click();ok(page.locator('#help-drawer').is_visible());page.locator('#help-close').click();ok(page.locator('#help-drawer').is_hidden())
   def preview_test():
    go();page.locator('#preview-refresh').click();page.wait_for_function("!!document.querySelector('#screen-preview img')&&!document.querySelector('#preview-refresh').disabled",timeout=4000);ok(any(x[0]=='POST' and x[1]=='/preview/render' and x[2]==200 for x in captured))
   def restore_test():go('display','pink');submit('[name=test_action][value=normal_display]','/test','test_action=normal_display');ok(jsonlines()[-1]['device_id']=='pink')
   def navigation():
    go('device','pink');target=page.locator('.primary-nav a[href*="page=modules"]').get_attribute('href');ok('device=pink' in target,target);h=successful(request('/device-nav/select',{'device':'pink','page':'modules'}));go(path=h.response_headers['Location']);ok(page.locator('#modules').is_visible())
   def manuals():go('multi');page.locator('#multi-manual-toggle').click();ok(page.locator('#multi-manual').is_visible());page.locator('#multi-discover').click();ok(page.locator('#multi-manual').is_hidden())
   def standby_ui():go('multi');submit('[formaction="/multi/preflight-standby-replacement"]','/multi/preflight-standby-replacement','target_device_id=overwatch');ok(remote_calls('preflight')[-1][1]=='overwatch');submit('[formaction="/multi/replace-standby"]','/multi/replace-standby','target_device_id=overwatch');ok(remote_calls('replace')[-1][1]=='overwatch')
   def maint_ui():go('multi');ok(page.locator('[name=maintenance_action]').count()==0);go('diagnostics','pink');ok(page.locator('#esp-maintenance').is_visible());page.locator('#esp-maintenance').screenshot(path=str(out/'pink-maintenance.png'));submit('#esp-maintenance button','/device/maintenance','maintenance_action=pink');ok(load_power(private)['pink']['maintenance_requested']);submit('#esp-maintenance button','/device/maintenance','maintenance_action=pink');ok(not load_power(private)['pink']['maintenance_requested'])
   def builder():
    go(path='/modules?device=pink');page.locator('#creator-name').fill('Audit-Modul');page.locator('#generate-ai-prompt').click();ok('Audit-Modul' in page.locator('#ai-prompt-output').input_value());page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.auditClipboard=text}}})");page.locator('#copy-ai-prompt').click();ok('Audit-Modul' in page.evaluate('window.auditClipboard'))
   def module_editors():
    for device in (master,'pink'):
     go('modules',device);ids=page.locator('[data-open-module]').evaluate_all("els=>[...new Set(els.filter(e=>e.getClientRects().length).map(e=>e.dataset.openModule))]");ok(len(ids)>=7,ids)
     for mid in ids:
      page.locator('[data-open-module="'+mid+'"]:visible').first.click();ok(page.locator('#module-inline-slot [data-module="'+mid+'"]').is_visible(),mid);page.locator('[data-inline-module-close]').click();ok(page.locator('#module-inline-slot').is_hidden(),mid)
   def all_help():
    for route in ('display','device','multi','buttons'):
     go(route,'pink');topics=page.locator('[data-help-topic]:visible').evaluate_all('es=>[...new Set(es.map(e=>e.dataset.helpTopic))]')
     for topic in topics:
      page.locator('[data-help-topic="'+topic+'"]:visible').first.click();ok(page.locator('[data-help-panel="'+topic+'"]').is_visible(),topic);page.locator('#help-close').click();ok(page.locator('#help-drawer').is_hidden(),topic)
   def browser_start_pref():
    go('device','pink');page.locator('#device-start-mode').select_option('fixed');page.locator('#device-start-fixed').select_option('display');submit('form[action="/device-nav/configure"] button','/device-nav/configure','fixed=display');ok(load(preference_path(cfg))['devices']['pink']['fixed']=='display')
   def order_browser():
    go('display','pink');loc=page.locator('#overview-slots');before=loc.input_value();button=page.locator('.overview-slot-down:visible:not([disabled])').first
    if not button.count():page.locator('.overview-move-menu:visible').first.locator('summary').click();button=page.locator('.overview-slot-down:visible:not([disabled])').first
    button.click();ok(loc.input_value()!=before,loc.input_value());ok(page.locator('#curnt-save-button').is_visible());submit('#curnt-save-button','/save');ok(page.locator('#overview-slots').input_value()!=before)
   for name,fn in [('all built-in module editors on master and satellite',module_editors),('visible help topics',all_help),('browser fixed start page',browser_start_pref),('browser overview order and save',order_browser)]:check(name,fn)
   for name,fn in [('browser epaper cancel + confirm',modal),('browser help open + close',help_test),('browser preview refresh',preview_test),('browser restore normal',restore_test),('navigation link + actual HTTP dispatcher (separate)',navigation),('browser manual vs discovery',manuals),('browser standby preflight + replace',standby_ui),('browser maintenance toggle',maint_ui),('browser generator + clipboard adapter',builder)]:check(name,fn)
   browser.close()
 server.shutdown();server.server_close()
 (out/'results.json').write_text(json.dumps({'checks':checks,'requests':requests,'js_errors':errors,'external_boundaries':['Pi/ESP hardware, transport','standby preflight/replace peer workflow (existing tests separately)','HA/real render data','Bluetooth','GitHub service']},indent=2,ensure_ascii=False))
 print('TOTAL',len(checks),'PASS',sum(x['status']=='PASS' for x in checks),'FAIL',sum(x['status']=='FAIL' for x in checks),'JS_ERRORS',errors,flush=True)
 sys.exit(1 if any(x['status']=='FAIL' for x in checks) or errors else 0)
