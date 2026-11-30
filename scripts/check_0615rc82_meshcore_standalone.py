from pathlib import Path
from curnt.features import home_assistant_enabled, installation_profile
from curnt.configuration.validation import validate_config

assert home_assistant_enabled({}) is True
assert installation_profile({}) == 'home_assistant'
assert home_assistant_enabled({'features': {'home_assistant': False}}) is False
issues=validate_config({'features':{'home_assistant':False},'local':{'timezone':'Europe/Berlin'},'display':{'panel':'waveshare_7in5_v2','adapter':'waveshare_universal_raw_panel_hat','orientation':'portrait','refresh_interval_seconds':600},'display_design':{'mode':'curnt'},'modules':{},'backlight':{'type':'none'},'input':{'touch_sensors':[]}},require_credentials=True)
assert not any(x.path.startswith('home_assistant.') and x.level=='error' for x in issues)
src=Path('curnt/content_renderer.py').read_text()
assert 'render_meshcore_channel_history' in src and '{"channel", "mixed"}' in src
ui=Path('curnt/web_setup_view_impl.py').read_text()
assert 'Channel-Verlauf – bei neuer Nachricht wechseln' in ui
assert 'Alle ausgewählten Channels gemeinsam' in ui
setup=Path('curnt/web_setup.py').read_text()
assert '[features]' in setup and 'home_assistant = ' in setup
print('rc82 standalone/channel regression: PASS')
from curnt.presentation_runtime import module_manager_for_config
legacy=module_manager_for_config({'modules':{'weather':{'enabled':True},'meshcoretastic':{'enabled':True}},'display_design':{'mode':'overview'}})
assert legacy.get('weather') is not None
mesh=module_manager_for_config({'features':{'home_assistant':False},'modules':{'weather':{'enabled':True},'meshcoretastic':{'enabled':True}},'display_design':{'mode':'overview'}})
assert mesh.get('weather') is None and mesh.get('meshcoretastic') is not None
print('rc82 HA optional runtime regression: PASS')
