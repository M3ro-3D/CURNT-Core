"""CURNT Hub session; loaded before any child app to retain the WLAN module.

No background worker is created. Individual apps are loaded, run and then
discarded by Badgeware's built-in launch() cleanup. This module is the only
shared state retained by the hub, besides wifi and Badgeware itself.
"""
import time
import wifi
import gc
import curnt_nfc_context as nfc_context
from badgeware import *

ACTIVE = True
PAIR_HOLD_MS = 1500
_pair_started = None
_pair_latched = False
_menu_key = None
_wifi_sleeping = False
_view_started = None
_view_first_frame = False

def begin_view(name):
    global _view_started, _view_first_frame
    _view_started = (name, time.ticks_ms())
    _view_first_frame = False

def first_frame():
    global _view_first_frame
    if not _view_first_frame and _view_started is not None:
        _view_first_frame = True
        print('CURNT hub first displayed frame:', _view_started[0],
              time.ticks_diff(time.ticks_ms(), _view_started[1]), 'ms')

def arm_home():
    """Allow HOME as a normal front-end navigation input in hub mode."""
    global _pair_started, _pair_latched, _menu_key
    _pair_started = None
    _pair_latched = False
    _menu_key = None
    BUTTON_HOME.irq(None)
    display_on()  # A newly displayed view must clear any prior sleep state.

def switch_requested(now=None):
    global _pair_started, _pair_latched, _menu_key
    if badge.pressed(BUTTON_HOME):
        _pair_started = None
        _menu_key = None
        return True
    a, c = badge.held(BUTTON_A), badge.held(BUTTON_C)
    if not a and not c:
        _pair_started = None
        _pair_latched = False
        return False
    if not (a and c):
        _pair_started = None
        return False
    if now is None:
        now = time.ticks_ms()
    if not _pair_latched:
        _pair_latched = True
        _menu_key = None
        _pair_started = now
        return False
    if _pair_started is not None and time.ticks_diff(now, _pair_started) >= PAIR_HOLD_MS:
        _pair_started = None
        return True
    return False


def pair_pending():
    return _pair_latched


def menu_presses(pressed):
    """Delay individual A/C actions until release, so a chord wins over an edge."""
    global _menu_key
    result = [k for k in pressed if k not in (BUTTON_A,BUTTON_C)]
    if _pair_latched:
        _menu_key = None
        return []
    if result:
        _menu_key = None
        return result
    edges = [k for k in pressed if k in (BUTTON_A,BUTTON_C)]
    if len(edges) == 1:
        if _menu_key is None: _menu_key = edges[0]
        elif _menu_key != edges[0]: _menu_key = None
    elif len(edges)>1:
        _menu_key = None
    if _menu_key is not None and not badge.held(_menu_key):
        result.append(_menu_key)
        _menu_key = None
    return result

def display_off():
    """Make the energy contract explicit: no association while display sleeps."""
    global _wifi_sleeping
    nfc_context.context.suspend()
    if not _wifi_sleeping:
        try:
            wifi.disconnect()
        finally:
            _wifi_sleeping = True

def display_on():
    """Start association once; the app's normal ready() drives retries."""
    global _wifi_sleeping
    if _wifi_sleeping:
        _wifi_sleeping = False
        try:
            if not wifi.is_connected():
                wifi.connect()
        except (OSError, RuntimeError, AttributeError):
            pass

def is_sleeping():
    return _wifi_sleeping

def after_switch():
    """Badgeware.launch() cleans child modules; finalize GC and telemetry."""
    global _pair_started
    _pair_started = None
    nfc_context.context.suspend()
    import curnt_tufty_ui
    curnt_tufty_ui.release_splash()
    gc.collect()
    if hasattr(gc, 'mem_free'):
        print('CURNT hub free memory:', gc.mem_free())
