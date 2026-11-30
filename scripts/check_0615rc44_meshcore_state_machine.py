#!/usr/bin/env python3
from __future__ import annotations
import asyncio, json, sys, tempfile, types
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))

from curnt.modules.meshcoretastic.delivery import delivery_view
assert delivery_view({'delivery_status':'pending','send_attempts':135})['label']=='Ausstehend'
assert delivery_view({'delivery_status':'pending','send_attempts':2,'attempt_counter_version':2})['label']=='Ausstehend · Versuch 2'

view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
assert 'grid-template-rows:minmax(0,1fr) auto' in view
assert "status.label||'Ausstehend'" in view and "status.error||''" in view
assert "x.last_success||''" in view

class ET:
    ERROR='error'; CONTACT_MSG_RECV='contact'; CHANNEL_MSG_RECV='channel'; ACK='ack'
mesh=types.ModuleType('meshcore'); mesh.EventType=ET; sys.modules['meshcore']=mesh
from curnt.modules.meshcoretastic.backend import MeshCorePoller
from curnt.modules.meshcoretastic.models import MeshMessage
class Ev:
    def __init__(self,t='ok',payload=None): self.type=t; self.payload=payload or {}
class Commands:
    async def send_device_query(self): return Ev(payload={'max_channels':0})
    async def set_path_hash_mode(self,mode): return Ev()
    async def set_flood_scope(self,scope): return Ev()
    async def get_contacts(self, *args, **kwargs): return Ev(payload={})
    async def send_msg(self,target,text): assert target==bytes.fromhex('abcdef123456'); return Ev(payload={'expected_ack':b'', 'suggested_timeout':1})
class Client:
    def __init__(self): self.commands=Commands()
    def get_contact_by_key_prefix(self,prefix): return None
    def subscribe(self,*a,**k): pass
    async def start_auto_message_fetching(self): pass
    async def stop_auto_message_fetching(self): pass
    async def disconnect(self): pass
client=Client()
class FakeMeshCore:
    @staticmethod
    async def create_ble(*a,**k): return client
mesh.MeshCore=FakeMeshCore
q=MeshMessage('out','meshcore-ble','direct','Ich','Hallo',datetime.now(timezone.utc),protocol_data={'outgoing':True,'delivery_status':'pending','contact_prefix':'abcdef123456','send_attempts':135},received_at=datetime.now(timezone.utc))
updates=[]
r=asyncio.run(MeshCorePoller('AA')._fetch(lambda m:None,fetch_seconds=0,outbox=(q,),update_outbox=lambda mid,**v:updates.append(v)))
assert r['messages_sent']==1
assert any(u.get('send_attempts')==1 for u in updates), updates

# A successful contact lookup counts exactly one actual transport call.
class Commands2(Commands):
    def __init__(self): self.calls=0
    async def get_contacts(self, *args, **kwargs): return Ev(payload={'abcdef1234567890':{'public_key':'abcdef1234567890','adv_name':'Alice','path':'route'}})
    async def send_msg(self,target,text): self.calls+=1; assert target['path']=='route'; return Ev(payload={'expected_ack':b'', 'suggested_timeout':1})
class Client2(Client):
    def __init__(self): self.commands=Commands2()
    def get_contact_by_key_prefix(self,prefix): return {'public_key':'abcdef1234567890','adv_name':'Alice','path':'route'}
client2=Client2(); FakeMeshCore.create_ble=staticmethod(lambda *a,**k: _async_value(client2))
async def _dummy(): pass
async def _make(v): return v
def _async_value(v): return _make(v)
updates=[]
r=asyncio.run(MeshCorePoller('AA')._fetch(lambda m:None,fetch_seconds=0,outbox=(q,),update_outbox=lambda mid,**v:updates.append(v)))
assert client2.commands.calls==1 and r['messages_sent']==1
assert any(u.get('send_attempts')==1 and u.get('attempt_counter_version')==2 for u in updates), updates

# Runtime state deep-merges connection updates so last_success survives an error state.
from curnt.modules.meshcoretastic.runtime import MeshCoreRuntime
with tempfile.TemporaryDirectory() as td:
    rt=MeshCoreRuntime(Path(td),{'modules':{}})
    rt._write(connection={'state':'sleeping','last_success':'2026-09-29T21:30:00+00:00'})
    rt._write(connection={'state':'error','reason':'temporary'})
    state=json.loads(rt.state_path.read_text())
    assert state['connection']['last_success']=='2026-09-29T21:30:00+00:00'
print('OK rc44 MeshCore state-machine/UI contract')
