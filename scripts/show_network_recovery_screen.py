#!/usr/bin/env python3
from __future__ import annotations

import json
import logging
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from curnt.config import load_config
from curnt.display import resolve_display_profile
from curnt.display.profiles import PANEL_PROFILES
from curnt.gen2.state import Generation2Store
from curnt.hardware.platform import supports_local_pi_hardware
from curnt.services.display import EPaperDisplay


LOG = logging.getLogger("curnt.network_recovery_screen")
RECOVERY_FILE = Path("/var/lib/curnt/network-recovery/recovery.json")


def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(None, require_credentials=False)
    if not supports_local_pi_hardware() or not bool(dict(cfg.section("display")).get("enabled", True)):
        return 0
    credentials = json.loads(RECOVERY_FILE.read_text(encoding="utf-8"))
    store = Generation2Store(Path(str(cfg.path)).parent)
    hardware = store.node_hardware()
    if hardware is None:
        return 0
    profile = resolve_display_profile({"panel": hardware.panel, "orientation": hardware.orientation, "adapter": hardware.adapter})
    width, height = profile.native_width, profile.native_height
    if hardware.orientation == "portrait" and width > height:
        width, height = height, width
    elif hardware.orientation == "landscape" and height > width:
        width, height = height, width
    image = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(image)
    bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    title = _font(bold_path, max(26, min(width, height) // 12))
    body = _font(regular_path, max(18, min(width, height) // 24))
    strong = _font(bold_path, max(19, min(width, height) // 22))
    rows = [
        ("WLAN-RETTUNG AKTIV", title),
        ("Mit diesem WLAN verbinden:", body),
        (str(credentials["ssid"]), strong),
        (f"Passwort: {credentials['password']}", body),
        ("Danach im Browser öffnen:", body),
        ("http://10.42.0.1", strong),
    ]
    boxes = [draw.textbbox((0, 0), value, font=font) for value, font in rows]
    gap = max(14, height // 45)
    total = sum(box[3] - box[1] for box in boxes) + gap * (len(rows) - 1)
    y = max(18, (height - total) // 2)
    for (value, font), box in zip(rows, boxes):
        line_width = box[2] - box[0]
        draw.text(((width - line_width) // 2, y), value, font=font, fill=0)
        y += box[3] - box[1] + gap
    display = EPaperDisplay(
        profile.driver, profile.default_rotation, (profile.native_width, profile.native_height),
        "auto", PANEL_PROFILES[profile.panel].full_refresh_after_non_full,
        full_refresh_only=hardware.full_refresh_only,
        full_refresh_driver=hardware.full_refresh_driver,
    )
    display.show(image, mode=None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
