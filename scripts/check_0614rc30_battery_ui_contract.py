#!/usr/bin/env python3
from __future__ import annotations
import base64, io
from datetime import datetime
from pathlib import Path
from PIL import Image
from curnt.content_renderer import RenderServices, render_image
from curnt.web_preview import render_browser_preview

root = Path(__file__).resolve().parents[1]
view = (root / "curnt/web_setup_view_impl.py").read_text(encoding="utf-8")
post = (root / "curnt/web_post_display.py").read_text(encoding="utf-8")
renderer = (root / "curnt/content_renderer.py").read_text(encoding="utf-8")
assert "AKKUGERÄTE" in view or "battery_system_rows" in view
assert "Akku &amp; Kalibrierung" in view
assert "Kalibrierungsdaten als CSV exportieren" in view
assert "firmware-target-row" in view and "Installiert" in view and "Bereitgestellt" in view
assert "battery_percent=battery_percent" in post
assert "badge_w, badge_h = 112, 40" in renderer or "badge_w, badge_h = 84, 30" in renderer
assert "Image.Resampling.LANCZOS" in renderer
assert "mode=\"1\"" in renderer

data = {"display_design": {"mode": "curnt"}, "modules": {}}
for pct in (5.0, 37.0, 64.0, 97.0):
    now = datetime.now().astimezone().replace(second=0, microsecond=0)
    direct = render_image(data, {}, kind="day", view="day", now=now, services=RenderServices(battery_percent=pct))
    encoded = render_browser_preview("curnt", data, [], "day", battery_percent=pct)
    assert encoded.startswith("data:image/png;base64,")
    preview = Image.open(io.BytesIO(base64.b64decode(encoded.split(",",1)[1]))).convert(direct.mode)
    assert direct.size == preview.size
    assert direct.tobytes() == preview.tobytes(), f"preview mismatch at {pct}%"
    # Bottom-center badge must contain both black and white pixels.
    badge_w, badge_h = (84, 30) if "badge_w, badge_h = 84, 30" in renderer else (112, 40)
    crop = direct.crop(((direct.width-badge_w)//2, direct.height-10-badge_h, (direct.width+badge_w)//2, direct.height-10)).convert("L")
    lo, hi = crop.getextrema()
    assert lo == 0 and hi == 255
print("rc30 battery/UI/preview contract: OK")
