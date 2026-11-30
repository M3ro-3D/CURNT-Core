from __future__ import annotations
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
from curnt.modules.meshcoretastic.module import MeshCoreTasticModule

now=datetime.now(timezone.utc)
with tempfile.TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    for i in range(6):
        msg=MeshMessage(message_id=f'm{i}', source='meshcore-ble', type='direct' if i==0 else 'channel', sender='Alice', text=('Nachricht '+str(i)+' ')*8, timestamp=now-timedelta(minutes=20), channel_id='0', channel_name='Public', received_at=now-timedelta(seconds=i))
        assert store.append(msg)
    mod=MeshCoreTasticModule()
    compact={'_private_dir':td,'modules':{'meshcoretastic':{'receive_direct':True,'receive_channels':True,'overview_message_seconds':300,'overview_message_layout':'compact'}}}
    detailed={'_private_dir':td,'modules':{'meshcoretastic':{'receive_direct':True,'receive_channels':True,'overview_message_seconds':300,'overview_message_layout':'detailed'}}}
    ce=mod.overview_entries(compact,now); de=mod.overview_entries(detailed,now)
    assert len(ce)==5 and all(x['layout']=='compact' for x in ce)
    assert len(de)==3 and all(x['layout']=='detailed' and len(x['time'])==5 for x in de)

# Contract/source checks for focused foreground and UI persistence.
root=Path(__file__).resolve().parents[1]
app=(root/'curnt/app_runtime.py').read_text()
assert 'meshcore-curnt:' in app
web=(root/'curnt/web_setup.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'overview_message_layout' in web and 'meshcore_overview_message_layout' in view
renderer=(root/'curnt/content_renderer.py').read_text()
assert 'render_meshcore_message' in renderer
print('0.6.15rc23 MeshCore layout contract: OK')
