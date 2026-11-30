#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
s=(root/'curnt/screens/curnt_mode.py').read_text()
assert 'The first seven zones are large horizontal' in s
assert s.count(',True)') <= 4
assert 'if vertical: layer=layer.rotate(90' in s
assert 'anchor=index<7' in s
print('rc32 MeshCore art orientation contract: OK')
