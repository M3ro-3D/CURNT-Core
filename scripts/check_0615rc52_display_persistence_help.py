#!/usr/bin/env python3
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from curnt.web_setup import create_configuration
from curnt.gen2.config_partition import display_config_from_effective
from curnt.gen2.state import Generation2Store

old={
 'home_assistant':{'url':'http://ha','token':'x'},
 'local':{'timezone':'Europe/Berlin','language':'de'},
 'modules':{'meshcoretastic':{'enabled':True,'channel_ids':['0'],'lighting_rules':[]}},
}
form={
 'module_meshcoretastic':['on'],
 'meshcore_companion_id':['companion-test'], 'meshcore_poll_seconds':['60'],
 'meshcore_receive_direct':['on'],'meshcore_receive_channels':['on'],'meshcore_channel_id':['0'],
 'meshcore_light_enabled__channel_0':['on'],'meshcore_light_effect__channel_0':['peak'],
 'meshcore_light_color__channel_0':['purple'],'meshcore_light_priority__channel_0':['9'],
 'meshcore_light_overview_seconds__channel_0':['777'],'meshcore_light_curnt_seconds__channel_0':['888'],
}
generated=tomllib.loads(create_configuration(form,old,save_scope='display',validate_display_hardware=False))
rule=generated['modules']['meshcoretastic']['lighting_rules'][0]
assert rule=={'source':'channel:0','enabled':True,'effect':'peak','color':'purple','priority':9}, rule
cfg=display_config_from_effective(generated)
with TemporaryDirectory() as td:
    store=Generation2Store(Path(td))
    store.save_display('jarvis-test',cfg)
    loaded=store.require_display_config('jarvis-test')
    assert loaded['modules']['meshcoretastic']['lighting_rules'][0]==rule

client=(ROOT/'curnt/web_setup_client.py').read_text(encoding='utf-8')
view=(ROOT/'curnt/web_setup_view_impl.py').read_text(encoding='utf-8')
help_src=(ROOT/'curnt/web_help.py').read_text(encoding='utf-8')
context=(ROOT/'curnt/web_context.py').read_text(encoding='utf-8')
assert "addEventListener('formdata'" not in client
assert 'Keep native' in client and 'single serialization path' in client
assert 'Overview-Leuchtdauer (s)' in view and 'CURNT-Mode-Leuchtdauer (s)' in view
assert '.is-peak [data-meshcore-light-duration]{display:none!important}' in view
assert 'meshcore-lighting' in help_src and 'Peak' in help_src and 'Priorität' in help_src
assert 'if previous != display_config or before_defaults != learned:' in context and 'restart_required' in context
print('rc52 display persistence/help contract: OK')
