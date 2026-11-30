#!/usr/bin/env python3
from datetime import datetime, timezone
from types import SimpleNamespace
from curnt.modules.meshcoretastic.lighting import lighting_enabled, rule_for_message
msg=SimpleNamespace(type='channel', channel_id='0', message_id='same', received_at=datetime.now(timezone.utc), timestamp=datetime.now(timezone.utc))
for cfg in ({}, {'lighting_rules':[]}, {'lighting_rules':[{'source':'channel:0','enabled':False,'color':'red'}]}, {'lighting_rules':[{'source':'channel:0','color':'red'}]}):
    assert not lighting_enabled(cfg)
    assert rule_for_message(cfg,msg) is None
cfg={'lighting_rules':[{'source':'channel:0','enabled':True,'color':'red'}]}
assert lighting_enabled(cfg) and rule_for_message(cfg,msg)
# Saving must not persist disabled rules as latent lighting configuration.
web=open('curnt/web_setup.py',encoding='utf-8').read()
assert 'if enabled:' in web and 'enabled = true' in web
# Active runtime state must be revalidated against current config, so disabling
# the last rule cancels an already armed MeshCore effect immediately.
runtime=open('curnt/app_runtime.py',encoding='utf-8').read()
assert 'def _active_meshcore_lighting(self, device_id: str, config=None)' in runtime
assert 'if not lighting_enabled(cfg):' in runtime
print('rc29 MeshCore lighting fail-closed contract: OK')
