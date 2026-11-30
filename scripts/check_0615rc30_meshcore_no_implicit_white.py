#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
events=(root/'curnt/app_events.py').read_text()
runtime=(root/'curnt/app_runtime.py').read_text()
assert 'lighting_feedback: bool = True' in events
assert 'elif not lighting_feedback:' in events
assert 'self.backlight.notification_pulse(' in events
assert 'module_id="meshcoretastic", lighting_feedback=False' in runtime
# Explicit MeshCore lighting remains opt-in/fail-closed.
lighting=(root/'curnt/modules/meshcoretastic/lighting.py').read_text()
assert 'rule.get("enabled") is True' in lighting
print('rc30 MeshCore no implicit white notification light: OK')
