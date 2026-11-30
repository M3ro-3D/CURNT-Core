#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import asyncio, sys, types
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.backend import MeshCorePoller

with TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    assert store.global_send_defaults()=={'scope':'','path_hash_size':1}
    store.set_global_send_defaults('DE-NW',2)
    assert store.conversation_send_settings('channel','0')=={'scope':'de-nw','path_hash_size':2,'inherit':True}
    store.set_conversation_send_settings('channel','0',inherit=False,scope='DE',path_hash_size=3)
    assert store.conversation_send_settings('channel','0')=={'scope':'de','path_hash_size':3,'inherit':False}
    store.set_conversation_send_settings('channel','0',inherit=True)
    assert store.conversation_send_settings('channel','0')['scope']=='de-nw'
    store.set_retention('month')
    assert store.global_send_defaults()['scope']=='de-nw', 'retention save must not overwrite send defaults'

class ET:
    ERROR='error'; CONTACT_MSG_RECV='contact'; CHANNEL_MSG_RECV='channel'; RX_LOG_DATA='rxlog'; ACK='ack'
mesh=types.ModuleType('meshcore'); mesh.EventType=ET; sys.modules['meshcore']=mesh
class Result:
    def __init__(self,payload=None,type='ok'): self.payload=payload or {}; self.type=type
class Commands:
    def __init__(self): self.calls=[]
    async def send_device_query(self): return Result({'max_channels':0})
    async def get_contacts(self, *args, **kwargs): return Result({})
    async def set_path_hash_mode(self,mode): self.calls.append(('size',mode)); return Result()
    async def set_flood_scope(self,scope): self.calls.append(('scope',scope)); return Result()
    async def send_chan_msg(self,chan,msg): self.calls.append(('send',chan,msg)); return Result()
class Client:
    def __init__(self): self.commands=Commands()
    def subscribe(self,*a,**k): pass
    def set_decrypt_channel_logs(self,*a,**k): pass
    async def start_auto_message_fetching(self): pass
    async def stop_auto_message_fetching(self): pass
    async def disconnect(self): pass
client=Client()
class MC:
    @staticmethod
    async def create_ble(*a,**k): return client
mesh.MeshCore=MC
poller=MeshCorePoller('AA')
q=MeshMessage('x','meshcore-ble','channel','Ich','Hallo',datetime.now(timezone.utc),channel_id='0',protocol_data={'outgoing':True,'send_scope':'DE-NW','path_hash_size':2},received_at=datetime.now(timezone.utc))
asyncio.run(poller._fetch(lambda m:None,fetch_seconds=0,outbox=(q,),update_outbox=lambda *a,**k:None))
assert client.commands.calls[:3]==[('size',1),('scope','de-nw'),('send',0,'Hallo')], client.commands.calls

view=(ROOT/'curnt/web_setup_view_impl.py').read_text()
post=(ROOT/'curnt/web_post_system.py').read_text()
assert 'Globale Sendeeinstellung verwenden' in view and 'Path Hash Size' in view
assert 'data-mesh-inherit' in view and 'mesh-composer-controls' in view
assert '_encoded & 0x3f' not in view and '((_encoded >> 6) & 0x03) + 1' not in view
assert 'pdata.get("path_hash_size")' in view
assert '/meshcore/send-options' in post
assert '"send_scope": str(send_context.get' in post and '"path_hash_size": int(send_context.get' in post
print('rc59 meshcore send scope: ok')
