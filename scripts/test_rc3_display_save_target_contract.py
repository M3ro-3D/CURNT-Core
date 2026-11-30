from pathlib import Path
root=Path(__file__).resolve().parents[1]
post=(root/'curnt/web_post.py').read_text()
sys=(root/'curnt/web_post_system.py').read_text()
view=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'self._curnt_request_query = urllib.parse.parse_qs(request_url.query)' in post
assert 'action="/save?device={urllib.parse.quote(current_device_id' in view
assert 'current_device_id = request_device_id or posted_device_id or identity.device_id' in sys
assert 'save_display_config(CONFIG_PATH, base_data, selected.device_id, display_cfg)' in sys
print('rc3 display save target contract: OK')
