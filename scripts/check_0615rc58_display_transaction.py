#!/usr/bin/env python3
from pathlib import Path
from curnt.web_save import parse_scopes, merge_scopes

assert parse_scopes('module:meshcoretastic,module:weather,display') == ['module:meshcoretastic','module:weather','display']
base={'modules':{'meshcoretastic':{'enabled':True,'channel_ids':['0','1']},'weather':{'enabled':True}},'display':{'night_start':'23:00'},'custom_modules':{'x':{'enabled':True}}}
generated={'modules':{'meshcoretastic':{'enabled':True,'channel_ids':['1']},'weather':{'enabled':False}},'display':{'night_start':'22:30'}}
# Direct Display edit + multiple drawers is one global staged save; generated
# values win, separately-owned custom_modules survive when absent from form.
out=merge_scopes(base,generated,parse_scopes('module:meshcoretastic,module:weather,display'))
assert out['modules']['meshcoretastic']['channel_ids']==['1']
assert out['modules']['weather']['enabled'] is False
assert out['display']['night_start']=='22:30'
assert out['custom_modules']['x']['enabled'] is True
loading=Path('curnt/web_loading.py').read_text(encoding='utf-8')
assert 'const dirtyScopes=new Set()' in loading
assert "dirtyScopes.add(moduleId?'module:'+moduleId:" in loading
print('rc58 multi-module + direct Display transaction: OK')
