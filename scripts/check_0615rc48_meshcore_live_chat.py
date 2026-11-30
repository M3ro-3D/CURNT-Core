from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone, timedelta
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore

root=Path(__file__).resolve().parents[1]
web=(root/'curnt/web_setup_view_impl.py').read_text()
get=(root/'curnt/web_get.py').read_text()
post=(root/'curnt/web_post_system.py').read_text()
assert '/api/meshcore/updates?' in web
assert 'setInterval(refreshCurrent,3000)' in web
assert "if(document.hidden)return Promise.resolve()" in web
assert "X-CURNT-MeshCore" in web and "X-CURNT-MeshCore" in post
assert 'pdata.get("path_len")' in web
assert 'm.snr' in web
assert 'if(m.outgoing)return\'\'' in web
assert '/api/meshcore/updates' in get
with TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    t=datetime.now(timezone.utc)
    a=MeshMessage('a','meshcore-ble','channel','A','one',t,channel_id='0',channel_name='Public',protocol_data={'path_len':2},snr=7.5,received_at=t)
    b=MeshMessage('b','meshcore-ble','channel','B','two',t+timedelta(seconds=1),channel_id='0',channel_name='Public',protocol_data={'path_len':1},snr=-3.0,received_at=t+timedelta(seconds=1))
    assert store.append(a) and store.append(b)
    got=store.since('channel','0',t.isoformat(),after_id='a')
    assert [m.message_id for m in got]==['b']
print('rc48 meshcore live chat contract: OK')
