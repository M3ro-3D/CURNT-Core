"""SILK room ownership, isolation, cache and browser checks."""
import json
from types import SimpleNamespace
import pytest
from bs4 import BeautifulSoup
from curnt import edition, web_setup_aux_views as aux, web_setup_view_impl as view
from curnt.services import badgeware as bw,room_control as rc,room_targets as rt,tufty_audio_outputs as audio
from curnt.web_nfc_tags import system_section
from curnt.web_room_control import body

STATES=[{'entity_id':'light.kitchen','state':'on','attributes':{'friendly_name':'Kitchen light','brightness':128,'supported_color_modes':['brightness']},'_curnt':{'area_id':'kitchen','area_name':'Kitchen'}}]
def form(**kw):return {k:[v] for k,v in kw.items()}

@pytest.fixture
def data(tmp_path):
    p=tmp_path/'tufty_music.json'
    # Global editor works even before a single Badgeware device is paired.
    rc.configure(p,None,form(room_settings='add',room_name='Küche'),ha_areas={})
    rid=next(iter(rc.rooms(bw.load(p))))
    r2=rc.configure_room_identity(p,'Wohnzimmer')
    return p,rid,r2

def test_global_scope_preserves_devices_and_music(data):
    p,rid,r2=data
    key=bw.add(p,'Tufty')
    rc.configure(p,key,{'room_settings':['access'],'room_access':[rid]})
    original=bw.load(p)['badgeware']
    rt.save(p,None,rid,{k:'Stereo M' if k=='spotify_direct' else rt.KEEP for k in rt.PROVIDERS})
    rc.configure(p,None,form(room_settings='save',room_id=rid,room_name='Küche neu',room_area='kitchen',enable_light='1',main_light='light.kitchen'),STATES,ha_areas={})
    doc=bw.load(p)
    assert doc['badgeware']==original and rt.target(doc,rid,'spotify_direct')=='Stereo M'
    assert rc.rooms(doc)[rid]['categories'][0]['main']=='light.kitchen'
    rt.save(p,None,rid,{k:rt.KEEP for k in rt.PROVIDERS})
    assert rc.rooms(bw.load(p))[rid]['name']=='Küche neu'
    before=p.read_bytes()
    for action in ['assignment','settings','access','order','tag_assignment']:
        with pytest.raises(ValueError):rc.configure(p,None,form(room_settings=action,room_id=rid))
    assert p.read_bytes()==before

def test_partial_gong_does_not_materialize_or_overwrite_other_rooms(data,monkeypatch):
    p,rid,r2=data
    monkeypatch.setattr(audio,'cached_outputs',lambda *_:[{'location':'ha:media_player.kitchen','name':'Kitchen'}])
    bw.configure_presto_timer_targets(p,{rid:'ha:media_player.kitchen'},partial=True)
    bw.configure_presto_timer_targets(p,{r2:''},partial=True)
    doc=bw.load(p)
    assert doc['presto_timer_room_targets']=={rid:'ha:media_player.kitchen',r2:''}
    before=p.read_bytes()
    with pytest.raises(ValueError):bw.configure_presto_timer_targets(p,{'unknown':''},partial=True)
    with pytest.raises(ValueError):bw.configure_presto_timer_targets(p,{rid:'',r2:''},partial=True)
    assert p.read_bytes()==before
    rc.configure(p,None,form(room_settings='remove',room_id=r2))
    assert bw.load(p)['presto_timer_room_targets']=={rid:'ha:media_player.kitchen'}

@pytest.mark.parametrize('core',[False,True])
@pytest.mark.parametrize('language',['de','en'])
def test_actual_pages_only_one_editor(data,monkeypatch,core,language):
    p,rid,r2=data;cfg=p.with_name('config.toml');cfg.write_text('[local]\nlanguage="'+language+'"\n');d={'local':{'language':language}}
    for mod in (aux,view):
        monkeypatch.setattr(mod,'CONFIG_PATH',cfg);monkeypatch.setattr(mod,'read_private',lambda:d)
    monkeypatch.setattr(edition,'is_core',lambda:core)
    store=aux.store_for(cfg);node,*_=store.ensure_node(name='Test',room='Flur');store.save_display(node.device_id,{'display':{'enabled':True}})
    key=bw.add(p,'Tufty');presto=bw.add(p,'Presto',hardware='presto');android=bw.add(p,'Android',hardware='android')
    raw=view.render_page(data=d,active_page='rooms',current_device_id=node.device_id,csrf_token='test',ha_states=STATES)
    soup=BeautifulSoup(raw,'html.parser')
    assert len(soup.select('#rooms .rc-existing-room'))==2
    for id in (rid,r2):
        room=soup.select_one('#room-'+id)
        assert len(room.select('[name=room_name]'))==1
        assert room.select_one('[name=main_light] option[value="light.kitchen"]')
        assert room.select_one('[name=room_target_spotify_direct]') and room.select_one('[name=gong_'+id+']')
        assert all(f.select_one('[name=csrf_token]')['value']=='test' for f in room.select('form'))
    assert soup.select_one('#nfc-tags') and bool(soup.select_one('#hue-room-ambient'))==core
    assert not any(f.find_parent('form') for f in soup.select('form'))
    for key in (key,presto,android):
        page=BeautifulSoup(view.render_page(data=d,active_page='applications_room',current_device_id=node.device_id,csrf_token='test',badgeware_key=key,ha_states=STATES),'html.parser')
        assert not page.select('[name=main_light],[name=room_name],[name=room_target_spotify_direct]')
        assert page.select_one('[name=room_enabled]') and page.select_one('a[href="/?page=rooms"]')
    integ=BeautifulSoup(aux.render_master_system_page(d,'tester','test',integrations=True),'html.parser')
    assert not integ.select('form[action="/system/presto-timer-rooms"],#hue-room-ambient')
    assert integ.select_one('a[href="/?page=rooms"]')
    if core:assert integ.select_one('a[href="/?page=rooms#hue-room-ambient"]')

def test_browser_global_controls_and_device_order(data):
    from playwright.sync_api import sync_playwright
    p,rid,r2=data;key=bw.add(p,'Tufty')
    raw=system_section(p,'csrf',ha_states=STATES,unified=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        page=b.new_page(viewport={'width':1000,'height':800});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.set_content(raw,wait_until='domcontentloaded')
        room=page.locator('#room-'+rid)
        room.locator('.rc-existing-room > summary').click();room.locator('.silk-room-controls > summary').click()
        room.locator('[name=enable_light]').check();room.locator('[name=main_light]').select_option('light.kitchen')
        assert room.locator('.rc-tu-content').inner_text()
        assert not errors,errors
        page.set_content(body(p,key,'csrf',ha_states=STATES,device_only=True),wait_until='domcontentloaded')
        assert page.locator('.rc-room-shell').count()==2
        assert not page.locator('.rc-room-move-down').first.is_disabled()
        assert page.locator('.rc-room-move-up').first.is_disabled()
        assert not errors,errors
        b.close()

@pytest.mark.parametrize('core',[False,True])
@pytest.mark.parametrize('ha_enabled',[True,False])
def test_server_passes_cached_entities(data,monkeypatch,core,ha_enabled):
    from curnt import web_setup_server_impl as server
    p,rid,r2=data;cfg=p.with_name('config.toml');cfg.write_text('[local]\nlanguage="de"\n');d={'local':{'language':'de'},'features':{'home_assistant':ha_enabled}}
    for mod in (aux,view,server):
        monkeypatch.setattr(mod,'CONFIG_PATH',cfg);monkeypatch.setattr(mod,'read_private',lambda:d)
    monkeypatch.setattr(edition,'is_core',lambda:core)
    store=aux.store_for(cfg);node,*_=store.ensure_node(name='Test',room='Flur');store.save_display(node.device_id,{'display':{'enabled':True}})
    called=[]
    monkeypatch.setattr(server,'load_ha_entity_cache',lambda:(called.append(True) or STATES,123))
    monkeypatch.setattr(server,'device_context',lambda *_:(SimpleNamespace(local=True,device_id=node.device_id),d))
    request=SimpleNamespace(session=lambda:SimpleNamespace(username='tester',csrf_token='test'),headers={})
    html=server.Handler.current_page(request,active_page='rooms',current_device_id=node.device_id)
    soup=BeautifulSoup(html,'html.parser')
    assert bool(soup.select_one('#rooms [name=main_light] option[value="light.kitchen"]'))==ha_enabled
    assert len(called)==int(ha_enabled)
