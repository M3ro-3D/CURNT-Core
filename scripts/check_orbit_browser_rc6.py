"""Real Chromium layout and command wiring with synthetic authenticated APIs.
Run: python scripts/check_orbit_browser_rc6.py THEME_FILE OUTPUT_DIR.
Requires Chromium and Playwright; no external network or real commands.
"""
from pathlib import Path
import json,sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.web_remote import ASSETS
from curnt.web_login_style import css,remote_panel
theme=json.loads(Path(sys.argv[1]).read_text());out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
cfg=dict(web_remote=True,apps=[True,True,True,True,True],av_enabled=True,room_id='r',rooms=[dict(id='r',name='Esszimmer mit langem Namen'),dict(id='s',name='Wohnzimmer')],music_target='speaker',account_scope='test',catalogue_search=True,search_sources=['spotify_direct','music_assistant'],printers=[dict(id='p',name='CORE One')],theme_extension=theme)
music=dict(source='speaker',account_scope='test',title='Ein längerer Titel · Musik',artist='Ein Künstler',audio_source='spotify',playing=True,duration=243,position=23,can_volume=True,can_shuffle=True,can_repeat=True,media_categories=['playlists','podcasts','artists','albums','tracks','radio'],volume=48,bookmarks=[],shortcuts=[])
room=dict(room_status=dict(temperature=19.8,humidity=51),categories=[dict(kind='climate',devices=[dict(id='climate.heating',name='Heizung mit langem Namen',available=True,mode='value',value=20,min=5,max=30,step=.5,unit='°C',state='on',toggle=True)]),dict(kind='light',devices=[dict(id='light.a',name='Esszimmer Licht',available=True,mode='value',value=48,min=0,max=100,step=1,state='on',toggle=True)])])
timer=dict(status='idle',name='Mein Timer',manual_seconds=300,presets=[dict(name='Tee',seconds=180),dict(name='Kochen',seconds=600)])
printer=dict(state='PRINTING',name='Langes Modell mit Dateiname.gcode',progress=55,remaining=1700,elapsed=300)
av=dict(activities=[dict(id='one',name='Fernsehen',icon='tv',can_stop=True)],last={})
commands=[]
def route(r):
    path=urlsplit(r.request.url).path
    if path in ASSETS:
        f,m=ASSETS[path]
        p=ROOT/'assets'/('fonts' if 'fonts/' in path else 'web')/f
        if not p.exists():r.fulfill(status=404,body='');return
        data=p.read_bytes()
        if f=='remote.html':
            data=data.decode().replace('<!-- CURNT_LOGIN_STYLE -->','<style>'+css(remote=True)+'</style>').replace('<!-- CURNT_LOGIN_PANEL -->',remote_panel()).replace('<!-- CURNT_REMOTE_VERSION -->','rc6')
        r.fulfill(status=200,content_type=m,body=data);return
    if path.endswith('/command'):
        commands.append((path,r.request.post_data_json));r.fulfill(json={'accepted':True,'confirmed':True});return
    response={'/remote/session':{'authenticated':True},'/remote/api/presto/settings':cfg,'/remote/api/music/state':music,'/remote/api/room/state':room,'/remote/api/timer/state':timer,'/remote/api/print/state':printer,'/remote/api/av/state':av,'/remote/api/music/media':{'items':[]}}
    r.fulfill(json=response.get(path,{}))
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    for width in (320,390,768,1024,1440):
        pg=browser.new_page(viewport={'width':width,'height':850})
        pg.route('**/*',route);errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.add_init_script("localStorage.setItem('curnt.web.theme','orbit')")
        pg.goto('http://curnt.test/remote')
        pg.wait_for_selector('.orbit-workspace')
        pg.wait_for_selector('.library')
        pg.wait_for_function("document.getElementById('orbitStyles').sheet!==null")
        assert pg.evaluate("document.getElementById('silkStyles').media==='not all' && document.getElementById('silkRoomStyles').media==='not all'")
        for app,marker in [('Music','.library'),('Room','.rc-card'),('Print','.pc-card'),('Timer','.timer-number'),('AV','.av-card')]:
            pg.locator(f'.nav button[data-section="{app}"]').click()
            pg.wait_for_selector(marker)
            pg.wait_for_timeout(80)
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),(width,app,pg.evaluate('document.documentElement.scrollWidth'))
            assert pg.evaluate("Array.from(document.querySelectorAll('[id]')).every(e=>document.querySelectorAll('#'+CSS.escape(e.id)).length===1)"),(width,app)
            if width in (390,1440):pg.screenshot(path=str(out/f'{width}-{app}.png'),full_page=True)
        pg.evaluate("applyRemoteTheme('light',true)")
        assert pg.locator('.orbit-workspace').count()==0
        assert pg.evaluate("document.getElementById('orbitStyles').media==='not all'")
        pg.evaluate("applyRemoteTheme('orbit',true)")
        assert pg.locator('.orbit-workspace').count()==1
        assert not errors,errors
        pg.close()
    browser.close()
print('PASS: 25 real Chromium layouts, unique controls, theme switching and no browser runtime errors')
