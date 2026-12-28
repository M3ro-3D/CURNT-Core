"""ROOM CONTROL by CURNT. Badgeware Tufty 2350, master-owned HA controls."""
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
_startup_ui.splash(screen,image,rect,shape,color,font.smart,False,'',app='room')
display.update()
_startup_ui.release_splash()
if _curnt_session is not None:
    _curnt_session.arm_home()


import time, json, wifi, math
# Gemeinsamer CURNT-Zugang fuer alle Apps; keine app-lokale config.py.
import sys as _sys
if '/system' not in _sys.path: _sys.path.append('/system')
from curnt_shared_config import SERVER_URL, API_TOKEN, BRIGHTNESS, NFC_ENABLED, CASELIGHTS_ENABLED, CASELIGHTS_BRIGHTNESS

# Connect in parallel with further app initialization and artwork imports.
_CURNT_START_MS = time.ticks_ms()
if SERVER_URL and API_TOKEN:
    try:
        if not wifi.is_connected():
            wifi.connect()
    except (OSError, RuntimeError, AttributeError):
        pass
import curnt_tufty_ui as curnt_ui

import curnt_power as _power
def _power_fetch():
    return _power.fetch_state(net_send,wifi,'/system/apps/curnt_room/.master_ip.json','room')
def _power_cleanup():
    light.off(); nfc_leds.cancel(); hold_leds.cancel(); hold_leds.render(0,time.ticks_ms())
    if NFC_ENABLED: nfc_sleep()

import curnt_nfc_context as _nfc_context
_dock_context=_nfc_context.context
_retention_bound=False
_retention_try=None
light = curnt_ui.AmbientBrightness(badge,globals().get('set_brightness',lambda _:None),BRIGHTNESS)
hold_leds = curnt_ui.HoldLightRamp(badge, CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)
nfc_leds = curnt_ui.NfcLightFeedback(badge, CASELIGHTS_ENABLED and CASELIGHTS_BRIGHTNESS > 0)

from .dock_charge import ChargeDockScanner
from .pn532_i2c import read_uid, sleep as nfc_sleep
from .dock_passive import PassiveDockScanner
from .net_fallback import send as net_send, WiFiConnection

BG=color.rgb(18,18,18); PANEL=color.rgb(31,31,31); EDGE=color.rgb(67,67,67); WHITE=color.rgb(245,245,245); MUTED=color.rgb(165,165,165); GREEN=color.rgb(56,210,124)
KINDS=['climate','light','cover','fan','humidifier','switch','scene']
NAMES=[('Heizung','Heating'),('Licht','Light'),('Rollladen','Blind'),('Ventilator','Fan'),('Luftfeuchte','Humidity'),('Steckdose','Socket'),('Szene','Scene')]

def kind_name(index):
    return curnt_ui.tr(*NAMES[index])
COLORS=[color.rgb(*c) for c in [(239,162,97),(244,206,86),(119,185,239),(126,216,202),(119,185,239),(196,158,242),(196,158,242)]]
# Fixed, legible colour identifiers from CURNT's Master palette.
# These are UI markers, never Home Assistant RGB commands.
LIGHT_RGB = {
    '#f4ce56': (244,206,86), '#42c6e5': (66,198,229),
    '#f78bc9': (247,139,201), '#56d995': (86,217,149),
    '#ffa563': (255,165,99), '#af9bff': (175,155,255),
    '#77b9ff': (119,185,255), '#ff7980': (255,121,128),
}

def device_ink(cat, device):
    if cat and cat['kind']=='light' and device:
        return color.rgb(*LIGHT_RGB.get(device.get('ui_color'), (244,206,86)))
    return COLORS[KINDS.index(cat['kind'])] if cat else WHITE

# Use the shared CURNT Sora font; preserve Badgeware's MonaSans fallback.
try:
    FONT=font.load('/system/assets/fonts/CURNT-Sora-Medium.af'); VECTOR=True
except Exception:
    try:
        FONT=font.load('/system/assets/fonts/MonaSans-Medium.af'); VECTOR=True
    except Exception:
        FONT=font.smart; VECTOR=False
KEYS=(BUTTON_A,BUTTON_B,BUTTON_C,BUTTON_UP,BUTTON_DOWN)
CONTROL_A_X, CONTROL_B_X, CONTROL_C_X = curnt_ui.CONTROL_A_X, curnt_ui.CONTROL_B_X, curnt_ui.CONTROL_C_X
HOLD_MS=2000  # All CURNT Tufty long-press gestures: two seconds.
registry=[]; room=''; room_name=''; room_status={}; categories=[]; focus=0; targets={}; pending=None; page='main'; index=0
online=False; last_registry=None; last_poll=None; notice=''; notice_at=0; scanner=ChargeDockScanner(); passive_scanner=PassiveDockScanner(); passive_docks=False; dock_pending=None; last_dock_try=None; dock_active_uid=None
idle_seconds=180; keep_awake_charging=True; screen_blank=False; active_brightness=BRIGHTNESS; last_user_action=0


wifi_connection=None
link_was_ready=False
api_ready=False
startup_error=0
# Bounded, read-only follow-up after an accepted HA command.
_confirmations={}
_scoped_reads=False
_CONFIRM_DELAYS=(0,500,500,1000,2000)

app_not_configured = False


def request(endpoint,payload=None):
    global app_not_configured
    if endpoint=='rooms': app_not_configured=False
    if not SERVER_URL or not API_TOKEN: return None
    response=None
    try:
        headers={'Authorization':'Bearer '+API_TOKEN,'Content-Type':'application/json'}
        # Only GET can retry on cached IP; POST never repeats a command.
        response=net_send(SERVER_URL,'/api/tufty/room/'+endpoint,payload,headers,wifi,'/system/apps/curnt_room/.master_ip.json')

        if endpoint=='rooms' and response.status_code==409:
            data=response.json()
            if isinstance(data,dict) and data.get('error')=='app_not_configured':
                curnt_ui.apply_language(data);app_not_configured=True
        if response.status_code!=200:
            if endpoint=='command':
                try:return response.json()
                except Exception:pass
            return None
        result=response.json()
        return result if isinstance(result,dict) else None
    except Exception: return None
    finally:
        if response is not None:
            try: response.close()
            except Exception: pass


def say(s):
    global notice,notice_at
    notice=s; notice_at=time.ticks_ms()


def choose_room(rid, manual=False):
    global room,room_name,room_status,categories,focus,targets,pending,last_poll,page,online
    if rid not in [r['id'] for r in registry]: return
    if manual and _dock_context.minutes:
        _dock_context.manual('room')
        _dock_context.room_base=rid
    _confirmations.clear()
    room=rid; room_name=next(r['name'] for r in registry if r['id']==rid); room_status={}; categories=[]; targets={}; focus=0; pending=None; last_poll=None; page='main'; online=False


def fetch_rooms():
    global registry,last_registry,online,room,categories,pending,idle_seconds,keep_awake_charging,active_brightness,api_ready,startup_error,passive_docks,dock_active_uid,notice,notice_at
    last_registry=time.ticks_ms(); result=request('rooms')
    if not result or 'rooms' not in result:
        online=False;api_ready=False;startup_error+=1;pending=None;return
    api_ready=True;startup_error=0
    if curnt_ui.apply_language(result):
        notice,notice_at='',0
    registry=result['rooms']
    _dock_context.configure(result)
    idle_seconds=result.get('idle_seconds',180) if result.get('idle_seconds',180) in (0,60,120,180,300,600,900) else 180
    keep_awake_charging=result.get('keep_awake_charging',True) is True
    new_passive=result.get('passive_docks',False) is True
    if new_passive!=passive_docks:
        passive_scanner.pause()
        dock_active_uid=None
    passive_docks=new_passive
    active_brightness=max(.05,min(1,result.get('brightness',50)/100))
    light.configure(result)
    hold_leds.configure(result)
    nfc_leds.configure(result)
    if room not in [r['id'] for r in registry]:
        room=''; categories=[]; pending=None; online=False
        if registry:
            base=_dock_context.room_base if _dock_context.minutes else None
            choose_room(base if base in [r['id'] for r in registry] else registry[0]['id'])


def selected(cat=None):
    if not categories: return None
    cat=cat or categories[focus]; eid=targets.get(cat['kind'],cat['main'])
    return next((d for d in cat['devices'] if d['id']==eid),next((d for d in cat['devices'] if d['id']==cat['main']),None))


def arm_confirmation(entity, action, value):
    # Scene/script activation has no dependable resulting state to compare.
    if action not in ('on','off','set','open','close','stop'): return
    _confirmations[entity]={'action':action,'value':value,'attempt':0,'due':time.ticks_ms()}


def confirmation_due(now):
    return any(time.ticks_diff(now,c['due'])>=0 for c in _confirmations.values())


def confirmation_matches(d,c):
    if not d or not d.get('available'): return False
    action=c['action']; state=d.get('state'); value=d.get('value')
    if action in ('on','off'): return state==action
    if action=='set':
        target=c['value']
        # HA reports integer brightness percentages and sometimes fractional setpoints.
        if d['id'].startswith('light.') and target==0: return state=='off'
        if d['id'].startswith('light.') and state!='on': return False
        return isinstance(value,(int,float)) and isinstance(target,(int,float)) and abs(value-target)<=0.01
    if action=='open': return state in ('open','opening')
    if action=='close': return state in ('closed','closing')
    return action=='stop' and state in ('open','closed')


def finish_confirmations(success):
    if not _confirmations: return
    now=time.ticks_ms()
    devices={d['id']:d for cat in categories for d in cat['devices']} if success else {}
    for eid,c in list(_confirmations.items()):
        if confirmation_matches(devices.get(eid),c):
            del _confirmations[eid]
        elif time.ticks_diff(now,c['due'])>=0:
            c['attempt']+=1
            if c['attempt']>=len(_CONFIRM_DELAYS):
                del _confirmations[eid];say(curnt_ui.tr('Nicht bestätigt','Not confirmed'))
            else: c['due']=time.ticks_add(now,_CONFIRM_DELAYS[c['attempt']])


def apply_device_reply(eid,result):
    if not isinstance(result,dict) or result.get('room')!=room or result.get('entity')!=eid:return False
    dev=result.get('device')
    if not isinstance(dev,dict) or dev.get('id')!=eid:return False
    for cat in categories:
        for d in cat['devices']:
            if d['id']==eid:d.update(dev);return True
    return False


def fetch_confirmations():
    # Only the pending entities are reread, not the room or HA catalog.
    now=time.ticks_ms()
    for eid,c in list(_confirmations.items()):
        if time.ticks_diff(now,c['due'])<0:continue
        kind=next((cat['kind'] for cat in categories if any(d['id']==eid for d in cat['devices'])),None)
        if kind is None:del _confirmations[eid];continue
        result=request('entity?room='+room+'&kind='+kind+'&entity='+eid)
        if apply_device_reply(eid,result) and confirmation_matches(result['device'],c):
            del _confirmations[eid];continue
        c['attempt']+=1
        if c['attempt']>=len(_CONFIRM_DELAYS):
            del _confirmations[eid]
            dev=result.get('device',{}) if result else {}
            hint=dev.get('diagnostic') or {}
            say(curnt_ui.tr(hint.get('de') or 'Nicht bestätigt',hint.get('en') or 'Not confirmed'))
        else:c['due']=time.ticks_add(time.ticks_ms(),_CONFIRM_DELAYS[c['attempt']])


def accept_command_reply(eid,action,value,result):
    global online,last_poll,_scoped_reads
    if result and result.get('ok'):
        if result.get('scoped_reads') is True:
            _scoped_reads=True
            applied=apply_device_reply(eid,result)
            if applied and result.get('confirmed'):_confirmations.pop(eid,None)
            else:arm_confirmation(eid,action,value)
            return
        arm_confirmation(eid,action,value)
    if not result:online=False
    last_poll=None


def command_notice(result):
    if result and result.get('ok'):
        return curnt_ui.tr('Bestätigt','Confirmed') if result.get('confirmed') else curnt_ui.tr('Warte auf Bestätigung','Waiting for confirmation')
    hint=(result or {}).get('diagnostic') or {}
    return curnt_ui.tr(hint.get('de') or 'Änderung nicht bestätigt',hint.get('en') or 'Change unconfirmed')


def fetch_state():
    global categories,focus,room_name,room_status,last_poll,online,pending,targets,notice,notice_at,_scoped_reads
    last_poll=time.ticks_ms()
    if not room: online=False; _confirmations.clear(); return
    result=request('state?room='+room)
    if not result or 'categories' not in result: online=False; pending=None; finish_confirmations(False); return
    if curnt_ui.apply_language(result):
        notice,notice_at='',0
    # Distinct light tiles have the same kind. Preserve focus by the actual
    # HA entity, not by category type, across every API refresh.
    previous = categories[focus] if categories else None
    previous_key = (previous['kind'], previous['main']) if previous else None
    _scoped_reads=result.get('scoped_reads') is True
    categories=result['categories']; room_name=result['name']; room_status=result.get('room_status') or {}; room_status['diagnostics']=result.get('diagnostics',[]); online=True
    focus=next((i for i,c in enumerate(categories) if (c['kind'], c['main']) == previous_key),0)
    targets={c['kind']:targets[c['kind']] for c in categories if c['kind'] in targets and any(d['id']==targets[c['kind']] for d in c['devices'])}
    finish_confirmations(True)
    if pending:
        d=selected()
        if not d or not d['available'] or pending['entity']!=d['id'] or pending['baseline']!=d.get('value') or pending['state']!=d['state']:
            pending=None; say(curnt_ui.tr('Status geändert', 'Status changed'))


def stage(direction):
    global pending
    d=selected()
    if not online or not d or not d['available']: return
    if d['mode']=='value':
        v=pending['value'] if pending and pending['action']=='set' else d['value']
        value=round(max(d['min'],min(d['max'],v+direction*d['step'])),3)
        pending=None if value==d['value'] else dict(entity=d['id'],action='set',value=value,baseline=d['value'],state=d['state'])
    elif d['id'].startswith('cover.'):
        action='open' if direction>0 else 'close'
        if d.get(action): pending=dict(entity=d['id'],action=action,value=None,baseline=d.get('value'),state=d['state'])


def apply():
    global pending,last_poll,online,page
    d=selected()
    if not online or not d or not d['available']: return
    p=pending; pending=None
    if not p:
        # Direct light switching belongs exclusively to UP/DOWN.
        if d['id'].startswith('light.'): return
        action='on' if d['state']=='off' else 'off' if d['state']=='on' else None
        if d['id'].startswith('cover.') and d.get('stop') and d['state'] in ('opening','closing'): action='stop'
        elif d['mode']=='activate': action='activate'
        elif not d.get('toggle'): action=None
        if not action: return
        p=dict(entity=d['id'],action=action,value=None,baseline=d.get('value'),state=d['state'])
    if p['entity']!=d['id']: return
    if page=='dimmer': page='main'
    say(curnt_ui.tr('Wird ausgeführt …','Working …')); draw(); display.update()
    result=request('command',dict(room=room,kind=categories[focus]['kind'],entity=d['id'],action=p['action'],value=p['value'],expected_state=p['state'],expected_value=p['baseline']))
    accept_command_reply(d['id'],p['action'],p['value'],result)
    say(command_notice(result))
    if page=='dimmer': page='main'


def light_command(action):
    """Direct, explicit on/off using HA's light service; no pending brightness change.

    Do not send a command for the already active state; preserve the last
    brightness when re-enabling a dimmable lamp (no brightness_pct override).
    """
    global last_poll,online
    d=selected()
    if not online or not d or not d.get('available') or not d['id'].startswith('light.') or not d.get('toggle'):
        return
    if d['state']==('on' if action=='on' else 'off'):
        return
    say(curnt_ui.tr('Wird ausgeführt …','Working …')); draw(); display.update()
    result=request('command',dict(room=room,kind=categories[focus]['kind'],entity=d['id'],action=action,value=None,
                                  expected_state=d['state'],expected_value=d.get('value')))
    accept_command_reply(d['id'],action,None,result)
    say(command_notice(result))


def dimmable_light():
    d=selected()
    return (page=='main' and online and d is not None and d.get('available')
            and d['id'].startswith('light.') and d.get('toggle') and d['mode']=='value'
            and isinstance(d.get('value'), (int, float)))


def open_dimmer():
    global page,pending
    if not dimmable_light(): return
    pending=None
    page='dimmer'


def b_has_direct_action():
    # Preserve immediate B actions for toggles, scenes and moving covers.
    d=selected()
    if not online or not d or not d['available']: return False
    if d['id'].startswith('cover.') and d.get('stop') and d['state'] in ('opening','closing'): return True
    if d['mode']=='activate': return True
    # Light has direct UP/DOWN controls. Climate uses staged setpoint + B.
    # Preserve existing B actions for toggle-only fans/plugs/humidifiers:
    # removing them would make those devices impossible to operate.
    if d['id'].startswith(('light.', 'climate.')): return False
    return bool(d.get('toggle') and d['state'] in ('on','off'))


def b_selects_room():
    # B is free when there is no staged change and no direct action.
    return pending is None and len(registry)>1 and not b_has_direct_action()


def open_rooms():
    global page,index
    page='rooms'; index=next((i for i,r in enumerate(registry) if r['id']==room),0)


def next_room():
    """One B press advances immediately, wrapping without selection screens."""
    if len(registry)<2: return
    ids=[r['id'] for r in registry]
    try: current=ids.index(room)
    except ValueError: current=-1
    choose_room(ids[(current+1)%len(ids)],manual=True)


def short(key):
    global page,index,focus,pending,targets
    if page=='dimmer':
        if key in (BUTTON_A,BUTTON_B,BUTTON_C):
            if key==BUTTON_B and pending: apply()
            else: pending=None; page='main'
        elif key in (BUTTON_UP,BUTTON_DOWN):
            stage(1 if key==BUTTON_UP else -1)
        return
    if page=='rooms' or page=='devices':
        entries=registry if page=='rooms' else categories[focus]['devices'] if categories else []
        if key==BUTTON_A: page='main'; return
        if not entries: return
        index=min(index,len(entries)-1)
        if key==BUTTON_UP: index=(index-1)%len(entries)
        elif key==BUTTON_DOWN: index=(index+1)%len(entries)
        elif key==BUTTON_B:
            if page=='rooms': choose_room(entries[index]['id'],manual=True)
            else: targets[categories[focus]['kind']]=entries[index]['id']; page='main'; pending=None
        return
    if key==BUTTON_A or key==BUTTON_C:
        if categories: focus=(focus+(-1 if key==BUTTON_A else 1))%len(categories); pending=None
    elif key==BUTTON_UP or key==BUTTON_DOWN:
        d=selected()
        if d and d['id'].startswith('light.') and d.get('toggle'):
            light_command('on' if key==BUTTON_UP else 'off')
        else: stage(1 if key==BUTTON_UP else -1)
    elif key==BUTTON_B:
        if b_selects_room(): next_room()
        else: apply()


def long(key):
    global page,index,pending
    if page!='main': return
    if key in (BUTTON_UP,BUTTON_DOWN):
        open_dimmer()
        return
    pending=None
    if key==BUTTON_A and len(registry)>1: open_rooms()
    elif key==BUTTON_B and categories and len(categories[focus]['devices'])>1:
        page='devices'; d=selected(); index=next((i for i,x in enumerate(categories[focus]['devices']) if d and x['id']==d['id']),0)


def fill(x,y,w,h,ink):
    if w>0 and h>0: screen.pen=ink; screen.shape(shape.rectangle(x,y,w,h))
def disc(x,y,r,ink):
    screen.pen=ink; screen.shape(shape.circle(x,y,r))
def text(s,x,y,w,h,size=16,ink=WHITE,align=None):
    screen.font=FONT;screen.pen=ink;old=screen.clip; bounds=rect(x,y,w,h);screen.clip=bounds
    s=str(s)
    try:
        if VECTOR and hasattr(screen,'measure_text'):
            # Preserve room for descenders and anti-aliasing in each clipped row.
            while size>1:
                metrics=screen.measure_text(s,size)
                tw,th=metrics[0],metrics[1]
                if tw<=w-2 and max(size+3,th+2)<=h: break
                if size<=10 and max(size+3,th+2)<=h: break
                size-=1
            if screen.measure_text(s,size)[0]>w-2:
                while len(s)>1 and screen.measure_text(s+'…',size)[0]>w-2: s=s[:-1]
                s+='…'
        screen.text(s,bounds,size if VECTOR else 1,align=(image.CENTER if align is None else align,image.MIDDLE))
    finally: screen.clip=old

def split_label_lines(s, width, size):
    s=' '.join(str(s).replace('·',' ').split())
    if not s:
        return ['']
    if (not VECTOR) or (not hasattr(screen,'measure_text')) or ' ' not in s:
        return [s]
    words=s.split(' ')
    first=''
    index=0
    for i,word in enumerate(words):
        candidate=word if not first else first+' '+word
        if first and screen.measure_text(candidate,size)[0]>width-2:
            index=i
            break
        first=candidate
        index=i+1
    if index>=len(words):
        return [first]
    second=' '.join(words[index:])
    original_second=second
    while len(second)>1 and screen.measure_text(second,size)[0]>width-2:
        second=second[:-1].rstrip()
    if second!=original_second:
        second=second.rstrip(' .,;:-')+'…'
    return [first, second]

def card_label(s, x, y, w, h, single_size=12, two_size=11, ink=WHITE):
    lines=split_label_lines(s, w, single_size)
    if len(lines)==1:
        text(lines[0], x, y, w, h, single_size, ink)
        return False
    line_h=h//2
    text(lines[0], x, y, w, line_h, two_size, ink)
    text(lines[1], x, y+line_h, w, h-line_h, two_size, ink)
    return True

# Font Awesome Free 6.7.2 (CC BY 4.0): consistent solid 24px glyphs.
# Converted offline to simplified PicoVector contours; no runtime image assets.
# All category icons share the same 28x28 bounds and optical centre.
_ICON_PATHS = {
    'climate': (((12.75, 2.0), (11.0, 2.75), (8.75, 6.0), (8.75, 15.0), (7.5, 17.0), (7.25, 20.25), (9.5, 24.25), (11.75, 25.5), (15.0, 25.75), (19.0, 23.5), (20.25, 21.25), (20.5, 18.0), (19.0, 15.0), (18.75, 5.25), (16.75, 2.75), (15.0, 2.0)), ((13.25, 4.75), (15.0, 5.0), (16.25, 6.5), (16.25, 15.5), (17.75, 18.25), (17.0, 21.5), (14.75, 23.0), (12.0, 22.5), (10.0, 20.0), (10.0, 18.25), (11.5, 15.5), (11.5, 6.5)), ((13.5, 11.0), (13.25, 17.0), (12.0, 18.0), (11.75, 19.75), (12.75, 21.0), (14.5, 21.25), (15.75, 20.25), (16.0, 18.5), (14.5, 17.0), (14.5, 11.25))),
    'light': (((10.25, 21.5), (11.0, 24.5), (13.0, 25.75), (16.25, 25.0), (17.5, 23.0), (17.5, 21.5)), ((10.75, 2.5), (9.0, 3.5), (6.25, 7.0), (5.75, 8.75), (6.25, 13.25), (10.25, 19.75), (17.5, 19.75), (21.75, 12.5), (22.0, 9.0), (20.5, 5.25), (17.0, 2.5), (15.25, 2.0)), ((14.25, 4.75), (14.75, 6.0), (11.5, 7.25), (10.25, 9.25), (10.25, 10.5), (9.0, 11.0), (8.5, 9.0), (9.25, 7.25), (11.0, 5.5))),
    'cover': (((2.25, 5.0), (2.0, 22.0), (3.5, 24.0), (23.5, 24.25), (25.5, 22.75), (25.75, 5.75), (24.25, 3.75), (4.25, 3.5)), ((4.75, 7.5), (6.0, 6.25), (21.75, 6.25), (22.75, 7.0), (23.0, 8.25), (21.75, 9.5), (6.0, 9.5), (5.0, 8.75))),
    'fan': (((13.5, 2.0), (10.5, 3.5), (8.5, 6.25), (8.0, 10.75), (8.75, 12.75), (2.75, 12.5), (2.0, 14.25), (3.5, 17.25), (5.75, 19.0), (8.0, 19.75), (10.75, 19.75), (12.75, 19.0), (12.5, 25.0), (14.25, 25.75), (17.25, 24.25), (19.0, 22.0), (19.75, 19.75), (19.75, 17.0), (19.0, 15.0), (25.0, 15.25), (25.75, 13.5), (24.25, 10.5), (21.5, 8.5), (17.0, 8.0), (15.0, 8.75), (15.25, 2.75)), ((13.5, 12.25), (14.75, 12.5), (15.5, 13.5), (15.25, 14.75), (14.25, 15.5), (13.0, 15.25), (12.25, 14.25), (12.5, 13.0))),
    'humidifier': (((13.25, 2.0), (7.75, 9.5), (5.25, 15.0), (5.0, 18.25), (6.5, 22.0), (8.75, 24.25), (12.5, 25.75), (15.25, 25.75), (19.0, 24.25), (21.25, 22.0), (22.5, 19.25), (22.75, 16.0), (20.25, 10.0), (14.75, 2.25)), ((8.25, 16.75), (9.5, 17.25), (9.5, 18.5), (10.75, 20.5), (14.0, 21.75), (13.5, 23.0), (11.25, 22.75), (8.5, 20.5), (7.75, 18.75))),
    'switch': (((5.5, 9.75), (5.0, 11.25), (6.5, 12.5), (6.5, 15.0), (7.5, 17.75), (9.25, 19.75), (12.5, 21.25), (12.75, 25.25), (13.5, 25.75), (14.75, 25.5), (15.25, 24.75), (15.25, 21.25), (18.5, 19.75), (20.25, 17.75), (21.25, 15.0), (21.25, 12.5), (22.75, 11.25), (22.5, 10.0), (21.75, 9.5)), ((18.0, 2.0), (17.0, 3.0), (17.0, 7.75), (19.75, 7.75), (19.75, 3.0), (19.25, 2.25)), ((9.0, 2.0), (8.0, 3.0), (8.0, 7.75), (10.75, 7.75), (10.75, 3.0), (10.25, 2.25))),
    'scene': (((20.5, 15.25), (19.5, 17.75), (16.75, 19.0), (16.75, 19.5), (19.5, 20.75), (20.25, 23.0), (21.0, 22.75), (22.0, 20.25), (24.5, 19.25), (22.25, 18.25)), ((5.5, 4.75), (4.75, 7.0), (2.0, 8.25), (2.0, 8.75), (4.5, 9.75), (6.0, 12.5), (7.0, 10.0), (9.5, 9.0), (9.75, 8.25), (7.5, 7.5), (6.25, 4.75)), ((22.0, 3.5), (19.75, 3.75), (3.75, 19.75), (3.5, 22.0), (5.75, 24.25), (8.0, 24.0), (24.0, 8.0), (24.25, 5.75)), ((21.25, 5.75), (22.0, 6.75), (17.5, 11.0), (16.75, 10.0)), ((12.5, 3.25), (11.75, 5.0), (10.0, 5.75), (11.75, 6.75), (12.5, 8.5), (13.25, 6.75), (15.0, 6.0), (13.25, 5.0))),
}
_ICON_SHAPES = {}

def icon(kind,x,y,ink,dim=False):
    # Reconstruct each Font Awesome icon once; holes remain separate contours
    # in the cached PicoVector custom shape. All glyphs use a 28px slot.
    symbol = _ICON_SHAPES.get(kind)
    if symbol is None:
        paths = _ICON_PATHS.get(kind, ())
        contours = [[vec2(px, py) for px, py in contour] for contour in paths]
        if not contours:
            return
        symbol = shape.custom(*contours)
        _ICON_SHAPES[kind] = symbol
    screen.pen = MUTED if dim else ink
    symbol.transform = mat3().translate(x-14, y-14)
    screen.shape(symbol)

def fmt(v):
    s = '%g' % v
    return s.replace('.', ',') if curnt_ui.language() == 'de' else s


def room_measurements(status):
    stats = []
    t, h = status.get('temperature'), status.get('humidity')
    if t is not None:
        stats.append(curnt_ui.tr('Ist ', 'Actual ') + fmt(t) + ' ' + str(status.get('temperature_unit') or '°C'))
    elif status.get('temperature_enabled'):
        stats.append(curnt_ui.tr('Ist —', 'Actual —'))
    if h is not None:
        stats.append(curnt_ui.tr('Feuchte ', 'Humidity ') + fmt(h) + ' %')
    elif status.get('humidity_enabled'):
        stats.append(curnt_ui.tr('Feuchte —', 'Humidity —'))
    return ' · '.join(stats)

def value(d,p=None):
    if not d or not d['available']: return 'Offline'
    if p and p['action'] in ('open','close'): return curnt_ui.tr('Auf', 'Open') if p['action']=='open' else curnt_ui.tr('Zu', 'Closed')
    v=p['value'] if p and p['action']=='set' else d.get('value')
    if d['id'].startswith('light.') and d['state']=='off' and p is None: return curnt_ui.tr('Aus', 'Off')
    if d['mode']=='value' and v is not None: return fmt(v)+('°' if d['id'].startswith('climate.') else '%')
    if d['mode']=='activate': return curnt_ui.tr('Bereit', 'Ready')
    return {'on':curnt_ui.tr('An', 'On'),'off':curnt_ui.tr('Aus', 'Off'),'open':curnt_ui.tr('Offen', 'Open'),'closed':curnt_ui.tr('Zu', 'Closed'),'opening':curnt_ui.tr('Öffnet', 'Opening'),'closing':curnt_ui.tr('Schließt', 'Closing')}.get(d['state'],'—')

def stroke_segment(x1,y1,x2,y2,ink):
    dx,dy=x2-x1,y2-y1
    length=math.sqrt(dx*dx+dy*dy)
    if not length: return
    ox,oy=-dy/length,dx/length
    screen.pen=ink
    screen.shape(shape.custom([vec2(x1+ox,y1+oy),vec2(x2+ox,y2+oy),vec2(x2-ox,y2-oy),vec2(x1-ox,y1-oy)]))

def footer_nav_arrow(cx, cy, direction, ink=WHITE):
    if direction=='left':
        stroke_segment(cx+8, cy-7, cx-2, cy, ink)
        stroke_segment(cx-2, cy, cx+8, cy+7, ink)
    else:
        stroke_segment(cx-8, cy-7, cx+2, cy, ink)
        stroke_segment(cx+2, cy, cx-8, cy+7, ink)

# Header ends at screen y=22, so a divider at 217 gives an equally high
# 23px footer (including its divider): never allocate separate footer heights.
FOOTER_DIVIDER_Y=217
FOOTER_MIDDLE_Y=228

def footer(a,b,c):
    if curnt_ui.orbit.spec is not None:
        curnt_ui.orbit.footer(screen,image,rect,shape,color,FONT,VECTOR,"room",(a,b,c));return
    fill(7,FOOTER_DIVIDER_Y,306,1,EDGE)
    # All three footer elements use the *same actual vertical centre*.
    for cx,label,ink in ((CONTROL_A_X,a,WHITE),(CONTROL_B_X,b,GREEN if pending else WHITE),(CONTROL_C_X,c,WHITE)):
        if not label: continue
        if label=='<':
            footer_nav_arrow(cx, FOOTER_MIDDLE_Y, 'left', ink)
            continue
        if label=='>':
            footer_nav_arrow(cx, FOOTER_MIDDLE_Y, 'right', ink)
            continue
        width=108 if cx==CONTROL_B_X else 100
        size=12 if len(label)>10 else 13
        text(label, cx-width//2, FOOTER_MIDDLE_Y-10, width, 20, size, ink)

def draw():
    fill(0,0,320,240,BG)
    curnt_ui.header(screen,image,rect,shape,color,badge,FONT,VECTOR,'ROOM CONTROL',api_ready,context=room_name)
    if page=='dimmer':
        d=selected()
        text(room_name or curnt_ui.tr('Raum', 'Room'),8,28,304,24,18)
        light_ink=device_ink(categories[focus],d) if categories and d else GREEN
        if d: disc(16,71,5,light_ink)
        text(curnt_ui.tr('Helligkeit · ', 'Brightness · ')+(d['name'] if d else curnt_ui.tr('Licht', 'Light')),24,58,288,26,17,MUTED)
        if d and d.get('available') and d.get('mode')=='value':
            val=pending['value'] if pending and pending.get('action')=='set' else d['value']
            text(fmt(val)+' %',8,92,304,53,40,light_ink)
            fill(23,155,274,9,EDGE)
            width=int(274*max(0,min(100,val))/100)
            if width: fill(23,155,width,9,light_ink)
        else: text('Offline',8,106,304,45,32,MUTED)
        text(curnt_ui.tr('Hoch / Runter: Helligkeit', 'Up / Down: Brightness'),8,177,304,23,14,MUTED)
        footer(curnt_ui.tr('Zurück', 'Back'),curnt_ui.tr('Übernehmen', 'Apply') if pending else curnt_ui.tr('Fertig', 'Done'),curnt_ui.tr('Zurück', 'Back'))
        return
    if page in ('rooms','devices'):
        entries=registry if page=='rooms' else categories[focus]['devices'] if categories else []
        text(curnt_ui.tr('Raum wählen', 'Choose room') if page=='rooms' else curnt_ui.tr('Gerät wählen', 'Choose device'),8,27,304,26,18)
        start=max(0,min(index-3,len(entries)-5))
        for i,d in enumerate(entries[start:start+5]):
            y=56+i*29
            if i+start==index: fill(7,y,306,27,EDGE)
            if page=='devices' and categories[focus]['kind']=='light':
                disc(19,y+13,6,device_ink(categories[focus],d))
                text(d['name'],32,y,190,27,15,WHITE,image.LEFT)
            else:
                text(d['name'],13,y,213,27,15,WHITE,image.LEFT)
            if page=='devices': text(value(d),230,y,77,27,14,MUTED,image.RIGHT)
        footer(curnt_ui.tr('Zurück', 'Back'),curnt_ui.tr('Auswählen', 'Select'),'');return
    text(room_name or curnt_ui.tr('Raumsteuerung', 'Room control'),8,23,304,24,19)
    # Room measurements always stay in the header, independent of selected category.
    alerts=room_status.get('diagnostics') or []
    summary=room_measurements(room_status)
    if alerts and curnt_ui.orbit.spec is None:summary='! '+curnt_ui.tr(alerts[0].get('de',''),alerts[0].get('en',''))
    text(summary,7,47,306,19,12,MUTED)
    if not categories:
        text(curnt_ui.tr('Keine Funktionen', 'No controls') if online else curnt_ui.tr('CURNT / HA verbinden', 'Connect CURNT / HA') if room else curnt_ui.tr('Räume in CURNT freigeben', 'Enable rooms in CURNT'),8,85,304,60,18,MUTED)
        footer(curnt_ui.tr('A halten: Liste', 'Hold A: List') if len(registry)>1 else '',curnt_ui.tr('Nächster Raum', 'Next room') if len(registry)>1 else '',''); return
    n=len(categories)
    def card(i,x,y,w,h):
        c=categories[i];kind=c['kind'];k=KINDS.index(kind);d=selected(c)
        ink=device_ink(c,d) if online else MUTED;p=pending if focus==i else None
        rim=ink if focus==i else EDGE
        screen.pen=rim; screen.shape(shape.rounded_rectangle(x,y,w,h,8))
        inset=2 if focus==i else 1
        screen.pen=(color.rgb(48,37,30) if kind=='climate' else color.rgb(45,41,28) if kind=='light' else color.rgb(26,35,43)) if focus==i else PANEL
        screen.shape(shape.rounded_rectangle(x+inset,y+inset,w-2*inset,h-2*inset,7))
        icon(kind,x+w//2,y+19,ink,not online)
        label=(curnt_ui.tr('Coverlicht','Cover lights') if d and d.get('ambient') else d['name'] if d and ('slot_id' in c or (kind=='light' and len(c['devices'])>1)) else
               kind_name(k) if d and d['id']==c['main'] and kind!='scene' else
               (d['name'] if d else kind_name(k)))
        if n==3:
            wrapped=card_label(label,x+3,y+31,w-6,28,12,11,WHITE)
            value_y=y+61 if wrapped else y+58
        else:
            text(label,x+3,y+33,w-6,22,16,WHITE)
            value_y=y+58
        text(value(d,p),x+3,value_y if n==3 else value_y-2,w-6,32 if n==3 else 36,24 if n==3 else 31,WHITE if online else MUTED)
        sub=''
        if d:
            if kind=='climate': sub=curnt_ui.tr('Solltemperatur', 'Target temperature')
            elif kind=='light': sub=curnt_ui.tr('Ein · Aus', 'On · Off') if n==3 else curnt_ui.tr('Hoch Ein · Runter Aus', 'Up On · Down Off')
            elif d.get('ambient'): sub=curnt_ui.tr('Aktiv','Active') if d.get('ambient_status')=='active' else curnt_ui.tr('Bereit','Ready') if d['state']=='on' else curnt_ui.tr('Aus','Off')
            elif d.get('toggle'): sub=curnt_ui.tr('Ein', 'On') if d['state']=='on' else curnt_ui.tr('Aus', 'Off')
            elif kind=='cover': sub='Position' if d['mode']=='value' else ''
            elif kind=='scene': sub=curnt_ui.tr('B aktivieren', 'B: Activate')
        text(sub,x+3,y+94,w-6,18,11,MUTED)
        if d and d.get('value') is not None and kind!='climate' and d['mode']=='value':
            v=p['value'] if p and p['action']=='set' else d['value']; bw=w-18
            screen.pen=EDGE;screen.shape(shape.rounded_rectangle(x+9,y+113,bw,5,2))
            fraction=max(0,min(1,(v-d['min'])/max(1,d['max']-d['min'])))
            if fraction>0:
                screen.pen=ink;screen.shape(shape.rounded_rectangle(x+9,y+113,max(3,int(bw*fraction)),5,2))
    if curnt_ui.orbit.spec is not None:
        o=curnt_ui.orbit;accent=o.pen(color,'','room');panel=o.pen(color,'panel')
        slots=min(n,5);w=306//slots;start=max(0,min(focus-2,n-slots))
        for i in range(start,start+slots):
            c=categories[i];cx=7+(i-start)*w+w//2
            if o.rack():
                o.rack_face(screen,shape,color,cx-w//2+2,72,w-4,38,True)
                if o.velvet():
                    screen.pen=o.led(color) if i==focus else color.rgb(83,88,97);screen.shape(shape.circle(cx,104,2))
                else:fill(cx-8,103,16,3,accent if i==focus else o.pen(color,'track'))
            else:fill(cx-w//2+2,72,w-4,38,accent if i==focus else panel)
            icon(c['kind'],cx,91,accent if o.rack() and i==focus else BG if i==focus else device_ink(c,selected(c)),not online)
        c=categories[focus];d=selected(c);ink=device_ink(c,d)
        if o.rack():o.rack_face(screen,shape,color,7,116,306,78,True)
        else:fill(7,116,306,78,panel);fill(7,116,4,78,accent)
        name=d.get('name','') if d else kind_name(KINDS.index(c['kind']))
        text(name,15,118,290,25,17,accent if o.rack() else WHITE)
        adjustable=bool(d and d.get('available') and d.get('mode')=='value' and isinstance(d.get('value'),(int,float)))
        text(value(d,pending),15,144,290,35 if adjustable else 43,32,o.pen(color,'','timer') if online else MUTED)
        if adjustable:
            v=pending['value'] if pending and pending.get('action')=='set' else d['value']
            lo=d.get('min',0);hi=d.get('max',100)
            if isinstance(lo,(int,float)) and isinstance(hi,(int,float)) and hi>lo and isinstance(v,(int,float)):
                o.meter(screen,shape,color,16,182,288,8,(v-lo)/(hi-lo),'room',True)
    elif n<=3:
        w=(306-(n-1)*5)//n
        for i in range(n): card(i,7+i*(w+5),74,w,120)
    else:
        w=306//n
        for i,c in enumerate(categories):
            x=7+i*w+w//2;k=KINDS.index(c['kind']);ink=device_ink(c,selected(c))
            # Direct light tiles retain their identifying colour even when
            # unfocused; otherwise several identical grey bulbs are ambiguous.
            highlight = i==focus or ('slot_id' in c and c['kind']=='light')
            icon(c['kind'],x,88,ink if highlight else MUTED,(not highlight or not online))
            if 'slot_id' in c and c['kind']=='light' and online:
                # A solid marker distinguishes individually coloured light
                # tiles even on 320x240 when the bulb glyph has a dark centre.
                disc(x+13,75,4,ink)
            if i==focus:fill(x-11,105,22,2,ink)
        # Room status stays visible while category details change.
        c=categories[focus];d=selected();ink=device_ink(c,d);screen.pen=EDGE;screen.shape(shape.rounded_rectangle(7,111,306,88,8));screen.pen=PANEL;screen.shape(shape.rounded_rectangle(9,113,302,84,7))
        label=(curnt_ui.tr('Coverlicht','Cover lights') if d and d.get('ambient') else d['name'] if d and ('slot_id' in c or (c['kind']=='light' and len(c['devices'])>1)) else
               kind_name(KINDS.index(c['kind'])) if d and d['id']==c['main'] else
               d['name'] if d else kind_name(KINDS.index(c['kind'])))
        text(label,12,114,296,22,17,ink)
        text(value(d,pending),12,136,296,36,30)
        text(curnt_ui.tr('Solltemperatur', 'Target temperature') if c['kind']=='climate' else kind_name(KINDS.index(c['kind'])),12,173,296,21,12,MUTED)
    d=selected(); b='OK'
    if pending: b=curnt_ui.tr('Übernehmen', 'Apply')
    elif d and d['id'].startswith('light.'): b=curnt_ui.tr('Raum', 'Room') if len(registry)>1 else ''
    elif d and d.get('toggle'): b=curnt_ui.tr('Aus', 'Off') if d['state']=='on' else curnt_ui.tr('An', 'On')
    elif d and d['mode']=='activate': b=curnt_ui.tr('Aktivieren', 'Activate')
    elif d and d.get('stop') and d['state'] in ('opening','closing'): b=curnt_ui.tr('Stopp', 'Stop')
    else: b=''
    if not online: b='Offline'
    if b_selects_room(): b=curnt_ui.tr('Nächster Raum', 'Next room')
    hint=(curnt_ui.tr('Hoch: Ein · Runter: Aus · 2s: Dimmen', 'Up: On · Down: Off · Hold: Dim') if d and d['id'].startswith('light.') and d.get('mode')=='value' else
          curnt_ui.tr('Hoch: Ein · Runter: Aus', 'Up: On · Down: Off') if d and d['id'].startswith('light.') else
          '' if b_selects_room() else curnt_ui.tr('A halten: Raum', 'Hold A: Room') if len(registry)>1 else '')+(' · ' if len(registry)>1 and len(categories[focus]['devices'])>1 else '')+(curnt_ui.tr('B halten: Geräte', 'Hold B: Devices') if len(categories[focus]['devices'])>1 else '')
    hint = hint.strip(' ·')
    if d and not d.get('available'):
        detail=d.get('diagnostic') or {};hint=curnt_ui.tr(detail.get('de') or 'Nicht verfügbar',detail.get('en') or 'Unavailable')
    if alerts and curnt_ui.orbit.spec is not None and not hint:hint='! '+curnt_ui.tr(alerts[0].get('de',''),alerts[0].get('en',''))
    if notice and time.ticks_diff(time.ticks_ms(),notice_at)<5000: hint=notice
    text(hint,6,196 if n<=3 else 199,308,18 if n<=3 else 16,12,WHITE if b_selects_room() else MUTED)
    footer('<' if n>1 else '',b,'>' if n>1 else '')


def long_feedback_available(key):
    if page != 'main' or not online:
        return False
    if key == BUTTON_A:
        return len(registry) > 1
    if key == BUTTON_B:
        return bool(categories and len(categories[focus]['devices']) > 1)
    return key in (BUTTON_UP,BUTTON_DOWN) and dimmable_light()


def nfc_scan_once():
    # One two-pulse acknowledgment on the first successful reader sample.
    # Repeated NFC polling does not restart the effect.
    uid = read_uid()
    _dock_context.sample(uid)
    nfc_leds.sample(uid, time.ticks_ms())
    return uid


def sync_retained_room(now,ready):
    global _retention_bound,_retention_try
    if not _dock_context.minutes and _retention_bound is False:
        return False
    desired=_dock_context.for_app('room')
    if desired==_retention_bound:
        return False
    if desired is None:
        if _retention_bound is not False and _retention_bound is not None:
            base=_dock_context.room_base
            if base not in [r['id'] for r in registry]:
                base=registry[0]['id'] if registry else None
            if base and base!=room: choose_room(base)
        _retention_bound=None if _dock_context.minutes else False
        return True
    if dock_pending==desired or (scanner.remaining and not scanner.reported):
        return False
    if not ready or not registry or (_retention_try is not None and time.ticks_diff(now,_retention_try)<1000):
        return False
    _retention_try=now
    result=request('dock',{'uid':desired,'retained':True})
    if result is None: return False
    if _retention_bound is False or _retention_bound is None:
        if _dock_context.room_base is None: _dock_context.room_base=room
    target=result.get('room')
    if target and target not in [r['id'] for r in registry]: fetch_rooms()
    if target in [r['id'] for r in registry] and room!=target: choose_room(target)
    elif not target and _dock_context.room_base in [r['id'] for r in registry] and room!=_dock_context.room_base:
        choose_room(_dock_context.room_base)
    _retention_bound=desired
    return True


def run():
    global _retention_bound
    global dock_pending,last_dock_try,dock_active_uid,page,pending,screen_blank,last_user_action,last_poll,last_registry,online,link_was_ready,wifi_connection,api_ready,_CURNT_START_MS
    wifi_connection=WiFiConnection(wifi)
    badge.default_clear=None;screen.antialias=X2
    light.on()
    # Check Wi-Fi first: when HOME preserved the link, no splash is needed.
    _CURNT_START_MS=time.ticks_ms()
    startup=True; held_key=None;held_at=0;long_sent=False;blocked=False
    splash_grace_ms=curnt_ui.STARTUP_SPLASH_GRACE_MS
    last_user_action=time.ticks_ms()
    last_frame_at=None
    last_frame_notice=False
    last_splash=None
    while True:
        _power.power.tick(badge,wifi,KEYS+(BUTTON_HOME,),screen_blank,_power_fetch,_power_cleanup,'room',_curnt_session is not None,light.on)
        redraw=False
        if _curnt_session is not None:
            if _curnt_session.switch_requested():
                nfc_leds.cancel()
                hold_leds.cancel()
                hold_leds.render(0, time.ticks_ms())
                # Leaving a dimmer or pending edit must never dispatch a command.
                pending=None
                nfc_sleep()
                categories.clear()
                registry.clear()
                return
            if _curnt_session.pair_pending():
                held_key=None;long_sent=False;blocked=True
                nfc_leds.cancel()
                hold_leds.cancel()
                hold_leds.render(0, time.ticks_ms())
                time.sleep_ms(25)
                badge.poll()
                continue
        now=time.ticks_ms(); held=[k for k in KEYS if badge.held(k) or badge.pressed(k)]
        if held: last_user_action=now
        if screen_blank:
            if held:
                screen_blank=False;blocked=True;held_key=None;long_sent=False;pending=None;online=False;last_poll=None
                redraw=True;last_frame_at=None;last_splash=None
                passive_scanner.pause();dock_active_uid=None
                nfc_leds.cancel()
                if _curnt_session is not None:
                    _curnt_session.display_on()
                    api_ready=False;link_was_ready=False;last_registry=None;startup=True
                light.on()
                hold_leds.cancel()
                hold_leds.render(0, now)
            else:
                # Keep physical button polling alive, but skip Wi-Fi and frame generation.
                try:time.sleep_ms(80)
                except AttributeError:time.sleep(.08)
                badge.poll()
                continue
        if sync_retained_room(now,link_was_ready):
            redraw=True;held_key=None;blocked=True
        if (startup and not api_ready) or (_dock_context.minutes and _dock_context.for_app('room')!=_retention_bound):
            held_key=None;long_sent=False;blocked=True
            hold_leds.cancel()
        if len(held)>1: blocked=True;held_key=None
        elif not held:
            if held_key is not None and not long_sent and not blocked:
                short(held_key)
                redraw=True
            held_key=None;long_sent=False;blocked=False
        elif not blocked:
            k=held[0]
            if k!=held_key:
                held_key=k;held_at=now;long_sent=False
                hold_leds.observe(k if long_feedback_available(k) else None,now)
            elif (not long_sent and time.ticks_diff(now,held_at)>=HOLD_MS
                  and (k in (BUTTON_A,BUTTON_B) or (k in (BUTTON_UP,BUTTON_DOWN) and dimmable_light()))):
                hold_leds.complete()
                long(k);long_sent=True
                redraw=True
        # One physical button, one active ramp. Release/multi-press cancels.
        hold_leds.observe(held_key if (held and held_key==held[0] and not blocked
                          and not long_sent and long_feedback_available(held_key)) else None, now)
        # Connect at short intervals, but don't poll the master until joined.
        light.tick(now)
        link_ready=bool(SERVER_URL and API_TOKEN) and wifi_connection.ready(now)
        if link_ready and not link_was_ready:
            last_registry=None;last_poll=None
            redraw=True
        elif link_was_ready and not link_ready:
            # Prevent stale HA values from remaining actionable during Wi-Fi loss.
            online=False;api_ready=False;pending=None
            _confirmations.clear()
            redraw=True
        link_was_ready=link_ready
        if link_ready and held_key is None and page=='main':
            if last_registry is None or time.ticks_diff(now,last_registry)>= (60000 if api_ready else 1500):
                fetch_rooms();redraw=True
            if _scoped_reads and confirmation_due(time.ticks_ms()):
                fetch_confirmations();redraw=True
            elif last_poll is None or confirmation_due(time.ticks_ms()) or time.ticks_diff(now,last_poll)>=10000:
                fetch_state();redraw=True
        if NFC_ENABLED:
            try:
                fn=getattr(badge,'usb_connected',None)
                present=fn() if callable(fn) else None
                if present is not None:
                    removed = scanner.connected is True and present is False
                    event=scanner.tick(present,now,nfc_scan_once)
                    if removed or (event and event[0]=='undock'):
                        nfc_leds.absent()
                        _dock_context.sample(None)
                        dock_active_uid=None;dock_pending=None;last_dock_try=None
                        passive_scanner.pause()
                    if event and event[0]=='dock':
                        dock_pending=event[1];last_dock_try=None
                        passive_scanner.active=event[1];passive_scanner.misses=0
                        passive_scanner.next_read=time.ticks_add(now,5000)
                    if not present and not passive_docks and not _dock_context.minutes: dock_pending=None
                # USB-triggered 10x/1s window retains priority. Outside that
                # window, a passive dock checks one tag every five seconds.
                if (passive_docks or (_dock_context.minutes and (present or _dock_context.current()))) and not (scanner.remaining and not scanner.reported):
                    candidate=passive_scanner.tick(now,nfc_scan_once)
                    if candidate and candidate!=dock_active_uid:
                        dock_pending=candidate;last_dock_try=None
                if (passive_docks or _dock_context.minutes) and passive_scanner.active is None and not (scanner.remaining and not scanner.reported):
                    dock_active_uid=None
                if _dock_context.minutes and dock_pending and _dock_context.for_app('room')!=dock_pending:
                    dock_pending=None
                if (link_ready and dock_pending and not nfc_leds.busy(time.ticks_ms())
                        and (last_dock_try is None or time.ticks_diff(now,last_dock_try)>=10000)):
                    last_dock_try=now; result=request('dock',{'uid':dock_pending})
                    if result is not None:
                        if result.get('room') and result['room'] not in [r['id'] for r in registry]:
                            fetch_rooms()
                        if result.get('room') and result['room'] in [r['id'] for r in registry]:
                            if _dock_context.minutes:
                                if _retention_bound in (False,None) and _dock_context.room_base is None: _dock_context.room_base=room
                                _retention_bound=dock_pending
                            choose_room(result['room']);scanner.acknowledge(True);held_key=None;blocked=True
                            redraw=True
                        elif _dock_context.minutes:
                            base=_dock_context.room_base
                            if base not in [r['id'] for r in registry]: base=registry[0]['id'] if registry else None
                            if base and base!=room: choose_room(base);redraw=True
                            _retention_bound=dock_pending
                        # Even an unmapped UID must not hammer the API every poll.
                        dock_active_uid=dock_pending
                        dock_pending=None
            except Exception: pass
        if sync_retained_room(time.ticks_ms(),link_ready): redraw=True;held_key=None;blocked=True
        # The I2C reader can block; use its actual completion time for the
        # local feedback, not the timestamp from before the tag was scanned.
        now=time.ticks_ms()
        # Shared LED owner writes exactly once per frame: no competing NFC
        # setter, no flicker, and the original hold ramp retains priority.
        level = nfc_leds.level(0, now) if hold_leds.key is None else 0
        hold_leds.render(level, now)
        charge=False
        if keep_awake_charging:
            try:charge=badge.usb_connected()
            except Exception:pass
        if idle_seconds>0 and not charge and time.ticks_diff(now,last_user_action)>=idle_seconds*1000:
            pending=None;screen_blank=True
            _confirmations.clear()
            _dock_context.suspend()
            passive_scanner.pause();dock_active_uid=None
            nfc_leds.cancel()
            if NFC_ENABLED: nfc_sleep()
            light.off()
            hold_leds.cancel()
            hold_leds.render(0,now)
            if _curnt_session is not None:
                _curnt_session.display_off()
            continue
        if api_ready: startup=False
        visible_notice=bool(notice and time.ticks_diff(now,notice_at)<5000)
        redraw=(redraw or last_frame_at is None or visible_notice != last_frame_notice
                or time.ticks_diff(now,last_frame_at)>=60000)
        if startup:
            if time.ticks_diff(now,_CURNT_START_MS) >= splash_grace_ms:
                message=(curnt_ui.not_configured_message() if link_ready and app_not_configured else curnt_ui.tr('CURNT-Konfiguration fehlt', 'CURNT configuration missing') if not (SERVER_URL and API_TOKEN) else
                         curnt_ui.tr('CURNT wird verbunden ...', 'Connecting to CURNT ...') if link_ready and startup_error<2 else
                         curnt_ui.tr('CURNT nicht erreichbar', 'CURNT unavailable') if link_ready else curnt_ui.tr('WLAN wird verbunden ...', 'Connecting to Wi-Fi ...'))
                if redraw or last_splash!=message:
                    curnt_ui.splash(screen,image,rect,shape,color,FONT,VECTOR,message,app="room")
                    redraw=True
                    last_splash=message
                else: redraw=False
            else:
                time.sleep_ms(20)
                badge.poll()
                continue
        else:
            if last_splash is not None: redraw=True
            last_splash=None
            if redraw: draw()
        if redraw:
            display.update()
            last_frame_at=now
            last_frame_notice=visible_notice
            if _curnt_session is not None: _curnt_session.first_frame()
        badge.clear()
        badge.poll()
        if _curnt_session is not None:
            time.sleep_ms(35)

if __name__!='__test__':run()
