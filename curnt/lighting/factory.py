from curnt.lighting.base import LightingController
from curnt.lighting.cob import CobLighting
from curnt.lighting.none import NoLighting
from curnt.lighting.sk6812 import Sk6812Lighting
from curnt.lighting.ws2812 import Ws2812Lighting
VALID_LIGHTING_TYPES={'none','cob','ws2812','sk6812'}
def resolve_lighting_type(config):
    kind=str(config.get('type','none')).strip().lower()
    return kind if kind in VALID_LIGHTING_TYPES else 'none'
def create_lighting(config)->LightingController:
    kind=resolve_lighting_type(config)
    if kind=='none':return NoLighting()
    if kind=='ws2812':return Ws2812Lighting(config)
    if kind=='sk6812':return Sk6812Lighting(config)
    return CobLighting(True,int(config.get('gpio',13)),int(config.get('frequency_hz',2000)),float(config.get('logical_brightness',40)),float(config.get('minimum_pwm_percent',30)))
