#!/usr/bin/env python3
from __future__ import annotations
import asyncio, sys, tempfile, types
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

# Regression 1: the app viewport must have a real bounded flex parent.
view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
assert '.curnt-workspace{{flex:1 1 auto;min-height:0;display:flex;overflow:hidden}}' in view
assert 'if selected_device.local else ""' in view and 'start_nav_html' in view
assert 'active_page in {"start", "system", "apps"}' in view and 'active_page = "diagnostics"' in view

# Regression 2: a pending DM is handed to the live contact object from the same BLE session.
class ET:
    ERROR='error'; CONTACT_MSG_RECV='contact'; CHANNEL_MSG_RECV='channel'; ACK='ack'
mesh=types.ModuleType('meshcore'); mesh.EventType=ET
sys.modules['meshcore']=mesh
from curnt.modules.meshcoretastic.backend import MeshCorePoller
from curnt.modules.meshcoretastic.models import MeshMessage

class Ev:
    def __init__(self,t='ok',payload=None): self.type=t; self.payload=payload or {}
class Commands:
    def __init__(self): self.sent_to=None
    async def send_device_query(self): return Ev(payload={'max_channels':0})
    async def set_path_hash_mode(self,mode): return Ev()
    async def set_flood_scope(self,scope): return Ev()
    async def get_contacts(self, *args, **kwargs): return Ev(payload={'abcdef1234567890':{'public_key':'abcdef1234567890','adv_name':'Alice','path':'kept'}})
    async def send_msg(self,target,text):
        self.sent_to=target
        assert isinstance(target,dict), 'live contact object must be used'
        assert target.get('path')=='kept'
        return Ev(payload={'expected_ack':bytes.fromhex('01020304'),'suggested_timeout':1})
class Client:
    def __init__(self): self.commands=Commands()
    def subscribe(self,*a,**k): pass
    async def start_auto_message_fetching(self): pass
    async def stop_auto_message_fetching(self): pass
    async def wait_for_event(self,*a,**k): return None
    async def disconnect(self): pass
client=Client()
class FakeMeshCore:
    @staticmethod
    async def create_ble(*a,**k): return client
mesh.MeshCore=FakeMeshCore
poller=MeshCorePoller('AA:BB:CC:DD:EE:FF')
q=MeshMessage('out1','meshcore-ble','direct','Ich','Hallo',datetime.now(timezone.utc),protocol_data={'outgoing':True,'delivery_status':'pending','contact_prefix':'abcdef123456'},received_at=datetime.now(timezone.utc))
updates=[]
result=asyncio.run(poller._fetch(lambda m:None,fetch_seconds=0,outbox=(q,),update_outbox=lambda mid,**v: updates.append((mid,v))))
assert result['messages_sent']==1
assert any(v.get('delivery_status')=='sent' for _,v in updates)
assert any(v.get('delivery_status')=='unconfirmed' for _,v in updates)
print('OK rc43 MeshCore runtime/UI regression contract')
