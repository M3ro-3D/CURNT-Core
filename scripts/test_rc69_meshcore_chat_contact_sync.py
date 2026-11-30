from pathlib import Path
import asyncio, json, sys, tempfile, types

from curnt.modules.meshcoretastic.backend import _read_contacts
from curnt.modules.meshcoretastic.contacts import contact_cache, resolve_contact
from curnt.modules.meshcoretastic.runtime import MeshCoreRuntime

class EventType:
    ERROR='error'
class Event:
    type='contacts'
    payload={'d68e6f670003'+'0'*52:{'public_key':'d68e6f670003'+'0'*52,'adv_name':'Test Name'}}
class Commands:
    def __init__(self): self.timeout=None
    async def get_contacts(self, lastmod=0, timeout=5):
        self.timeout=timeout
        return Event()
class Client:
    def __init__(self): self.commands=Commands()

sys.modules['meshcore']=types.SimpleNamespace(EventType=EventType)
client=Client()
raw=asyncio.run(_read_contacts(client))
assert client.commands.timeout == 90.0, client.commands.timeout
cache=contact_cache(raw)
assert cache == [{'public_key':'d68e6f670003'+'0'*52,'name':'Test Name'}]
assert resolve_contact(cache,'d68e6f670003')['name']=='Test Name'

with tempfile.TemporaryDirectory() as td:
    runtime=MeshCoreRuntime(Path(td), {'modules':{'meshcoretastic':{}}})
    runtime._write(contacts=cache)
    state=json.loads((Path(td)/'meshcoretastic_state.json').read_text())
    assert state['contacts'][0]['name']=='Test Name'

view=Path('curnt/web_setup_view_impl.py').read_text()
assert 'mesh-compose-row' not in view
assert 'class="mesh-composer-controls"' in view
assert 'data-mesh-reply-state hidden' in view
assert 'data-mesh-reply-apply>Antworten</button>' in view
assert "input.value='@['+sender+'] '" in view
assert "txt.startsWith(sender+':')" in view
assert '.mesh-emoji-panel{position:absolute;right:0;bottom:calc(100% + 8px);z-index:200' in view
assert '.mesh-compose{display:contents}' in view
assert 'grid-template-columns:minmax(0,1fr) 48px max-content 48px' in view
print('rc69 MeshCore chat/contact sync contract: OK')
