#!/usr/bin/env python3
"""Exercise the production client via AST and the master via mocked providers."""
import ast, asyncio, sys, time
from pathlib import Path
from unittest.mock import Mock, patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from curnt.services import tufty_music_api as api
from curnt.services.tufty_music_bridge import MusicBridge
from curnt.models import EntityState
src=ROOT/'presto_badgeware/curnt_presto_app.py'
names={'clear_volume','check_volume','volume_value','music_command','release_ring','network_tick','music_changed'}
body=[n for n in ast.parse(src.read_text()).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
time.ticks_add=lambda a,b:a+b;time.ticks_diff=lambda a,b:a-b
clock=[1000];calls=[]
async def get(path,payload=None):calls.append((path,payload));return {'accepted':True,'confirmed':False}
ns=dict(config={'music_target':'Living','apps':[True]*4},state=[{'source':'Living','can_volume':True,'volume':20},None,None,None],preview=25,page=0,volume_intent=None,volume_pending=None,volume_ack=None,volume_notice=None,now=lambda:clock[0],age=lambda t:clock[0]-t,tr=lambda a,b:a,pct=lambda x:x,wlan=SimpleNamespace(isconnected=lambda:True),config_ok=True,network_ready=True,request_render=lambda:None,net_status='online',last_settings=1000,pending=None,booting=False,ui_busy=False,view=1,command_busy=False,get=get,last_fetch=[1000]*4,time=time,app_enabled=lambda p:True,asyncio=asyncio)
exec(compile(ast.Module(body=body,type_ignores=[]),str(src),'exec'),ns)
ns['release_ring']();assert ns['preview'] is None and ns['volume_value'](ns['state'][0])==25
ns['check_volume'](ns['state'][0]);assert ns['volume_value'](ns['state'][0])==25
asyncio.run(ns['network_tick']());assert calls==[('music/command',{'action':'volume','value':25,'source':'Living','expected_source':'Living','scoped':True})]
clock[0]+=15000;ns['check_volume'](ns['state'][0]);assert ns['volume_value'](ns['state'][0])==25
ns['check_volume'](dict(ns['state'][0],volume=25));assert ns['volume_intent'] is None
# Coalesce while previous command is pending, no redundant writes.
ns['music_command']('volume',30);ns['music_command']('volume',32);ns['last_settings']=clock[0];asyncio.run(ns['network_tick']());assert calls[-1][1]['value']==32 and len(calls)==2
clock[0]+=21000;ns['check_volume'](ns['state'][0]);assert ns['volume_intent'] is None and ns['volume_notice']
# Room change cancels unsent write.
ns['music_command']('volume',42);ns['check_volume'](dict(ns['state'][0],source='Kitchen'));assert ns['volume_pending'] is None
# In-flight earlier ACK does not overwrite a newer intent.
async def slow(path,payload):
    ns['music_command']('volume',44);return {'accepted':True}
ns['get']=slow;ns['last_settings']=clock[0];ns['music_command']('volume',43);asyncio.run(ns['network_tick']());assert ns['volume_intent'][1]==44 and ns['volume_ack'] is None
print('PASS: volume release, stale readback, 15s delay, confirmation, coalescing, timeout, room change, in-flight newer input')
config={'hardware':'presto','presto_music_target':'Living','provider':'home_assistant'}
payload={'action':'volume','value':25,'source':'Living','expected_source':'Living','scoped':True}
ha=Mock();ha.base_url='http://ha.invalid';ha.token='fixture';ha.get.return_value=EntityState('media_player.music','playing',{'source':'Living','supported_features':4,'volume_level':.2})
bridge=MusicBridge(ha,'media_player.music')
with patch.object(api,'bridge',return_value=bridge),patch('urllib.request.urlopen') as post:
    post.return_value.__enter__.return_value.status=200
    assert api.command(config,{},payload)['accepted'];assert ha.get.call_count==1 and post.call_count==1
    import json
    req=post.call_args.args[0];assert req.full_url.endswith('/volume_set') and json.loads(req.data)=={'entity_id':'media_player.music','volume_level':.25}
    ha.get.return_value=EntityState('media_player.music','playing',{'source':'Kitchen','supported_features':4,'volume_level':.2})
    try:api.command(config,{},payload)
    except ValueError:pass
    else:raise AssertionError('wrong room allowed')
    assert post.call_count==1
config['provider']='spotify_direct';music=Mock();music.command.return_value={'accepted':True}
with patch.object(api,'bridge',return_value=music),patch.object(api,'native_state',return_value={'source':'Living','can_volume':True,'device_id':'d'}) as cached:
    assert api.command(config,{},payload)['accepted'];cached.assert_called_once_with();music.state.assert_not_called();music.command.assert_called_once_with('volume',25,device_id='d')
print('PASS: master HA single state read + volume-only POST, wrong room rejected; Spotify cached state + targeted volume only')
