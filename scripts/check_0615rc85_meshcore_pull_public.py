#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import sqlite3, json
from curnt.modules.meshcoretastic.channels import channel_key
from curnt.modules.meshcoretastic.store import MeshMessageStore

# Public identity is invariant under Companion slot/secret representation.
assert channel_key('Public') == 'hashtag:public'
assert channel_key('#Public', '11'*16) == 'hashtag:public'
assert channel_key('PUBLIC', '22'*16) == 'hashtag:public'
assert channel_key('#nrw', '11'*16).startswith('private:')

# Repair exactly the rc83/84 bad Public rows without collapsing arbitrary private channels.
with TemporaryDirectory() as td:
    root=Path(td); db=root/'meshcoretastic_messages.sqlite3'
    con=sqlite3.connect(db)
    con.executescript('''CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL); CREATE TABLE messages(message_id TEXT PRIMARY KEY,source TEXT NOT NULL,type TEXT NOT NULL,sender TEXT NOT NULL,text TEXT NOT NULL,timestamp TEXT NOT NULL,received_at TEXT,channel_id TEXT,channel_name TEXT,channel_index INTEGER,snr REAL,rssi REAL,protocol_data TEXT NOT NULL DEFAULT '{}',target_device_ids TEXT NOT NULL DEFAULT '[]',direct_peer TEXT NOT NULL DEFAULT '',outgoing INTEGER NOT NULL DEFAULT 0);''')
    now=datetime.now(timezone.utc).isoformat()
    rows=[
      ('bad-public','private:deadbeef','Public',1,{'channel_key':'private:deadbeef','channel_index':1}),
      ('private-nrw','private:cafebabe','#nrw',4,{'channel_key':'private:cafebabe','channel_index':4}),
    ]
    for mid,cid,name,idx,pdata in rows:
        con.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(mid,'meshcore-ble','channel','x','hello',now,now,cid,name,idx,0,0,json.dumps(pdata),'[]','',0))
    con.execute("INSERT INTO meta(key,value) VALUES('channel_identity_v2','1')")
    con.commit(); con.close()
    store=MeshMessageStore(root)
    got={m.message_id:m for m in store.load()}
    assert got['bad-public'].channel_id == 'hashtag:public'
    assert got['bad-public'].protocol_data['channel_key'] == 'hashtag:public'
    assert got['bad-public'].channel_index == 1
    assert got['private-nrw'].channel_id == 'private:cafebabe'

root=Path(__file__).resolve().parents[1]
backend=(root/'curnt/modules/meshcoretastic/backend.py').read_text()
assert 'if reason == "no_event_received":' in backend
assert 'bool(getattr(client, "is_connected", False))' not in backend
assert backend.index('reason == "no_event_received"') < backend.index('# A new/unknown DM peer')
assert (root/'VERSION').read_text().strip().startswith('0.6.15rc')
print('rc85 MeshCore Public/pull regression: PASS')
