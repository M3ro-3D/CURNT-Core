"""CURNT Hub: keep one Wi-Fi association across Music/Room/Print/Timer views.

Badgeware launches this as one app. Nested launch() calls perform the
platform's own module teardown and gc after each CURNT view returns.
The five existing app buttons and the RESET->Badgeware path are preserved.
"""
from badgeware import *
import gc
import sys
if '/system' not in sys.path: sys.path.append('/system')
import curnt_tufty_ui as _ui
badge.mode(HIRES | VSYNC)
badge.default_clear = None
_ui.splash(screen,image,rect,shape,color,font.smart,False,'',app='hub')
display.update()
_ui.release_splash()
gc.collect()
# Keep no full splash framebuffer or image cache across child apps.
import curnt_nfc_context
import curnt_power
import wifi  # Must be imported before launch(child) to survive module cleanup.
import curnt_session

APPS = (
    '/system/apps/curnt_music',
    '/system/apps/curnt_room',
    '/system/apps/curnt_print',
    '/system/apps/curnt_timer',
)

# Start a single Badgeware child at a time, and never import other views.
# The new child's first frame can use Wi-Fi already associated in this process.
_index = curnt_power.resume_hub(badge)
while True:
    # Each Badgeware.launch() sets HOME to reset; the child removes that IRQ.
    curnt_power.power.activity()
    curnt_session.begin_view(APPS[_index])
    launch(APPS[_index])
    curnt_session.after_switch()
    # Re-establish a neutral button edge before allowing another child to run.
    while (badge.pressed(BUTTON_HOME) or badge.held(BUTTON_HOME)
           or badge.held(BUTTON_A) or badge.held(BUTTON_C)):
        badge.poll()
    _index = (_index + 1) % len(APPS)
