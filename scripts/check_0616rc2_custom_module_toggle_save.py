#!/usr/bin/env python3
"""Regression: custom-module toggle persists independently of dirty save_scope."""
from pathlib import Path
src = Path('curnt/web_post_system.py').read_text(encoding='utf-8')
assert 'custom_module_present_{module_id}' in src
assert 'existing["enabled"] = checked(_first(form, f"custom_module_enabled_{module_id}"))' in src
assert 'replace_module_config(display_cfg, module_id, existing)' in src

from curnt.module_defaults import compact_display_overrides
class Field:
    def __init__(self,key): self.key=key
class Manifest:
    id='f1_next_race'; config_fields=(Field('next_race_entity'),)
cfg={'custom_modules':{'f1_next_race':{'enabled':True,'next_race_entity':'sensor.f1_next_race'}}}
defaults={'custom_modules':{'f1_next_race':{'next_race_entity':'sensor.f1_next_race'}}}
out=compact_display_overrides(cfg, defaults, (Manifest(),))
assert out['custom_modules']['f1_next_race']['enabled'] is True
assert 'next_race_entity' not in out['custom_modules']['f1_next_race']
print('rc2/rc4 custom-module toggle persistence: OK')
