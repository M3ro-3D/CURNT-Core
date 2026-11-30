#!/usr/bin/env python3
from pathlib import Path
src=(Path(__file__).resolve().parents[1]/'curnt/modules/meshcoretastic/render.py').read_text()
assert 'if second:' in src
assert 'canvas.y += font_size + 7' in src
assert 'else:\n                # A one-line message must not reserve an empty second line.\n                canvas.y += 4' in src
assert 'prefix = f"{stamp} {source} ·".strip()' in src
print('0.6.15rc26 MeshCore dynamic rows contract: OK')
