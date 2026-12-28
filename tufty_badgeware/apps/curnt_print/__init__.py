"""CURNT Print Monitor, Badgeware 3.1.1; no printer credentials on device."""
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
_startup_ui.splash(screen,image,rect,shape,color,font.smart,False,'',app='print')
display.update()
_startup_ui.release_splash()
if _curnt_session is not None:
    _curnt_session.arm_home()


import time
import json
import binascii
import wifi
# Gemeinsamer CURNT-Zugang fuer alle Apps; keine app-lokale config.py.
import sys as _sys
if '/system' not in _sys.path: _sys.path.append('/system')
from curnt_shared_config import SERVER_URL, API_TOKEN, BRIGHTNESS

# Give a preserved connection time to answer before displaying a WLAN splash.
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
    return _power.fetch_state(net_send,wifi,'/system/apps/curnt_print/.master_ip.json','print')
def _power_cleanup():
    light.off()
    if NFC_ENABLED: _sleep_nfc()

import curnt_nfc_context as _nfc_context
_dock_context=_nfc_context.context
try:
    from curnt_shared_config import NFC_ENABLED
    from .pn532_i2c import read_uid as _read_nfc, sleep as _sleep_nfc
except ImportError:
    NFC_ENABLED=False
_print_nfc_at=None
_print_nfc_reported=None
light = curnt_ui.AmbientBrightness(badge,globals().get('set_brightness',lambda _:None),BRIGHTNESS)

BG=color.rgb(18,18,18); WHITE=color.rgb(255,255,255); MUTED=color.rgb(165,165,165)
ORANGE=color.rgb(247,119,33); RED=color.rgb(230,80,80); PANEL=color.rgb(48,48,48)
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
LABELS={'pause':('Pause','Pause'),'resume':('Fortsetzen','Resume'),'cancel':('Abbrechen','Cancel'),'start':('Starten','Start'),'delete':('Datei löschen','Delete file')}

def action_label(action):
    return curnt_ui.tr(*LABELS[action])
BASE='/api/tufty/print/'
printers=[]; selected=0; state={}; frame=None; source='none'; mode='camera'; page='monitor'
menu=[]; index=0; folder='/usb'; file_selected=None; pending=None; armed=False; notice=''; notice_at=0
last_poll=None; last_image=None; last_registry=None; connected=False; full=False
api_ready=False; startup_error=0


def enc(value):
    return ''.join(chr(b) if (48<=b<=57 or 65<=b<=90 or 97<=b<=122 or b in (45,46,95,126)) else '%%%02X'%b for b in str(value).encode('utf-8'))


try:
    from .net_fallback import send as net_send, WiFiConnection
except ImportError:
    from net_fallback import send as net_send, WiFiConnection

wifi_connection = None
link_was_ready = False

app_not_configured = False


def request(endpoint, payload=None):
    global app_not_configured
    if endpoint=='printers': app_not_configured=False
    if not SERVER_URL or not API_TOKEN: return None
    response=None
    try:
        headers={'Authorization':'Bearer '+API_TOKEN,'Content-Type':'application/json'}
        response=net_send(SERVER_URL,BASE+endpoint,payload,headers,wifi,'/system/apps/curnt_print/.master_ip.json')
        data=response.json()
        if endpoint=='printers' and response.status_code==409 and isinstance(data,dict) and data.get('error')=='app_not_configured':
            curnt_ui.apply_language(data);app_not_configured=True
            return None
        if response.status_code == 200 and isinstance(data,dict): return data
        if isinstance(data,dict) and data.get('error'): return data
    except Exception: pass
    finally:
        if response is not None:
            try: response.close()
            except Exception: pass
    return None


def pid(): return printers[selected]['id'] if printers and selected<len(printers) else ''


def say(message):
    global notice,notice_at
    notice=message; notice_at=time.ticks_ms()


def refresh_registry():
    global printers,selected,last_registry,frame,state,source,last_poll,last_image,api_ready,startup_error,notice,notice_at
    last_registry=time.ticks_ms(); data=request('printers')
    if not data or 'printers' not in data:
        api_ready=False; startup_error+=1; return
    if curnt_ui.apply_language(data):
        notice,notice_at='',0
    api_ready=True; startup_error=0
    old=pid(); printers=data['printers']; selected=next((i for i,p in enumerate(printers) if p['id']==old),0)
    if old!=pid(): frame=None; source='none'; state={}; last_poll=None; last_image=None
    light.configure(data)
    _dock_context.configure(data)


def poll_print_nfc(now, ready):
    global _print_nfc_at,_print_nfc_reported
    if not NFC_ENABLED or not _dock_context.minutes: return
    if _print_nfc_at is not None and time.ticks_diff(now,_print_nfc_at)<5000: return
    _print_nfc_at=now
    try: uid=_read_nfc()
    except Exception: uid=None
    uid=_dock_context.sample(uid)
    if uid and uid!=_print_nfc_reported and ready:
        # Use the same authenticated NFC registry, not a printer action.
        response=None
        try:
            response=net_send(SERVER_URL,'/api/tufty/nfc/scan',{'uid':uid},
                 {'Authorization':'Bearer '+API_TOKEN,'Content-Type':'application/json'},
                 wifi,'/system/apps/curnt_print/.master_ip.json')
            if response.status_code==200: _print_nfc_reported=uid
        except Exception: pass
        finally:
            if response is not None:
                try: response.close()
                except Exception: pass
    if not uid: _print_nfc_reported=None


def refresh_state():
    global state,connected,last_poll,frame,source,last_image,notice,notice_at
    last_poll=time.ticks_ms()
    if not pid(): connected=False; state={}; return
    result=request('state?printer='+enc(pid()))
    if not result or 'state' not in result:
        connected=False; state={}; frame=None; source='none'; return
    if result.get('job_id')!=state.get('job_id') or result.get('name')!=state.get('name'):
        frame=None; source='none'; last_image=None
    if curnt_ui.apply_language(result):
        notice,notice_at='',0
    state=result; connected=True
    _dock_context.configure(result)


def refresh_image():
    global frame,source,last_image
    last_image=time.ticks_ms()
    if not pid(): return
    result=request('image?printer='+enc(pid())+'&mode='+mode)
    frame=None; source='none'
    if not result or not result.get('jpeg'): return
    try:
        frame=image.load(binascii.a2b_base64(result['jpeg']),320,240)
        source=result.get('source','none')
    except Exception: pass


def open_actions():
    global menu,index,page
    menu=[{'label':action_label(a),'action':a} for a in state.get('actions',[]) if a in ('pause','resume','cancel')]
    if any(a in state.get('actions',[]) for a in ('start','delete')): menu.append({'label':curnt_ui.tr('Druckdateien', 'Print files'),'action':'files'})
    if not menu: say(curnt_ui.tr('Keine Steuerung verfügbar', 'No controls available')); return
    index=0; page='actions'


def open_files(path):
    global folder,menu,index,page
    result=request('files?printer='+enc(pid())+'&folder='+enc(path))
    if not result or 'files' not in result: say(curnt_ui.tr('Dateiliste nicht verfügbar', 'File list unavailable')); return
    folder=path; menu=[]
    if path!='/usb': menu.append({'label':'..','folder':True,'path':path.rsplit('/',1)[0]})
    menu.extend(dict(f,label=f['name']) for f in result['files']); index=0; page='files'


def prepare(action,target):
    global pending,armed,page
    chosen=pid(); current=state.get('state')
    say(curnt_ui.tr('Wird geprüft …','Checking …')); draw(); display.update()
    result=request('prepare',{'printer':chosen,'action':action,'target':target,'state':current})
    if not result or not result.get('nonce'): say(curnt_ui.tr('Aktion nicht verfügbar', 'Action unavailable')); return
    if result.get('action')!=action: say(curnt_ui.tr('Aktion abgelehnt', 'Action rejected')); return
    pending={'nonce':result['nonce'],'action':action,'printer':chosen,'printer_name':result['printer'],'name':result['name'],'at':time.ticks_ms(),'ttl':min(15000,int(result['expires_in'])*1000)}
    armed=False; page='confirm'; say(''); draw(); display.update()


def confirm():
    global pending,armed,page,last_poll,last_image
    p=pending; pending=None; armed=False; page='monitor'
    if not p: return
    if time.ticks_diff(time.ticks_ms(),p['at'])>=p['ttl'] or p['printer']!=pid(): say(curnt_ui.tr('Bestätigung abgelaufen', 'Confirmation expired')); return
    say(curnt_ui.tr('Wird ausgeführt …','Working …')); draw(); display.update()
    result=request('confirm',{'printer':p['printer'],'nonce':p['nonce']})
    if result and result.get('ok') is True: say(curnt_ui.tr('Befehl angenommen', 'Command accepted'))
    elif result and result.get('outcome')=='rejected': say(curnt_ui.tr('Befehl abgelehnt', 'Command rejected'))
    else: say(curnt_ui.tr('Ergebnis unklar – Status prüfen', 'Uncertain result – check status'))
    last_poll=None; last_image=None  # never retry a command


def fill(x,y,w,h,ink):
    if w>0 and h>0:
        screen.pen=ink; screen.shape(shape.rectangle(x,y,w,h))


def label(text,x,y,w,h,size=16,ink=WHITE,align=None):
    screen.font=FONT; screen.pen=ink; bounds=rect(x,y,w,h); old=screen.clip; screen.clip=bounds
    try: screen.text(str(text),bounds,size if VECTOR else 1,align=(align if align is not None else image.LEFT,image.MIDDLE))
    finally: screen.clip=old


def centered(text,y,h,size=16,ink=WHITE): label(text,9,y,302,h,size,ink,image.CENTER)


def footer(a,b,c):
    if curnt_ui.orbit.spec is not None:
        curnt_ui.orbit.footer(screen,image,rect,shape,color,FONT,VECTOR,"print",(a,b,c));return
    fill(0,209,320,1,PANEL)
    # Same rc80 hardware anchors as Music and Room.
    for cx,caption in ((CONTROL_A_X,a),(CONTROL_B_X,b),(CONTROL_C_X,c)):
        if caption:label(caption,cx-50,212,100,27,13,WHITE,image.CENTER)


def duration(v):
    if not isinstance(v,(int,float)) or v<0: return '--:--'
    return '%d:%02d'%(int(v)//3600,int(v)//60%60)


def temperature(v): return '%d°C'%round(v) if isinstance(v,(int,float)) else '–'


def picture(x,y,w,h):
    if frame is None: return False
    try:
        # Blit supports a destination rectangle; use bounded decoded dimensions for no upscale.
        factor=min(w/frame.width,h/frame.height,1)
        fw=max(1,int(frame.width*factor)); fh=max(1,int(frame.height*factor))
        screen.blit(frame,rect(x+(w-fw)//2,y+(h-fh)//2,fw,fh))
        return True
    except Exception: return False


def printer_status_label(value):
    # Display only; preserve the raw state for command preconditions.
    labels = {
        'IDLE': ('BEREIT', 'IDLE'), 'READY': ('BEREIT', 'READY'),
        'PRINTING': ('DRUCKT', 'PRINTING'), 'RUNNING': ('DRUCKT', 'PRINTING'),
        'PAUSED': ('PAUSIERT', 'PAUSED'), 'PAUSING': ('PAUSIERT …', 'PAUSING'),
        'RESUMING': ('FORTSETZEN', 'RESUMING'), 'FINISHED': ('FERTIG', 'FINISHED'),
        'STOPPED': ('GESTOPPT', 'STOPPED'), 'CANCELLED': ('ABGEBROCHEN', 'CANCELLED'),
        'CANCELED': ('ABGEBROCHEN', 'CANCELLED'), 'ERROR': ('FEHLER', 'ERROR'),
        'ATTENTION': ('ACHTUNG', 'ATTENTION'), 'BUSY': ('BESCHÄFTIGT', 'BUSY'),
        'HEATING': ('HEIZT', 'HEATING'), 'PREPARING': ('VORBEREIT.', 'PREPARING'),
        'PREPARE': ('VORBEREIT.', 'PREPARING'), 'STARTING': ('STARTET', 'STARTING'),
        'STOPPING': ('STOPPT', 'STOPPING'), 'ABORTING': ('BRICHT AB', 'ABORTING'),
        'OFFLINE': ('OFFLINE', 'OFFLINE'), 'UNAVAILABLE': ('N. VERFÜGBAR', 'UNAVAILABLE'),
        'UNKNOWN': ('UNBEKANNT', 'UNKNOWN'),
        'OPERATIONAL': ('BEREIT', 'READY'), 'CONNECTING': ('VERBINDET', 'CONNECTING'),
    }
    return curnt_ui.tr(*labels.get(str(value).strip().upper(), ('UNBEKANNT', 'UNKNOWN')))


def draw():
    screen.pen=BG; screen.clear()
    curnt_ui.header(screen,image,rect,shape,color,badge,FONT,VECTOR,'PRINT MONITOR',api_ready)
    if page=='confirm' and pending:
        p=pending; centered(action_label(p['action'])+'?',32,32,26,RED if p['action'] in ('cancel','delete') else ORANGE)
        centered(p['printer_name'],66,24,18); centered(p['name'] or curnt_ui.tr('Aktueller Druck', 'Current print'),94,35,14)
        centered(curnt_ui.tr('Willst du das wirklich?', 'Are you sure?'),132,28,17)
        centered(curnt_ui.tr('Loslassen, dann B drücken', 'Release, then press B') if not armed else curnt_ui.tr('Nochmals B zum Bestätigen', 'Press B again to confirm'),164,24,13,MUTED)
        footer(curnt_ui.tr('A: Nein', 'A: No'),curnt_ui.tr('B: Ja', 'B: Yes') if armed else curnt_ui.tr('Warten', 'Wait'),curnt_ui.tr('C: Nein', 'C: No')); return
    if page in ('actions','files','file_actions'):
        centered(curnt_ui.tr('Druckdateien', 'Print files') if page=='files' else curnt_ui.tr('Druckersteuerung', 'Printer controls'),28,26,19)
        start=max(0,index-4)
        for i,item in enumerate(menu[start:start+5]):
            y=59+i*28
            if start+i==index: fill(6,y,308,26,PANEL)
            label(action_label(item['action']) if item.get('action') in LABELS else curnt_ui.tr('Druckdateien','Print files') if item.get('action')=='files' else item['label'],13,y,294,26,16,ORANGE if start+i==index else WHITE)
        if not menu: centered(curnt_ui.tr('Keine Dateien', 'No files'),95,32,18,MUTED)
        footer(curnt_ui.tr('Zurück', 'Back'),notice if notice and time.ticks_diff(time.ticks_ms(),notice_at)<5000 else curnt_ui.tr('Auswählen', 'Select'),''); return
    if full:
        if curnt_ui.orbit.spec is not None:curnt_ui.orbit.image_frame(screen,shape,color,0,25,320,183,"print")
        if not (picture(5,30,310,173) if curnt_ui.orbit.spec is not None else picture(0,25,320,183)): centered(curnt_ui.tr('Kein Bild verfügbar', 'No image available'),91,42,19,MUTED)
        footer(curnt_ui.tr('Zurück', 'Back'),curnt_ui.tr('Bildquelle', 'Image source'),''); return
    if curnt_ui.orbit.spec is not None:
        orbit_monitor();return
    name=state.get('printer_name') or (printers[selected]['name'] if printers else curnt_ui.tr('Kein Drucker', 'No printer'))
    label(name,9,25,204,24,19); label(printer_status_label(state.get('state','OFFLINE')),212,25,100,24,14,ORANGE if connected else MUTED,image.RIGHT)
    if not picture(7,51,163,116): label(curnt_ui.tr('Kein Bild', 'No image'),7,77,163,28,16,MUTED,image.CENTER)
    label(curnt_ui.tr('Kamera', 'Camera') if source=='camera' else curnt_ui.tr('Modell', 'Model') if source=='model' else '',9,167,161,16,11,MUTED,image.CENTER)
    label(state.get('name') or '–',176,53,135,28,13); label(curnt_ui.tr('Düse  ', 'Nozzle  ')+temperature(state.get('nozzle')),176,81,135,23,15)
    label(curnt_ui.tr('Bett   ', 'Bed   ')+temperature(state.get('bed')),176,104,135,23,15); label(curnt_ui.tr('Rest   ', 'Left   ')+duration(state.get('remaining')),176,127,135,23,15)
    label(curnt_ui.tr('Zeit   ', 'Time   ')+duration(state.get('elapsed')),176,150,135,23,15)
    progress=state.get('progress'); progress=max(0,min(100,progress)) if isinstance(progress,(int,float)) else None
    fill(10,185,245,6,PANEL)
    if progress is not None: fill(10,185,int(245*progress/100),6,ORANGE)
    label('%d%%'%progress if progress is not None else '–',258,175,53,25,16,WHITE,image.RIGHT)
    if notice and time.ticks_diff(time.ticks_ms(),notice_at)<5000: centered(notice,192,17,12,ORANGE)
    footer(curnt_ui.tr('Drucker', 'Printer') if len(printers)>1 else '',curnt_ui.tr('Aktionen', 'Actions') if connected and state.get('actions') else '',curnt_ui.tr('Bild', 'Image') if connected and bool(frame) else '')


def orbit_monitor():
    o=curnt_ui.orbit;accent=o.pen(color,'','print');panel=o.pen(color,'panel')
    name=state.get('printer_name') or (printers[selected]['name'] if printers else curnt_ui.tr('Kein Drucker','No printer'))
    label(name,8,27,210,23,17,accent if o.rack() else WHITE);label(printer_status_label(state.get('state','OFFLINE')),218,27,94,23,12,accent if connected else MUTED,image.RIGHT)
    if o.rack():o.rack_face(screen,shape,color,8,53,304,31,True)
    else:fill(8,53,304,31,panel);fill(8,53,3,31,accent)
    job=state.get('job_display') or {};title=job.get('title') or state.get('name') or '–'
    label(title,16,53,287,31,15,accent if o.rack() else WHITE)
    o.image_frame(screen,shape,color,8,91,130,94,'print')
    if not picture(13,96,120,84):label(curnt_ui.tr('Kein Bild','No image'),8,119,130,25,14,MUTED,image.CENTER)
    if o.rack():o.rack_face(screen,shape,color,145,91,167,94,True)
    else:fill(145,91,167,94,panel)
    for i,(name,val) in enumerate(((curnt_ui.tr('Düse','Nozzle'),temperature(state.get('nozzle'))),(curnt_ui.tr('Bett','Bed'),temperature(state.get('bed'))),(curnt_ui.tr('Rest','Left'),duration(state.get('remaining'))),(curnt_ui.tr('Zeit','Time'),duration(state.get('elapsed'))))):
        y=92+i*23;label(name,151,y,74,22,13,MUTED);label(val,225,y,79,22,14,accent if o.rack() else WHITE,image.RIGHT)
    progress=state.get('progress');progress=max(0,min(100,progress)) if isinstance(progress,(int,float)) else None
    o.meter(screen,shape,color,8,192,248,8,(progress or 0)/100,"print")
    label('%d%%'%progress if progress is not None else '–',259,185,53,23,15,o.pen(color,'','timer'),image.RIGHT)
    if notice and time.ticks_diff(time.ticks_ms(),notice_at)<5000:label(notice,8,185,248,23,12,accent)
    footer(curnt_ui.tr('Drucker','Printer') if len(printers)>1 else '',curnt_ui.tr('Aktionen','Actions') if connected and state.get('actions') else '',curnt_ui.tr('Bild','Image') if connected and bool(frame) else '')

def handle(key):
    global page,index,menu,selected,state,frame,source,mode,last_poll,last_image,pending,armed,full,file_selected
    if page=='confirm':
        if key in (BUTTON_A,BUTTON_C): pending=None; armed=False; page='monitor'; say(curnt_ui.tr('Abgebrochen', 'Cancelled'))
        elif key==BUTTON_B and armed: confirm()
        return
    if page in ('actions','files','file_actions'):
        if key==BUTTON_A: page='monitor'; return
        if key==BUTTON_UP: index=max(0,index-1); return
        if key==BUTTON_DOWN: index=min(max(0,len(menu)-1),index+1); return
        if key!=BUTTON_B or not menu: return
        item=menu[index]
        if page=='actions':
            if item['action']=='files': open_files('/usb')
            else: prepare(item['action'],state.get('job_id'))
        elif page=='files':
            if item.get('folder'): open_files(item['path'])
            else:
                file_selected=item; menu=[{'action':a,'label':action_label(a)} for a in ('start','delete') if a in state.get('actions',[]) and (a!='delete' or not item.get('read_only',True))]; index=0; page='file_actions'
        elif file_selected: prepare(item['action'],file_selected['path'])
        return
    if full:
        if key in (BUTTON_A,BUTTON_C): full=False
        elif key==BUTTON_B: mode='model' if mode=='camera' else 'camera'; last_image=None; frame=None; source='none'
        return
    if key==BUTTON_A or key in (BUTTON_UP,BUTTON_DOWN):
        if len(printers)>1:
            selected=(selected+(-1 if key==BUTTON_UP else 1))%len(printers); state={}; frame=None; source='none'; last_poll=None; last_image=None
    elif key==BUTTON_B and connected: open_actions()
    elif key==BUTTON_C and frame is not None: full=True


def run():
    global armed,pending,page,last_poll,last_image,last_registry,link_was_ready,connected,wifi_connection,api_ready,_CURNT_START_MS
    wifi_connection=WiFiConnection(wifi)
    badge.default_clear=None; screen.antialias=X2
    light.on()
    # The HOME-without-reset launcher can preserve the active Wi-Fi link.
    # Do not render a startup splash until the real link state is known.
    _CURNT_START_MS=time.ticks_ms()
    startup=True
    splash_grace_ms=curnt_ui.STARTUP_SPLASH_GRACE_MS
    last_user_action=time.ticks_ms()
    hub_blank=False
    last_frame_at=None
    last_frame_notice=False
    last_splash=None
    while True:
        _power.power.tick(badge,wifi,KEYS+(BUTTON_HOME,),hub_blank,_power_fetch,_power_cleanup,'print',_curnt_session is not None,light.on)
        redraw=False
        if _curnt_session is not None:
            if _curnt_session.switch_requested():
                pending=None;frame=None;state.clear();printers.clear()
                if NFC_ENABLED:
                    try: _sleep_nfc()
                    except Exception: pass
                return
            if hub_blank:
                if any(badge.pressed(k) for k in KEYS):
                    hub_blank=False
                    redraw=True;last_frame_at=None;last_splash=None
                    light.on()
                    _curnt_session.display_on()
                    last_registry=last_poll=last_image=None
                    link_was_ready=False;api_ready=False;startup=True
                    last_user_action=time.ticks_ms()
                    badge.poll()
                    continue
                else:
                    time.sleep_ms(80);badge.poll()
                    continue
            if _curnt_session.pair_pending():
                time.sleep_ms(25);badge.poll()
                continue
        now=time.ticks_ms()
        if _curnt_session is not None and any(badge.pressed(k) for k in KEYS):
            last_user_action=now
        if _curnt_session is not None and time.ticks_diff(now,last_user_action)>=180000:
            pending=None;armed=False;page='monitor'
            hub_blank=True
            light.off()
            if NFC_ENABLED:
                try: _sleep_nfc()
                except Exception: pass
            _curnt_session.display_off()
            continue
        # Association is asynchronous; do not tie the first HTTP request to
        # the five-second printer polling interval.
        light.tick(now)
        link_ready=bool(SERVER_URL and API_TOKEN) and wifi_connection.ready(now)
        if link_ready and not link_was_ready:
            last_registry=None;last_poll=None;last_image=None
            redraw=True
        elif link_was_ready and not link_ready:
            # Don't show stale printer state or leave a confirmation armed.
            connected=False;api_ready=False;pending=None;armed=False
            if page=='confirm':page='monitor'
            redraw=True
        link_was_ready=link_ready
        # Confirmation is never armed on the frame that created the dialog.
        # After all five buttons have been released, only a fresh B press counts.
        pressed=[k for k in KEYS if badge.pressed(k)]
        if _curnt_session is not None: pressed = _curnt_session.menu_presses(pressed)
        was_confirm=page=='confirm'
        if was_confirm:
            if not pending or time.ticks_diff(now,pending['at'])>=pending['ttl']:
                pending=None; armed=False; page='monitor'; say(curnt_ui.tr('Bestätigung abgelaufen', 'Confirmation expired'))
                redraw=True
            elif not armed and not pressed and not any(badge.held(k) for k in KEYS): armed=True
        if startup and not api_ready: pressed=[]
        if len(pressed)==1:
            handle(pressed[0]);redraw=True
        elif len(pressed)>1 and page=='confirm':
            pending=None; armed=False; page='monitor'; say(curnt_ui.tr('Abgebrochen', 'Cancelled'))
            redraw=True
        if page=='monitor' and link_ready:
            if last_registry is None or time.ticks_diff(now,last_registry)>= (60000 if api_ready else 5000):
                refresh_registry();redraw=True
            if last_poll is None or time.ticks_diff(now,last_poll)>=5000:
                refresh_state();redraw=True
            if pid() and (last_image is None or time.ticks_diff(now,last_image)>=10000):
                refresh_image();redraw=True
        poll_print_nfc(time.ticks_ms(),link_ready)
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
                    curnt_ui.splash(screen,image,rect,shape,color,FONT,VECTOR,message,app="print")
                    redraw=True
                    last_splash=message
                else: redraw=False
            else:
                # A fast preserved Wi-Fi link must not flash an obsolete status.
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


if __name__ != '__test__': run()
