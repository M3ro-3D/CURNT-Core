from pathlib import Path

root = Path(__file__).resolve().parents[1]
view = (root / "curnt/web_setup_view_impl.py").read_text(encoding="utf-8")
post = (root / "curnt/web_post_display.py").read_text(encoding="utf-8")
renderer = (root / "curnt/content_renderer.py").read_text(encoding="utf-8")
assert 'preview_battery_percent = None' in view
assert 'estimated_battery_percent' in view
assert "_browser_display_preview('curnt', data, ha_states, 'day', battery_percent=preview_battery_percent)" in view
assert 'battery_percent=battery_percent' in post
assert 'render_services.battery_percent is not None' in renderer
assert 'Outline-only battery' in renderer
assert (root / "VERSION").read_text().strip() == "0.6.14"
assert 'VERSION = "0.6.14"' in (root / "curnt/version.py").read_text()
print("0.6.14 release preview/battery contract: OK")
