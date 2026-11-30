from pathlib import Path
from PIL import Image

from curnt.display.visible_area import apply_visible_area, configured_visible_width
from curnt.gen2.config_partition import display_config_from_effective

root = Path(__file__).resolve().parents[1]

# Backwards compatible: absent/zero/full width is pixel-identical.
img = Image.new('1', (480, 800), 1)
img.paste(0, (0, 0, 40, 40))
assert apply_visible_area(img, {}).tobytes() == img.tobytes()
assert apply_visible_area(img, {'display': {'visible_width_pixels': 0}}).tobytes() == img.tobytes()
assert apply_visible_area(img, {'display': {'visible_width_pixels': 480}}).tobytes() == img.tobytes()

# 400/480 keeps 5:3 portrait ratio -> 400x667 after integer rounding,
# centered inside the unchanged 480x800 wire framebuffer.
shrunk = apply_visible_area(img, {'display': {'visible_width_pixels': 400}})
assert shrunk.size == (480, 800)
assert shrunk.getpixel((0, 0)) == 1
assert 0 in shrunk.getdata()
assert configured_visible_width({'display': {'visible_width_pixels': 400}}, 480) == 400

# Setting belongs to per-device DisplayConfig and survives partitioning.
cfg = display_config_from_effective({'display': {'enabled': True, 'visible_width_pixels': 400}})
assert cfg['display']['visible_width_pixels'] == 400

view = (root / 'curnt/web_setup_view_impl.py').read_text()
assert 'name="visible_width_pixels"' in view
assert 'Sichtbare Bildbreite' in view

# Both local and remote finished-frame paths use the same transform.
assert 'apply_visible_area(rendered_image, self.config.data)' in (root / 'curnt/app_rendering.py').read_text()
assert 'apply_visible_area(frame, target.config)' in (root / 'curnt/remote_output.py').read_text()
print('0.6.15rc88 visible-area contract: OK')
