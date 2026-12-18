"""SILK device room access, legacy compatibility, hardware-specific forms."""
import pytest
from bs4 import BeautifulSoup
from curnt.services import badgeware as bw,room_targets as rt,room_control as rc,tufty_music_api as music
from curnt.services import presto_settings
from curnt.web_badgeware import device_body,application_body,CREDENTIAL_SCRIPT
from curnt.web_room_control import body as room_body
from curnt.web_tufty_timer import body as timer_body
from curnt.atomic_io import atomic_write_json

@pytest.fixture
def setup(tmp_path):
    p=tmp_path/'tufty_music.json'
    a=rc.configure_room_identity(p,'Living');b=rc.configure_room_identity(p,'Kitchen');c=rc.configure_room_identity(p,'Bedroom')
    k=bw.add(p,'Phone',hardware='android');o=bw.add(p,'Presto',hardware='presto');t=bw.add(p,'Tufty')
    for key in (k,o):bw.configure_presto_room(p,key,a,'Living speaker',{b:'Kitchen speaker'})
    d=bw.load(p);d['badgeware'][k].update(application='curnt_music',spotify_profile='second',display_name='Phone owner');d['badgeware'][o].update(application='curnt_music',display_name='Keep hidden');atomic_write_json(p,d,mode=0o600)
    return p,a,b,c,k,o,t

def test_unchanged_access(setup):
    p,a,b,c,k,o,t=setup;before=bw.load(p);old=before['badgeware'][k]
    bw.configure_presto_room_access(p,k,a,[b]);d=bw.load(p);assert d==before
    assert music.authenticated_config('Bearer '+old['token'],d,b)['presto_music_target']=='Kitchen speaker'
    assert music.authenticated_config('Bearer '+old['token'],d,c) is None
    assert presto_settings.snapshot(d,k,d['badgeware'][k])['default_room_id']==a

def test_change_default(setup):
    p,a,b,c,k,o,t=setup
    bw.configure_presto_room_access(p,k,b,[a]);d=bw.load(p)
    assert {r:v['music_target'] for r,v in bw.presto_room_choices(d,k).items()}=={a:'Living speaker',b:'Kitchen speaker'}
    bw.configure_presto_room_access(p,k,c,[a,b]);d=bw.load(p)
    assert {r:v['music_target'] for r,v in bw.presto_room_choices(d,k).items()}=={a:'Living speaker',b:'Kitchen speaker',c:''}
    assert d['badgeware'][o]['fixed_room']==a

def test_central_overrides(setup):
    p,a,b,c,k,o,t=setup
    for value in ('New speaker',''):
        rt.save(p,None,a,{provider:value if provider=='spotify_direct' else rt.KEEP for provider in rt.PROVIDERS})
        bw.configure_presto_room_access(p,k,a,[b,c]);d=bw.load(p)
        assert all(bw.presto_room_choices(d,i)[a]['music_target']==value for i in (k,o))
        assert d['badgeware'][k]['presto_music_target']=='Living speaker'
        assert bw.presto_room_choices(d,k)[b]['music_target']=='Kitchen speaker'

def test_explicit_none_and_unresolved(setup):
    p,a,b,c,k,o,t=setup;d=bw.load(p);d['badgeware'][k].update(fixed_room='Removed room',presto_music_target='Old speaker',room_access=[a]);atomic_write_json(p,d,mode=0o600)
    bw.configure_presto_room_access(p,k,bw.KEEP_UNRESOLVED_ROOM,[b]);d=bw.load(p)
    assert d['badgeware'][k]['fixed_room']=='Removed room' and d['badgeware'][k]['presto_music_target']=='Old speaker'
    bw.configure_presto_room_access(p,k,'',[b]);d=bw.load(p)
    assert bw.resolved_fixed_room(d,k)=='' and d['badgeware'][k]['presto_music_target']==''
    assert set(bw.presto_room_choices(d,k))=={b}
    assert music.authenticated_config('Bearer '+d['badgeware'][k]['token'],d,a) is None

def test_atomic_validation(setup):
    p,a,b,c,k,o,t=setup;before=p.read_bytes()
    for key,room,allowed in ((k,'missing',[b]),(k,a,['missing']),(t,a,[b]),(k,bw.KEEP_UNRESOLVED_ROOM,[b])):
        with pytest.raises(ValueError):bw.configure_presto_room_access(p,key,room,allowed)
        assert p.read_bytes()==before

def test_hidden_name(setup):
    p,a,b,c,k,o,t=setup
    bw.configure_personalization(p,o,display_name=None,spotify_profile='default');assert bw.load(p)['badgeware'][o]['display_name']=='Keep hidden'
    bw.configure_personalization(p,k,display_name='',spotify_profile='default');assert bw.load(p)['badgeware'][k]['display_name']==''

@pytest.mark.parametrize('lang',['de','en'])
def test_forms(setup,lang):
    p,a,b,c,k,o,t=setup
    for key in (k,o,t):
        soup=BeautifulSoup(device_body(p,key,'csrf',lang),'html.parser')
        assert bool(soup.select_one('[data-android-qr]'))==(key==k)
        assert bool(soup.select_one('[name=display_name]'))==(key==k)
        assert soup.select_one('[name=spotify_profile]')
        assert not soup.select('[name=presto_music_target],input[name^=presto_target_]')
        if key!=t:
            form=soup.select_one('form:has([name=silk_room_access])')
            assert form.select_one('[name=fixed_room] option[selected]')['value']==a
            assert form.select_one('[name=presto_room_access][checked]')['value']==b
            assert form.select_one('a[href="/?page=rooms#room-'+a+'/music"]')
            assert 'Living speaker' in form.get_text() and 'Kitchen speaker' in form.get_text()
            assert form.select_one('[name=csrf_token]')['value']=='csrf'
            room=BeautifulSoup(room_body(p,key,'csrf',lang,device_only=True),'html.parser')
            assert room.select_one('a[href="/?page=device&device=badgeware-'+key+'"]')
            assert not room.select('[name=room_access],[name=main_light]')
            timer=BeautifulSoup(timer_body(p,key,'csrf',lang),'html.parser')
            assert timer.select_one('a[href="/?page=rooms"]')
    app=BeautifulSoup(application_body(p,k,'csrf',lang),'html.parser')
    assert app.select_one('[data-direct-music-source] a[href*="page=device"]')
    assert app.select_one('[data-direct-music-source] a[href="/?page=integrations#spotify-system"]')

@pytest.mark.parametrize('width',[1440,390])
def test_browser(setup,width):
    from playwright.sync_api import sync_playwright
    p,a,b,c,k,o,t=setup
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':width,'height':800});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        for key in (k,o,t):
            page.set_content(device_body(p,key,'csrf')+CREDENTIAL_SCRIPT,wait_until='domcontentloaded')
            assert page.locator('[data-android-qr]').count()==int(key==k)
            if key!=t:
                form=page.locator('form').filter(has=page.locator('[name=silk_room_access]'))
                form.locator('[name=fixed_room]').select_option(b)
                form.locator('[name=presto_room_access][value="'+a+'"]').check()
                values=form.evaluate('(f)=>Array.from(new FormData(f).entries())')
                assert ['fixed_room',b] in values and ['presto_room_access',a] in values
                assert not any(n.startswith('presto_target_') or n=='presto_music_target' for n,v in values)
            assert not errors,errors
        browser.close()

@pytest.mark.parametrize('core',[False,True])
@pytest.mark.parametrize('role',['active','satellite'])
def test_post_dispatch(setup,monkeypatch,core,role):
    from curnt import web_post,edition
    from curnt.web_http import WebHTTPMixin
    from types import SimpleNamespace
    p,a,b,c,k,o,t=setup
    monkeypatch.setattr(web_post,'CONFIG_PATH',p.with_name('config.toml'))
    monkeypatch.setattr(web_post,'store_for',lambda *_:SimpleNamespace(local_role=lambda:role))
    monkeypatch.setattr(edition,'is_core',lambda:core)
    results=[]
    class Request(web_post.WebPostMixin,WebHTTPMixin):
        path='/multi/badgeware/device'
        def form(self):return {'csrf_token':['csrf'],'badgeware_id':[k],'silk_room_access':['1'],'fixed_room':[b],'presto_room_access':[a]}
        def session(self):return SimpleNamespace(csrf_token='csrf')
        def action_redirect(self,*args,**kwargs):results.append(('redirect',kwargs))
        def send_json(self,data,status=200):results.append(('json',status))
    before=p.read_bytes();Request().do_POST()
    if role=='active':
        assert results==[('redirect',{'page':'device','device':'badgeware-'+k,'kind':'success'})]
        assert bw.resolved_fixed_room(bw.load(p),k)==b
    else:
        assert results==[('json',403)] and p.read_bytes()==before
