from pathlib import Path
import tempfile
from datetime import datetime, timezone
import json

from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.web_setup import _browser_display_preview

root = Path(__file__).resolve().parents[1]
app = (root/'curnt/app_runtime.py').read_text()
assert 'self.render(event_reason="meshcore_new_message")' not in app
assert 'request_remote(target.device_id, reason="meshcore_new_message"' not in app
assert 'display refresh policy' in app

web = (root/'curnt/web_setup.py').read_text()
assert 'preview_data.setdefault("_private_dir", str(CONFIG_PATH.parent))' in web

# Contract-level proof that the shared browser renderer can see module-owned
# MeshCore state when the private runtime context is present.
with tempfile.TemporaryDirectory() as td:
    td=Path(td)
    now=datetime.now(timezone.utc)
    msg=MeshMessage(message_id='rc22', source='meshcore-ble', type='channel', sender='Tester', text='Preview sichtbar', timestamp=now, channel_id='0', channel_name='Public', snr=None, rssi=None, protocol_data={}, target_device_ids=(), received_at=now)
    MeshMessageStore(td).append(msg)
    from curnt.modules.meshcoretastic.module import MeshCoreTasticModule
    data={'_private_dir':str(td),'modules':{'meshcoretastic':{'enabled':True,'receive_channels':True,'channel_ids':['0'],'overview_message_seconds':300}}}
    lines=MeshCoreTasticModule().overview_lines(data, now)
    assert lines and 'Preview sichtbar' in lines[0]
print('0.6.15rc22 MeshCore preview/refresh contract: OK')
