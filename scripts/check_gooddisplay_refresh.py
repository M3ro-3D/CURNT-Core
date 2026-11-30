#!/usr/bin/env python3
"""Offline browser UI + real authenticated HTTP saves for node refresh policy."""
import os, sys, tempfile, threading, argparse
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory(prefix='curnt-refresh-test-') as td:
    base=Path(td);cfg=base/'config.toml';cfg.write_text('[features]\nhome_assistant = true\n[home_assistant]\nurl = "http://127.0.0.1:9"\ntoken = "test-token"\n');os.environ['CURNT_PRIVATE_CONFIG']=str(cfg)
    from curnt import web_setup as ws
    from curnt.gen2.state import Generation2Store, NodeHardware, ClusterMember, ClusterState, GOODDISPLAY_PANEL
    from curnt.web_setup_server_impl import Handler
    from curnt.web_setup_aux_views import render_satellite_page
    from curnt.web_auth import write_auth
    from curnt.display.profiles import PANEL_PROFILES
    s=Generation2Store(base);ident,hw,*_=s.ensure_node(name='MoD',hardware=NodeHardware(GOODDISPLAY_PANEL));local=ident.device_id
    members={local:ClusterMember(local,'MoD',role='active',capabilities=hw.capabilities(),reachable='reachable',secret='test'), 'remote':ClusterMember('remote','J.A.R.V.I.S.',role='satellite',capabilities=NodeHardware(GOODDISPLAY_PANEL,refresh_policy='full_only',full_refresh_driver='gxepd2').capabilities(),reachable='reachable',secret='test'), 'other':ClusterMember('other','Pink',role='satellite',capabilities=NodeHardware('waveshare_7in5_v2').capabilities(),reachable='reachable',secret='test')}
    s.save_cluster(ClusterState('fixture',local,members=members))
    for id in members:s.save_display(id,{'display':{'enabled':True,'refresh_interval_seconds':300}})
    write_auth(ws.AUTH_PATH,'audit','test-password-123');ws.SETUP_COMPLETE_PATH.touch();sid,session=ws.SESSIONS.create('audit')
    class H(Handler):
        def log_message(self,*a):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=server.serve_forever,daemon=True).start();origin=f'http://127.0.0.1:{server.server_port}'
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self,*a,**kw):return None
    opener=build_opener(NoRedirect())
    def request(path,fields=None):
        req=Request(origin+path,data=urlencode([tuple(x) for x in fields],doseq=True).encode() if fields is not None else None,headers={'Cookie':f'{ws.SESSION_COOKIE}={sid}','Referer':origin+'/?page=hardware&device='+local,'Content-Type':'application/x-www-form-urlencoded'})
        try:r=opener.open(req,timeout=8)
        except HTTPError as exc:r=exc
        with r:return r.code,r.read().decode('utf-8'),dict(r.headers)
    def get(id=local):
        code,html,h=request('/?page=hardware&device='+id);assert code==200,(code,html[:300]);return html
    def save(id,fields,path='/save'):
        before=s.load_node()['hardware'];code,html,headers=request(path,fields)
        flash=ws.SESSIONS.pop_flash(sid)
        assert code in (200,303),(code,html[:300],flash)
        assert not flash or flash[1]!='error',flash
        return before
    before_other=(base/'displays'/'remote.json').read_bytes();before_local=(base/'displays'/f'{local}.json').read_bytes();before_config=cfg.read_bytes()
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);p=b.new_page(viewport={'width':1440,'height':900});p.route('**/*',lambda route:route.abort())
        p.set_content(get(),wait_until='domcontentloaded');sel=p.locator('[name=display_refresh_policy]');panel=p.locator('[name=display_panel]');assert sel.is_visible() and sel.input_value()=='mixed';driver=p.locator('[name=display_full_refresh_driver]');assert driver.is_visible() and driver.input_value()=='waveshare';driver.select_option('gooddisplay');sel.select_option('full_only');assert p.locator('#save-scope').input_value()=='hardware'
        fields=p.locator('#display-config-form').evaluate('f=>Array.from(new FormData(f).entries())');save(local,fields,'/save?device='+local)
        assert s.node_hardware().full_refresh_only and s.node_hardware().full_refresh_driver=='gooddisplay';assert cfg.read_bytes()==before_config;assert (base/'displays'/f'{local}.json').read_bytes()==before_local;assert (base/'displays'/'remote.json').read_bytes()==before_other
        p.set_content(get(),wait_until='domcontentloaded');assert sel.input_value()=='full_only' and driver.input_value()=='gooddisplay';p.screenshot(path=str(out/'gooddisplay_hardware.png'));print('PASS master browser -> HTTP save -> reload, no Global/DisplayConfig modifications',flush=True)
        for pid in PANEL_PROFILES:
            if pid=='waveshare_7in5b_v3_bwr':continue # not offered by existing UI
            panel.select_option(pid);assert sel.is_visible()==driver.is_visible()==(pid==GOODDISPLAY_PANEL),pid
        panel.select_option(GOODDISPLAY_PANEL);p.locator('[name=local_display_enabled]').uncheck();assert not sel.is_visible() and not driver.is_visible();p.locator('[name=local_display_enabled]').check();assert sel.is_visible() and driver.is_visible();print('PASS dynamic panel/headless field gating without layout script',flush=True)
        p.set_content(get('remote'),wait_until='domcontentloaded');assert sel.is_visible() and sel.is_disabled() and sel.input_value()=='full_only' and driver.is_visible() and driver.is_disabled() and driver.input_value()=='gxepd2';p.set_content(get('other'),wait_until='domcontentloaded');assert not sel.is_visible() and driver.count()==0;print('PASS remote read-only, Waveshare hidden',flush=True)
        # Same server, local node after demotion; no new hardware or remote infrastructure.
        s.update_node_trust(role='satellite')
        # Role derives from trust and cluster; remove cluster file to emulate paired Satellite.
        s.cluster_path.unlink(missing_ok=True)
        assert s.local_role()=='satellite',s.local_role()
        code,doc,h=request('/?page=system');assert code==200,(code,doc[:300]);p.set_content(doc,wait_until='domcontentloaded');node_sel=p.locator('[name=node_refresh_policy]');assert node_sel.is_visible() and node_sel.input_value()=='full_only';node_sel.select_option('mixed');node_driver=p.locator('[name=node_full_refresh_driver]');assert node_driver.input_value()=='gooddisplay';node_driver.select_option('gxepd2');fields=node_sel.evaluate('e=>Array.from(new FormData(e.form).entries())');save(local,fields,'/satellite/system-save');assert not s.node_hardware().full_refresh_only and s.node_hardware().full_refresh_driver=='gxepd2';code,doc,h=request('/?page=system');assert code==200;p.set_content(doc,wait_until='domcontentloaded');assert node_sel.input_value()=='mixed' and node_driver.input_value()=='gxepd2';p.screenshot(path=str(out/'gooddisplay_satellite.png'));print('PASS satellite browser -> HTTP save -> reload, apply requested',flush=True);assert (base/'apply_request').exists()
        p.set_viewport_size({'width':390,'height':844});node_driver.scroll_into_view_if_needed();p.screenshot(path=str(out/'gooddisplay_mobile.png'));b.close()
    server.shutdown()
