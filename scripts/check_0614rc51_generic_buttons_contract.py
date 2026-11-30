from pathlib import Path
import tomllib
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
setup=(root/'curnt/web_setup.py').read_text()
runtime=(root/'curnt/app_runtime.py').read_text()
for token in ('<h2>Tasten</h2>','input_button_id','Kurzer Druck','Doppeldruck','generic_buttons_html'):
    assert token in view, token
for token in ('[input.actions.{quote(button_id)}]','input_{safe_field}_single_tap','old_actions'):
    assert token in setup, token
for token in ('module_cfg = dict(dict(cfg.get("modules", {})).get(action, {}))','reason="input"'):
    assert token in runtime, token
sample='''[input]\nenabled=false\ntouch_sensors=[]\n[input.actions."key0"]\nsingle_tap="weather"\ndouble_tap="show_wifi_qr"\nhold="none"\n'''
d=tomllib.loads(sample)
assert d['input']['actions']['key0']['single_tap']=='weather'
print('rc51 generic buttons contract: OK')
