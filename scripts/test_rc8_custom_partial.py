from types import SimpleNamespace
from curnt.web_custom_module_config import build_custom_module_config
m=SimpleNamespace(id='example',live_capable=True,auto_foreground_default=False,refresh_every_minutes=None,config_fields=[])
old={'enabled':True,'live_enabled':True,'refresh_triggers':['sensor.a'],'visibility':['day'],'conditions':[{'entity_id':'sensor.x'}],'condition_logic':'or','auto_foreground':True,'unknown_future':{'a':1}}
result=build_custom_module_config(m,{},old,module_enabled=True,setting_prefix='custom_example_',partial=True)
assert result==old, (result,old)
result=build_custom_module_config(m,{'custom_example_live_enabled_present':['1']},old,module_enabled=True,setting_prefix='custom_example_',partial=True)
assert result['live_enabled'] is False and result['conditions']==old['conditions']
result=build_custom_module_config(m,{'custom_example_conditions_present':['1']},old,module_enabled=True,setting_prefix='custom_example_',partial=True)
assert result['conditions']==[] and result['condition_logic']=='and' and result['visibility']==['day']
result=build_custom_module_config(m,{'custom_example_refresh_triggers_present':['1']},old,module_enabled=True,setting_prefix='custom_example_',partial=True)
assert result['refresh_triggers']==[] and result['live_enabled'] is True
result=build_custom_module_config(m,{'custom_example_visibility_present':['1']},old,module_enabled=True,setting_prefix='custom_example_',partial=True)
assert result['visibility']==[] and result['unknown_future']=={'a':1}
print('rc8 partial module form: 5 scenarios PASS')
