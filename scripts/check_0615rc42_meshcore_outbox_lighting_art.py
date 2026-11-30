#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import time

from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.lighting import command_for
from curnt.lighting.commands import SUPPORTED_LIGHTING_COMMANDS, apply_lighting_command
from curnt.render.canvas import Canvas
from curnt.render.fonts import fonts_from_config
from curnt.screens.curnt_mode import render_meshcore_art

with TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    now=datetime.now(timezone.utc)
    msg=MeshMessage('out1','meshcore-ble','direct','Ich','Hallo',now,protocol_data={'outgoing':True,'contact_prefix':'aabbccddeeff','delivery_status':'pending'},received_at=now)
    assert store.append(msg)
    assert [m.message_id for m in store.pending_outbox()]==['out1']
    assert store.update_protocol('out1',delivery_status='sent',send_attempts=1)
    assert store.pending_outbox()==[]
    assert dict(store.load()[0].protocol_data)['delivery_status']=='sent'


from curnt.web_setup import create_configuration
import tomllib
old={'home_assistant':{'url':'http://ha','token':'x'},'modules':{'meshcoretastic':{'enabled':True,'channel_ids':['0']}}}
form={'module_meshcoretastic':['on'],'meshcore_channel_id':['0'],'meshcore_light_enabled__channel_0':['on'],'meshcore_light_effect__channel_0':['peak'],'meshcore_light_color__channel_0':['red'],'meshcore_light_priority__channel_0':['7'],'meshcore_light_overview_seconds__channel_0':['12'],'meshcore_light_curnt_seconds__channel_0':['13']}
parsed=tomllib.loads(create_configuration(form,old,validate_display_hardware=False))
rules=parsed['modules']['meshcoretastic']['lighting_rules']
assert rules == [{'source':'channel:0','enabled':True,'effect':'peak','color':'red','priority':7}]
view=Path('curnt/web_setup_view_impl.py').read_text()
assert 'data-meshcore-light-toggle' in view and 'is-open' in view
assert 'Peak – 80 % → aus' in view

assert 'temporary_peak' in SUPPORTED_LIGHTING_COMMANDS
rule={'enabled':True,'effect':'peak','color':'red','priority':5}
cmd=command_for(msg,rule,mode='curnt')
assert cmd['command']=='temporary_peak' and cmd['brightness']==80 and cmd['duration_seconds']==1.0

class FakeLight:
    kind='sk6812'
    def __init__(self): self.calls=[]
    def temporary_peak(self,**kw): self.calls.append(kw)
f=FakeLight(); apply_lighting_command(f,cmd)
assert f.calls and f.calls[0]['brightness']==80

msgs=[MeshMessage(str(i),'x','channel',f'User{i%4}',f'Autodidakt Community Fandi D-NW E/mobil Enthusiasten Technik Essen Repeater Strom Hardy Falk Nachricht {i}',now) for i in range(25)]
canvas=Canvas(fonts_from_config({}))
t0=time.perf_counter(); render_meshcore_art(canvas,msgs,seed_text='contract'); elapsed=time.perf_counter()-t0
assert elapsed < 2.0, elapsed
print('OK rc42 MeshCore outbox/lighting/art contract',round(elapsed,3),'s')
