from pathlib import Path
s=Path("curnt/web_setup_view_impl.py").read_text()
assert ".mesh-send-menu{grid-column:4;position:relative;display:block;width:48px;height:48px;margin:0;padding:0;border:0;box-sizing:border-box;overflow:visible}" in s
assert ".mesh-send-menu>summary{list-style:none;cursor:pointer;border:1px solid var(--line);width:48px;height:48px" in s
assert ".mesh-compose{display:contents}" in s
print("rc73 MeshCore menu border contract: OK")
