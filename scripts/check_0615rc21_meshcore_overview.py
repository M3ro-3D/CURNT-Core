from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from curnt.configuration.migration import migrate_config
from curnt.module_outputs import builtin_output_capabilities, configured_outputs
from curnt.modules.meshcoretastic.models import MeshMessage
from curnt.modules.meshcoretastic.module import MeshCoreTasticModule
from curnt.modules.meshcoretastic.store import MeshMessageStore

module = MeshCoreTasticModule()
caps = builtin_output_capabilities(module)
assert caps["overview"] is True, caps

legacy = {"modules": {"meshcoretastic": {"enabled": True, "outputs": ["notification"], "overview_message_seconds": 300}}}
migrated = migrate_config(legacy)
mesh = migrated["modules"]["meshcoretastic"]
assert mesh["outputs"] == ["overview"], mesh
assert configured_outputs(mesh, caps) == ("overview",)

with TemporaryDirectory() as tmp:
    now = datetime.now(timezone.utc)
    store = MeshMessageStore(Path(tmp))
    for i in range(7):
        store.append(MeshMessage(
            message_id=f"m{i}", source="meshcore-ble", type="channel", sender=f"S{i}",
            text=f"S{i}: Nachricht {i}", timestamp=now-timedelta(seconds=i),
            received_at=now-timedelta(seconds=i), channel_id="0", channel_name="Public",
        ))
    data = {"_private_dir": tmp, "modules": {"meshcoretastic": {"enabled": True, "outputs": ["overview"], "receive_channels": True, "channel_ids": ["0"], "overview_message_seconds": 300}}}
    lines = module.overview_lines(data, now)
    assert len(lines) == 5, lines
    assert all("\n" not in line for line in lines)
    assert lines[0] == "#Public · Nachricht 0", lines
    assert module._recent(data, now)

for path in ("curnt/screens/day.py", "curnt/screens/morning.py", "curnt/screens/evening.py"):
    text = Path(path).read_text(encoding="utf-8")
    assert 'module_id == "meshcoretastic"' in text, path
    assert "max_lines=1" in text, path

renderer = Path("curnt/content_renderer.py").read_text(encoding="utf-8")
assert '"meshcoretastic")' in renderer
assert "meshcore_overview_lines" in renderer
view = Path("curnt/web_setup_view_impl.py").read_text(encoding="utf-8")
assert '"spotify", "meshcoretastic")' in view
print("0.6.15rc21 MeshCore Overview contract: OK")

from curnt.modules.manager import DEFAULT_MODULE_ORDER
assert "meshcoretastic" in DEFAULT_MODULE_ORDER
