#!/usr/bin/env python3
from pathlib import Path
root = Path(__file__).resolve().parents[1]
renderer = (root / "curnt/content_renderer.py").read_text(encoding="utf-8")
assert 'design == "curnt"' in renderer
assert 'label = f"{int(round(battery_percent))} %"' in renderer
assert 'group_w = icon_w + gap + text_w' in renderer
assert 'group_x = (canvas.image.width - group_w) // 2' in renderer
assert 'render_lucide_icon("battery"' in renderer
print("rc26 battery glyph presentation contract: OK")
