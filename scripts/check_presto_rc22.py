#!/usr/bin/env python3
"""Host-side settings, input and packaging contracts; no hardware emulator."""
import ast,sys,tempfile,json,unittest,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from curnt.services import badgeware,room_control,presto_settings,presto_download,badgeware_package,tufty_power
APP=ROOT/'presto_badgeware/curnt_presto_app.py'
class Contracts(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/'tufty_music.json'
    self.doc={'badgeware':{'p':{'name':'Presto','hardware':'presto','token':'p'*40,'room_enabled':True,'fixed_room':'Esszimmer','room_access':[]},'t':{'name':'Tufty','hardware':'tufty','token':'t'*40,'room_enabled':True,'room_access':['b']}},'room_control_rooms':{'a':{'name':'Esszimmer'},'b':{'name':'Küche'}}};self.p.write_text(json.dumps(self.doc))
 def test_migration(self):
    self.assertEqual(badgeware.resolved_fixed_room(self.doc,'p'),'a'); self.assertEqual(list(room_control.authenticate(self.p,'Bearer '+'p'*40)[0]),['a']);self.assertEqual(list(room_control.authenticate(self.p,'Bearer '+'t'*40)[0]),['b'])
 def test_room_write(self):
    badgeware.configure_presto_room(self.p,'p','b','Speaker');self.assertEqual(badgeware.resolved_fixed_room(badgeware.load(self.p),'p'),'b');self.assertEqual(list(room_control.authenticate(self.p,'Bearer '+'p'*40)[0]),['b']);self.assertRaises(ValueError,badgeware.configure_presto_room,self.p,'t','a','Speaker')
 def test_timeout(self):
    self.assertEqual(badgeware.presto_idle_seconds(self.doc,'p'),180);badgeware.configure_presto_standby(self.p,'p',0);self.assertEqual(badgeware.presto_idle_seconds(badgeware.load(self.p),'p'),0);self.assertRaises(ValueError,badgeware.configure_presto_standby,self.p,'p',13);self.assertRaises(ValueError,badgeware.configure_presto_standby,self.p,'t',60)
 def request(self,token,app='menu',idle=True,print_idle=True):
    out=[];h=types.SimpleNamespace(headers={'Authorization':'Bearer '+token*40},path='/api/tufty/presto/settings?app='+app,send_json=lambda data,status=200:out.append((data,status)))
    with patch.object(tufty_power,'timer_idle',return_value=idle),patch.object(tufty_power,'timer_activity_marker',return_value=['same']),patch.object(tufty_power,'print_idle',return_value=print_idle):presto_settings.handle(h,self.p,{})
    return out[0]
 def test_settings_auth(self):
    self.assertEqual(self.request('t')[1],403);self.assertEqual(self.request('x')[1],403);data,status=self.request('p');self.assertEqual(status,200);self.assertEqual(data['room_id'],'a');self.assertTrue(data['idle'])
 def test_activity(self):
    self.assertFalse(self.request('p',idle=False)[0]['idle']);self.assertFalse(self.request('p',app='print',print_idle=False)[0]['idle']);self.assertTrue(self.request('p',app='room',print_idle=False)[0]['idle'])
 def test_package(self):
    self.assertEqual(badgeware_package.parse(presto_download.archive()),badgeware_package.bundled());self.assertEqual(badgeware_package.bundled()[0],'0.7.7rc22')
 def test_touch_wake(self):
    # Execute the actual input loop with deterministic touch samples and no drawing/network.
    seq=iter([(0,0,False),(130,145,True),(130,145,True),(130,145,False),(0,0,False),(130,145,True),(130,145,False)])
    p=types.SimpleNamespace(touch_a=(0,0,False));p.touch_poll=lambda:setattr(p,'touch_a',next(seq));actions=[];noop=lambda *a:None
    g=dict(presto=p,curnt_ota=types.SimpleNamespace(healthy=noop),splash=noop,now=lambda:1000,asleep=True,swallow=False,highlighted=-1,reveal_at=None,splash_anim=None,booting=False,prior_page=-1,page=1,view=0,last_local_tick=1,fetch_pending=False,last_touch=0,confirmation=None,state=[None]*4,ring_hit=lambda *a:False,tap=lambda *a:actions.append(a),render=noop,network_tick=noop,power_tick=noop,leds=noop,time=types.SimpleNamespace(sleep_ms=noop))
    def wake():g['asleep']=False
    g['wake']=wake
    node=next(n for n in ast.parse(APP.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='run');exec(compile(ast.Module(body=[node],type_ignores=[]),str(APP),'exec'),g)
    with self.assertRaises(StopIteration):g['run']()
    self.assertEqual(actions,[(130,145)]);self.assertFalse(g['swallow'])
 def test_standby(self):
    levels=[];g=dict(config={'idle_seconds':180},asleep=False,config_ok=True,active_known=True,idle_confirmed=True,pending=None,confirmation=None,age=lambda _:180000,last_touch=0,presto=types.SimpleNamespace(set_backlight=levels.append))
    node=next(n for n in ast.parse(APP.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='power_tick');exec(compile(ast.Module(body=[node],type_ignores=[]),str(APP),'exec'),g)
    g['idle_confirmed']=False;g['power_tick']();self.assertEqual(levels,[]);g['idle_confirmed']=True;g['power_tick']();self.assertEqual(levels,[0]);self.assertTrue(g['asleep'])
if __name__=='__main__':unittest.main(verbosity=2)
