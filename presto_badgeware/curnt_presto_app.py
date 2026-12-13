# CURNT Presto 0.7.7 — native UI and authenticated app control.
import time, math, gc, asyncio
import curnt_ota
VERSION="0.7.7"
from presto import Presto
from pngdec import PNG
from curnt_presto_api import read, get, settings as fetch_settings, safe_id
import curnt_presto_api as room_api
import curnt_presto_gfx as gfx
from curnt_presto_ambient import Ambient, pulse_weight

presto=Presto(full_res=True,ambient_light=False,layers=1)
presto.auto_ambient_leds(False)
try:
    import curnt_shared_config as local_config
    gfx.apply_brightness(presto,getattr(local_config,'BRIGHTNESS',None))
except ImportError:
    pass
d=presto.display
assert d.get_bounds()==(480,480)
ASSETS='/curnt_presto_assets/'
BG=d.create_pen(18,18,18); FG=d.create_pen(245,245,245)
MUTED=d.create_pen(153,157,164); TRACK=d.create_pen(38,40,43)
PANEL=d.create_pen(32,34,37)
RGB=((30,215,96),(52,152,219),(247,119,33),(209,63,79))
COLORS=[d.create_pen(*c) for c in RGB]
NAMES=('MUSIC','ROOM','PRINT','TIMER')
png=PNG(d)
# Static logo only during connection setup.
try:
    png.open_file(ASSETS+'splash_start.png'); png.decode(0,0); presto.update()
except Exception as exc: print('CURNT static splash:',exc)
vector=None
font_ok=False
try:
    from picovector import PicoVector, Polygon, Transform, ANTIALIAS_FAST, ANTIALIAS_BEST
    vector=PicoVector(d)
    vector.set_transform(Transform())
    vector.set_antialiasing(ANTIALIAS_BEST)
    loaded=vector.set_font(ASSETS+'Sora.af',24)
    metrics=vector.measure_text('CURNT 0123',0,0)
    font_ok=loaded is not False and len(metrics)==4 and 20<metrics[2]<300 and 5<metrics[3]<70 and abs(metrics[0])<100 and abs(metrics[1])<100
    print('CURNT UI: Sora',font_ok,'metrics',metrics)
except Exception as exc:
    print('CURNT UI vector/font unavailable:',type(exc).__name__,str(exc))
    font_ok=False
if not font_ok:
    raise RuntimeError('CURNT Presto: Sora/PicoVector unavailable')


def box(x,y,w,h,pen):
    d.set_pen(pen); d.rectangle(x,y,w,h)


text_cache={}
def fit_text(s,size,width):
    width=max(0,width-6)
    key=(s,size,width)
    hit=text_cache.get(key)
    if hit is not None:return hit
    vector.set_font_size(size);metrics=vector.measure_text(s,0,0)
    if metrics[2]>width:
        lo=0;hi=len(s)
        while lo<hi:
            mid=(lo+hi+1)//2
            if vector.measure_text(s[:mid]+'...',0,0)[2]<=width:lo=mid
            else:hi=mid-1
        s=s[:lo]+'...' if lo or vector.measure_text('...',0,0)[2]<=width else ''
        metrics=vector.measure_text(s,0,0) if s else (0,0,0,0)
    if len(text_cache)>=128:text_cache.clear()
    text_cache[key]=(s,metrics);return s,metrics

def text(s,x,y,size=22,pen=FG,align='left',width=440,control=False):
    # y is optical vertical centre, rather than a baseline or top edge.
    s=str(s or '')
    if not s: return
    d.set_pen(pen)
    if font_ok:
        s,(dx,dy,w,h)=fit_text(s,size,width)
        if not s:return
        vector.set_font_size(size)
        # Actual glyph bounds, including the offset returned by the library.
        vector.text(s,*gfx.text_origin((dx,dy,w,h),x,gfx.control_text_y(y,size) if control else y+round(size*.23),align))
    else:
        scale=max(0.5,size/14)
        while len(s)>1 and d.measure_text(s,scale)>width: s=s[:-1]
        w=d.measure_text(s,scale)
        d.text(s,int(x-(w/2 if align=='center' else w if align=='right' else 0)),int(y-size/2),width,scale)


def logo(file,x,y):
    try:
        png.open_file(ASSETS+file+'.png'); png.decode(x,y)
    except Exception as exc:
        print('CURNT logo:',type(exc).__name__); text('C',x+18,y+8,28)


# Native drawing on the tested Presto firmware. No hand-built ring polygons.
CX=gfx.CX; CY=gfx.CY; R=gfx.R; STROKE=gfx.STROKE
ROOM_R=142;ROOM_CY=254

def circle(x,y,r,pen):
    gfx.disc(d,vector,x,y,r,pen)

def arc(value,pen,full=False):
    gfx.arc(d,vector,value,pen,full,ROOM_R if page==1 else R,ROOM_CY if page==1 else CY)


def pct(v):
    return max(0,min(100,int(v))) if isinstance(v,(int,float)) else None


def num(v,default=0):
    return v if isinstance(v,(int,float)) else default


def timefmt(n):
    n=max(0,int(num(n)))
    return '%02d:%02d:%02d'%(n//3600,n//60%60,n%60)


def shorttime(n):
    n=max(0,int(num(n)))
    return '%d:%02d'%(n//60,n%60)


# All input and display policy runs locally. No NFC or battery/deep-sleep policy.
import network, binascii, os
wlan=network.WLAN(network.STA_IF)
try:
    wlan.config(pm=network.WLAN.PM_NONE)
    print('CURNT WiFi power saving off')
except (AttributeError,ValueError,OSError) as exc:print('CURNT WiFi PM unsupported:',exc)
page=-1; prior_page=-1; view=0; room_index=0; printer_index=0; room_offset=0; room_selected=None; room_detail=False
state=[None,None,None,None]; received=[0,0,0,0]; last_fetch=[None,None,None,None]
room_picker=False; room_switching=False; room_pick_offset=0
config={}; status=''; net_status=''; EN=False; config_ok=False
try:
    with open('/curnt_presto_language.txt') as f:EN=f.read().strip()=='en'
except OSError:EN=True
last_touch=time.ticks_ms(); last_connect=time.ticks_add(last_touch,-30000)
last_settings=time.ticks_add(last_touch,-30000); last_ota=last_settings
brightness=getattr(local_config,'BRIGHTNESS',0.5) if 'local_config' in globals() else 0.5; asleep=False; swallow=False; booting=True; boot_at=last_touch
idle_confirmed=False; active_known=False; preview=None; timer_seconds=300; timer_unit=1; preset=0
pending=None; confirmation=None; fetch_pending=False; highlighted=-1; reveal_at=None; splash_anim=None
media_items=[]; media_offset=0; media_category=None; media_show=None; media_pending=False
media_cache={}; media_error=''; media_scope=None; media_show_name=''; media_return_offset=0; media_scroll_at=0
MEDIA_TOP=78; MEDIA_BOTTOM=410; MEDIA_ROW=52; MEDIA_TTL=300000
cover_key=None; cover_path='/curnt_presto_cover.tmp'; print_key=None; print_path='/curnt_presto_print.tmp'; image_mode='model'; art_pending=False; print_art_pending=False
last_local_tick=-1; led_started=None; led_phase=0; led_app=-1; ambient=Ambient(); last_led=last_touch; led_sent=[None]*7
REFRESH_MS=(10000,15000,15000,5000)
BACKGROUND_MS=(18000,20000,25000,10000)
# Local command intent survives lagging HA polls, keyed to room and entity.
intent=None; volume_intent=None; volume_pending=None; volume_ack=None; volume_notice=None; command_busy=False; ui_busy=False; dirty=False; boot_message=''; offline_choice=False
last_retry=last_connect; network_ready=False; boot_phase='wifi'; boot_animation_requested=False
player_intent=None; player_ack=None; player_notice=None; action_notice=None
media_start=None; media_start_ack=None; media_start_error=None
swipe_started=False; wifi_attempt=0; last_progress_pos=None; takeover_at=None; takeover_target=None
MENU_FILL=[d.create_pen(*(tuple(round(c*.14) for c in rgb))) for rgb in RGB]
MENU_FOCUS=[d.create_pen(*(tuple(round(c*.28) for c in rgb))) for rgb in RGB]
TRACK=d.create_pen(40,40,40)


def tr(de,en): return en if EN else de

def now(): return time.ticks_ms()

def age(t): return time.ticks_diff(now(),t)

def app_enabled(i): return config_ok and config.get('apps',[False]*4)[i]

def room_devices():
    return [(cat.get('kind'),dev) for cat in (state[1] or {}).get('categories',[]) for dev in cat.get('devices',[])]

def active_device():
    ds=room_devices()
    if room_selected is not None:
        return next((pair for pair in ds if pair[1].get('id')==room_selected),('',{}))
    return ds[0] if ds else ('',{})

def clear(): d.set_pen(BG);d.clear()

def polygon(points,pen):
    q=Polygon();q.path(*[(round(x),round(y)) for x,y in points]);d.set_pen(pen);vector.draw(q)

def line(x1,y1,x2,y2,pen,thick=3):
    length=max(1,math.sqrt((x2-x1)**2+(y2-y1)**2));dx=-(y2-y1)*thick/2/length;dy=(x2-x1)*thick/2/length
    polygon(((x1+dx,y1+dy),(x2+dx,y2+dy),(x2-dx,y2-dy),(x1-dx,y1-dy)),pen)

def outline(points,pen,thick=3):
    for i in range(len(points)-1):line(*points[i],*points[i+1],pen,thick)

def joined_path(points,pen,thick=4):
    outline(points,pen,thick)
    for x,y in points:circle(x,y,max(1,thick//2),pen)

def icon(i,x,y,pen):
    # Native-resolution geometries, identical stroke weight across all apps.
    if i==0:
        q=Polygon();q.circle(x,y,29,4);d.set_pen(pen);vector.draw(q);circle(x,y,4,pen)
        joined_path(((x-16,y-13),(x-10,y-19)),pen,4)
        joined_path(((x+10,y+19),(x+16,y+13)),pen,4)
    elif i==1:
        joined_path(((x-29,y-4),(x,y-28),(x+29,y-4),(x+22,y-4),(x+22,y+25),(x+6,y+25),(x+6,y+8),(x-6,y+8),(x-6,y+25),(x-22,y+25),(x-22,y-4),(x-29,y-4)),pen,4)
    elif i==2:
        q=Polygon();q.rectangle(x-28,y-27,56,54,(4,4,4,4),4);d.set_pen(pen);vector.draw(q)
        joined_path(((x-20,y-15),(x+20,y-15)),pen,4)
        box(x-6,y-15,12,10,pen);polygon(((x-6,y-5),(x+6,y-5),(x,y+3)),pen)
        joined_path(((x-19,y+15),(x+19,y+15)),pen,4)
    else:
        q=Polygon();q.circle(x,y+3,26,4);d.set_pen(pen);vector.draw(q)
        joined_path(((x,y-23),(x,y-32)),pen,4);joined_path(((x-7,y-32),(x+7,y-32)),pen,4)
        joined_path(((x,y-10),(x,y+3),(x+12,y+9)),pen,4)


# One shared component for all ordinary buttons and cards. Rectangles are
# recorded from the same geometry used to draw them, not from text positions.
FRAME_DISABLED=d.create_pen(64,67,70)
FRAME_FILL=[d.create_pen(*(tuple(18+round(c*.045) for c in rgb))) for rgb in RGB]
FRAME_PRESS=[d.create_pen(*(tuple(18+round(c*.18) for c in rgb))) for rgb in RGB]
frame_cache={}; hit_regions=[]; button_surfaces={}; pressed_rect=None

rounded_shapes={}
def rounded_box(x,y,w,h,pen,r=10):
    r=max(0,min(r,w//2,h//2))
    if r<2:box(x,y,w,h,pen);return
    key=(x,y,w,h,r)
    q=rounded_shapes.get(key)
    if q is None:
        q=Polygon();q.rectangle(x,y,w,h,(r,r,r,r))
        if len(rounded_shapes)>=64:rounded_shapes.clear()
        rounded_shapes[key]=q
    d.set_pen(pen);vector.draw(q)

def frame(x,y,w,h,enabled=True,selected=False,app=None,register=True):
    rect=(x,y,w,h); app=(page if page>=0 else 0) if app is None else app
    pen=FRAME_PRESS[app] if enabled and selected else PANEL if enabled else TRACK
    if register and enabled:hit_regions.append(rect);button_surfaces[rect]=pen
    rounded_box(x,y,w,h,pen,10)
    return rect

def press_feedback(rect,pressed):
    if rect is None or asleep or page<0:return
    if rect==(200,0,280,66):return  # never paint a solid marker over a full-cover header
    x,y,w,h=rect
    if page==0 and view==0 and own_music() and y==CONTROL_Y-26:
        i=CONTROL_X.index(x+36);player_button(i,player_playing(state[0] or {}),False,pressed)
        presto.partial_update(x,y,w,h);return
    if page==1 and rect==(124,204,232,82) and not room_grid():
        # The switch knob itself is the feedback, not a rectangular outline.
        on=active_device()[1].get('state')=='on'
        circle(312 if on else 168,245,32,COLORS[1] if pressed and not on else MUTED if pressed else FG)
        presto.partial_update(124,204,232,82);return
    # Inset marker stays inside rounded corners; restore the actual surface.
    yy=y+h-8
    if w<32 or yy<0 or yy>=480:return
    if page==0 and view==2 and media_category is not None and MEDIA_TOP<=y<MEDIA_BOTTOM and yy>=MEDIA_BOTTOM-2:return
    list_row=page==0 and view==2 and MEDIA_TOP<=y<MEDIA_BOTTOM
    card_row=room_grid() and y<425
    base=button_surfaces.get(rect,BG if list_row else PANEL if card_row else BG)
    box(x+14,yy,w-28,2,COLORS[page] if pressed else base);presto.partial_update(x+14,yy,w-28,2)

def button_at(x,y):
    return next((r for r in hit_regions if gfx.contains(r,x,y)),None)

def btn(label,x,y,w,h,pen=FG,enabled=True,selected=False):
    frame(x,y,w,h,enabled,selected)
    text(label,x+w//2,y+h//2,24 if h>=42 else 20,FG if enabled else MUTED,'center',w-22,True)

header_shapes=None
HEADER_C_POINTS=((36, 28), (35, 31), (34, 33), (31, 35), (28, 37), (25, 37), (22, 37), (19, 36), (17, 34), (14, 32), (13, 29), (12, 26), (12, 23), (12, 20), (14, 17), (16, 15), (18, 13), (21, 11), (24, 11), (27, 11), (29, 12), (32, 13), (34, 15), (35, 17), (36, 20), (32, 20), (31, 19), (30, 17), (29, 16), (27, 15), (25, 15), (23, 15), (21, 15), (20, 16), (18, 18), (17, 20), (16, 22), (16, 24), (16, 26), (17, 28), (18, 29), (19, 31), (21, 32), (23, 33), (25, 33), (27, 33), (29, 32), (30, 31), (31, 30), (32, 28))
def header_logo():
    global header_shapes
    if header_shapes is None:
        tl=Polygon();tl.arc(28,24,12,180,270,2)
        br=Polygon();br.arc(52,48,12,0,90,2)
        glyph=Polygon();glyph.path(*[(16+x,12+y) for x,y in HEADER_C_POINTS])
        header_shapes=(tl,br,glyph)
    tl,br,glyph=header_shapes;accent=COLORS[page]
    d.set_pen(MUTED);vector.draw(tl)
    box(28,12,10,2,MUTED);box(16,24,2,10,MUTED)
    d.set_pen(accent);vector.draw(br)
    box(42,12,22,2,accent);box(62,12,2,36,accent)
    box(16,58,36,2,accent);box(16,38,2,22,accent)
    d.set_pen(FG);vector.draw(glyph)


def context_title():
    room=config.get('room_name','')
    if page==0:
        if media_start is not None or media_start_error is not None:return tr('Wiedergabe','Playback')
        if view==1:return tr('Lautstärke','Volume')
        if view==2:
            if media_category is None:return tr('Musik auswählen','Choose music')
            return {'playlists':tr('Playlist auswählen','Choose playlist'),'podcasts':tr('Podcast auswählen','Choose podcast'),'artists':tr('Künstler auswählen','Choose artist'),'albums':tr('Album auswählen','Choose album'),'tracks':tr('Lieblingssong auswählen','Choose liked song'),'episodes':tr('Folge auswählen','Choose episode')}.get(media_category,tr('Musik auswählen','Choose music'))
    if page==1 and not room_grid() and room_devices():return active_device()[1].get('name') or room
    if page==2:return tr('Druckaktionen','Print actions') if view==2 else tr('Druckvorschau','Print preview') if view==1 else (state[2] or {}).get('printer_name') or room
    if page==3:
        if view==1:return tr('Vorlage auswählen','Choose preset')
        return tr('Restzeit','Remaining') if (state[3] or {}).get('status')=='running' else tr('Alarm','Alarm') if (state[3] or {}).get('status') in ('alarm','firing') else tr('Einstellen','Set time')
    return room


def room_header_available():
    return not current_notice() and not room_picker and not confirmation and bool(config.get('room_name')) and context_title()==config.get('room_name') and len(config.get('rooms',[]))>1


def header(divider=True):
    # The logo remains a 48px graphic with the existing 72x67 home target.
    header_logo()
    name=NAMES[page];context=tr('Raum auswählen','Choose room') if room_picker else context_title();size=28
    right=438 if room_header_available() else 464
    if room_header_available():
        box(447,34,10,2,COLORS[page]);box(451,38,2,2,COLORS[page]);box(449,36,6,2,COLORS[page]);hit_regions.append((200,0,280,66))
    text(name,78,36,size,FG,width=170,control=True)
    vector.set_font_size(size);name_width=round(vector.measure_text(name,0,0)[2]);width=max(1,right-78-name_width-16)
    if vector.measure_text(context,0,0)[2]<=width-6:
        text(context,right,36,size,FG,'right',width,True)
    else:
        # Prefer two readable lines over shrinking the whole header or truncating.
        size=22;vector.set_font_size(size)
        if vector.measure_text(context,0,0)[2]<=width-6:text(context,right,36,size,FG,'right',width,True)
        else:
            cut=max(1,len(context)//2)
            choices=[i for i in range(1,len(context)) if vector.measure_text(context[:i].rstrip(),0,0)[2]<=width and vector.measure_text(context[i:].lstrip(),0,0)[2]<=width]
            if choices:cut=min(choices,key=lambda i:(0 if context[i-1]==' ' or context[i]==' ' else 1,abs(i-len(context)/2)))
            else:
                for i in range(1,len(context)):
                    if vector.measure_text(context[:i],0,0)[2]<=width:cut=i
                    else:break
            text(context[:cut].rstrip(),right,24,size,FG,'right',width,True)
            text(context[cut:].lstrip(),right,48,size,FG,'right',width,True)
    if divider:box(16,72,448,1,TRACK)

def current_notice():
    if not wlan.isconnected():return (tr('WLAN nicht verbunden','Wi-Fi disconnected'),tr('Verbindung wird aufgebaut …','Reconnecting …'),'warning')
    if not network_ready:return (tr('Master nicht erreichbar','Master unavailable'),tr('Verbindung wird aufgebaut …','Reconnecting …'),'warning')
    if page==0 and volume_notice is not None and age(volume_notice[1])<6000:return (volume_notice[0],'','warning')
    if page==0 and player_notice is not None and age(player_notice[1])<6000:return (player_notice[0],'','warning')
    if page==0 and (state[0] or {}).get('raumfeld_job')=='failed':return (tr('Gruppenwechsel fehlgeschlagen','Group change failed'),'','warning')
    if status:return (status,'','warning')
    if action_notice is not None and action_notice[0]==page and age(action_notice[3])<(35000 if action_notice[2]=='progress' else 2400):
        return (action_notice[1],'',action_notice[2])
    return None

NOTICE_BG=d.create_pen(30,33,38); NOTICE_WARN=d.create_pen(242,178,75)
def notice_panel(message,detail='',kind='warning',rect=(76,6,388,60)):
    x,y,w,h=rect; accent=NOTICE_WARN if kind=='warning' else COLORS[page] if page>=0 else FG
    rounded_box(x,y,w,h,NOTICE_BG,10)
    cx=x+22;cy=y+h//2
    if kind=='warning':
        outline(((cx,cy-11),(cx-11,cy+9),(cx+11,cy+9),(cx,cy-11)),accent,2)
        line(cx,cy-4,cx,cy+2,accent,2);circle(cx,cy+6,1,accent)
    elif kind=='success':
        outline(((cx-9,cy),(cx-3,cy+6),(cx+10,cy-7)),accent,3)
    else:
        q=Polygon();q.arc(cx,cy,11,30,300,3);d.set_pen(accent);vector.draw(q)
    size=20 if w>=380 else 19
    vector.set_font_size(size)
    if not detail and vector.measure_text(message,0,0)[2]>w-58:
        size=17;vector.set_font_size(size)
        if vector.measure_text(message,0,0)[2]>w-58:
            cuts=[i for i in range(1,len(message)) if message[i]==' ' and vector.measure_text(message[:i],0,0)[2]<=w-58 and vector.measure_text(message[i+1:],0,0)[2]<=w-58]
            if cuts:
                cut=min(cuts,key=lambda i:abs(i-len(message)/2));message,detail=message[:cut],message[cut+1:]
    text(message,x+42,cy-11 if detail else cy,size,FG,'left',w-52,True)
    if detail:text(detail,x+42,cy+12,15,MUTED,'left',w-52,True)

def footer():
    notice=current_notice()
    if notice:
        # The Home target stays available. Hide the header's room-picker target
        # while its label is covered; no invisible action beneath the notice.
        hit_regions[:]=[r for r in hit_regions if r!=(200,0,280,66)]
        notice_panel(*notice)


# Four diagonal quadrants. Angle convention was verified on the device.
MENU_ANGLES=(225,135,45,315)
MENU_CENTERS=((142,142),(338,142),(338,338),(142,338))
menu_shapes={}

def menu_shape(i,dx,dy,radius,inner):
    key=(i,dx,dy)
    if radius==202 and inner==74 and key in menu_shapes:return menu_shapes[key]
    angle=MENU_ANGLES[i];q=Polygon();q.arc(240+dx,240+dy,radius,angle-45,angle+45,max(1,radius-inner))
    edge=Polygon();edge.arc(240+dx,240+dy,radius,angle-45,angle+45,3)
    if radius==202 and inner==74:menu_shapes[key]=(q,edge)
    return q,edge

def quadrant(x,y):
    if (x-240)**2+(y-240)**2<74**2 or (x-240)**2+(y-240)**2>210**2: return -1
    return (0 if x<240 else 1) if y<240 else (3 if x<240 else 2)

def draw_menu_quadrant(i,fraction=1):
    x,y=MENU_CENTERS[i];radius=max(75,round(74+128*fraction));inner=74
    angle=MENU_ANGLES[i];lift=0
    a=math.radians(90-angle);dx=round(lift*math.cos(a));dy=round(lift*math.sin(a))
    q,edge=menu_shape(i,dx,dy,radius,inner)
    d.set_pen(MENU_FOCUS[i] if app_enabled(i) and highlighted==i else MENU_FILL[i] if app_enabled(i) else PANEL);vector.draw(q)
    if radius>10:
        d.set_pen(COLORS[i] if app_enabled(i) else TRACK);vector.draw(edge)
    if fraction>=.78:
        ix=round(240+(x-240)*.97)+dx;iy=round(240+(y-240)*.97)+dy
        icon(i,ix,iy,COLORS[i] if app_enabled(i) else MUTED)

def menu(fraction=1):
    clear()
    for i in range(4):draw_menu_quadrant(i,fraction)
    logo('hub',203,203)
    notice=current_notice()
    if notice:notice_panel(*notice,rect=(40,410,400,58))
    presto.update()

def menu_highlight(old,new):
    # Redraw only the old/new quadrant. Keep the centre logo and offline footer intact.
    if current_notice():menu();return
    for i in (old,new):
        if i<0:continue
        x=0 if i in (0,3) else 240;y=0 if i in (0,1) else 240
        # Preserve the hub: its 74px square sits inside the 74px radius.
        # Redraw its corresponding part after clearing the quadrant.
        d.set_clip(x,y,240,240)
        try:
            box(x,y,240,240,BG);draw_menu_quadrant(i);logo('hub',203,203)
        finally:d.remove_clip()
        presto.partial_update(x,y,240,240)

def home_target(sx,sy,x,y):
    # Home taps end in the launcher; a deliberate drag may still select an app.
    if (x-sx)**2+(y-sy)**2<48**2:return -1
    return quadrant(x,y)


def splash():
    clear()
    try:png.open_file(ASSETS+'splash_start.png');png.decode(0,0)
    except Exception:text('M3ro',240,240,32,FG,'center')
    label=boot_message or tr('WLAN wird verbunden ...','Connecting Wi-Fi ...')
    text(label,240,414,17,MUTED,'center',430)
    if offline_choice and not curnt_ota.exists(curnt_ota.JOURNAL):btn(tr('Offline fortfahren','Continue offline'),120,438,240,35)
    presto.update()

def boot_logo_effect():
    # Tiny local effect only: no JPEG/PNG sequence, no full-frame redraw loop.
    # Use the known native graphics primitives. A slow first frame skips the rest.
    start=now();box(160,160,160,160,BG);box(0,400,480,80,BG)
    logo('hub',203,203);presto.partial_update(160,160,160,160)
    presto.partial_update(0,400,480,80)
    for i in range(4):
        if age(start)>=280:break
        a=MENU_ANGLES[i];q=Polygon();q.arc(240,240,64,a-45,a+45,3)
        d.set_pen(COLORS[i]);vector.draw(q)
        presto.partial_update(174,174,132,132)
        wait=min(35,max(0,280-age(start)))
        if wait:time.sleep_ms(wait)
    print('CURNT startup logo effect ms',age(start))


def request_render():
    global dirty
    dirty=True


def active_music(s=None):
    s=s if s is not None else state[0] or {}; target=config.get('music_target','')
    return bool(target and s.get('source')==target and s.get('playing') is True)

def own_music(s=None):
    s=s if s is not None else state[0] or {};target=config.get('music_target','')
    return bool(target and s.get('source')==target and s.get('title'))

def takeover_available(s=None):
    s=s if s is not None else state[0] or {};target=config.get('music_target','')
    return bool(network_ready and target and s.get('source') and s.get('source')!=target
                and s.get('playing') is True and target in (s.get('sources') or [])
                and not s.get('pending_dock_transfer') and takeover_at is None)

def check_takeover(s):
    global takeover_at,status,cover_key,art_pending
    if takeover_at is None:return
    if config.get('music_target')!=takeover_target:
        takeover_at=None;return
    if s.get('source')==takeover_target and s.get('playing') is True:
        takeover_at=None;status='';cover_key=None;art_pending=bool(s.get('cover_reference'))
    elif age(takeover_at)>=12000:
        takeover_at=None;status=tr('Übernahme nicht bestätigt','Transfer not confirmed')

def clear_volume(message=None):
    global volume_intent,volume_pending,volume_ack,volume_notice
    volume_intent=None;volume_pending=None;volume_ack=None
    if message:volume_notice=(message,now())

def check_volume(s):
    if volume_intent is None:return
    target,value,_=volume_intent
    if config.get('music_target')!=target or s.get('source')!=target or not s.get('can_volume'):
        clear_volume(tr('Wiedergabeziel geändert','Playback target changed'));return
    if volume_ack is None:return
    if pct(s.get('volume'))==value:clear_volume()
    elif age(volume_ack)>=20000:clear_volume(tr('Lautstärke nicht bestätigt','Volume not confirmed'))

def volume_value(s):
    if preview is not None:return preview
    if volume_intent is not None and volume_intent[0]==config.get('music_target')==s.get('source'):return volume_intent[1]
    return pct(s.get('volume'))

def music_changed(a,b,ignore_volume=False):
    # Compare only visible/interactive state, not volatile clocks or API metadata.
    if a is None or b is None:return a!=b
    keys=('title','artist','album','source','sources','playing','track_id','cover_reference','duration','volume','can_volume','repeat','shuffle','can_repeat','can_shuffle','media_categories','podcast_mode','pending_dock_transfer','raumfeld_action','raumfeld_job','actual_source')
    return any(a.get(k)!=b.get(k) for k in keys if not (ignore_volume and k=='volume'))

def progress_pos(s):
    return min(num(s.get('duration')),num(s.get('position'))+(max(0,num(s.get('sample_age_seconds')))+max(0,age(received[0]))/1000 if s.get('playing') else 0))

def jpeg_show(path,x,y,half=False):
    try:
        import jpegdec
        j=jpegdec.JPEG(d);j.open_file(path);j.decode(x,y,jpegdec.JPEG_SCALE_HALF if half else jpegdec.JPEG_SCALE_FULL);return True
    except Exception as exc:
        print('CURNT image:',type(exc).__name__,str(exc));return False

# Contour layout keeps the 240px Master artwork and a clear header gap.
CONTOUR=(110,94,370,344)
CONTROL_Y=442
CONTROL_X=(52,146,240,334,428)

def contour(ratio,bounds=CONTOUR):
    l,t,r,b=bounds
    for x,y,w,h in ((l,t,4,b-t),(l,t,r-l,4),(r-4,t,4,b-t)):box(x,y,w,h,TRACK)
    h=b-t;w=r-l;n=int((2*h+w)*ratio);a=min(h,n);m=max(0,min(w,n-h));z=max(0,min(h,n-h-w))
    if a:box(l,b-a,4,a,COLORS[0])
    if m:box(l,t,m,4,COLORS[0])
    if z:box(r-4,t,4,z,COLORS[0])

def music_time(seconds,x,y,align='center'):
    value=shorttime(seconds)
    text(value,x,y,26 if len(value)<=5 else 22,FG,align,86 if align=='center' else 104)

def player_feedback():
    p=player_intent
    return p if p is not None and p[1]==config.get('music_target') else None

def player_playing(s):
    p=player_feedback()
    return p[0]=='play' if p and p[0] in ('play','pause') else s.get('playing') is True

speaker_cache={}
def speaker_shapes(x,y):
    if (x,y) in speaker_cache:return speaker_cache[(x,y)]
    q=Polygon()
    for pts in (((-18,-6),(-10,-6),(-1,-14),(-1,14),(-10,6),(-18,6)),((-15,-3),(-9,-3),(-4,-8),(-4,8),(-9,3),(-15,3))):
        q.path(*[(x+dx,y+dy) for dx,dy in pts])
    shapes=[q]
    for radius in (10,18):
        q=Polygon();q.arc(x-2,y,radius,43,137,3);shapes.append(q)
        for angle in (-47,47):
            a=math.radians(angle);q=Polygon();q.circle(round(x-2+(radius-1.5)*math.cos(a)),round(y+(radius-1.5)*math.sin(a)),2);shapes.append(q)
    speaker_cache[(x,y)]=shapes;return shapes

def player_button(i,playing,register=True,pressed=False):
    x=CONTROL_X[i];y=CONTROL_Y;p=player_feedback()
    active=p is not None and i=={'previous':1,'play':2,'pause':2,'next':3}.get(p[0],-1)
    if register:hit_regions.append((x-36,y-26,72,52))
    pen=COLORS[0] if pressed else FG
    if i==2:
        # Solid primary control restores the old play/pause glyph in-place.
        circle(x,y,25,FG if pressed else COLORS[0]);pen=BG
        if playing:box(x-9,y-12,6,24,pen);box(x+3,y-12,6,24,pen)
        else:polygon(((x-7,y-12),(x-7,y+12),(x+12,y)),pen)
    elif i==1:polygon(((x+7,y-11),(x+7,y+11),(x-8,y)),pen);box(x-13,y-11,4,22,pen)
    elif i==3:polygon(((x-7,y-11),(x-7,y+11),(x+8,y)),pen);box(x+9,y-11,4,22,pen)
    elif i==0:
        # Uniform horn contour and continuous native arcs. Cache geometry.
        for q in speaker_shapes(x,y):
            d.set_pen(pen);vector.draw(q)

    else:
        for dy in (-9,0,9):box(x-12,y+dy-1,24 if dy!=9 else 18,3,pen)
    if active:box(x-10,y+22,20,2,FG if i==2 else COLORS[0])

def player_feedback_now(action):
    if page==0 and view==0 and not asleep and own_music():
        i={'previous':1,'play':2,'pause':2,'next':3}.get(action)
        if i is not None:
            player_button(i,player_playing(state[0] or {}),False)
            presto.partial_update(CONTROL_X[i]-36,CONTROL_Y-26,72,52)

def clear_player(message=None):
    global player_intent,player_ack,player_notice
    player_intent=None;player_ack=None
    if message:player_notice=(message,now())

def check_player(s):
    if player_intent is None:return
    action,target,track,started=player_intent
    if target!=config.get('music_target') or s.get('source')!=target:
        clear_player(tr('Wiedergabeziel geändert','Playback target changed'));return
    if player_ack is not None:
        if action in ('play','pause') and s.get('playing') is (action=='play'):clear_player()
        elif action in ('next','previous') and s.get('track_id')!=track:clear_player()
        elif age(player_ack)>=20000:clear_player(tr('Befehl nicht bestätigt','Command not confirmed'))

def control_icons(playing):
    for i in range(5):player_button(i,playing)

def title_lines(title,x,y,size,pen,width=430,control=False):
    title=str(title or '');vector.set_font_size(size)
    def fits(v):return vector.measure_text(v,0,0)[2]<=width-6
    if fits(title):text(title,x,y,size,pen,'center',width,control);return
    # Split at a word boundary when possible, otherwise within a long word.
    lo=0;hi=len(title)
    while lo<hi:
        mid=(lo+hi+1)//2
        if fits(title[:mid]):lo=mid
        else:hi=mid-1
    cut=lo
    space=title.rfind(' ',0,cut+1)
    if space>0:cut=space
    a=title[:cut];b=title[cut:].strip()
    if b and not fits(b):
        for smaller in range(size-1,17,-1):
            vector.set_font_size(smaller)
            if fits(a) and fits(b):size=smaller;break
    step=round(size*.95)
    text(a,x,y-step//2,size,pen,'center',width,control)
    text(b,x,y+step//2,size,pen,'center',width,control)


time_patch_path='/curnt_presto_time.tmp';time_patch_key=None
TIME_REGION=(16,378,128,40)

def restore_time_background():
    s=state[0] or {};key=(s.get('cover_reference'),'full_cover')
    return time_patch_key==key and jpeg_show(time_patch_path,16,378)

def media_start_check(s,fresh=True):
    global media_start,media_start_ack,media_start_error
    if media_start is None:return
    target,label,uri,old_track,old_position,old_playing,started=media_start
    if config.get('music_target')!=target:
        media_start_error=(label,tr('Wiedergabeziel geändert','Playback target changed'));media_start=None;media_start_ack=None;request_render();return
    if fresh and media_start_ack is not None and own_music(s) and s.get('playing') is True:
        changed=(s.get('track_id')!=old_track or not old_playing or (isinstance(s.get('position'),(int,float)) and isinstance(old_position,(int,float)) and s['position']+2<old_position))
        if changed:media_start=None;media_start_ack=None;media_start_error=None;request_render();return
    if age(started)>=35000:
        media_start_error=(label,tr('Wiedergabe nicht bestätigt','Playback not confirmed'));media_start=None;media_start_ack=None;request_render()


def music():
    if media_start is not None:
        notice_panel(tr('Wiedergabe wird gestartet ...','Starting playback ...'),kind='progress',rect=(32,172,416,64))
        title_lines(media_start[1],240,263,24,FG,410,True)
        text(config.get('room_name',''),240,320,21,MUTED,'center',410,True)
        return
    if media_start_error is not None:
        title_lines(media_start_error[0],240,185,26,FG,420,True)
        notice_panel(media_start_error[1],kind='warning',rect=(32,237,416,64))
        btn(tr('Zur Auswahl','Back to selection'),105,365,270,58)
        return
    s=state[0] or {}; target=config.get('music_target','')
    if s.get('raumfeld_job')=='pending':
        notice_panel(tr('Gruppe wird geändert …','Changing group …'),kind='progress',rect=(32,208,416,64));return
    if takeover_at is not None:
        notice_panel(tr('Musik wird übernommen ...','Transferring playback ...'),kind='progress',rect=(32,208,416,64));return
    if view==2:media_screen();return
    if not target:
        text(tr('Wiedergabeziel fehlt','Playback target missing'),240,208,23,FG,'center');text(tr('Im Webinterface zuordnen','Assign in web interface'),240,247,18,MUTED,'center');return
    if not own_music(s):
        if not state[0]:text(tr('Wiedergabedaten werden geladen','Loading playback'),240,180,22,FG,'center');return
        if s.get('raumfeld_action')=='join':
            btn(tr('Musik auswählen','Choose music'),48,110,384,70,COLORS[0])
            if takeover_available(s):btn(tr('Musik übernehmen','Take over playback'),48,198,384,70,COLORS[0])
            btn(tr('Wiedergabe beitreten','Join playback'),48,286 if takeover_available(s) else 198,384,70,COLORS[0])
            text(s.get('source',''),240,385,22,MUTED,'center',390,True);return
        btn(tr('Musik auswählen','Choose music'),48,180 if takeover_available(s) else 220,384,76,COLORS[0])
        if takeover_available(s):
            btn(tr('Musik übernehmen','Take over playback'),48,280,384,76,COLORS[0]);text(s['source'],240,379,22,MUTED,'center',390,True)
        return
    mode=config.get('display_mode','full_cover');full=mode=='full_cover';cover=mode=='cover';expected=(s.get('cover_reference'),mode)
    dur=num(s.get('duration'));ratio=max(0,min(1,progress_pos(s)/dur)) if dur else 0
    if full and cover_key==expected:
        jpeg_show(cover_path,0,0);header(False)
    if mode=='contour_large':
        if cover_key==expected:jpeg_show(cover_path,40,76)
        else:box(40,76,400,400,PANEL)
        contour(ratio,(32,70,448,476))
        title_lines(s.get('title'),240,333,28,FG,380);text(s.get('artist'),240,365,22,FG,'center',380)
        music_time(progress_pos(s),50,398,'left');music_time(dur,430,398,'right')
    elif cover:
        if cover_key==expected:jpeg_show(cover_path,120,103)
        else:box(120,103,240,240,TRACK);text(tr('Cover','Artwork'),240,223,20,MUTED,'center')
        contour(ratio)
        music_time(progress_pos(s),60,328);music_time(dur,420,328)
        title_lines(s.get('title'),240,373,24,FG);text(s.get('artist'),240,405,19,MUTED,'center',430)
    else:
        title_lines(s.get('title'),240,316 if full else 193,34,FG)
        text(s.get('artist'),240,346 if full else 241,22,FG if full else MUTED,'center',430)
        if not full:text(s.get('album'),240,282,18,MUTED,'center',430)
        box(28,372,424,4,TRACK)
        if ratio:box(28,372,int(424*ratio),4,COLORS[0])
        music_time(progress_pos(s),28,398,'left');music_time(dur,452,398,'right')
    control_icons(player_playing(s))

def music_tick():
    s=state[0] or {};dur=num(s.get('duration'));pos=progress_pos(s);ratio=max(0,min(1,pos/dur)) if dur else 0
    mode=config.get('display_mode','full_cover')
    if mode=='contour_large':
        contour(ratio,(32,70,448,476))
        presto.partial_update(32,70,4,406);presto.partial_update(32,70,416,4);presto.partial_update(444,70,4,406)
        box(42,380,116,36,BG);music_time(pos,50,398,'left');presto.partial_update(42,380,116,36)
    elif mode=='cover':
        contour(ratio)
        # Do not transfer or decode the cover during progress ticks.
        presto.partial_update(109,93,6,253);presto.partial_update(109,93,262,6);presto.partial_update(365,93,6,253)
        box(10,307,98,42,BG);music_time(pos,60,328);presto.partial_update(10,307,98,42)
    else:
        if mode=='full_cover' and cover_key==(s.get('cover_reference'),mode) and not restore_time_background():
            render();return
        box(28,372,424,4,TRACK)
        if ratio:box(28,372,int(424*ratio),4,COLORS[0])
        if mode!='full_cover' or cover_key!=(s.get('cover_reference'),mode):box(16,378,128,40,BG)
        music_time(pos,28,398,'left')
        presto.partial_update(16,370,448,46)


def media_cats():
    return (state[0] or {}).get('media_categories',['playlists'])

def all_media_cats():return ('playlists','podcasts','artists','albums','tracks')

def media_name(cat):
    return {'playlists':tr('Playlists','Playlists'),'podcasts':'Podcasts','artists':tr('Künstler','Artists'),'albums':tr('Alben','Albums'),'tracks':tr('Lieblingssongs','Liked songs'),'episodes':tr('Folgen','Episodes')}.get(cat,cat or '')

def media_key():return (media_category,media_show)

def media_max():return max(0,len(media_items)*MEDIA_ROW-(MEDIA_BOTTOM-MEDIA_TOP))

def media_open(cat,show=None,name='',offset=0):
    global media_category,media_show,media_show_name,media_offset,media_items,media_pending,media_error
    media_category=cat;media_show=show;media_show_name=name;media_offset=offset;media_error=''
    hit=media_cache.get(media_key())
    media_items=hit[1] if hit else [];media_offset=min(media_offset,media_max())
    media_pending=cat is not None and (hit is None or age(hit[0])>=MEDIA_TTL)

def category_row(i):return (16,MEDIA_TOP+i*62,432,60)

def media_list(partial=False):
    box(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP,BG)
    hit_regions[:]=[r for r in hit_regions if r[1]<MEDIA_TOP or r[1]>=MEDIA_BOTTOM]
    if media_category is None:
        for i,cat in enumerate(all_media_cats()):
            x,y,w,h=category_row(i);enabled=cat in media_cats();pen=FG if enabled else MUTED
            if enabled:hit_regions.append((x,y,w,h))
            text(media_name(cat),32,y+h//2,27,pen,'left',380,True)
            outline(((420,y+22),(428,y+30),(420,y+38)),COLORS[0] if enabled else TRACK,2)
            box(24,y+h,416,1,TRACK)
    elif not media_items:
        msg=media_error or (tr('Wird geladen ...','Loading ...') if media_pending else tr('Keine Einträge','No items'))
        text(msg,240,240,24,FG,'center',420)
        if media_error:btn(tr('Erneut versuchen','Retry'),105,305,270,58)
    else:
        first=media_offset//MEDIA_ROW
        # Fast antialiasing while the finger moves; full-quality on release.
        if partial:vector.set_antialiasing(ANTIALIAS_FAST)
        try:
            for i in range(first,min(len(media_items),first+(MEDIA_BOTTOM-MEDIA_TOP)//MEDIA_ROW+2)):
                y=MEDIA_TOP+i*MEDIA_ROW-media_offset;top=max(MEDIA_TOP,y);bottom=min(MEDIA_BOTTOM,y+MEDIA_ROW)
                if bottom<=top:continue
                if MEDIA_TOP+22<=y+MEDIA_ROW//2<=MEDIA_BOTTOM-26:
                    item=media_items[i];text(item.get('name') or item.get('title'),24,y+MEDIA_ROW//2,23,FG,'left',414,True)
                    hit_regions.append((16,top,432,bottom-top))
                yy=y+MEDIA_ROW-1
                if MEDIA_TOP<=yy<MEDIA_BOTTOM:box(24,yy,414,1,TRACK)
        finally:
            if partial:vector.set_antialiasing(ANTIALIAS_BEST)
        if media_max():
            h=max(22,(MEDIA_BOTTOM-MEDIA_TOP)**2//(len(media_items)*MEDIA_ROW))
            box(458,MEDIA_TOP,4,MEDIA_BOTTOM-MEDIA_TOP,TRACK)
            box(458,MEDIA_TOP+int((MEDIA_BOTTOM-MEDIA_TOP-h)*media_offset/media_max()),4,h,COLORS[0])
    if partial:presto.partial_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)

def media_screen():
    media_list()
    btn(tr('Zurück','Back'),115,420,250,48)

def media_back():
    global view,media_pending
    if media_show:media_open('podcasts',offset=media_return_offset)
    elif media_category is not None:media_open(None)
    else:view=0;media_pending=False



def room_identity(dev):return ((state[1] or {}).get('_room_id'),dev.get('id'))

def room_value(dev):
    if intent is not None and intent[0]==room_identity(dev):return intent[1]
    return dev.get('value')

def quantize(dev,v):
    lo=num(dev.get('min'));hi=num(dev.get('max'),100);step=max(.01,num(dev.get('step'),1))
    return max(lo,min(hi,round(lo+round((hi-lo)*v/100/step)*step,4)))

def ring_info():
    s=state[page] or {}
    if page==0:
        v=volume_value(s);return tr('Lautstärke','Volume'),v,'--' if v is None else str(v)+'%',tr('Lautstärke','Volume'),False
    if page==1:
        kind,dev=active_device();v=None;display='--'
        if dev.get('mode')=='value' and isinstance(dev.get('value'),(int,float)):
            lo=num(dev.get('min'));hi=num(dev.get('max'),100);value=quantize(dev,preview) if preview is not None else room_value(dev)
            v=pct(100*(value-lo)/max(.01,hi-lo));display=('%.1f'%value)+'°' if kind=='climate' else ('%g'%round(value,1))+dev.get('unit','%')
        elif dev:
            display={'on':tr('Ein','On'),'off':tr('Aus','Off'),'unavailable':tr('Nicht verfügbar','Unavailable'),'unknown':tr('Unbekannt','Unknown')}.get(dev.get('state'),str(dev.get('state','--')))
        meaning={'light':tr('Helligkeit','Brightness'),'climate':tr('Solltemperatur','Target temperature'),'cover':tr('Position','Position'),'fan':tr('Geschwindigkeit','Speed'),'humidifier':tr('Luftfeuchte','Humidity')}.get(kind,'') if v is not None else ''
        return dev.get('name',tr('Keine Geräte','No devices')),v,display,meaning,False
    if page==2:
        v=pct(s.get('progress'));return s.get('printer_name','3D-Druck'),v,'--' if v is None else str(v)+'%',{'printing':tr('Druck läuft','Printing'),'paused':tr('Pausiert','Paused'),'idle':tr('Bereit','Ready'),'finished':tr('Fertig','Finished')}.get(s.get('state'),str(s.get('state',''))),False
    running=s.get('status')=='running';active=s.get('status') in ('running','firing','alarm')
    if active:
        rem=max(0,int(num(s.get('remaining')))-max(0,age(received[3]))//1000) if running else 0
        return s.get('name') or 'Timer',pct(100*rem/max(1,num(s.get('seconds'),1))),timefmt(rem),tr('Verbleibend','Remaining') if running else tr('Alarm','Alarm'),True
    unit=(timer_seconds//3600,timer_seconds//60%60,timer_seconds%60)[timer_unit];scale=(12,59,30)[timer_unit]
    return (s.get('presets',[])[preset-1]['name'] if preset and preset<=len(s.get('presets',[])) else ''),pct(unit*100/scale),timefmt(timer_seconds),'',False

def room_grid():
    return page==1 and len(room_devices())>1 and not room_detail

def room_status_line():
    r=(state[1] or {}).get('room_status') or {};temp=r.get('temperature');hum=r.get('humidity')
    if not room_grid():
        if active_device()[0]=='climate' and temp is not None:
            text(tr('Ist','Actual')+'  %g %s'%(temp,r.get('temperature_unit','°C')),240,94,23,MUTED,'center',420,True)
        return
    readings=[]
    if temp is not None:readings.append(('climate','%g %s'%(temp,r.get('temperature_unit','°C'))))
    if hum is not None:readings.append(('humidifier','%g %%'%hum))
    for i,(kind,value) in enumerate(readings):
        cx=240 if len(readings)==1 else 126+i*228
        vector.set_font_size(26);width=vector.measure_text(value,0,0)[2]
        left=round(cx-(width+40)/2)
        room_device_icon(kind,left+14,102,COLORS[1]);text(value,left+40,102,26,FG,'left',180,True)
    if len(readings)==2:box(239,88,2,28,TRACK)

def room_card_rect(i,count):
    if count==2:return (16,132+i*170,448,162)
    if count==3 and i==2:return (16,302,448,162)
    if count<=4:return (16+(i%2)*228,132+(i//2)*170,220,162)
    return (16+(i%2)*228,132+(i//2)*140,220,132)


# Original Tufty Font Awesome icon contours. CC BY 4.0, see LICENSE.
ROOM_ICON_PATHS={'climate': (((12.75, 2.0), (11.0, 2.75), (8.75, 6.0), (8.75, 15.0), (7.5, 17.0), (7.25, 20.25), (9.5, 24.25), (11.75, 25.5), (15.0, 25.75), (19.0, 23.5), (20.25, 21.25), (20.5, 18.0), (19.0, 15.0), (18.75, 5.25), (16.75, 2.75), (15.0, 2.0)), ((13.25, 4.75), (15.0, 5.0), (16.25, 6.5), (16.25, 15.5), (17.75, 18.25), (17.0, 21.5), (14.75, 23.0), (12.0, 22.5), (10.0, 20.0), (10.0, 18.25), (11.5, 15.5), (11.5, 6.5)), ((13.5, 11.0), (13.25, 17.0), (12.0, 18.0), (11.75, 19.75), (12.75, 21.0), (14.5, 21.25), (15.75, 20.25), (16.0, 18.5), (14.5, 17.0), (14.5, 11.25))), 'light': (((10.25, 21.5), (11.0, 24.5), (13.0, 25.75), (16.25, 25.0), (17.5, 23.0), (17.5, 21.5)), ((10.75, 2.5), (9.0, 3.5), (6.25, 7.0), (5.75, 8.75), (6.25, 13.25), (10.25, 19.75), (17.5, 19.75), (21.75, 12.5), (22.0, 9.0), (20.5, 5.25), (17.0, 2.5), (15.25, 2.0)), ((14.25, 4.75), (14.75, 6.0), (11.5, 7.25), (10.25, 9.25), (10.25, 10.5), (9.0, 11.0), (8.5, 9.0), (9.25, 7.25), (11.0, 5.5))), 'cover': (((2.25, 5.0), (2.0, 22.0), (3.5, 24.0), (23.5, 24.25), (25.5, 22.75), (25.75, 5.75), (24.25, 3.75), (4.25, 3.5)), ((4.75, 7.5), (6.0, 6.25), (21.75, 6.25), (22.75, 7.0), (23.0, 8.25), (21.75, 9.5), (6.0, 9.5), (5.0, 8.75))), 'fan': (((13.5, 2.0), (10.5, 3.5), (8.5, 6.25), (8.0, 10.75), (8.75, 12.75), (2.75, 12.5), (2.0, 14.25), (3.5, 17.25), (5.75, 19.0), (8.0, 19.75), (10.75, 19.75), (12.75, 19.0), (12.5, 25.0), (14.25, 25.75), (17.25, 24.25), (19.0, 22.0), (19.75, 19.75), (19.75, 17.0), (19.0, 15.0), (25.0, 15.25), (25.75, 13.5), (24.25, 10.5), (21.5, 8.5), (17.0, 8.0), (15.0, 8.75), (15.25, 2.75)), ((13.5, 12.25), (14.75, 12.5), (15.5, 13.5), (15.25, 14.75), (14.25, 15.5), (13.0, 15.25), (12.25, 14.25), (12.5, 13.0))), 'humidifier': (((13.25, 2.0), (7.75, 9.5), (5.25, 15.0), (5.0, 18.25), (6.5, 22.0), (8.75, 24.25), (12.5, 25.75), (15.25, 25.75), (19.0, 24.25), (21.25, 22.0), (22.5, 19.25), (22.75, 16.0), (20.25, 10.0), (14.75, 2.25)), ((8.25, 16.75), (9.5, 17.25), (9.5, 18.5), (10.75, 20.5), (14.0, 21.75), (13.5, 23.0), (11.25, 22.75), (8.5, 20.5), (7.75, 18.75))), 'switch': (((5.5, 9.75), (5.0, 11.25), (6.5, 12.5), (6.5, 15.0), (7.5, 17.75), (9.25, 19.75), (12.5, 21.25), (12.75, 25.25), (13.5, 25.75), (14.75, 25.5), (15.25, 24.75), (15.25, 21.25), (18.5, 19.75), (20.25, 17.75), (21.25, 15.0), (21.25, 12.5), (22.75, 11.25), (22.5, 10.0), (21.75, 9.5)), ((18.0, 2.0), (17.0, 3.0), (17.0, 7.75), (19.75, 7.75), (19.75, 3.0), (19.25, 2.25)), ((9.0, 2.0), (8.0, 3.0), (8.0, 7.75), (10.75, 7.75), (10.75, 3.0), (10.25, 2.25))), 'scene': (((20.5, 15.25), (19.5, 17.75), (16.75, 19.0), (16.75, 19.5), (19.5, 20.75), (20.25, 23.0), (21.0, 22.75), (22.0, 20.25), (24.5, 19.25), (22.25, 18.25)), ((5.5, 4.75), (4.75, 7.0), (2.0, 8.25), (2.0, 8.75), (4.5, 9.75), (6.0, 12.5), (7.0, 10.0), (9.5, 9.0), (9.75, 8.25), (7.5, 7.5), (6.25, 4.75)), ((22.0, 3.5), (19.75, 3.75), (3.75, 19.75), (3.5, 22.0), (5.75, 24.25), (8.0, 24.0), (24.0, 8.0), (24.25, 5.75)), ((21.25, 5.75), (22.0, 6.75), (17.5, 11.0), (16.75, 10.0)), ((12.5, 3.25), (11.75, 5.0), (10.0, 5.75), (11.75, 6.75), (12.5, 8.5), (13.25, 6.75), (15.0, 6.0), (13.25, 5.0)))}
room_icon_shapes={}
def room_device_icon(kind,x,y,pen):
    if kind=='climate':
        # Rounded thermometer silhouette, native circles/rectangles, no scaled Tufty polygon.
        rounded_box(x-6,y-15,12,24,pen,6);circle(x,y+7,9,pen)
        # Use a solid shape so it also renders correctly on card backgrounds.
        return
    if kind=='light':
        circle(x,y-5,10,pen);polygon(((x-8,y),(x+8,y),(x+5,y+9),(x-5,y+9)),pen)
        rounded_box(x-5,y+11,10,3,pen,1);return
    if kind=='humidifier':
        # Smooth native lower lobe with symmetrical shoulders.
        circle(x,y+5,10,pen);polygon(((x,y-15),(x-8,y-2),(x-10,y+5),(x+10,y+5),(x+8,y-2)),pen);return
    if kind not in ROOM_ICON_PATHS:kind='switch'
    key=(kind,x,y);q=room_icon_shapes.get(key)
    if q is None:
        q=Polygon()
        for path in ROOM_ICON_PATHS[kind]:
            q.path(*[(round(x+(px-14)*1.14),round(y+(py-14)*1.14)) for px,py in path])
        if len(room_icon_shapes)>=48:room_icon_shapes.clear()
        room_icon_shapes[key]=q
    d.set_pen(pen);vector.draw(q)

def device_status(kind,dev):
    if not dev.get('available'):return tr('Nicht verfügbar','Unavailable')
    if dev.get('mode')=='value' and isinstance(room_value(dev),(int,float)):
        if kind=='light' and dev.get('state')=='off':return tr('Aus','Off')
        return ('%g'%round(room_value(dev),1))+dev.get('unit','%')
    if dev.get('mode')=='activate':return tr('Szene','Scene')
    return {'on':tr('Ein','On'),'off':tr('Aus','Off')}.get(dev.get('state'),str(dev.get('state') or '--'))

def room_cards():
    room_status_line();ds=room_devices();count=len(ds)
    if not ds:text(tr('Keine Geräte','No devices'),240,240,30,FG,'center');return
    start=min(room_offset,max(0,(count-1)//4*4))
    for i,(kind,dev) in enumerate(ds[start:start+4]):
        x,y,w,h=room_card_rect(i,count);enabled=bool(dev.get('available'));cx=x+w//2
        rounded_box(x,y,w,h,FRAME_FILL[1],12)
        if enabled:hit_regions.append((x,y,w,h));button_surfaces[(x,y,w,h)]=FRAME_FILL[1]
        room_device_icon(kind,cx,y+26,COLORS[1] if enabled else MUTED)
        title_lines(dev.get('name',''),cx,y+round(h*.49),23 if w>300 else 21,FG if enabled else MUTED,w-28,True)
        text(device_status(kind,dev),cx,y+h-31,32 if enabled else 22,FG if enabled else MUTED,'center',w-28,True)
    if count>4:
        btn(tr('Zurück','Previous'),22,425,132,42,enabled=start>0);text('%d / %d'%(start//4+1,(count+3)//4),240,446,24,FG,'center');btn(tr('Weiter','Next'),326,425,132,42,enabled=start+4<count)

def room_switch(on):
    # A single switch with the state INSIDE it. Existing touch geometry retained.
    hit_regions.append((124,204,232,82));pen=COLORS[1] if on else TRACK
    box(165,204,150,82,pen);circle(165,245,41,pen);circle(315,245,41,pen)
    circle(312 if on else 168,245,32,FG)
    text(tr('Ein','On') if on else tr('Aus','Off'),205 if on else 275,245,32,FG,'center',100,True)

def room_back_rect(dev):
    if dev.get('mode')=='cover':return (22,342,110,56)
    if dev.get('mode')=='activate' or (dev.get('mode')=='value' and dev.get('toggle')):return (22,420,212,48)
    return (115,420,250,48)


temp_metrics=None

def fixed_temperature(value,y):
    # Fixed cell widths and shared baseline; decimal and degree retain their
    # correct vertical placement. Digits never resize or move on .5 changes.
    global temp_metrics
    size=54;vector.set_font_size(size)
    if temp_metrics is None:
        glyphs={c:vector.measure_text(c,0,0) for c in '0123456789.°-'}
        _,dy,_,h=vector.measure_text('00.0°',0,0)
        digit=max(glyphs[str(i)][2] for i in range(10))+1;temp_metrics=(glyphs,dy,h,digit)
    glyphs,dy,h,digit=temp_metrics;baseline=round(y+size*.23-dy-h/2)
    widths=[digit if c.isdigit() else glyphs[c][2]+2 for c in value]
    left=240-sum(widths)/2;d.set_pen(FG)
    for c,w in zip(value,widths):
        dx,_,cw,_=glyphs[c];vector.text(c,round(left+(w-cw)/2-dx),baseline);left+=w


def ring_region(partial=False):
    # Volume/print retain the existing rendering contract. Room and timer
    # update only their dynamic ring rectangle when a dial is manipulated.
    local=partial and page in (1,3)
    region=(84,110,312,258) if page==1 else (102,108,276,256)
    if local:box(*region,BG)
    else:box(22,76,436,328,BG)
    label,v,display,sub,full=ring_info()
    if page!=1 or v is not None:arc(100,TRACK,full)
    if v is not None:
        arc(v,COLORS[page],full)
        if page in (0,1,3) and not full:
            x,y=gfx.point(v,False,ROOM_R if page==1 else R,ROOM_CY if page==1 else CY);circle(x,y,7,FG)
    # Separate visual information from the control outline. A larger safe text region
    # and smaller value reduce the clipping risk observed in the test.
    if page==2 and print_key is not None: jpeg_show(print_path,160,148,True)
    y=300 if page==2 and print_key is not None else 243 if page==1 else 230
    if page==1 and v is None and active_device()[1].get('mode')!='value' and active_device()[1].get('toggle') and active_device()[1].get('available'):
        room_switch(active_device()[1].get('state')=='on')
    else:
        if page==3:
            parts=display.split(':')
            for i,part in enumerate(parts):
                text(part,174+i*66,y,44,FG,'center',64)
                if not full and timer_unit==i:rounded_box(154+i*66,y+29,40,4,COLORS[3],2)
            for x in (207,273):text(':',x,y,38,FG,'center',18)
            if sub:text(sub,240,y+43,22,MUTED,'center',238)
        else:
            size=54 if page==1 and active_device()[0]=='climate' and v is not None else (54 if len(display)<=5 else 42 if len(display)<=8 else 30) if page==1 else min(48,gfx.value_size(display))
            if page==1 and active_device()[0]=='climate' and v is not None:fixed_temperature(display,y)
            else:text(display,240,y,size,FG,'center',238)
            if not (page==0 and view==1):text(sub,240,y+34 if page==1 else y+43,23 if page==1 else 20,MUTED,'center',238)
    if not local:
        if label and page==3:title_lines(label,240,373,24,FG,430)
        if page==1:room_status_line()
    if partial and not asleep:presto.partial_update(*(region if local else (22,76,436,328)))

def ring_actions():
    if page==0:
        if (state[0] or {}).get('raumfeld_action')=='leave':
            btn(tr('Zurück','Back'),16,420,150,48)
            btn(tr('Wiedergabe verlassen','Leave playback'),182,420,282,48,COLORS[0])
        else:btn(tr('Zurück','Back'),115,420,250,42)
    elif page==1:
        kind,dev=active_device()
        if len(room_devices())>1:btn(tr('Zurück','Back'),*room_back_rect(dev))
        if dev.get('toggle') and dev.get('mode')=='value':btn(tr('Aus','Off') if dev.get('state')=='on' else tr('Ein','On'),246,420,212,48,COLORS[1])
        elif dev.get('mode')=='activate':btn(tr('Aktivieren','Activate'),246,420,212,48,COLORS[1])
        elif dev.get('mode')=='cover':
            for j,(k,l) in enumerate((('open','Auf'),('stop','Stopp'),('close','Zu'))):
                if dev.get(k):btn(l,25+j*145,420,140,42,COLORS[1])
    elif page==2:
        s=state[2] or {};rem=s.get('remaining');text(timefmt(rem) if rem is not None else '',240,396,16,MUTED,'center')
        btn(tr('Kamera / Modell','Camera / model'),22,420,212,42);btn(tr('Aktionen','Actions'),246,420,212,42,COLORS[2])
    else:
        s=state[3] or {};active=s.get('status') in ('running','firing','alarm')
        if not active:
            for i,k in enumerate((tr('Std.','Hours'),tr('Min.','Min.'),tr('Sek.','Sec.'))):
                x=16+i*152;hit_regions.append((x,366,144,46))
                if timer_unit==i:
                    rounded_box(x,366,144,46,FRAME_PRESS[3],12);button_surfaces[(x,366,144,46)]=FRAME_PRESS[3]
                text(k,x+72,389,24,FG if timer_unit==i else MUTED,'center',128,True)
        hit_regions.append((16,420,216,48));text(tr('Vorlagen','Presets'),124,444,24,FG,'center',200,True)
        frame(244,420,220,48,selected=True)
        text(tr('Quittieren','Acknowledge') if s.get('status') in ('alarm','firing') else tr('Stoppen','Stop') if active else tr('Starten','Start'),354,444,24,FG,'center',202,True)

def confirm_screen():
    text(confirmation[0],240,212,26,FG,'center',420);btn(tr('Abbrechen','Cancel'),22,310,212,54);btn(tr('Bestätigen','Confirm'),246,310,212,54,COLORS[page])

def room_picker_screen():
    if room_switching:
        text(tr('Raum wird gewechselt …','Changing room …'),240,240,26,FG,'center');return
    choices=config.get('rooms',[])
    for i,room in enumerate(choices[room_pick_offset:room_pick_offset+6]):
        y=82+i*54
        hit_regions.append((16,y,448,54))
        is_default=room.get('id')==config.get('default_room_id')
        text(room.get('name',''),26,y+(18 if is_default else 25),25,FG,width=388,control=True)
        if is_default:text(tr('Standardraum','Default room'),26,y+39,15,MUTED,width=388,control=True)
        if room.get('id')==config.get('room_id'):circle(434,y+25,5,COLORS[page])
        box(16,y+53,448,1,TRACK)
    if len(choices)>6:
        box(460,82,3,324,TRACK);h=max(16,round(324*6/len(choices)));box(460,82+round((324-h)*room_pick_offset/(len(choices)-6)),3,h,COLORS[page])
    btn(tr('Zurück','Back'),115,420,250,48)


def render():
    global dirty,last_local_tick
    dirty=False;hit_regions.clear();button_surfaces.clear()
    if asleep:return
    if booting:splash();return
    if page<0:menu();return
    clear()
    full_art=page==0 and view==0 and not room_picker and not confirmation and media_start is None and media_start_error is None and own_music() and (state[0] or {}).get('raumfeld_job')!='pending' and takeover_at is None and config.get('display_mode','full_cover')=='full_cover' and cover_key==((state[0] or {}).get('cover_reference'),'full_cover')
    if not full_art:header(not (page==0 and view==0 and config.get('display_mode','full_cover')=='full_cover'))
    if room_picker:room_picker_screen()
    elif confirmation:confirm_screen()
    elif page==0 and view!=1:music()
    elif page==1 and (room_grid() or not room_devices()):
        if state[1] is None:text(tr('Raumdaten werden geladen','Loading room data'),240,240,28,FG,'center')
        else:room_cards()
    elif page==2 and view==1:
        if print_key is not None:jpeg_show(print_path,80,105)
        btn(tr('Zurück','Back'),115,420,250,42)
    elif page==2 and view==2:
        for i,k in enumerate((state[2] or {}).get('actions',[])[:3]):btn({'pause':tr('Druck pausieren','Pause print'),'resume':tr('Fortsetzen','Resume'),'cancel':tr('Druck abbrechen','Cancel print')}.get(k,k),65,125+i*75,350,55,COLORS[2])
        btn(tr('Zurück','Back'),115,420,250,42)
    elif page==3 and view==1:
        for i,p in enumerate((state[3] or {}).get('presets',[])[:8]):btn(p['name'],30+(i%2)*220,105+(i//2)*72,200,58,COLORS[3])
        btn(tr('Manuell','Manual'),115,420,250,42)
    else:ring_region();ring_actions()
    footer();presto.update();last_local_tick=now()//1000

def errors(exc):
    s=str(exc);print('CURNT API:',type(exc).__name__,s)
    if 'room_not_assigned' in s:return tr('Fester Raum fehlt','Fixed room missing')
    if 'app_not_configured' in s:return tr('App nicht eingerichtet','App not configured')
    if 'no_printer' in s:return tr('Kein Drucker','No printer')
    if 'HTTP 403' in s:return tr('App nicht freigegeben','App not enabled')
    if 'HTTP 503' in s:return tr('Datenquelle nicht erreichbar','Data source unavailable')
    return tr('Verbindung / Abruf fehlgeschlagen','Connection / sync failed')

async def refresh(p):
    global status,fetch_pending,timer_seconds,cover_key,art_pending,print_art_pending,print_key,intent,last_settings,room_selected,room_detail,room_offset
    rid=config.get('room_id','');pi=printer_index
    if p<0 or not config_ok or not app_enabled(p):return
    if p==page:fetch_pending=False
    last_fetch[p]=now()
    try:
        previous=state[p];previous_status=status;previous_intent=intent;previous_takeover=takeover_at;previous_volume=volume_intent;previous_player=player_intent
        first=previous is None
        data=await read(p,rid,pi)
        if not app_enabled(p) or (p==1 and rid!=config.get('room_id','')) or (p==2 and pi!=printer_index):return
        state[p]=data;received[p]=now()
        if p==1 and room_selected is not None and not any(dev.get('id')==room_selected for _,dev in room_devices()):
            room_selected=None;room_detail=False;room_offset=0
        if p==page:status=''
        if p==1 and intent is not None:
            matching=next((dev for cat in data.get('categories',[]) for dev in cat.get('devices',[]) if (rid,dev.get('id'))==intent[0]),None)
            if matching and isinstance(matching.get('value'),(float,int)) and abs(matching['value']-intent[1])<=max(.01,num(matching.get('step'),1)/2):intent=None
            elif age(intent[2])>=8000:
                intent=None
                if p==page:status=tr('Sollwert nicht bestätigt','Target not confirmed')
        if p==0:
            check_takeover(data);check_volume(data);check_player(data);media_start_check(data)
            key=(data.get('cover_reference'),config.get('display_mode','full_cover'))
            if cover_key!=key:cover_key=None;art_pending=bool(key[0]) and own_music(data)
        if p==2:
            key=(data.get('_printer_id'),data.get('job_id'),image_mode)
            if print_key!=key:print_key=None;print_art_pending=True
            elif image_mode=='camera':print_art_pending=True
        if p==3 and first and data.get('manual_seconds'):timer_seconds=int(data['manual_seconds'])
    except Exception as exc:
        if p==page:status=errors(exc)
    if p==page and not (p==0 and view==2):
        current=state[p]
        if p==0 and previous is not None and current is not None:
            # Time-only changes are drawn by music_tick; all other fields remain authoritative.
            changed=music_changed(previous,current,volume_intent is not None and previous_volume is volume_intent)
        else:changed=previous!=current
        if changed or previous_status!=status or previous_intent!=intent or previous_takeover!=takeover_at or previous_volume!=volume_intent or previous_player!=player_intent:request_render()


def select(p):
    global room_picker
    global page,prior_page,view,status,preview,room_index,fetch_pending,highlighted,led_started,led_phase,led_app,reveal_at,room_detail,room_selected,room_offset,active_known
    if room_switching:return
    room_picker=False
    if p>=0 and not app_enabled(p):return
    if p==2 or page==2:active_known=False
    started=now()
    if p>=0:led_app=p;led_started=started;led_phase=0;reveal_at=None
    else:prior_page=page;reveal_at=None;led_started=None
    page=p;leds(True);led_ms=age(started);view=0;status='';preview=None;room_index=0;room_selected=None;room_detail=False;room_offset=0;fetch_pending=p>=0 and state[p] is None;highlighted=-1;render()
    print("CURNT app",p,"LED ms",led_ms,"render total ms",age(started))

def change_view(step):
    global view,room_index,printer_index,fetch_pending,print_key,preview
    preview=None
    if page==0:
        if media_start is not None or media_start_error is not None:return
        view=1-view if view in (0,1) else 0
    elif page==1:
        return  # device selection is now direct, via cards
    elif page==2:
        printer_index=(printer_index+step)%max(1,len((state[2] or {}).get('_printers',[])));fetch_pending=True;print_key=None
    render()

def queue(path,payload):
    global pending,status,action_notice
    if not room_switching and pending is None and not command_busy and wlan.isconnected() and config_ok and network_ready:
        pending=(path,payload,page)
        if path.startswith(('room/','print/','timer/')):
            status='';action_notice=(page,tr('Befehl wird gesendet …','Sending command …'),'progress',now());request_render()
        return True
    status=tr('Bitte laufenden Befehl abwarten','Please wait for current command') if network_ready and wlan.isconnected() else tr('Master nicht erreichbar','Master unavailable');request_render()
    return False

def room_command(action,value=None):
    kind,dev=active_device();rid=(state[1] or {}).get('_room_id')
    if not dev.get('available') or not rid:return False
    return queue('room/command',{'room':rid,'kind':kind,'entity':dev['id'],'action':action,'value':value,'expected_state':dev.get('state'),'expected_value':dev.get('value')})

def music_command(action,value=None):
    s=state[0] or {};target=config.get('music_target','')
    global takeover_at,takeover_target,volume_intent,volume_pending,volume_ack,volume_notice
    if not target or (action=='takeover' and not takeover_available(s)):return
    if action in ('join','leave'):
        if s.get('raumfeld_action')!=action or s.get('raumfeld_job')=='pending':return False
        if queue('music/command',{'action':action,'source':s.get('actual_source') or s.get('source'),'expected_source':target,'scoped':True}):
            s['raumfeld_job']='pending';request_render();return True
        return False
    if action=='volume':
        if not (wlan.isconnected() and config_ok and network_ready and s.get('source')==target and s.get('can_volume')):
            volume_notice=(tr('Lautstärke nicht verfügbar','Volume unavailable'),now());request_render();return False
        volume_intent=(target,int(value),now());volume_ack=None;volume_notice=None
        # Latest requested value wins; never resend an already issued write.
        volume_pending=volume_intent
        return True
    global player_intent,player_ack,player_notice
    if action=='toggle':action='pause' if s.get('playing') is True else 'play'
    if action in ('play','pause','next','previous'):
        if player_intent is not None:
            # Never enqueue a second toggle or ambiguous skip while first is outstanding.
            player_feedback_now(player_intent[0]);return False
        if not own_music(s):return False
        if queue('music/command',{'action':action,'value':value,'source':target,'expected_source':target,'scoped':True}):
            player_intent=(action,target,s.get('track_id'),now());player_ack=None;player_notice=None
            player_feedback_now(action);return True
        player_notice=(tr('Befehl nicht gesendet','Command not sent'),now());request_render();return False
    if queue('music/command',{'action':action,'value':value,'source':s.get('source'),'expected_source':target,'scoped':True}) and action=='takeover':
        takeover_at=now();takeover_target=target;request_render()

def adjust(x,y):
    global preview,timer_seconds,preset
    a=(math.degrees(math.atan2(y-(ROOM_CY if page==1 else CY),x-CX))-135)%360
    if a>270:return
    v=max(0,min(100,round(a*100/270)))
    if page==3:
        h=timer_seconds//3600;m=timer_seconds//60%60;s=timer_seconds%60
        if timer_unit==0:h=min(12,round(v*12/100))
        elif timer_unit==1:m=min(59,round(v*59/100))
        else:s=0 if v<50 else 30
        new=min(43200,h*3600+m*60+s)
        if new==timer_seconds:return
        timer_seconds=new;preset=0
    elif v==preview:return
    elif page==1 and preview is not None and quantize(active_device()[1],v)==quantize(active_device()[1],preview):return
    else:preview=v
    ring_region(True)

def ring_hit(x,y):
    if room_picker or confirmation or page<0 or page==2 or (page==0 and ((state[0] or {}).get('raumfeld_job')=='pending' or media_start is not None or media_start_error is not None or view!=1 or not own_music() or not (state[0] or {}).get('can_volume'))):return False
    if page==1 and (room_grid() or active_device()[1].get('mode')!='value' or not active_device()[1].get('available')):return False
    if page==3 and (view!=0 or (state[3] or {}).get('status') in ('running','firing','alarm')):return False
    cy=ROOM_CY if page==1 else CY;radius=ROOM_R if page==1 else R
    rr=(x-CX)**2+(y-cy)**2;angle=(math.degrees(math.atan2(y-cy,x-CX))-135)%360
    return angle<=270 and (radius-30)**2<=rr<=(radius+30)**2

def release_ring():
    global preview,intent
    if preview is None:return
    if page==0:music_command('volume',preview)
    elif page==1:
        dev=active_device()[1];value=quantize(dev,preview)
        if room_command('set',value):intent=(room_identity(dev),value,now())
    preview=None


def browse():
    global view
    view=2;media_open(None);render()


def tap(x,y):
    global room_picker,room_switching,room_pick_offset,last_settings
    global view,timer_unit,preset,timer_seconds,confirmation,image_mode,print_art_pending,media_offset,media_pending,media_category,media_show,room_detail,room_selected,room_offset,media_return_offset,media_error,status,media_start,media_start_ack,media_start_error
    if page<0:
        i=quadrant(x,y)
        if i>=0:select(i)
        return
    if confirmation:
        if button_at(x,y) is not None:
            c=confirmation;confirmation=None
            if x>=240:queue(c[1],c[2])
            render()
        return
    if x<72 and y<67:select(-1);return
    if room_picker:
        if room_switching:return
        if y>=420:room_picker=False;render();return
        i=room_pick_offset+(y-82)//54
        choices=config.get('rooms',[])
        if 82<=y<406 and 0<=i<len(choices):
            rid=choices[i]['id']
            if rid==config.get('room_id'):room_picker=False;render();return
            if pending or command_busy or volume_pending or volume_intent or player_intent or media_start or takeover_at or intent or (state[0] or {}).get('raumfeld_job')=='pending':
                status=tr('Bitte laufenden Befehl abwarten','Please wait for current command');render();return
            if not network_ready:
                status=tr('Master nicht erreichbar','Master unavailable');render();return
            room_api.requested_room=rid;room_switching=True;last_settings=time.ticks_add(now(),-30000);render()
        return
    if room_header_available() and x>=200 and y<66:
        room_picker=True;room_pick_offset=0;render();return
    if page==0:
        if media_start is not None:return
        if media_start_error is not None:
            if gfx.contains((105,365,270,58),x,y):media_start_error=None;view=2;render()
            return
        if takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending':return
        if view==2:
            if gfx.contains((115,420,250,48),x,y):media_back()
            elif MEDIA_TOP<=y<MEDIA_BOTTOM and button_at(x,y) is not None:
                if media_category is None:
                    cats=all_media_cats();i=(y-MEDIA_TOP)//62
                    if i<len(cats) and cats[i] in media_cats():media_open(cats[i])
                elif media_error and not media_items:
                    media_error='';media_pending=True
                else:
                    i=(media_offset+y-MEDIA_TOP)//MEDIA_ROW
                    if i<len(media_items):
                        item=media_items[i]
                        if item.get('media_type')=='show' and (state[0] or {}).get('podcast_mode')!='latest':
                            media_return_offset=media_offset;media_open('episodes',item['id'],item.get('name','Podcast'))
                        elif queue('music/command',{'action':'play_media','category':media_category,'show':media_show,'value':item['id'],'source':config.get('music_target',''),'scoped':True}):
                            old=state[0] or {};media_start=(config.get('music_target',''),item.get('name') or item.get('title') or '',item['id'],old.get('track_id'),old.get('position'),old.get('playing'),now());media_start_ack=None;media_start_error=None;view=0
                        else:status=tr('Bitte erneut versuchen','Please try again')
            render();return
        if view==1:
            if (state[0] or {}).get('raumfeld_action')=='leave' and gfx.contains((182,420,282,48),x,y):
                if music_command('leave'):view=0;render()
            elif button_at(x,y) is not None:change_view(-1)
            return
        if not own_music():
            if (state[0] or {}).get('raumfeld_action')=='join':
                if gfx.contains((48,110,384,70),x,y):browse()
                elif takeover_available() and gfx.contains((48,198,384,70),x,y):music_command('takeover')
                elif gfx.contains((48,286 if takeover_available() else 198,384,70),x,y):music_command('join')
                return
            if gfx.contains((48,180 if takeover_available() else 220,384,76),x,y):browse()
            elif takeover_available() and gfx.contains((48,280,384,76),x,y):music_command('takeover')
            return
        if button_at(x,y) is not None and 415<=y<469:
            i=min(4,max(0,x//96))
            if i==0:change_view(1)
            elif i==1:music_command('previous')
            elif i==2:music_command('toggle')
            elif i==3:music_command('next')
            else:browse()
        return
    if page==1:
        if room_grid():
            ds=room_devices();count=len(ds);start=min(room_offset,max(0,(count-1)//4*4))
            if count>4 and y>=425 and button_at(x,y) is not None:
                if x<154:room_offset=max(0,start-4)
                elif x>=326:room_offset=min((count-1)//4*4,start+4)
                render();return
            for i,(kind,dev) in enumerate(ds[start:start+4]):
                bx,by,w,h=room_card_rect(i,count)
                if gfx.contains((bx,by,w,h),x,y) and dev.get('available'):room_selected=dev.get('id');room_detail=True;render();return
            return
        kind,dev=active_device();mode=dev.get('mode')
        if len(room_devices())>1 and gfx.contains(room_back_rect(dev),x,y):
            room_selected=None;room_detail=False;render();return
        if mode=='value' and 420<=y<=468 and 246<=x<=458 and dev.get('toggle'):room_command('off' if dev.get('state')=='on' else 'on')
        elif mode!='value' and dev.get('toggle') and 124<=x<=356 and 204<=y<=286:room_command('off' if dev.get('state')=='on' else 'on')
        elif button_at(x,y) is not None and y>=420 and x>=246 and mode=='activate':room_command('activate')
        elif y>=420 and mode=='cover' and button_at(x,y) is not None:room_command(('open','stop','close')[min(2,(x-25)//145)])

    elif page==2:
        s=state[2] or {}
        if view==1:
            if button_at(x,y) is not None:view=0;render()
            return
        if view==2:
            if y>=420 and button_at(x,y) is not None:view=0;render();return
            i=(y-125)//75;actions=s.get('actions',[])[:3]
            if button_at(x,y) is not None and 0<=i<len(actions) and actions[i] in ('pause','resume','cancel'):
                queue('print/prepare',{'printer':s['_printer_id'],'action':actions[i],'target':s.get('job_id'),'state':s.get('state')})
        elif y>=420 and button_at(x,y) is not None:
            if x<240:image_mode='camera' if image_mode=='model' else 'model';print_art_pending=True
            else:view=2;render()
        elif (x-240)**2+(y-240)**2<80**2:view=1;render()
    elif page==3:
        s=state[3] or {};active=s.get('status') in ('running','alarm','firing')
        if view==1:
            i=((y-105)//72)*2+(x//240);ps=s.get('presets',[])
            if y>=420 and button_at(x,y) is not None:preset=0;timer_seconds=int(s.get('manual_seconds',300));view=0
            elif 105<=y<393 and button_at(x,y) is not None and 0<=i<len(ps):preset=i+1;timer_seconds=ps[i]['seconds'];view=0
            render();return
        if not active and 366<=y<412 and button_at(x,y) is not None:timer_unit=min(2,max(0,(x-16)//152));render()
        elif y>=420 and button_at(x,y) is not None:
            if x<240 and not active:view=1;render()
            elif x>=240:
                if active:queue('timer/command',{'command':'stop' if s.get('status')=='running' else 'ack'})
                elif timer_seconds>=30:queue('timer/command',{'command':'start','preset':preset,'seconds':timer_seconds})

def progress(n,total):
    global asleep
    asleep=False;gfx.apply_brightness(presto,brightness);clear();text('CURNT Update',240,140,28,FG,'center');text(str(n)+' / '+str(total),240,200,26,FG,'center');box(40,260,400,12,TRACK);box(40,260,int(400*n/max(1,total)),12,COLORS[0]);text(tr('Nicht ausschalten','Do not switch off'),240,310,18,MUTED,'center');presto.update()

def wake():
    global asleep,last_touch,swallow
    if asleep:
        presto.touch_poll()
        if presto.touch_a[2]:swallow=True
        asleep=False
        for i in range(4):last_fetch[i]=None
        render();gfx.apply_brightness(presto,brightness)
    last_touch=now()

def apply_settings(data):
    global media_scope,media_pending,media_items,media_offset,media_error,config,config_ok,brightness,idle_confirmed,active_known,last_touch,EN,fetch_pending,cover_key,art_pending,room_selected,room_detail,room_offset,print_key,print_art_pending,intent
    global room_picker,room_switching,view
    old=config;music_data=data.pop('music_state',None);config=data
    if 'default_room_id' in data:
        room_api.requested_room='' if data.get('room_id')==data.get('default_room_id') else data.get('room_id','')
    if room_switching:
        room_switching=False;room_picker=False;view=0
    if old.get('room_id')!=data.get('room_id') and music_data is None:state[0]=None;last_fetch[0]=None

    if old.get('music_target')!=data.get('music_target') or not data.get('apps',[False]*4)[0]:clear_volume();clear_player()
    scope=data.get('library_scope',media_scope)
    if scope!=media_scope or old.get('music_target')!=data.get('music_target') or not data.get('apps',[False]*4)[0]:
        media_cache.clear();media_scope=scope;media_items=[];media_offset=0;media_pending=False;media_error=''
        if page==0 and view==2:media_open(None)
    config_ok=True;brightness=data['brightness'];EN=data.get('language','en' if EN else 'de')=='en'
    if music_data is not None:
        prior_music=state[0];prior_takeover=takeover_at;prior_volume=volume_intent;prior_player=player_intent
        state[0]=music_data;received[0]=now();last_fetch[0]=now();check_takeover(music_data);check_volume(music_data);check_player(music_data);media_start_check(music_data)
        if page==0 and view!=2 and (music_changed(prior_music,music_data,volume_intent is not None and prior_volume is volume_intent) or prior_takeover!=takeover_at or prior_volume!=volume_intent or prior_player!=player_intent):request_render()
        key=(music_data.get('cover_reference'),data.get('display_mode','full_cover'))
        if cover_key!=key:
            cover_key=None;art_pending=bool(key[0]) and own_music(music_data)
    for i in range(4):
        if not data.get('apps',[False]*4)[i]:
            state[i]=None;last_fetch[i]=None
    if not data.get('apps',[False]*4)[0]:ambient.clear();cover_key=None;art_pending=False
    if old.get('language')!=data.get('language'):
        try:
            with open('/curnt_presto_language.txt','w') as f:f.write('en' if EN else 'de')
        except OSError:pass
    new_idle=data.get('idle') is True
    # Unknown activity is deliberately not permission to sleep.
    if not new_idle:
        if asleep:wake()
        last_touch=now()
    elif not idle_confirmed:last_touch=now()
    idle_confirmed=new_idle;active_known=True
    if not asleep:gfx.apply_brightness(presto,brightness)
    if old.get('room_id')!=data.get('room_id'):
        state[1]=None;last_fetch[1]=None;room_selected=None;room_detail=False;room_offset=0;intent=None
        if page==1:fetch_pending=True
    if old.get('display_mode')!=data.get('display_mode') or old.get('music_target')!=data.get('music_target'):
        cover_key=None;art_pending=bool((state[0] or {}).get('cover_reference')) and own_music()
    if not data.get('apps',[False]*4)[2]:print_key=None;print_art_pending=False
    if page>=0 and not app_enabled(page):select(-1)
    elif old!=data:request_render()

def save_jpeg(data,path,field='jpeg'):
    encoded=data.get(field)
    if not encoded:return False
    raw=binascii.a2b_base64(encoded)
    with open(path,'wb') as f:f.write(raw)
    return True

def next_due_app():
    if volume_intent is not None and volume_ack is not None and app_enabled(0) and (last_fetch[0] is None or age(last_fetch[0])>=1000):return 0
    candidates=[]
    for i in range(4):
        if not app_enabled(i):continue
        interval=REFRESH_MS[i] if i==page else BACKGROUND_MS[i]
        if (i==1 and intent is not None) or (i==0 and (takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending')):interval=700
        if i==0 and ((player_intent is not None and player_ack is not None) or (media_start is not None and media_start_ack is not None)):interval=2000
        elapsed=age(last_fetch[i]) if last_fetch[i] is not None else 100000
        if elapsed>=interval or (i==page and fetch_pending):
            candidates.append((elapsed/interval+(1 if i==page else 0),i))
    return max(candidates)[1] if candidates else None


async def network_tick():
    global net_status,last_connect,last_settings,last_ota,booting,reveal_at,splash_anim,config_ok,idle_confirmed,active_known,status,pending,confirmation,fetch_pending,media_pending,media_items,art_pending,cover_key,print_art_pending,print_key,network_ready,boot_message,offline_choice,boot_animation_requested,command_busy,intent,wifi_attempt,takeover_at,media_error,media_offset,time_patch_key,volume_pending,volume_ack,volume_notice
    global player_ack,media_start,media_start_ack,media_start_error,room_switching,action_notice
    if globals().get("splash_anim") is not None or globals().get("reveal_at") is not None or (globals().get("boot_animation_requested") and wlan.isconnected() and network_ready):return
    if not wlan.isconnected():
        if room_switching:
            room_switching=False;room_api.requested_room=config.get('room_id','') if config.get('room_id')!=config.get('default_room_id') else '';request_render()
        network_ready=False;active_known=False
        if net_status!='offline':net_status='offline';status=tr('WLAN nicht verbunden','Wi-Fi disconnected');request_render()
        if age(last_connect)<1500:return
        last_connect=now();wifi_attempt+=1;started=now()
        boot_message=tr('WLAN wird verbunden ...','Connecting Wi-Fi ...');request_render()
        try:
            # Native EzWiFi already initialised by Presto; don't start competing STA joins.
            if not wlan.isconnected():await presto.wifi.connect(timeout=10,retries=1)
        except Exception as exc:print('CURNT EzWiFi:',type(exc).__name__,str(exc))
        print('CURNT WiFi attempt',wifi_attempt,'ms',age(started),'status',wlan.status())
        if not wlan.isconnected():
            offline_choice=True;boot_message=tr('WLAN nicht erreichbar – neuer Versuch','Wi-Fi unavailable - retrying');request_render()
            pending=None;intent=None;takeover_at=None;action_notice=None;clear_volume(tr('WLAN nicht verbunden','Wi-Fi disconnected'));clear_player(tr('WLAN nicht verbunden','Wi-Fi disconnected'))
        return
    if net_status!='online':
        net_status='online';last_settings=time.ticks_add(now(),-30000);boot_message=tr('Master wird verbunden ...','Connecting to master ...');request_render();print('CURNT WiFi ready ms',age(boot_at))
    if time.localtime()[0]<2025:
        started=now();boot_message=tr('Uhrzeit wird synchronisiert ...','Synchronizing clock ...');request_render()
        await asyncio.sleep_ms(20)
        try:
            import ntptime
            if hasattr(ntptime,'timeout'):ntptime.timeout=2
            ntptime.settime();print('CURNT NTP ms',age(started))
        except Exception as exc:
            print('CURNT NTP:',exc);offline_choice=True;boot_message=tr('Uhrzeit fehlt – neuer Versuch','Clock unavailable - retrying');request_render();await asyncio.sleep_ms(1500);return
    if globals().get("player_intent") is not None and globals().get("player_ack") is not None and last_fetch[0] is None and not ui_busy and pending is None and volume_pending is None and network_ready:
        await refresh(0);return
    if not network_ready or (age(last_settings)>=10000 and pending is None and volume_pending is None and not ui_busy and not (page==0 and view==2 and media_pending)):
        p=page;started=now();was_ready=network_ready;previous_status=status;requested=room_api.requested_room
        try:
            data=await fetch_settings(p)
            if requested!=room_api.requested_room:return  # discard a poll begun before room selection
            # Settings idle decision must correspond to the currently displayed app.
            if p!=page:data['idle']=False
            status='';apply_settings(data);network_ready=True;offline_choice=False
            if booting:boot_animation_requested=True
            print('CURNT master settings ms',age(started))
            if not was_ready or booting or previous_status!=status:request_render()
        except Exception as exc:
            if requested!=room_api.requested_room:return
            if room_switching:
                room_switching=False;room_api.requested_room=config.get('room_id','') if config.get('room_id')!=config.get('default_room_id') else '';request_render()
            network_ready=False;active_known=False;status=errors(exc);offline_choice=True
            boot_message=tr('Master nicht erreichbar – neuer Versuch','Master unavailable - retrying');request_render();await asyncio.sleep_ms(1500)
        last_settings=now();return
    if volume_pending is not None and not booting and pending is None:
        requested=volume_pending;volume_pending=None;command_busy=True
        target,value,_=requested
        try:
            if not app_enabled(0) or config.get('music_target')!=target or (state[0] or {}).get('source')!=target:
                raise ValueError('Playback target changed')
            started=now()
            result=await get('music/command',{'action':'volume','value':value,'source':target,'expected_source':target,'scoped':True})
            if result.get('accepted') is not True:raise ValueError('Volume not accepted')
            print('CURNT volume command ms',age(started))
            if volume_intent is requested:volume_ack=now()
        except Exception as exc:
            print('CURNT volume:',type(exc).__name__,str(exc))
            if volume_intent is requested:clear_volume(tr('Lautstärke nicht bestätigt','Volume not confirmed'));request_render()
        finally:command_busy=False
        last_fetch[0]=None
        return
    if pending is not None and not booting:
        path,payload,requested_page=pending;pending=None;command_busy=True
        player_write=path=='music/command' and payload.get('action') in ('play','pause','next','previous')
        media_write=path=='music/command' and payload.get('action')=='play_media'
        started=now()
        if player_write and player_intent is not None:print("CURNT player queue ms",age(player_intent[3]))
        try:
            if player_write and (not app_enabled(0) or payload.get('expected_source')!=config.get('music_target')):raise ValueError('Playback target changed')
            if media_write and (not app_enabled(0) or payload.get('source')!=config.get('music_target')):raise ValueError('Playback target changed')
            result=await get(path,payload);status='';last_fetch[requested_page]=None
            if path.startswith(('room/','print/','timer/')):
                if isinstance(result,dict) and result.get('accepted') is False:raise ValueError('Command not accepted')
                action_notice=(requested_page,tr('Befehl übermittelt','Command delivered'),'success',now()) if path!='print/prepare' else None
            if media_write and media_start is not None:
                if result.get('accepted') is not True:raise ValueError('Media not accepted')
                media_start_ack=now()
            if player_write:
                if result.get('accepted') is not True:raise ValueError('Command not accepted')
                player_ack=now()
                print('CURNT player command',payload['action'],'ms',age(started))
            if requested_page==page:fetch_pending=True
            if path=='print/prepare' and requested_page==page:confirmation=(str(result.get('action',''))+' '+str(result.get('name','')), 'print/confirm',{'printer':payload['printer'],'nonce':result['nonce']})
        except Exception as exc:
            status=errors(exc);last_fetch[requested_page]=None
            if path.startswith(('room/','print/','timer/')):action_notice=None
            if requested_page==page:fetch_pending=True
            if media_write and media_start is not None:
                media_start_error=(media_start[1],tr('Wiedergabe nicht bestätigt','Playback not confirmed'));media_start=None;media_start_ack=None
            if player_write:clear_player(tr('Befehl nicht bestätigt','Command not confirmed'))
            if path=='music/command' and payload.get('action')=='takeover':takeover_at=None
            if path=='music/command' and payload.get('action') in ('join','leave') and state[0] is not None:state[0]['raumfeld_job']='failed'
            if path=='room/command' and intent is not None and intent[0]==(payload['room'],payload['entity']):intent=None
        finally:command_busy=False
        if not player_write or player_intent is None:request_render()
        return
    if page<0 and not booting and splash_anim is None and reveal_at is None and age(last_touch)>=3000 and age(last_ota)>=15000 and not ui_busy:
        last_ota=now()
        try:
            old=curnt_ota.read_json(curnt_ota.RESULT) if curnt_ota.exists(curnt_ota.RESULT) else {}
            available=await get('update/check?version='+VERSION+'&job='+old.get('job','')+'&result='+old.get('result',''))
            if available.get('available') and page<0 and not ui_busy and age(last_touch)>=3000:curnt_ota.poll(VERSION,progress)
        except Exception as exc:print('CURNT OTA:',type(exc).__name__,str(exc))
        return
    if not config_ok:return
    if asleep:return  # settings activity checks above remain active
    if ui_busy:return  # do not start background work during touch/scroll
    if page==0 and view==2 and media_pending and media_category is not None:
        cat=media_category;show=media_show;scope=media_scope;key=(cat,show)
        try:
            path='music/media?category='+cat
            if show:path+='&show='+''.join(chr(b) if chr(b) in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' else '%%%02X'%b for b in show.encode())
            data=await get(path);items=data.get('items',[])
            if scope==media_scope and (cat in media_cats() or (cat=='episodes' and 'podcasts' in media_cats())):
                # Bounded cache, no truncation of the currently displayed list.
                media_cache.pop(key,None)
                while media_cache and (len(media_cache)>=5 or sum(len(v[1]) for v in media_cache.values())+len(items)>1500):
                    oldest=max(media_cache,key=lambda k:age(media_cache[k][0]));media_cache.pop(oldest)
                if len(items)<=1500:media_cache[key]=(now(),items)
                if key==media_key():media_items=items;media_offset=min(media_offset,media_max());media_error=''
        except Exception as exc:
            if key==media_key() and scope==media_scope:media_error=errors(exc)
        if key==media_key() and scope==media_scope:media_pending=False;request_render()
        return
    due=next_due_app()
    if due is not None:
        await refresh(due);return
    if art_pending and app_enabled(0) and (config.get('display_mode')!='text' or config.get('led_enabled')):
        art_pending=False;s=state[0] or {};mode=config.get('display_mode','full_cover')
        try:
            data=await get('music/cover?size='+('presto_large' if mode=='contour_large' else 'presto_full' if mode=='full_cover' else 'presto'))
            if data.get('cover_reference')==s.get('cover_reference')==(state[0] or {}).get('cover_reference') and mode==config.get('display_mode','full_cover'):
                if mode=='text' or save_jpeg(data,cover_path):
                    cover_key=(s.get('cover_reference'),mode)
                    time_patch_key=cover_key if mode=='full_cover' and save_jpeg(data,time_patch_path,'time_patch') else None
                ambient.set_palette(s.get('cover_reference'),data.get('palette'),now(),time.ticks_diff)
        except Exception as exc:print('CURNT artwork:',exc)
        if page==0:request_render()
        return
    if print_art_pending and app_enabled(2):
        print_art_pending=False;s=state[2] or {};mode=image_mode
        try:
            pid=safe_id(s.get('_printer_id'));data=await get('print/image?printer='+pid+'&mode='+mode)
            if pid==(state[2] or {}).get('_printer_id') and mode==image_mode:print_key=(pid,s.get('job_id'),mode) if save_jpeg(data,print_path) else None
        except Exception as exc:print('CURNT print image:',exc);print_key=None
        if page==2:request_render()

async def network_loop():
    while True:
        try:await network_tick()
        except Exception as exc:print('CURNT network task:',type(exc).__name__,str(exc));await asyncio.sleep_ms(1000)
        await asyncio.sleep_ms(40)


def leds(force=False):
    global last_led,led_started,led_phase
    stamp=now();level=config.get('led_brightness',0) if config.get('led_enabled') else 0
    pulse=led_started is not None and led_app==page
    music_on=level and not asleep and page==0 and active_music() and ambient.colors
    if not force and time.ticks_diff(stamp,last_led)<(40 if pulse else 100):return
    last_led=stamp
    if not level or asleep or page<0:
        led_started=None;led_phase=0;music_on=False;pulse=False
    if not pulse and not music_on and all(rgb==(0,0,0) for rgb in led_sent):return
    colors=ambient.frame(stamp,time.ticks_diff) if music_on else [(0,0,0)]*7
    if pulse:
        # Cap a frame's elapsed time so a synchronous drawing stall cannot
        # consume the entire pulse. The initial visible seed is sent immediately.
        elapsed=max(0,time.ticks_diff(stamp,led_started));led_started=stamp
        if not force:led_phase+=min(80,elapsed)
        weight=pulse_weight(led_phase)
        if weight is None:led_started=None;led_phase=0
        else:colors=[tuple(round(v+(target-v)*weight) for v,target in zip(c,RGB[led_app])) for c in colors]
    for i,color in enumerate(colors):
        rgb=tuple(round(v*level) for v in color)
        if led_sent[i]!=rgb:
            try:presto.set_led_rgb(i,*rgb);led_sent[i]=rgb
            except Exception as exc:print('CURNT LED:',i,exc)

# Local display standby. Touch is swallowed from first contact through release.
def power_tick():
    global asleep
    timeout=config.get('idle_seconds',0)
    if not asleep and not room_switching and timeout and config_ok and active_known and idle_confirmed and not pending and media_start is None and volume_pending is None and volume_intent is None and not command_busy and not confirmation and not booting and splash_anim is None and reveal_at is None and age(last_touch)>=timeout*1000:
        presto.set_backlight(0);asleep=True;leds(True)


async def run():
    global last_touch,swallow,highlighted,reveal_at,splash_anim,booting,prior_page,page,view,last_local_tick,fetch_pending,ui_busy,dirty,boot_animation_requested,room_offset,pressed_rect,media_offset,media_scroll_at,volume_notice
    global player_notice,room_pick_offset,action_notice
    splash();presto.touch_poll()
    task=asyncio.create_task(network_loop())
    down=False;drag=False;sx=sy=lx=ly=0;gesture=False;swiped=False;scrolling=False;scroll_origin=0;last_reveal_frame=-1
    try:
        while True:
            presto.touch_poll();x,y,touched=presto.touch_a;ui_busy=touched or down
            if boot_animation_requested and not booting:boot_animation_requested=False
            if boot_animation_requested and booting and wlan.isconnected() and network_ready and not touched and not down:
                boot_animation_requested=False;booting=False;dirty=False
                try:
                    boot_logo_effect()
                except Exception as exc:print('CURNT logo effect:',exc)
                menu();curnt_ota.healthy()
            if touched:
                last_touch=now()
                if asleep:wake();swallow=True;drag=False;gesture=False
                if booting:
                    if not down and offline_choice and y>=438 and 120<=x<=360 and not curnt_ota.exists(curnt_ota.JOURNAL):booting=False;render()
                    swallow=True
                if not swallow:
                    if not down:
                        sx=lx=x;sy=ly=y;swiped=False;scrolling=False;scroll_origin=media_offset;drag=button_at(x,y) is None and ring_hit(x,y)
                        gesture=page>=0 and x<72 and y<67 and not confirmation and not room_switching
                        if gesture:select(-1);reveal_at=None
                        if drag:adjust(x,y)
                        elif not gesture and page>=0:
                            pressed_rect=button_at(x,y)
                            if pressed_rect is not None:press_feedback(pressed_rect,True)
                    elif drag and (x!=lx or y!=ly):adjust(x,y)
                    elif not room_picker and page==0 and view==2 and media_category is not None and MEDIA_TOP<=sy<MEDIA_BOTTOM and not gesture:
                        if scrolling or abs(y-sy)>=12:
                            scrolling=True
                            if pressed_rect is not None:press_feedback(pressed_rect,False);pressed_rect=None
                            if age(media_scroll_at)>=30:
                                new=max(0,min(media_max(),scroll_origin+sy-y))
                                if abs(new-media_offset)>=4 or not swiped:media_offset=new;media_list(True);swiped=True
                                media_scroll_at=now()
                    elif not room_picker and not gesture and not swiped and page>=0 and not confirmation:
                        dx=x-sx;dy=y-sy
                        if abs(dx)>=45 and abs(dx)>abs(dy)*1.25 and ((sx<75 and dx>0) or (sx>405 and dx<0)):
                            press_feedback(pressed_rect,False);pressed_rect=None;change_view(1 if dx<0 else -1);swiped=True
                    if page<0 and (gesture or not drag):
                        q=home_target(sx,sy,x,y) if gesture else quadrant(x,y)
                        if q!=highlighted:
                            old=highlighted;highlighted=q;menu_highlight(old,q)
                    lx=x;ly=y
            elif down:
                released=pressed_rect;pressed_rect=None;press_feedback(released,False)
                
                if swallow:swallow=False
                elif scrolling:
                    media_offset=max(0,min(media_max(),scroll_origin+sy-ly));media_list();presto.partial_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)
                elif drag:
                    release_ring()
                    if page in (0,3):ring_region(True)
                    else:render()
                elif gesture:
                    q=home_target(sx,sy,lx,ly)
                    if q>=0:select(q)
                elif not swiped:
                    dx=lx-sx;dy=ly-sy
                    if room_picker and not room_switching and abs(dy)>=35 and abs(dy)>abs(dx):
                        room_pick_offset=max(0,min(max(0,len(config.get('rooms',[]))-6),room_pick_offset+ (3 if dy<0 else -3)))
                        render();down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if not room_picker and room_grid() and len(room_devices())>4 and abs(dy)>=55 and abs(dy)>abs(dx)*1.25:
                        room_offset=max(0,min((len(room_devices())-1)//4*4,room_offset+(4 if dy<0 else -4)))
                        render();down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if not room_picker and page==1 and not room_grid() and active_device()[1].get('mode')!='value' and active_device()[1].get('toggle') and 124<=sx<=356 and 204<=sy<=286 and abs(dx)>=35 and abs(dx)>abs(dy):
                        action='on' if dx>0 else 'off'
                        if active_device()[1].get('state')!=action:room_command(action)
                        down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if not room_picker and page>=0 and not confirmation and abs(dx)>=45 and abs(dx)>abs(dy)*1.25 and ((sx<75 and dx>0) or (sx>405 and dx<0)):change_view(1 if dx<0 else -1)
                    elif not room_picker and page==0 and view==0 and media_start is None and media_start_error is None and own_music() and abs(dx)>70 and abs(dx)>abs(dy)*1.25:music_command('next' if dx<0 else 'previous')
                    elif released is not None:
                        if gfx.contains(released,lx,ly) and abs(dx)<25 and abs(dy)<25:
                            tap(lx,ly)
                    elif abs(dx)<25 and abs(dy)<25 and button_at(lx,ly) is None:tap(lx,ly)
                drag=False;gesture=False;swiped=False
                if page<0 and highlighted>=0:
                    old=highlighted;highlighted=-1;menu_highlight(old,-1)
                else:highlighted=-1
                last_touch=now()
            elif swallow:swallow=False
            if not touched and not down:
                if volume_intent is not None and ((volume_ack is not None and age(volume_ack)>=20000) or (volume_ack is None and age(volume_intent[2])>=30000)):
                    clear_volume(tr('Lautstärke nicht bestätigt','Volume not confirmed'));request_render()
                if media_start is not None:media_start_check(state[0] or {},False)
                if player_intent is not None and ((player_ack is not None and age(player_ack)>=20000) or (player_ack is None and age(player_intent[3])>=30000)):
                    clear_player(tr('Befehl nicht bestätigt','Command not confirmed'));request_render()
                if action_notice is not None and age(action_notice[3])>=(35000 if action_notice[2]=='progress' else 2400):
                    old_page=action_notice[0];action_notice=None
                    if page==old_page:request_render()
                if player_notice is not None and age(player_notice[1])>=6000:
                    player_notice=None
                    if page==0:request_render()
                if volume_notice is not None and age(volume_notice[1])>=6000:
                    volume_notice=None
                    if page==0:request_render()
                if dirty:dirty=False;render()
                power_tick()
                tick=now()//1000
                if not asleep and not room_picker and not confirmation and tick!=last_local_tick:
                    if page==3 and view==0 and (state[3] or {}).get('status')=='running':ring_region(True)
                    elif page==0 and view==0 and active_music() and (state[0] or {}).get('raumfeld_job')!='pending' and takeover_at is None and media_start is None and media_start_error is None:music_tick()
                    last_local_tick=tick
            leds();down=touched;await asyncio.sleep_ms(12)
    finally:task.cancel()


asyncio.run(run())
