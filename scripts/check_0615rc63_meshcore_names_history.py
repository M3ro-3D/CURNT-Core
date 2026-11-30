#!/usr/bin/env python3
from pathlib import Path
import tempfile
from datetime import datetime, timezone
from curnt.modules.meshcoretastic.contacts import contact_cache, resolve_contact
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.store import MeshMessageStore

contacts=contact_cache({"D68E6F670003AABB": {"public_key":"D68E6F670003AABB", "adv_name":"Alice"}})
assert contacts == [{"public_key":"d68e6f670003aabb","name":"Alice"}]
assert resolve_contact(contacts,"d68e6f670003")["name"] == "Alice"

with tempfile.TemporaryDirectory() as td:
    store=MeshMessageStore(Path(td))
    now=datetime.now(timezone.utc)
    store.append(MeshMessage("dm1","meshcore-ble","direct","d68e6f670003","Hi",now,protocol_data={"pubkey_prefix":"d68e6f670003"},received_at=now))
    store.append(MeshMessage("ch1","meshcore-ble","channel","Bob","Hi",now,channel_id="0",channel_name="#Public",protocol_data={},received_at=now))
    store.set_conversation_send_settings("direct","d68e6f670003",inherit=False,scope="de-nw",path_hash_size=2)
    assert len(store.page("direct","d68e6f670003")) == 1
    assert store.delete_conversation("direct","d68e6f670003") == 1
    assert store.page("direct","d68e6f670003") == []
    # Settings are not history and survive deletion.
    assert store.conversation_send_settings("direct","d68e6f670003")["scope"] == "de-nw"
    assert store.delete_conversation("channel","0") == 1
    assert store.page("channel","0") == []

view=Path("curnt/web_setup_view_impl.py").read_text(encoding="utf-8")
post=Path("curnt/web_post_system.py").read_text(encoding="utf-8")
assert "Chatverlauf löschen" in view
assert "/meshcore/chat/delete" in post
assert "Contacts live in the + picker" in view
print("rc63 MeshCore contact-name/history contract: OK")
