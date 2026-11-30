#!/usr/bin/env python3
from pathlib import Path
from datetime import datetime, timezone
import tempfile

root=Path(__file__).resolve().parents[1]
remote=(root/'curnt/remote_output.py').read_text()
assert 'meshcore_notice = bool(' in remote
assert 'runtime_kind == "notification" and not meshcore_notice' in remote
assert 'startswith("meshcore-curnt:")' in remote
installer=(root/'scripts/install.sh').read_text()
assert 'fonts-noto-color-emoji' in installer
helper=(root/'curnt/render/emoji_text.py').read_text()
assert 'NotoColorEmoji.ttf' in helper and 'embedded_color=True' in helper

# Functional smoke: an emoji message must render visible ink and not raise.
from curnt.render.fonts import fonts_from_config
from curnt.render.canvas import Canvas
from curnt.screens.curnt_mode import render_meshcore_message
canvas=Canvas(fonts_from_config({}))
render_meshcore_message(canvas, '#test', 'Ping 👍🔥📡 😀', datetime.now(timezone.utc))
assert canvas.image.getbbox() is not None
print('rc37 MeshCore lighting/emoji contract: OK')
