from pathlib import Path
from datetime import datetime, timezone, timedelta
from dataclasses import replace
import tempfile
from curnt.modules.meshcoretastic.module import MeshCoreTasticModule
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as td:
    p=Path(td); now=datetime.now(timezone.utc); store=MeshMessageStore(p)
    # Sender time may be old; receipt time is the only correct "new" clock.
    old_sender=now-timedelta(hours=2)
    for i in range(7):
        msg=MeshMessage(f'id{i}','meshcore-ble','direct',f'S{i}',f'Text {i}',old_sender-timedelta(seconds=i))
        store.append(replace(msg, received_at=now-timedelta(seconds=i*5)))
    # Legacy/pre-upgrade inbox entry must never become new after restart/update.
    store.append(MeshMessage('legacy','meshcore-ble','direct','OLD','legacy',now))
    data={'_private_dir':td,'modules':{'meshcoretastic':{'receive_direct':True,'overview_message_seconds':300}}}
    recent=MeshCoreTasticModule()._recent(data,now)
    assert len(recent)==5 and recent[0].sender=='S0' and recent[-1].sender=='S4'
    assert all(x.sender!='OLD' for x in recent)
    n=MeshCoreTasticModule().notification({}, {}, now, data=data)
    assert n and len(n.lines)==5 and all('\n' not in x for x in n.lines)

runtime=(root/'curnt/app_runtime.py').read_text()
# rc22 supersedes rc20's eager Overview refresh: message receipt updates state only.
assert 'self.render(event_reason="meshcore_new_message")' not in runtime
assert 'request_remote(target.device_id, reason="meshcore_new_message"' not in runtime
assert 'MeshCore neue passende Nachricht' in runtime
models=(root/'curnt/modules/meshcoretastic/models.py').read_text()
assert 'received_at: datetime | None = None' in models
print('0.6.15rc20 MeshCore delivery contract: OK')
