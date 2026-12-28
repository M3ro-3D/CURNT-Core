"""CURNT Music Remote — Badgeware 3.1.1, graphical hardware test candidate.

Runs standalone in demo mode; real control requires a CURNT bridge.
"""
import time
import math
from badgeware import *

try:
    import curnt_session as _curnt_session
except ImportError:
    _curnt_session = None


# Show the actual branded startup frame before imports or synchronous network I/O.
# Connection messages remain delayed; no minimum splash duration is imposed.
badge.mode(HIRES | VSYNC)
badge.default_clear = None
import sys as _sys
if '/system' not in _sys.path: _sys.path.append('/system')
import curnt_tufty_ui as _startup_ui
_startup_ui.splash(screen,image,rect,shape,color,font.smart,False,'',app='music')
display.update()
_startup_ui.release_splash()
if _curnt_session is not None:
    _curnt_session.arm_home()



# Die Zugangsdaten und lokalen Optionen liegen ausschließlich im Badgeware-Root.
import sys as _sys
if '/system' not in _sys.path: _sys.path.append('/system')
from curnt_shared_config import SERVER_URL, API_TOKEN, BRIGHTNESS, MUSIC_SERVICE, NFC_ENABLED, CASELIGHTS_ENABLED, CASELIGHTS_BRIGHTNESS
import curnt_tufty_ui as curnt_ui

import curnt_power as _power
def _power_fetch():
    return _power.fetch_state(net_send,wifi,'/system/apps/curnt_music/.master_ip.json','music')
def _power_cleanup():
    light.off(); nfc_leds.cancel(); hold_leds.cancel(); lights(0)
    if NFC_ENABLED and nfc_sleep is not None: nfc_sleep()

import curnt_nfc_context as _nfc_context
_dock_context=_nfc_context.context
_retention_sync=False  # sentinel: no sync yet
_retention_retry=None
_charge_prior_uid=None
light = curnt_ui.AmbientBrightness(badge,globals().get('set_brightness',lambda _:None),BRIGHTNESS)
hold_leds = curnt_ui.HoldLightRamp(badge,CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)
nfc_leds = curnt_ui.NfcLightFeedback(badge, CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)

try:
    import wifi
except ImportError:
    wifi = None

# Start the asynchronous Wi-Fi association while the rest of the app is
# initialized. No extra connection or AP scan is performed when already online.
# WiFiConnection.ready() below remains responsible for retry/status handling.
_CURNT_START_MS = time.ticks_ms()
if wifi is not None and SERVER_URL and API_TOKEN:
    try:
        if not wifi.is_connected():
            wifi.connect()
    except (OSError, RuntimeError, AttributeError):
        pass

# Centers from the rc80 hardware calibration (320x240 display).
CONTROL_A_X, CONTROL_B_X, CONTROL_C_X = curnt_ui.CONTROL_A_X, curnt_ui.CONTROL_B_X, curnt_ui.CONTROL_C_X
MENU_FOOTER_Y = 213
MENU_ROWS = 6
MENU_ROW_H = 24
# MonaSans line-box centering places the optical glyph center ~3 px below
# its anchor on the hardware at the UI's 13–14 px sizes (rc77 photo).
ROW_OPTICAL_LIFT = 3
# Numeric time glyphs use their own optical calibration, not the menu font offset.
TIME_OPTICAL_LIFT = 2
HOLD_MS = 2000
player_started = None
player_key = None
# A consumed hold must never produce a short action or menu confirmation.
input_blocked = False
volume_initial = volume_pending = None
volume_source = None
group_visible=None
OFF_MS = 180000
POLL_MS = 10000
# Additional reads of the master cache, not direct Spotify requests.
COMMAND_POLL_MS = (0, 900, 2500, 5000, 9000)
command_poll_start = None
command_poll_index = 0
player_feedback = None  # action, source, prior track, started (monotonic)
state = {"title": "CURNT Music Remote", "artist": curnt_ui.tr('Warte auf CURNT', 'Waiting for CURNT'), "album": "", "source": "", "playing": False, "duration": None, "position": None, "position_updated_at": None, "sources": [], "library_items": []}
page = "player"
media_start = None
index = 0
media_index = 0
selected_media = None
room_choices = []
dock_uid = None
dock_room = None
menu_message = ''
cover = None
cover_ref = ''
cover_variant = None
cover_attempt = None
notice = ''
notice_at = None
connected = False
# Startup diagnostics distinguish a network join from an actual master request.
state_request_problem = None
startup_problem = None
startup_attempts = 0
_CURNT_SPLASH_GRACE_MS = curnt_ui.STARTUP_SPLASH_GRACE_MS
last_action = time.ticks_ms()
last_poll = time.ticks_ms() - POLL_MS
screen_off = False
status = "DEMO" if not SERVER_URL else curnt_ui.tr('Verbinde...', 'Connecting...')
last_track = None
pulse_until = None
last_playing_at = None
end_poll_at = None
end_poll_track = None
end_poll_attempt = 0
last_light_level = None
last_draw = None
battery_sample_at = None
battery_percent = None
battery_charging = None
text_layout_cache = {}
next_regular_poll_ms = POLL_MS
last_state_poll = None
try:
    from .dock_charge import ChargeDockScanner
except ImportError:
    from dock_charge import ChargeDockScanner
charge_scanner = ChargeDockScanner()
try:
    from .dock_passive import PassiveDockScanner
except ImportError:
    from dock_passive import PassiveDockScanner
passive_scanner = PassiveDockScanner()
# One NFC UID is reported per presentation, independently of USB power.
# Retain a pending report on a temporarily unavailable master (retry <= 10 s).
nfc_pending_uid = None
nfc_last_try = None
nfc_sync_only = True  # first observation on open/wake is not a physical insertion
nfc_pending_sync = True
nfc_active_uid = None
try:
    from .pn532_i2c import read_uid as nfc_read_uid, sleep as nfc_sleep
except ImportError:
    nfc_read_uid = None
    nfc_sleep = None


def usb_present():
    fn = getattr(badge, 'usb_connected', None)
    if not callable(fn):
        return None  # Never guess charging state from a missing API.
    try:
        return bool(fn())
    except Exception:
        return None


def lights(level):
    # Only call this optional Badgeware capability if present on the device.
    # NFC acknowledgement uses independent levels for all four white LEDs.
    fn = getattr(badge, 'caselights', None)
    if callable(fn):
        if isinstance(level, tuple) and len(level) == 4:
            fn(*level)
        else:
            fn(float(max(0, min(1, level))))

def elapsed_text(seconds):
    if seconds is None or not isinstance(seconds, (int, float)) or seconds < 0:
        return '--:--'
    seconds = int(seconds)
    return '%d:%02d' % (seconds // 60, seconds % 60)

def current_position(now):
    pos = state.get('position')
    duration = state.get('duration')
    if not isinstance(pos, (int, float)):
        return None
    if state['playing'] and last_state_poll is not None:
        elapsed = max(0, time.ticks_diff(now, last_state_poll)) / 1000
        # Small negative clock corrections converge over a full poll interval.
        pos += elapsed + state.get('position_slew', 0) * max(0, 1 - elapsed / 10)
    return min(max(0, pos), duration) if isinstance(duration, (int, float)) and duration > 0 else max(0, pos)

def backlight(level):
    # Badgeware firmware exposes backlight control via set_brightness.
    try:
        set_brightness(level)
    except (NameError, AttributeError):
        pass


try:
    from .net_fallback import send as net_send, WiFiConnection
except ImportError:
    from net_fallback import send as net_send, WiFiConnection

wifi_connection = None
link_was_ready = False

_MUSIC_DIAG = False  # Developer-only trace; enable together with CURNT_MUSIC_DIAG=1 on master.
_diag_seq = 0
_diag_previous = None
_diag_last_tag = None
_diag_tag_at = None


def request(path, payload=None):
    global state_request_problem, _diag_seq, _diag_previous
    is_state_request = path == '/api/tufty/music/state'
    if is_state_request:
        state_request_problem = 'client'
    if not SERVER_URL or not API_TOKEN:
        return None
    headers = {"Authorization": "Bearer " + API_TOKEN, "Content-Type": "application/json"}
    is_command = path == '/api/tufty/music/command'
    if _MUSIC_DIAG:
        _diag_seq += 1
        diag_start = time.ticks_ms()
        trace = str(diag_start) + '-' + str(_diag_seq)
    if _MUSIC_DIAG and (is_command or is_state_request):
        headers['X-CURNT-Diag'] = trace
    if _MUSIC_DIAG and is_state_request and _diag_previous:
        headers['X-CURNT-Diag-Previous'] = _diag_previous
    outcome = 'error'
    if _MUSIC_DIAG and is_command and payload.get('action') == 'dock' and payload.get('uid') == _diag_last_tag and _diag_tag_at is not None:
        headers['X-CURNT-Diag-Nfc'] = str(max(0, time.ticks_diff(diag_start, _diag_tag_at)))
    if _MUSIC_DIAG and is_command:
        print('MUSIC_DIAG command_begin', trace, payload.get('action'))
    response = None
    try:
        if is_state_request:
            state_request_problem = 'wifi'
        if wifi is None:
            return None
        if is_state_request:
            state_request_problem = 'master'
        response = net_send(SERVER_URL, path, payload, headers, wifi, '/system/apps/curnt_music/.master_ip.json')
        if path == '/api/tufty/music/command':
            code = response.status_code
            try:
                data = response.json()
            except Exception:
                data = None
            if code == 200 and isinstance(data, dict) and data.get('ok') is True:
                outcome = 'ok'
                if _MUSIC_DIAG:
                    print('MUSIC_DIAG command_result', trace, data.get('action'), data.get('target'))
                return data
            # A lost/malformed acknowledgement or a 5xx does not establish
            # that playback failed. Only explicit rejection is definitive.
            rejected = (400 <= code < 500 or
                        (isinstance(data, dict) and data.get('outcome') == 'rejected'))
            outcome = 'rejected' if rejected else 'unknown'
            print('CURNT command response:', code, outcome)
            return {'ok': False, 'outcome': 'rejected' if rejected else 'unknown', 'error_code': data.get('error_code') if isinstance(data,dict) else None}
        if is_state_request:
            state_request_problem = ('auth' if response.status_code in (401, 403) else 'response')
        if response.status_code != 200:
            if is_state_request and response.status_code==409:
                data=response.json()
                if isinstance(data,dict) and data.get('error')=='app_not_configured':
                    curnt_ui.apply_language(data)
                    state_request_problem='not_configured'
            if path.startswith('/api/tufty/music/media?'):
                data = response.json()
                if isinstance(data, dict) and isinstance(data.get('error'), str):
                    return data
            return None
        data = response.json()
        if is_state_request and isinstance(data, dict):
            state_request_problem = None
            if _MUSIC_DIAG:
                print('MUSIC_DIAG state', trace, 'target', data.get('selected_target'), 'source', data.get('source'), 'playing', data.get('playing'), 'state', data.get('ha_state'), 'ms', time.ticks_diff(time.ticks_ms(), diag_start))
            _diag_previous = None
        return data
    except Exception as exc:
        if path == '/api/tufty/music/command':
            print('CURNT command confirmation unavailable:', type(exc).__name__)
        return None
    finally:
        if _MUSIC_DIAG and is_command:
            elapsed = max(0, time.ticks_diff(time.ticks_ms(), diag_start))
            _diag_previous = trace + ':' + outcome + ':' + str(elapsed)
            print('MUSIC_DIAG client_ack', _diag_previous)
        if response is not None:
            try:
                response.close()
            except Exception:
                pass  # Socket cleanup must not overwrite an acknowledged result.


def check_media_start(data):
    global media_start,last_draw,notice,notice_at
    if media_start and not media_start.get('error'):
        p=media_start
        target=p['target'];ident=p['id']
        if (p['scope'] and data.get('account_scope') and p['scope']!=data.get('account_scope')) or (data.get('selected_target') and data.get('selected_target')!=target):
            p['error']=curnt_ui.tr('Wiedergabeziel geändert','Playback target changed');last_draw=None
        elif data.get('speaker_start_station')==ident and data.get('speaker_start')=='failed':
            p['error']=curnt_ui.tr('Lautsprecher nicht erreichbar','Speaker unavailable');last_draw=None
        elif data.get('speaker_start_station')==ident and data.get('speaker_start')=='pending':
            p['timeout']=150000
        elif data.get('source')==target and data.get('playing') is True and data.get('ha_state') not in ('buffering','unknown','unavailable'):
            exact=ident in (data.get('track_id'),data.get('spotify_context_uri'),data.get('spotify_album_uri'),data.get('radio_station_id'),data.get('media_content_id'))
            changed=(not p['playing'] or p['source']!=target or bool(data.get('track_id') and data.get('track_id')!=p['track']) or bool(data.get('spotify_context_uri') and data.get('spotify_context_uri')!=p['context']) or (isinstance(data.get('position'),(int,float)) and isinstance(p['position'],(int,float)) and data['position']+2<p['position']))
            if ((ident.startswith(('radio-browser:','ard-sounds:')) and exact) or
                (ident.startswith('spotify:') and exact and (changed or p['confirmed'] or ident==p['context'] and not p['restart'])) or
                (not ident.startswith(('spotify:','radio-browser:','ard-sounds:')) and (changed or p['confirmed']))):
                media_start=None;notice,notice_at='',None;last_draw=None


def poll():
    global status, last_track, pulse_until, last_state_poll, connected, BRIGHTNESS, CASELIGHTS_ENABLED, CASELIGHTS_BRIGHTNESS, end_poll_at, end_poll_track, end_poll_attempt, next_regular_poll_ms
    global page, index, selected_media, menu_message, last_draw, notice, notice_at
    global nfc_pending_uid, nfc_pending_sync, nfc_last_try, _retention_sync, player_feedback, media_start
    data = request("/api/tufty/music/state")
    if not isinstance(data, dict):
        status = "DEMO" if not SERVER_URL else "CURNT offline"
        connected = False
        end_poll_at = None
        next_regular_poll_ms = POLL_MS
        if page == 'volume': page = 'player'
        return
    if curnt_ui.apply_language(data):
        last_draw = None
        # Do not keep a transient message rendered in the previous language.
        notice, notice_at = '', None
        menu_message = ''
    _dock_context.configure(data)
    received_at = time.ticks_ms()
    previous_anchor = state.get('position')
    previous_slew = state.get('position_slew', 0)
    previous_tick = last_state_poll
    previous_position = current_position(received_at)
    previous_playing = state['playing']
    previous_source = state.get('source')
    previous_visual = (state.get('title'), state.get('artist'), state.get('album'),
                       state.get('source'), state.get('playing'), state.get('duration'),
                       state.get('display_mode'), cover_ref, id(cover))
    was_connected = connected
    # HA position/duration may transition between null and numbers. Strict
    # type(None) checking would otherwise silently discard valid progress.
    was_takeover = takeover_available()
    old_group=(state.get("raumfeld_action"),state.get("raumfeld_job"),state.get("raumfeld_reason"))
    old_speakers=(state.get("group_source"),state.get("group_job"),state.get("group_speakers"))
    for field in ("raumfeld_action","raumfeld_job","raumfeld_reason","actual_source","radio_job_action","group_source","group_speakers","group_job","group_action","group_error","account_scope"):
        state[field]=data.get(field)
    if old_speakers!=(state.get("group_source"),state.get("group_job"),state.get("group_speakers")):last_draw=None
    if old_group!=(state.get("raumfeld_action"),state.get("raumfeld_job"),state.get("raumfeld_reason")):
        last_draw=None
        if state.get("raumfeld_job") in ("done","failed") and old_group[1]!=state.get("raumfeld_job"):
            if state.get('radio_job_action')=='takeover':
                notice=curnt_ui.tr('Musik übernommen','Playback transferred') if state['raumfeld_job']=='done' else curnt_ui.tr('Übernahme nicht bestätigt','Transfer not confirmed')
            else:notice=curnt_ui.tr("Gruppe geändert","Group changed") if state["raumfeld_job"]=="done" else curnt_ui.tr("Gruppenwechsel fehlgeschlagen","Group change failed")
            notice_at=time.ticks_ms()
    scope=data.get('library_scope')
    if scope!=state.get('library_scope'):
        _last_media.clear();state['library_scope']=scope
    state['audio_source'] = data.get('audio_source')
    state['radio_station_id'] = data.get('radio_station_id')
    state['radio_can_takeover'] = data.get('radio_can_takeover')
    for field in ('title', 'artist', 'album', 'source'):
        if isinstance(data.get(field), str):
            state[field] = data[field]
    state['selected_target'] = data.get('selected_target') if isinstance(data.get('selected_target'),str) else None
    pending = state.get('pending_dock_transfer')
    if pending and (state['selected_target'] != pending[0] or data.get('source') == pending[0]):
        state.pop('pending_dock_transfer', None)
        last_draw = None
    if not state['selected_target'] and _dock_context.minutes and dock_uid and dock_room and _dock_context.for_app('music')==dock_uid:
        _retention_sync=False
    if not state['selected_target'] and dock_uid and dock_room and nfc_active_uid == dock_uid and not _dock_context.minutes:
        # Master restart: recover the stationary dock without transferring playback.
        state['selected_target'] = dock_room
        if nfc_pending_uid is None:
            nfc_pending_uid, nfc_pending_sync, nfc_last_try = dock_uid, True, None
    if isinstance(data.get('playing'), bool):
        state['playing'] = data['playing']
    for field in ('shuffle','repeat','volume','can_shuffle','can_repeat','can_volume'):
        state[field] = data.get(field)
    if page in ('volume','group') and (not state.get('can_volume') or state.get('source') != volume_source):
        page = 'player'
    state['resume_episode'] = data.get('track_id') if data.get('resume_available') is True and not state['playing'] else None
    state['ha_state'] = data.get('ha_state')
    state['speaker_start'] = data.get('speaker_start')
    check_media_start(data)
    state['spotify_context_uri']=data.get('spotify_context_uri')
    state['spotify_album_uri']=data.get('spotify_album_uri')
    state['track_id'] = data.get('track_id')
    feedback_finished = False
    if player_feedback is not None:
        action, source, prior, started = player_feedback[:4]
        before = player_feedback[4] if len(player_feedback)>4 else None
        pos = data.get('position')
        confirmed = (state.get('source') == source and (
            data.get('playing') is (action == 'play') and data.get('ha_state') not in ('buffering','unknown','unavailable') if action in ('play','pause')
            else bool(data.get('track_id') and (data.get('track_id') != prior or
                (action == 'previous' and isinstance(before,(int,float)) and isinstance(pos,(int,float)) and before-pos>2)))))
        if confirmed:
            player_feedback = None
            notice, notice_at = '', None
            last_draw = None
            feedback_finished = action in ('play','pause')
        elif state.get('source') and state.get('source') != source:
            player_feedback = None
            notice, notice_at = curnt_ui.tr('Wiedergabeziel geändert','Playback target changed'), time.ticks_ms()
            last_draw = None
    old_sample = state.get('position_updated_at')
    for field in ('duration', 'position', 'position_updated_at'):
        value = data.get(field)
        if value is None or (isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 8640000000):
            state[field] = value
    # Only the master configures which library lists are exposed.
    state['media_categories'] = [x for x in ('playlists','podcasts','artists','albums','tracks','radio','football') if x in data['media_categories']] if isinstance(data.get('media_categories'), list) else []
    state['podcast_mode'] = 'latest' if data.get('podcast_mode') == 'latest' else 'episodes'
    if state.get('menu_category', 'playlists') not in ['playlists'] + state['media_categories']:
        state['menu_category'] = 'playlists'
        page, index, selected_media, menu_message = 'player', 0, None, ''
    # A status response contains an empty playlist placeholder, not the loaded list.
    for field in ('sources',):
        if isinstance(data.get(field), list):
            state[field] = data[field]
    # The master shares the latest Spotify sample, which can already be
    # several seconds old. Add its age once, then use local monotonic time.
    age = data.get('sample_age_seconds')
    if state['playing'] and isinstance(age, (int, float)) and 0 <= age < 8640000000 and isinstance(state['position'], (int, float)):
        state['position'] += age
        if isinstance(state['duration'], (int, float)) and state['duration'] > 0:
            state['position'] = min(state['position'], state['duration'])
    track = data.get('track_id') or (state['title'], state['artist'], state['album'])
    # One monotonic anchor per distinct upstream sample. Re-reading the same
    # snapshot must not restart its clock. A fresh sample is authoritative;
    # only sub-two-second backward jitter is slewed, not large seeks/repeats.
    sample = (track, state['source'], state['playing'], state['position_updated_at'], data.get('position'), state['duration'])
    old_clock = state.get('clock_sample')
    if was_connected and sample == old_clock and sample[3] is not None and state['playing'] and previous_position is not None:
        state['position'] = previous_anchor
        state['position_slew'] = previous_slew
        received_at = previous_tick
    else:
        state['position_slew'] = 0
        if (was_connected and previous_playing and state['playing'] and track == last_track
                and previous_source == state['source'] and isinstance(previous_position, (int, float))
                and isinstance(state['position'], (int, float))):
            backward = previous_position - state['position']
            if 0 < backward <= 2:
                state['position_slew'] = backward
    state['clock_sample'] = sample
    last_state_poll = received_at
    next_regular_poll_ms = POLL_MS
    # Align one local read to the master's next expected sample. A repeated
    # stale sample never creates a short recurring poll loop.
    next_sample = data.get('next_sample_in_seconds')
    if state['playing'] and old_sample != state.get('position_updated_at') and isinstance(next_sample,(int,float)) and 0 < next_sample < 10:
        next_regular_poll_ms = min(POLL_MS,max(2000,int((next_sample+0.9)*1000)))
    track_changed = last_track is not None and track != last_track and state['playing']
    last_track = track
    if isinstance(data.get('caselights_enabled'), bool):
        CASELIGHTS_ENABLED = data['caselights_enabled']
    brightness = data.get('caselights_brightness')
    if isinstance(brightness, (int, float)) and 0 <= brightness <= 1:
        CASELIGHTS_BRIGHTNESS = brightness
    display_level = data.get('display_brightness')
    if type(display_level) in (int, float) and 0.05 <= display_level <= 1:
        BRIGHTNESS = display_level
    light.configure(data,manual_key='display_brightness')
    hold_leds.configure(data)
    nfc_leds.configure(data)
    # A natural transition is predicted locally; at most two extra cache reads
    # per track end (no Spotify requests from Tufty).
    if track != end_poll_track:
        end_poll_track, end_poll_attempt = track, 0
    pos, duration = current_position(time.ticks_ms()), state['duration']
    end_poll_at = None
    if state['playing'] and isinstance(pos, (int,float)) and isinstance(duration, (int,float)) and duration > 0:
        remaining = duration - pos
        if remaining > 10:
            end_poll_attempt = 0
        elif end_poll_attempt < 2:
            end_poll_at = time.ticks_add(time.ticks_ms(), int(max(1.5, remaining + 1.5) * 1000))

    status = curnt_ui.tr('CURNT verbunden', 'CURNT connected')
    connected = True
    if page == 'player' and (was_takeover != takeover_available() or old_group[0]!=state.get("raumfeld_action")):
        index = 0
        last_draw = None
    # Artwork is requested only on a changed URL or a bounded retry.
    if feedback_finished:
        flush_feedback()
    if data.get('display_mode') in ('cover', 'text', 'full_cover'):
        state['display_mode'] = data['display_mode']
    mode = state.get('display_mode', 'cover')
    update_cover(data.get('cover_reference', '') if mode in ('cover', 'full_cover') and not foreign_playback() else '', mode)
    if not state['playing'] or not CASELIGHTS_ENABLED:
        pulse_until = None
    elif track_changed:
        pulse_until = time.ticks_add(time.ticks_ms(), 6000)
    new_visual = (state.get('title'), state.get('artist'), state.get('album'),
                  state.get('source'), state.get('playing'), state.get('duration'),
                  state.get('display_mode'), cover_ref, id(cover))
    if new_visual != previous_visual:
        # Immediate first frame for new track/artwork, not up to 1s later.
        last_draw = None


def update_cover(reference, mode='cover'):
    global cover, cover_ref, cover_attempt, cover_variant
    if not isinstance(reference, str):
        reference = ''
    if reference != cover_ref or mode != cover_variant:
        cover, cover_ref, cover_attempt, cover_variant = None, reference, None, mode
    now = time.ticks_ms()
    if not reference or cover is not None:
        return
    if cover_attempt is not None and time.ticks_diff(now, cover_attempt) < 60000:
        return
    cover_attempt = now
    data = request('/api/tufty/music/cover?size=full' if mode == 'full_cover' else '/api/tufty/music/cover')
    http_ms = time.ticks_diff(time.ticks_ms(), now)
    if not isinstance(data, dict) or data.get('cover_reference') != reference or not data.get('jpeg'):
        print('CURNT cover:', mode, 'HTTP', http_ms, 'ms; no matching image')
        return
    decode_ms = 0
    image_ms = 0
    try:
        import binascii
        import gc
        encoded = data['jpeg']
        del data
        decode_started = time.ticks_ms()
        jpeg = binascii.a2b_base64(encoded)
        del encoded
        gc.collect()  # Free response/JSON buffers before large image allocation.
        decode_ms = time.ticks_diff(time.ticks_ms(), decode_started)
        load_started = time.ticks_ms()
        cover = image.load(jpeg, 320 if mode == 'full_cover' else 125,
                           240 if mode == 'full_cover' else 125)
        image_ms = time.ticks_diff(time.ticks_ms(), load_started)
        del jpeg
    except Exception:
        cover = None  # In full mode the existing text layout remains usable.
    # Once per track/attempt, not per frame. Quantifies any remaining LED stall.
    print('CURNT cover:', mode, 'HTTP', http_ms, 'ms; decode', decode_ms,
          'ms; image', image_ms, 'ms')


def flush_feedback():
    # Use the same documented, working no-argument display transfer as the
    # main render loop. Never silently swallow a failed pre-command transfer.
    draw_player_frame()
    display.update()


def command(action, value=None, **target):
    global status, command_poll_start, command_poll_index, notice, notice_at, index, last_draw, page, player_feedback, menu_message, media_start
    if not SERVER_URL:
        status = curnt_ui.tr('Demo: kein Master', 'Demo: no master')
        return
    payload = {"action": action, "scoped": True}
    if action == "dock":
        payload["uid"] = value
    elif value is not None:
        payload["value"] = value
    if action in ('play','pause','toggle','previous','next','shuffle','repeat','volume','resume_episode'):
        payload['expected_source'] = state.get('source')
        payload['audio_source'] = state.get('audio_source')
    ui_label=target.pop('_ui_label',None)
    payload.update(target)
    starting=action in ('play_media','play_playlist','resume_episode')
    if starting:
        if media_start and not media_start.get('error'):return
        dest=target.get('source') or state.get('selected_target') or state.get('source')
        media_start={'id':str(value or ''),'label':ui_label or state.get('title') or 'Music','target':dest,
                     'scope':state.get('account_scope'),'track':state.get('track_id'),'source':state.get('source'),
                     'context':state.get('spotify_context_uri'),'playing':state.get('playing'),'position':state.get('position'),
                     'restart':bool(target.get('from_start') or target.get('restart')),'confirmed':False,
                     'time':time.ticks_ms(),'timeout':95000,'error':None}
        page,index,last_draw='player',0,None
    if state.get('audio_source')=='radio' and action in ('takeover','join','leave','select_source','group_join','group_leave'):
        payload.update(audio_source='radio',radio_station_id=state.get('radio_station_id') or state.get('track_id'),expected_source=state.get('selected_target'))
    if action in ("join","leave") or (action=='takeover' and state.get('audio_source')=='radio'):
        payload["expected_source"]=state.get("selected_target")
        payload["source"]=state.get("actual_source") or state.get("source")
        state["raumfeld_job"]="pending";state['radio_job_action']=action if state.get('audio_source')=='radio' else None;last_draw=None;page="player"
    feedback_action = action in ('play','pause','next','previous') and page == 'player' and not home_view()
    if feedback_action:
        if player_feedback is not None:
            return
        player_feedback = (action,state.get('source'),state.get('track_id'),time.ticks_ms(),state.get('position'))
        last_draw = None
    # Automatic docking synchronisation is not a user gesture.
    user_action = action not in ('dock','undock','release_dock') or target.get('observe_only') is False
    if user_action:
        notice = curnt_ui.tr('Wird ausgeführt …','Working …')
        notice_at = time.ticks_ms()
        if page != 'player':menu_message = notice
        flush_feedback()
        last_draw = None
    result = request("/api/tufty/music/command", payload)
    if user_action and page != 'player':menu_message = ''
    if (action in ("join","leave") or (action=="takeover" and state.get("audio_source")=="radio")) and not (isinstance(result,dict) and result.get("ok") is True):state["raumfeld_job"]="failed"
    accepted = isinstance(result, dict) and result.get('ok') is True
    rejected = isinstance(result, dict) and result.get('outcome') == 'rejected'
    if starting and media_start:
        if rejected:media_start['error']=curnt_ui.tr('Wiedergabe abgelehnt','Playback rejected')
        else:
            media_start['confirmed']=bool(accepted and result.get('confirmed'))
            media_start['time']=time.ticks_ms()
            media_start['timeout']=150000 if accepted and result.get('speaker_start')=='pending' else 35000
        last_draw=None
    if feedback_action and rejected:
        player_feedback = None
        last_draw = None
    status = (curnt_ui.tr('Status wird geprüft …','Checking status …') if accepted else
              curnt_ui.tr('Befehl abgelehnt','Command rejected') if rejected else
              curnt_ui.tr('Bestätigung ausstehend','Confirmation pending') if feedback_action else 'Bestätigung fehlt')
    if rejected and result.get('error_code')=='spotify_playing_elsewhere':
        status=curnt_ui.tr('Spotify läuft in anderem Raum','Spotify playing in another room')
    if rejected and result.get('error_code')=='spotify_connect_grant_required':
        status=curnt_ui.tr('Connect im Master freigeben','Enable Connect on Master')
    if accepted:
        # Only an acknowledged physical dock transfer owns this transition.
        # The provider's read cache can still show the previous room. Do not
        # offer takeover (or controls against that stale source) in that gap.
        if action == 'dock' and result.get('action') == 'transfer' and result.get('target') and target.get('observe_only') is not True:
            state['pending_dock_transfer'] = (result['target'], time.ticks_ms())
            last_draw = None
            index = 0
        elif action in ('dock', 'release_dock', 'select_source', 'play_media', 'play_playlist', 'takeover') and not (
                action == 'dock' and target.get('observe_only') is True and
                state.get('pending_dock_transfer') and result.get('target') == state['pending_dock_transfer'][0]):
            if state.pop('pending_dock_transfer', None):
                last_draw = None
        if action == 'release_dock':
            state['selected_target'] = result.get('target')
        elif action == 'dock' and result.get('target'):
            if state.get('selected_target') != result['target'] and page == 'player':
                index = 0
                last_draw = None
            state['selected_target'] = result['target']
        elif action == 'dock' and 'selected_target' in result:
            state['selected_target']=result['selected_target']
        elif action == 'select_source':
            _dock_context.manual('music')
            state['selected_target'] = value
        elif action in ('play_media','play_playlist') and target.get('source'):
            if target.get('nfc_auto') is not True: _dock_context.manual('music')
            state['selected_target'] = target['source']
    # NFC tags can be present as soon as the Music Remote opens. A successful
    # automatic dock/undock report is internal synchronization, not feedback to
    # a button press. Do not mask the idle onboarding labels with the generic
    # command-status notice. Still surface failures to the user.
    if accepted and action in ('dock', 'undock', 'release_dock'):
        notice, notice_at = '', None
    else:
        notice, notice_at = status, time.ticks_ms()
    # Even without acknowledgement the command might have been executed.
    # Refresh the cache, never submit a second control request automatically.
    if not rejected:
        command_poll_start = time.ticks_ms()
        command_poll_index = 0
    return result if accepted else None


# Drawing uses the documented Badgeware 3.x vector font / shape API.
BG = color.rgb(18, 18, 18)
PANEL = color.rgb(40, 40, 40)
GREEN = color.rgb(30, 215, 96)
MUTED = color.rgb(174, 174, 174)
WHITE = color.rgb(255, 255, 255)
RED = color.rgb(235, 95, 95)
BLACK = color.rgb(0, 0, 0)
_FULL_COVER_OVERLAY = False
# Use real Sora outlines when the converted Alright Fonts file is installed.
# PicoVector cannot read Sora's TTF directly. Keep the previous vector font as
# fallback so the app still boots if the optional .af resource is missing.
UI_FONT_NAME = 'Sora'
try:
    UI_FONT = font.load('/system/assets/fonts/CURNT-Sora-Medium.af')
    VECTOR_FONT = True
except (OSError, ValueError, RuntimeError):
    UI_FONT_NAME = curnt_ui.tr('MonaSans (Sora fehlt)', 'MonaSans (Sora missing)')
    try:
        UI_FONT = font.load('/system/assets/fonts/MonaSans-Medium.af')
        VECTOR_FONT = True
    except (OSError, ValueError, RuntimeError):
        UI_FONT_NAME = curnt_ui.tr('Badgeware-Standardschrift', 'Badgeware default font')
        UI_FONT = font.smart
        VECTOR_FONT = False


def overlay_text(value, bounds, size, align, ink, point=None):
    """Draw text with a tight four-direction 1px shadow when on artwork."""
    value = str(value)
    scale = size if VECTOR_FONT else 1
    if _FULL_COVER_OVERLAY:
        screen.pen = BLACK
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            if point is None:
                screen.text(value, rect(bounds[0] + dx, bounds[1] + dy,
                                        bounds[2], bounds[3]), scale, align=align)
            else:
                screen.text(value, point[0] + dx, point[1] + dy, scale)
    screen.pen = ink
    if point is None:
        screen.text(value, rect(*bounds), scale, align=align)
    else:
        screen.text(value, point[0], point[1], scale)


def fill(x, y, w, h, ink):
    if w > 0 and h > 0:
        screen.pen = ink
        screen.shape(shape.rectangle(x, y, w, h))


def disc(x, y, r, ink):
    screen.pen = ink
    screen.shape(shape.circle(x, y, r))


def label(value, x, y, w, h, size=12, ink=WHITE):
    screen.font = UI_FONT
    screen.pen = ink
    # Point form avoids wrapping in tight rects; explicit clipping protects
    # neighbouring elements, including glyph descenders and scrolling text.
    old_clip = screen.clip
    screen.clip = rect(max(0,x-2), max(0,y-2), min(320,x+w+2)-max(0,x-2), min(240,y+h+2)-max(0,y-2))
    try:
        overlay_text(value, None, size, None, ink, point=(x, y))
    finally:
        screen.clip = old_clip


def center_label(value, cx, y, h, size, ink=WHITE):
    screen.font = UI_FONT
    width = screen.measure_text(value, size if VECTOR_FONT else 1)[0]
    label(value, max(0, int(cx-width/2)), y, min(320, int(width)+8), h, size, ink)


def marquee(value, x, y, w, h, size, now, ink=WHITE, row_center=None, centered=False):
    value = str(value or '').replace('\n',' ')
    screen.font = UI_FONT
    width = screen.measure_text(value, size if VECTOR_FONT else 1)[0]
    distance = max(0, width-w+2) if width > w else 0
    # Pixel-based scrolling, with a short hold at each endpoint. Clip instead
    # of wrapping/re-measuring substrings so glyphs stay on the same baseline.
    offset = 0
    if distance and now:
        travel = int(distance*1000/28)
        phase = now % (travel*2+2000)
        if phase > 1000+travel:
            offset = max(0,distance-int(max(0,phase-2000-travel)*28/1000))
        elif phase > 1000:
            offset = min(distance,int((phase-1000)*28/1000))
    inset = max(0, int((w-width)/2)) if centered and not distance else 0
    old_clip = screen.clip
    screen.clip = rect(x,y,w,h)
    screen.pen = ink
    try:
        if row_center is None:
            overlay_text(value, None, size, None, ink, point=(x+inset-int(offset), y))
        else:
            # Keep the clip tied to the row. Give the string its full width
            # so horizontal scrolling never causes a second wrapped line.
            overlay_text(value, (x-int(offset), row_center-h//2-(ROW_OPTICAL_LIFT if VECTOR_FONT else 0), max(w,int(width+.9999)+2), h), size, (image.LEFT,image.MIDDLE), ink)
    finally:
        screen.clip = old_clip


def triangle(x, y, w, h, left=False, ink=WHITE):
    points = [vec2(x+w,y), vec2(x,y+h/2), vec2(x+w,y+h)] if left else [vec2(x,y), vec2(x+w,y+h/2), vec2(x,y+h)]
    screen.pen = ink
    screen.shape(shape.custom(points))


def rounded(x,y,w,h,r,ink):
    if w > 0 and h > 0:
        screen.pen = ink
        screen.shape(shape.rounded_rectangle(x,y,w,h,int(min(r,w/2,h/2))))


def text_layout(field, value, width, height, max_size, min_size, max_rows):
    """Largest fitting word-wrapped layout; overflow at minimum scrolls."""
    value = ' '.join(str(value or '').split())
    key = (value, width, height, max_size, min_size, max_rows, VECTOR_FONT)
    cached = text_layout_cache.get(field)
    if cached and cached[0] == key:
        return cached[1]
    screen.font = UI_FONT
    def measure(text, size):
        return screen.measure_text(text, size if VECTOR_FONT else 1)[0]
    for size in range(max_size if VECTOR_FONT else min_size, min_size-1, -1):
        step = size + 4
        if step > height and size > min_size:
            continue
        rows_allowed = max(1, min(max_rows, height // step))
        words = value.split(' ')
        rows = []
        while words and len(rows) < rows_allowed:
            line = words.pop(0)
            if len(rows) == rows_allowed-1:
                line = ' '.join([line] + words)
                words = []
            else:
                while words and measure(line+' '+words[0],size) <= width-2:
                    line += ' '+words.pop(0)
            rows.append(line)
        result = (size, tuple(rows), step)
        if all(measure(line,size) <= width-2 for line in rows):
            break
    text_layout_cache[field] = (key, result)
    return result


def draw_metadata(field, value, x, y, w, h, max_size, min_size, rows, now, ink=WHITE, centered=False):
    size, lines, step = text_layout(field, value, w, h, max_size, min_size, rows)
    for i, line in enumerate(lines):
        line_width = min(w, int(screen.measure_text(line, size if VECTOR_FONT else 1)[0]+.9999)+8) if centered else w
        line_x = x+(w-line_width)//2 if centered else x
        marquee(line, line_x, y+i*step, line_width, min(step,h-i*step), size, now, ink, centered=centered)
    return len(lines)*step


def battery_state(now):
    # Read local hardware only. Cache samples to avoid ADC reads every frame.
    global battery_sample_at, battery_percent, battery_charging
    if battery_sample_at is None or time.ticks_diff(now, battery_sample_at) >= 5000:
        battery_sample_at = now
        battery_percent, battery_charging = None, None
        try:
            value = badge.battery_level()
            if isinstance(value, (int, float)) and 0 <= value <= 100:
                battery_percent = int(value)
        except Exception:
            pass
        try:
            battery_charging = bool(badge.is_charging())
        except Exception:
            pass
    return battery_percent, battery_charging


def draw_aligned(value, x, y, w, h, size, ink=WHITE, right=False):
    """Use Badgeware's own vertical alignment rather than a guessed baseline."""
    screen.font = UI_FONT
    screen.pen = ink
    old_clip = screen.clip
    bounds = rect(x, y, w, h)
    screen.clip = bounds
    try:
        overlay_text(value, (x, y, w, h), size,
                     (image.RIGHT if right else image.LEFT, image.MIDDLE), ink)
    finally:
        screen.clip = old_clip


def row_text_bounds(x, cy, w, h):
    # Line-box alignment is not ink alignment. Calibrate once for MonaSans;
    # leave the bitmap fallback's independent font metrics untouched.
    return rect(x,cy-h//2-(ROW_OPTICAL_LIFT if VECTOR_FONT else 0),w,h)


def draw_time(value, x, cy, w, size, right=False, centered=False):
    screen.font = UI_FONT
    screen.pen = MUTED
    old_clip = screen.clip
    screen.clip = rect(x,cy-12,w,24)
    try:
        # Both fields use the same bar center; use a separate calibration for
        # digits/colon rather than the optical lift of mixed-case menu labels.
        overlay_text(value, (x, cy-12-(TIME_OPTICAL_LIFT if VECTOR_FONT else 0), w, 24), size,
                     (image.CENTER if centered else image.RIGHT if right else image.LEFT,image.MIDDLE), MUTED)
    finally:
        screen.clip = old_clip


def menu_geometry(has_subtitle):
    # Center the fixed six-row viewport in the free space. A loading/error
    # message or selected media subtitle reserves its own line when present.
    top = 68 if has_subtitle else 51
    height = MENU_ROWS*MENU_ROW_H
    return top+(MENU_FOOTER_Y-top-height)//2, height


def progress_geometry(duration):
    right = elapsed_text(duration)
    screen.font = UI_FONT
    size = 13
    # Reserve the widest possible time of this length, for the whole track.
    # Never recompute geometry from changing proportional digits.
    minutes = max(1, len(right.split(':')[0]))
    key = (minutes, VECTOR_FONT)
    cached = text_layout_cache.get('progress_geometry')
    if cached and cached[0] == key:
        return cached[1]
    while True:
        scale = size if VECTOR_FONT else 1
        widest = max(screen.measure_text(str(i), scale)[0] for i in range(10))
        slot = int(max((minutes+2)*widest + screen.measure_text(':', scale)[0], screen.measure_text('--:--', scale)[0])+2.9999)
        if slot <= 110 or size <= 8 or not VECTOR_FONT:
            break
        size -= 1
    cy = 190
    # The text API reports the actual font layout height, not a point-size guess.
    # Keep the pill and the thumb on the same centre line, with the thumb
    # one pixel larger than the pill radius.
    bar_h = min(14, max(8, int(screen.measure_text('0:00', scale)[1])))
    bar_h -= bar_h % 2
    r = bar_h//2+1
    bar_x = 10 + slot + 6
    end_x = 310 - slot - 6
    result = (cy,bar_h,r,bar_x,end_x,slot,size)
    text_layout_cache['progress_geometry'] = (key,result)
    return result


def draw_progress(pos, duration, geometry=None):
    if state.get('audio_source')=='radio':return
    left, right = elapsed_text(pos), elapsed_text(duration)
    cy,bar_h,r,bar_x,end_x,slot,size = geometry or progress_geometry(duration)
    width = end_x-bar_x
    draw_time(left,0,cy,bar_x,size,centered=True)
    draw_time(right,310-slot,cy,slot,size,True)
    if width >= 2*r:
        if _FULL_COVER_OVERLAY:
            rounded(bar_x-2,cy-bar_h//2-2,width+4,bar_h+4,bar_h//2+2,BLACK)
        fraction = 0
        if isinstance(duration,(int,float)) and duration > 0 and isinstance(pos,(int,float)):
            fraction = max(0,min(1,pos/duration))
        if curnt_ui.orbit.spec is not None:
            curnt_ui.orbit.meter(screen,shape,color,bar_x,cy-bar_h//2,width,bar_h,fraction,'music')
            return
        # Thumb and filled segment use exactly the same travel interval.
        thumb = bar_x+r+int((width-2*r)*fraction+.5)
        rounded(bar_x,cy-bar_h//2,width,bar_h,bar_h//2,PANEL)
        if fraction > 0:
            filled = width if fraction >= 1 else thumb-bar_x
            rounded(bar_x,cy-bar_h//2,filled,bar_h,bar_h//2,GREEN)
        if _FULL_COVER_OVERLAY:
            disc(thumb,cy,r+2,BLACK)
        disc(thumb,cy,r,WHITE)


def draw_room(now, show_notice, geometry):
    # Independent row centered between cover bottom (155) and progress thumb.
    room = state['source'] or curnt_ui.tr('Kein Wiedergabeziel', 'No playback target')
    if state.get('resume_episode'):
        room += curnt_ui.tr(' · Fortsetzen', ' · Resume')
    if show_notice or not connected:
        message = notice if show_notice else status
        if message == 'Bestätigung fehlt': message = curnt_ui.tr('Bestätigung fehlt', 'Confirmation missing')
        ink = RED if show_notice and ('fehl' in notice or 'failed' in notice or 'missing' in notice) else MUTED
        screen.font = UI_FONT
        width = min(300,int(screen.measure_text(message,12 if VECTOR_FONT else 1)[0]+.9999)+2)
        marquee(message,(320-width)//2,160,width,19,12,now,ink)
        return
    screen.font = UI_FONT
    size = 14
    available = 176  # reserve both mode-icon columns
    if VECTOR_FONT:
        while size > 10 and screen.measure_text(room,size)[0] > available-19:
            size -= 1
    width = min(available-19,int(screen.measure_text(room,size if VECTOR_FONT else 1)[0]+.9999)+2)
    x = (320-width-16)//2
    cy = (155 + geometry[0] - geometry[2]) // 2
    draw_mode_icons(cy)
    fill(x,cy-7,10,15,GREEN)
    disc(x+5,cy+3,3,BG)
    disc(x+5,cy-3,1,BG)
    # Same visual center for text and speaker; overflow remains a marquee.
    if screen.measure_text(room,size if VECTOR_FONT else 1)[0] <= width-2:
        draw_aligned(room,x+16,cy-10,width,20,size,GREEN)
    else:
        marquee(room,x+16,cy-9,width,18,size,now,GREEN)


def stroke_segment(x1,y1,x2,y2,ink):
    dx,dy=x2-x1,y2-y1
    length=math.sqrt(dx*dx+dy*dy)
    if not length: return
    ox,oy=-dy/length,dx/length
    screen.pen=ink
    screen.shape(shape.custom([vec2(x1+ox,y1+oy),vec2(x2+ox,y2+oy),vec2(x2-ox,y2-oy),vec2(x1-ox,y1-oy)]))


def draw_mode_icons(cy):
    # Repeat above A; shuffle above C. Grey means off, green means active.
    repeat=state.get('repeat')
    if repeat in ('off','context','track'):
        x=CONTROL_A_X; ink=GREEN if repeat!='off' else MUTED
        # Two opposing bent arrows; equal open heads and centered track badge.
        for a,b,c,d in ((-10,-1,-10,-4),(-10,-4,-7,-7),(-7,-7,9,-7),
                        (5,-11,9,-7),(9,-7,5,-3),
                        (10,1,10,4),(10,4,7,7),(7,7,-9,7),
                        (-5,3,-9,7),(-9,7,-5,11)):
            stroke_segment(x+a,cy+b,x+c,cy+d,ink)
        if repeat=='track':
            draw_aligned('1',x-4,cy-6,8,12,9,ink)
    shuffle=state.get('shuffle')
    if type(shuffle) is bool:
        x=CONTROL_C_X-11; ink=GREEN if shuffle else MUTED
        for a,b,c,d in ((0,-6,5,-6),(5,-6,17,6),(17,6,20,6),(0,6,5,6),(5,6,17,-6),(17,-6,20,-6)):
            stroke_segment(x+a,cy+b,x+c,cy+d,ink)
        triangle(x+17,cy-10,6,8,False,ink)
        triangle(x+17,cy+2,6,8,False,ink)


def draw_volume():
    draw_aligned(curnt_ui.tr('Lautstärke', 'Volume'),10,30,300,28,21)
    draw_aligned(volume_source or '',10,62,300,24,14,MUTED)
    draw_aligned('%d%%' % volume_pending,10,85,300,52,36,GREEN)
    if curnt_ui.orbit.spec is not None:
        curnt_ui.orbit.meter(screen,shape,color,20,148,280,14,volume_pending/100,'music',True)
    else:
        rounded(20,148,280,14,7,PANEL)
        if volume_pending:rounded(20,148,int(280*volume_pending/100),14,7,GREEN)
    if state.get('group_speakers'):
        draw_aligned(curnt_ui.tr('↑↓ Lautsprecher','↑↓ Speakers'),10,172,300,30,14,GREEN)
    center_label('A -2%',CONTROL_A_X,218,20,14)
    center_label('B OK' if volume_pending!=volume_initial else curnt_ui.tr('B Zurück', 'B Back'),CONTROL_B_X,218,20,14,GREEN)
    center_label('C +2%',CONTROL_C_X,218,20,14)


def draw_text_content(now):
    key = (state['title'], state['artist'], state['album'], VECTOR_FONT)
    cached = text_layout_cache.get('text_content_plan')
    if cached and cached[0] == key:
        blocks, total = cached[1]
    else:
        specs = [('title',state['title'] or curnt_ui.tr('Keine Wiedergabe', 'No playback'),66,32,18,3,WHITE),
                 ('artist',state['artist'],44,24,16,2,WHITE),
                 ('album',state['album'],40,22,14,2,MUTED)]
        blocks = []
        for field,value,h,max_size,min_size,rows,ink in specs:
            if value:
                blocks.append([field,value,h,max_size,min_size,rows,ink])
        def used_height(block):
            field,value,h,max_size,min_size,rows,ink = block
            size, lines, step = text_layout(field,value,300,h,max_size,min_size,rows)
            return len(lines)*step
        gap = 3
        total = sum(used_height(block) for block in blocks)+gap*max(0,len(blocks)-1)
        while total > 125:
            # Reduce a field's allowed height one pixel at a time, starting
            # from the lowest-priority metadata. Guaranteed to terminate:
            # the three minimum single-line heights total only 60 pixels.
            for block in reversed(blocks):
                if block[2] > block[4]+4:
                    block[2] -= 1
                    break
            total = sum(used_height(block) for block in blocks)+gap*max(0,len(blocks)-1)
        text_layout_cache['text_content_plan'] = (key,(blocks,total))
    y = 30+(125-total)//2
    for field,value,h,max_size,min_size,rows,ink in blocks:
        y += draw_metadata(field,value,10,y,300,h,max_size,min_size,rows,now,ink,True)+3


def draw_splash(message):
    curnt_ui.splash(screen,image,rect,shape,color,UI_FONT,VECTOR_FONT,message,app="music")


def foreign_playback():
    target = state.get('selected_target')
    return bool(connected and target and state.get('source') and target != state['source'])


def takeover_available():
    return (state.get('audio_source')!='radio' or state.get('radio_can_takeover') is True) and not state.get('pending_dock_transfer') and foreign_playback() and state.get('playing') is True and state.get('selected_target') in state.get('sources',[])


def home_actions():
    a=[('choose',curnt_ui.tr('Musik auswählen','Choose music'))]
    if takeover_available():a.append(('takeover',curnt_ui.tr('Musik übernehmen','Take over music')))
    if connected and state.get('raumfeld_action')=='join':a.append(('join',curnt_ui.tr('Wiedergabe beitreten','Join playback')))
    return a

def home_view():
    if state.get('speaker_start')=='pending':return True
    if state.get('raumfeld_job')=='pending':return True
    if state.get('pending_dock_transfer') or foreign_playback():
        return True
    # Keep paused/playing/explicitly resumable media and error states visible.
    if not connected or state.get('playing') or state.get('resume_episode'):
        return False
    playback = state.get('ha_state')
    if playback in ('paused', 'playing', 'buffering', 'unavailable', 'unknown'):
        return False
    return playback in ('idle', 'off', 'standby') or not (state.get('track_id') or state.get('title'))


# Layout axes for the physical controls. Preserve the shared global
# key calibration; the idle decorations have their own optical centres.
UPPER_BUTTON_PHYSICAL_Y = 75
IDLE_A_HINT_X = CONTROL_A_X + 7
IDLE_B_HINT_X = CONTROL_B_X
IDLE_C_HINT_X = CONTROL_C_X - 7


def draw_chevron(cx, tip_y, half_width=16, shoulder_y=None, arm=15, ink=GREEN):
    """A restrained, centred V callout above a physical bottom key."""
    if shoulder_y is None:
        shoulder_y = tip_y - 17
    # Four straight strokes; symmetric and fully inside the LCD.
    stroke_segment(cx-half_width-arm, shoulder_y, cx-half_width, shoulder_y, ink)
    stroke_segment(cx-half_width, shoulder_y, cx, tip_y, ink)
    stroke_segment(cx, tip_y, cx+half_width, shoulder_y, ink)
    stroke_segment(cx+half_width, shoulder_y, cx+half_width+arm, shoulder_y, ink)


def draw_media_hint():
    # Keep the helper near the upper-right arrow. The text now ends 8 px before
    # the chevron instead of floating too far away from it.
    draw_aligned(curnt_ui.tr('Musik auswählen', 'Choose music'), 153, UPPER_BUTTON_PHYSICAL_Y-14, 138, 22, 12, WHITE, right=True)
    stroke_segment(299, UPPER_BUTTON_PHYSICAL_Y-9,
                   309, UPPER_BUTTON_PHYSICAL_Y, GREEN)
    stroke_segment(309, UPPER_BUTTON_PHYSICAL_Y,
                   299, UPPER_BUTTON_PHYSICAL_Y+9, GREEN)


def draw_key_hint(value, cx, y, h, size, slot_width=100):
    """Centre the label on the same single axis as the arrow and the key."""
    x = max(0, min(320-slot_width, cx-slot_width//2))
    screen.font = UI_FONT
    screen.pen = WHITE
    bounds = rect(x, y, slot_width, h)
    # The centre hint is longer than Repeat/Shuffle. Match their font size
    # whenever possible, but never let glyphs be cut by the clip rectangle.
    if VECTOR_FONT:
        while size > 10 and screen.measure_text(str(value), size)[0] > slot_width-4:
            size -= 1
    old_clip = screen.clip
    screen.clip = bounds
    try:
        screen.text(str(value), bounds, size if VECTOR_FONT else 1,
                    align=(image.CENTER, image.MIDDLE))
    finally:
        screen.clip = old_clip


def draw_idle_controls():
    # White labels sit over all three long-press helpers; green chevron tips
    # match the measured button centres. No curves or detached heads. Only
    # displayed while idle.
    # Centre BOTH the words and the pointer around the same key coordinate.
    # Text rectangles were formerly LEFT/RIGHT aligned and drifted from the
    # actual calibrated button centres as font sizes changed.
    draw_key_hint('Repeat', IDLE_A_HINT_X, 176, 20, 16)
    draw_key_hint(curnt_ui.tr('A halten', 'Hold A'), IDLE_A_HINT_X, 194, 19, 12)
    draw_chevron(IDLE_A_HINT_X, 233, half_width=14, shoulder_y=217, arm=16)

    # Keep B's two text rows and chevron on the exact same optical baselines
    # as A/C. "Raum wechseln" simply needs a wider clip box at the same size.
    draw_key_hint(curnt_ui.tr('Raum wechseln', 'Switch room'), IDLE_B_HINT_X, 176, 20, 16, slot_width=128)
    draw_key_hint(curnt_ui.tr('B halten', 'Hold B'), IDLE_B_HINT_X, 194, 19, 12)
    draw_chevron(IDLE_B_HINT_X, 233, half_width=14, shoulder_y=217, arm=16)

    draw_key_hint('Shuffle', IDLE_C_HINT_X, 176, 20, 16)
    draw_key_hint(curnt_ui.tr('C halten', 'Hold C'), IDLE_C_HINT_X, 194, 19, 12)
    draw_chevron(IDLE_C_HINT_X, 233, half_width=14, shoulder_y=217, arm=16)


def join_reason_text():
    reasons={
        'checking':('Multiroom wird geprüft …','Checking multiroom …'),
        'busy':('Gruppenwechsel läuft','Changing group'),
        'unreachable':('Raumfeld nicht erreichbar','Raumfeld unavailable'),
        'ambiguous':('Raumzuordnung mehrdeutig','Ambiguous room mapping'),
        'other_playback':('Anderer Raum aktiv oder unklar','Other playback active or unknown'),
        'native_zone_busy':('Raumfeld-Zone belegt oder unklar','Native zone busy or unknown'),
        'group_unavailable':('Beitritt derzeit nicht möglich','Cannot join right now'),
        'room_unknown':('Raum nicht erkannt','Room not found')}
    msg=reasons.get(state.get('raumfeld_reason'))
    return curnt_ui.tr(*msg) if msg else ''

def draw_home(now):
    if state.get('speaker_start')=='pending':
        draw_key_hint(curnt_ui.tr('Lautsprecher startet …','Starting speaker …'),160,102,35,18,slot_width=300)
        return
    if state.get('raumfeld_job')=='pending':
        draw_key_hint(curnt_ui.tr('Musik wird übernommen …','Transferring playback …') if state.get('radio_job_action')=='takeover' else curnt_ui.tr('Gruppe wird geändert …','Changing group …'),160,102,35,18,slot_width=300)
        return
    pending = state.get('pending_dock_transfer')
    if pending:
        draw_key_hint(curnt_ui.tr('Raum wird gewechselt …', 'Switching room …'),160,102,25,16,slot_width=300)
        draw_key_hint(pending[0],160,138,22,14,slot_width=300)
        return
    if takeover_available() and state.get('raumfeld_action')!='join':
        draw_key_hint(state.get('selected_target',''),160,30,23,14,slot_width=300)
        for i, title in enumerate((curnt_ui.tr('Musik auswählen', 'Choose music'),curnt_ui.tr('Musik übernehmen', 'Take over music'))):
            y = 60 + i*65
            rounded(12,y,296,58,7,GREEN if min(index,1) == i else PANEL)
            if min(index,1) == i:
                rounded(14,y+2,292,54,6,BG)
            draw_key_hint(title,160,y+(4 if i else 15),25,18,slot_width=272)
            if i == 1:
                draw_metadata('takeover_source',curnt_ui.tr('Aus ', 'From ')+state.get('source',''),24,y+29,272,22,12,10,1,now,MUTED,True)
        center_label(curnt_ui.tr('Auswählen', 'Select'),CONTROL_B_X,218,20,13,GREEN)
        if notice_at is not None and time.ticks_diff(now,notice_at)<3500:
            label(curnt_ui.tr('Bestätigung fehlt','Confirmation missing') if notice=='Bestätigung fehlt' else notice,12,187,296,22,12,MUTED)
        elif join_reason_text():
            draw_metadata('join_reason',join_reason_text(),12,186,296,29,13,10,2,now,MUTED,True)
        return
    actions=home_actions()
    if len(actions)>1 or (foreign_playback() and join_reason_text()):
        draw_key_hint(state.get('selected_target','')+'  ·  '+state.get('source',''),160,30,23,13,slot_width=300)
        h=45 if len(actions)==3 else 58
        for i,(action,title) in enumerate(actions):
            y=58+i*(h+5)
            rounded(12,y,296,h,7,GREEN if min(index,len(actions)-1) == i else PANEL)
            if min(index,len(actions)-1)==i:rounded(14,y+2,292,h-4,6,BG)
            draw_key_hint(title,160,y+max(2,(h-25)//2),25,17,slot_width=272)
        center_label(curnt_ui.tr('Auswählen','Select'),CONTROL_B_X,218,20,13,GREEN)
        if len(actions)==1 and join_reason_text():
            draw_metadata('join_reason',join_reason_text(),12,135,296,48,15,12,2,now,MUTED,True)
        if state.get('raumfeld_job')=='failed' and notice_at is not None and time.ticks_diff(now,notice_at)<3500:
            label(curnt_ui.tr('Gruppenwechsel fehlgeschlagen','Group change failed'),12,202,296,16,11,RED)
        return
    if curnt_ui.orbit.spec is not None:
        o=curnt_ui.orbit;accent=o.pen(color,'','music');panel=o.pen(color,'panel')
        fill(12,40,296,88,panel);fill(12,40,4,88,accent)
        draw_metadata('home_title',curnt_ui.tr('Bereit für Musik.','Ready for music.'),22,52,276,36,26,16,1,now,WHITE,True)
        draw_key_hint(state.get('selected_target',''),160,91,26,15,slot_width=276)
        draw_key_hint(curnt_ui.tr('Hoch / Runter: Musik auswählen','Up / Down: Choose music'),160,140,26,13,slot_width=300)
        if notice_at is not None and time.ticks_diff(now,notice_at)<3500:
            draw_metadata('home_notice',notice,10,183,300,24,13,11,1,now,MUTED,True)
        o.footer(screen,image,rect,shape,color,UI_FONT,VECTOR_FONT,'music',('Repeat',curnt_ui.tr('Raum','Room'),'Shuffle'))
        return
    draw_media_hint()
    # Central cue stays clear of the two lower button explanations.
    disc(145,112,7,GREEN)
    disc(166,107,7,GREEN)
    fill(150,88,3,25,GREEN)
    fill(171,83,3,25,GREEN)
    screen.pen = GREEN
    screen.shape(shape.custom([vec2(150,88),vec2(174,82),vec2(174,88),vec2(150,94)]))
    draw_metadata('home_title',curnt_ui.tr('Bereit für Musik.', 'Ready for music.'),10,135,300,40,30,20,1,now,WHITE,True)
    if notice_at is not None and time.ticks_diff(now,notice_at) < 3500:
        draw_metadata('home_notice',curnt_ui.tr('Bestätigung fehlt','Confirmation missing') if notice=='Bestätigung fehlt' else notice,10,201,300,25,13,11,1,now,MUTED,True)
    else:
        draw_idle_controls()


def draw_cover_metadata(now):
    # Player view contains NO onboarding hints. The entire right column belongs
    # to actual track metadata, including long titles and album names.
    key=(state['title'],state['artist'],state['album'],VECTOR_FONT)
    cached=text_layout_cache.get('cover_content_plan')
    if cached and cached[0]==key:
        blocks,total=cached[1]
    else:
        specs=[('title',state['title'] or curnt_ui.tr('Keine Wiedergabe', 'No playback'),65,24,16,2,WHITE),
               ('artist',state['artist'],42,17,14,2,WHITE),
               ('album',state['album'],34,15,12,2,MUTED)]
        blocks=[list(b) for b in specs if b[1]]
        gap=3
        def height(b):
            name,value,limit,upper,lower,rows,ink=b
            _,lines,step=text_layout(name,value,164,limit,upper,lower,rows)
            return len(lines)*step
        total=sum(height(b) for b in blocks)+gap*max(0,len(blocks)-1)
        while total>125:
            for b in reversed(blocks):
                if b[2]>b[4]+4:
                    b[2]-=1
                    break
            else: break
            total=sum(height(b) for b in blocks)+gap*max(0,len(blocks)-1)
        text_layout_cache['cover_content_plan']=(key,(blocks,total))
    y=30+(125-total)//2
    for name,value,limit,upper,lower,rows,ink in blocks:
        y+=draw_metadata(name,value,146,y,164,limit,upper,lower,rows,now,curnt_ui.orbit.pen(color,'','music') if curnt_ui.orbit.rack() and name=='title' else ink)+3



def player_hourglass(x,y,ink):
    # Same filled silhouette as Presto, sized to the Tufty 34px disc.
    pts=((-7,-9),(7,-9),(7,-7),(6,-7),(5,-4),(1,0),
         (5,4),(6,7),(7,7),(7,9),(-7,9),(-7,7),
         (-6,7),(-5,4),(-1,0),(-5,-4),(-6,-7),(-7,-7))
    screen.pen=ink
    screen.shape(shape.custom([vec2(x+px,y+py) for px,py in pts]))


def draw_player_controls(full_background=False):
    """Draw bottom controls after progress, including the part in its refresh strip.

    In Full Cover, restoring y=155..204 also restores cover pixels over the
    upper edge of the play/pause disc. Redraw all controls after that strip,
    rather than shrinking the dynamic strip or repainting the full cover.
    """
    if curnt_ui.orbit.spec is not None:
        o=curnt_ui.orbit;panel=o.pen(color,'panel');accent=o.pen(color,'','music')
        if o.rack():
            o.rack_face(screen,shape,color,0,203,320,37)
            ink=color.rgb(48,54,48)
            fill(CONTROL_A_X-10,208,3,18,ink);triangle(CONTROL_A_X-6,208,16,18,True,ink)
            triangle(CONTROL_C_X-10,208,16,18,False,ink);fill(CONTROL_C_X+7,208,3,18,ink)
            action=player_feedback[0] if player_feedback else None
            if action in ('play','pause'):player_hourglass(CONTROL_B_X,217,ink)
            elif state['playing'] and state.get('audio_source')=='radio':fill(CONTROL_B_X-7,210,14,14,ink)
            elif state['playing']:
                rounded(CONTROL_B_X-6,208,4,18,1,ink);rounded(CONTROL_B_X+2,208,4,18,1,ink)
            else:triangle(CONTROL_B_X-5,208,13,18,False,ink)
            fill(CONTROL_B_X-10,232,20,5,ink);fill(CONTROL_B_X-9,233,18,3,accent if state['playing'] else o.pen(color,'track'))
            if action=='previous' or player_key==BUTTON_A:fill(CONTROL_A_X-9,232,18,2,accent)
            elif action=='next' or player_key==BUTTON_C:fill(CONTROL_C_X-9,232,18,2,accent)
            return
        else:
            fill(0,203,320,37,panel)
            fill(CONTROL_B_X-29,204,58,34,accent)
    elif full_background:
        # Dark outlines follow the actual controls; no opaque icon cards.
        fill(CONTROL_A_X-12, 206, 7, 22, BLACK)
        triangle(CONTROL_A_X-8, 206, 20, 22, True, BLACK)
        triangle(CONTROL_C_X-12, 206, 20, 22, False, BLACK)
        fill(CONTROL_C_X+5, 206, 7, 22, BLACK)
        disc(CONTROL_B_X, 217, 19, BLACK)
    fill(CONTROL_A_X-10, 208, 3, 18, WHITE)
    triangle(CONTROL_A_X-6, 208, 16, 18, True)
    feedback_action = player_feedback[0] if player_feedback else None
    disc(CONTROL_B_X, 217, 17, (accent if curnt_ui.orbit.spec is not None else GREEN) if player_key == BUTTON_B else WHITE)
    if feedback_action in ('play','pause'):
        player_hourglass(CONTROL_B_X,217,BG)
    elif state['playing'] and state.get('audio_source')=='radio':
        fill(CONTROL_B_X-7,210,14,14,BG)
    elif state['playing']:
        rounded(CONTROL_B_X-6, 208, 4, 18, 1, BG)
        rounded(CONTROL_B_X+2, 208, 4, 18, 1, BG)
    else:
        triangle(CONTROL_B_X-5, 208, 13, 18, False, BG)
    triangle(CONTROL_C_X-10, 208, 16, 18)
    fill(CONTROL_C_X+7, 208, 3, 18, WHITE)
    if feedback_action == 'previous' or player_key == BUTTON_A:
        fill(CONTROL_A_X-9,232,18,2,GREEN)
    elif feedback_action == 'next' or player_key == BUTTON_C:
        fill(CONTROL_C_X-9,232,18,2,GREEN)


def draw():
    global _FULL_COVER_OVERLAY, _full_cover_frame_key
    # A direct call (for example when entering the media menu) invalidates the
    # saved fullscreen player. Returning to it must paint the whole view once.
    _full_cover_frame_key = None
    screen.antialias = X2
    screen.pen = curnt_ui.orbit.pen(color,'background') if curnt_ui.orbit.spec is not None else BG
    screen.clear()
    full_background = (page == 'player' and media_start is None and not home_view() and
                       state.get('display_mode', 'cover') == 'full_cover')
    if full_background and cover is not None:
        try:
            if cover.width == 320 and cover.height == 240:
                screen.blit(cover, rect(0, 0, 320, 240))
        except (AttributeError, TypeError, ValueError, MemoryError):
            pass  # Fallback to the original readable dark text player.
    _FULL_COVER_OVERLAY = full_background
    now = time.ticks_ms()
    heading = str(MUSIC_SERVICE).upper() + ' REMOTE'
    curnt_ui.header(screen,image,rect,shape,color,badge,UI_FONT,VECTOR_FONT,
                    heading,connected,now,battery_state(now),show_divider=not full_background,context=state.get("source"))
    if page == 'player':
        if media_start:
            error=media_start.get('error')
            draw_metadata('pending',error or curnt_ui.tr('Wiedergabe wird gestartet …','Starting playback …'),10,48,300,51,19,15,2,now,RED if error else WHITE,True)
            draw_metadata('title',media_start['label'],12,105,296,60,21,16,2,now,WHITE,True)
            center_label(str(media_start.get('target') or ''),160,171,23,17,MUTED)
            if error:center_label(curnt_ui.tr('B · Zur Auswahl','B · Choose music'),160,205,22,15,MUTED)
            else:player_hourglass(160,193,MUTED)
            return
        if home_view():
            draw_home(now)
            return
        with_cover = state.get('display_mode', 'cover') == 'cover'
        if curnt_ui.orbit.rack() and not full_background:
            curnt_ui.orbit.rack_face(screen,shape,color,142 if with_cover else 5,25,173 if with_cover else 310,135,True)
        if with_cover:
            if curnt_ui.orbit.spec is not None:curnt_ui.orbit.image_frame(screen,shape,color,5,25,135,135,"music")
            fill(10, 30, 125, 125, PANEL)
            if cover is not None:
                try:
                    cw, ch = cover.width, cover.height
                    if 0 < cw <= 125 and 0 < ch <= 125:
                        screen.blit(cover, rect(10+(125-cw)//2, 30+(125-ch)//2, cw, ch))
                except (AttributeError, TypeError, ValueError):
                    pass
            else:
                disc(72, 86, 29, color.rgb(61,61,61))
                disc(72, 86, 8, PANEL)
                label(curnt_ui.tr('Kein Cover', 'No cover'), 34, 129, 100, 22, 13, MUTED)
            draw_cover_metadata(now)
        else:
            draw_text_content(now)
        show_notice = notice_at is not None and time.ticks_diff(now, notice_at) < 3500
        geometry = progress_geometry(state.get('duration'))
        draw_room(now, show_notice, geometry)
        draw_progress(current_position(now),state.get('duration'),geometry)
        draw_player_controls(full_background)
    elif page == 'volume':
        draw_volume()
    elif page == 'group':
        global group_visible
        rows=state.get('group_speakers') or []
        group_visible=(state.get('group_source'),[(r.get('target'),r.get('action')) for r in rows])
        draw_aligned(curnt_ui.tr('Lautsprecher','Speakers'),10,29,300,25,19)
        if state.get('group_job')=='pending':
            draw_aligned(curnt_ui.tr('Lautstärke wird geprüft','Checking volume') if state.get('group_action') in ('group_volume','group_level') else curnt_ui.tr('Gruppenwechsel läuft','Changing group'),10,83,300,65,16,GREEN)
        elif not rows:draw_aligned(curnt_ui.tr('Gruppe nicht bestätigt','Group not confirmed') if state.get('group_job')=='failed' else curnt_ui.tr('Keine Lautsprecher','No speakers'),10,83,300,65,16,MUTED)
        else:
            start=max(0,min(index-1,len(rows)-4))
            for i in range(start,min(len(rows),start+4)):
                r=rows[i];y=65+(i-start)*32
                selected=i==index
                if selected:rounded(10,y,300,29,4,GREEN)
                name=('✓ ' if r.get('member') else '+ ' if r.get('action')=='join' else '– ')+r.get('name','')
                marquee(name,16,y,288,29,14,now if selected else 0,BG if selected else WHITE,row_center=y+14)
        center_label(curnt_ui.tr('A Zurück','A Back'),CONTROL_A_X,218,20,14)
        center_label(curnt_ui.tr('B Ändern','B Change'),CONTROL_B_X,218,20,14,GREEN)
    else:
        items = room_choices if page in ('sources', 'transfer') else state.get('episodes', []) if page == 'episodes' else state['library_items']
        category = state.get('menu_category', 'playlists')
        label(curnt_ui.tr('Player wechseln', 'Switch player') if page == 'transfer' and state.get('audio_source')=='music_assistant' else curnt_ui.tr('Raum wechseln', 'Switch room') if page == 'transfer' else curnt_ui.tr('Raum auswählen', 'Choose room') if page == 'sources' else curnt_ui.tr('Podcastfolgen', 'Episodes') if page == 'episodes' else media_label(category), 10, 27, 246, 24, 17)
        if items:
            label('%d/%d' % (index+1, len(items)), 258, 30, 52, 20, 13, MUTED)
        if menu_message:
            marquee(menu_message, 10, 49, 300, 19, 13, now, RED)
        elif page == 'transfer':
            marquee(curnt_ui.tr('Aktuell: ', 'Current: ') + (state['source'] or '–'), 10, 49, 300, 19, 13, now, MUTED)
        elif page == 'sources' and selected_media:
            marquee(selected_media.get('name',''), 10, 49, 300, 19, 13, now, MUTED)
        subtitle = bool(menu_message or page == 'transfer' or (page == 'sources' and selected_media))
        viewport_y, viewport_h = menu_geometry(subtitle)
        start = max(0, min(index-2, len(items)-MENU_ROWS))
        if not items and not menu_message:
            label(curnt_ui.tr('Keine Einträge', 'No entries'), 10, viewport_y+48, 300, 40, 13, MUTED)
        for i in range(start, min(len(items), start+MENU_ROWS)):
            item = items[i]
            name = item.get('name','?') if isinstance(item,dict) else str(item)
            y = viewport_y+(i-start)*MENU_ROW_H
            cy = y+MENU_ROW_H//2
            selected = i == index
            if selected:
                rounded(10, y+1, 296, MENU_ROW_H-2, 4, GREEN)
            marquee(name, 17, y+1, 278, MENU_ROW_H-2, 14,
                    now if selected else 0, BG if selected else WHITE, row_center=cy)
        if len(items) > MENU_ROWS:
            length = max(7, int(viewport_h*MENU_ROWS/len(items)))
            fill(310, viewport_y, 3, viewport_h, PANEL)
            fill(310, viewport_y+int((viewport_h-length)*start/(len(items)-MENU_ROWS)), 3, length, MUTED)
        fill(10, MENU_FOOTER_Y, 300, 1, PANEL)
        draw_menu_footer(page == 'sources', page == 'library' and len(state.get('media_categories', [])) > 1, page == 'transfer')


# A full-cover track image is a persistent background, not an animation frame.
# The only frequently changing pixels are the progress/room strip and, for
# overflowing metadata, the scrolling text. Keep one JPEG image in memory:
# image.window() views its existing pixels and does not require a second 320x240
# backing bitmap. Badgeware's framebuffer preserves pixels between updates.
_full_cover_frame_key = None
_full_cover_scroll = False


def _full_cover_key(now):
    show_notice = notice_at is not None and time.ticks_diff(now, notice_at) < 3500
    # Deliberately exclude the elapsed position: only its narrow strip changes.
    # Include duration, which changes progress geometry, and all displayed
    # status fields that require a fresh complete composition.
    return (id(cover), cover_ref, state.get('display_mode'), page,
            connected, state.get('ha_state'), state.get('resume_episode'),
            state.get('playing'), state.get('title'), state.get('artist'),
            state.get('album'), state.get('source'), state.get('duration'),
            state.get('shuffle'), state.get('repeat'), player_feedback, player_key,
            notice if show_notice else None, status if not connected else None,
            battery_state(now), curnt_ui.orbit.spec)


def _full_cover_has_scrolling_metadata():
    plan = text_layout_cache.get('text_content_plan')
    if not plan:
        return False
    blocks, _total = plan[1]
    screen.font = UI_FONT
    for field, value, height, max_size, min_size, rows, _ink in blocks:
        size, lines, _step = text_layout(field, value, 300, height,
                                         max_size, min_size, rows)
        for line in lines:
            if screen.measure_text(line, size if VECTOR_FONT else 1)[0] > 298:
                return True
    return False


def _restore_full_cover_area(x, y, w, h):
    # The cover is retained for the entire track. A window into the existing
    # image restores exactly the pixels previously covered by overlaid text.
    # On a firmware lacking image.window(), fall back to a full redraw.
    try:
        region = cover.window(rect(x, y, w, h))
        screen.blit(region, rect(x, y, w, h))
        return True
    except (AttributeError, TypeError, ValueError, MemoryError):
        return False


def draw_player_frame():
    """Recompose the 320x240 art only on a real scene change.

    On steady playback repaint just the narrow dynamic strip. Long metadata
    scrolls retain a separate region; the header, cover and button icons do
    not need re-rendering merely because the progress timer advanced.
    """
    global _full_cover_frame_key, _full_cover_scroll
    now = time.ticks_ms()
    active = (page == 'player' and media_start is None and not home_view() and
              state.get('display_mode') == 'full_cover' and cover is not None)
    if not active:
        _full_cover_frame_key = None
        draw()
        return
    scene = _full_cover_key(now)
    if scene != _full_cover_frame_key:
        draw()
        _full_cover_frame_key = scene
        _full_cover_scroll = _full_cover_has_scrolling_metadata()
        return
    if _full_cover_scroll:
        if not _restore_full_cover_area(0, 24, 320, 131):
            draw()
            return
    # Refresh the room and progress strip. It overlaps the top of the bottom
    # play/pause disc, so the controls are explicitly restored afterwards.
    if not _restore_full_cover_area(0, 155, 320, 50):
        draw()
        return
    if _full_cover_scroll:
        draw_text_content(now)
    geometry = progress_geometry(state.get('duration'))
    show_notice = notice_at is not None and time.ticks_diff(now, notice_at) < 3500
    draw_room(now, show_notice, geometry)
    draw_progress(current_position(now), state.get('duration'), geometry)
    # The restored 155..204 strip overlaps the upper rim of the bottom icons.
    # They must be composed LAST, just as on the initial full-cover frame.
    draw_player_controls(True)


def draw_menu_footer(room_selection, cycle, transfer=False):
    # Each hardware button has its own text slot. Fit the common font size
    # to the narrowest slot, keeping a margin between neighboring labels.
    labels = [(curnt_ui.tr('A Zurück', 'A Back'), CONTROL_A_X, WHITE),
              (curnt_ui.tr('B Wechseln', 'B Switch') if transfer else curnt_ui.tr('B Abspielen', 'B Play') if room_selection else curnt_ui.tr('B Auswählen', 'B Select'), CONTROL_B_X, GREEN)]
    if cycle:
        labels.append((curnt_ui.tr('C Weiter', 'C Next'), CONTROL_C_X, WHITE))
    screen.font = UI_FONT
    size = 14
    while VECTOR_FONT and size > 8 and any(screen.measure_text(value,size)[0] > 88 for value, _, _ in labels):
        size -= 1
    for value, cx, ink in labels:
        center_label(value, cx, 218, 20, size, ink)


def media_label(category):
    return {'playlists':'Playlists', 'podcasts':'Podcasts', 'artists':curnt_ui.tr('Künstler', 'Artists'), 'albums':curnt_ui.tr('Alben', 'Albums'), 'tracks':curnt_ui.tr('Lieblingssongs', 'Liked songs'), 'radio':curnt_ui.tr('Radiosender','Radio stations'),'football':curnt_ui.tr('Fußball live','Live football')}.get(category, 'Playlists')


def media_error_label(result, title):
    # Provider error strings are diagnostics, not translated UI labels.
    error = str(result.get('error') or '') if isinstance(result, dict) else ''
    if 'Zugriff verweigert' in error or error in ('unauthorized', 'Forbidden') or 'HTTP 403' in error or 'HTTP 401' in error:
        return curnt_ui.tr('Zugriff verweigert · Rechte prüfen', 'Access denied · Check permissions')
    if error == 'Media category disabled':
        return curnt_ui.tr('Kategorie nicht aktiviert', 'Category not enabled')
    if error == 'Podcast not advertised':
        return curnt_ui.tr('Podcast nicht verfügbar', 'Podcast unavailable')
    return title + curnt_ui.tr(' nicht verfügbar', ' unavailable')


_last_media = {}

def load_media(category, show=None):
    global page, index, menu_message, selected_media
    page, index, selected_media = ('episodes' if show else 'library'), 0, None
    if show:
        state['episodes'] = []
        state['selected_show'] = show
        title = curnt_ui.tr('Podcastfolgen', 'Episodes')
    else:
        state['menu_category'] = category
        state['library_items'] = []
        title = media_label(category)
    menu_message = title + curnt_ui.tr(' werden geladen...', ' loading...')
    flush_feedback()
    if state.get('media_categories'):
        path = '/api/tufty/music/media?category=' + ('episodes&show=' + show if show else category)
        result = request(path)
        items = result.get('items') if isinstance(result, dict) else None
    else:
        result = request('/api/tufty/music/playlists')
        items = result.get('playlists') if isinstance(result, dict) else None
    key=(category,show)
    previous=_last_media.get(key)
    rows=[x for x in items if isinstance(x, dict) and x.get('id')] if isinstance(items, list) else None
    if category!='football' and (rows is None or (not rows and previous and previous[0] and not previous[1])):
        if previous and time.ticks_diff(time.ticks_ms(),previous[2])<900000:
            rows=previous[0];_last_media[key]=(rows,True,previous[2])
    elif rows is not None:
        if len(_last_media)>=4 and key not in _last_media:_last_media.pop(next(iter(_last_media)))
        if len(rows)<=500:_last_media[key]=(rows,False,time.ticks_ms())
    state['episodes' if show else 'library_items']=rows or []
    menu_message = '' if rows is not None else media_error_label(result,title)


def select_media(item, **target):
    global page, index, menu_message, selected_media
    target['_ui_label']=item.get('name') or item.get('title')
    if state.get('media_categories'):
        category = 'episodes' if item.get('media_type') == 'episode' else state.get('menu_category', 'playlists')
        target['category'] = category
        if category == 'episodes':
            target['show'] = state.get('selected_show')
        result = command('play_media', item['id'], **target)
    else:
        result = command('play_playlist', item['id'], **target)
    if result:
        page, index, selected_media, menu_message = 'player', 0, None, ''
        return True
    if notice==curnt_ui.tr('Spotify läuft in anderem Raum','Spotify playing in another room'):
        menu_message=notice
        return False
    menu_message = curnt_ui.tr('Wiedergabe nicht bestätigt', 'Playback not confirmed') if notice == 'Bestätigung fehlt' else curnt_ui.tr('Wiedergabe fehlgeschlagen', 'Playback failed')
    return False


def load_rooms(mode):
    global page, index, room_choices, menu_message, selected_media
    if mode == 'transfer':
        selected_media = None
    room_choices = []
    page, index, menu_message = mode, 0, curnt_ui.tr('Räume werden geladen...', 'Loading rooms...')
    flush_feedback()
    result = request('/api/tufty/music/sources' + ('?category='+state.get('menu_category')+'&station='+str((selected_media or {}).get('id','')).replace(':','%3A').replace('/','%2F') if mode=='sources' and state.get('menu_category') in ('radio','football') else ('?category=radio' if mode=='transfer' and state.get('audio_source')=='radio' else '')))
    rooms = result.get('sources') if isinstance(result, dict) else None
    room_choices = [room for room in rooms if isinstance(room, str) and room] if isinstance(rooms, list) else []
    menu_message = '' if isinstance(rooms, list) else curnt_ui.tr('Räume nicht verfügbar', 'Rooms unavailable')
    if mode == 'transfer' and state.get('raumfeld_action')=='leave':
        room_choices.insert(0,{'name':curnt_ui.tr('Wiedergabe verlassen','Leave playback'),'raumfeld_leave':True})
    elif mode == 'transfer' and state.get('source') in room_choices:
        index = room_choices.index(state['source'])


def handle_button(key):
    global page, index, media_index, selected_media, room_choices, menu_message, volume_pending, media_start
    if page=='player' and media_start:
        if media_start.get('error') and key in (BUTTON_A,BUTTON_B):
            media_start=None;load_media(state.get('menu_category','playlists'))
        return
    if page == 'volume':
        if key in (BUTTON_UP,BUTTON_DOWN) and state.get('group_speakers'):
            page,index='group',0;return
        if key == BUTTON_A: volume_pending = max(0,volume_pending-2)
        elif key == BUTTON_C: volume_pending = min(100,volume_pending+2)
        elif key == BUTTON_B:
            page = 'player'
            if volume_pending != volume_initial and connected and state.get('can_volume') and state.get('source') == volume_source:
                command('volume',volume_pending,source=volume_source)
        return
    if page=='group':
        rows=state.get('group_speakers') or []
        if key==BUTTON_A:page,index='volume',0;return
        if not rows or state.get('group_job')=='pending':return
        if key==BUTTON_UP:index=(index-1)%len(rows)
        elif key==BUTTON_DOWN:index=(index+1)%len(rows)
        elif key==BUTTON_B:
            r=rows[min(index,len(rows)-1)];source=state.get('group_source');act=r.get('action')
            if group_visible!=(source,[(v.get('target'),v.get('action')) for v in rows]):return
            target=state.get('selected_target')
            if act in ('join','leave') and target and state.get('account_scope'):
                if command('group_'+act,source=target,expected_source=target,expected_account_scope=state.get('account_scope'),group_source=source,group_target=r.get('target')):
                    state['group_job']='pending'
        return
    if page == 'player' and NFC_ENABLED and nfc_read_uid is not None and (nfc_sync_only or (nfc_pending_uid and nfc_pending_sync)):
        return
    if page == 'player':
        if state.get('pending_dock_transfer'):
            return
        if state.get('raumfeld_job')=='pending':return
        if takeover_available() and state.get('raumfeld_action')!='join':
            if key in (BUTTON_UP,BUTTON_DOWN):
                index = 1 - int(index == 1)
            elif key == BUTTON_B:
                if min(index,1) == 1:
                    command('takeover', source=state['source'])
                    index = 0
                else:
                    load_media((state.get('media_categories') or ['playlists'])[0])
            return
        actions=home_actions() if state.get('raumfeld_action')=='join' or (foreign_playback() and join_reason_text()) else []
        if actions:
            if key==BUTTON_UP:index=(index-1)%len(actions)
            elif key==BUTTON_DOWN:index=(index+1)%len(actions)
            elif key==BUTTON_B:
                action=actions[min(index,len(actions)-1)][0]
                if action=='choose':load_media((state.get('media_categories') or ['playlists'])[0])
                else:command(action,source=state['source']);index=0
            return
        if home_view() and key in (BUTTON_A,BUTTON_B,BUTTON_C):
            return
        if key == BUTTON_A:
            if not state.get('resume_episode'):
                command('previous')
        elif key == BUTTON_B:
            if state.get('resume_episode'):
                command('resume_episode', state['resume_episode'])
            else:
                command('pause' if state['playing'] else 'play')
        elif key == BUTTON_C:
            if not state.get('resume_episode'):
                command('next')
        elif key in (BUTTON_UP, BUTTON_DOWN):
            load_media((state.get('media_categories') or ['playlists'])[0])
        return
    if key == BUTTON_A:
        if page == 'transfer':
            page, index = 'player', 0
        elif page == 'sources':
            page, index = state.get('media_return_page', 'library'), media_index
        elif page == 'episodes':
            page, index = 'library', state.get('show_index', 0)
        else:
            page, index = 'player', 0
        selected_media, menu_message = None, ''
        return
    if key == BUTTON_C and page == 'library':
        categories = state.get('media_categories', [])
        if len(categories) > 1:
            current = state.get('menu_category', 'playlists')
            load_media(categories[(categories.index(current)+1)%len(categories)] if current in categories else 'playlists')
        return
    items = room_choices if page in ('sources', 'transfer') else state.get('episodes', []) if page == 'episodes' else state['library_items']
    if not items:
        return
    index = min(max(0,index),len(items)-1)
    if key == BUTTON_UP:
        index = (index-1)%len(items)
        menu_message = ''
    elif key == BUTTON_DOWN:
        index = (index+1)%len(items)
        menu_message = ''
    elif key == BUTTON_B:
        if page == 'transfer':
            target = items[index]
            if isinstance(target,dict) and target.get('raumfeld_leave'):
                if state.get('raumfeld_action')=='leave' and command('leave'):
                    page,index,menu_message='player',0,''
                else:menu_message=curnt_ui.tr('Gruppenwechsel fehlgeschlagen','Group change failed')
            elif target == state.get('source'):
                page, index, menu_message = 'player', 0, ''
            elif not connected or not state['playing']:
                menu_message = curnt_ui.tr('Keine laufende Wiedergabe', 'No active playback')
            elif command('select_source', target):
                page, index, menu_message = 'player', 0, ''
            else:
                menu_message = curnt_ui.tr('Wechsel nicht bestätigt', 'Switch not confirmed') if notice == 'Bestätigung fehlt' else curnt_ui.tr('Wechsel fehlgeschlagen', 'Switch failed')
        elif page != 'sources':
            selected_media = items[index]
            if state.get('menu_category')=='football' and selected_media.get('available') is not True:
                load_media('football');menu_message=curnt_ui.tr('Reportage noch nicht live','Report not live yet');return
            if selected_media.get('media_type') == 'show' and state.get('podcast_mode') != 'latest':
                state['show_index'] = index
                load_media('podcasts', selected_media['id'])
                return
            state['media_return_page'] = page
            media_index = index
            if dock_uid and dock_room and (nfc_active_uid == dock_uid or _dock_context.for_app('music') == dock_uid) and (not _dock_context.minutes or _dock_context.for_app('music') == dock_uid):
                select_media(selected_media, source=state.get('selected_target') or dock_room, nfc_auto=True)
            else:
                load_rooms('sources')
        elif selected_media:
            select_media(selected_media, source=items[index])


def startup_message(problem, attempts):
    """Only show a diagnostic after a real failed operation, not at app launch."""
    if problem is None:
        return curnt_ui.tr('Verbindung wird hergestellt ...', 'Connecting ...'), False
    if problem == 'wifi':
        return (curnt_ui.tr('WLAN wird verbunden ...', 'Connecting to Wi-Fi ...') if attempts < 2 else curnt_ui.tr('WLAN-Verbindung ausstehend', 'Wi-Fi connection pending')), True
    if problem == 'not_configured':
        return curnt_ui.not_configured_message(), True
    if problem == 'auth':
        return curnt_ui.tr('CURNT-Zugang prüfen', 'Check CURNT credentials'), True
    if attempts < 2:
        return curnt_ui.tr('CURNT wird verbunden ...', 'Connecting to CURNT ...'), True
    if problem == 'master':
        return curnt_ui.tr('CURNT nicht erreichbar', 'CURNT unavailable'), True
    return curnt_ui.tr('CURNT-Verbindung fehlgeschlagen', 'CURNT connection failed'), True


def handle_long(key):
    global page, volume_initial, volume_pending, volume_source
    if media_start or not connected or home_view(): return
    if key == BUTTON_B and state['playing']:
        load_rooms('transfer')
    elif key == BUTTON_A and state.get('can_repeat') and state.get('repeat') in ('off','context','track'):
        command('repeat',{'off':'context','context':'track','track':'off'}[state['repeat']],source=state['source'])
    elif key == BUTTON_C and state.get('can_shuffle') and type(state.get('shuffle')) is bool:
        command('shuffle',not state['shuffle'],source=state['source'])
    elif key in (BUTTON_UP,BUTTON_DOWN) and state.get('can_volume') and type(state.get('volume')) is int:
        volume_initial = volume_pending = state['volume']
        volume_source = state['source']
        page = 'volume'


def long_feedback_available(key):
    """Only advertise progress when the key genuinely has a long action."""
    if media_start or not connected or home_view() or page != 'player':
        return False
    if key == BUTTON_B:
        return state.get('playing') is True
    if key == BUTTON_A:
        return state.get('can_repeat') and state.get('repeat') in ('off','context','track')
    if key == BUTTON_C:
        return state.get('can_shuffle') and type(state.get('shuffle')) is bool
    if key in (BUTTON_UP,BUTTON_DOWN):
        return state.get('can_volume') and type(state.get('volume')) is int
    return False


def handle_input(now, startup):
    global player_started, player_key, input_blocked, last_action, screen_off, last_light_level, last_draw
    keys = (BUTTON_A, BUTTON_B, BUTTON_C, BUTTON_UP, BUTTON_DOWN)
    buttons = [x for x in keys if badge.pressed(x)]
    held = [x for x in keys if badge.held(x)]
    if buttons or held: last_action = now
    if startup or screen_off or (page == 'player' and (state.get('pending_dock_transfer') or state.get('raumfeld_job')=='pending')):
        hold_leds.cancel()
        player_started = player_key = None
        if buttons or held: input_blocked = True
        if screen_off and buttons:
            screen_off = False
            light.on()
        return bool(buttons)
    if input_blocked:
        hold_leds.cancel()
        if not held and not buttons: input_blocked = False
        return bool(held or buttons)
    if page != 'player':
        if _curnt_session is not None: buttons = _curnt_session.menu_presses(buttons)
        hold_leds.cancel()
        player_started = player_key = None
        if buttons: handle_button(buttons[0])
        return bool(buttons)
    if len(set(buttons+held)) > 1 or (player_key is not None and any(x!=player_key for x in buttons+held)):
        hold_leds.cancel()
        player_started = player_key = None
        input_blocked = True
        return True
    if player_key is None and buttons:
        player_key, player_started = buttons[0], now
        hold_leds.observe(player_key if long_feedback_available(player_key) else None,now)
        # A long press is still ambiguous here. Highlight the physical control
        # without sending playback or showing a misleading hourglass.
        if not home_view() and player_key in (BUTTON_A,BUTTON_B,BUTTON_C):
            flush_feedback()
            last_draw = None
        return True
    if player_key is None:
        hold_leds.cancel()
        return False
    key = player_key
    elapsed = time.ticks_diff(now,player_started)
    # Release must win over elapsed time: a short press that ended during a
    # synchronous HTTP operation must NEVER become a late long-press action.
    if key not in held:
        hold_leds.cancel()
        player_started = player_key = None
        if elapsed < HOLD_MS:
            handle_button(key)
        return True
    if elapsed >= HOLD_MS:
        if hold_leds.complete():
            # This LED write bypasses the normal Music pulse cache. Invalidate
            # it so the normal state is ALWAYS restored after the action.
            last_light_level = None
        player_started = player_key = None
        input_blocked = True
        handle_long(key)
        return True
    return True


def nfc_scan_once():
    global _diag_last_tag, _diag_tag_at
    # Observe the FIRST successful UID read, even during the USB 3-read
    # debounce window. The feedback driver deduplicates all later polls.
    try:
        uid = nfc_read_uid()
    except Exception:
        uid = None
    if _MUSIC_DIAG and uid != _diag_last_tag:
        print('MUSIC_DIAG nfc_sample', time.ticks_ms(), str(uid)[-4:] if uid else None)
        _diag_last_tag = uid
        _diag_tag_at = time.ticks_ms() if uid else None
    _dock_context.sample(uid)
    nfc_leds.sample(uid, time.ticks_ms())
    return uid


def poll_nfc(now, link_ready):
    """USB docking takes precedence; otherwise read one passive tag per 5 s.

    As in Room Control, one successful UID is sufficient, and two missed
    samples clear the active UID. Only the master decides what a tag means.
    Scan reports are retried while the master is temporarily unavailable.
    """
    global dock_uid, dock_room, page, index, menu_message
    global nfc_pending_uid, nfc_last_try, nfc_active_uid, nfc_sync_only, nfc_pending_sync, _retention_sync, _charge_prior_uid
    if not NFC_ENABLED or nfc_read_uid is None or screen_off:
        return
    try:
        previous_retained = _dock_context.current()
        present = usb_present()
        if present is True and charge_scanner.connected is not True:
            _charge_prior_uid=previous_retained
        if charge_scanner.connected is True and present is False:
            nfc_sync_only = False
            if _dock_context.minutes:
                _dock_context.sample(None)
        event = charge_scanner.tick(present, now, nfc_scan_once) if present is not None else None
        if event is not None:
            kind, uid = event
            if kind == 'undock':
                nfc_leds.absent()
                _dock_context.sample(None)
                if not _dock_context.for_app('music'):
                    dock_uid, dock_room = None, None
                nfc_pending_uid = nfc_active_uid = None
                nfc_last_try = None
                passive_scanner.pause()
                if link_ready:
                    command('undock')
            elif kind == 'dock':
                if not _dock_context.minutes or dock_uid!=uid:
                    dock_uid, dock_room = None, None
                nfc_pending_uid, nfc_last_try = uid, None
                nfc_pending_sync, nfc_sync_only = (nfc_sync_only or bool(_charge_prior_uid and _charge_prior_uid == uid)), False
                # The USB window already read this UID. Do not query or
                # send a second dock event in this iteration or 5 s later.
                passive_scanner.active = uid
                passive_scanner.misses = 0
                passive_scanner.next_read = time.ticks_add(now, 5000)

        # Same five-second scanner as Room Control. While the USB window
        # is collecting its three stable readings, do not contend for I2C.
        if event is None and not (charge_scanner.remaining and not charge_scanner.reported):
            scan_due = passive_scanner.next_read is None or time.ticks_diff(now, passive_scanner.next_read)>=0
            candidate = passive_scanner.tick(now, nfc_scan_once)
            if scan_due and not candidate and passive_scanner.active is None:
                nfc_sync_only = False
            if candidate and candidate != nfc_active_uid:
                if not _dock_context.minutes or dock_uid!=candidate:
                    dock_uid, dock_room = None, None
                nfc_pending_uid, nfc_last_try = candidate, None
                nfc_pending_sync, nfc_sync_only = (nfc_sync_only or bool(previous_retained and previous_retained == _dock_context.current())), False

        if passive_scanner.active is None and not (charge_scanner.remaining and not charge_scanner.reported):
            if not _dock_context.for_app('music'):
                dock_uid, dock_room = None, None
            nfc_active_uid = None
            # A removed tag must not cause a stale playback transfer later.
            nfc_pending_uid = None

        if _dock_context.minutes and nfc_pending_uid and (_dock_context.for_app('music') != nfc_pending_uid or _dock_context.physical() != nfc_pending_uid):
            nfc_pending_uid=None
        if (link_ready and nfc_pending_uid and
                not nfc_leds.busy(time.ticks_ms()) and
                (nfc_last_try is None or time.ticks_diff(now, nfc_last_try) >= 10000)):
            nfc_last_try = now
            uid = nfc_pending_uid
            if _MUSIC_DIAG:
                print('MUSIC_DIAG nfc_report', time.ticks_ms(), str(uid)[-4:], 'observe_only', nfc_pending_sync)
            result = command('dock', uid, observe_only=nfc_pending_sync)
            if result is not None:
                nfc_active_uid = uid
                if _dock_context.minutes:
                    _retention_sync=uid
                if result.get('action') not in ('ignore', None) and result.get('target'):
                    dock_uid, dock_room = uid, result['target']
                    if page == 'sources':
                        # A detected dock must never auto-confirm a selection.
                        page, index = state.get('media_return_page', 'library'), media_index
                        menu_message = 'Dock: ' + dock_room
                charge_scanner.acknowledge(dock_uid is not None)
                nfc_pending_uid = None
    except Exception:
        # Hardware I/O must never interrupt Music Remote. The pending UID
        # remains queued for the bounded next attempt, rather than vanishing.
        pass


def sync_retained_music(now, ready):
    global _retention_sync, _retention_retry, dock_uid, dock_room
    if not _dock_context.minutes and _retention_sync is False:
        return True
    desired=_dock_context.for_app('music')
    if _retention_sync==desired and (_retention_sync is not False):
        return True
    if desired and (nfc_pending_uid==desired or (charge_scanner.remaining and not charge_scanner.reported)):
        return False
    if not ready or ( _retention_retry is not None and time.ticks_diff(now,_retention_retry)<1000):
        return False
    _retention_retry=now
    if desired:
        result=command('dock',desired,observe_only=True,retained=True)
    else:
        result=command('release_dock')
    if result is None:
        return False
    _retention_sync=desired if _dock_context.minutes else False
    if not _dock_context.minutes and _dock_context.physical():
        # Preserve normal dock operation when turning off the optional lease.
        result=command('dock',_dock_context.physical(),observe_only=True) or result
        desired=_dock_context.physical() if result.get('target') else None
    dock_uid,dock_room=(desired,result.get('target')) if desired and result.get('target') else (None,None)
    if desired and not result.get('target'):
        # Unmapped tag: master has restored the prior non-NFC target, if any.
        state['selected_target']=result.get('selected_target')
    return True


def update(startup=False):
    global startup_problem, startup_attempts
    global last_action, last_poll, screen_off, page, index, command_poll_start, command_poll_index, dock_uid, dock_room, menu_message, last_playing_at, end_poll_attempt, last_light_level, last_draw, player_feedback, notice, notice_at
    global link_was_ready, startup_problem, startup_attempts, connected
    global nfc_pending_uid, nfc_active_uid, nfc_sync_only, player_started, player_key, input_blocked
    if screen_off or sync_retained_music(time.ticks_ms(),connected and not screen_off):
        buttons = handle_input(time.ticks_ms(), startup)
    else:
        player_started=player_key=None
        input_blocked=True
        hold_leds.cancel()
        if any(badge.pressed(k) or badge.held(k) for k in (BUTTON_A,BUTTON_B,BUTTON_C,BUTTON_UP,BUTTON_DOWN)):
            last_action=time.ticks_ms()
        buttons = False
    now = time.ticks_ms()
    # Check the existing association before drawing any startup UI.
    # HOME-without-reset may have preserved Wi-Fi: a gratuitous WLAN splash
    # would flash even if the first CURNT request completes immediately.
    link_ready = not SERVER_URL or wifi_connection.ready(now)
    if link_was_ready and not link_ready:
        connected = False
    became_ready = link_ready and not link_was_ready
    link_was_ready = link_ready
    if not link_ready and startup:
        startup_problem = 'wifi'
        startup_attempts = max(1, startup_attempts)
    if became_ready and not startup:
        last_poll = time.ticks_add(now, -POLL_MS)
    followup = command_poll_start is not None and time.ticks_diff(now, command_poll_start) >= COMMAND_POLL_MS[command_poll_index]
    end_due = end_poll_at is not None and time.ticks_diff(now, end_poll_at) >= 0
    first_startup_poll = startup and not connected and (startup_attempts == 0 or became_ready)
    # A synchronous HTTP read could hide the release of a short button press.
    # Defer local cache reads only until the gesture resolves (max three seconds).
    # The 10-second cadence is for an already initialized player. During
    # startup, retry failed first reads promptly (without a busy loop).
    poll_interval = 1500 if startup and not connected else next_regular_poll_ms
    if link_ready and player_started is None and (first_startup_poll or followup or (command_poll_start is None and (end_due or time.ticks_diff(now, last_poll) >= poll_interval))):
        if end_due:
            end_poll_attempt += 1
        # Do not flash a splash before a synchronous first HTTP request.
        # If it fails, the real diagnostic is rendered below; if it succeeds,
        # paint the player directly without a placeholder frame.
        poll()
        if startup:
            if connected:
                last_draw = None  # First real player frame is never throttled.
            else:
                problem = state_request_problem
                startup_attempts = startup_attempts + 1 if problem == startup_problem else 1
                startup_problem = problem
                last_draw = None  # Show the actual diagnostic after the request.
        last_poll = time.ticks_ms()
        now = last_poll
        if followup:
            command_poll_index += 1
            if command_poll_index >= len(COMMAND_POLL_MS):
                command_poll_start = None
    if media_start and not media_start.get('error') and time.ticks_diff(now,media_start['time'])>=media_start['timeout']:
        media_start['error']=curnt_ui.tr('Wiedergabe nicht bestätigt','Playback not confirmed');last_draw=None
    if player_feedback is not None and time.ticks_diff(time.ticks_ms(),player_feedback[3]) >= 25000:
        player_feedback = None
        notice = curnt_ui.tr('Befehl nicht bestätigt','Command not confirmed')
        notice_at = time.ticks_ms()
        last_draw = None
    # NFC reporting must not depend on Spotify state being connected: even an
    # unknown tag is recorded globally by the master before any dock action.
    poll_nfc(now, link_ready)
    sync_retained_music(time.ticks_ms(),link_ready and not screen_off)
    # Let the existing final command read-back run first. A missing or
    # mismatched confirmation must not suppress manual takeover indefinitely.
    pending = state.get('pending_dock_transfer')
    if pending and time.ticks_diff(time.ticks_ms(), pending[1]) >= COMMAND_POLL_MS[-1]:
        state.pop('pending_dock_transfer', None)
        last_draw = None
    # The NFC I2C transaction can take hundreds of milliseconds. Use a fresh
    # timestamp when rendering the LED effect that began after its first read.
    now = time.ticks_ms()
    if connected and state["playing"] and not foreign_playback():
        if screen_off:
            screen_off = False
            light.on()
        last_action = now
    elif not screen_off and time.ticks_diff(now, last_action) >= OFF_MS:
        screen_off = True
        _dock_context.suspend()
        passive_scanner.pause()
        nfc_leds.cancel()
        nfc_pending_uid = None
        nfc_active_uid = None
        nfc_sync_only = True
        if NFC_ENABLED and nfc_sleep is not None: nfc_sleep()
        light.off()
    if connected and state['playing'] and not foreign_playback():
        last_playing_at = now
    level = 0.0
    if CASELIGHTS_ENABLED and connected and last_playing_at is not None and time.ticks_diff(now, last_playing_at) < OFF_MS:
        level = CASELIGHTS_BRIGHTNESS
        if state['playing'] and pulse_until is not None:
            remaining = time.ticks_diff(pulse_until, now)
            if 0 < remaining <= 6000 and level > 0:
                # Three 2-second cosine pulses; always return to steady light.
                # At high steady brightness dim instead, preserving contrast.
                phase = (6000 - remaining) % 2000 / 2000
                wave = (1 - math.cos(2 * math.pi * phase)) / 2
                delta = 0.45 if level <= 0.55 else -0.45
                level = max(0, min(1, level + delta * wave))
    # Long-press feedback takes priority over an NFC acknowledgement.
    if hold_leds.key is None:
        level = nfc_leds.level(level, now)
    level = hold_leds.level(level, now)
    # Keep four-zone NFC frames intact; other animations remain one scalar.
    level = tuple(round(v, 3) for v in level) if isinstance(level, tuple) else round(level, 2)
    if last_light_level != level:
        lights(level)
        last_light_level = level
    light.tick(now)
    # With a static full-cover title, elapsed time is only displayed to the
    # nearest second. Four redraws/sec gain no visible precision. Long text
    # marquees keep the original 250-ms cadence, independent of LED pulses.
    full_cover_static = (page == 'player' and state.get('display_mode') == 'full_cover'
                         and cover is not None and not _full_cover_scroll)
    render_interval = 1000 if full_cover_static else (250 if state.get('display_mode') == 'full_cover' else 100)
    if not screen_off and (last_draw is None or buttons or time.ticks_diff(now,last_draw) >= render_interval):
        if startup and not connected:
            # First transient Wi-Fi check is not a reason to paint a splash.
            # The initial API request is attempted before this rendering path.
            if time.ticks_diff(now,_CURNT_START_MS) >= _CURNT_SPLASH_GRACE_MS:
                message, _ = startup_message(startup_problem, startup_attempts)
                draw_splash(message)
            else:
                # Don't touch the screen until we have data or a real delay.
                return
        else:
            draw_player_frame()
        last_draw = now


wifi_connection = WiFiConnection(wifi)
# badge.update clears the framebuffer by default. Retain between throttled draws.
badge.default_clear = None
screen.antialias = X2
light.on()
try:
    # Start the splash grace after all app imports, not during module setup.
    _CURNT_START_MS = time.ticks_ms()
    starting = bool(SERVER_URL)
    while True:
        _power.power.tick(badge,wifi,(BUTTON_A,BUTTON_B,BUTTON_C,BUTTON_UP,BUTTON_DOWN,BUTTON_HOME),screen_off,_power_fetch,_power_cleanup,'music',_curnt_session is not None,light.on)
        if _curnt_session is not None:
            if _curnt_session.switch_requested():
                break
            if screen_off:
                if any(badge.pressed(k) for k in (BUTTON_A,BUTTON_B,BUTTON_C,BUTTON_UP,BUTTON_DOWN)):
                    screen_off = False
                    passive_scanner.pause()
                    nfc_leds.cancel()
                    light.on()
                    _curnt_session.display_on()
                    connected = False
                    link_was_ready = False
                    last_poll = time.ticks_add(time.ticks_ms(), -POLL_MS)
                    last_draw = None
                    starting = True
                    input_blocked = True
                else:
                    time.sleep_ms(80)
                    badge.poll()
                    continue
            if _curnt_session.pair_pending():
                player_started = player_key = None
                input_blocked = True
                hold_leds.cancel()
                time.sleep_ms(25)
                badge.poll()
                continue
        previous_draw = last_draw
        update(startup=starting)
        if _curnt_session is not None and screen_off:
            _curnt_session.display_off()
        if connected:
            starting = False  # Never show startup splash on a later reconnect.
        # A rendered frame and a button poll are separate operations. Never
        # transmit a 320x240 framebuffer merely to check whether a key moved.
        # This saves display SPI/CPU work in all three player display modes,
        # including menus; it does not throttle the LEDs or button sampling.
        if last_draw is not None and last_draw != previous_draw:
            display.update()
        badge.clear()
        badge.poll()
        if _curnt_session is not None:
            if last_draw is not None: _curnt_session.first_frame()
            time.sleep_ms(30)  # ~33 input frames/s, not an unbounded busy loop.
finally:
    passive_scanner.pause()
    nfc_leds.cancel()
    hold_leds.cancel()
    lights(0)
    if NFC_ENABLED and nfc_sleep is not None: nfc_sleep()
    if _curnt_session is not None:
        cover = None
        cover_ref = ''
        cover_attempt = None
        text_layout_cache.clear()
