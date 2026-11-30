from pathlib import Path
from datetime import datetime, timezone, timedelta
import tempfile, json
from curnt.modules.meshcoretastic.module import MeshCoreTasticModule, SYNTHETIC_STATE_ID
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore
root=Path(__file__).resolve().parents[1]
assert 'canvas.rule()' in (root/'curnt/screens/day.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'Channels vom Companion laden' in view and 'meshcore_overview_message_seconds' in view
assert 'Vorzeitig bestätigen' in view
assert 'curnt.meshcoretastic_new_message' in view
assert 'conditional_display=True' in (root/'curnt/modules/meshcoretastic/module.py').read_text()
with tempfile.TemporaryDirectory() as td:
    p=Path(td); now=datetime.now(timezone.utc); store=MeshMessageStore(p)
    for i in range(7):
        store.append(MeshMessage(f'id{i}','meshcore-ble','direct',f'S{i}',f'Text {i}',now-timedelta(seconds=i*5), received_at=now-timedelta(seconds=i*5)))
    data={'_private_dir':td,'modules':{'meshcoretastic':{'receive_direct':True,'overview_message_seconds':300}}}
    n=MeshCoreTasticModule().notification({}, {}, now, data=data)
    assert n and len(n.lines)==5 and n.lines[0].startswith('S0') and n.lines[-1].startswith('S4')
    cond=MeshCoreTasticModule().intrinsic_conditions(data)[0]
    assert cond['entity_id']==SYNTHETIC_STATE_ID
print('0.6.15rc19 MeshCore UX contract: OK')
