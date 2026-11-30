#!/usr/bin/env python3
from pathlib import Path
import tempfile

from curnt.esp_firmware_catalog import versions_match
from curnt.esp_ota_state import delivered_for_target, record_delivered

root = Path(__file__).resolve().parents[1]
node = (root / 'curnt/gen2/node_server.py').read_text()
app = (root / 'curnt/app_runtime.py').read_text()
ui = (root / 'curnt/web_setup_aux_views.py').read_text()

assert 'actionable = boot_changed or was_unreachable or protocol_mismatch or need_caps or need_meta or valid_resync or boundary_wake or bool(input_action)' in node
assert 'protocol_mismatch or update_required or need_caps' not in node
assert 'delivered_for_target' in node and 'delivered_for_target' in app
assert 'record_delivered' in app
assert 'pull.get("last_successful_frame_id") or pull.get("last_current_frame_id")' in ui
assert '("Sleep-Grund", ndv(selected_member.sleep_reason))' in ui
assert '("Nächster Wake", nd_time(selected_member.next_wake_at))' in ui
assert versions_match('0.6.13rc3-esp43-esp32', 'curnt-0.6.13rc3-esp43-esp32')
assert versions_match('0.6.13rc3-esp43-esp32', '0.6.13rc3-esp43-esp32')
assert not versions_match('0.6.13rc3-esp43-esp32', 'foo')
with tempfile.TemporaryDirectory() as td:
    private = Path(td)
    target = {'version':'foo', 'sha256':'abc123', 'uploaded_at':123}
    assert not delivered_for_target(private, 'romeo', target)
    record_delivered(private, 'romeo', target, reported_version='bar', boot_id='boot1')
    assert delivered_for_target(private, 'romeo', target)
    newer = dict(target); newer['uploaded_at'] = 124
    assert not delivered_for_target(private, 'romeo', newer)
print('rc18 battery lifecycle contract: ok')
