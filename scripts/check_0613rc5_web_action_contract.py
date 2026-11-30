#!/usr/bin/env python3
from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]
router=(root/'curnt/web_post.py').read_text(encoding='utf-8')
view=(root/'curnt/web_setup_aux_views.py').read_text(encoding='utf-8')
system=(root/'curnt/web_post_system.py').read_text(encoding='utf-8')
required={'/system/update-token','/system/update-check','/system/update-install'}
for path in required:
    assert f'"{path}"' in router, f'{path} missing from central POST router'
    assert f'action="{path}"' in view, f'{path} missing from updater UI form'
    assert f'self.path == "{path}"' in system, f'{path} missing from system handler'
# Token route must be master-only just like check/install: a satellite must never store updater credentials.
master_only=re.search(r'SATELLITE_MASTER_ONLY_PATHS\s*=\s*\{(.*?)\n\}',router,re.S)
assert master_only and '"/system/update-token"' in master_only.group(1)
print('0.6.13 web action contract: ok')
