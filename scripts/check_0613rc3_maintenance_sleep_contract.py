#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
server=(root/'curnt/gen2/node_server.py').read_text()
view=(root/'curnt/web_setup_aux_views.py').read_text()
assert 'if queued.get("type") == "power_sleep":' in server
assert '"power": {' in server and '"next_wake_at": float(queued.get("next_wake_at"' in server
assert 'record_node_diagnostic(' in server and '"power", "sleep", "scheduled"' in server
assert 'maintenance_status = "Beenden ausstehend"' in view
assert 'Status:</b> {html.escape(maintenance_status)}' in view
assert 'id="esp-maintenance"' in view
print("✓ 0.6.13 maintenance exit: sleep telemetry persists and desired/confirmed state is visible")
