#!/usr/bin/env python3
from pathlib import Path
from datetime import datetime, timezone
import tempfile
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore

with tempfile.TemporaryDirectory() as td:
    st=MeshMessageStore(Path(td)); now=datetime.now(timezone.utc)
    m=MeshMessage('out1','meshcore-ble','direct','Ich','Hallo',now,protocol_data={'outgoing':True,'contact_prefix':'aabbcc','delivery_status':'pending'},received_at=now)
    assert st.append(m)
    assert [x.message_id for x in st.pending_outbox()]==['out1']
    assert st.update_protocol('out1',delivery_status='sent',expected_ack='01020304')
    assert st.pending_outbox()==[]
    got=st.load()[0]
    assert got.protocol_data['delivery_status']=='sent' and got.protocol_data['expected_ack']=='01020304'

remote=Path('curnt/remote_output.py').read_text()
runtime=Path('curnt/app_runtime.py').read_text()
web=Path('curnt/web_post_system.py').read_text()
art=Path('curnt/screens/curnt_mode.py').read_text()
assert '_skip_presentation_transition": True' not in remote
assert 'rendered_key.startswith("meshcore-curnt:")' in remote
assert 'rendered_kinds[target.device_id] = runtime_kind' in remote
assert remote.index('client.frame(') < remote.rindex('rendered_kinds[target.device_id] = runtime_kind')
assert 'presentation_key = str(rendered_keys.get(target.device_id' in runtime
assert 'poller.send_direct' not in web and 'poller.send_channel' not in web
assert '"delivery_status": "pending"' in web
assert 'bounded set of deterministic editorial zones' in art and 'for _ in range(attempts)' not in art
print('OK rc40 MeshCore outbox / rendered lighting truth / art contract')
