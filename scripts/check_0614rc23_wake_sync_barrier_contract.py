#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=(root/'curnt/gen2/node_server.py').read_text()
ver=(root/'curnt/version.py').read_text()
assert 'VERSION = "0.6.14"' in ver
# Generalized wake barrier must be tied to actionable battery/deep-sleep HELLOs.
assert 'wake_sync_required = bool(actionable and battery_pull_mode)' in src
assert '"desired_state": "render_pending" if wake_sync_required else "current"' in src
assert '"render_pending": bool(wake_sync_required)' in src
assert '"boot_id": str(payload.get("boot_id", ""))' in src
assert 'if barrier_at > 0.0 and desired_at < barrier_at:' in src
assert '"render_pending": True' in src
assert 'if barrier_at > 0.0 and desired_at >= barrier_at:' in src
# The old boundary-only HELLO gate must be gone.
assert '"render_pending": bool(boundary_wake)' not in src

# Executable model of the race that regressed on rc22.
def pull(barrier_at, desired_at, current, desired):
    if barrier_at and desired_at < barrier_at:
        return {'ready': False, 'render_pending': True, 'frame': None}
    return {'ready': True, 'render_pending': False, 'frame': None if current == desired else desired}

# Old desired must never escape after a new wake.
r=pull(200.0, 199.0, 'X', 'OLD')
assert r == {'ready': False, 'render_pending': True, 'frame': None}
# Once this wake's render commits, latest desired is released.
r=pull(200.0, 200.1, 'X', 'LATEST')
assert r['ready'] and r['frame']=='LATEST'
# Multiple renders during the barrier remain latest-wins: only final cache matters.
r=pull(200.0, 201.0, 'X', 'PRINTER_FINISHED')
assert r['frame']=='PRINTER_FINISHED'
# Pixel-identical fresh render still releases the barrier without refresh.
r=pull(200.0, 201.0, 'SAME', 'SAME')
assert r['ready'] and r['frame'] is None
print('rc23 wake sync barrier contract: ok')
