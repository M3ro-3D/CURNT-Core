from pathlib import Path

backend = Path('curnt/modules/meshcoretastic/backend.py').read_text()
web = Path('curnt/web_post_system.py').read_text()
runtime = Path('curnt/modules/meshcoretastic/runtime.py').read_text()

# Manual discovery must never silently skip an unreadable slot.
manual = backend[backend.index('    async def _discover_channels'):backend.index('    async def _fetch')]
assert 'except asyncio.TimeoutError as exc:' in manual
assert 'Snapshot unvollständig' in manual
assert 'channels_ok": True' in manual
assert 'if refresh_metadata:' not in manual, 'manual discovery must not reference fetch-only refresh_metadata'

# Periodic refresh has the same all-or-nothing metadata contract.
fetch = backend[backend.index('    async def _fetch'):]
assert 'candidate_channels = []' in fetch
assert 'device_payload = candidate_device' in fetch
assert 'channels = candidate_channels' in fetch
assert 'metadata_complete = True' in fetch
assert '"metadata_refreshed": bool(refresh_metadata and metadata_complete)' in fetch
# The old destructive best-effort behavior must be gone from both paths.
assert 'except asyncio.TimeoutError:\n                        continue' not in backend

# Web persistence requires an explicitly complete channel snapshot and keeps
# contacts when their independent refresh failed.
assert 'if not bool(result.get("channels_ok", False)):' in web
assert 'if bool(result.get("contacts_ok", False)):' in web
assert 'mesh_state["contacts"] = list(result.get("contacts", []))' in web

# Runtime still persists the backend result only after fetch returned; fetch now
# guarantees last-known-good metadata on failure.
assert "'channels':result.get('channels',[])" in runtime
print('0.6.16rc5 MeshCore snapshot safety contract: OK')
