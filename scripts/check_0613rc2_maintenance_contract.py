#!/usr/bin/env python3
"""Regression contract for remote maintenance controls on sleeping nodes."""
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
view = (root / "curnt/web_setup_view_impl.py").read_text(encoding="utf-8")
aux = (root / "curnt/web_setup_aux_views.py").read_text(encoding="utf-8")
post = (root / "curnt/web_post_cluster.py").read_text(encoding="utf-8")
server = (root / "curnt/gen2/node_server.py").read_text(encoding="utf-8")

# A maintenance toggle belongs to the selected ESP's System page, not the
# CURNT membership / standby administration page.
assert '<form method="post" action="/multi/retry" class="multi-admin-form">' in view
assert 'maintenance_action = ""' not in view
assert 'action="/device/maintenance"' in aux
assert 'name="maintenance_action"' in aux
assert 'name="csrf_token"' in aux
assert 'name="current_device_id"' in aux
assert '<section id="esp-maintenance">' in aux
assert 'maintenance_on = maintenance_requested or maintenance_active' in aux
assert 'maintenance_status = "Aktivieren ausstehend"' in aux
assert 'maintenance_status = "Beenden ausstehend"' in aux
assert 'maintenance_status = "Aktiv"' in aux
assert 'if self.path in {"/device/maintenance", "/multi/maintenance"}:' in post
assert 'set_maintenance(store.private_dir, device_id, requested)' in post
assert 'page="diagnostics", device=device_id' in post
assert '"power_control": {' in server
assert '.response(self.store.private_dir, member.device_id)' in server

from curnt.gen2.power_control import set_maintenance, load, response
with TemporaryDirectory() as td:
    private = Path(td)
    set_maintenance(private, "romeo", True)
    assert load(private)["romeo"]["maintenance_requested"] is True
    assert response(private, "romeo")["maintenance_requested"] is True
    set_maintenance(private, "romeo", False)
    assert response(private, "romeo")["maintenance_requested"] is False

print("✓ rc102 maintenance location: System form, state feedback, capability guard and HELLO delivery")
