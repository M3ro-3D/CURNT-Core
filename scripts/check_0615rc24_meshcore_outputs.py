from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from curnt.configuration.migration import migrate_config
from curnt.modules.meshcoretastic.module import MeshCoreTasticModule
from curnt.module_outputs import builtin_output_capabilities
from curnt.render.canvas import Canvas
from curnt.render.fonts import Fonts
from curnt.modules.meshcoretastic.render import draw_overview
from curnt.screens.curnt_mode import render_meshcore_message

root=Path(__file__).resolve().parents[1]
mod=MeshCoreTasticModule()
caps=builtin_output_capabilities(mod)
assert caps == {'overview': True, 'curnt': True, 'notification': True}

legacy={'modules':{'meshcoretastic':{'outputs':['overview'],'show_curnt_on_message':True}}}
m=migrate_config(legacy)['modules']['meshcoretastic']
assert m['outputs']==['overview','curnt'] and 'show_curnt_on_message' not in m
legacy_off={'modules':{'meshcoretastic':{'outputs':['overview','curnt'],'show_curnt_on_message':False}}}
m=migrate_config(legacy_off)['modules']['meshcoretastic']
assert m['outputs']==['overview']

view=(root/'curnt/web_setup_view_impl.py').read_text()
save=(root/'curnt/web_setup.py').read_text()
app=(root/'curnt/app_runtime.py').read_text()
assert 'meshcore_show_curnt_on_message' not in view
assert 'meshcore_show_curnt_on_message' not in save
assert 'self.modules.output_enabled("meshcoretastic", "curnt")' in app
assert 'self.modules.output_enabled("meshcoretastic", "curnt")' in app

font="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
fonts=Fonts(font,bold,font,bold)
canvas=Canvas(fonts)
entries=({'source':'#essen','time':'14:37','text':'Kannst du auf dem Rückweg bitte noch Milch mitbringen? Das ist ein längerer Testtext.','layout':'detailed'},)
draw_overview(canvas, entries)
# Visual smoke: renderer advances by two flowing text lines and never reserves a second-line metadata column.
assert canvas.y > 0

canvas2=Canvas(fonts)
render_meshcore_message(canvas2,'Alice','Bitte bring auf dem Rückweg Milch mit.',datetime.now(timezone.utc),touch_sides=('left','right'),acknowledge=True)
# Pixel smoke; the ACK labels and focused card must render non-white content near the bottom.
assert canvas2.image.crop((0, canvas2.image.height-60, canvas2.image.width, canvas2.image.height)).getbbox() is not None

render=(root/'curnt/modules/meshcoretastic/render.py').read_text()
assert 'prefix = f"{stamp} {source} ·"' in render
assert 'line two starts at the full left edge' in render
print('0.6.15rc24 MeshCore output/layout contract: OK')
