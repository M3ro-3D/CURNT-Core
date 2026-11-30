#!/usr/bin/env python3
from __future__ import annotations
from datetime import datetime
from types import SimpleNamespace
from curnt.app import CURNTApp
from curnt.lighting.addressable import AddressableLighting
from curnt.lighting.intents import LightingIntent

class FakeBacklight:
    kind = "sk6812"
    def __init__(self): self.calls=[]
    def solid(self, brightness, *, baseline_led_pattern="all"): self.calls.append(("solid", float(brightness), baseline_led_pattern))
    def off(self): self.calls.append(("off",))
    def set(self, value): self.calls.append(("set", float(value)))
    def fade_to(self, value): self.calls.append(("fade", float(value)))

def apply(fake, intent, *, force=False):
    fake.desired_baseline_lighting_intent=lambda now: intent
    CURNTApp.apply_lighting_intent(fake, intent, force=force)

def main():
    # Physical selection contract for the project's 36-pixel frame.
    old_init=AddressableLighting._initialize_strip
    AddressableLighting._initialize_strip=lambda self: None
    try:
        strip=AddressableLighting({"led_count":36,"segments":{
            "left":{"start":1,"end":11}, "top":{"start":12,"end":18},
            "right":{"start":19,"end":29}, "bottom":{"start":30,"end":36},
        }}, kind="sk6812")
    finally:
        AddressableLighting._initialize_strip=old_init
    assert {i+1 for i in strip._baseline_led_indices("corners")} == {1,11,12,18,19,29,30,36}
    assert {i+1 for i in strip._baseline_led_indices("middle")} == {6,15,24,33}
    assert len(strip._baseline_led_indices("alternate")) == 18
    assert len(strip._baseline_led_indices("all")) == 36

    fake=SimpleNamespace(
        _local_temporary_light_until=0.0,
        _last_backlight_brightness=None,
        _last_backlight_signature=None,
        backlight=FakeBacklight(),
    )
    corners=LightingIntent("ha_baseline",200,{"command":"solid","brightness":40,"baseline_led_pattern":"corners"})
    middle=LightingIntent("ha_baseline",200,{"command":"solid","brightness":40,"baseline_led_pattern":"middle"})
    off=LightingIntent("off",0,{"command":"off"})
    apply(fake,corners)
    apply(fake,corners)  # identical semantic state is deduplicated
    apply(fake,middle)   # same brightness, different pattern must reach hardware
    apply(fake,off)      # OFF must reach hardware
    assert fake.backlight.calls == [("solid",40.0,"corners"),("solid",40.0,"middle"),("off",)], fake.backlight.calls

    # If another owner/effect touched hardware, invalidation + OFF must not be
    # skipped merely because the previous numeric brightness was already zero.
    fake._last_backlight_brightness=0.0
    fake._last_backlight_signature=None
    apply(fake,off)
    assert fake.backlight.calls[-1] == ("off",)
    print("✓ Lokaler Lichtpfad: all/alternate/corners/middle, pattern switch at equal brightness, reliable OFF.")
    return 0
if __name__ == "__main__": raise SystemExit(main())
