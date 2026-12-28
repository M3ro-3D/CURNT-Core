"""CURNT TIMER – master-owned countdown remote for Badgeware 3.1.1.

The Master owns deadlines/actions; switching apps or sleeping the display
never cancels a running timer. No local trigger is attempted by the Tufty.
"""
from badgeware import *
try:
    import curnt_session as _session
except ImportError:
    _session = None

# Show the actual branded startup frame before imports or synchronous network I/O.
# Connection messages remain delayed; no minimum splash duration is imposed.
badge.mode(HIRES | VSYNC)
badge.default_clear = None
import sys as _sys
if '/system' not in _sys.path: _sys.path.append('/system')
import curnt_tufty_ui as _startup_ui
_startup_ui.splash(screen,image,rect,shape,color,font.smart,False,'',app='timer')
display.update()
_startup_ui.release_splash()
if _session is not None:
    _session.arm_home()


import json
import time
import wifi
import sys as _sys
if '/system' not in _sys.path:
    _sys.path.append('/system')
from curnt_shared_config import SERVER_URL, API_TOKEN, BRIGHTNESS, CASELIGHTS_ENABLED, CASELIGHTS_BRIGHTNESS
try:
    from curnt_shared_config import NFC_ENABLED
except ImportError:
    NFC_ENABLED = False
try:
    from .pn532_i2c import read_uid as nfc_read_uid, sleep as nfc_sleep
    from .dock_passive import PassiveDockScanner
except ImportError:
    NFC_ENABLED = False
import curnt_tufty_ui as ui

import curnt_power as _power
def _power_fetch():
    return _power.fetch_state(net_send,wifi,'/system/apps/curnt_timer/.master_ip.json','timer')
def _power_cleanup():
    light.off(); pause_nfc(); hold_leds.cancel(); hold_leds.render(0,time.ticks_ms())

import curnt_nfc_context as _nfc_context
_dock_context=_nfc_context.context
light = ui.AmbientBrightness(badge,globals().get('set_brightness',lambda _:None),BRIGHTNESS)
hold_leds = ui.HoldLightRamp(badge, CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)
nfc_leds = ui.NfcLightFeedback(badge, CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)
nfc_scanner = PassiveDockScanner() if NFC_ENABLED else None
nfc_pending = None
nfc_last_try = None
from .net_fallback import send as net_send, WiFiConnection
from .tap_acceleration import TapAcceleration
tap_acceleration = TapAcceleration(time.ticks_diff)

# Use the shared CURNT Sora font; preserve Badgeware's MonaSans fallback.
try:
    FONT = font.load('/system/assets/fonts/CURNT-Sora-Medium.af')
    VECTOR = True
except Exception:
    try:
        FONT = font.load('/system/assets/fonts/MonaSans-Medium.af')
        VECTOR = True
    except Exception:
        FONT = font.smart
        VECTOR = False
BG = color.rgb(18,18,18)
WHITE = color.rgb(245,245,245)
MUTED = color.rgb(166,166,166)
EDGE = color.rgb(67,67,67)
GREEN = color.rgb(56,210,124)
ORANGE = color.rgb(247,161,68)
BUTTONS = (BUTTON_A, BUTTON_B, BUTTON_C, BUTTON_UP, BUTTON_DOWN)

remote = {}
manual_seconds = 300
selection = 0
seen_state = False
message = ''
message_at = None
last_fetch = None
sample_at = None
last_change = None
blank = False
wifi_connection = WiFiConnection(wifi)
B_LONG_MS = 2000  # Shared CURNT long-press threshold (2s).
b_pressed_at = None
b_long_sent = False


app_not_configured = False


def request(endpoint, payload=None):
    global app_not_configured
    if endpoint=='state': app_not_configured=False
    if not SERVER_URL or not API_TOKEN:
        return None
    response = None
    try:
        response = net_send(SERVER_URL, '/api/tufty/timer/' + endpoint, payload,
                            {'Authorization':'Bearer '+API_TOKEN, 'Content-Type':'application/json'},
                            wifi, '/system/apps/curnt_timer/.master_ip.json')
        result = response.json()
        if endpoint=='state' and response.status_code==409 and isinstance(result,dict) and result.get('error')=='app_not_configured':
            ui.apply_language(result);app_not_configured=True
        return result if response.status_code == 200 and isinstance(result,dict) else None
    except Exception:
        return None
    finally:
        if response is not None:
            try: response.close()
            except Exception: pass


def nfc_scan_once():
    try:
        uid = nfc_read_uid()
    except Exception:
        uid = None
    _dock_context.sample(uid)
    nfc_leds.sample(uid, time.ticks_ms())
    return uid


def poll_nfc(now, ready):
    global nfc_pending, nfc_last_try
    if nfc_scanner is None:
        return
    uid = nfc_scanner.tick(now, nfc_scan_once)
    if uid:
        nfc_pending, nfc_last_try = uid, None
    if nfc_scanner.active is None:
        nfc_pending = None
    if (ready and nfc_pending and not nfc_leds.busy(time.ticks_ms()) and
            (nfc_last_try is None or time.ticks_diff(now,nfc_last_try)>=10000)):
        nfc_last_try = now
        result = request('command', {'command':'scan','uid':nfc_pending})
        if result and result.get('ok'):
            nfc_pending = None


def start_with_dock(payload):
    # Physical read wins. Only an explicitly enabled, unexpired lease may route a missing tag.
    if nfc_scanner is not None:
        uid = nfc_scan_once()
        if uid:
            payload['dock_uid'] = uid
        else:
            retained=_dock_context.current()
            if retained:
                payload['dock_uid']=retained
                payload['retained_dock']=True
    return request('command',payload)


def pause_nfc():
    global nfc_pending, nfc_last_try
    nfc_pending = nfc_last_try = None
    nfc_leds.cancel()
    if nfc_scanner is not None:
        nfc_scanner.pause()
        try: nfc_sleep()
        except Exception: pass


def say(value):
    global message, message_at
    message, message_at = value, time.ticks_ms()


def apply_state(value):
    global remote, sample_at, manual_seconds, seen_state, selection, message, message_at
    if not isinstance(value,dict) or 'status' not in value:
        return False
    if ui.apply_language(value):
        message, message_at = '', None
    remote = value
    _dock_context.configure(value)
    light.configure(value)
    nfc_leds.configure(value)
    hold_leds.configure(value)
    sample_at = time.ticks_ms()
    if not seen_state:
        start = remote.get('manual_seconds', 300)
        if type(start) is int and start>=30 and start%30==0:
            manual_seconds = start
    seen_state = True
    selection = min(selection, len(remote.get('presets') or []))
    return True


def remaining(now):
    if remote.get('status') != 'running':
        return 0
    elapsed = max(0, time.ticks_diff(now,sample_at))//1000 if sample_at is not None else 0
    return max(0, int(remote.get('remaining') or 0)-elapsed)


def label():
    presets = remote.get('presets') or []
    return 'Manuell' if selection == 0 else str(presets[selection-1]['name'])


def duration():
    presets = remote.get('presets') or []
    return manual_seconds if selection == 0 else int(presets[selection-1]['seconds'])


def stamp(seconds):
    seconds = max(0,int(seconds))
    return '%d:%02d:%02d' % (seconds//3600, (seconds//60)%60, seconds%60) if seconds>=3600 else '%02d:%02d' % (seconds//60,seconds%60)


def text(s,x,y,w,h,size,ink=WHITE,align=None):
    screen.font=FONT
    screen.pen=ink
    previous=screen.clip
    bounds=rect(x,y,w,h)
    screen.clip=bounds
    try:
        screen.text(str(s),bounds,size if VECTOR else 1,
                    align=(image.CENTER if align is None else align,image.MIDDLE))
    finally:
        screen.clip=previous


def fill(x,y,w,h,ink):
    screen.pen=ink
    screen.shape(shape.rectangle(x,y,w,h))


def terminal():
    return remote.get('status') in ('finished', 'error', 'missed', 'acknowledged', 'cancelled')


def retry_payload():
    # Repeat exactly the previous run, not the currently highlighted menu entry.
    # Legacy pre-rc123 runs may lack preset_index; identify by saved name/length.
    seconds = int(remote.get('seconds') or duration())
    index = remote.get('preset_index')
    if type(index) is not int or not 0 <= index <= len(remote.get('presets') or []):
        index = 0
        if remote.get('name') != 'Manuell':
            for i, item in enumerate(remote.get('presets') or []):
                if item.get('name') == remote.get('name') and item.get('seconds') == seconds:
                    index = i + 1
                    break
    return {'command':'start','preset':index,'seconds':seconds}


def timer_title(run, selected_label, showing_run, selected_index):
    if not showing_run:
        return ui.tr('Manuell', 'Manual') if selected_index == 0 else selected_label
    name = str(run.get('name') or selected_label)
    preset = run.get('preset_index')
    if preset == 0 or (preset is None and name == 'Manuell'):
        return ui.tr('Manuell', 'Manual')
    return name


def alarm_note(run):
    # Only display localized UI text. Raw provider diagnostics stay on Master.
    error = run.get('audio_error') or run.get('result')
    if not error:
        return ui.tr('B drücken zum Quittieren', 'Press B to acknowledge')
    translations = {
        'Gong gestoppt: Lautsprecherquelle geändert': ('Gong gestoppt: Quelle geändert', 'Chime stopped: source changed'),
        'Gong-Ende nicht nachweisbar; Spotify nicht automatisch fortgesetzt': ('Gong-Ende unklar · Spotify nicht fortgesetzt', 'Chime end unconfirmed · Spotify not resumed'),
        'Lautsprecher-Gong konnte nicht gestartet werden': ('Gong fehlgeschlagen', 'Chime failed'),
        'Home-Assistant-Mediaplayer nicht verfügbar': ('Lautsprecher nicht verfügbar', 'Speaker unavailable'),
        'Home-Assistant-Lautsprecher nicht erreichbar': ('Lautsprecher nicht erreichbar', 'Speaker unreachable'),
        'MP3-Ausgabe würde laufende Musik unterbrechen; keine sichere Wiederherstellung möglich': ('Gong blockiert: Musik läuft', 'Chime blocked: music playing'),
        'HA-Aktion fehlgeschlagen': ('HA-Aktion fehlgeschlagen', 'HA action failed'),
        'Aktion vor Master-Neustart nicht bestätigbar': ('Aktion nicht bestätigt', 'Action not confirmed'),
        'Lichtsequenz fehlgeschlagen': ('Lichtsequenz fehlgeschlagen', 'Light sequence failed'),
        'Master war nicht rechtzeitig erreichbar': ('Master nicht rechtzeitig erreichbar', 'Master not reached in time'),
    }
    pair = translations.get(str(error))
    if pair:
        return ui.tr(*pair)
    return ui.tr('Gong prüfen · B quittieren', 'Check chime · B acknowledge') if run.get('audio_error') else ui.tr('Aktion prüfen · B quittieren', 'Check action · B acknowledge')


def draw(now, network_ok):
    screen.pen=BG
    screen.clear()
    ui.header(screen,image,rect,shape,color,badge,FONT,VECTOR,'TIMER',network_ok)
    active=remote.get('status')=='running'
    alarm=remote.get('status')=='alarm'
    processing=remote.get('status')=='firing'
    done=terminal()
    title = timer_title(remote, label(), active or done or alarm or processing, selection)
    text(title,9,31,302,29,19,WHITE)
    if active:
        seconds=remaining(now)
        top=ui.tr('LÄUFT', 'RUNNING') if seconds>0 else ui.tr('WIRD ABGESCHLOSSEN', 'FINISHING')
        main=stamp(seconds)
    elif alarm:
        top=ui.tr('ALARM AKTIV · B QUITTIEREN', 'ALARM · B TO ACKNOWLEDGE')
        main='00:00'
    elif processing:
        top=ui.tr('ALARM WIRD AUSGELÖST', 'TRIGGERING ALARM')
        main='00:00'
    elif done:
        top=(ui.tr('QUITTIERT', 'ACKNOWLEDGED') if remote['status']=='acknowledged' else
             ui.tr('GESTOPPT', 'STOPPED') if remote['status']=='cancelled' else
             ui.tr('ABGELAUFEN', 'FINISHED') if remote['status']=='finished' else
             ui.tr('AKTION FEHLGESCHLAGEN', 'ACTION FAILED') if remote['status']=='error' else ui.tr('ABLAUF VERPASST', 'MISSED'))
        main='00:00'
    else:
        top=ui.tr('ZEIT EINSTELLEN', 'SET TIME') if selection==0 else ui.tr('VORLAGE', 'PRESET')
        main=stamp(duration())
    orbit=ui.orbit.spec is not None
    accent=ui.orbit.pen(color,'','timer') if orbit else GREEN
    if orbit:
        if ui.orbit.rack():ui.orbit.rack_face(screen,shape,color,8,65,304,115,True)
        else:fill(8,65,304,110,ui.orbit.pen(color,'panel'));fill(8,65,4,110,accent)
    text(top,8,67,304,20,12,accent if orbit and ui.orbit.rack() else MUTED)
    text(main,8,89,304,66,52,accent if orbit and ui.orbit.rack() else ORANGE if (done or alarm) else WHITE)
    bar_x,bar_y,bar_w=23,169,274
    ratio=(remaining(now)/float(remote.get('seconds') or 1)) if active else 1.0
    if orbit:ui.orbit.meter(screen,shape,color,bar_x,bar_y,bar_w,7,ratio,"timer",embedded=ui.orbit.velvet())
    else:
        fill(bar_x,bar_y,bar_w,7,EDGE)
        if ratio>0:fill(bar_x,bar_y,max(1,int(bar_w*min(1,ratio))),7,ORANGE if (done or alarm) else accent)
    note = (alarm_note(remote) if alarm else
            ui.tr('B: Zurücksetzen · B halten: Neustart', 'B: Reset · Hold B: Restart') if done else
            ui.tr('Timer läuft auf dem Master', 'Timer running on master') if active else
            ui.tr('±30 s · Schnell tippen: größere Schritte', '±30 s · Tap rapidly: larger steps') if selection==0 else
            ui.tr('Zeitraum im Webinterface definiert', 'Duration set in web interface'))
    text(note,7,182,306,20,12,MUTED)
    if orbit:
        ui.orbit.footer(screen,image,rect,shape,color,FONT,VECTOR,'timer',('<',ui.tr('Quittieren','Acknowledge') if (alarm or processing) else ui.tr('Stoppen','Stop') if active else ui.tr('Zurücksetzen','Reset') if done else ui.tr('Starten','Start'),'>'),indicators={ui.CONTROL_B_X:active})
        if message and message_at is not None and time.ticks_diff(now,message_at)<2300:text(message,7,182,306,20,12,WHITE)
        return
    fill(7,217,306,1,EDGE)
    text('<',ui.CONTROL_A_X-20,218,40,22,18,WHITE)
    text(ui.tr('Quittieren', 'Acknowledge') if (alarm or processing) else ui.tr('Stoppen', 'Stop') if active else ui.tr('Zurücksetzen', 'Reset') if done else ui.tr('Starten', 'Start'),ui.CONTROL_B_X-54,218,108,22,13,ORANGE if (alarm or processing) else GREEN)
    text('>',ui.CONTROL_C_X-20,218,40,22,18,WHITE)
    if message and message_at is not None and time.ticks_diff(now,message_at)<2300:
        text(message,7,182,306,20,12,WHITE)


def handle_key(key, now):
    global selection, manual_seconds, last_fetch
    if key not in (BUTTON_UP, BUTTON_DOWN) or selection != 0 or remote.get('status') in ('running','alarm','firing'):
        tap_acceleration.reset()
    if not seen_state:
        tap_acceleration.reset()
        say(ui.tr('Master verbinden', 'Connect master'))
        return
    if key == BUTTON_B:
        if remote.get('status') == 'running':
            data={'command':'stop'}
        elif remote.get('status') == 'alarm' or (remote.get('status') == 'firing' and remote.get('alarm_mode') == 'ack'):
            data={'command':'ack'}
        elif terminal():
            data={'command':'reset'}
        else:
            data={'command':'start','preset':selection,'seconds':duration()}
        say(ui.tr('Wird ausgeführt …','Working …')); draw(now,True); display.update()
        reply=start_with_dock(data) if data['command']=='start' else request('command',data)
        if not apply_state(reply):
            say(ui.tr('Befehl nicht bestätigt', 'Command not confirmed'))
            last_fetch=None
        else:say('')
        draw(time.ticks_ms(),True); display.update()
    elif remote.get('status') not in ('running','alarm','firing'):
        if key == BUTTON_A:
            selection=(selection-1)%(len(remote.get('presets') or [])+1)
        elif key == BUTTON_C:
            selection=(selection+1)%(len(remote.get('presets') or [])+1)
        elif key == BUTTON_UP and selection==0:
            manual_seconds=min(12*3600,manual_seconds+tap_acceleration.step(1,now))
        elif key == BUTTON_DOWN and selection==0:
            manual_seconds=max(30,manual_seconds+tap_acceleration.step(-1,now))


def handle_b_long():
    global last_fetch
    tap_acceleration.reset()
    if not seen_state or not terminal():
        return
    reply = start_with_dock(retry_payload())
    if not apply_state(reply):
        say(ui.tr('Erneuter Start nicht bestätigt', 'Restart not confirmed'))
        last_fetch = None


def poll_keys(now):
    """Discriminate B short and long upon release; never dispatch both."""
    global b_pressed_at, b_long_sent
    pressed=[key for key in BUTTONS if badge.pressed(key)]
    held_b=badge.held(BUTTON_B)
    if BUTTON_B in pressed and b_pressed_at is None:
        b_pressed_at=now
        b_long_sent=False
    hold_leds.observe(BUTTON_B if (b_pressed_at is not None and
                      (held_b or BUTTON_B in pressed) and terminal() and seen_state
                      and not b_long_sent and len(pressed) <= 1
                      and not any(badge.held(k) for k in BUTTONS if k != BUTTON_B)) else None,now)
    if b_pressed_at is not None:
        # badge.held() is level-triggered. A long hold consumes the next release.
        if held_b and time.ticks_diff(now,b_pressed_at)>=B_LONG_MS and not b_long_sent:
            b_long_sent=True
            hold_leds.complete()
            handle_b_long()
        elif not held_b and BUTTON_B not in pressed:
            hold_leds.cancel()
            if not b_long_sent:
                handle_key(BUTTON_B,now)
            b_pressed_at=None
            b_long_sent=False
    others = [key for key in pressed if key!=BUTTON_B]
    return _session.menu_presses(others) if _session is not None else others

def run():
    global blank,last_fetch,last_change,seen_state,remote,b_pressed_at,b_long_sent
    badge.default_clear=None
    screen.antialias=X2
    light.on()
    if SERVER_URL and API_TOKEN and not wifi.is_connected():
        try: wifi.connect()
        except Exception: pass
    last_change = time.ticks_ms()
    painted=None
    startup=True
    startup_at=time.ticks_ms()
    ready_before=False
    while True:
        _power.power.tick(badge,wifi,BUTTONS+(BUTTON_HOME,),blank,_power_fetch,_power_cleanup,'timer',_session is not None,light.on)
        now=time.ticks_ms()
        tap_acceleration.expire(now)
        if _session is not None and _session.switch_requested(now):
            hold_leds.cancel()
            hold_leds.render(0, now)
            pause_nfc()
            remote.clear()
            return
        if _session is not None and _session.pair_pending():
            tap_acceleration.reset()
            b_pressed_at=None;b_long_sent=False
            hold_leds.cancel()
            hold_leds.render(0, now)
            time.sleep_ms(25); badge.poll(); continue
        pressed=[key for key in BUTTONS if badge.pressed(key)]
        if pressed or badge.held(BUTTON_B): last_change=now
        if blank:
            if pressed:
                tap_acceleration.reset()
                blank=False
                startup=True;startup_at=now
                if _session is not None: _session.display_on()
                light.on()
                last_fetch=None;seen_state=False
                pressed=[] # consume wake press, never start/stop inadvertently
                b_pressed_at=None;b_long_sent=False
                hold_leds.cancel()
                hold_leds.render(0,now)
            else:
                time.sleep_ms(80);badge.poll();continue
        if time.ticks_diff(now,last_change)>=180000:
            tap_acceleration.reset()
            blank=True
            _dock_context.suspend()
            light.off()
            pause_nfc()
            hold_leds.cancel()
            hold_leds.render(0,now)
            if _session is not None: _session.display_off()
            continue
        light.tick(now)
        ready=bool(SERVER_URL and API_TOKEN) and wifi_connection.ready(now)
        if ready and (not ready_before or last_fetch is None or time.ticks_diff(now,last_fetch)>=5000):
            last_fetch=now
            apply_state(request('state'))
        ready_before=ready
        if ready and seen_state:
            others=poll_keys(now)
            if len(others)==1 and b_pressed_at is None:
                handle_key(others[0],now)
            elif others:
                tap_acceleration.reset()
        else:
            tap_acceleration.reset()
            b_pressed_at=None;b_long_sent=False
            hold_leds.cancel()
            if len(pressed)==1: say(ui.tr('WLAN verbinden', 'Connect Wi-Fi'))
        poll_nfc(now,ready)
        now=time.ticks_ms()
        hold_leds.render(nfc_leds.level(0,now) if hold_leds.key is None else 0,now)
        current=(ui.language(),ready,seen_state,selection,manual_seconds,remote.get('status'),
                 remote.get('run_id'),remaining(now),remote.get('result'),remote.get('audio_error'),message if message_at and time.ticks_diff(now,message_at)<2300 else '')
        if seen_state: startup=False
        if startup and not seen_state:
            if time.ticks_diff(now,startup_at)>=ui.STARTUP_SPLASH_GRACE_MS:
                problem=ui.not_configured_message() if ready and app_not_configured else ui.tr('CURNT-Konfiguration fehlt','CURNT configuration missing') if not (SERVER_URL and API_TOKEN) else (ui.tr('CURNT nicht erreichbar','CURNT unavailable') if ready else ui.tr('WLAN wird verbunden ...','Connecting to Wi-Fi ...'))
                if painted!=problem:
                    ui.splash(screen,image,rect,shape,color,FONT,VECTOR,problem,app='timer')
                    display.update();painted=problem
            time.sleep_ms(40);badge.poll();continue
        if current!=painted:
            draw(now,ready)
            display.update()
            painted=current
            if _session is not None: _session.first_frame()
        time.sleep_ms(40)
        badge.poll()

run()
