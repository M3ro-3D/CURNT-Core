from curnt.web_global_preserve import preserve_unknown_global_sections
import tomllib
old='[local]\ntimezone = "Europe/Berlin"\n\n[future_extension]\nvalue = 7\n\n[future_extension.nested]\nflag = true\n'
new='[local]\ntimezone = "UTC"\n\n[display]\nenabled = true\n'
merged=preserve_unknown_global_sections(old,new)
data=tomllib.loads(merged)
assert data['local']['timezone']=='UTC'
assert data['future_extension']=={'value':7,'nested':{'flag':True}}
assert 'display' not in data
assert merged.count('[future_extension]')==1
assert preserve_unknown_global_sections('',new) == '[local]\ntimezone = "UTC"\n'
print('rc8 unknown-global preservation: PASS')
