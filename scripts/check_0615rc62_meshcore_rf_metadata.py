#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import asyncio, hashlib, sys, types
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.backend import MeshCorePoller

# Scope names are cryptographic inputs in MeshCore: CURNT canonicalizes user input.
with TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    store.set_global_send_defaults('DE-NW',2)
    assert store.global_send_defaults()=={'scope':'de-nw','path_hash_size':2}
    store.set_conversation_send_settings('channel','5',inherit=False,scope='De-Nw',path_hash_size=3)
    assert store.conversation_send_settings('channel','5')['scope']=='de-nw'

class ET:
    ERROR='error'; CONTACT_MSG_RECV='contact'; CHANNEL_MSG_RECV='channel'; RX_LOG_DATA='rxlog'; ACK='ack'
mesh=types.ModuleType('meshcore'); mesh.EventType=ET; sys.modules['meshcore']=mesh
class Result:
    def __init__(self,payload=None,type='ok'): self.payload=payload or {}; self.type=type
class Commands:
    async def send_device_query(self): return Result({'max_channels':0})
    async def get_contacts(self, *args, **kwargs): return Result({})
class Client:
    def __init__(self): self.commands=Commands(); self.handlers={}; self.decrypt=False
    def subscribe(self,t,cb,*a,**k): self.handlers[t]=cb
    def set_decrypt_channel_logs(self,v): self.decrypt=bool(v)
    async def start_auto_message_fetching(self):
        text='Alice: Hallo'; ts=123456789
        mh=int.from_bytes(hashlib.sha256(ts.to_bytes(4,'little')+text.encode()).digest()[:4],'little')
        await self.handlers[ET.RX_LOG_DATA](types.SimpleNamespace(payload={
            'msg_hash':mh,'route_type':0,'route_typename':'TC_FLOOD','transport_code':'a1b2c3d4',
            'path_len':7,'path_hash_size':2,'path':'00112233445566778899aabbccdd',
            'snr':8.25,'rssi':-91,'recv_time':123456790,'pkt_hash':42}))
        # Message framing itself reports mode=1 => 2 bytes. RX log confirms it.
        await self.handlers[ET.CHANNEL_MSG_RECV](types.SimpleNamespace(payload={
            'channel_idx':5,'path_hash_mode':1,'path_len':7,'sender_timestamp':ts,'text':text}))
    async def stop_auto_message_fetching(self): pass
    async def disconnect(self): pass
client=Client()
class MC:
    @staticmethod
    async def create_ble(*a,**k): return client
mesh.MeshCore=MC
seen=[]
asyncio.run(MeshCorePoller('AA')._fetch(seen.append,fetch_seconds=0))
assert client.decrypt is True
assert len(seen)==1
m=seen[0]; p=m.protocol_data
assert p['path_len']==7 and p['path_hash_size']==2
assert p['transport_code']=='a1b2c3d4' and p['route_typename']=='TC_FLOOD'
assert m.snr==8.25 and m.rssi==-91
assert p['rf_log']['pkt_hash']==42

view=(ROOT/'curnt/web_setup_view_impl.py').read_text()
get=(ROOT/'curnt/web_get.py').read_text()
assert '_encoded & 0x3f' not in view
assert '((_encoded >> 6) & 0x03) + 1' not in view
assert 'pdata.get("path_hash_size")' in view
assert '"path_hash_size":hash_size' in get
assert "client.subscribe(EventType.RX_LOG_DATA, rx_log)" in (ROOT/'curnt/modules/meshcoretastic/backend.py').read_text()
print('rc62 meshcore RF metadata: ok')
