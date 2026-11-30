from pathlib import Path
root=Path(__file__).resolve().parents[1]
s=(root/'curnt/web_setup_view_impl.py').read_text()
assert 'show_display_nav = configured_display_present and (selected_device.local or capability_display_present)' in s
assert 'if active_page == "display" and not show_display_nav:' in s
assert 'active_page = "start"' in s
assert 'display_nav_html = (' in s
assert '{display_nav_html}{controls_nav_html}' in s
assert 'selected_caps.display.width > 0 and selected_caps.display.height > 0' in s
assert 'show_controls_nav = touch_count > 0' in s
print('OK rc52 headless navigation contract')
