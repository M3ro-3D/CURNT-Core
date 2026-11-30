#!/usr/bin/env python3
from pathlib import Path
root = Path(__file__).resolve().parents[1]
node = (root/'curnt/gen2/node_server.py').read_text(encoding='utf-8')
runtime = (root/'curnt/app_runtime.py').read_text(encoding='utf-8')
view = (root/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
diag = (root/'curnt/web_setup_aux_views.py').read_text(encoding='utf-8')
renderer = (root/'curnt/content_renderer.py').read_text(encoding='utf-8')
assert 'if actionable or update_required:' in node
assert '"update_only": bool(update_required and not actionable)' in node
assert 'wake_sync_required = bool(actionable and battery_pull_mode)' in node
assert 'update_only = bool(event.get("update_only", False))' in runtime
assert 'event_id not in rendered_hellos and not update_only' in runtime
assert 'client.satellite_update(member, artifact_bytes, version=VERSION, source="local")' in runtime
assert 'if platform == "esp32":' in runtime and 'client.esp32_streaming_update' in runtime
assert 'selected_platform == "esp32"' in diag
assert 'ESP / Power-Diagnose' in diag
assert 'AKKUGERÄTE' not in view
assert 'battery_system_rows' in view and '<span>Akku ' in view
assert 'badge_w, badge_h = 84, 30' in renderer
assert 'font = canvas.fonts.semibold(15 * scale)' in renderer
print('rc31 platform/update/UI contract: OK')
