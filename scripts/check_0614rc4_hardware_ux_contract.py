from pathlib import Path
s=(Path(__file__).resolve().parents[1]/'curnt/web_setup_aux_views.py').read_text()
assert 'select disabled aria-disabled="true"><option value="portrait"' not in s
assert 'name="node_display_orientation" value="portrait"' in s
assert 'data-node-lighting="ws2812 sk6812"' in s
assert 'data-node-touch-min="1"' in s and 'data-node-touch-min="2"' in s
for marker in ('left-hold','left-feedback','right-hold','right-feedback'):
    assert f'data-touch-dependent="{marker}"' in s
print('0.6.14rc4 hardware UX contract: OK')
