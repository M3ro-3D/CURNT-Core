#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
import json, sqlite3
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.delivery import delivery_view

root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
aux=(root/'curnt/web_setup_aux_views.py').read_text()
assert 'if mesh_app_available and active_page == "apps":' in view
assert '.mesh-app.page-active{display:flex;' in view
assert '{mesh_app_js if active_page == "apps" else ""}' in view
assert 're.search(r"<main\\b[^>]*>"' in aux
assert delivery_view({'delivery_status':'waiting_contact'})['label']=='Wartet auf Kontakt'

with TemporaryDirectory() as td:
    d=Path(td)
    now=datetime.now(timezone.utc)
    legacy=[{
      'message_id':'legacy-1','source':'meshcore-ble','type':'direct','sender':'Peer','text':'Hallo',
      'timestamp':now.isoformat(),'received_at':now.isoformat(),'channel_id':None,'channel_name':None,
      'snr':None,'rssi':None,'protocol_data':{'pubkey_prefix':'a1b2c3d4e5f6'},'target_device_ids':[]
    }]
    (d/'meshcoretastic_messages.json').write_text(json.dumps(legacy))
    store=MeshMessageStore(d)
    assert store.path.exists() and not store.legacy_path.exists()
    assert [m.message_id for m in store.load()]==['legacy-1']
    outgoing=MeshMessage('out-1','curnt','direct','Ich','Antwort',now,received_at=now,protocol_data={'outgoing':True,'contact_prefix':'a1b2c3d4e5f6','delivery_status':'pending','attempt_counter_version':2})
    assert store.append(outgoing)
    assert not store.append(outgoing)
    assert [m.message_id for m in store.pending_outbox()]==['out-1']
    assert [m.message_id for m in store.page('direct','a1b2c3d4e5f6',limit=50)]==['legacy-1','out-1']
    assert store.update_protocol('out-1',delivery_status='waiting_contact',last_send_error='Kontakt fehlt')
    pending=store.pending_outbox(); assert len(pending)==1 and pending[0].protocol_data['delivery_status']=='waiting_contact'
    with sqlite3.connect(store.path) as con:
        assert con.execute('select count(*) from messages').fetchone()[0]==2
print('OK rc45 MeshCore web/SQLite contract')
