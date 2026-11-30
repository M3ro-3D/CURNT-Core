#!/usr/bin/env python3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from curnt.render.icon_assets import render_lucide_icon

renderer = (ROOT / 'curnt/content_renderer.py').read_text(encoding='utf-8')
assert 'small_regular(24)' in renderer
assert 'render_lucide_icon("battery"' in renderer
assert 'rotate=90' in renderer
assert (ROOT / 'assets/icons/lucide/battery.svg').is_file()
assert (ROOT / 'assets/icons/lucide/LICENSE').is_file()
icon = render_lucide_icon('battery', height=15, rotate=90)
assert icon.height == 15
assert 4 <= icon.width < icon.height
pixels = list(icon.getdata())
assert min(pixels) == 0 and max(pixels) == 255
print('rc27 Lucide battery contract: OK', icon.size)
