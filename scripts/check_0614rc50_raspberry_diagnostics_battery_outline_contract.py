from pathlib import Path
aux = Path('curnt/web_setup_aux_views.py').read_text()
renderer = Path('curnt/content_renderer.py').read_text()
assert 'if platform.strip().lower() == "raspberry_pi"' in aux
for label in ('Display', 'Auflösung', 'Ausrichtung', 'HAT-Revision', 'Min. Refresh', 'Beleuchtung', 'Buttons', 'Akkubetrieb'):
    assert f'(\"{label}\"' in aux
assert 'input_caps.get("count", input_caps.get("buttons", 0))' in aux
assert 'if selected_member is not None and selected_platform == "esp32"' in aux
assert 'Outline-only battery' in renderer
assert 'fill_width = int(round(inner_width * battery_percent / 100.0))' not in renderer
assert 'od.text((tx, ty), label, font=font, fill=0)' in renderer
print('rc50 raspberry diagnostics + battery outline contract: OK')
