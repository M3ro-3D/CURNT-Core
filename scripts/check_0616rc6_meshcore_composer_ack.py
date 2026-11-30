from pathlib import Path
s=(Path(__file__).resolve().parents[1]/'curnt/web_setup_view_impl.py').read_text()
pos_payload=s.index("const payload=new URLSearchParams(new FormData(form))")
pos_clear=s.index("input.value='';updateMeshByteCount(input)",pos_payload)
pos_fetch=s.index("fetch(form.action",pos_payload)
assert pos_clear < pos_fetch
assert "input.value=submitted" in s
assert "headers:{'X-CURNT-MeshCore':'1'}" in s
print('OK: rc6 MeshCore composer immediate acknowledgement contract')
