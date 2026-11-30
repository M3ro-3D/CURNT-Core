from curnt.services.backlight import Backlight


class CobLighting(Backlight):
    """Statische, dimmbare COB-Beleuchtung über PWM/MOSFET."""

    kind = "cob"
    supports_color = False
    supports_effects = False
