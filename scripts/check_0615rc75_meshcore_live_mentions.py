from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
view = (ROOT / "curnt" / "web_setup_view_impl.py").read_text()
backend = (ROOT / "curnt" / "modules" / "meshcoretastic" / "backend.py").read_text()

# Server render and live render must share the same own-mention semantics.
assert 'class="mesh-own-mention"' in view
assert "const messageHtml=value=>" in view
assert "<p>'+messageHtml(txt)+'</p>" in view
assert "<p>'+esc(txt)+'</p>" not in view

# rc74 SELF_INFO is not dead code: DEVICE_INFO did not provide the advertised
# companion name. Keep the single authority path that supplies device.name to
# both initial and live mention renderers.
assert "async def _read_self_info" in backend
assert backend.count("self_info = await _read_self_info(client)") >= 2
assert 'k in {"name", "public_key"}' in backend

print("rc75 MeshCore live mention contract: OK")
