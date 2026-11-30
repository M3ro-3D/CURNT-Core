from pathlib import Path
from curnt.configuration.migration import migrate_config
root=Path(__file__).resolve().parents[1]
app=(root/'curnt/app_runtime.py').read_text()
events=(root/'curnt/app_events.py').read_text()
renderer=(root/'curnt/content_renderer.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
save=(root/'curnt/web_setup.py').read_text()
assert 'if message.type != "direct"' not in app
assert 'message.type == "channel"' in app and 'message.channel_name' in app
assert 'timedelta(hours=24)' not in app
assert 'expires=self._notification.created + timedelta(seconds=seconds)' in app
assert 'message_ack_enabled' in app and 'message_ack_enabled' in events and 'message_ack_enabled' in renderer
assert 'Vorzeitig bestätigen' in view
assert 'meshcore-visibility-mode' not in view and 'meshcore_visibility_mode' not in save
assert 'meshcore_message_ack_enabled' in view and 'meshcore_message_ack_enabled' in save
m=migrate_config({'modules':{'meshcoretastic':{'message_visibility_mode':'ack','message_seconds':90}}})['modules']['meshcoretastic']
assert m['message_ack_enabled'] is True and 'message_visibility_mode' not in m and m['message_seconds']==90
m=migrate_config({'modules':{'meshcoretastic':{'message_visibility_mode':'timer','message_seconds':60}}})['modules']['meshcoretastic']
assert m['message_ack_enabled'] is False and 'message_visibility_mode' not in m
print('0.6.15rc25 MeshCore CURNT contract: OK')
