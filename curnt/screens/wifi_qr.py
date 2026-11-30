from __future__ import annotations

from datetime import datetime

from PIL import Image
import qrcode

from curnt.modules.wifi_qr import WifiQrConfig, wifi_payload
from curnt.render.canvas import Canvas, WIDTH


def render(canvas: Canvas, config: WifiQrConfig, now: datetime) -> None:
    canvas.centered("WLAN-ZUGANG", 38, 30)
    canvas.rule(84, 3)
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(wifi_payload(config))
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white").convert("1")
    maximum = 390
    image.thumbnail((maximum, maximum), Image.Resampling.NEAREST)
    x = (WIDTH - image.width) // 2
    y = 120
    canvas.image.paste(image, (x, y))
    canvas.y = y + image.height + 24
    canvas.centered(config.ssid, canvas.y, 27)
    canvas.y += 45
    canvas.centered("Mit der Kamera scannen", canvas.y, 21)
    canvas.footer(now)
