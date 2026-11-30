#!/usr/bin/env python3
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
s = (ROOT / 'curnt/app_runtime.py').read_text(encoding='utf-8')
required = [
    'hello-update:{device_id}:{str(event.get(\'boot_id\',\'\')).strip()}:{update_target}',
    'target_for(self._gen2_store.private_dir, panel)',
    'remaining.append(raw)',
    'if event_id not in rendered_hellos:',
]
for token in required:
    assert token in s, token
assert 'hello-update:{device_id}:{str(event.get(\'master_version\',\'\')).strip()}:{int(event.get(\'timestamp\',0) or 0)}' not in s
print('rc16 hello idempotency contract: OK')
