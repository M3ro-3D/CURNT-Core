#!/usr/bin/env python3
from __future__ import annotations

import logging
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from curnt.config import load_config
from curnt.display import resolve_display_profile
from curnt.display.profiles import PANEL_PROFILES
from curnt.gen2.state import Generation2Store
from curnt.services.display import EPaperDisplay
from curnt.hardware.platform import supports_local_pi_hardware

LOG = logging.getLogger("curnt.update_screen")


def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(None, require_credentials=False)
    if not supports_local_pi_hardware() or not bool(dict(cfg.section("display")).get("enabled", True)):
        LOG.info("Update-Anzeige übersprungen: headless ohne lokales E-Paper.")
        return 0
    private_dir = Path(str(cfg.path)).parent
    store = Generation2Store(private_dir)
    hardware = store.node_hardware()
    identity = store.node_identity()
    if hardware is None or identity is None:
        LOG.warning("Update-Anzeige übersprungen: lokale Node-Hardware/Identität fehlt.")
        return 0

    display_cfg = {
        "panel": hardware.panel,
        "orientation": hardware.orientation,
        "adapter": hardware.adapter,
    }
    profile = resolve_display_profile(display_cfg)
    raw = store.load_node()
    state = dict(raw.get("state", {})) if isinstance(raw.get("state", {}), dict) else {}
    last_applied = float(state.get("last_applied_at", 0) or 0)
    minimum = int(dict(hardware.capabilities().get("display", {})).get("minimum_refresh_seconds", 0) or 0)
    if last_applied > 0 and minimum > 0 and time.time() - last_applied < minimum:
        LOG.info("Update-Anzeige übersprungen: E-Paper-Hardwarelimit noch aktiv.")
        return 0

    width, height = profile.native_width, profile.native_height
    if hardware.orientation == "portrait" and width > height:
        width, height = height, width
    elif hardware.orientation == "landscape" and height > width:
        width, height = height, width

    regular_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    brand_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    language = str(cfg.get("local", "language", "de")).strip().lower()
    line = "INSTALLING UPDATE" if language == "en" else "UPDATE WIRD INSTALLIERT"

    image = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(image)
    brand = _font(brand_path, max(28, min(width, height) // 10))
    body = _font(regular_path, max(18, min(width, height) // 25))
    rows = [("CURNT.", brand), (line, body)]
    boxes = [draw.textbbox((0, 0), text, font=font) for text, font in rows]
    heights = [box[3] - box[1] for box in boxes]
    gap = max(18, height // 24)
    y = max(20, (height - sum(heights) - gap) // 2)
    for (text, font), box, line_height in zip(rows, boxes, heights):
        text_width = box[2] - box[0]
        draw.text(((width - text_width) // 2, y), text, font=font, fill=0)
        y += line_height + gap

    display = EPaperDisplay(
        profile.driver,
        profile.default_rotation,
        (profile.native_width, profile.native_height),
        "auto",
        PANEL_PROFILES[profile.panel].full_refresh_after_non_full,
        full_refresh_only=hardware.full_refresh_only,
        full_refresh_driver=hardware.full_refresh_driver,
    )
    # This is a local node-owned system state. Let the adapter choose the
    # fastest safe full-frame waveform for the concrete panel.
    display.show(image, mode=None)
    LOG.info("Lokale Update-Anzeige auf %s aktiviert.", identity.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
