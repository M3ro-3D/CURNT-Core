# CURNT Presto — native UI and authenticated app control.
import time, math, gc, asyncio, os
import curnt_ota
VERSION="0.8.2ht2"
from presto import Presto
from pngdec import PNG
from curnt_presto_api import read, get, settings as fetch_settings, safe_id, artwork as fetch_artwork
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
RGB=((30,215,96),(52,152,219),(247,119,33),(209,63,79),(174,130,232))
COLORS=[d.create_pen(*c) for c in RGB]
NAMES=('MUSIC','ROOM','PRINT','TIMER','AV')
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
CLIMATE_R=172;CLIMATE_CY=269
def room_ring():
    return (CLIMATE_R,CLIMATE_CY) if page==1 and not room_grid() and active_device()[0]=='climate' else (ROOM_R,ROOM_CY)

def circle(x,y,r,pen):
    gfx.disc(d,vector,x,y,r,pen)

def arc(value,pen,full=False):
    gfx.arc(d,vector,value,pen,full,*(room_ring() if page==1 else (R,CY)))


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
state=[None]*5; received=[0]*5; last_fetch=[None]*5; agenda_offset=0; av_selected=None; av_source_offset=0
room_picker=False; room_switching=False; room_pick_offset=0
room_override=None; timer_room=""
config={}; status=''; net_status=''; EN=False; config_ok=False
try:
    with open('/curnt_presto_language.txt') as f:EN=f.read().strip()=='en'
except OSError:EN=True
last_touch=time.ticks_ms(); last_connect=time.ticks_add(last_touch,-30000)
last_settings=time.ticks_add(last_touch,-30000); last_ota=last_settings
settings_revision=""; art_retry_at=None
brightness=getattr(local_config,'BRIGHTNESS',0.5) if 'local_config' in globals() else 0.5; asleep=False; swallow=False; booting=True; boot_at=last_touch
HOME_IDLE_MS=900000; HOME_SAMPLE_MAX_MS=30000
home_idle_since=None; home_idle_sample=None
idle_confirmed=False; active_known=False; preview=None; timer_seconds=300; timer_unit=1; preset=0
pending=None; confirmation=None; fetch_pending=False; highlighted=-1; reveal_at=None; splash_anim=None
media_items=[]; media_offset=0; media_category=None; media_show=None; media_pending=False
media_cache={}; media_error=''; media_scope=None; media_show_name=''; media_return_offset=0; media_scroll_at=0
MEDIA_TOP=78; MEDIA_BOTTOM=410; MEDIA_ROW=52; MEDIA_TTL=300000
held_track=None; held_since=None
cover_key=None; cover_path='/curnt_presto_cover.tmp'; print_key=None; print_path='/curnt_presto_print.tmp'; image_mode='model'; art_pending=False; print_art_pending=False
last_local_tick=-1; led_started=None; led_phase=0; led_app=-1; ambient=Ambient(); last_led=last_touch; led_sent=[None]*7
REFRESH_MS=(3000,5000,15000,5000,5000)
BACKGROUND_MS=(18000,20000,25000,10000,30000)
# Local command intent survives lagging HA polls, keyed to room and entity.
ADJUST_IDLE_MS=500
room_adjust=None
intent=None; volume_intent=None; volume_pending=None; volume_ack=None; volume_notice=None; command_busy=False; ui_busy=False; dirty=False; boot_message=''; offline_choice=False
last_retry=last_connect; network_ready=False; boot_phase='wifi'; boot_animation_requested=False
player_intent=None; player_ack=None; player_notice=None; action_notice=None
room_followup=None
background_task=None; background_interrupted=False
media_start=None; media_start_ack=None; media_start_error=None
swipe_started=False; wifi_attempt=0; last_progress_pos=None; takeover_at=None; takeover_target=None; takeover_station=None
MENU_FILL=[d.create_pen(*(tuple(round(c*.14) for c in rgb))) for rgb in RGB]
MENU_FOCUS=[d.create_pen(*(tuple(round(c*.28) for c in rgb))) for rgb in RGB]
TRACK=d.create_pen(40,40,40)


def tr(de,en): return en if EN else de

def now(): return time.ticks_ms()

def age(t): return time.ticks_diff(now(),t)

def app_enabled(i):
    apps=config.get('apps',[])
    return config_ok and 0<=i<len(apps) and apps[i]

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
    elif i==4:
        q=Polygon();q.rectangle(x-29,y-24,58,39,(4,4,4,4),4);d.set_pen(pen);vector.draw(q)
        polygon(((x-8,y-15),(x-8,y+5),(x+10,y-5)),pen)
        joined_path(((x,y+15),(x,y+23)),pen,4);joined_path(((x-17,y+23),(x+17,y+23)),pen,4)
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

def y_is_header(rect):return rect[1]==0 and rect[3]==66

def press_feedback(rect,pressed):
    if rect is None or asleep or page<0:return
    if y_is_header(rect):return  # never paint a solid marker over a full-cover header
    if page==0 and view==0 and rect==RADIO_HEART_RECT:return  # preserve artwork beneath the icon
    x,y,w,h=rect
    if page==0 and view==2 and media_category is None and rect in MODE_RECTS:
        mode_button(MODE_RECTS.index(rect),state[0] or {},False,pressed);presto.partial_update(*rect);return
    if page==0 and view==0 and own_music() and y==CONTROL_Y-26:
        i=CONTROL_X.index(x+36);player_button(i,player_playing(state[0] or {}),False,pressed,radio=(state[0] or {}).get('audio_source')=='radio')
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

def player_touch_index(rect):
    if rect is None or page!=0 or view!=0 or room_picker or confirmation or not own_music():return None
    if rect[1:]!=(CONTROL_Y-26,72,52):return None
    try:return CONTROL_X.index(rect[0]+36)
    except ValueError:return None

def button_at(x,y):
    # The canonical rectangles are still used for drawing and feedback. Only
    # hit testing uses the larger, non-overlapping five-column touch band.
    if page==0 and view==0 and not room_picker and not confirmation and own_music() and 0<=x<480 and 416<=y<480:
        i=min(4,x//96);rect=(CONTROL_X[i]-36,CONTROL_Y-26,72,52)
        if rect in hit_regions:return rect
    return next((r for r in hit_regions if gfx.contains(r,x,y)),None)

def player_release(rect,sx,sy,x,y):
    i=player_touch_index(rect)
    if i is None or abs(x-sx)>=25 or abs(y-sy)>=25:return False
    current=button_at(x,y)
    # Never activate the neighbouring button on release. Small drift into the
    # margin above the control band is allowed; dispatch uses the original hit.
    return current==rect or (current is None and 96*i<=x<96*(i+1) and 408<=y<480)


def btn(label,x,y,w,h,pen=FG,enabled=True,selected=False):
    frame(x,y,w,h,enabled,selected)
    text(label,x+w//2,y+h//2+2,24 if h>=42 else 20,FG if enabled else MUTED,'center',w-22,True)

header_shapes=None
HEADER_C_POINTS=((831, 633), (825, 670), (809, 703), (785, 732), (756, 755), (721, 772), (684, 783), (647, 786), (609, 783), (574, 771), (541, 753), (512, 729), (488, 700), (468, 667), (454, 631), (447, 595), (446, 557), (452, 521), (465, 487), (484, 455), (507, 427), (535, 403), (566, 384), (600, 371), (636, 365), (669, 366), (702, 373), (734, 385), (762, 403), (787, 425), (807, 451), (820, 481), (826, 514), (761, 519), (756, 495), (746, 475), (732, 457), (714, 444), (694, 434), (672, 428), (649, 426), (627, 428), (604, 435), (583, 446), (564, 461), (547, 479), (533, 499), (522, 521), (515, 544), (512, 569), (513, 594), (519, 618), (528, 642), (542, 663), (558, 683), (577, 699), (598, 712), (621, 720), (644, 724), (668, 723), (691, 718), (713, 709), (732, 696), (748, 679), (760, 658), (767, 633))
header_c_transform=None
header_identity=None
def header_logo():
    global header_shapes,header_c_transform,header_identity
    if header_shapes is None:
        tl=Polygon();tl.arc(28,24,12,180,270,2)
        br=Polygon();br.arc(52,48,12,0,90,2)
        glyph=Polygon();glyph.path(*HEADER_C_POINTS)
        header_c_transform=Transform();header_c_transform.scale(1/16,1/16)
        header_identity=Transform()
        header_shapes=(tl,br,glyph)
    tl,br,glyph=header_shapes;accent=COLORS[page]
    d.set_pen(MUTED);vector.draw(tl)
    box(28,12,10,2,MUTED);box(16,24,2,10,MUTED)
    d.set_pen(accent);vector.draw(br)
    box(42,12,22,2,accent);box(62,12,2,36,accent)
    box(16,58,36,2,accent);box(16,38,2,22,accent)
    d.set_pen(FG)
    vector.set_transform(header_c_transform)
    try:vector.draw(glyph)
    finally:vector.set_transform(header_identity)


def control_room_id():
    choices=config.get('rooms',[])
    if room_override is not None and any(r.get('id')==room_override for r in choices):return room_override
    return config.get('default_room_id',config.get('room_id',''))


def room_choices(p):
    if p==3:
        choices=config.get('timer_rooms',[])
        return ([{'id':'','name':tr('Standardausgabe','Default output')}]+choices) if choices or timer_room else []
    return config.get('rooms',[])


def selected_room(p):
    return control_room_id() if p==1 else timer_room if p==3 else config.get('room_id','')


def selected_room_name(p):
    rid=selected_room(p)
    for room in room_choices(p):
        if room.get('id')==rid:return room.get('name','')
    return config.get('room_name','') if p==1 else tr('Standardausgabe','Default output') if p==3 and not rid else ''


def context_title():
    room=config.get('room_name','')
    if page==0:
        if media_start is not None or media_start_error is not None:return tr('Wiedergabe','Playback')
        if view==1:return tr('Lautstärke','Volume')
        if view==2:
            if media_category is None:return tr('Musik auswählen','Choose music')
            if media_category in COMFORT_CATS:return media_name(media_category)
            return {'playlists':tr('Playlist auswählen','Choose playlist'),'podcasts':tr('Podcast auswählen','Choose podcast'),'artists':tr('Künstler auswählen','Choose artist'),'albums':tr('Album auswählen','Choose album'),'tracks':tr('Lieblingssong auswählen','Choose liked song'),'episodes':tr('Folge auswählen','Choose episode')}.get(media_category,tr('Musik auswählen','Choose music'))
    if page==1:
        # Single-device rooms remain direct controls. Show their room name when
        # switching is available; multi-device details keep the device title.
        if room_detail or (len(room_choices(1))<=1 and not room_grid() and room_devices()):return active_device()[1].get('name') or selected_room_name(1)
        return selected_room_name(1)
    if page==2:return tr('Druckaktionen','Print actions') if view==2 else tr('Druckvorschau','Print preview') if view==1 else (state[2] or {}).get('printer_name') or room
    if page==3:
        if view==1:return tr('Vorlage auswählen','Choose preset')
        if (state[3] or {}).get('status')=='running':return tr('Restzeit','Remaining')
        if (state[3] or {}).get('status') in ('alarm','firing'):return tr('Alarm','Alarm')
        return selected_room_name(3) or tr('Gongziel fehlt','Chime output missing') if room_choices(3) else tr('Einstellen','Set time')
    if page==4:return room or tr('Raum wählen','Choose room')
    return room


def room_header_available():
    if current_notice() or room_picker or confirmation:return False
    if page==4:return bool(room_choices(4)) and (not config.get('room_id') or len(room_choices(4))>1)
    if page==1:return not room_detail and len(room_choices(1))>1
    if page==3:return view==0 and state[3] is not None and (state[3] or {}).get('status') not in ('running','alarm','firing') and (len(room_choices(3))>1 or bool(timer_room))
    return bool(config.get('room_name')) and context_title()==config.get('room_name') and len(config.get('rooms',[]))>1 if page in (0,4) else False


def home_width():
    vector.set_font_size(28)
    return min(240,max(150,78+round(vector.measure_text(NAMES[page],0,0)[2])+10)) if page>=0 else 0

def header(divider=True):
    # Home hit area includes the label, while the room target starts after it.
    header_logo()
    name=NAMES[page];context=tr('Raum auswählen','Choose room') if room_picker else context_title();size=28
    right=438 if room_header_available() else 464
    if room_header_available():
        # One antialiased vector contour, not three stacked rectangles.
        polygon(((446,33),(448,31),(452,35),(456,31),(458,33),(452,39)),COLORS[page]);hit_regions.append((home_width(),0,480-home_width(),66))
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
    if action_notice is not None and action_notice[0]==page and age(action_notice[3])<(35000 if action_notice[2]=='progress' else 5000 if action_notice[2]=='warning' else 2400):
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
        hit_regions[:]=[r for r in hit_regions if not y_is_header(r)]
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

def menu_slots():
    slots=[0,1,2,3]
    if app_enabled(4):
        for i in (3,2,1,0):
            if not app_enabled(i):
                slots[i]=4;break
    return slots

def av_in_center():
    return app_enabled(4) and 4 not in menu_slots()

def quadrant(x,y):
    if (x-240)**2+(y-240)**2<74**2 or (x-240)**2+(y-240)**2>210**2: return -1
    return menu_slots()[(0 if x<240 else 1) if y<240 else (3 if x<240 else 2)]

def draw_menu_quadrant(i,fraction=1):
    x,y=MENU_CENTERS[i];radius=max(75,round(74+128*fraction));inner=74
    angle=MENU_ANGLES[i];lift=0
    a=math.radians(90-angle);dx=round(lift*math.cos(a));dy=round(lift*math.sin(a))
    q,edge=menu_shape(i,dx,dy,radius,inner)
    app=menu_slots()[i]
    d.set_pen(MENU_FOCUS[app] if app_enabled(app) and highlighted==app else MENU_FILL[app] if app_enabled(app) else PANEL);vector.draw(q)
    if radius>10:
        d.set_pen(COLORS[app] if app_enabled(app) else TRACK);vector.draw(edge)
    if fraction>=.78:
        ix=round(240+(x-240)*.97)+dx;iy=round(240+(y-240)*.97)+dy
        icon(app,ix,iy,COLORS[app] if app_enabled(app) else MUTED)

def menu(fraction=1):
    clear()
    for i in range(4):draw_menu_quadrant(i,fraction)
    if av_in_center():
        circle(240,240,64,PANEL)
        q=Polygon();q.circle(240,240,61,3);d.set_pen(COLORS[4]);vector.draw(q)
        q=Polygon();q.rectangle(215,205,50,33,(4,4,4,4),3);d.set_pen(COLORS[4]);vector.draw(q)
        polygon(((234,212),(234,231),(250,221)),COLORS[4])
        joined_path(((240,238),(240,243)),COLORS[4],3)
        joined_path(((226,243),(254,243)),COLORS[4],3)
        text('AV',240,263,23,COLORS[4],'center',110,True)
    else:logo('hub',203,203)
    notice=current_notice()
    if notice:notice_panel(*notice,rect=(40,410,400,58))
    presto.update()

def menu_highlight(old,new):
    # Redraw only the old/new quadrant. Keep the centre logo and offline footer intact.
    if current_notice() or app_enabled(4):menu();return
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
                and not s.get('pending_dock_transfer') and takeover_at is None
                and (s.get('audio_source')!='radio' or s.get('radio_can_takeover') is True))

def check_takeover(s):
    global takeover_at,status,cover_key,art_pending
    if takeover_at is None:return
    if config.get('music_target')!=takeover_target:
        takeover_at=None;return
    if s.get('source')==takeover_target and s.get('playing') is True and (takeover_station is None or (s.get('audio_source')=='radio' and s.get('radio_station_id')==takeover_station and s.get('raumfeld_job')=='done')):
        takeover_at=None;status='';cover_key=None;art_pending=bool(s.get('cover_reference'))
    elif takeover_station is not None and s.get('raumfeld_job')=='failed':
        takeover_at=None;status=tr('Übernahme nicht bestätigt','Transfer not confirmed')
    elif age(takeover_at)>=12000 and s.get('raumfeld_job')!='pending':
        takeover_at=None;status=tr('Übernahme nicht bestätigt','Transfer not confirmed')

def clear_volume(message=None):
    global volume_intent,volume_pending,volume_ack,volume_notice
    volume_intent=None;volume_pending=None;volume_ack=None
    if message:volume_notice=(message,now())

def check_volume(s):
    if volume_intent is None:return
    target,value,_,audio_source=volume_intent
    if config.get('music_target')!=target or s.get('source')!=target or s.get('audio_source')!=audio_source or not s.get('can_volume'):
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
    keys=('audio_source','title','artist','album','source','sources','playing','track_id','cover_reference','duration','volume','can_volume','repeat','shuffle','can_repeat','can_shuffle','media_categories','podcast_mode','pending_dock_transfer','raumfeld_action','raumfeld_job','group_speakers','group_job','group_source','group_error','group_action','actual_source','radio_can_takeover','radio_station_id','radio_job_action','series','series_supported','radio_query','radio_playlist','radio_discovery','bookmarks','can_bookmark','sleep_timer','can_sleep_timer')
    return any(a.get(k)!=b.get(k) for k in keys if not (ignore_volume and k=='volume'))

def update_artwork(previous, current):
    global held_track,held_since,cover_key,art_pending,art_retry_at
    mode=config.get('display_mode','full_cover')
    key=(current.get('cover_reference'),mode)
    if not own_music(current) or (mode=='text' and not config.get('led_enabled')):
        held_track=None;held_since=None;cover_key=None;art_pending=False;ambient.clear();return
    if key[0] and cover_key==key:
        held_track=None;held_since=None;art_pending=False;return
    if cover_key and cover_key[1]==mode and mode!='text' and own_music(previous or {}):
        if held_track is None and cover_key[0]==previous.get('cover_reference'):
            held_track={k:previous.get(k) for k in ('title','artist','album','cover_reference')}
            held_since=now()
        if held_track is not None and current.get('audio_source')=='radio':
            # Radio metadata is independent of asynchronous artwork.
            for field in ('title','artist','album'):held_track[field]=current.get(field)
    else:
        held_track=None;held_since=None;cover_key=None
    art_pending=bool(key[0])


def held_visible(s):
    return held_track is not None and cover_key is not None and own_music(s)

def display_cover_reference(s):
    return held_track['cover_reference'] if held_visible(s) else s.get('cover_reference')

def display_music(s):
    if held_visible(s):
        return dict(s,**held_track)
    return s


def expire_held_track():
    global held_track,held_since,cover_key,time_patch_key
    if held_since is not None and age(held_since)>=6000:
        held_track=None;held_since=None;cover_key=None;time_patch_key=None
        request_render()


def progress_pos(s):
    return min(num(s.get('duration')),num(s.get('position'))+(max(0,num(s.get('sample_age_seconds')))+max(0,age(received[0]))/1000 if s.get('playing') else 0))

def jpeg_show(path,x,y,half=False):
    try:
        import jpegdec
        j=jpegdec.JPEG(d);j.open_file(path);j.decode(x,y,jpegdec.JPEG_SCALE_HALF if half else jpegdec.JPEG_SCALE_FULL);return True
    except Exception as exc:
        print('CURNT image:',type(exc).__name__,str(exc));return False

# Contour layout keeps the 240px Master artwork and a clear header gap.
CONTOUR=(110,76,370,334)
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
    text(value,x,y,22 if len(value)<=5 else 20,FG,align,86 if align=='center' else 104)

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

def player_hourglass(x,y,pen):
    # The upper and lower chambers meet at the waist. Flat, balanced caps,
    # native vector fill and no overlaid paths/segments.
    pts=((-10,-12),(10,-12),(10,-9),(8,-9),(7,-5),(2,0),
         (7,5),(8,9),(10,9),(10,12),(-10,12),(-10,9),
         (-8,9),(-7,5),(-2,0),(-7,-5),(-8,-9),(-10,-9))
    polygon(tuple((x+px,y+py) for px,py in pts),pen)

def player_button(i,playing,register=True,pressed=False,radio=False):
    x=CONTROL_X[i];y=CONTROL_Y;p=player_feedback()
    active=p is not None and i=={'previous':1,'play':2,'pause':2,'next':3}.get(p[0],-1)
    if register:hit_regions.append((x-36,y-26,72,52))
    pen=COLORS[0] if pressed else FG
    if i==2:
        # Solid primary control restores the old play/pause glyph in-place.
        circle(x,y,25,FG if pressed else COLORS[0]);pen=BG
        if active:
            # Centered, filled hourglass: no ring, no Play/Pause beneath it.
            # All coordinates fit the existing button and partial-update region.
            player_hourglass(x,y,pen)
        elif playing and radio:box(x-9,y-9,18,18,pen)
        elif playing:box(x-9,y-12,6,24,pen);box(x+3,y-12,6,24,pen)
        else:polygon(((x-7,y-12),(x-7,y+12),(x+12,y)),pen)
    elif i==1:polygon(((x+7,y-11),(x+7,y+11),(x-8,y)),pen);box(x-13,y-11,4,22,pen)
    elif i==3:polygon(((x-7,y-11),(x-7,y+11),(x+8,y)),pen);box(x+9,y-11,4,22,pen)
    elif i==0:
        # Uniform horn contour and continuous native arcs. Cache geometry.
        for q in speaker_shapes(x,y):
            d.set_pen(pen);vector.draw(q)

    else:
        for dy in (-9,0,9):box(x-12,y+dy-1,24 if dy!=9 else 18,3,pen)
    if active and i!=2:box(x-10,y+22,20,2,COLORS[0])

def player_feedback_now(action):
    if page==0 and view==0 and not asleep and own_music():
        i={'previous':1,'play':2,'pause':2,'next':3}.get(action)
        if i is not None:
            player_button(i,player_playing(state[0] or {}),False,radio=(state[0] or {}).get('audio_source')=='radio')
            presto.partial_update(CONTROL_X[i]-36,CONTROL_Y-26,72,52)

def clear_player(message=None):
    global player_intent,player_ack,player_notice
    player_intent=None;player_ack=None
    if message:player_notice=(message,now())

def check_player(s):
    if player_intent is None:return
    action,target,track,started=player_intent[:4]
    before=player_intent[4] if len(player_intent)>4 else None
    pos=s.get('position')
    if target!=config.get('music_target') or s.get('source')!=target:
        clear_player(tr('Wiedergabeziel geändert','Playback target changed'));return
    if player_ack is not None:
        if action in ('play','pause') and s.get('playing') is (action=='play') and s.get('ha_state') not in ('buffering','unavailable','unknown'):clear_player()
        elif action in ('next','previous') and s.get('track_id') and (s.get('track_id')!=track or (action=='previous' and isinstance(before,(int,float)) and isinstance(pos,(int,float)) and before-pos>2)):clear_player()
        elif age(player_ack)>=20000:clear_player(tr('Befehl nicht bestätigt','Command not confirmed'))

def control_icons(playing,radio=False):
    for i in range(5):player_button(i,playing,radio=radio)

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
    s=display_music(state[0] or {});key=(s.get('cover_reference'),'full_cover')
    return time_patch_key==key and jpeg_show(time_patch_path,16,378)

def media_start_check(s,fresh=True):
    global media_start,media_start_ack,media_start_error
    if media_start is None:return
    target,label,uri,old_track,old_position,old_playing,started=media_start
    if config.get('music_target')!=target:
        media_start_error=(label,tr('Wiedergabeziel geändert','Playback target changed'));media_start=None;media_start_ack=None;request_render();return
    if s.get('speaker_start_station')==uri:
        if s.get('speaker_start')=='pending':
            if fresh:media_start=media_start[:6]+(now(),)
            return
        if s.get('speaker_start')=='failed':
            media_start_error=(label,tr('Lautsprecher nicht erreichbar','Speaker unavailable'));media_start=None;media_start_ack=None;request_render();return
    radio_id=uri.startswith(('radio-browser:','ard-sounds:'))
    if fresh and media_start_ack is not None and own_music(s) and s.get('playing') is True:
        changed=(s.get('audio_source')=='radio' and s.get('radio_station_id')==uri) if radio_id else ((s.get('audio_source')=='radio' and s.get('title')==label) or s.get('track_id')!=old_track or not old_playing or (isinstance(s.get('position'),(int,float)) and isinstance(old_position,(int,float)) and s['position']+2<old_position))
        if changed:media_start=None;media_start_ack=None;media_start_error=None;request_render();return
    if age(started)>=35000:
        media_start_error=(label,tr('Wiedergabe nicht bestätigt','Playback not confirmed'));media_start=None;media_start_ack=None;request_render()


MODE_RECTS=((16,348,218,58),(246,348,218,58))
def mode_button(i,s,register=True,pressed=False):
    action=('shuffle','repeat')[i];rect=MODE_RECTS[i];x,y,w,h=rect
    if not own_music(s) or not s.get('can_'+action):return
    active=s.get('shuffle') is True if i==0 else s.get('repeat') in ('context','track')
    pen=COLORS[0] if pressed or active else FG
    # Large separate controls in the media category screen, not the player.
    box(x,y,w,h,BG);rounded_box(x,y,w,h,PANEL,10)
    label=tr('Zufall','Shuffle') if i==0 else tr('Wiederholen','Repeat')
    value=(tr('An','On') if active else tr('Aus','Off')) if i==0 else {'context':tr('Alle','All'),'track':tr('Titel','Track')}.get(s.get('repeat'),tr('Aus','Off'))
    text(label,x+w//2,y+17,19,FG,'center',w-12,True)
    text(value,x+w//2,y+41,20,pen,'center',w-12,True)
    if register:hit_regions.append(rect)

def radio_live_label(s):
    backend=s.get('radio_backend')
    album=s.get('album')
    if backend=='ard_sounds_native' or album=='ARD Sounds':return 'LIVE · ARD SOUNDS'
    if backend in ('radio_browser','radio_browser_native') or str(s.get('radio_station_id') or '').startswith('radio-browser:') or album=='Radio Browser':
        return 'LIVE · RADIO BROWSER'
    if album=='TuneIn':return 'LIVE · TUNEIN'
    return 'LIVE · RADIO'


RADIO_HEART_RECT=(396,376,64,40)
# Two continuous vector ribbons, deliberately overlapping at the narrow
# centre joins. The outline is a single smooth silhouette, not individual
# stroked segments with circular caps (which looked uneven on the display).
HEART_OUTER=((0,-8),(3,-11),(6,-13),(9,-14),(12,-13),
             (15,-11),(17,-8),(18,-5),(17,-1),(15,3),
             (12,6),(8,10),(4,13),(0,16))
HEART_INNER=((0,-4),(3,-8),(6,-10),(9,-11),(12,-10),
             (14,-8),(15,-5),(14,-2),(12,1),(10,4),
             (7,7),(3,10),(0,12))

def radio_heart():
    x,y=428,396
    # Draw each half as a filled ribbon following both boundaries. This
    # leaves the cover untouched inside, independent of polygon fill rules.
    for sign in (-1,1):
        pts=tuple((x+sign*px,y+py) for px,py in HEART_OUTER+tuple(reversed(HEART_INNER)))
        polygon(pts,COLORS[0])
    # Bridge the shared anti-aliased joins without thickening the contour.
    box(x-1,y-7,2,2,COLORS[0])
    box(x-1,y+13,2,2,COLORS[0])
    hit_regions.append(RADIO_HEART_RECT)


def progress_row(s,register=True):
    if s.get('audio_source')=='radio':
        if register:
            text(radio_live_label(s),25,398,16,FG,'left',342)
            radio_heart()
        return
    # Wide bar without a solid strip across the cover. Partial ticks only
    # repaint the elapsed time and the bar, never the player buttons.
    pos=progress_pos(s);dur=num(s.get('duration'));ratio=max(0,min(1,pos/dur)) if dur else 0
    mode=config.get('display_mode','full_cover')
    full=mode=='full_cover' and cover_key==(s.get('cover_reference'),'full_cover')
    # Keep the contour edges intact in the large artwork layout.
    left,right=(52,428) if mode=='contour_large' else (28,452)
    if mode=='contour_large':box(44,390,128,26,BG)
    elif not register:
        if not full or not restore_time_background():box(16,378,128,38,BG)
    elif full and time_patch_key!=cover_key:box(16,390,128,26,BG)
    box(left,382,right-left,4,TRACK)
    if ratio:box(left,382,int((right-left)*ratio),4,COLORS[0])
    music_time(pos,left,408,'left')
    if register:music_time(dur,right,408,'right')

def music():
    if media_start is not None:
        notice_panel(tr('Lautsprecher wird gestartet ...','Starting speaker ...') if (state[0] or {}).get('speaker_start')=='pending' else tr('Wiedergabe wird gestartet ...','Starting playback ...'),kind='progress',rect=(32,172,416,64))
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
        notice_panel(tr('Musik wird übernommen …','Transferring playback …') if s.get('radio_job_action')=='takeover' else tr('Gruppe wird geändert …','Changing group …'),kind='progress',rect=(32,208,416,64));return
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
    s=display_music(s)
    mode=config.get('display_mode','full_cover');full=mode=='full_cover';cover=mode=='cover';expected=(s.get('cover_reference'),mode)
    dur=num(s.get('duration'));ratio=max(0,min(1,progress_pos(s)/dur)) if dur else 0
    if full and cover_key==expected:
        if not jpeg_show(cover_path,0,0):clear()
        header(False)
    if mode=='contour_large':
        if cover_key==expected:jpeg_show(cover_path,40,76)
        else:box(40,76,400,400,PANEL)
        if s.get('audio_source')!='radio':contour(ratio,(32,70,448,476))
        title_lines(s.get('title'),240,326,28,FG,380);text(s.get('artist'),240,360,22,FG,'center',380)
    elif cover:
        if cover_key==expected:jpeg_show(cover_path,120,82)
        else:box(120,82,240,240,TRACK);text(tr('Cover','Artwork'),240,202,20,MUTED,'center')
        if s.get('audio_source')!='radio':contour(ratio)
        title_lines(s.get('title'),240,347,22,FG);text(s.get('artist'),240,369,17,MUTED,'center',430)
    else:
        title_lines(s.get('title'),240,316 if full else 193,34,FG)
        text(s.get('artist'),240,346 if full else 241,22,FG if full else MUTED,'center',430)
        if not full:text(s.get('album'),240,282,18,MUTED,'center',430)
    progress_row(s)
    control_icons(player_playing(s),s.get('audio_source')=='radio')

def music_tick():
    if (state[0] or {}).get('audio_source')=='radio':return
    s=display_music(state[0] or {});dur=num(s.get('duration'));pos=progress_pos(s);ratio=max(0,min(1,pos/dur)) if dur else 0
    mode=config.get('display_mode','full_cover')
    if mode=='contour_large':
        contour(ratio,(32,70,448,476))
        presto.partial_update(32,70,4,308);presto.partial_update(32,70,416,4);presto.partial_update(444,70,4,308)
    elif mode=='cover':
        contour(ratio)
        presto.partial_update(110,76,4,258);presto.partial_update(110,76,260,4);presto.partial_update(366,76,4,258)
    progress_row(s,False);presto.partial_update(16,378,448,38)


def media_cats():
    return (state[0] or {}).get('media_categories',['playlists'])

def all_media_cats():
    cats=('playlists','podcasts','artists','albums','tracks')
    if 'radio' in media_cats() or 'football' in media_cats():return tuple(c for c in cats+('radio','football') if c in media_cats())
    return cats

def media_name(cat):
    if cat in COMFORT_CATS:return {'speakers':tr('Lautsprecher','Speakers'),'comfort':tr('Hörfunktionen','Listening'),'series':tr('Hörspiel-Serien','Audio series'),'radio_find':tr('Radiosong speichern','Save radio song'),'radio_playlists':tr('Playlist wählen','Choose playlist'),'sleep':tr('Sleep-Timer','Sleep timer'),'bookmarks':tr('Weiterhören','Resume listening')}.get(cat,tr('Auswählen','Choose'))
    return {'playlists':tr('Playlists','Playlists'),'podcasts':'Podcasts','artists':tr('Künstler','Artists'),'albums':tr('Alben','Albums'),'tracks':tr('Lieblingssongs','Liked songs'),'episodes':tr('Folgen','Episodes'),'radio':tr('Radiosender','Radio stations'),'football':tr('Fußball live','Live football')}.get(cat,cat or '')

COMFORT_CATS=('speakers','comfort','series','series_actions','series_detail','radio_find','radio_dest','radio_playlists','sleep','sleep_options','bookmarks')
comfort_scope=None;comfort_track=None;comfort_series=None;comfort_duration=None;comfort_sleep_track=None;comfort_fade=False;comfort_save=False;comfort_query='';comfort_direct=False;media_serial=0

def comfort_supported(s=None):
    s=s or state[0] or {};return bool(s.get('series_supported') or s.get('radio_discovery') or s.get('bookmarks') or s.get('can_sleep_timer'))

def comfort_identity():return (config.get('music_target',''),(state[0] or {}).get('account_scope',''))

def radio_save_available(s=None):
    s=state[0] or {};p=s.get('radio_discovery') or {}
    return s.get('audio_source')=='radio' and bool(s.get('radio_query')) and bool(p.get('playlist') or p.get('favorite'))

def comfort_enter(cat='comfort',direct=False):
    global view,comfort_scope,comfort_query,comfort_track,comfort_series,comfort_direct,action_notice
    if cat=='radio_find' and not radio_save_available():
        action_notice=(0,tr('Noch kein speicherbarer Radiosong','No radio song available yet'),'warning',now());request_render();return
    comfort_direct=direct
    comfort_scope=comfort_identity();comfort_query=(state[0] or {}).get('radio_query','');comfort_track=None;comfort_series=None;view=2;media_open(cat);render()

def comfort_row(name,action,**kw):
    row={'name':name,'action':action}
    row.update(kw)
    return row

def sleep_label(job):
    if job.get('status')=='pausing':return tr('Pause wird bestätigt','Confirming pause')
    if job.get('status')!='running':return 'Sleep-Timer'
    if job.get('mode')=='end':return tr('Bis zum Folgenende','Until episode ends')
    # NTP-synchronised UTC; MicroPython epoch differs between ports.
    stamp=time.time()+(946684800 if time.gmtime(0)[0]==2000 else 0)
    sec=max(0,int(job.get('deadline',0)-stamp))
    return 'Sleep-Timer · %d:%02d'%(sec//60,sec%60)

def comfort_local(cat):
    s=state[0] or {};p=s.get('radio_discovery') or {};job=s.get('sleep_timer') or {}
    if cat=='speakers':
        if s.get('group_job')=='pending':return [comfort_row(tr('Lautstärke wird geprüft …','Checking volume …') if s.get('group_action') in ('group_volume','group_level') else tr('Gruppenwechsel läuft …','Changing group …'),'group_wait')]
        rows=[comfort_row(tr('Lautstärke nicht bestätigt','Volume not confirmed') if s.get('group_action') in ('group_volume','group_level') else tr('Gruppe nicht bestätigt','Group not confirmed'),'group_wait')] if s.get('group_job')=='failed' else []
        for item in s.get('group_speakers') or []:
            action=item.get('action')
            name=item.get('name','')
            prefix=('✓ ' if item.get('member') else '+ ' if action=='join' else '– ')
            label=prefix+name+((' · %s%%'%item['volume']) if 'volume' in item else '')
            row=comfort_row(label,'group_'+action if action else 'group_wait',id=item.get('target'),group_source=s.get('group_source'))
            if item.get('reason'):row['subtitle']=tr('Status wird geprüft','Checking status') if item['reason']=='checking' else tr('Derzeit nicht verfügbar','Currently unavailable')
            rows.append(row)
        return rows
    if cat=='comfort':
        rows=[]
        if radio_save_available(s):rows.append(comfort_row(tr('Radiosong speichern','Save radio song'),'radio_find'))
        if s.get('series_supported'):rows.append(comfort_row(tr('Hörspiel-Serien','Audio series'),'series'))
        if s.get('can_bookmark'):rows.append(comfort_row(tr('Lesezeichen setzen','Save bookmark'),'bookmark_save'))
        if s.get('bookmarks'):rows.append(comfort_row(tr('Weiterhören','Resume listening'),'bookmarks'))
        if job.get('status') in ('running','pausing') or s.get('can_sleep_timer'):rows.append(comfort_row(sleep_label(job),'sleep'))
        return rows
    if cat=='series':return [dict(x,subtitle=(x.get('current_episode') or {}).get('name','')) for x in s.get('series',[]) if isinstance(x,dict)]
    if cat=='series_actions':
        rows=[]
        if comfort_series and comfort_series.get('current'):
            rows=[comfort_row(tr('Weiterhören','Resume'),'series_play'),comfort_row(tr('Aktuelle Folge neu starten','Restart current episode'),'series_restart')]
        return rows+[comfort_row(tr('Folge festlegen','Set episode'),'series_detail')]
    if cat=='radio_dest':
        rows=[];default=s.get('radio_playlist') or {}
        if p.get('playlist'):
            if default.get('id'):rows.append(comfort_row(tr('Zu ','Add to ')+default.get('name','Playlist'),'radio_default',id=default['id']))
            rows.append(comfort_row(tr('Playlist wählen','Choose playlist'),'radio_playlists'))
        if p.get('favorite'):rows.append(comfort_row(tr('Lieblingssongs','Liked songs'),'radio_favorite'))
        return rows
    if cat=='sleep':
        if job.get('status')=='running':return [comfort_row(sleep_label(job),'sleep_info'),comfort_row(tr('15 min ab jetzt','15 min from now') if job.get('mode')=='end' else '+15 min','sleep_extend',id=job.get('id')),comfort_row(tr('Timer beenden','Cancel timer'),'sleep_cancel',id=job.get('id'))]
        if job.get('status')=='pausing':return [comfort_row(sleep_label(job),'sleep_info')]
        rows=[comfort_row(str(n)+' min','sleep_choose',id=n) for n in (15,30,45,60)]
        if s.get('can_sleep_end'):rows.append(comfort_row(tr('Bis zum Ende','Until end'),'sleep_choose',id='end'))
        return rows
    if cat=='sleep_options':
        rows=[]
        if s.get('can_volume'):rows.append(comfort_row(tr('Sanft ausblenden','Fade volume')+('  ✓' if comfort_fade else '  –'),'sleep_fade'))
        if s.get('can_sleep_save'):rows.append(comfort_row(tr('Position speichern','Save position')+('  ✓' if comfort_save else '  –'),'sleep_save'))
        return rows+[comfort_row(tr('Timer starten','Start timer'),'sleep_start')]
    if cat=='bookmarks':return [dict(x,name=x.get('album',''),subtitle=x.get('chapter','')) for x in s.get('bookmarks',[]) if isinstance(x,dict)]
    return None

def comfort_command(action,**payload):
    global view,status
    if comfort_scope!=comfort_identity() or not all(comfort_scope or ()):status=tr('Raum oder Konto geändert','Room or account changed');return False
    s=state[0] or {};payload.update(action=action,source=comfort_scope[0],expected_source=comfort_scope[0],expected_account_scope=comfort_scope[1],scoped=True,audio_source=s.get('audio_source'),radio_station_id=s.get('radio_station_id') or s.get('track_id'))
    if queue('music/command',payload):view=0;return True
    return False

def comfort_click(item):
    global comfort_track,comfort_series,comfort_duration,comfort_sleep_track,comfort_fade,comfort_save,status
    if comfort_scope!=comfort_identity():
        status=tr('Raum oder Konto geändert','Room or account changed')
        if comfort_direct:media_back()
        else:media_open(None)
        return
    cat=media_category;act=item.get('action');s=state[0] or {}
    if cat=='speakers':
        if act in ('group_join','group_leave') and item.get('group_source')==s.get('group_source') and s.get('group_job')!='pending':
            comfort_command(act,group_target=item.get('id'),group_source=item.get('group_source'))
        return
    if cat=='comfort':
        if act=='bookmark_save':comfort_command('bookmark_save',value=s.get('track_id'))
        else:media_open(act)
    elif cat=='series':comfort_series=item;media_open('series_actions')
    elif cat=='series_actions':
        if act=='series_detail':media_open('series_detail')
        else:comfort_command('series_play',series_id=comfort_series['id'],album_uri=comfort_series['current'],restart=act=='series_restart')
    elif cat=='series_detail':comfort_command('series_select',series_id=comfort_series['id'],album_uri=item['album_uri'])
    elif cat=='radio_find':comfort_track=item;media_open('radio_dest')
    elif cat in ('radio_dest','radio_playlists'):
        if act=='radio_playlists':media_open('radio_playlists');return
        if not comfort_track:return
        comfort_command('radio_add_favorite' if act=='radio_favorite' else 'radio_add_playlist',category='tracks',value=comfort_track['id'],search_ref=comfort_track['search_ref'],playlist=item.get('id',''))
    elif cat=='bookmarks':comfort_command('bookmark_resume',value=item.get('album_uri'))
    elif cat=='sleep':
        if act=='sleep_info':return
        if act=='sleep_extend':comfort_command('sleep_extend',value=item.get('id'))
        elif act=='sleep_cancel':comfort_command('sleep_cancel',value=item.get('id'))
        else:comfort_duration=item['id'];comfort_sleep_track=s.get('track_id');comfort_fade=False;comfort_save=False;media_open('sleep_options')
    elif cat=='sleep_options':
        if act=='sleep_fade':comfort_fade=not comfort_fade;media_open(cat)
        elif act=='sleep_save':comfort_save=not comfort_save;media_open(cat)
        else:comfort_command('sleep_start',value=comfort_duration,expected_track=comfort_sleep_track,fade=comfort_fade,save=comfort_save)


def media_key():return (media_category,media_show)

def media_max():return max(0,len(media_items)*MEDIA_ROW-(MEDIA_BOTTOM-MEDIA_TOP))

def media_open(cat,show=None,name='',offset=0):
    global media_category,media_show,media_show_name,media_offset,media_items,media_pending,media_error,media_serial
    media_serial+=1
    media_category=cat;media_show=show;media_show_name=name;media_offset=offset;media_error=''
    if cat in COMFORT_CATS:
        local=comfort_local(cat);media_items=local if local is not None else [];media_pending=local is None;return
    hit=media_cache.get(media_key())
    media_items=hit[1] if hit else [];media_offset=min(media_offset,media_max())
    media_pending=cat is not None and (hit is None or age(hit[0])>=(10000 if cat=='football' or len(hit)>2 or not hit[1] else MEDIA_TTL))

CATEGORY_ROW=52
def category_step():return 38 if len(all_media_cats())>6 else 43 if len(all_media_cats())>5 else CATEGORY_ROW
def category_row(i):
    step=category_step();return (16,MEDIA_TOP+i*step,432,step-2)

def media_list(partial=False):
    global media_items
    if media_category in ('sleep','comfort','speakers'):
        media_items=comfort_local(media_category) or []
    box(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP,BG)
    hit_regions[:]=[r for r in hit_regions if r[1]<MEDIA_TOP or r[1]>=MEDIA_BOTTOM]
    if media_category is None:
        for i,cat in enumerate(all_media_cats()):
            x,y,w,h=category_row(i);enabled=cat in media_cats();pen=FG if enabled else MUTED
            if enabled:hit_regions.append((x,y,w,h))
            text(media_name(cat),32,y+h//2,27,pen,'left',380,True)
            outline(((420,y+h//2-8),(428,y+h//2),(420,y+h//2+8)),COLORS[0] if enabled else TRACK,2)
            box(24,y+h,416,1,TRACK)
        mode_button(0,state[0] or {});mode_button(1,state[0] or {})
    elif not media_items:
        msg=media_error or (tr('Wird geladen ...','Loading ...') if media_pending else tr('Keine Einträge','No items'))
        text(msg,240,240,24,FG,'center',420)
        if not media_pending:btn(tr('Erneut versuchen','Retry'),105,305,270,58)
    else:
        first=media_offset//MEDIA_ROW
        # Fast antialiasing while the finger moves; full-quality on release.
        if partial:vector.set_antialiasing(ANTIALIAS_FAST)
        try:
            for i in range(first,min(len(media_items),first+(MEDIA_BOTTOM-MEDIA_TOP)//MEDIA_ROW+2)):
                y=MEDIA_TOP+i*MEDIA_ROW-media_offset;top=max(MEDIA_TOP,y);bottom=min(MEDIA_BOTTOM,y+MEDIA_ROW)
                if bottom<=top:continue
                if MEDIA_TOP+22<=y+MEDIA_ROW//2<=MEDIA_BOTTOM-26:
                    item=media_items[i]
                    if media_category=='football':
                        text(item.get('title') or item.get('name'),24,y+17,21,FG if item.get('available') else MUTED,'left',414,True)
                        text(item.get('date',''),24,y+38,15,MUTED,'left',414,True)
                    else:text(item.get('name') or item.get('title'),24,y+MEDIA_ROW//2,23,FG,'left',414,True)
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
    if media_category is None and comfort_supported():
        btn(tr('Zurück','Back'),16,420,210,48);btn(tr('Hörfunktionen','Listening'),240,420,224,48,COLORS[0])
    else:btn(tr('Zurück','Back'),115,420,250,48)

def media_back():
    global view,media_pending,comfort_direct
    if comfort_direct and media_category in COMFORT_CATS:
        comfort_direct=False;media_open(None);view=0;media_pending=False;return
    if media_category in COMFORT_CATS:
        previous={'series_actions':'series','series_detail':'series_actions','radio_dest':'radio_find','radio_playlists':'radio_dest','sleep_options':'sleep'}
        media_open(previous.get(media_category,'comfort') if media_category!='comfort' else None);return
    if media_show:media_open('podcasts',offset=media_return_offset)
    elif media_category is not None:media_open(None)
    else:view=0;media_pending=False



def room_identity(dev):return ((state[1] or {}).get('_room_id'),dev.get('id'))

def room_value(dev):
    if room_adjust is not None and room_adjust[0]==room_identity(dev):return room_adjust[2]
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
            v=pct(100*(value-lo)/max(.01,hi-lo));display=(('%.1f'%value) if EN else ('%.1f'%value).replace('.',','))+'°' if kind=='climate' else ('%g'%round(value,1))+dev.get('unit','%')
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
    unit=(timer_seconds//3600,timer_seconds//60%60,timer_seconds%60)[timer_unit];scale=(12,59,59)[timer_unit]
    return (s.get('presets',[])[preset-1]['name'] if preset and preset<=len(s.get('presets',[])) else ''),pct(unit*100/scale),timefmt(timer_seconds),'',False

def room_is_toggle(dev):
    return dev.get('mode') in ('toggle','switch') and bool(dev.get('toggle'))


def room_has_switch(kind,dev):
    return room_is_toggle(dev) or (kind=='light' and dev.get('mode')=='value' and bool(dev.get('toggle')))


def room_grid():
    if page!=1 or room_detail:return False
    ds=room_devices()
    return len(ds)>1 or (len(ds)==1 and room_has_switch(*ds[0]))


def room_status_line():
    r=(state[1] or {}).get('room_status') or {};temp=r.get('temperature');hum=r.get('humidity')
    if not room_grid():return
    hints=(state[1] or {}).get('diagnostics') or []
    if hints:
        room_center_text('! '+(hints[0].get('en' if EN else 'de') or ''),240,102,19,FG,430);return
    readings=[]
    if isinstance(temp,(int,float)):
        value='%.1f'%temp
        if not EN:value=value.replace('.',',')
        readings.append(('climate',value+' '+r.get('temperature_unit','°C')))
    if isinstance(hum,(int,float)):readings.append(('humidifier','%g %%'%hum))
    for i,(kind,value) in enumerate(readings):
        cx=240 if len(readings)==1 else 126+i*228
        item=room_fit_ink(value,26,174);l,t,r,b=item[2];width=r-l
        # Centre the complete icon + value group in its half of the status row.
        left=cx-(26+12+width)/2
        room_device_icon(kind,round(left+13),102,COLORS[1],26)
        room_draw_ink(item,left+38+width/2,102,FG)
    if len(readings)==2:box(239,88,2,28,TRACK)


def room_card_rect(i,count):
    if count==1:return (16,212,448,162)
    if count==2:return (16,132+i*170,448,162)
    if count==3 and i==2:return (16,302,448,162)
    if count<=4:return (16+(i%2)*228,132+(i//2)*170,220,162)
    # Four stable grid positions on all pages, with a slim pager below.
    return (16+(i%2)*228,132+(i//2)*158,220,150)


def room_page_start(count):return max(0,min(max(0,(count-1)//4*4),room_offset))


def room_page_swipe(sx,sy,x,y):
    global room_offset
    if room_picker or confirmation or not room_grid() or sy<132 or len(room_devices())<=4:return False
    dx=x-sx;dy=y-sy
    if abs(dx)<55 or abs(dx)<=abs(dy)*1.25:return False
    count=len(room_devices());start=room_page_start(count)
    room_offset=max(0,min((count-1)//4*4,start+(4 if dx<0 else -4)))
    if start!=room_offset:render()
    return True # consume horizontal swipes even at the first/last page


# Original CURNT Room outline icon family. All shapes use a 32-unit grid,
# round curves and matched stroke weight. Each contour is rasterised once by
# PicoVector at the actual target size, not drawn as stacked pixel rows.
def room_curve(start,segments):
    points=[start];a=start
    for seg in segments:
        if len(seg)==2:points.append(seg);a=seg;continue
        x1,y1,x2,y2,x3,y3=seg
        for i in range(1,13):
            t=i/12;u=1-t
            points.append((u*u*u*a[0]+3*u*u*t*x1+3*u*t*t*x2+t*t*t*x3,u*u*u*a[1]+3*u*u*t*y1+3*u*t*t*y2+t*t*t*y3))
        a=(x3,y3)
    return tuple(points)


def room_icon_circle(x,y,r):
    return tuple((x+r*math.cos(i*math.pi/24),y+r*math.sin(i*math.pi/24)) for i in range(48))


def room_icon_rect(x,y,w,h,r=1.2):
    pts=[]
    for cx,cy,start in ((x+w-r,y+r,-90),(x+w-r,y+h-r,0),(x+r,y+h-r,90),(x+r,y+r,180)):
        for i in range(9):
            a=(start+i*90/8)*math.pi/180;pts.append((cx+r*math.cos(a),cy+r*math.sin(a)))
    return tuple(pts)


def room_icon_paths(kind):
    c=room_curve;circle_path=room_icon_circle;rect=room_icon_rect
    if kind=='climate':
        outer=c((10.5,17),[(10.5,7),(10.5,0.5,21.5,0.5,21.5,7),(21.5,17),(29,25,23,31,16,31),(9,31,3,25,10.5,17)])
        inner=c((13,18.3),[(13,7),(13,3.8,19,3.8,19,7),(19,18.3),(24,24,21,28.5,16,28.5),(11,28.5,8,24,13,18.3)])
        stem=c((14.8,13),[(17.2,13),(17.2,20.2),(21.8,21.7,20.5,26.8,16,26.8),(11.5,26.8,10.2,21.7,14.8,20.2),(14.8,13)])
        return (outer,inner,stem)
    if kind=='light':
        outer=c((10.4,23.4),[(10.4,21.3),(10.2,18,6,16.3,6,10.7),(6,4.4,10.3,1.5,16,1.5),(21.7,1.5,26,4.4,26,10.7),(26,16.3,21.8,18,21.6,21.3),(21.6,23.4),(10.4,23.4)])
        inner=c((12.9,20.9),[(12.9,17.4,8.6,16,8.6,10.7),(8.6,6,11.8,4,16,4),(20.2,4,23.4,6,23.4,10.7),(23.4,16,19.1,17.4,19.1,20.9),(12.9,20.9)])
        return (outer,inner,rect(11,25.5,10,2.4),rect(13,29,6,2.2,1.1))
    if kind=='humidifier':
        outer=c((16,1),[(20,7.8,26.5,15.2,26.5,21),(26.5,28,22,31,16,31),(10,31,5.5,28,5.5,21),(5.5,15.2,12,7.8,16,1)])
        inner=c((16,5.3),[(19.5,11.3,24,16.3,24,21),(24,26.1,21,28.5,16,28.5),(11,28.5,8,26.1,8,21),(8,16.3,12.5,11.3,16,5.3)])
        return (outer,inner)
    if kind=='cover':
        return (rect(2,2,28,28,4),rect(4.5,4.5,23,23,1.5),rect(6,8,20,2.4),rect(6,14.8,20,2.4),rect(6,21.6,20,2.4))
    if kind=='fan':
        blade=c((16,12.5),[(11,9,11,5,14,4),(20,2.5,23,6,20,10),(18.5,11,17,11.5,16,12.5)])
        blades=[]
        for i in range(3):
            a=i*2*math.pi/3;co=math.cos(a);si=math.sin(a)
            blades.append(tuple((16+(x-16)*co-(y-16)*si,16+(x-16)*si+(y-16)*co) for x,y in blade))
        return (circle_path(16,16,15),circle_path(16,16,12.6))+tuple(blades)+(circle_path(16,16,2.4),)
    if kind=='scene':
        return (((16,1),(19.8,11.8),(31,16),(19.8,20.2),(16,31),(12.2,20.2),(1,16),(12.2,11.8)),((16,8),(17.8,14),(24,16),(17.8,18),(16,24),(14.2,18),(8,16),(14.2,14)))
    # Power icon: open circular ring with an independent vertical stem.
    angles=[(-48+i*276/48)*math.pi/180 for i in range(49)]
    ring=tuple((16+13.8*math.cos(a),17+13.8*math.sin(a)) for a in angles)+tuple((16+11.2*math.cos(a),17+11.2*math.sin(a)) for a in reversed(angles))
    return (ring,rect(14.7,1,2.6,14,1.3))

room_icon_shapes={};room_icon_source={};room_icon_transform=None;room_icon_identity=None

def room_device_icon(kind,x,y,pen,size=38):
    global room_icon_transform,room_icon_identity
    if kind not in ('climate','light','humidifier','cover','fan','scene'):kind='switch'
    key=(kind,x,y,size);q=room_icon_shapes.get(key)
    if q is None:
        paths=room_icon_source.get(kind)
        if paths is None:paths=room_icon_paths(kind);room_icon_source[kind]=paths
        q=Polygon();scale=size/32
        for path in paths:q.path(*[(round((x+(px-16)*scale)*8),round((y+(py-16)*scale)*8)) for px,py in path])
        if len(room_icon_shapes)>=16:room_icon_shapes.clear()
        room_icon_shapes[key]=q
    if room_icon_transform is None:
        room_icon_transform=Transform();room_icon_transform.scale(1/8,1/8);room_icon_identity=Transform()
    d.set_pen(pen);vector.set_transform(room_icon_transform)
    try:vector.draw(q)
    finally:vector.set_transform(room_icon_identity)


def device_status(kind,dev):
    if not dev.get('available'):
        hint=dev.get('diagnostic') or {}
        return hint.get('en' if EN else 'de') or tr('Nicht verfügbar','Unavailable')
    if dev.get('mode')=='value' and isinstance(room_value(dev),(int,float)):
        if kind=='light' and dev.get('state')=='off':return tr('Aus','Off')
        value='%g'%round(room_value(dev),1)
        if not EN:value=value.replace('.',',')
        unit=dev.get('unit','%')
        return value+' '+unit if unit else value
    if dev.get('mode')=='activate':return tr('Szene','Scene')
    return {'on':tr('Ein','On'),'off':tr('Aus','Off')}.get(dev.get('state'),str(dev.get('state') or '--'))


def room_card_title(name,cx,cy,width,pen,size=23):
    name=str(name or '')
    def fits(s):
        l,_,r,_=room_ink_bounds(s,size);return r-l<=width
    if fits(name):room_center_text(name,cx,cy,size,pen,width);return
    cuts=[i for i,c in enumerate(name) if c==' ' and fits(name[:i]) and fits(name[i+1:])]
    if cuts:
        i=min(cuts,key=lambda i:abs(i-len(name)/2));a=room_fit_ink(name[:i],size,width);b=room_fit_ink(name[i+1:],size,width)
        ah=a[2][3]-a[2][1];bh=b[2][3]-b[2][1];gap=5;top=cy-(ah+gap+bh)/2
        room_draw_ink(a,cx,top+ah/2,pen);room_draw_ink(b,cx,top+ah+gap+bh/2,pen)
    else:room_center_text(name,cx,cy,size,pen,width)


def room_tile_switch(cx,cy,on,label=None):
    global room_icon_transform,room_icon_identity
    # Label and knob share one compact, symmetric switch; no separate screen.
    w=100;h=32
    # Continuous capsule contour: avoid maximal-radius rectangle artefacts.
    pts=[];r=h/2
    for dx,start in ((w/2-r,-90),(-w/2+r,90)):
        for i in range(25):
            a=(start+i*180/24)*math.pi/180
            pts.append((cx+dx+r*math.cos(a),cy+r*math.sin(a)))
    q=Polygon();q.path(*[(round(x*8),round(y*8)) for x,y in pts])
    if room_icon_transform is None:
        room_icon_transform=Transform();room_icon_transform.scale(1/8,1/8);room_icon_identity=Transform()
    d.set_pen(COLORS[1] if on else TRACK);vector.set_transform(room_icon_transform)
    try:vector.draw(q)
    finally:vector.set_transform(room_icon_identity)
    circle(cx+33 if on else cx-33,cy,12,FG)
    room_center_text(label if label is not None else (tr('Ein','On') if on else tr('Aus','Off')),cx-13 if on else cx+13,cy,19,FG,49)


room_card_targets={}

def room_card_binding(dev):
    return (room_identity(dev),dev.get('mode'),dev.get('state'),dev.get('value'))

def room_cards():
    room_card_targets.clear()
    room_status_line();ds=room_devices();count=len(ds)
    if not ds:room_center_text(tr('Keine Geräte','No devices'),240,240,30,FG,420);return
    start=room_page_start(count)
    for i,(kind,dev) in enumerate(ds[start:start+4]):
        x,y,w,h=room_card_rect(i,count);available=bool(dev.get('available'));cx=x+w//2
        direct=room_is_toggle(dev);enabled=available and (not direct or dev.get('state') in ('on','off'))
        rounded_box(x,y,w,h,FRAME_FILL[1],12)
        if enabled:
            rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=FRAME_FILL[1]
            room_card_targets[rect]=room_card_binding(dev)
        pen=FG if enabled else MUTED
        room_device_icon(kind,cx,y+27,COLORS[1] if enabled else MUTED,36)
        room_card_title(tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name',''),cx,y+round(h*.49),w-24,pen,24 if w>300 else 22)
        if room_has_switch(kind,dev) and enabled and dev.get('state') in ('on','off'):
            room_tile_switch(cx,y+h-30,dev.get('state')=='on',device_status(kind,dev) if not direct else None)
        else:room_center_text(device_status(kind,dev),cx,y+h-30,32 if enabled else 22,pen,w-24)
    if count>4:
        pages=(count+3)//4;current=start//4
        if pages<=16:
            for i in range(pages):circle(round(240+(i-(pages-1)/2)*15),459,4 if i==current else 3,COLORS[1] if i==current else MUTED)
        else:room_center_text('%d / %d'%(current+1,pages),240,459,19,MUTED,150)

# Visible glyph bounds, generated from the exact bundled Sora.af contours
# (not its bounding-box header). Records: Unicode BE16, advance, ink x0/y0/x1/y1
# signed bytes. PicoVector draws in 1/128 em with 95% letters, 200% spaces.
# Room-only: do not alter the accepted Music renderer or shared font settings.
ROOM_INK=(
    b'\x00\x00<\x00\x00\x00\x00\x00\r<\x00\x00\x00\x00\x00 \x16\x00\x00\x00\x00\x00!\x1e\x08\xb7\x16\x00\x00"-\x08\xb7%\xd4\x00#F\x03\xb7B\x00\x00$A\x04\xae<\x0c\x00%V\x03\xb6S\x01\x00&F\x02\xb7C\x01\x00\'\x1a\x08\xb7\x12\xd4'
    b'\x00(&\x06\xb3$\x12\x00)&\x01\xb3\x1f\x12\x00*9\x04\xb24\xe4\x00+;\x06\xc65\xf6\x00,\x1b\x02\xf2\x15\x10\x00-3\x05\xdf,\xea\x00.\x1b\x06\xf2\x14\x00\x00/%\x02\xb2"\x06\x000K\x06\xb5D\x01\x001*\x03\xb7\x1f\x00'
    b'\x002>\x06\xb59\x00\x003>\x04\xb78\x01\x004A\x04\xb6>\x00\x005?\x05\xb7:\x01\x006C\x06\xb7>\x02\x007;\x04\xb77\x00\x008A\x04\xb6<\x01\x009C\x04\xb5<\x00\x00:\x1b\x06\xcf\x14\x00\x00;\x1b\x02\xcf\x15\x10'
    b'\x00<;\x07\xc93\xf6\x00=;\x06\xd15\xee\x00>;\x07\xc93\xf6\x00?8\x03\xb53\x00\x00@p\x06\xb5j\x18\x00AM\x02\xb7J\x00\x00BD\t\xb7>\x00\x00CP\x05\xb5L\x01\x00DO\t\xb7J\x00\x00E<\t\xb75\x00'
    b'\x00F8\t\xb73\x00\x00GS\x05\xb5P\x01\x00HP\t\xb7F\x00\x00I \n\xb7\x16\x00\x00J@\x03\xb77\x01\x00KF\t\xb7G\x00\x00L7\t\xb74\x00\x00M^\t\xb7S\x00\x00NV\t\xb7L\x00\x00OW\x05\xb5Q\x01'
    b'\x00PA\t\xb7=\x00\x00QW\x05\xb5Q\x15\x00RG\t\xb7D\x00\x00SD\x04\xb5?\x01\x00T<\x02\xb79\x00\x00UO\x08\xb7F\x01\x00VH\x02\xb7E\x00\x00Wi\x02\xb7f\x00\x00XG\x01\xb7E\x00\x00YA\x01\xb7?\x00'
    b'\x00ZA\x05\xb7<\x00\x00[&\n\xb3!\x12\x00\\%\x01\xb2#\x06\x00]&\x04\xb3\x1b\x12\x00^;\x06\xb84\xe1\x00_:\x00\x05:\x0e\x00`\x1e\x00\xaf\x15\xc3\x00a:\x04\xca2\x01\x00bE\x08\xb7@\x01\x00c=\x04\xc99\x01'
    b'\x00dE\x04\xb7<\x01\x00e>\x04\xc99\x01\x00f&\x02\xb7%\x00\x00gD\x04\xc9;\x15\x00h@\x08\xb78\x00\x00i \x03\xb5\x16\x00\x00j \x00\xb5\x18\x14\x00k<\x08\xb7;\x00\x00l\x1e\x02\xb7\x15\x00\x00ma\x08\xc9Y\x00'
    b"\x00n@\x08\xc98\x00\x00oD\x04\xc9?\x01\x00pE\x08\xc9@\x14\x00qE\x04\xc9<\x14\x00r)\x08\xca'\x00\x00s6\x03\xc92\x01\x00t+\x01\xbb&\x00\x00u?\x07\xcb6\x01\x00v9\x02\xcb6\x00\x00wW\x02\xcbS\x00"
    b'\x00x9\x02\xcb7\x00\x00y8\x01\xcb5\x15\x00z1\x04\xcb-\x00\x00{&\x05\xb3!\x12\x00|&\r\xb7\x17\x14\x00}&\x04\xb3 \x12\x00~3\x02\xd71\xe9\x00\xa0\x16\x00\x00\x00\x00\x00\xa1\x1e\x08\xcb\x16\x13\x00\xa2=\x04\xb89\x00'
    b'\x00\xa3?\x04\xb7;\x00\x00\xa4C\x03\xbf?\xf8\x00\xa5@\x01\xb7=\x00\x00\xa6&\r\xb7\x17\x14\x00\xa7;\x05\xb15\x08\x00\xa8\x1e\x00\xb3"\xc0\x00\xa9H\x04\xb6C\xf5\x00\xaa*\x03\xb7$\xde\x00\xab:\x03\xd05\xfd\x00\xac>\x06\xdc7\xf8'
    b'\x00\xad+\x05\xdf%\xea\x00\xaeD\x05\xb6>\xee\x00\xaf\x1e\x00\xb6\x1d\xbe\x00\xb0\'\x02\xb7$\xd8\x00\xb1=\x07\xc05\xfb\x00\xb2&\x03\xad"\xd6\x00\xb3&\x02\xae"\xd7\x00\xb4\x1e\x00\xaf\x15\xc3\x00\xb5C\x07\xcb?\x14\x00\xb6@\x01\xb75\x00'
    b'\x00\xb7\x1b\x06\xde\x14\xec\x00\xb8\x1e\x04\xff\x19\x19\x00\xb9\x1a\x02\xae\x14\xd6\x00\xba.\x03\xb7*\xdf\x00\xbb:\x04\xd06\xfd\x00\xbcS\x02\xbcQ\x02\x00\xbdV\x02\xbcR\x02\x00\xbe]\x02\xbc[\x02\x00\xbf8\x04\xcb3\x15\x00\xc0M\x02\xa1J\x00'
    b'\x00\xc1M\x02\xa1J\x00\x00\xc2M\x02\xa1J\x00\x00\xc3M\x02\xa3J\x00\x00\xc4M\x02\xa2J\x00\x00\xc5M\x02\x9eJ\x00\x00\xc6b\x00\xb7[\x00\x00\xc7P\x05\xb5L\x19\x00\xc8<\t\xa15\x00\x00\xc9<\t\xa15\x00\x00\xca<\t\xa15\x00'
    b'\x00\xcb<\t\xa25\x00\x00\xcc \xfd\xa1\x16\x00\x00\xcd \t\xa1#\x00\x00\xce \xfd\xa1$\x00\x00\xcf \xfe\xa2"\x00\x00\xd0O\x01\xb7J\x00\x00\xd1V\t\xa3L\x00\x00\xd2W\x05\xa1Q\x01\x00\xd3W\x05\xa1Q\x01\x00\xd4W\x05\xa1Q\x01'
    b'\x00\xd5W\x05\xa3Q\x01\x00\xd6W\x05\xa2Q\x01\x00\xd7;\x06\xc65\xf5\x00\xd8W\x05\xb3Q\x05\x00\xd9O\x08\xa1F\x01\x00\xdaO\x08\xa1F\x01\x00\xdbO\x08\xa1F\x01\x00\xdcO\x08\xa2F\x01\x00\xddA\x01\xa1?\x00\x00\xde?\t\xb7<\x00'
    b'\x00\xdf@\x03\xb6<\x01\x00\xe0:\x04\xaf2\x01\x00\xe1:\x04\xaf2\x01\x00\xe2:\x04\xaf2\x01\x00\xe3:\x04\xb32\x01\x00\xe4:\x04\xb32\x01\x00\xe5:\x04\xad2\x01\x00\xe6`\x04\xc9[\x01\x00\xe7=\x04\xc99\x19\x00\xe8>\x04\xaf9\x01'
    b'\x00\xe9>\x04\xaf9\x01\x00\xea>\x04\xaf9\x01\x00\xeb>\x04\xb39\x01\x00\xec \xff\xaf\x16\x00\x00\xed \x03\xaf\x1d\x00\x00\xee \xfd\xaf\x1f\x00\x00\xef \xfd\xb3\x1f\x00\x00\xf0B\x04\xb3<\x01\x00\xf1@\x08\xb38\x00\x00\xf2D\x04\xaf?\x01'
    b'\x00\xf3D\x04\xaf?\x01\x00\xf4D\x04\xaf?\x01\x00\xf5D\x04\xb3?\x01\x00\xf6D\x04\xb3?\x01\x00\xf7;\x06\xc35\xf9\x00\xf8D\x04\xc5?\x05\x00\xf9?\x07\xaf6\x01\x00\xfa?\x07\xaf6\x01\x00\xfb?\x07\xaf6\x01\x00\xfc?\x07\xb36\x01'
    b'\x00\xfd8\x01\xaf5\x15\x00\xfeE\x08\xb7@\x14\x01\x00M\x02\xa6J\x00\x01\x01:\x04\xb62\x01\x01\x02M\x02\xa1J\x00\x01\x03:\x04\xaf2\x01\x01\x04M\x02\xb7J\x19\x01\x05:\x04\xca3\x18\x01\x06P\x05\xa1L\x01\x01\x07=\x04\xaf9\x01'
    b'\x01\x08P\x05\xa1L\x01\x01\t=\x04\xaf9\x01\x01\nP\x05\xa2L\x01\x01\x0b=\x04\xb39\x01\x01\x0cP\x05\xa1L\x01\x01\r=\x04\xaf9\x01\x01\x0eO\t\xa1J\x00\x01\x0fE\x04\xafM\x01\x01\x10O\x01\xb7J\x00\x01\x11E\x04\xb7C\x01'
    b'\x01\x12<\t\xa65\x00\x01\x13>\x04\xb69\x01\x01\x14<\t\xa15\x00\x01\x15>\x04\xaf9\x01\x01\x16<\t\xa25\x00\x01\x17>\x04\xb39\x01\x01\x18<\t\xb77\x19\x01\x19>\x04\xc99\x14\x01\x1a<\t\xa15\x00\x01\x1b>\x04\xaf9\x01'
    b'\x01\x1cS\x05\xa1P\x01\x01\x1dD\x04\xaf;\x15\x01\x1eS\x05\xa1P\x01\x01\x1fD\x04\xaf;\x15\x01 S\x05\xa2P\x01\x01!D\x04\xb3;\x15\x01"S\x05\xb5P\x1d\x01#D\x04\xad;\x15\x01&P\x03\xb7L\x00\x01\'@\x02\xb78\x00'
    b'\x01( \xfe\xa3#\x00\x01) \xfe\xb3\x1e\x00\x01* \xff\xa6!\x00\x01+ \x00\xb6\x1d\x00\x01, \xff\xa1!\x00\x01- \xfe\xaf\x1e\x00\x01. \x03\xb7\x17\x19\x01/ \x03\xb5\x17\x18\x010 \x08\xa2\x17\x00\x011 \x03\xcb\x16\x00'
    b'\x014@\x03\xa17\x01\x015 \xfd\xaf \x14\x016F\t\xb7G\x1d\x017<\x08\xb7;\x1c\x0197\t\xa14\x00\x01:\x1e\x02\xa1\x1f\x00\x01;7\t\xb74\x1d\x01<\x1e\x02\xb7\x16\x1c\x01=7\t\xae4\x00\x01>\x1e\x02\xaf%\x00'
    b'\x01A7\x02\xb74\x00\x01B\x1e\x01\xb7\x1c\x00\x01CV\t\xa1L\x00\x01D@\x08\xaf8\x00\x01EV\t\xb7L\x1d\x01F@\x08\xc98\x1c\x01GV\t\xa1L\x00\x01H@\x08\xaf8\x00\x01JV\t\xb7L\x16\x01K@\x08\xc98\x14'
    b"\x01LW\x05\xa6Q\x01\x01MD\x04\xb6?\x01\x01NW\x05\xa1Q\x01\x01OD\x04\xaf?\x01\x01PW\x05\xa1Q\x01\x01QD\x04\xaf?\x01\x01Ri\x05\xb5c\x02\x01Sl\x04\xc9g\x01\x01TG\t\xa1D\x00\x01U)\x08\xaf'\x00"
    b"\x01VG\t\xb7D\x1d\x01W)\x08\xca'\x1c\x01XG\t\xa1D\x00\x01Y)\x05\xaf'\x00\x01ZD\x04\xa1?\x01\x01[6\x03\xaf2\x01\x01\\D\x04\xa1?\x01\x01]6\x03\xaf2\x01\x01^D\x04\xb5?\x19\x01_6\x03\xc92\x19"
    b'\x01`D\x04\xa1?\x01\x01a6\x03\xaf2\x01\x01b<\x02\xb79\x19\x01c+\x01\xbb&\x19\x01d<\x02\xa19\x00\x01e+\x01\xab&\x00\x01f<\x02\xb79\x00\x01g+\x01\xbb&\x00\x01hO\x08\xa3F\x01\x01i?\x07\xb36\x01'
    b'\x01jO\x08\xa6F\x01\x01k?\x07\xb66\x01\x01lO\x08\xa1F\x01\x01m?\x07\xaf6\x01\x01nO\x08\x9eF\x01\x01o?\x07\xad6\x01\x01pO\x08\xa1F\x01\x01q?\x07\xaf6\x01\x01rO\x08\xb7F\x19\x01s?\x07\xcb7\x18'
    b'\x01ti\x02\xa1f\x00\x01uW\x02\xafS\x00\x01vA\x01\xa1?\x00\x01w8\x01\xaf5\x15\x01xA\x01\xa2?\x00\x01yA\x05\xa1<\x00\x01z1\x04\xaf-\x00\x01{A\x05\xa2<\x00\x01|1\x04\xb3-\x00\x01}A\x05\xa1<\x00'
    b'\x01~1\x04\xaf-\x00'
)

def room_glyph(code):
    lo=0;hi=len(ROOM_INK)//7
    while lo<hi:
        mid=(lo+hi)//2;i=mid*7
        cp=ROOM_INK[i]*256+ROOM_INK[i+1]
        if cp<code:lo=mid+1
        elif cp>code:hi=mid
        else:
            vals=ROOM_INK[i+3:i+7]
            return (ROOM_INK[i+2],)+tuple(v-256 if v>=128 else v for v in vals)
    return None

def room_ink_bounds(string,size):
    caret=0;bounds=None
    for ch in string:
        g=room_glyph(ord(ch))
        if g is None:continue # PicoVector also skips missing glyphs
        advance,l,t,r,b=g
        if r>l and b>t:
            l+=caret;r+=caret
            bounds=(l,t,r,b) if bounds is None else (min(bounds[0],l),min(bounds[1],t),max(bounds[2],r),max(bounds[3],b))
        caret+=advance*(2 if ch==' ' else .95)
    if bounds is None:return (0,0,0,0)
    return tuple(v*size/128 for v in bounds)

def room_fit_ink(string,size,width):
    string=str(string or '')
    b=room_ink_bounds(string,size)
    if b[2]-b[0]>width:
        size=max(12,min(size,int(size*width/(b[2]-b[0]))));b=room_ink_bounds(string,size)
    if b[2]-b[0]>width:
        while string and room_ink_bounds(string+'...',size)[2]-room_ink_bounds(string+'...',size)[0]>width:string=string[:-1]
        string=string+'...' if string else '';b=room_ink_bounds(string,size)
    return string,size,b

def room_draw_ink(item,cx,cy,pen):
    string,size,(l,t,r,b)=item
    if not string or r<=l or b<=t:return
    d.set_pen(pen);vector.set_font_size(size)
    vector.text(string,round(cx-(l+r)/2),round(cy-(t+b)/2))

def room_center_text(string,cx,cy,size,pen,width):
    room_draw_ink(room_fit_ink(string,size,width),cx,cy,pen)

def room_center_rows(rows,cy,width,gaps):
    # All rows derive their X from the ring (CX), and their Y from the actual
    # visible glyph heights. No per-value offsets or shared text() corrections.
    items=[(room_fit_ink(string,size,width),pen) if string is not None else (None,pen) for string,size,pen in rows]
    heights=[max(1,item[2][3]-item[2][1]) if item is not None else 1 for item,pen in items]
    top=cy-(sum(heights)+sum(gaps))/2
    for i,((item,pen),height) in enumerate(zip(items,heights)):
        if item is None:box(CX-30,round(top),60,1,pen)
        else:room_draw_ink(item,CX,top+height/2,pen)
        top+=height+(gaps[i] if i<len(gaps) else 0)

def room_switch(on):
    # Switch geometry and hit area unchanged. Centre text in its free half.
    hit_regions.append((124,204,232,82));pen=COLORS[1] if on else TRACK
    box(CX-75,204,150,82,pen);circle(CX-75,245,41,pen);circle(CX+75,245,41,pen)
    circle(CX+72 if on else CX-72,245,32,FG)
    # Free half extends from the switch edge to the knob edge.
    label_offset=(116-72+32)/2
    room_center_text(tr('Ein','On') if on else tr('Aus','Off'),CX-label_offset if on else CX+label_offset,245,32,FG,100)

def room_back_rect(dev):
    if dev.get('mode')=='cover':return (CX-110,342,220,48)
    if dev.get('mode')=='activate' or (dev.get('mode')=='value' and dev.get('toggle')):return (22,420,212,48)
    return (CX-125,420,250,48)

def room_action_rects(dev):
    mode=dev.get('mode');back=len(room_devices())>1 or (mode=='value' and dev.get('toggle') and str(dev.get('id','')).startswith('light.'))
    if mode=='cover':
        keys=[k for k in ('open','stop','close') if dev.get(k)]
        w=140;gap=10;left=CX-(len(keys)*w+max(0,len(keys)-1)*gap)//2
        return [(k,(left+i*(w+gap),420,w,42)) for i,k in enumerate(keys)]
    if mode=='activate' or (mode=='value' and dev.get('toggle')):
        k='activate' if mode=='activate' else 'off' if dev.get('state')=='on' else 'on'
        return [(k,(246,420,212,48) if back else (CX-125,420,250,48))]
    return []

def room_btn(label,rect,selected=False):
    x,y,w,h=rect;frame(x,y,w,h,True,selected)
    room_center_text(label,x+w/2,y+h/2,24,FG,w-22)

def climate_text_layout(label,value,actual,humidity=None):
    rows=[(label,22,MUTED),(value,54,FG)];gaps=[10]
    if actual or humidity:
        rows.append((None,1,MUTED));gaps.append(14)
        if actual:rows.append((actual,24,FG));gaps.append(12)
        if humidity:rows.append((humidity,24,FG));gaps.append(9 if actual else 12)
    room_center_rows(rows,room_ring()[1],246,gaps)


def ring_region(partial=False):
    # Volume/print retain the existing rendering contract. Room and timer
    # update only their dynamic ring rectangle when a dial is manipulated.
    local=partial and page in (1,3)
    region=((56,80,368,328) if active_device()[0]=='climate' else (84,110,312,258)) if page==1 else (102,108,276,256)
    if local:box(*region,BG)
    else:box(22,76,436,328,BG)
    label,v,display,sub,full=ring_info()
    if page!=1 or v is not None:arc(100,TRACK,full)
    if v is not None:
        arc(v,COLORS[page],full)
        if page in (0,1,3) and not full:
            x,y=gfx.point(v,False,*(room_ring() if page==1 else (R,CY)));circle(x,y,7,FG)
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

            for x in (207,273):text(':',x,y,38,FG,'center',18)
            if sub:text(sub,240,y+43,22,MUTED,'center',238)
        else:
            size=54 if page==1 and active_device()[0]=='climate' and v is not None else (54 if len(display)<=5 else 42 if len(display)<=8 else 30) if page==1 else min(48,gfx.value_size(display))
            if page==1 and active_device()[0]=='climate' and v is not None:
                r=(state[1] or {}).get('room_status') or {};temp=r.get('temperature');actual=None
                if isinstance(temp,(int,float)):
                    actual='%.1f'%((1 if temp>=0 else -1)*int(abs(temp)*10+0.50000001)/10)
                    if not EN:actual=actual.replace('.',',')
                    actual=tr('Ist','Actual')+' '+actual+' '+r.get('temperature_unit','°C')
                hum=r.get('humidity');humidity=None
                if isinstance(hum,(int,float)) and not isinstance(hum,bool) and 0<=hum<=100:
                    humidity=tr('Feuchte','Humidity')+' %d %%'%int(hum+.5)
                climate_text_layout(sub,display,actual,humidity)
            elif page==1:
                rows=[(display,size,FG)]
                if sub:rows.append((sub,23,MUTED))
                room_center_rows(rows,room_ring()[1],238,[14] if sub else [])
            else:
                text(display,240,y,size,FG,'center',238)
                if not (page==0 and view==1):text(sub,240,y+34 if page==1 else y+43,23 if page==1 else 20,MUTED,'center',238)
    if not local:
        if label and page==3:title_lines(label,240,373,24,FG,430)
        if page==1:room_status_line()
    if partial and not asleep:presto.partial_update(*(region if local else (22,76,436,328)))

def ring_actions():
    if page==0:
        if (state[0] or {}).get('group_speakers'):
            btn(tr('Zurück','Back'),16,420,150,48)
            btn(tr('Lautsprecher','Speakers'),182,420,282,48,COLORS[0])
        elif (state[0] or {}).get('raumfeld_action')=='leave':
            btn(tr('Zurück','Back'),16,420,150,48)
            btn(tr('Wiedergabe verlassen','Leave playback'),182,420,282,48,COLORS[0])
        else:btn(tr('Zurück','Back'),115,420,250,42)
    elif page==1:
        kind,dev=active_device()
        if len(room_devices())>1 or room_has_switch(kind,dev):room_btn(tr('Zurück','Back'),room_back_rect(dev))
        for k,rect in room_action_rects(dev):
            label={'on':tr('Ein','On'),'off':tr('Aus','Off'),'activate':tr('Aktivieren','Activate'),'open':tr('Auf','Open'),'stop':tr('Stopp','Stop'),'close':tr('Zu','Close')}[k]
            room_btn(label,rect)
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
    choices=room_choices(page)
    for i,room in enumerate(choices[room_pick_offset:room_pick_offset+6]):
        y=82+i*54
        hit_regions.append((16,y,448,54))
        is_default=room.get('id')==config.get('default_room_id') if page!=3 else False
        text(room.get('name',''),26,y+(18 if is_default else 25),25,FG,width=388,control=True)
        if is_default:text(tr('Standardraum','Default room'),26,y+39,15,MUTED,width=388,control=True)
        if room.get('id')==selected_room(page):circle(434,y+25,5,COLORS[page])
        box(16,y+53,448,1,TRACK)
    if len(choices)>6:
        box(460,82,3,324,TRACK);h=max(16,round(324*6/len(choices)));box(460,82+round((324-h)*room_pick_offset/(len(choices)-6)),3,h,COLORS[page])
    btn(tr('Zurück','Back'),115,420,250,48)


def av_screen():
    data=state[4]
    if data is None:text(tr('Aktivitäten werden geladen','Loading activities'),240,240,24,FG,'center');return
    rows=data.get('activities',[]);last=data.get('last',{})
    if not rows:text(tr('Raum oben auswählen','Choose room above') if not config.get('room_id') else tr('Keine Aktivitäten eingerichtet','No activities configured'),240,240,24,FG,'center',440);return
    if view==2:
        p=data.get('player',{});sources=p.get('sources',[]) if last.get('id')==av_selected and last.get('action')=='start' else []
        offset=min(av_source_offset,max(0,((len(sources)-1)//4)*4))
        for i,source in enumerate(sources[offset:offset+4]):
            btn(source,18,86+i*77,444,62,COLORS[4],True,p.get('source')==source)
        if not sources:text(tr('Keine Eingänge verfügbar','No inputs available'),240,240,24,FG,'center',440)
        if offset>0:btn('‹',18,416,90,48)
        btn(tr('Zurück','Back'),120,416,240,48)
        if offset+4<len(sources):btn('›',372,416,90,48)
        return
    if view==1:
        row=next((v for v in rows if v.get('id')==av_selected),None)
        if row is None:text(tr('Aktivität nicht verfügbar','Activity unavailable'),240,200,24,FG,'center',440)
        else:
            text(row['name'],240,103,30,FG,'center',440,True)
            same=last.get('id')==row['id']
            if same:
                if last.get('status')=='running':label=tr('Schritt ','Step ')+str(last.get('step',1))+' / '+str(last.get('total',1))+(tr(' · Wartezeit',' · Waiting') if last.get('phase')=='waiting' else '')
                elif last.get('status')=='failed':label=tr('Abgebrochen bei Schritt ','Failed at step ')+str(last.get('step',1))
                else:label=tr('Startsequenz übermittelt','Start sequence sent') if last.get('action')=='start' else tr('Endsequenz übermittelt','Stop sequence sent')
                text(label,240,145,19,MUTED,'center',440)
            btn(tr('Starten','Start'),18,180,216,64,COLORS[4],not data.get('busy'),same and last.get('action')=='start' and last.get('status')=='sent')
            if row.get('can_stop'):btn(tr('Beenden','Stop'),246,180,216,64,COLORS[4],not data.get('busy'))
            p=data.get('player',{}) if same and last.get('action')=='start' and last.get('status')=='sent' else {}
            if p.get('available'):
                if p.get('sources'):btn(p.get('source') or tr('Eingang wählen','Choose input'),18,254,444,48)
                else:text(p.get('source') or p.get('name',''),240,272,23,FG,'center',440,True)
                if p.get('volume_step') or (p.get('volume_set') and p.get('volume') is not None):
                    btn('-',18,310,95,58);btn('+',367,310,95,58)
                    if p.get('volume') is not None:text(str(round(p['volume']*100))+' %',240,340,30,FG,'center')
        btn(tr('Zurück','Back'),115,416,250,48);return
    offset=min(agenda_offset,max(0,((len(rows)-1)//4)*4))
    for i,row in enumerate(rows[offset:offset+4]):
        y=86+i*77;active=last.get('id')==row['id'] and last.get('action')=='start' and last.get('status')=='sent'
        btn(row['name'],18,y,444,62,COLORS[4],True,active)
    if offset>0:btn('‹',18,416,100,48)
    if offset+4<len(rows):btn('›',362,416,100,48)
    text(str(offset//4+1)+' / '+str((len(rows)+3)//4),240,441,18,MUTED,'center')


def render():
    global dirty,last_local_tick
    dirty=False;hit_regions.clear();button_surfaces.clear()
    if asleep:return
    if booting:splash();return
    if page<0:menu();return
    full_art=page==0 and view==0 and not room_picker and not confirmation and media_start is None and media_start_error is None and own_music() and (state[0] or {}).get('raumfeld_job')!='pending' and takeover_at is None and config.get('display_mode','full_cover')=='full_cover' and cover_key==(display_cover_reference(state[0] or {}),'full_cover')
    if not full_art:
        clear();header(not (page==0 and view==0 and config.get('display_mode','full_cover')=='full_cover'))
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
    elif page==4:
        av_screen()
    elif page==3 and view==1:
        for i,p in enumerate((state[3] or {}).get('presets',[])[:8]):btn(p['name'],30+(i%2)*220,105+(i//2)*72,200,58,COLORS[3])
        btn(tr('Manuell','Manual'),115,420,250,42)
    else:ring_region();ring_actions()
    footer();presto.update();last_local_tick=now()//1000

def errors(exc):
    s=str(exc);print('CURNT API:',type(exc).__name__,s)
    if '|DIAG|' in s:
        parts=s.split('|DIAG|',2)
        if len(parts)==3:return tr(parts[1],parts[2])
    if 'room_not_assigned' in s:return tr('Fester Raum fehlt','Fixed room missing')
    if 'app_not_configured' in s:return tr('App nicht eingerichtet','App not configured')
    if 'no_printer' in s:return tr('Kein Drucker','No printer')
    if 'HTTP 403' in s:return tr('App nicht freigegeben','App not enabled')
    if 'HTTP 503' in s:return tr('Datenquelle nicht erreichbar','Data source unavailable')
    return tr('Verbindung / Abruf fehlgeschlagen','Connection / sync failed')

class BackgroundInterrupted(Exception):pass

def interrupt_background():
    global background_interrupted
    if background_task is not None and not background_interrupted:
        background_interrupted=True
        background_task.cancel()

async def background_read(fn,*args):
    global background_task,background_interrupted
    background_interrupted=False
    background_task=asyncio.create_task(fn(*args))
    try:
        result=await background_task
        if background_interrupted:raise BackgroundInterrupted()
        return result
    except asyncio.CancelledError:
        if background_interrupted:raise BackgroundInterrupted()
        raise
    finally:
        background_task=None; background_interrupted=False

async def refresh(p):
    global status,fetch_pending,timer_seconds,cover_key,art_pending,print_art_pending,print_key,intent,last_settings,room_selected,room_detail,room_offset,art_retry_at
    rid=control_room_id() if p==1 else config.get('room_id','');pi=printer_index
    if p<0 or not config_ok or not app_enabled(p):return
    if p==page:fetch_pending=False
    last_fetch[p]=now()
    try:
        previous=state[p];previous_status=status;previous_intent=intent;previous_takeover=takeover_at;previous_volume=volume_intent;previous_player=player_intent
        first=previous is None
        if p==2 and 'printers' in config:data=await background_read(read,p,rid,pi,config['printers'])
        else:data=await background_read(read,p,rid,pi)
        if not app_enabled(p) or (p==1 and rid!=control_room_id()) or (p==2 and pi!=printer_index) or (p==4 and rid!=config.get('room_id','')):return
        state[p]=data;received[p]=now()
        if p==0 and (previous or {}).get('track_id')!=data.get('track_id'):print('CURNT track state ms',age(last_fetch[p]),'position',data.get('position'))
        if p==1 and room_selected is not None:
            selected=next((dev for _,dev in room_devices() if dev.get('id')==room_selected),None)
            if selected is None:room_selected=None;room_detail=False;room_offset=0
            elif room_is_toggle(selected):room_selected=None;room_detail=False
        if p==page:status=''
        if p==1 and intent is not None:
            matching=next((dev for cat in data.get('categories',[]) for dev in cat.get('devices',[]) if (rid,dev.get('id'))==intent[0]),None)
            if matching and isinstance(matching.get('value'),(float,int)) and abs(matching['value']-intent[1])<=max(.01,num(matching.get('step'),1)/2):intent=None
            elif age(intent[2])>=8000:
                intent=None
                if p==page:status=tr('Sollwert nicht bestätigt','Target not confirmed')
        if p==0:
            if (previous or {}).get('cover_reference')!=data.get('cover_reference'):art_retry_at=None
            check_takeover(data);check_volume(data);check_player(data);media_start_check(data)
            update_artwork(previous,data)
        if p==2:
            key=(data.get('_printer_id'),data.get('job_id'),image_mode)
            if print_key!=key:print_key=None;print_art_pending=True
            elif image_mode=='camera':print_art_pending=True
        if p==3 and first and data.get('manual_seconds'):timer_seconds=int(data['manual_seconds'])
    except BackgroundInterrupted:
        last_fetch[p]=None
        if p==page:fetch_pending=True
        return
    except Exception as exc:
        if p==page:status=errors(exc)
    if p==page and p==0 and view==2 and media_category is None:
        # Refresh the mode controls only when their authoritative values change.
        keys=('source','title','can_shuffle','can_repeat','shuffle','repeat')
        if any((previous or {}).get(k)!=(state[p] or {}).get(k) for k in keys) or previous_status!=status:request_render()
    if p==page and p==0 and view==2 and media_category in ('sleep','comfort') and (previous or {}).get('sleep_timer')!=(state[p] or {}).get('sleep_timer'):request_render()
    if p==page and not (p==0 and view==2):
        current=state[p]
        if p==0 and previous is not None and current is not None:
            # Time-only changes are drawn by music_tick; all other fields remain authoritative.
            changed=music_changed(previous,current,volume_intent is not None and previous_volume is volume_intent)
        else:changed=previous!=current
        if changed or previous_status!=status or previous_intent!=intent or previous_takeover!=takeover_at or previous_volume!=volume_intent or previous_player!=player_intent:request_render()


def select(p):
    global room_picker,agenda_offset,room_adjust
    global page,prior_page,view,status,preview,room_index,fetch_pending,highlighted,led_started,led_phase,led_app,reveal_at,room_detail,room_selected,room_offset,active_known
    if p!=page:
        room_adjust=None
        if volume_pending is not None:clear_volume()
    agenda_offset=0
    if room_switching:return
    room_picker=False
    if p>=0 and not app_enabled(p):return
    reset_home_idle()
    if p==2 or page==2:active_known=False
    started=now()
    if p>=0:led_app=p;led_started=started;led_phase=0;reveal_at=None
    else:prior_page=page;reveal_at=None;led_started=None
    page=p;leds(True);led_ms=age(started);view=0;status='';preview=None;room_index=0;room_selected=None;room_detail=False;room_offset=0;fetch_pending=p>=0 and (p!=0 or last_fetch[0] is None or age(last_fetch[0])>2000);highlighted=-1;render()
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
        if path=='music/command' and payload.get('action') in ('next','previous','play','pause'):interrupt_background()
        if path.startswith(('room/','print/','timer/','av/')) or path=='music/command' and payload.get('action','').startswith(('series_','radio_add_','sleep_','bookmark_','group_','shuffle','repeat')):
            status='';action_notice=(page,tr('Wird ausgeführt …','Working …'),'progress',now());request_render()
        return True
    status=tr('Bitte laufenden Befehl abwarten','Please wait for current command') if network_ready and wlan.isconnected() else tr('Master nicht erreichbar','Master unavailable');request_render()
    return False

def apply_room_reply(payload,result):
    current=state[1] or {};updated=result.get('device') if isinstance(result,dict) else None
    if not isinstance(updated,dict) or current.get('_room_id')!=payload.get('room') or result.get('room')!=payload.get('room') or updated.get('id')!=payload.get('entity') or result.get('entity')!=payload.get('entity'):return False
    for cat in current.get('categories',[]):
        if cat.get('kind')!=payload.get('kind'):continue
        for dev in cat.get('devices',[]):
            if dev.get('id')==updated['id']:
                dev.update(updated);return True
    return False


def room_reply_matches(payload,dev):
    if not dev or not dev.get('available'):return False
    action=payload.get('action');value=payload.get('value');actual=dev.get('value');st=dev.get('state')
    if action in ('on','off'):return st==action
    if action=='set':
        if dev['id'].startswith(('light.','fan.')) and value==0:return st=='off'
        if dev['id'].startswith(('light.','fan.')) and st!='on':return False
        return isinstance(actual,(int,float)) and isinstance(value,(int,float)) and abs(actual-value)<=.01
    if action=='open':return st in ('open','opening')
    if action=='close':return st in ('closed','closing')
    if action=='stop':return st in ('open','closed')
    return False


def room_command_for(kind,dev,action,value=None):
    global room_adjust
    if room_adjust is not None and room_adjust[0]==room_identity(dev):room_adjust=None
    rid=(state[1] or {}).get('_room_id')
    if not dev.get('available') or not rid:return False
    return queue('room/command',{'room':rid,'kind':kind,'entity':dev['id'],'action':action,'value':value,'expected_state':dev.get('state'),'expected_value':dev.get('value')})


def room_command(action,value=None):
    kind,dev=active_device()
    return room_command_for(kind,dev,action,value)

def music_command(action,value=None):
    s=state[0] or {};target=config.get('music_target','')
    global takeover_at,takeover_target,takeover_station,volume_intent,volume_pending,volume_ack,volume_notice
    if not target or (action=='takeover' and not takeover_available(s)):return
    if action in ('join','leave'):
        if s.get('raumfeld_action')!=action or s.get('raumfeld_job')=='pending':return False
        if queue('music/command',{'action':action,'source':s.get('actual_source') or s.get('source'),'expected_source':target,'scoped':True,'audio_source':s.get('audio_source'),'radio_station_id':s.get('radio_station_id') or s.get('track_id')}):
            s['raumfeld_job']='pending';request_render();return True
        return False
    if action=='volume':
        if not (wlan.isconnected() and config_ok and network_ready and s.get('source')==target and s.get('can_volume')):
            volume_notice=(tr('Lautstärke nicht verfügbar','Volume unavailable'),now());request_render();return False
        volume_intent=(target,int(value),now(),s.get('audio_source'));volume_ack=None;volume_notice=None
        # Latest requested value wins; never resend an already issued write.
        volume_pending=volume_intent
        return True
    global player_intent,player_ack,player_notice
    if action in ('shuffle','repeat'):
        if not own_music(s) or not s.get('can_'+action) or player_intent is not None:return False
        return queue('music/command',{'action':action,'value':value,'source':target,'expected_source':target,'scoped':True,'audio_source':s.get('audio_source')})
    if action=='toggle':action='pause' if s.get('playing') is True else 'play'
    if action in ('play','pause','next','previous'):
        if player_intent is not None:
            # Never enqueue a second toggle or ambiguous skip while first is outstanding.
            player_feedback_now(player_intent[0]);return False
        if not own_music(s):return False
        if queue('music/command',{'action':action,'value':value,'source':target,'expected_source':target,'scoped':True,'audio_source':s.get('audio_source')}):
            player_intent=(action,target,s.get('track_id'),now(),s.get('position'));player_ack=None;player_notice=None
            player_feedback_now(action);return True
        player_notice=(tr('Befehl nicht gesendet','Command not sent'),now());request_render();return False
    if queue('music/command',{'action':action,'value':value,'source':s.get('source'),'expected_source':target,'scoped':True,'audio_source':s.get('audio_source'),'radio_station_id':s.get('radio_station_id') or s.get('track_id')}) and action=='takeover':
        takeover_at=now();takeover_target=target;takeover_station=(s.get('radio_station_id') or s.get('track_id')) if s.get('audio_source')=='radio' else None;request_render()

def adjust(x,y):
    global preview,timer_seconds,preset
    a=(math.degrees(math.atan2(y-(room_ring()[1] if page==1 else CY),x-CX))-135)%360
    if a>270:return
    v=max(0,min(100,round(a*100/270)))
    if page==3:
        h=timer_seconds//3600;m=timer_seconds//60%60;s=timer_seconds%60
        if timer_unit==0:h=min(12,round(a*12/270))
        elif timer_unit==1:m=min(59,round(a*59/270))
        else:s=min(59,round(a*59/270))
        new=min(43200,h*3600+m*60+s)
        if new==timer_seconds:return
        timer_seconds=new;preset=0
    elif v==preview:return
    elif page==1 and preview is not None and quantize(active_device()[1],v)==quantize(active_device()[1],preview):return
    else:preview=v
    ring_region(True)

def ring_hit(x,y):
    if room_picker or confirmation or page<0 or page in (2,4) or (page==0 and ((state[0] or {}).get('raumfeld_job')=='pending' or media_start is not None or media_start_error is not None or view!=1 or not own_music() or not (state[0] or {}).get('can_volume'))):return False
    if page==1 and (room_grid() or active_device()[1].get('mode')!='value' or not active_device()[1].get('available')):return False
    if page==3 and (view!=0 or (state[3] or {}).get('status') in ('running','firing','alarm')):return False
    cy=room_ring()[1] if page==1 else CY;radius=room_ring()[0] if page==1 else R
    rr=(x-CX)**2+(y-cy)**2;angle=(math.degrees(math.atan2(y-cy,x-CX))-135)%360
    return angle<=270 and (radius-30)**2<=rr<=(radius+30)**2

def release_ring():
    global preview,intent,room_adjust
    if preview is None:return
    if page==0:music_command('volume',preview)
    elif page==1:
        kind,dev=active_device();value=quantize(dev,preview)
        rid=room_identity(dev)
        if isinstance(dev.get('value'),(int,float)) and abs(dev['value']-value)<.001 and intent is None:room_adjust=None
        elif rid[0] and dev.get('available'):
            room_adjust=(rid,kind,value,dev.get('state'),dev.get('value'),now())
    preview=None


def browse():
    global view,comfort_direct
    comfort_direct=False;view=2;media_open(None);render()


def tap(x,y):
    global agenda_offset,av_selected,av_source_offset
    global room_picker,room_switching,room_pick_offset,last_settings,room_override,timer_room,fetch_pending,intent
    global view,timer_unit,preset,timer_seconds,confirmation,image_mode,print_art_pending,media_offset,media_pending,media_category,media_show,room_detail,room_selected,room_offset,media_return_offset,media_error,status,media_start,media_start_ack,media_start_error
    if page<0:
        if av_in_center() and (x-240)**2+(y-240)**2<64**2:select(4);return
        i=quadrant(x,y)
        if i>=0:select(i)
        return
    if confirmation:
        if button_at(x,y) is not None:
            c=confirmation;confirmation=None
            if x>=240:queue(c[1],c[2])
            render()
        return
    if x<home_width() and y<67:select(-1);return
    if room_picker:
        if room_switching:return
        if y>=420:room_picker=False;render();return
        i=room_pick_offset+(y-82)//54
        choices=room_choices(page)
        if 82<=y<406 and 0<=i<len(choices):
            rid=choices[i]['id']
            if rid==selected_room(page):room_picker=False;render();return
            if pending or command_busy or volume_pending or volume_intent or player_intent or media_start or takeover_at or intent or (state[0] or {}).get('raumfeld_job')=='pending':
                status=tr('Bitte laufenden Befehl abwarten','Please wait for current command');render();return
            if not network_ready:
                status=tr('Master nicht erreichbar','Master unavailable');render();return
            if page==1:
                room_override=rid;state[1]=None;last_fetch[1]=None;room_selected=None;room_detail=False;room_offset=0;intent=None
                fetch_pending=True;room_picker=False;reset_home_idle();render();return
            if page==3:
                if (state[3] or {}).get('status') in ('running','alarm','firing'):room_picker=False;render();return
                timer_room=rid;room_picker=False;reset_home_idle();render();return
            room_api.requested_room=rid;room_switching=True;last_settings=time.ticks_add(now(),-30000);render()
        return
    if room_header_available() and x>=home_width() and y<66:
        room_picker=True;room_pick_offset=0;render();return
    if page==4:
        data=state[4] or {};rows=data.get('activities',[]);rid=config.get('room_id','')
        if not rid or data.get('room')!=rid:return
        if view==2:
            p=data.get('player',{});last=data.get('last',{})
            sources=p.get('sources',[]) if last.get('id')==av_selected and last.get('action')=='start' else []
            if y>=416:
                if x<108:av_source_offset=max(0,av_source_offset-4)
                elif x>372:av_source_offset=min(max(0,((len(sources)-1)//4)*4),av_source_offset+4)
                else:view=1
                render();return
            i=(y-86)//77+av_source_offset
            if y>=86 and button_at(x,y) is not None and 0<=i<len(sources) and not data.get('busy'):
                queue('av/command',{'room':rid,'id':av_selected,'action':'source','value':sources[i]})
            return
        if view==1:
            if y>=416:view=0;render();return
            row=next((v for v in rows if v.get('id')==av_selected),None)
            if row is None or data.get('busy') or button_at(x,y) is None:return
            action=None;value=None
            if 180<=y<244:
                if x<240:action='start'
                elif row.get('can_stop'):action='stop'
            elif 254<=y<302 and data.get('last',{}).get('id')==av_selected and data.get('last',{}).get('action')=='start' and data.get('player',{}).get('sources'):
                av_source_offset=0;view=2;render();return
            elif 310<=y<368 and (x<=113 or x>=367):
                p=data.get('player',{});last=data.get('last',{})
                if last.get('id')==av_selected and last.get('action')=='start' and p.get('available'):
                    if p.get('volume_step'):action='volume_down' if x<240 else 'volume_up'
                    elif p.get('volume_set') and p.get('volume') is not None:
                        action='volume';value=max(0,min(100,round(p['volume']*100)+(-3 if x<240 else 3)))
            if action:queue('av/command',{'room':rid,'id':av_selected,'action':action,'value':value})
        else:
            if y>=416:
                if x<118:agenda_offset=max(0,agenda_offset-4)
                elif x>362:agenda_offset=min(max(0,((len(rows)-1)//4)*4),agenda_offset+4)
                render();return
            i=(y-86)//77+agenda_offset
            if y>=86 and button_at(x,y) is not None and 0<=i<len(rows):
                av_selected=rows[i]['id'];view=1;render()
        return
    if page==0:
        if media_start is not None:return
        if media_start_error is not None:
            if gfx.contains((105,365,270,58),x,y):media_start_error=None;view=2;render()
            return
        if takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending':return
        if view==2:
            if media_category is None and comfort_supported() and gfx.contains((240,420,224,48),x,y):comfort_enter();return
            if (media_category is None and comfort_supported() and gfx.contains((16,420,210,48),x,y)) or gfx.contains((115,420,250,48),x,y):media_back()
            elif MEDIA_TOP<=y<MEDIA_BOTTOM and button_at(x,y) is not None:
                if media_category is None:
                    s=state[0] or {};rect=button_at(x,y)
                    if rect==MODE_RECTS[0]:music_command('shuffle',not s.get('shuffle'))
                    elif rect==MODE_RECTS[1]:music_command('repeat',{'off':'context','context':'track','track':'off'}.get(s.get('repeat'),'off'))
                    else:
                        cats=all_media_cats();i=(y-MEDIA_TOP)//category_step()
                        if i<len(cats) and cats[i] in media_cats():media_open(cats[i])
                elif not media_items and not media_pending and gfx.contains((105,305,270,58),x,y):
                    media_error='';media_pending=True
                else:
                    i=(media_offset+y-MEDIA_TOP)//MEDIA_ROW
                    if i<len(media_items):
                        item=media_items[i]
                        if media_category in COMFORT_CATS:comfort_click(item)
                        elif media_category=='football' and item.get('available') is not True:
                            media_pending=True;status=tr('Reportage noch nicht verfügbar','Report not live yet')
                        elif item.get('media_type')=='show' and (state[0] or {}).get('podcast_mode')!='latest':
                            media_return_offset=media_offset;media_open('episodes',item['id'],item.get('name','Podcast'))
                        elif queue('music/command',{'action':'play_media','category':media_category,'show':media_show,'value':item['id'],'source':config.get('music_target',''),'scoped':True}):
                            old=state[0] or {};media_start=(config.get('music_target',''),item.get('name') or item.get('title') or '',item['id'],old.get('track_id'),old.get('position'),old.get('playing'),now());media_start_ack=None;media_start_error=None;view=0
                        else:status=tr('Bitte erneut versuchen','Please try again')
            render();return
        if view==1:
            if (state[0] or {}).get('group_speakers') and gfx.contains((182,420,282,48),x,y):
                comfort_enter('speakers',True);return
            elif (state[0] or {}).get('raumfeld_action')=='leave' and gfx.contains((182,420,282,48),x,y):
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
        if RADIO_HEART_RECT in hit_regions and gfx.contains(RADIO_HEART_RECT,x,y):comfort_enter('radio_find',True);return
        if player_touch_index(button_at(x,y)) is not None:
            i=player_touch_index(button_at(x,y))
            if i==0:change_view(1)
            elif i==1:music_command('previous')
            elif i==2:music_command('toggle')
            elif i==3:music_command('next')
            else:browse()
        return
    if page==1:
        if room_grid():
            ds=room_devices();count=len(ds);start=room_page_start(count)
            for i,(kind,dev) in enumerate(ds[start:start+4]):
                bx,by,w,h=room_card_rect(i,count)
                if gfx.contains((bx,by,w,h),x,y) and dev.get('available'):
                    rect=(bx,by,w,h)
                    if room_card_targets.get(rect)!=room_card_binding(dev) or rect not in hit_regions:
                        # A background poll can change a tile before the queued redraw.
                        # Never apply a command to a different or stale visible tile.
                        render();return
                    if room_is_toggle(dev) or (room_has_switch(kind,dev) and y>=by+h-54):
                        # Send the explicit desired state to the exact card entity.
                        if dev.get('state') in ('on','off'):
                            room_command_for(kind,dev,'off' if dev['state']=='on' else 'on')
                    else:room_selected=dev.get('id');room_detail=True;render()
                    return
            return
        kind,dev=active_device();mode=dev.get('mode')
        if (len(room_devices())>1 or room_has_switch(kind,dev)) and gfx.contains(room_back_rect(dev),x,y):
            room_selected=None;room_detail=False;render();return
        if mode!='value' and dev.get('toggle') and 124<=x<=356 and 204<=y<=286:room_command('off' if dev.get('state')=='on' else 'on')
        else:
            for action,rect in room_action_rects(dev):
                if gfx.contains(rect,x,y) and button_at(x,y) is not None:room_command(action);break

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
                elif timer_seconds>=1:
                    if timer_room and not any(r.get('id')==timer_room for r in config.get('timer_rooms',[])):
                        status=tr('Gongziel nicht verfügbar','Chime output unavailable');render();return
                    payload={'command':'start','preset':preset,'seconds':timer_seconds}
                    if timer_room:payload['timer_room']=timer_room
                    queue('timer/command',payload)

def progress(n,total):
    global asleep
    asleep=False;gfx.apply_brightness(presto,brightness);clear();text('CURNT Update',240,140,28,FG,'center');text(str(n)+' / '+str(total),240,200,26,FG,'center');box(40,260,400,12,TRACK);box(40,260,int(400*n/max(1,total)),12,COLORS[0]);text(tr('Nicht ausschalten','Do not switch off'),240,310,18,MUTED,'center');presto.update()

def wake():
    global asleep,last_touch,swallow
    if asleep:
        presto.touch_poll()
        if presto.touch_a[2]:swallow=True
        asleep=False
        for i in range(5):last_fetch[i]=None
        render();gfx.apply_brightness(presto,brightness)
    last_touch=now()

def apply_settings(data):
    global media_scope,media_pending,media_items,media_offset,media_error,config,config_ok,brightness,idle_confirmed,active_known,last_touch,EN,fetch_pending,cover_key,art_pending,room_selected,room_detail,room_offset,print_key,print_art_pending,intent
    global room_picker,room_switching,view,room_override,timer_room,room_pick_offset
    global settings_revision,art_retry_at,held_track,held_since,printer_index
    old=config;old_control_room=control_room_id();music_data=data.pop('music_state',None)
    revision=data.pop('revision','');unchanged=data.pop('unchanged',False)
    if unchanged:
        if not settings_revision or revision!=settings_revision:raise ValueError('Settings revision mismatch')
        data=dict(old,**data)
    settings_revision=revision;config=data
    if room_override is not None and not any(r.get('id')==room_override for r in data.get('rooms',[])):room_override=None
    # Keep a removed timer choice invalid (rather than silently redirecting a gong).
    if room_picker and page in (1,3):
        room_pick_offset=max(0,min(room_pick_offset,len(room_choices(page))-6))
        if len(room_choices(page))<=1 and not (page==3 and timer_room):room_picker=False
    if 'default_room_id' in data:
        room_api.requested_room='' if data.get('room_id')==data.get('default_room_id') else data.get('room_id','')
    if room_switching:
        room_switching=False;room_picker=False;view=0
    if old.get('room_id')!=data.get('room_id'):
        state[4]=None;last_fetch[4]=None
        if page==4:view=0;fetch_pending=True
        if music_data is None:state[0]=None;last_fetch[0]=None

    if old.get('music_target')!=data.get('music_target') or not data.get('apps',[False]*4)[0]:clear_volume();clear_player()
    scope=data.get('library_scope',media_scope)
    if scope!=media_scope or old.get('music_target')!=data.get('music_target') or not data.get('apps',[False]*4)[0]:
        media_cache.clear();media_scope=scope;media_items=[];media_offset=0;media_pending=False;media_error=''
        if page==0 and view==2:media_open(None)
    config_ok=True;brightness=data['brightness'];EN=data.get('language','en' if EN else 'de')=='en'
    if music_data is not None:
        if (state[0] or {}).get('cover_reference')!=music_data.get('cover_reference'):art_retry_at=None
        prior_music=state[0];prior_takeover=takeover_at;prior_volume=volume_intent;prior_player=player_intent
        state[0]=music_data;received[0]=now();last_fetch[0]=now()
        if page==0:fetch_pending=False
        check_takeover(music_data);check_volume(music_data);check_player(music_data);media_start_check(music_data)
        if page==0 and view!=2 and (music_changed(prior_music,music_data,volume_intent is not None and prior_volume is volume_intent) or prior_takeover!=takeover_at or prior_volume!=volume_intent or prior_player!=player_intent):request_render()
        update_artwork(prior_music,music_data)
    for i in range(5):
        if not app_enabled(i):
            state[i]=None;last_fetch[i]=None
    if not data.get('apps',[False]*4)[0]:ambient.clear();cover_key=None;art_pending=False;held_track=None;held_since=None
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
    if old_control_room!=control_room_id():
        reset_home_idle()
        state[1]=None;last_fetch[1]=None;room_selected=None;room_detail=False;room_offset=0;intent=None
        if page==1:fetch_pending=True
    if old.get('display_mode')!=data.get('display_mode') or old.get('music_target')!=data.get('music_target'):
        cover_key=None;held_track=None;held_since=None;ambient.clear();art_retry_at=None;art_pending=bool((state[0] or {}).get('cover_reference')) and own_music()
    if old.get('printers')!=data.get('printers'):
        printer_index=0;state[2]=None;last_fetch[2]=None;print_key=None;print_art_pending=False
        if page==2:fetch_pending=True
    if not data.get('apps',[False]*4)[2]:print_key=None;print_art_pending=False
    if page>=0 and not app_enabled(page):select(-1)
    elif old!=data:request_render()

def save_jpeg(data,path,field='jpeg'):
    raw=data.get(field+'_raw')
    if raw is None:
        encoded=data.get(field)
        if not encoded:return False
        raw=binascii.a2b_base64(encoded)
    if not raw:return False
    tmp=path+'.new'
    try:
        with open(tmp,'wb') as f:
            if f.write(raw)!=len(raw):raise OSError('Incomplete artwork write')
        os.rename(tmp,path)
    finally:
        try:os.remove(tmp)
        except OSError:pass
    return True

def music_end_window():
    if page!=0 or not app_enabled(0) or not own_music():return False
    s=state[0] or {};duration=num(s.get('duration'))
    if not s.get('playing') or duration<=0:return False
    remaining=duration-num(s.get('position'))-max(0,num(s.get('sample_age_seconds')))-max(0,age(received[0]))/1000
    return -8<=remaining<=9


def visible_art_due():
    return (page==0 and view==0 and art_pending and app_enabled(0) and own_music()
            and (config.get('display_mode')!='text' or config.get('led_enabled'))
            and (art_retry_at is None or age(art_retry_at)>=1500))


def next_due_app():
    if volume_intent is not None and volume_ack is not None and app_enabled(0) and (last_fetch[0] is None or age(last_fetch[0])>=1000):return 0
    if page==0 and app_enabled(0) and last_fetch[0] is None:return 0
    if music_end_window():
        return 0 if last_fetch[0] is None or age(last_fetch[0])>=1000 else None
    candidates=[]
    for i in range(5):
        if not app_enabled(i):continue
        music_pending=i==0 and (volume_intent is not None or player_intent is not None or media_start is not None or takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending')
        if i!=page and not (music_pending or (i==1 and intent is not None)):continue
        # Settings already supplies the same authoritative music sample. Keep
        # immediate opening, end-window and command reads independent.
        if i==0 and not music_pending and not fetch_pending and last_fetch[0] is not None and age(last_settings)>=9000:continue
        interval=REFRESH_MS[i] if i==page else BACKGROUND_MS[i]
        if i==0 and i==page and (state[0] or {}).get('audio_source')=='radio':interval=3000
        if (i==1 and intent is not None and room_followup is None) or (i==0 and (takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending')):interval=700
        if i==0 and ((player_intent is not None and player_ack is not None) or (media_start is not None and media_start_ack is not None)):interval=2000
        elapsed=age(last_fetch[i]) if last_fetch[i] is not None else 100000
        if elapsed>=interval or (i==page and fetch_pending):
            candidates.append((elapsed/interval+(1 if i==page else 0),i))
    return max(candidates)[1] if candidates else None


async def network_tick():
    global held_track,held_since
    global net_status,last_connect,last_settings,last_ota,booting,reveal_at,splash_anim,config_ok,idle_confirmed,active_known,status,pending,confirmation,fetch_pending,media_pending,media_items,art_pending,cover_key,print_art_pending,print_key,network_ready,boot_message,offline_choice,boot_animation_requested,command_busy,intent,wifi_attempt,takeover_at,media_error,media_offset,time_patch_key,volume_pending,volume_ack,volume_notice,room_adjust
    global player_ack,media_start,media_start_ack,media_start_error,room_switching,action_notice,room_followup,settings_revision,art_retry_at
    if globals().get("splash_anim") is not None or globals().get("reveal_at") is not None or (globals().get("boot_animation_requested") and wlan.isconnected() and network_ready):return
    if not wlan.isconnected():
        if room_adjust is not None:room_adjust=None;request_render()
        if room_switching:
            room_switching=False;room_api.requested_room=config.get('room_id','') if config.get('room_id')!=config.get('default_room_id') else '';request_render()
        network_ready=False;active_known=False;reset_home_idle()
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
            # During initial boot a single unsuccessful join is not yet a user-visible error.
            if not booting or wifi_attempt >= 2:
                offline_choice=True;boot_message=tr('WLAN nicht erreichbar – neuer Versuch','Wi-Fi unavailable - retrying');request_render()
            pending=None;intent=None;takeover_at=None;action_notice=None;clear_volume(tr('WLAN nicht verbunden','Wi-Fi disconnected'));clear_player(tr('WLAN nicht verbunden','Wi-Fi disconnected'))
        return
    if net_status!='online':
        wifi_attempt=0;offline_choice=False
        settings_revision='';net_status='online';last_settings=time.ticks_add(now(),-30000);boot_message=tr('Master wird verbunden ...','Connecting to master ...');request_render();print('CURNT WiFi ready ms',age(boot_at))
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
    if not network_ready or (age(last_settings)>=10000 and pending is None and volume_pending is None and not ui_busy and not (page==0 and view==2 and media_pending) and (room_switching or age(last_settings)>=20000 or (page==0 and (state[0] or {}).get('audio_source')=='radio') or not (music_end_window() or visible_art_due()))):
        p=page;started=now();was_ready=network_ready;previous_status=status;requested=room_api.requested_room
        try:
            data=await background_read(fetch_settings,p,settings_revision) if was_ready and not room_switching else await fetch_settings(p,settings_revision)
            if requested!=room_api.requested_room:return  # discard a poll begun before room selection
            # Settings idle decision must correspond to the currently displayed app.
            if p!=page:data['idle']=False;data['home_idle']=False
            home_idle=data.pop('home_idle',False)
            status='';apply_settings(data);network_ready=True;offline_choice=False
            home_activity_sample(p,home_idle)
            if booting:boot_animation_requested=True
            print('CURNT master settings ms',age(started))
            if not was_ready or booting or previous_status!=status:request_render()
        except BackgroundInterrupted:
            return  # the queued player command runs before the next settings poll
        except Exception as exc:
            if requested!=room_api.requested_room:return
            if room_switching:
                room_switching=False;room_api.requested_room=config.get('room_id','') if config.get('room_id')!=config.get('default_room_id') else '';request_render()
            settings_revision='';network_ready=False;active_known=False;reset_home_idle();status=errors(exc);offline_choice=True
            boot_message=tr('Master nicht erreichbar – neuer Versuch','Master unavailable - retrying');request_render();await asyncio.sleep_ms(1500)
        last_settings=now();return
    if room_adjust is not None:
        rid,kind,value,original_state,original_value,edited=room_adjust
        if page!=1 or room_picker or room_switching or control_room_id()!=rid[0] or age(edited)>30000:
            room_adjust=None;request_render()
        elif age(edited)>=ADJUST_IDLE_MS and not ui_busy and pending is None and not command_busy and not booting:
            current=next((dev for cat in (state[1] or {}).get('categories',[]) for dev in cat.get('devices',[]) if dev.get('id')==rid[1]),None)
            if not current or not current.get('available'):
                room_adjust=None;request_render()
            elif queue('room/command',{'room':rid[0],'kind':kind,'entity':rid[1],'action':'set','value':value,'expected_state':original_state,'expected_value':original_value}):
                room_adjust=None;intent=(rid,value,now())
    if volume_pending is not None and not booting and pending is None and not ui_busy and age(volume_pending[2])>=ADJUST_IDLE_MS:
        requested=volume_pending;volume_pending=None;command_busy=True
        target,value,_,audio_source=requested
        try:
            if not app_enabled(0) or config.get('music_target')!=target or (state[0] or {}).get('source')!=target or (state[0] or {}).get('audio_source')!=audio_source:
                raise ValueError('Playback target changed')
            started=now()
            result=await get('music/command',{'action':'volume','value':value,'source':target,'expected_source':target,'scoped':True,'audio_source':audio_source})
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
        # On touch release, the input loop may not yet have painted its dirty
        # frame. Complete that render before entering any network operation.
        if dirty and requested_page==page and not asleep:render()
        started=now()
        if player_write and player_intent is not None:print("CURNT player queue ms",age(player_intent[3]))
        try:
            if player_write and (not app_enabled(0) or payload.get('expected_source')!=config.get('music_target') or payload.get('audio_source')!=(state[0] or {}).get('audio_source')):raise ValueError('Playback target changed')
            if path=='music/command' and payload.get('action') in ('shuffle','repeat') and (not app_enabled(0) or payload.get('expected_source')!=config.get('music_target')):raise ValueError('Playback target changed')
            if media_write and (not app_enabled(0) or payload.get('source')!=config.get('music_target')):raise ValueError('Playback target changed')
            result=await get(path,payload);status=''
            scoped_room=path=='room/command' and result.get('scoped_reads') is True
            if path=='room/command':
                room_followup=None
                applied=apply_room_reply(payload,result)
                if scoped_room and payload['action']!='activate' and not (applied and result.get('confirmed')):
                    room_followup=(payload,0,now())
                elif scoped_room and applied and result.get('confirmed') and intent is not None and intent[0]==(payload['room'],payload['entity']):intent=None
            if not scoped_room:last_fetch[requested_page]=None
            if path.startswith(('room/','print/','timer/','av/')):
                if isinstance(result,dict) and result.get('accepted') is False:raise ValueError('Command not accepted')
                action_notice=(requested_page,tr('Bestätigt','Confirmed'),'success',now()) if result.get('confirmed') else (requested_page,tr('Status wird geprüft …','Checking status …'),'info',now()) if path!='print/prepare' else None
                if path=='room/command' and not result.get('confirmed') and payload.get('action')!='activate':action_notice=(requested_page,tr('Warte auf Bestätigung','Waiting for confirmation'),'progress',now())
            if media_write and media_start is not None:
                if result.get('accepted') is not True:raise ValueError('Media not accepted')
                media_start_ack=now()
                if payload.get('category') in ('radio','football'):media_start=media_start[:6]+(now(),)
            if path=='music/command' and payload.get('action') in ('shuffle','repeat') and result.get('accepted') is not True:raise ValueError('Command not accepted')
            if path=='music/command' and payload.get('action','').startswith(('series_','radio_add_','sleep_','bookmark_')):
                if result.get('accepted') is not True:raise ValueError('Command not accepted')
                action_notice=(requested_page,tr('Gespeichert','Saved') if result.get('confirmed') else tr('Wiedergabe wird gestartet','Starting playback'),'success' if result.get('confirmed') else 'info',now())
            if path=='music/command' and payload.get('action','').startswith(('group_','shuffle','repeat')):
                action_notice=(requested_page,tr('Status wird geprüft …','Checking status …'),'info',now())
            if player_write:
                if result.get('accepted') is not True:raise ValueError('Command not accepted')
                player_ack=now()
                print('CURNT player command',payload['action'],'ms',age(started))
            if requested_page==page and not scoped_room:fetch_pending=True
            if path=='print/prepare' and requested_page==page:confirmation=(str(result.get('action',''))+' '+str(result.get('name','')), 'print/confirm',{'printer':payload['printer'],'nonce':result['nonce']})
        except Exception as exc:
            status=errors(exc);last_fetch[requested_page]=None
            if path.startswith(('room/','print/','timer/','av/')) or path=='music/command' and payload.get('action','').startswith(('series_','radio_add_','sleep_','bookmark_','group_','shuffle','repeat')):action_notice=None
            if path=='room/command':action_notice=(requested_page,status,'warning',now())
            if requested_page==page:fetch_pending=True
            if media_write and media_start is not None:
                if payload.get('category') in ('radio','football') and str(payload.get('value','')).startswith(('radio-browser:','ard-sounds:')) and not any('HTTP '+str(code) in str(exc) for code in (400,401,403,404,409)):
                    # A lost HTTP acknowledgement does not prove a failed write.
                    # Observe exact station ID and room, without resending Play.
                    media_start=media_start[:6]+(now(),);media_start_ack=now()
                else:
                    media_start_error=(media_start[1],tr('Wiedergabe nicht bestätigt','Playback not confirmed'));media_start=None;media_start_ack=None
            if player_write:
                if any('HTTP '+str(code) in str(exc) for code in (400,401,403,404,409,429)) or 'Command not accepted' in str(exc):
                    clear_player(tr('Befehl nicht bestätigt','Command not confirmed'))
                elif player_intent is not None:player_ack=now()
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
    expire_held_track()
    if not config_ok:return
    if asleep:return  # settings activity checks above remain active
    if ui_busy:return  # do not start background work during touch/scroll
    if page==0 and view==2 and media_pending and media_category is not None:
        cat=media_category;show=media_show;scope=media_scope;key=(cat,show);serial=media_serial
        try:
            if cat in COMFORT_CATS:
                if comfort_scope!=comfort_identity():raise ValueError(tr('Raum oder Konto geändert','Room or account changed'))
                path='music/media?category='+cat
                q=comfort_query if cat=='radio_find' else (comfort_series or {}).get('id','') if cat=='series_detail' else ''
                if q:path+=('&q=' if cat=='radio_find' else '&series_id=')+''.join(chr(b) if chr(b) in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' else '%%%02X'%b for b in q.encode())
                data=await background_read(get,path);items=data.get('episodes') if cat=='series_detail' else data.get('items')
                if not isinstance(items,list):raise ValueError('Invalid listening response')
                if serial==media_serial and view==2 and key==media_key() and scope==media_scope and comfort_scope==comfort_identity():media_items=items;media_offset=0;media_error='';media_pending=False;request_render()
                return
            path='music/media?category='+cat
            if show:path+='&show='+''.join(chr(b) if chr(b) in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' else '%%%02X'%b for b in show.encode())
            data=await background_read(get,path);items=data.get('items')
            if not isinstance(items,list):raise ValueError('Invalid media response')
            if scope==media_scope and (cat in media_cats() or (cat=='episodes' and 'podcasts' in media_cats())):
                # Bounded cache, no truncation of the currently displayed list.
                previous=media_cache.get(key)
                if cat!='football' and not items and previous and previous[1] and len(previous)==2:
                    # Retain once; expire in ten seconds so a real deletion can be confirmed.
                    items=previous[1];media_cache[key]=(now(),items,True)
                    if serial==media_serial and key==media_key():media_items=items;media_error='';media_pending=False;request_render()
                    return
                media_cache.pop(key,None)
                while media_cache and (len(media_cache)>=5 or sum(len(v[1]) for v in media_cache.values())+len(items)>1500):
                    oldest=max(media_cache,key=lambda k:age(media_cache[k][0]));media_cache.pop(oldest)
                if len(items)<=1500:media_cache[key]=(now(),items)
                if serial==media_serial and key==media_key():media_items=items;media_offset=min(media_offset,media_max());media_error=''
        except BackgroundInterrupted:return
        except Exception as exc:
            if serial==media_serial and key==media_key() and scope==media_scope:media_error=errors(exc)
        if serial==media_serial and key==media_key() and scope==media_scope:media_pending=False;request_render()
        return
    if room_followup is not None:
        payload,attempt,started=room_followup
        if not app_enabled(1) or control_room_id()!=payload['room'] or (state[1] or {}).get('_room_id')!=payload['room']:
            room_followup=None
        elif age(started)>=(400,600,1200,2000)[attempt]:
            matched=False
            try:
                result=await background_read(get,'room/entity?room='+payload['room']+'&kind='+payload['kind']+'&entity='+payload['entity'])
                applied=apply_room_reply(payload,result)
                matched=applied and room_reply_matches(payload,result.get('device'))
                if matched:
                    room_followup=None
                    action_notice=(1,tr('Änderung bestätigt','Change confirmed'),'success',now())
                    if intent is not None and intent[0]==(payload['room'],payload['entity']):intent=None
                else:room_followup=(payload,attempt+1,now()) if attempt<3 else None
                if applied and page==1:request_render()
            except BackgroundInterrupted:return
            except Exception:room_followup=(payload,attempt+1,now()) if attempt<3 else None
            if attempt==3 and room_followup is None and not matched:
                if intent is not None and intent[0]==(payload['room'],payload['entity']):intent=None
                if page==1:
                    dev=next((d for cat in (state[1] or {}).get('categories',[]) for d in cat.get('devices',[]) if d.get('id')==payload['entity']),{})
                    hint=(dev.get('diagnostic') or {}).get('en' if EN else 'de')
                    status=hint or tr('Änderung nicht bestätigt','Change not confirmed')
                    action_notice=(1,status,'warning',now());request_render()
            return
    due=next_due_app()
    if due is not None and (not visible_art_due() or (due==0 and (music_end_window() or (state[0] or {}).get('audio_source')=='radio'))):
        await refresh(due);return
    if music_end_window() and not visible_art_due():return  # leave the short transition window free of long background reads
    if page==0 and view==0 and art_pending and (art_retry_at is None or age(art_retry_at)>=1500) and app_enabled(0) and (config.get('display_mode')!='text' or config.get('led_enabled')):
        art_pending=False;s=state[0] or {};mode=config.get('display_mode','full_cover')
        key=(s.get('cover_reference'),mode)
        if not key[0] or cover_key==key or not own_music(s):return
        try:
            started=now();data=await background_read(fetch_artwork,'music/cover?size='+('presto_large' if mode=='contour_large' else 'presto_full' if mode=='full_cover' else 'presto'))
            # Keep completed artwork while a finger is down; do not download
            # it twice just because a tap overlaps the end of the read.
            while ui_busy and pending is None and not asleep:await asyncio.sleep_ms(12)
            if pending is not None or asleep:
                art_pending=True;return  # newer command/state takes precedence
            if data.get('cover_reference')==s.get('cover_reference')==(state[0] or {}).get('cover_reference') and mode==config.get('display_mode','full_cover') and own_music() and s.get('source')==(state[0] or {}).get('source'):
                if mode=='text' or save_jpeg(data,cover_path):
                    held_track=None;held_since=None
                    cover_key=(s.get('cover_reference'),mode)
                    time_patch_key=None
                    if mode=='full_cover':
                        try:
                            if save_jpeg(data,time_patch_path,'time_patch'):time_patch_key=cover_key
                        except OSError as exc:print('CURNT time patch:',exc)
                    if data.get('palette'):ambient.set_palette(s.get('cover_reference'),data['palette'],now(),time.ticks_diff)
                if cover_key!=key:art_pending=True;art_retry_at=now()
                else:art_retry_at=None;print('CURNT cover ms',age(started),'position',progress_pos(state[0] or {}))
            elif (state[0] or {}).get('cover_reference')==key[0]:art_pending=True;art_retry_at=now()
        except BackgroundInterrupted:art_pending=True;return
        except Exception as exc:art_pending=True;art_retry_at=now();print('CURNT artwork:',exc)
        if page==0:request_render()
        return
    if due is not None:
        await refresh(due);return
    if page==2 and view in (0,1) and print_art_pending and app_enabled(2):
        print_art_pending=False;s=state[2] or {};mode=image_mode
        try:
            pid=safe_id(s.get('_printer_id'));data=await background_read(get,'print/image?printer='+pid+'&mode='+mode)
            while ui_busy and pending is None and not asleep:await asyncio.sleep_ms(12)
            if pending is not None or asleep:print_art_pending=True;return
            if pid==(state[2] or {}).get('_printer_id') and mode==image_mode:print_key=(pid,s.get('job_id'),mode) if save_jpeg(data,print_path) else None
        except BackgroundInterrupted:print_art_pending=True;return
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
    if not force and time.ticks_diff(stamp,last_led)<(40 if pulse else 100) and not any(rgb is None for rgb in led_sent):return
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

# Node-owned inactivity clock, independent of the display standby timeout.
# Only a fresh successful master activity sample may trigger navigation.
def reset_home_idle():
    global home_idle_since,home_idle_sample
    home_idle_since=None;home_idle_sample=None


def home_activity_sample(p,idle):
    global home_idle_since,home_idle_sample,confirmation
    if (p<0 or page!=p or idle is not True or not config_ok or not active_known
            or not network_ready or booting or room_switching or splash_anim is not None
            or reveal_at is not None or ui_busy or pending is not None or command_busy
            or media_start is not None or volume_pending is not None or volume_intent is not None
            or player_intent is not None or intent is not None or room_adjust is not None or takeover_at is not None
            or (state[0] or {}).get('raumfeld_job')=='pending'):
        reset_home_idle();return False
    if home_idle_sample is None or age(home_idle_sample)>HOME_SAMPLE_MAX_MS:
        home_idle_since=now()
    home_idle_sample=now()
    if age(home_idle_since)<HOME_IDLE_MS or age(last_touch)<HOME_IDLE_MS:return False
    # An unconfirmed printer dialog is discarded, never submitted.
    confirmation=None
    select(-1)
    return True


# Local display standby. Touch is swallowed from first contact through release.
def power_tick():
    global asleep
    timeout=config.get('idle_seconds',0)
    if not asleep and not room_switching and timeout and config_ok and active_known and idle_confirmed and not pending and media_start is None and volume_pending is None and volume_intent is None and room_adjust is None and not command_busy and not confirmation and not booting and splash_anim is None and reveal_at is None and age(last_touch)>=timeout*1000:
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
                reset_home_idle();last_touch=now()
                if asleep:wake();swallow=True;drag=False;gesture=False
                if booting:
                    if not down and offline_choice and y>=438 and 120<=x<=360 and not curnt_ota.exists(curnt_ota.JOURNAL):booting=False;render()
                    swallow=True
                if not swallow:
                    if not down:
                        sx=lx=x;sy=ly=y;swiped=False;scrolling=False;scroll_origin=media_offset;drag=button_at(x,y) is None and ring_hit(x,y)
                        gesture=page>=0 and x<home_width() and y<67 and not confirmation and not room_switching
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
                        if not (room_grid() and len(room_devices())>4) and abs(dx)>=45 and abs(dx)>abs(dy)*1.25 and ((sx<75 and dx>0) or (sx>405 and dx<0)):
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
                        room_pick_offset=max(0,min(max(0,len(room_choices(page))-6),room_pick_offset+ (3 if dy<0 else -3)))
                        render();down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if room_page_swipe(sx,sy,lx,ly):
                        down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if not room_picker and page==1 and not room_grid() and active_device()[1].get('mode')!='value' and active_device()[1].get('toggle') and 124<=sx<=356 and 204<=sy<=286 and abs(dx)>=35 and abs(dx)>abs(dy):
                        action='on' if dx>0 else 'off'
                        if active_device()[1].get('state')!=action:room_command(action)
                        down=False;last_touch=now();await asyncio.sleep_ms(12);continue
                    if not room_picker and page>=0 and not confirmation and abs(dx)>=45 and abs(dx)>abs(dy)*1.25 and ((sx<75 and dx>0) or (sx>405 and dx<0)):change_view(1 if dx<0 else -1)
                    elif not room_picker and page==0 and view==0 and media_start is None and media_start_error is None and own_music() and abs(dx)>70 and abs(dx)>abs(dy)*1.25:music_command('next' if dx<0 else 'previous')
                    elif released is not None:
                        if player_touch_index(released) is not None:
                            if player_release(released,sx,sy,lx,ly):tap(sx,sy)
                        elif gfx.contains(released,lx,ly) and abs(dx)<25 and abs(dy)<25:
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
                if action_notice is not None and age(action_notice[3])>=(35000 if action_notice[2]=='progress' else 5000 if action_notice[2]=='warning' else 2400):
                    old_page=action_notice[0];action_notice=None
                    if page==old_page:request_render()
                if player_notice is not None and age(player_notice[1])>=6000:
                    player_notice=None
                    if page==0:request_render()
                if volume_notice is not None and age(volume_notice[1])>=6000:
                    volume_notice=None
                    if page==0:request_render()
                expire_held_track()
                if dirty:dirty=False;render()
                power_tick()
                tick=now()//1000
                if not asleep and not room_picker and not confirmation and tick!=last_local_tick:
                    if page==0 and view==2 and media_category in ('sleep','comfort') and ((state[0] or {}).get('sleep_timer') or {}).get('status')=='running':request_render()
                    elif page==3 and view==0 and (state[3] or {}).get('status')=='running':ring_region(True)
                    elif page==0 and view==0 and active_music() and (state[0] or {}).get('raumfeld_job')!='pending' and takeover_at is None and media_start is None and media_start_error is None:music_tick()
                    last_local_tick=tick
            leds();down=touched;await asyncio.sleep_ms(12)
    finally:
        task.cancel()
        for i in range(7):presto.set_led_rgb(i,0,0,0)


asyncio.run(run())
