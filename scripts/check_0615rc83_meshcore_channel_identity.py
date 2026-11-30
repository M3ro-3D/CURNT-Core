#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import sqlite3, json
from curnt.modules.meshcoretastic.channels import channel_key, channel_slot, hashtag_secret
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore

assert channel_key('#nrw') == 'hashtag:nrw'
assert channel_key('nrw', hashtag_secret('#nrw')) == 'hashtag:nrw'
private='11'*16
assert channel_key('nrw', private).startswith('private:')
assert channel_key('nrw', private) != channel_key('#nrw')
channels=[{'index':7,'name':'#nrw','key':'hashtag:nrw'}]
assert channel_slot(channels,'hashtag:nrw') == 7

with TemporaryDirectory() as td:
    root=Path(td); db=root/'meshcoretastic_messages.sqlite3'
    con=sqlite3.connect(db)
    con.executescript('''CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE messages(message_id TEXT PRIMARY KEY,source TEXT NOT NULL,type TEXT NOT NULL,sender TEXT NOT NULL,text TEXT NOT NULL,timestamp TEXT NOT NULL,received_at TEXT,channel_id TEXT,channel_name TEXT,snr REAL,rssi REAL,protocol_data TEXT NOT NULL DEFAULT '{}',target_device_ids TEXT NOT NULL DEFAULT '[]',direct_peer TEXT NOT NULL DEFAULT '',outgoing INTEGER NOT NULL DEFAULT 0);''')
    now=datetime.now(timezone.utc).isoformat()
    for mid,slot in [('old-a','6'),('old-b','7')]:
        con.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(mid,'meshcore-ble','channel','x','hello',now,now,slot,'#nrw',0,0,json.dumps({'channel_idx':int(slot)}),'[]','',0))
    con.commit(); con.close()
    store=MeshMessageStore(root)
    msgs=store.load()
    assert {m.channel_id for m in msgs} == {'hashtag:nrw'}
    assert {m.channel_index for m in msgs} == {6,7}
    fresh=MeshMessage('new','meshcore-ble','channel','x','new',datetime.now(timezone.utc),channel_id='hashtag:nrw',channel_name='#nrw',channel_index=7,protocol_data={'channel_idx':7,'channel_index':7,'channel_key':'hashtag:nrw'},received_at=datetime.now(timezone.utc))
    store.append(fresh)
    got={m.message_id:m for m in store.load()}['new']
    assert got.channel_id == 'hashtag:nrw' and got.channel_index == 7
print('rc83 MeshCore channel identity regression: PASS')

root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
runtime=(root/'curnt/app_runtime.py').read_text()
lighting=(root/'curnt/modules/meshcoretastic/lighting.py').read_text()
assert '_channel_meta.setdefault(str(_m.channel_id)' not in view
assert 'channel_index=idx' in backend and 'channel_slot(channels' in backend
assert 'message.channel_index' in runtime
assert 'msg.channel_index' in lighting
assert 'removable=(cid != "hashtag:public")' in view
print('rc83 channel UI/runtime identity contract: PASS')
