"""SILK presentation scope tests with real saved Gen2 identity and HTML renderers."""
from bs4 import BeautifulSoup
import pytest
from curnt import edition, web_setup_aux_views as aux, web_setup_view_impl as view
from curnt.services import badgeware
from curnt.device_start_web import available_from_html

@pytest.fixture
def home(monkeypatch,tmp_path):
    p=tmp_path/'config.toml';p.write_text('[local]\nlanguage="de"\n')
    data={'local':{'language':'de'}}
    for mod in (aux,view):
        monkeypatch.setattr(mod,'CONFIG_PATH',p)
        monkeypatch.setattr(mod,'read_private',lambda:data)
    store=aux.store_for(p); node,*_=store.ensure_node(name='MoD',room='Flur')
    store.save_display(node.device_id,{'display':{'enabled':True}})
    key=badgeware.add(tmp_path/'tufty_music.json','Christian',hardware='android')
    return store,node,key,data

def doc(home,page,*,badge=''):
    store,node,key,data=home
    d=dict(data);d['display']=dict(store.display_config(node.device_id).get('display',{}))
    return BeautifulSoup(view.render_page(data=d,active_page=page,current_device_id=node.device_id,csrf_token='test-csrf',badgeware_key=badge),'html.parser')

def check_active(d,home,tab):
    top=d.select('.device-tabs .active'); assert len(top)==1
    assert ('silk-home' in top[0]['class']) == home
    assert top[0]['aria-current']=='page'
    current=d.select('.primary-nav .active');assert len(current)==1
    assert current[0].get_text(strip=True)==tab
    assert d.select_one('.curnt-css-bridge .device-to-page')

def test_main_home_and_local_display_share_real_id(home,monkeypatch):
    monkeypatch.setattr(edition,'is_core',lambda:False)
    d=doc(home,'start');check_active(d,True,'Übersicht')
    assert len(d.select('.device-tabs .device-tab'))==3
    assert d.select_one('a.silk-home')['href']=='/?page=start'
    assert d.select_one('.silk-home-shortcut a[href*="page=multi"]')
    assert set(a.get_text(strip=True) for a in d.select('.primary-nav a'))=={'Übersicht','Räume','Integrationen','System'}
    d=doc(home,'device');check_active(d,False,'Gerät')
    assert d.select_one('.device-tabs .active').get_text(strip=True)=='MoD'
    raw=view.render_page(data={'local':{'language':'de'},'display':{'enabled':True}},active_page='device',current_device_id=home[1].device_id,csrf_token='test-csrf')
    assert available_from_html(raw)=={'display','modules','device'}
    d=doc(home,'display');check_active(d,False,'Anzeige')
    assert d.select_one('#display-config-form [name=current_device_id]')['value']==home[1].device_id

def test_rooms_and_nfc_only_on_rooms_page(home,monkeypatch):
    monkeypatch.setattr(edition,'is_core',lambda:False)
    d=doc(home,'rooms');check_active(d,True,'Räume')
    assert d.select_one('#rooms form[action="/system/rooms"]')
    assert d.select_one('#nfc-tags form[action="/system/nfc-assignments"]')
    d=BeautifulSoup(aux.render_master_system_page(home[3],'tester','test-csrf'),'html.parser')
    check_active(d,True,'System')
    assert not d.select('#rooms,#nfc-tags')
    assert d.select_one('.frame-tabs a[href*="page=multi"]')
    assert d.select_one('#system-config-form')

def test_headless_core_and_badgeware(home,monkeypatch):
    monkeypatch.setattr(edition,'is_core',lambda:True)
    d=doc(home,'start');check_active(d,True,'Übersicht')
    assert len(d.select('.device-tabs .device-tab'))==2
    assert 'MoD' not in d.select_one('.device-tabs').get_text()
    d=doc(home,'rooms');check_active(d,True,'Räume')
    d=doc(home,'multi');check_active(d,True,'System')
    assert d.select_one('.frame-tabs .active').get_text(strip=True)=='Geräte'
    d=doc(home,'device',badge=home[2]);check_active(d,False,'Gerät')
    assert d.select_one('.device-tabs .active.badgeware-android')

def test_headless_main_no_phantom_display(home,monkeypatch):
    monkeypatch.setattr(edition,'is_core',lambda:False)
    home[0].save_display(home[1].device_id,{'display':{'enabled':False}})
    d=doc(home,'start');check_active(d,True,'Übersicht')
    assert len(d.select('.device-tabs .device-tab'))==2

@pytest.mark.parametrize('width',[1440,390])
def test_browser_flow_anchors(home,monkeypatch,width):
    from playwright.sync_api import sync_playwright
    monkeypatch.setattr(edition,'is_core',lambda:True)
    store,node,key,data=home
    raw=view.render_page(data=data,active_page='rooms',current_device_id=node.device_id,csrf_token='test-csrf')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':width,'height':800})
        page.set_content(raw,wait_until='domcontentloaded')
        assert page.locator('.device-tabs .active.silk-home').count()==1
        assert page.locator('.primary-nav .active').inner_text()=='Räume'
        geometry=page.evaluate('''() => {
          const box=s=>document.querySelector(s).getBoundingClientRect();
          const device=box('.device-tabs .active'), tab=box('.primary-nav .active');
          const line=box('.device-to-page .from'), to=box('.device-to-page .to');
          const frame=box('.curnt-frame-top'), end=box('.page-to-frame');
          return {device:device.x+device.width/2, tab:tab.x+tab.width/2, start:line.x, to:to.x, end:end.x, frame:frame.top, endBottom:end.bottom, doc:document.documentElement.scrollWidth};
        }''')
        assert abs(geometry['device']-geometry['start'])<=2,geometry
        assert abs(geometry['tab']-geometry['to'])<=2,geometry
        assert abs(geometry['tab']-geometry['end'])<=2,geometry
        assert abs(geometry['frame']-geometry['endBottom'])<=2,geometry
        assert geometry['doc']<=width+1,geometry
        browser.close()
