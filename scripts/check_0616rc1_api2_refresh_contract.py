#!/usr/bin/env python3
from __future__ import annotations
import tempfile
from pathlib import Path
from curnt.module_sdk.validator import validate_module_directory

def main()->int:
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        (p/'module.toml').write_text('''[module]\nid="refresh_demo"\nname="Refresh Demo"\ndescription="Refresh parser regression"\nversion="1.0.0"\napi_version=2\nstage="declarative"\n\n[[config.fields]]\nkey="foo_entity"\nlabel="Foo"\ntype="entity"\n\n[[config.fields]]\nkey="bar_entity"\nlabel="Bar"\ntype="entity"\n\n[presentation]\nvisibility=["morning","day","evening"]\nauto_foreground=false
default_conditions=[{field="foo_entity",attribute="active",operator="eq",value=true}]
default_condition_logic="and"\n\n[refresh]\non_event=["foo_entity","bar_entity"]\nevery_minutes=3\n\n[[layouts.overview.elements]]\ntype="text"\nsource="entity.foo_entity.state"\n''',encoding='utf-8')
        r=validate_module_directory(p)
        assert r.valid, [(i.path,i.message) for i in r.issues]
        assert r.manifest is not None
        assert r.manifest.refresh_on_event == ("foo_entity","bar_entity")
        assert r.manifest.refresh_every_minutes == 3
        assert r.manifest.default_conditions == (("foo_entity","active","eq",True),)
    print("0.6.16rc1 API-2 refresh contract: OK")
    return 0
if __name__=='__main__': raise SystemExit(main())
