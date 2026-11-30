from pathlib import Path
import tempfile
from datetime import datetime, timezone, timedelta
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.models import MeshMessage
text=(Path(__file__).resolve().parents[1]/"curnt/web_setup_view_impl.py").read_text()
assert "data-mesh-channel-tab=" in text and "mesh-unread-dot" in text
assert "/api/meshcore/channel-heads" in text
assert ".mesh-composer-controls{display:grid;" in text
assert ".mesh-compose{display:contents}" in text
assert ".mesh-send-menu{grid-column:4;" in text
assert "replyable?'<button" not in text
with tempfile.TemporaryDirectory() as td:
 store=MeshMessageStore(Path(td)); now=datetime.now(timezone.utc)
 def m(mid,cid,out,sec): return MeshMessage(message_id=mid,source="t",type="channel",sender="x",text="x",timestamp=now+timedelta(seconds=sec),received_at=now+timedelta(seconds=sec),channel_id=cid,channel_name="#x",snr=None,rssi=None,protocol_data={"outgoing":out},target_device_ids=())
 assert store.append(m("in1","1",False,1)); assert store.append(m("out2","1",True,2)); assert store.append(m("in3","2",False,3))
 h=store.latest_incoming_channel_heads(); assert h["1"]["id"]=="in1",h; assert h["2"]["id"]=="in3",h
print("rc70 MeshCore chat layout/unread contract: OK")
