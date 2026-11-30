"""Shared CURNT Tufty look and feel for Badgeware 3.1.1.

A single implementation of the MUSIC REMOTE layout and branding, used
unchanged by MUSIC REMOTE, PRINT MONITOR and ROOM CONTROL.
The CURNT wordmark is an image rasterized from the authentic Sora-ExtraBold
(800) outlines; the M3RO mark is byte-identical to the MUSIC REMOTE original.
No font files are shipped to the device.
"""
import binascii
from picovector import vec2

# Calibrated physical bottom-key centres on the 320x240 LCD (rc80).
# All CURNT Tufty apps use the same anchors for labels and callouts.
CONTROL_A_X, CONTROL_B_X, CONTROL_C_X = 55, 156, 260
# Do not flash the WLAN page for a normal brief Badgeware app switch.
# This is only a threshold for showing an *ongoing* wait, never a minimum
# duration once the connection is ready. No HOME launcher changes required.
STARTUP_SPLASH_GRACE_MS = 1800

_BG=(18,18,18)
_SORA_WORDMARK=(
    b'iVBORw0KGgoAAAANSUhEUgAAAQAAAAA0CAIAAADqjHE+AAANhklEQVR42u1de1BTRxe/ITQ3hqcm2AYqEjCd8pIWC1qkDAVsi1Ka'
    b'6sBUQ0BDix0tVCVSygyoUCVABxgFbMZaJkWkwOCQEkBhsC3hEWtFo0hRFAqOaCJqoQGJhPD9QccykOzN20/u/f2Ze+6ezdk9u3vO'
    b'nnMubtmyZRAGDGiFBSYCDGiGpSEvwzBsa2trZWUFw7BCoVAoFDKZbHp6GhMrhsWpADAM+/v7v/POO35+fq6urk5OTjgcbi6BUqkc'
    b'Hh7u6emRSCTnz5/v6upSqVSLRlh2dnYuLi56vKhUKsfGxsbGxkZHR7E5938FnJY2gJubG5vNjo6O1slmePDgQVVVFZ/Pv337th6d'
    b'Kysr8/DwABCwWKyenh7tGwwKCiooKAAQtLa27t27V9PTTZs2/fjjj4aIW6lU9vb2SiQSiUTS2tra19enXzsJCQk7d+7U9S2xWLx7'
    b'924tiT09PcF/NjQ09O+//573Y2BgYFFRkRkmbmpq6tmzZ82xA7z66qupqanR0dF4PF7X1h0cHHbv3v3555+fOXMmOzt7cHBQp9ep'
    b'VCp4xSUQCDo1SCKRwA329vaadsO1tPTy8vLy8mIymRAEXbp0qaKioqamZmxsTKd27O3t9diLnJ2dc3NztRwFAoEAZqF2PpBIpBUr'
    b'VphBAaytrU1uBONwuPj4+Pb29q1bt+ox++dKKioqqr29PTEx0cICM7v/w5o1a7799tuurq6EhAQzSMbCwiI2NhYTu1YKYGVlxefz'
    b'c3NzjaVqS5YsOXjw4OnTp+3s7DC5z8XSpUuzs7Nra2spFIqpebFYLBiGMZkjKACZTG5oaNi0aZPR+W3YsEEgEJhhpF84rF+//uzZ'
    b's05OTiblQiaTP/roI0zaIAWwt7evqanx8vIyEUtvb+/q6mpjbSyLCTQarbKy0srKyqRcPv30U0zUGhUAj8efOHHC29vbpFxXr179'
    b'3XffzXOhYoAgyN3dPSsry9SGxxtvvIGJWr0CcDickJAQMzAODw/fvn07NgALERsba+oFKD4+HpOzGgXw8PAAeMGNjgMHDixfvhwb'
    b'g3nA4XDae+vVYmJi4uHDhwCCzZs3L126FBM1NO8egMvlvvTSS9q8plQqOzs7m5ube3p6ZDLZ+Pg4iUSiUCi+vr4hISEBAQHaHG9s'
    b'bGz27t379ddfLxpp1tfXq/UzWlpakslkf39/NpsdFBSE2M6HH36YnJw8Pj6uXzdaWlq4XG5bW5umUSASiUwm0xQ3VjKZrKmpCdHU'
    b'odPpAIKBgQHEK8J79+4ZWQGCgoLWr1+v5TAfOHBgYGBg4aPW1tbCwkI3N7fMzMwPPvgAsamYmJjc3NzHjx8v7mVGqVRKpdK6urq6'
    b'urq4uLi8vDzwvQqRSFy3bl1LS4veHHt7e8Vi8dtvv62JYMeOHSUlJUYPVLly5crWrVvBNHv27ElPTwcQCAQCUxtCao5Au3btQqRW'
    b'qVQpKSmxsbFqZ/8z3L59m8lkcjgcxMA4Eom0efNmVO25fD6fy+Uikr355psGMjp58iTgqYuLi3mMvRfDBnB0dNRGHBwOByzWuSgt'
    b'LdXGokChW7q4uBhxB6fRaAZyEQqFYC6YKfyfAkRERCAGOwiFQj6fr1Pr5eXlNTU1YBo/Pz+03U0qFIpz586BaQw3Uqempk6dOgUg'
    b'2LBhg6urK6YA/8oCccz279+vB4Ps7GzwQYhAIPj4+KBN7jdu3EA8HBrOpbS0dGpqStNTHA6HhQZZQBCEx+PXrl0LpqutrZXJZHow'
    b'GBgYuHjxIphm1apVaJP7xMSEGbhIpdLGxkYAAYvFWrJkCZoVwBKCIDqdjnj9Xl5erjePwsJCgDsCgqA7d+6gTe6I0VByudwojE6e'
    b'PBkZGanpqb29PYPBqKioQLUCvPbaa4inyUuXLunNo7m5ubm5GbO35lk+YIKFuSb6oa2t7c8//3R3d9dEkJCQgGYFsIAgCDGD4fr1'
    b'65OTk9isNRZWrFiB6HO7deuWsdiVlpYCnq5evdrX1xfVCoCY5ahrJhcGsNFfUlKCmMvW3d1tLI6VlZX//PMPgADN/lALCIIQzSBd'
    b'E/YwaAKdThcIBAEBAWCy8fHx9vZ2YzGVy+VVVVUAgo8//hi1GRqWEARZWiJkBoPXDwzP4OzsHBcXt/B3IpHo4ODg5+cXEBCgTepj'
    b'fX39kydPjNix77//ns1mawoNgmF427ZtR48eRakCIAYsoNxTpj28vb3z8/MNbGR6erqwsNC4Hbt582ZHRwcg1ovNZhcXF6OwppMF'
    b'BEGIiw2WxWtO8Hg8xGsy/TYBsF0eFhaGUhsAHDsOQdDLL7+MzUvzQCwWZ2ZmmqLlhoaG4eFhzBRWowCITh4fHx9DyqJg0BKXL1+O'
    b'iYkBBC8YAqVSWVZWBiAICQlxc3NDow1w9epVMJG1tfXrr79+/fp1vdm4u7uDHX+9vb0KhWLejwt/mQdd88dtbGzABMY1PXVCWVlZ'
    b'WlqaSUMk+Hz+vn37NOU84XC47du3gyP1F6cCDA0NDQ0NOTs7A+i2bNmitwKQSKSWlhZwyCeNRls43RFnA5lM1qkniDcez0UBuru7'
    b'MzMzDUl/0RJSqbS+vp7BYGgiYDKZR44ceY6rwPM5AkEQ1NbWBqZjsVhEIlE/HuHh4eDZPzw8rPaqQSqVIp7NdOoJYjWE+/fvm3kA'
    b'5HL5li1bzDD7ZwFO57Czs0NbftK/CiASiRDXTg6HowcDPB6PmBYjFovV/j40NAR+8b333tO+tgoMw8HBwWCau3fvmnkArK2twfV6'
    b'jYuOjg7wTv7ZZ5+hUQHOnTuHGO2TlJQEDupUi/T0dEAk1ix++eUXtb8jHro8PDy0d9598skniEUoDLFzIAhqampyWwDExWXjxo3b'
    b'tm0z25CDQ4O8vb3feustdNkAEASNjo7+/PPP0dHR4LX89OnTMTExWt7S43C4lJSUL774AkymUCjq6+vVPurq6kLkUlBQEBwcPDIy'
    b'Aiaj0WgHDx4E0zx9+vTatWuGSHNqamphFGdSUpJIJAJXwsvJyRGLxf39/WYY8qqqqoyMDFtbW00E8fHxf/zxx4s1j/F4/I4dO8A0'
    b'165du3DhgnoFgCCoqKgoKioKfKKwtbWtrq7Oycnh8XjgHWPVqlVHjhwJDQ1F7LpAIND02Yh79+51d3eDizRSqVShUMhkMgGfIPDx'
    b'8Tl16hRgyGfR2dlpiqDXoaGhrKysnJwcsJ+guLg4IiLCDHex4+PjlZWVgKMOg8HIyMh4wRZyS0uwhCEIOn78+EIFsJi7+wsEAm1O'
    b'0hkZGRcvXkxLS/P39593P+Dk5MRgMMrLy9vb27WZ/SqVClydpq6uDrEROp0uEony8vLWrVs319kKw3BgYODx48ebmpocHR0R29G0'
    b'ERmOH374AXHb9Pf337Nnj9lM4ZmZGU1PCQTC7OcLUHQEenZeDwsL06ZsraOjY3JycnJy8szMzMOHDx8/fkwgEMhksq4lbysrK8HH'
    b'7rKyMg6Hg1iuC4ZhNpvNZrMVCsWjR4/kcrmNjc2yZcu0/4LGxMREdXW1iaSsUqkSExNFIhH44iIlJeXXX381JPdIS/T19YlEIkCJ'
    b'rvj4eCqViiIjeBbDw8OIB+WFB30KhUKn01euXKnr7B8ZGTl06BCYRiqV/vTTT9q3CcMwlUql0+mvvPKKTt+PKS0tNWnU9+DgYHZ2'
    b'NuI+zuPxTF0d+tkmAF7gUFJE2mLhPDhz5owZGKtUqqSkpAcPHiBScrlcYyXIasKjR4/M4Ivk8XiaHL46GetGQWNjIwpTsZEVAIKg'
    b'xMTEjo4OUzPOyspCrI0zi/v376emppq0M/v37zdDeUaVSvXll18i2tlsNvv99983dWemp6fBoUHoVYDJycmYmBhtXJB6Iz8/X6f0'
    b'i4qKCrD32hAcO3astrbWPOK+desWorMCgqCjR486ODiYujN8Ph8x2gqNCgBB0OjoaGRkZENDg9H5KZXKtLS0w4cP6/riV199Bc7r'
    b'03sSINohxkVRUdHvv/8OpqFQKEVFRab+gMjIyIhQKMQUQD2ePHkSFxeXnp5uxEXir7/+YjAYPB5Pvy17165deXl5xvKUT01NHTp0'
    b'aN++fQCHoOmMH0SphoWFsVis52sKo1oBZoeqpKTk3XffPX/+vIFsJiYmCgoKAgMDOzs79W5kZmaGy+VGRkYa/jXfq1evhoeHP68s'
    b'2L6+vry8PESyw4cPmzpA/8KFC4jB8OhVgFncuHEjKipqNmJRj3LyIyMj+fn5vr6+33zzjVHibMVicVBQUGJiok7fiJ879Xfu3Bka'
    b'Gnr58uXnKPdjx45duXIFTEMikU6cOKHlJ0v0humMqxcCOMQQ+bmg0WgRERHBwcFr164FZMqrVKqbN292dnY2NjaKRKKnT5+aqPdr'
    b'1qzZuHFjcHCwp6cnYKIoFIru7u7ffvtNKBRKJBK92VEoFE9PT7C2ax9OR6VSEWvyQRAkkUgWxhe5uLisXLnSKN0gEomIlWHVoqOj'
    b'Q7/kNRcXF3A12IGBAUBgi/qF3MICsdbY4ODgwg/P6KYAc/k5OTm5ubk5ODiQSCQ7OzuFQjE5OSmTye7evdvf329qz/08wDDs6urq'
    b'7Oy8fPlyAoFgbW0tl8sVCoVUKr1z505/f7/plBADinYADBhQZwNgwIApAAYMixP/A4VEQvlawOWVAAAAAElFTkSuQmCC'
)
_MERO_MARK=(
    b'iVBORw0KGgoAAAANSUhEUgAAACkAAAAUCAIAAACf5oPSAAABnUlEQVR42sVWvYoyQRCc3mlhBX9QwdzYSEyMDH0Jn8HUTAMzBV/B'
    b'NxJB2MR0YzHZYGW7py4Ybu84f877bo6vomVm2Oqu7poeAwBAURQAFotFu93udrvtG/jF7XYL4Hq9AkjTtNfrpWkKQFXxc7B5ACIq'
    b'vwGYP8BD7hf5REREnHNRFAXgVtXBYLBer51zREREs9nsdDrd1abT6TBzsLwBtFqt4XBYrtRqtVsZiKgoitVq1Wg0fJRhNBcRVVXV'
    b'KIqISFXvJi0iu90ucL2JyFprjPHcT3JiZiICICKvUr7XiH/ZqyLiufv9frPZBPAoUL+VZdnxeAzD7bVR1c1mMxqNvj2cJMl4PPbh'
    b'ciiz5nnunFNVX6y79rHW5nn+EbT5fwiWdxzHURQ9uWH8VhzHIbmdc8aY+Xz+Yq+Vl+ZvuUuPJUkSxmN+NPnp5H/9xGP/YMtn3Mxs'
    b'rS079m7rAmDm6XQa8k4losvlst/vy1mSZdlt9gAqlcpyuazX68H63Fp7OBwmk8kXJW7lBXA+n6vVarAZ+qO3AzMzc2DuP3qrfMYb'
    b'YIcjIYbKvS4AAAAASUVORK5CYII='
)
_wordmark = None
_maker = None


def _load_marks(image):
    global _wordmark, _maker
    if _wordmark is None:
        _wordmark=image.load(binascii.a2b_base64(_SORA_WORDMARK))
    if _maker is None:
        _maker=image.load(binascii.a2b_base64(_MERO_MARK))


def _rect(screen, shape, x, y, w, h, ink):
    screen.pen=ink
    screen.shape(shape.rectangle(x,y,w,h))


def _text(screen,image,rect,font_obj,vector,s,x,y,w,h,size,ink,align):
    screen.font=font_obj
    screen.pen=ink
    area=rect(x,y,w,h)
    old=screen.clip
    screen.clip=area
    try:
        screen.text(str(s),area,size if vector else 1,align=(align,image.MIDDLE))
    finally:
        screen.clip=old


def splash(screen,image,rect,shape,color,font_obj,vector,message):
    """One canonical brand composition for all three applications."""
    _load_marks(image)
    screen.pen=color.rgb(*_BG)
    screen.clear()
    # 256x52 rasterized from actual Sora 800, not generic Badgeware text.
    screen.blit(_wordmark,rect(32,62,256,52))
    _text(screen,image,rect,font_obj,vector,message,10,126,300,34,15,
          color.rgb(255,255,255),image.CENTER)
    screen.blit(_maker,rect(139,184,41,20))


def header(screen,image,rect,shape,color,badge,font_obj,vector,title,
           connected, now=None, battery=None, show_divider=True):
    """Music-Remote geometry: baseline, by-CURNT., battery and link dot."""
    white=color.rgb(255,255,255)
    muted=color.rgb(174,174,174)
    green=color.rgb(30,215,96)
    red=color.rgb(235,95,95)
    bg=color.rgb(*_BG)
    panel=color.rgb(40,40,40)
    screen.font=font_obj
    heading='CURNT '+str(title)
    for size in range(15,7,-1):
        sz=size if vector else 1
        try:
            heading_width=screen.measure_text(heading,sz)[0]
        except Exception:
            heading_width=len(heading)*8
        if heading_width<=251: break
    _text(screen,image,rect,font_obj,vector,heading,10,0,253,22,size,white,image.LEFT)

    try:
        if battery is None:
            level=badge.battery_level()
            charging=bool(badge.is_charging())
        else:
            level,charging=battery
    except Exception:
        level,charging=None,False
    ink=green if charging else red if level is not None and level<=20 else muted
    x,y,w,h=265,4,25,14
    screen.pen=ink
    screen.shape(shape.rounded_rectangle(x,y,w,h,2))
    screen.pen=bg
    screen.shape(shape.rounded_rectangle(x+1,y+1,w-2,h-2,1))
    _rect(screen,shape,x+w,y+4,3,6,ink)
    if isinstance(level,(int,float)) and 0<=level<=100:
        _rect(screen,shape,x+3,y+3,int((w-6)*level/100),h-6,ink)
    if charging:
        # Reuse MUSIC REMOTE's recognizable charging lightning bolt.
        screen.pen=bg
        screen.shape(shape.rounded_rectangle(x+8,y+1,9,h-2,1))
        screen.pen=green
        screen.shape(shape.custom([vec2(x+14,y+1),vec2(x+9,y+7),
            vec2(x+13,y+7),vec2(x+11,y+12),vec2(x+17,y+5),vec2(x+13,y+5)]))
    screen.pen=green if connected else red
    screen.shape(shape.circle(302,11,4))
    if show_divider:
        _rect(screen,shape,10,22,300,1,panel)


class AmbientBrightness:
    """Shared, non-blocking Tufty backlight driver (not framebuffer rendering).

    Brightness is device-owned and deliberately independent of the CURNT Hub's
    Wi-Fi/sleep lifecycle. Auto sensing is opt-in and only runs while awake.
    """
    def __init__(self, badge, setter, manual=0.5):
        import time
        self._time = time
        self._badge = badge
        self._setter = setter
        self.manual = max(0.05,min(1.0,float(manual)))
        self.enabled = False
        self.minimum = 0.10
        self.maximum = 1.0
        self.awake = True
        self.current = None
        self.last_sample = None
        self.failed = False
        self.on()

    def _apply(self, level):
        if self.failed or not self.awake and level != 0:
            return
        value = round(max(0.0,min(1.0,level)),3)
        if self.current is not None and abs(value-self.current) < 0.015:
            return
        try:
            self._setter(value)
            self.current = value
        except (NameError,AttributeError,OSError,RuntimeError,ValueError) as exc:
            self.failed = True
            print('CURNT auto-brightness unavailable:',type(exc).__name__)

    def configure(self, data, manual_key='brightness'):
        if not isinstance(data,dict):
            return
        manual = data.get(manual_key)
        if type(manual) in (float,int):
            if manual_key == 'display_brightness':
                value = float(manual)  # Music returns a 0..1 float.
            else:
                value = float(manual)/100.0
            if 0.05 <= value <= 1:
                self.manual = value
        lo = data.get('display_brightness_min')
        hi = data.get('display_brightness_max')
        if type(lo) is int and type(hi) is int and 5 <= lo <= hi <= 100:
            self.minimum, self.maximum = lo/100.0, hi/100.0
        if type(data.get('display_auto_brightness')) is bool:
            self.enabled = data['display_auto_brightness']
        if self.awake:
            if self.enabled:
                self.tick(self._time.ticks_ms(), force=True)
            else:
                self._apply(self.manual)

    def off(self):
        self.awake = False
        self.last_sample = None
        self._apply(0)

    def on(self):
        self.awake = True
        self.last_sample = None
        # First light sample is taken immediately on awake; while remote
        # settings are not received use the locally configured manual level.
        self._apply(self.manual)  # Sensor failure must never leave the screen black.
        if self.enabled:
            self.tick(self._time.ticks_ms(), force=True)

    def tick(self, now, force=False):
        if not self.enabled or not self.awake or self.failed:
            return
        if (not force and self.last_sample is not None
                and self._time.ticks_diff(now,self.last_sample) < 1500):
            return
        self.last_sample = now
        try:
            raw = self._badge.light_level()
            if type(raw) is not int or not 0 <= raw <= 65535:
                return
        except (AttributeError,RuntimeError,OSError,ValueError):
            return  # Keep the last brightness if the sensor is unavailable.
        # Raw ADC counts, not calibrated lux. Broad practical range deliberately
        # avoids saturating in normal daylight; hardware calibration is pending.
        fraction = max(0.0,min(1.0,(raw-800.0)/11200.0))
        fraction = fraction ** 0.5
        target = self.minimum + (self.maximum-self.minimum)*fraction
        # Low-pass smoothing + deadband, no display redraw or networking.
        level = target if self.current is None else self.current+(target-self.current)*0.38
        self._apply(level)


class HoldLightRamp:
    """Tufty case-LED feedback driven by the *real* held-button state.

    The owning app calls observe(key, now) on every input sample, where key is
    None on release/cancel. No separate animation, timer, thread or display
    redraw is scheduled. Disabled case lighting remains disabled.
    """
    DURATION_MS = 2000
    START = 0.10
    END = 0.80

    def __init__(self, badge, enabled=False, clock=None):
        if clock is None:
            import time as clock
        self.clock = clock
        self.setter = getattr(badge, 'caselights', None)
        self.enabled = bool(enabled)
        self.level_enabled = True  # A configured 0% level is effectively off.
        self.key = None
        self.started = None
        self.consumed = False
        self.last = None

    def configure(self, response):
        if isinstance(response, dict) and type(response.get('caselights_enabled')) is bool:
            self.enabled = response['caselights_enabled']
        brightness = response.get('caselights_brightness') if isinstance(response,dict) else None
        if type(brightness) in (float,int) and 0 <= brightness <= 1:
            self.level_enabled = brightness > 0
        if not self.enabled or not self.level_enabled:
            self.cancel()

    def cancel(self):
        self.key = None
        self.started = None
        self.consumed = False

    def observe(self, key, now):
        if not self.enabled or not self.level_enabled or self.setter is None or key is None:
            self.cancel()
            return
        if self.consumed:
            return  # Do not restart while a previously triggered key is held.
        if key != self.key:
            self.key = key
            self.started = now

    def level(self, normal, now):
        if self.enabled and self.level_enabled and self.key is not None and self.started is not None and not self.consumed:
            elapsed = max(0, min(self.DURATION_MS, self.clock.ticks_diff(now,self.started)))
            return self.START + (self.END-self.START) * elapsed / self.DURATION_MS
        return normal

    def _write(self, level):
        if not callable(self.setter):
            return
        # An NFC chase addresses the four Badgeware LEDs separately. The
        # standard/hold states still use one level for all four zones.
        try:
            if isinstance(level, (tuple, list)):
                if len(level) != 4:
                    return
                target = tuple(round(max(0.0, min(1.0, float(v))), 3) for v in level)
            else:
                target = round(max(0.0, min(1.0, float(level))), 3)
            if self.last == target:
                return
            if isinstance(target, tuple):
                self.setter(*target)
            else:
                self.setter(target)
            self.last = target
        except (OSError, RuntimeError, TypeError, ValueError, AttributeError):
            # Missing/failed optional LEDs must not block button commands.
            self.setter = None

    def render(self, normal, now):
        self._write(self.level(normal, now))

    def complete(self):
        """Show 80% at the triggering instant, before a blocking action."""
        if self.enabled and self.level_enabled and self.key is not None and not self.consumed:
            self._write(self.END)
            self.consumed = True
            return True
        return False


class NfcLightFeedback:
    """One 1.2-second four-zone chase per *presentation* of an NFC tag.

    This is a timed, non-blocking LED overlay, not a second LED writer. The
    four individual LED zones run in order; a brief all-on finale confirms
    the read. The caller restores its normal LED mode afterwards. The same UID
    stays quiet while presented; two consecutive misses re-arm it.
    """
    STEP_MS = 230
    CONFIRM_MS = 280
    TOTAL_MS = 4 * STEP_MS + CONFIRM_MS
    HIGH = 0.80

    def __init__(self, badge, enabled=False, clock=None):
        if clock is None:
            import time as clock
        self.clock = clock
        self.available = callable(getattr(badge, 'caselights', None))
        self.enabled = bool(enabled)
        self.level_enabled = True
        self.uid = None
        self.started = None
        self.misses = 0

    def configure(self, response):
        if not isinstance(response, dict):
            return
        if type(response.get('caselights_enabled')) is bool:
            self.enabled = response['caselights_enabled']
        brightness = response.get('caselights_brightness')
        if type(brightness) in (float, int) and 0 <= brightness <= 1:
            self.level_enabled = brightness > 0
        if not self.enabled or not self.level_enabled:
            self.started = None

    def detected(self, uid, now):
        """One event per tag placement, NOT one event per polling sample."""
        if not uid:
            return False
        uid = str(uid).replace(':', '').replace('-', '').upper()
        if self.uid == uid:
            return False
        self.uid = uid
        self.misses = 0
        if self.available and self.enabled and self.level_enabled:
            self.started = now
            return True
        self.started = None
        return False

    def sample(self, uid, now):
        """Observe the first UID read, even during USB debounce.

        Repeated samples never restart the chase. Two consecutive NFC misses
        indicate removal and allow a fresh chase for that tag next time.
        """
        if uid:
            self.misses = 0
            return self.detected(uid, now)
        if self.uid is not None:
            self.misses += 1
            if self.misses >= 2:
                self.absent()
        return False

    def absent(self):
        self.uid = None
        self.misses = 0

    def cancel(self):
        """App switch or display off: stop animating and forget the tag."""
        self.uid = None
        self.started = None
        self.misses = 0

    def busy(self, now):
        """Defer potentially blocking master requests behind the LED chase."""
        return (self.started is not None and self.available and self.enabled
                and self.level_enabled
                and 0 <= self.clock.ticks_diff(now, self.started) < self.TOTAL_MS)

    def level(self, normal, now):
        """Return a four-zone pattern during feedback, normal level otherwise.

        Badgeware accepts caselights(a,b,c,d), each a float in [0,1].
        The four 230-ms positions and 280-ms confirmation total 1200 ms.
        """
        if (self.started is None or not self.available or not self.enabled
                or not self.level_enabled):
            return normal
        elapsed = self.clock.ticks_diff(now, self.started)
        if elapsed < 0 or elapsed >= self.TOTAL_MS:
            self.started = None
            return normal
        if elapsed >= 4 * self.STEP_MS:
            return (self.HIGH, self.HIGH, self.HIGH, self.HIGH)
        current = elapsed // self.STEP_MS
        return tuple(self.HIGH if i == current else 0.0 for i in range(4))

# Local UI language is set in the separately generated device configuration.
try:
    from curnt_shared_config import LANGUAGE as _language
except ImportError:
    _language = 'de'  # Existing installations keep their previous language.

def tr(de, en):
    return en if _language == 'en' else de
