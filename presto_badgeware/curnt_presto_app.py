# CURNT Presto — native UI and authenticated app control.
import time, math, gc, asyncio, os
import curnt_ota
VERSION="0.8.3ht1"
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
# A single, theme-independent boot backdrop. The original bitmap had a
# second, visibly darker 125x125 background baked into its centre.
BOOT_BG=d.create_pen(18,18,18)
BOOT_INK=d.create_pen(245,245,245)
def boot_backdrop():
    d.set_pen(BOOT_BG);d.clear()
    d.set_pen(BOOT_INK)
    for rect in ((186,214,12,52),(206,222,12,36),(227,214,12,52),
                 (241,214,53,11),(250,234,35,12),(241,255,53,11)):
        d.rectangle(*rect)
try:
    boot_backdrop();presto.update()
except Exception as exc:
    print("CURNT boot backdrop:",type(exc).__name__)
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


# The persistent shell is drawn in physical display coordinates. Existing app
# controls retain their logical hit rectangles; only the content is projected.
# No additional framebuffer, no uncertain native transform composition.
orbit_content=False
# The inner footer arc starts at y=426. The rectangular app clip must
# end there, not cut through the curved rail. The physical footer owns
# the whole bend, including during partial redraws.
ORBIT_ELBOW_Y=426
ORBIT_X=122;ORBIT_Y=76;ORBIT_W=348;ORBIT_BOTTOM=ORBIT_ELBOW_Y
ORBIT_SX=ORBIT_W/480;ORBIT_SY=(ORBIT_BOTTOM-ORBIT_Y)/(480-76)

def orbit_xy(x,y):
    return round(ORBIT_X+x*ORBIT_SX),round(ORBIT_Y+(y-76)*ORBIT_SY)

def orbit_rect(x,y,w,h):
    a,b=orbit_xy(x,y);c,e=orbit_xy(x+w,y+h)
    return a,b,max(1,c-a),max(1,e-b)

def content_rect(x,y,w,h):
    return orbit_rect(x,y,w,h) if orbit_content else (x,y,w,h)

def content_size(n):
    return max(1,round(n*(min(ORBIT_SX,ORBIT_SY) if slate_theme else ORBIT_SX))) if orbit_content else n

def content_update(x,y,w,h):
    x,y,w,h=content_rect(x,y,w,h)
    if orbit_content:
        r=min(470,x+w);b=min(ORBIT_BOTTOM,y+h);x=max(ORBIT_X,x);y=max(ORBIT_Y,y);w=r-x;h=b-y
    if w>0 and h>0:presto.partial_update(x,y,w,h)

def flush_regions(regions):
    # Adjacent dirty bands become one display transaction if the extra
    # untouched pixels are negligible. No new framebuffer or full redraw.
    regions=list(regions)
    i=0
    while i<len(regions):
        x,y,w,h=regions[i];j=i+1
        while j<len(regions):
            a,b,c,e=regions[j]
            l=min(x,a);t=min(y,b);r=max(x+w,a+c);bottom=max(y+h,b+e)
            pixels=(r-l)*(bottom-t)
            if pixels*100<=105*(w*h+c*e):
                x,y,w,h=l,t,r-l,bottom-t
                regions[i]=(x,y,w,h);regions.pop(j);j=i+1
            else:j+=1
        i+=1
    for rect in regions:presto.partial_update(*rect)
    return len(regions)

def content_draw(fn):
    def draw(*args,**kwargs):
        global orbit_content
        if not console_theme or (page<0 and not room_picker) or orbit_content:return fn(*args,**kwargs)
        orbit_content=True
        d.set_clip(ORBIT_X,ORBIT_Y,ORBIT_W,ORBIT_BOTTOM-ORBIT_Y)
        try:return fn(*args,**kwargs)
        finally:d.remove_clip();orbit_content=False
    return draw

def box(x,y,w,h,pen):
    if w<=0 or h<=0:return
    rect=content_rect(x,y,w,h)
    if slate_theme and pen==BG and w>=100 and h>=24:slate_bg(*rect)
    else:d.set_pen(pen); d.rectangle(*rect)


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

def text(s,x,y,size=22,pen=None,align='left',width=440,control=False):
    if pen is None:pen=FG
    if orbit_content:x,y=orbit_xy(x,y);size=content_size(size);width=content_size(width)
    # y is optical vertical centre, rather than a baseline or top edge.
    s=str(s or '')
    if not s: return
    if velvet_theme:
        # Sora for engraved labels and track titles; mono for numeric readouts.
        if pen==rack_pens[6] and any(c.isdigit() for c in s) and all(c in '0123456789.,: °C%+-–' for c in s):
            if rack_caption(s,x,y,size,pen,width,align):return
    elif rack_theme:
        if pen in (rack_pens[6],rack_pens[8],rack_pens[1]):
            if rack_caption(s,x,y,size,pen,width,align):return
        elif rack_print(s,x,y,size,pen,width,align):return
    d.set_pen(pen)
    if font_ok:
        s,(dx,dy,w,h)=fit_text(s,size,width)
        if not s:return
        vector.set_font_size(size)
        # Actual glyph bounds, including the offset returned by the library.
        vector.text(s,*gfx.text_origin((dx,dy,w,h),x,(gfx.control_text_y(y,size)+round(size*.13) if velvet_theme else gfx.control_text_y(y,size)) if control else y+round(size*.23),align))
    else:
        scale=max(0.5,size/14)
        while len(s)>1 and d.measure_text(s,scale)>width: s=s[:-1]
        w=d.measure_text(s,scale)
        d.text(s,int(x-(w/2 if align=='center' else w if align=='right' else 0)),int(y-size/2),width,scale)


def console_meter(x,y,w,h,ratio,pen,adjustable=False,embedded=False):
    if velvet_theme:
        ratio=max(0,min(1,ratio))
        if not embedded:rack_plate(x-3,y-3,w+6,h+6,True)
        a,b,c,e=content_rect(x,y,w,h)
        n=min(34,max(1,c//9));r=max(1,min(3,e//2,c//n//3))
        for i in range(n):
            cx=a+round((i+.5)*c/n);cy=b+e//2
            velvet_dot(cx,cy,r,i<round(ratio*n))
        if adjustable:
            pos=a+max(2,min(c-2,round(ratio*c)))
            rack_px(pos-1,b-2,2,e+4,rack_pens[8])
        return
    if rack_theme:
        rack_plate(x-3,y-3,w+6,h+6,True);pen=rack_pens[6]
    ratio=max(0,min(1,ratio));n=min(20,max(1,w//9));end=x+w
    for i in range(n):
        l=x+i*w//n;r=x+(i+1)*w//n
        gap=min(3,max(1,(r-l)//5)) if i<n-1 else 0
        cw=r-l-gap
        box(l,y,cw,h,rack_pens[7] if rack_theme else TRACK)
        fill=max(0,min(cw,round((ratio*n-i)*cw)))
        if fill:box(l,y,fill,h,pen)
    if adjustable:
        marker=min(7,w);left=max(x,min(end-marker,x+round(ratio*w)-marker//2))
        box(left,y-2,marker,h+4,rack_pens[8] if rack_theme else COLORS[3])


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
    if orbit_content:x,y=orbit_xy(x,y);r=content_size(r)
    gfx.disc(d,vector,x,y,r,pen)

def arc(value,pen,full=False):
    radius,cy=room_ring() if page==1 else (R,CY)
    if lumen_theme and not orbit_content:
        value=max(0,min(100,int(value)))
        if not value:return
        end=180 if full else 315
        layers=((3,lumen_pens[7]),) if pen==TRACK else ((10,lumen_pens[1]),(6,lumen_pens[2]),(3,lumen_pens[4]))
        for width,ink in layers:
            q=Polygon();d.set_pen(ink)
            # Polygon arc's radius is its outer edge. Keep its centreline stable.
            rad=radius-STROKE//2+width//2
            if full and value==100:q.circle(CX,cy,rad,width)
            else:q.arc(CX,cy,rad,end-(360 if full else 270)*value/100,end,width)
            vector.draw(q)
        if pen!=TRACK:
            x,y=gfx.point(value,full,radius,cy)
            circle(x,y,7,lumen_pens[2]);circle(x,y,4,lumen_pens[4]);circle(x,y,2,lumen_pens[5])
        return
    if not orbit_content:
        gfx.arc(d,vector,value,pen,full,radius,cy);return
    value=max(0,min(100,int(value)))
    if not value:return
    x,y=orbit_xy(CX,cy);radius=content_size(radius);stroke=content_size(STROKE)
    d.set_pen(pen);q=Polygon()
    if full and value==100:q.circle(x,y,radius,stroke)
    else:
        end=180 if full else 315
        q.arc(x,y,radius,end-(360 if full else 270)*value/100,end,stroke)
    vector.draw(q)
    if not(full and value==100):
        for n in (0,value):
            a=math.radians((-90 if full else 135)+(360 if full else 270)*n/100)
            gfx.disc(d,vector,round(x+(radius-stroke/2)*math.cos(a)),round(y+(radius-stroke/2)*math.sin(a)),max(1,stroke//2),pen)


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
pending=None; pending_at=None; confirmation=None; fetch_pending=False; highlighted=-1; reveal_at=None; splash_anim=None
media_items=[]; media_offset=0; media_category=None; media_show=None; media_pending=False
media_cache={}; media_error=''; media_scope=None; media_show_name=''; media_return_offset=0; media_scroll_at=0
MEDIA_TOP=78; MEDIA_BOTTOM=410; MEDIA_ROW=52; MEDIA_TTL=300000
held_track=None; held_since=None
cover_key=None; cover_path='/curnt_presto_cover.tmp'; print_key=None; print_image_revision=0; print_name_offset=0; print_path='/curnt_presto_print.tmp'; image_mode='model'; art_pending=False; print_art_pending=False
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
media_start=None; media_start_ack=None; media_start_error=None; media_start_retry=None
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

def rack_power_kind(kind):
    return kind in ('light','switch')

def room_devices():
    rows=[(cat.get('kind'),dev) for cat in (state[1] or {}).get('categories',[]) for dev in cat.get('devices',[])]
    if not rack_theme:return rows
    power=[row for row in rows if rack_power_kind(row[0])]
    if len(power)<2:return rows
    grouped=[];inserted=False
    for row in rows:
        if rack_power_kind(row[0]):
            if not inserted:grouped.extend(power);inserted=True
        else:grouped.append(row)
    return grouped

def active_device():
    ds=room_devices()
    if room_selected is not None:
        return next((pair for pair in ds if pair[1].get('id')==room_selected),('',{}))
    return ds[0] if ds else ('',{})

def slate_bg(x=0,y=0,w=480,h=480):
    # A uniform neutral-black fascia on the backlit display. No visible
    # steps in near-black gradients or in local redraws.
    if velvet_theme:
        d.set_pen(BG);d.rectangle(x,y,w,h);return
    # Other console skins preserve their original material.
    for i in range(max(0,y//20),min(24,(y+h+19)//20)):
        top=max(y,i*20);bottom=min(y+h,(i+1)*20)
        if bottom>top:
            d.set_pen(slate_bands[i]);d.rectangle(x,top,w,bottom-top)

def rack_px(x,y,w,h,pen):
    if w>0 and h>0:d.set_pen(pen);d.rectangle(x,y,w,h)

def velvet_round(x,y,w,h,r,pen):
    # Raster satin surfaces use no native polygon allocations.
    if w<1 or h<1:return
    r=min(r,w//2,h//2)
    if r<2:rack_px(x,y,w,h,pen);return
    rack_px(x,y+r,w,h-2*r,pen)
    for row in range(r):
        dy=r-row-.5
        inset=max(0,r-int(math.sqrt(max(0,r*r-dy*dy))+.5))
        span=w-2*inset
        rack_px(x+inset,y+row,span,1,pen)
        rack_px(x+inset,y+h-row-1,span,1,pen)

def velvet_surface(x,y,w,h,kind):
    # Physical Presto LCD: flat charcoal materials rather than a gradient
    # made of highly visible bands. The shapes have a single dark edge.
    x,y,w,h=content_rect(x,y,w,h)
    if w<4 or h<4:return
    radius=min(7,w//2,h//2)
    stroke,fill=velvet_materials[kind]
    velvet_round(x,y,w,h,radius,stroke)
    velvet_round(x+1,y+1,w-2,h-2,radius-1,fill)

def velvet_dot(cx,cy,r,on):
    # A permanent dark lens; only its small core is illuminated.
    for radius,pen in ((r+1,rack_pens[10]),(r,velvet_led_pen if on else rack_pens[7])):
        for dy in range(-radius,radius+1):
            half=int(math.sqrt((radius+.45)*(radius+.45)-dy*dy))
            rack_px(cx-half,cy+dy,2*half+1,1,pen)

def velvet_key_progress(x,y,w,h,done,total):
    # A short bank of lenses on the executing key; no synthetic progress.
    n=6
    lit=min(n,max(0,int(done*n/max(1,total))))
    for i in range(n):
        cx=x+w//2+(2*i-n+1)*6
        px,_,_,_=content_rect(cx,y,1,1)
        ly=key_geometry((x,y,w,h),True)[6]
        velvet_dot(px,ly,VELVET_KEY_LENS_RADIUS,i<lit)

def rack_plate(x,y,w,h,dark=False):
    # Device-pixel bevel: pressed-in glass vs raised aluminium key. The
    # edge is not transformed vertically, even on compressed content.
    if velvet_theme:
        velvet_surface(x,y,w,h,'glass' if dark else 'key');return
    x,y,w,h=content_rect(x,y,w,h)
    if w<7 or h<7:return
    p=rack_pens
    # Velvet is dispatched before projection; it never uses the Rack bevel.

    rack_px(x,y,w,h,p[10] if dark else p[11])
    rack_px(x+1,y+1,w-2,h-2,p[11] if dark else p[1])
    rack_px(x+2,y+2,w-4,h-4,p[4] if dark else p[9])
    rack_px(x+2,y+h-3,w-4,2,p[12] if dark else p[11])
    rack_px(x+w-3,y+2,2,h-4,p[12] if dark else p[11])
    # Matte glass has a narrow optical highlight, not a hard half-height seam.
    if dark:
        rack_px(x+3,y+3,w-6,h-6,p[4])
        rack_px(x+3,y+3,w-6,1,p[15])
    else:
        inner=h-5;top=max(1,inner//3)
        rack_px(x+2,y+2,w-5,top,p[14])
        rack_px(x+2,y+2+top,w-5,inner-top,p[9])
        rack_px(x+2,y+h-5,w-5,2,p[2])

def rack_module(x,y,w,h):
    if velvet_theme:
        velvet_surface(x,y,w,h,'group');return
    x,y,w,h=content_rect(x,y,w,h)
    if w<4 or h<4:return
    p=rack_pens
    rack_px(x,y,w,h,p[12]);rack_px(x+1,y+1,w-2,h-2,p[3])
    rack_px(x+1,y+1,w-2,1,p[9]);rack_px(x+1,y+h-2,w-2,1,p[13])

def rack_lamp(x,y,w,h,on):
    # Every lamp has a permanent lens and border in both states.
    x,y,w,h=content_rect(x,y,w,h)
    if velvet_theme:
        velvet_dot(x+w//2,y+h//2,max(2,min(3,h//2)),on);return
    rack_px(x,y,w,h,rack_pens[10])
    rack_px(x+1,y+1,w-2,h-2,rack_pens[6] if on else rack_pens[7])

# Key-face geometry is calculated once in physical LCD pixels. Neither
# label placement nor LED diameter depends on the logical content scale.
VELVET_KEY_LENS_RADIUS=3
VELVET_KEY_LENS_INSET=13
def key_geometry(rect,indicator=False):
    x,y,w,h=content_rect(*rect)
    cx=x+w//2
    if not indicator:return x,y,w,h,cx,y+h/2,None
    if velvet_theme:
        ly=y+h-VELVET_KEY_LENS_INSET
        lens_top=ly-VELVET_KEY_LENS_RADIUS-1
    else:
        ly=y+h-10
        lens_top=ly-3
    return x,y,w,h,cx,(y+1+lens_top)/2,ly

def key_lens(rect,on):
    x,y,w,h,cx,cy,ly=key_geometry(rect,True)
    if velvet_theme:velvet_dot(cx,ly,VELVET_KEY_LENS_RADIUS,on)
    else:
        rack_px(cx-11,ly-3,22,6,rack_pens[10])
        rack_px(cx-10,ly-2,20,4,rack_pens[6] if on else rack_pens[7])

def key_label(rect,label,size=20,indicator=False,pen=None,physical_size=False):
    x,y,w,h,cx,cy,ly=key_geometry(rect,indicator)
    pen=FG if pen is None else pen
    size=size if physical_size else content_size(size)
    available_h=(2*(cy-y-1) if indicator else h-2)-4
    value=str(label or '')
    table=SORA_KEY_GLYPHS if velvet_theme else ORBIT_GLYPHS
    if not velvet_theme:value=orbit_upper(value).replace('–','-').replace('—','-')
    if value and all(c in table for c in value):
        raster_fitted(table,value,cx,cy,size,pen,w-10,max(8,available_h),'center',0 if velvet_theme else 30)
    elif value:
        # Rare unsupported text retains the licensed native font.
        # The exact standard key labels always take the measured raster path.
        if orbit_content:
            bx,by=orbit_content_point(cx,cy);text(value,bx,by,size,pen,'center',max(8,rect[2]-10),True)
        else:text(value,cx,cy,size,pen,'center',w-10,True)

def rack_key(x,y,w,h,active=False,indicator=False):
    rack_plate(x,y,w,h)
    if active or indicator:key_lens((x,y,w,h),active)

def rack_rule(x,y,w):
    box(x,y,w,1,rack_pens[12])
    if not velvet_theme:box(x,y+1,w,1,rack_pens[9])

def slate_card(x,y,w,h,pen=None,selected=False):
    if rack_theme:rack_key(x,y,w,h,selected);return
    rounded_box(x,y,w,h,slate_edge if not selected else (pen if pen is not None else COLORS[1]),12)
    rounded_box(x+1,y+1,w-2,h-2,PANEL if not selected else FRAME_PRESS[page if page>=0 else 0],11)

def clear():
    global orbit_frame_key,orbit_player_key,orbit_print_key,orbit_room_key
    orbit_frame_key=None;orbit_player_key=None;orbit_print_key=None;orbit_room_key=None;d.set_pen(BG);d.clear()
    if slate_theme:slate_bg()

def polygon(points,pen):
    q=Polygon();q.path(*[orbit_xy(x,y) if orbit_content else (round(x),round(y)) for x,y in points]);d.set_pen(pen);vector.draw(q)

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
# Only the screen palette changes: RGB remains the physical LED palette.
custom_theme=False
console_theme=False
lumen_theme=False
slate_theme=False
rack_theme=False
velvet_theme=False
velvet_led_pen=None
velvet_materials=None
rack_pens=None
slate_bands=None
slate_edge=None
lumen_pens=None
lumen_fades=None
_standard_palette=(BG,FG,MUTED,TRACK,PANEL,COLORS,MENU_FILL,MENU_FOCUS,FRAME_FILL,FRAME_PRESS)
_theme_spec=None
theme_render_error=False
def apply_visual_theme(value):
    global custom_theme,console_theme,lumen_theme,slate_theme,rack_theme,velvet_theme,velvet_led_pen,velvet_materials,rack_pens,slate_bands,slate_edge,ORBIT_X,ORBIT_W,ORBIT_Y,ORBIT_BOTTOM,ORBIT_SX,ORBIT_SY,lumen_pens,lumen_fades,_theme_spec,BG,FG,MUTED,TRACK,PANEL,COLORS,MENU_FILL,MENU_FOCUS,FRAME_FILL,FRAME_PRESS
    global cover_key,art_pending,time_patch_key,orbit_frame_key,theme_render_error
    if value==_theme_spec:return
    theme_render_error=False
    previous_console=console_theme;previous_slate=slate_theme;previous_rack=rack_theme;previous_velvet=velvet_theme
    palette=_standard_palette
    enabled=False
    # Velvet has its own layout token on the wire. Retain the old console/id
    # pair for a newer Presto talking to an older Master.
    if isinstance(value,dict) and value.get('format')==1 and (value.get('layout') in ('segmented','console') or (value.get('layout')=='velvet' and value.get('id')=='velvet')):
        try:
            def rgb(hexcolor):
                if not isinstance(hexcolor,str) or len(hexcolor)!=7 or hexcolor[0]!='#':raise ValueError('color')
                return tuple(int(hexcolor[i:i+2],16) for i in (1,3,5))
            colors=value['palette'];accents=value['accents']
            base=[d.create_pen(*rgb(colors[k])) for k in ('background','foreground','muted','track','panel')]
            hues=[rgb(accents[k]) for k in ('music','room','print','timer','av')]
            bg=rgb(colors['background'])
            accent=[d.create_pen(*c) for c in hues]
            def mix(c,amount):return tuple(round(a+(b-a)*amount) for a,b in zip(bg,c))
            fills=[d.create_pen(*mix(c,.20)) for c in hues]
            focus=[d.create_pen(*mix(c,.38)) for c in hues]
            frames=[d.create_pen(*mix(c,.06)) for c in hues]
            pressed=[d.create_pen(*mix(c,.23)) for c in hues]
            palette=tuple(base+[accent,fills,focus,frames,pressed]);enabled=True
        except (ValueError,TypeError,KeyError):pass
    BG,FG,MUTED,TRACK,PANEL,COLORS,MENU_FILL,MENU_FOCUS,FRAME_FILL,FRAME_PRESS=palette
    custom_theme=enabled
    velvet_theme=enabled and value.get("id")=="velvet"
    # Presto-specific material correction: preserve user-set brightness and
    # shared Android palette, but use darker neutral pens on this LCD.
    if velvet_theme:
        BG=d.create_pen(12,13,15);PANEL=d.create_pen(20,21,23);TRACK=d.create_pen(29,30,32)
    rack_theme=enabled and value.get("id") in ("rack","lumen","velvet")
    slate_theme=enabled and value.get("id") in ("slate","rack","lumen","velvet")
    console_theme=enabled and value.get("layout") in ("console","velvet")
    if previous_velvet!=velvet_theme: rack_pens=None
    if previous_slate!=slate_theme or previous_rack!=rack_theme or previous_velvet!=velvet_theme: slate_bands=None
    if slate_theme:
        ORBIT_X,ORBIT_Y,ORBIT_W,ORBIT_BOTTOM,ORBIT_SY=10,76,460,420,.85
        if slate_bands is None or previous_rack!=rack_theme or previous_velvet!=velvet_theme:
            top,bottom=((12,13,15),(12,13,15)) if velvet_theme else ((214,221,218),(185,195,191)) if rack_theme else ((34,58,78),(11,23,32))
            slate_bands=tuple(d.create_pen(*(round(a+(b-a)*i/23) for a,b in zip(top,bottom))) for i in range(24))
            slate_edge=d.create_pen(58,80,97)
        if velvet_theme:
            if rack_pens is None or not previous_velvet:
                rack_pens=tuple(d.create_pen(*c) for c in ((27,28,30),(224,226,233),(17,18,20),(20,21,23),(6,7,9),(16,17,19),(229,231,236),(49,52,55),(169,174,185),(25,26,28),(5,6,8),(20,21,23),(28,29,31),(16,17,19),(27,28,30),(9,10,12),(180,184,194)))
                velvet_materials={
                    'group':(d.create_pen(22,23,25),rack_pens[3]),
                    'glass':(d.create_pen(23,24,26),rack_pens[4]),
                    'key':(d.create_pen(8,9,11),rack_pens[14]),
                    'pressed':(d.create_pen(8,9,11),rack_pens[5]),
                }
            try:velvet_led_pen=d.create_pen(*rgb(value.get('led_color','#D3D8FF')))
            except (TypeError,ValueError):velvet_led_pen=d.create_pen(211,216,255)
        elif rack_theme and (rack_pens is None or previous_velvet):rack_pens=tuple(d.create_pen(*c) for c in ((111,120,117),(254,255,252),(183,191,187),(220,225,222),(20,25,26),(31,37,37),(255,149,72),(68,78,76),(255,211,172),(236,240,236),(8,12,12),(104,114,110),(151,162,158),(205,212,208),(246,247,243),(43,51,50),(178,83,37)))
        if rack_theme:slate_edge=rack_pens[0]
    else:ORBIT_X,ORBIT_Y,ORBIT_W,ORBIT_BOTTOM,ORBIT_SY=122,76,348,ORBIT_ELBOW_Y,(ORBIT_ELBOW_Y-76)/(480-76)
    ORBIT_SX=ORBIT_W/480
    if previous_console!=console_theme or previous_slate!=slate_theme or previous_rack!=rack_theme or previous_velvet!=velvet_theme:
        rounded_shapes.clear();text_cache.clear()
        orbit_caption_cache.clear();orbit_shell_caption_cache.clear();rack_caption_cache.clear()
        speaker_cache.clear()
        gc.collect()
    orbit_frame_key=None
    vector.set_antialiasing(ANTIALIAS_BEST)
    lumen_theme=False
    if lumen_theme and lumen_pens is None:
        # Cached concrete RGB pens: no alpha/blurring, no extra runtime timer.
        lumen_pens=tuple(d.create_pen(*c) for c in ((18,17,16),(40,30,23),(72,49,32),(132,98,68),(216,177,138),(242,218,189),(101,83,68),(54,42,32),(74,34,32),(191,91,88)))
        bg=(18,17,16)
        lumen_fades={pen:tuple(d.create_pen(*(round(a+(b-a)*((15-i)/15)**1.5) for a,b in zip(bg,rgb))) for i in range(16)) for pen,rgb in ((1,(40,30,23)),(2,(72,49,32)),(4,(216,177,138)),(6,(101,83,68)),(9,(191,91,88)))}
    _theme_spec=value
    if previous_console!=console_theme or previous_slate!=slate_theme or previous_rack!=rack_theme or previous_velvet!=velvet_theme:
        cover_key=None;time_patch_key=None;art_pending=bool((state[0] or {}).get("cover_reference"))

frame_cache={}; hit_regions=[]; button_surfaces={}; pressed_rect=None

rounded_shapes={}
def rounded_box(x,y,w,h,pen,r=10):
    x,y,w,h=content_rect(x,y,w,h);r=content_size(r)
    r=max(0,min(r,w//2,h//2))
    if r<2:d.set_pen(pen);d.rectangle(x,y,w,h);return
    if slate_theme and not rack_theme:
        # Keep SLATE's rounded silhouette without allocating native vector
        # paths for each panel. Fill symmetric horizontal pixel runs.
        d.set_pen(pen)
        if h>2*r:d.rectangle(x,y+r,w,h-2*r)
        for row in range(r):
            dy=r-row-.5
            inset=max(0,r-int(math.sqrt(max(0,r*r-dy*dy))+.5))
            span=w-2*inset
            if span>0:
                d.rectangle(x+inset,y+row,span,1)
                d.rectangle(x+inset,y+h-row-1,span,1)
        return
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
    OrbitPresentation.control_frame(x,y,w,h,pen,app,enabled,selected) if console_theme else rounded_box(x,y,w,h,pen,min(h//2,22) if custom_theme else 10)
    if lumen_theme and enabled:
        q=Polygon();rr=min(22,h//2,w//2);q.rectangle(x+1,y+1,w-2,h-2,(rr,rr,rr,rr),2)
        d.set_pen(COLORS[app] if selected else lumen_pens[6]);vector.draw(q)
    if custom_theme and not console_theme and not lumen_theme and enabled and w>=76 and h>=28:
        rounded_box(x+5,y+7,4,h-14,COLORS[app],2)
    return rect

def y_is_header(rect):return rect[1]==0 and rect[3]==66

@content_draw
def press_feedback(rect,pressed):
    global orbit_player_key,orbit_print_key,orbit_room_key
    if rect is None or asleep or page<0:return
    if y_is_header(rect):return  # never paint a solid marker over a full-cover header
    if page==0 and view==0 and rect==radio_heart_rect():return  # preserve artwork beneath the icon
    x,y,w,h=rect
    if page==0 and view==2 and media_category is None and rect in MODE_RECTS:
        mode_button(MODE_RECTS.index(rect),state[0] or {},False,pressed);content_update(*rect);return
    i=player_touch_index(rect)
    if i is not None:
        player_button(i,player_playing(state[0] or {}),False,pressed,radio=(state[0] or {}).get('audio_source')=='radio')
        content_update(x,y,w,h);return
    if page==1 and rect==(124,204,232,82) and not room_grid():
        # The switch knob itself is the feedback, not a rectangular outline.
        on=active_device()[1].get('state')=='on'
        circle(312 if on else 168,245,32,COLORS[1] if pressed and not on else MUTED if pressed else FG)
        content_update(124,204,232,82);return
    # Inset marker stays inside rounded corners; restore the actual surface.
    yy=y+h-2 if console_theme and page==1 and room_grid() and rect in room_card_targets else y+h-8
    if w<32 or yy<0 or yy>=480:return
    if page==0 and view==2 and media_category is not None and MEDIA_TOP<=y<MEDIA_BOTTOM and yy>=MEDIA_BOTTOM-2:return
    list_row=page==0 and view==2 and MEDIA_TOP<=y<MEDIA_BOTTOM
    card_row=room_grid() and y<425
    base=button_surfaces.get(rect,BG if list_row else PANEL if card_row else BG)
    if velvet_theme:
        # Never draw a temporary bright rule across an entire dark row.
        # Release re-renders the affected screen with canonical materials.
        if pressed:
            box(x+w//2-10,yy-2,20,2,MUTED);content_update(x+w//2-10,yy-2,20,2)
        else:
            orbit_player_key=None;orbit_print_key=None;orbit_room_key=None
            request_render()
        return
    box(x+14,yy,w-28,2,(BG if console_theme and base==COLORS[page] else COLORS[page]) if pressed else base);content_update(x+14,yy,w-28,2)

def player_touch_index(rect):
    if rect is None or page!=0 or view!=0 or room_picker or confirmation or not own_music():return None
    return next((i for i in range(5) if rect==player_rect(i)),None)

def button_at(x,y):
    # The canonical rectangles are still used for drawing and feedback. Only
    # hit testing uses the larger, non-overlapping five-column touch band.
    if page==0 and view==0 and not room_picker and not confirmation and own_music() and 0<=x<480:
        if velvet_theme:
            # Touch gaps belong to the nearest key, not the next row.
            if player_rect(0)[1]<=y<player_rect(0)[1]+player_rect(0)[3]:
                for i in range(5):
                    a,b,w,h=player_rect(i)
                    if a-2<=x<a+w+3 and (a,b,w,h) in hit_regions:return (a,b,w,h)
        elif rack_theme:
            for i in range(5):
                a,b,w,h=player_rect(i)
                if a-2<=x<a+w+3 and b<=y<b+h and (a,b,w,h) in hit_regions:return (a,b,w,h)
        elif 416<=y<480:
            i=min(4,x//96);rect=player_rect(i)
            if rect in hit_regions:return rect
    return next((r for r in hit_regions if gfx.contains(r,x,y)),None)

def player_release(rect,sx,sy,x,y):
    i=player_touch_index(rect)
    if i is None or abs(x-sx)>=25 or abs(y-sy)>=25:return False
    current=button_at(x,y)
    # Never activate the neighbouring button on release. Small drift into the
    # margin above the control band is allowed; dispatch uses the original hit.
    if rack_theme:
        a,b,w,h=rect
        return current==rect or (current is None and a<=x<a+w and b-8<=y<b+h)
    return current==rect or (current is None and 96*i<=x<96*(i+1) and 408<=y<480)


def btn(label,x,y,w,h,pen=None,enabled=True,selected=False,indicator=False):
    if pen is None:pen=FG
    if rack_theme:
        rect=(x,y,w,h);primary=enabled and (selected or pen==COLORS[page if page>=0 else 1])
        rack_key(x,y,w,h,selected,indicator)
        if enabled:hit_regions.append(rect);button_surfaces[rect]=PANEL
        key_label(rect,label,20,selected or indicator,FG if enabled else MUTED)
        return
    if slate_theme:
        rect=(x,y,w,h)
        accent=COLORS[page if page>=0 else 1]
        primary=enabled and pen==accent
        if primary:rounded_box(x,y,w,h,accent,10)
        else:slate_card(x,y,w,h,accent,selected)
        if enabled:hit_regions.append(rect);button_surfaces[rect]=accent if primary else PANEL
        text(label,x+w//2,y+h//2,23 if h>=42 else 19,BG if primary else FG if enabled else MUTED,'center',w-14,True)
        return
    frame(x,y,w,h,enabled,selected)
    if console_theme and enabled:
        OrbitPresentation.button(label,x,y,w,h);return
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


home_climate_sample=None
home_climate_fetch=None

def home_readings():
    if not app_enabled(1):return {}
    rid=config.get('room_id','')
    current=state[1] or {}
    if current.get('_room_id')==rid:return current.get('room_status') or {}
    if home_climate_sample is not None and home_climate_sample[0]==rid:return home_climate_sample[1]
    return {}

def separate_home_read():
    return console_theme and page<0 and not room_picker and not intent and config.get('room_id','')!=control_room_id()

def control_room_id():
    choices=config.get('rooms',[])
    if room_override is not None and any(r.get('id')==room_override for r in choices):return room_override
    return config.get('room_id','') if console_theme else config.get('default_room_id',config.get('room_id',''))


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
    if page==2:return tr('Dateiname','Filename') if view==3 and console_theme else tr('Druckaktionen','Print actions') if view==2 else tr('Druckvorschau','Print preview') if view==1 else (state[2] or {}).get('printer_name') or (tr('Drucker','Printer') if console_theme else room)
    if page==3:
        if view==1:return tr('Vorlage auswählen','Choose preset')
        if (state[3] or {}).get('status')=='running':return tr('Restzeit','Remaining')
        if (state[3] or {}).get('status') in ('alarm','firing'):return tr('Alarm','Alarm')
        return selected_room_name(3) or tr('Gongziel fehlt','Chime output missing') if room_choices(3) else tr('Einstellen','Set time')
    if page==4:return room or tr('Raum wählen','Choose room')
    return room


def room_header_available():
    if current_notice() or room_picker or confirmation or room_switching:return False
    if console_theme and page<0:return len(room_choices(page))>1
    if console_theme and page==0:return len(room_choices(0))>1 and not media_start and not media_start_error
    if page==4:return bool(room_choices(4)) and (not config.get('room_id') or len(room_choices(4))>1)
    if page==1:return not room_detail and len(room_choices(1))>1
    if page==3:return view==0 and state[3] is not None and (state[3] or {}).get('status') not in ('running','alarm','firing') and (len(room_choices(3))>1 or bool(timer_room))
    return bool(config.get('room_name')) and context_title()==config.get('room_name') and len(config.get('rooms',[]))>1 if page in (0,4) else False


def home_width():
    if console_theme and page>=0:return 142
    vector.set_font_size(28)
    return min(240,max(150,78+round(vector.measure_text(NAMES[page],0,0)[2])+10)) if page>=0 else 0

def smooth_path(key,points,pen):
    q=rounded_shapes.get(key)
    if q is None:
        q=Polygon();q.path(*[(round(x*8),round(y*8)) for x,y in points])
        if len(rounded_shapes)>=64:rounded_shapes.clear()
        rounded_shapes[key]=q
    d.set_pen(pen);vector.set_transform(orbit_caption_transform)
    try:vector.draw(q)
    finally:vector.set_transform(orbit_caption_identity)

def quarter_points(cx,cy,r,start,end):
    n=max(1,math.ceil(r/2))
    return [(cx+r*math.cos(math.radians(start+(end-start)*i/n)),cy+r*math.sin(math.radians(start+(end-start)*i/n))) for i in range(n+1)]

def console_block(x,y,w,h,pen,corners):
    if rack_theme:rack_key(x,y,w,h,pen==COLORS[page if page>=0 else 0]);return
    if slate_theme and any(corners):rounded_box(x,y,w,h,pen,10);return
    x,y,w,h=content_rect(x,y,w,h);corners=tuple(content_size(v) if v else 0 for v in corners)
    if not any(corners):
        d.set_pen(pen);d.rectangle(x,y,w,h);return
    tl,trr,br,bl=corners
    f=min(1,w/max(1,tl+trr,bl+br),h/max(1,tl+bl,trr+br))
    tl,trr,br,bl=[v*f for v in corners]
    corners=(tl,trr,br,bl);key=('smooth',x,y,w,h,corners)
    pts=[]
    for cx,cy,r,start in ((x+tl,y+tl,tl,180),(x+w-trr,y+trr,trr,270),(x+w-br,y+h-br,br,0),(x+bl,y+h-bl,bl,90)):
        pts.extend(quarter_points(cx,cy,r,start,start+90) if r else [(cx,cy)])
    smooth_path(key,pts,pen)

def console_elbow(top,pen):
    # One continuous contour, including the concave inner bend.
    if top:
        pts=[(42,8),(142,8),(142,40)]+quarter_points(142,68,28,270,180)+[(114,72),(10,72)]+quarter_points(42,40,32,180,270)
    else:
        pts=[(10,422),(114,422),(114,ORBIT_ELBOW_Y)]+quarter_points(142,ORBIT_ELBOW_Y,28,180,90)+[(142,470),(45,470)]+quarter_points(45,435,35,90,180)
    smooth_path(('elbow',top),pts,pen)

def console_header():
    OrbitPresentation.header()


def header(divider=True):
    # Home hit area includes the label, while the room target starts after it.
    if console_theme:console_header();return
    header_logo()
    name=NAMES[page];context=tr('Raum auswählen','Choose room') if room_picker else context_title();size=28
    right=438 if room_header_available() else 464
    if room_header_available():
        # One antialiased vector contour, not three stacked rectangles.
        polygon(((446,33),(448,31),(452,35),(456,31),(458,33),(452,39)),COLORS[page]);hit_regions.append((home_width(),0,480-home_width(),66))
    text(name,78,36,size,FG,'left',170,True)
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
    if lumen_theme:
        box(16,72,448,1,lumen_pens[6])
    elif custom_theme:
        rounded_box(16,67,86,5,COLORS[page],2)
        rounded_box(108,67,280,5,COLORS[4],2)
        rounded_box(394,67,70,5,COLORS[1],2)
    elif divider:box(16,72,448,1,TRACK)

def current_notice():
    if not wlan.isconnected():return (tr('WLAN nicht verbunden','Wi-Fi disconnected'),tr('Verbindung wird aufgebaut …','Reconnecting …'),'warning')
    if not network_ready:return (tr('Master nicht erreichbar','Master unavailable'),tr('Verbindung wird aufgebaut …','Reconnecting …'),'warning')
    if page==0 and volume_notice is not None and age(volume_notice[1])<6000:return (volume_notice[0],'','warning')
    if page==0 and player_notice is not None and age(player_notice[1])<6000:return (player_notice[0],'','warning')
    if page==0 and (state[0] or {}).get('raumfeld_job')=='failed':return (tr('Gruppenwechsel fehlgeschlagen','Group change failed'),'','warning')
    if status:return (status,'','warning')
    if theme_render_error:return (tr('Design nicht darstellbar','Theme could not render'),tr('Standardansicht aktiv','Standard view active'),'warning')
    if action_notice is not None and action_notice[0]==page and age(action_notice[3])<(35000 if action_notice[2]=='progress' else 5000 if action_notice[2]=='warning' else 2400):
        return (action_notice[1],'',action_notice[2])
    return None

NOTICE_BG=d.create_pen(30,33,38); NOTICE_WARN=d.create_pen(242,178,75)
def notice_panel(message,detail='',kind='warning',rect=(76,6,388,60),embedded=False):
    x,y,w,h=rect; accent=NOTICE_WARN if kind=='warning' else COLORS[page] if page>=0 else FG
    if rack_theme:
        if not embedded:rack_plate(x,y,w,h,True)
        accent=rack_pens[6] if kind!='success' else rack_pens[8]
    else:rounded_box(x,y,w,h,NOTICE_BG,10)
    cx=x+22;cy=y+h//2
    if kind=='warning':
        outline(((cx,cy-11),(cx-11,cy+9),(cx+11,cy+9),(cx,cy-11)),accent,2)
        line(cx,cy-4,cx,cy+2,accent,2);circle(cx,cy+6,1,accent)
    elif kind=='success':
        outline(((cx-9,cy),(cx-3,cy+6),(cx+10,cy-7)),accent,3)
    else:
        ax,ay=orbit_xy(cx,cy) if orbit_content else (cx,cy)
        q=Polygon();q.arc(ax,ay,content_size(11),30,300,content_size(3));d.set_pen(accent);vector.draw(q)
    size=20 if w>=380 else 19
    vector.set_font_size(size)
    if not detail and vector.measure_text(message,0,0)[2]>w-58:
        size=17;vector.set_font_size(size)
        if vector.measure_text(message,0,0)[2]>w-58:
            cuts=[i for i in range(1,len(message)) if message[i]==' ' and vector.measure_text(message[:i],0,0)[2]<=w-58 and vector.measure_text(message[i+1:],0,0)[2]<=w-58]
            if cuts:
                cut=min(cuts,key=lambda i:abs(i-len(message)/2));message,detail=message[:cut],message[cut+1:]
    text(message,x+42,cy-11 if detail else cy,size,rack_pens[6] if rack_theme else FG,'left',w-52,True)
    if detail:text(detail,x+42,cy+12,15,rack_pens[8] if rack_theme else MUTED,'left',w-52,True)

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

def console_menu_apps():
    return [app for app in range(5) if app_enabled(app)]

def console_menu_rect(i):
    return OrbitPresentation.launcher_rect(i)

def quadrant(x,y):
    if slate_theme:
        for i,app in enumerate(console_menu_apps()):
            a,b,w,h=SlatePresentation.home_rect(i)
            if a<=x<a+w and b<=y<b+h:return app
        return -1
    if console_theme:
        for i,app in enumerate(console_menu_apps()):
            a,b,w,h=console_menu_rect(i)
            if a<=x<a+w and b<=y<b+h:return app if app_enabled(app) else -1
        return -1
    if (x-240)**2+(y-240)**2<74**2 or (x-240)**2+(y-240)**2>210**2: return -1
    return menu_slots()[(0 if x<240 else 1) if y<240 else (3 if x<240 else 2)]

def draw_menu_quadrant(i,fraction=1):
    x,y=MENU_CENTERS[i];radius=max(75,round(74+128*fraction));inner=74
    angle=MENU_ANGLES[i];lift=0
    a=math.radians(90-angle);dx=round(lift*math.cos(a));dy=round(lift*math.sin(a))
    q,edge=menu_shape(i,dx,dy,radius,inner)
    app=menu_slots()[i]
    d.set_pen((FRAME_PRESS[app] if highlighted==app else BG) if lumen_theme else MENU_FOCUS[app] if app_enabled(app) and highlighted==app else MENU_FILL[app] if app_enabled(app) else PANEL);vector.draw(q)
    if radius>10:
        d.set_pen(COLORS[app] if app_enabled(app) else TRACK);vector.draw(edge)
    if fraction>=.78:
        ix=round(240+(x-240)*.97)+dx;iy=round(240+(y-240)*.97)+dy
        icon(app,ix,iy-(12 if custom_theme else 0),COLORS[app] if app_enabled(app) else MUTED)
        if custom_theme and app_enabled(app):
            text(NAMES[app],ix,iy+34,19,COLORS[app],'center',116,True)

def console_icon(app,x,y,pen):
    # Smaller glyphs for the 59-pixel rows; all paths fit their black recess.
    if app==0:
        q=Polygon();q.circle(x,y,18,3);d.set_pen(pen);vector.draw(q);circle(x,y,3,pen)
        joined_path(((x-11,y-8),(x-7,y-12)),pen,3)
    elif app==1:
        joined_path(((x-18,y-2),(x,y-17),(x+18,y-2),(x+13,y-2),(x+13,y+15),(x+4,y+15),(x+4,y+5),(x-4,y+5),(x-4,y+15),(x-13,y+15),(x-13,y-2),(x-18,y-2)),pen,3)
    elif app==2:
        q=Polygon();q.rectangle(x-17,y-17,34,34,(3,3,3,3),3);d.set_pen(pen);vector.draw(q)
        joined_path(((x-12,y-8),(x+12,y-8)),pen,3);polygon(((x-5,y-7),(x+5,y-7),(x,y+3)),pen)
        joined_path(((x-12,y+9),(x+12,y+9)),pen,3)
    elif app==4:
        q=Polygon();q.rectangle(x-18,y-14,36,25,(3,3,3,3),3);d.set_pen(pen);vector.draw(q)
        polygon(((x-4,y-8),(x-4,y+5),(x+7,y-2)),pen)
        joined_path(((x,y+11),(x,y+17)),pen,3);joined_path(((x-11,y+17),(x+11,y+17)),pen,3)
    else:
        q=Polygon();q.circle(x,y+3,16,3);d.set_pen(pen);vector.draw(q)
        joined_path(((x,y-13),(x,y-19)),pen,3);joined_path(((x-5,y-19),(x+5,y-19)),pen,3)
        joined_path(((x,y-7),(x,y+3),(x+8,y+7)),pen,3)

def console_menu():
    OrbitPresentation.launcher()


def menu(fraction=1):
    if console_theme:console_menu();return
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
    if console_theme:
        # HOME hover updates only the affected rail cells.
        OrbitPresentation.highlight();return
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
    boot_backdrop()
    label=boot_message or tr('WLAN wird verbunden ...','Connecting Wi-Fi ...')
    text(label,240,414,17,MUTED,'center',430)
    if offline_choice and not curnt_ota.exists(curnt_ota.JOURNAL):btn(tr('Offline fortfahren','Continue offline'),120,438,240,35)
    presto.update()

def boot_logo_effect():
    # Tiny local effect only: no JPEG/PNG sequence, no full-frame redraw loop.
    # Use the known native graphics primitives. A slow first frame skips the rest.
    start=now();rack_px(160,160,160,160,BOOT_BG);rack_px(0,400,480,80,BOOT_BG)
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

def artwork_size(mode):
    if velvet_theme and mode=='full_cover':return 'presto_velvet_full'
    return 'presto_clean' if console_theme else 'presto_large' if mode=='contour_large' else 'presto_full' if mode=='full_cover' else 'presto'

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
    if orbit_content:
        if path==print_path:
            w=160 if half else 320;x=ORBIT_X+(ORBIT_W-w)//2;y=ORBIT_Y
        else:
            x,y=orbit_xy(x,y)
    return jpeg_native(path,x,y,half)

def jpeg_native(path,x,y,half=False):
    global orbit_art_failed
    try:
        import jpegdec
        j=jpegdec.JPEG(d);j.open_file(path);j.decode(x,y,jpegdec.JPEG_SCALE_HALF if half else jpegdec.JPEG_SCALE_FULL);return True
    except Exception as exc:
        orbit_art_failed=True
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
    if orbit_content:x,y=orbit_xy(x,y)
    key=(x,y,orbit_content)
    if key in speaker_cache:return speaker_cache[key]
    q=Polygon()
    for pts in (((-18,-6),(-10,-6),(-1,-14),(-1,14),(-10,6),(-18,6)),((-15,-3),(-9,-3),(-4,-8),(-4,8),(-9,3),(-15,3))):
        q.path(*[(x+int(dx*ORBIT_SX),y+int(dy*ORBIT_SX)) if orbit_content else (x+dx,y+dy) for dx,dy in pts])
    shapes=[q]
    for radius in (10,18):
        radius=content_size(radius);q=Polygon();q.arc(x-2,y,radius,43,137,content_size(3));shapes.append(q)
        for angle in (-47,47):
            a=math.radians(angle);q=Polygon();q.circle(round(x-2+(radius-1.5)*math.cos(a)),round(y+(radius-1.5)*math.sin(a)),content_size(2));shapes.append(q)
    speaker_cache[key]=shapes;return shapes

def player_hourglass(x,y,pen):
    # The upper and lower chambers meet at the waist. Flat, balanced caps,
    # native vector fill and no overlaid paths/segments.
    pts=((-10,-12),(10,-12),(10,-9),(8,-9),(7,-5),(2,0),
         (7,5),(8,9),(10,9),(10,12),(-10,12),(-10,9),
         (-8,9),(-7,5),(-2,0),(-7,-5),(-8,-9),(-10,-9))
    polygon(tuple((x+px,y+py) for px,py in pts),pen)

def player_button(i,playing,register=True,pressed=False,radio=False):
    rect=player_rect(i);a,b,w,h=rect
    x=a+w//2;y=b+h//2;p=player_feedback()
    active=p is not None and i=={'previous':1,'play':2,'pause':2,'next':3}.get(p[0],-1)
    if register:hit_regions.append(rect)
    pen=COLORS[0] if pressed else FG
    if velvet_theme:
        rack_px(*content_rect(*rect),rack_pens[2])
        velvet_surface(*rect,'pressed' if pressed else 'key')
        has_lens=i==2 or active
        if has_lens:
            key_lens(rect,playing if i==2 else True)
            px,py,pw,ph,pcx,pcy,ly=key_geometry(rect,True)
            x,y=orbit_content_point(pcx,pcy) if orbit_content else (pcx,round(pcy))
        pen=FG
    elif rack_theme:
        rack_key(*rect,playing if i==2 else False,i==2);pen=FG
        if i==2:
            px,py,pw,ph,pcx,pcy,ly=key_geometry(rect,True)
            x,y=orbit_content_point(pcx,pcy) if orbit_content else (pcx,round(pcy))
    elif slate_theme:
        rounded_box(x-35,y-26,70,52,FG if pressed else COLORS[0] if i==2 else PANEL,10);pen=BG if i==2 or pressed else FG
    elif console_theme:
        console_block(x-35,y-26,70,52,FG if pressed else COLORS[0] if i==2 else COLORS[1],(26,0,0,26) if i==0 else (0,26,26,0) if i==4 else (0,0,0,0))
        pen=BG
    if lumen_theme and i==2:
        for rr,pp in ((29,lumen_pens[1]),(26,lumen_pens[4]),(23,BG)):circle(x,y,rr,pp)
        if active:player_hourglass(x,y,FG)
        elif playing and radio:box(x-9,y-9,18,18,FG)
        elif playing:box(x-9,y-12,6,24,FG);box(x+3,y-12,6,24,FG)
        else:polygon(((x-7,y-12),(x-7,y+12),(x+12,y)),FG)
        return
    if i==2:
        # Solid primary control restores the old play/pause glyph in-place.
        
        if not console_theme and not rack_theme:circle(x,y,25,FG if pressed else COLORS[0])
        pen=FG if rack_theme else BG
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
    if active and i!=2 and not velvet_theme:box(x-10,y+22,20,2,COLORS[0])

@content_draw
def player_feedback_now(action):
    if page==0 and view==0 and not asleep and own_music():
        i={'previous':1,'play':2,'pause':2,'next':3}.get(action)
        if i is not None:
            player_button(i,player_playing(state[0] or {}),False,radio=(state[0] or {}).get('audio_source')=='radio')
            content_update(*player_rect(i))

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
    title=str(title or '')
    if rack_theme:
        # Match the monospaced width, not the underlying proportional font.
        cap=max(1,int((content_size(width)-6)/(content_size(size)*.60)))
        if len(title)<=cap:text(title,x,y,size,pen,'center',width,control);return
        cut=title.rfind(' ',0,cap+1)
        if cut<=0:cut=cap
        text(title[:cut],x,y-size//2,size,pen,'center',width,control)
        text(title[cut:].strip(),x,y+size//2,size,pen,'center',width,control)
        return
    vector.set_font_size(size)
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

MEDIA_START_ACTIONS=('play_media','play_playlist','resume_episode','series_play','bookmark_resume','bookmark_from_start','shortcut_play')

def begin_media_start(payload,label):
    global media_start,media_start_ack,media_start_error,view,action_notice,media_start_retry
    if media_start is not None:return False
    if not queue('music/command',payload):return False
    old=state[0] or {};uri=payload.get('album_uri') or payload.get('value') or ''
    if payload.get('action')=='shortcut_play':
        uri=next((x.get('value') or uri for x in old.get('shortcuts',[]) if x.get('id')==uri),uri)
    media_start_retry=(dict(payload),label,config.get('music_target',''),old.get('account_scope'))
    media_start=(config.get('music_target',''),label or tr('Musik','Music'),str(uri),old.get('track_id'),old.get('position'),old.get('playing'),now(),
                 old.get('spotify_context_uri'),old.get('source'),old.get('account_scope'),bool(payload.get('restart') or payload.get('from_start') or payload.get('action')=='bookmark_from_start'),False,now())
    media_start_ack=None;media_start_error=None;action_notice=None;view=0
    request_render()
    return True

def media_start_check(s,fresh=True):
    global media_start,media_start_ack,media_start_error
    if media_start is None:return
    target,label,uri,old_track,old_position,old_playing,started=media_start[:7]
    old_context,old_source,account,restart,confirmed,initial=media_start[7:] if len(media_start)>7 else (None,target,None,False,False,started)
    if config.get('music_target')!=target or account and s.get('account_scope') and s.get('account_scope')!=account:
        media_start_error=(label,tr('Wiedergabeziel oder Konto geändert','Playback target or account changed'));media_start=None;media_start_ack=None;request_render();return
    if s.get('speaker_start_station')==uri:
        if s.get('speaker_start')=='pending' and age(initial)<150000:return
        if s.get('speaker_start')=='failed':
            media_start_error=(label,tr('Lautsprecher nicht erreichbar','Speaker unavailable'));media_start=None;media_start_ack=None;request_render();return
    radio_id=uri.startswith(('radio-browser:','ard-sounds:'))
    if fresh and media_start_ack is not None and own_music(s) and s.get('playing') is True and s.get('ha_state') not in ('buffering','unknown','unavailable'):
        transition=(old_source!=target or not old_playing or bool(s.get('track_id') and s.get('track_id')!=old_track) or bool(s.get('spotify_context_uri') and s.get('spotify_context_uri')!=old_context) or (isinstance(s.get('position'),(int,float)) and isinstance(old_position,(int,float)) and s['position']+2<old_position))
        exact=uri in (s.get('track_id'),s.get('spotify_album_uri'),s.get('spotify_context_uri'),s.get('radio_station_id'),s.get('media_content_id'))
        changed=(s.get('audio_source')=='radio' and s.get('radio_station_id')==uri) if radio_id else (exact and (transition or confirmed or not restart and old_source==target and old_context==uri) or not uri.startswith('spotify:') and (transition or confirmed))
        if changed:media_start=None;media_start_ack=None;media_start_error=None;request_render();return
    if age(started)>=(35000 if radio_id or media_start_ack is not None else 95000):
        media_start_error=(label,tr('Wiedergabe nicht bestätigt','Playback not confirmed'));media_start=None;media_start_ack=None;request_render()


MODE_RECTS=((16,348,218,58),(246,348,218,58))
def mode_button(i,s,register=True,pressed=False):
    action=('shuffle','repeat')[i];rect=MODE_RECTS[i];x,y,w,h=rect
    if not own_music(s) or not s.get('can_'+action):return
    active=s.get('shuffle') is True if i==0 else s.get('repeat') in ('context','track')
    pen=COLORS[0] if pressed or active else FG
    # Large separate controls in the media category screen, not the player.
    if rack_theme:rack_key(x,y,w,h,active,True);pen=FG
    else:box(x,y,w,h,BG);rounded_box(x,y,w,h,PANEL,10)
    label=tr('Zufall','Shuffle') if i==0 else tr('Wiederholen','Repeat')
    value=(tr('An','On') if active else tr('Aus','Off')) if i==0 else {'context':tr('Alle','All'),'track':tr('Titel','Track')}.get(s.get('repeat'),tr('Aus','Off'))
    if rack_theme:
        px,py,pw,ph,cx,cy,ly=key_geometry(rect,True)
        table=SORA_KEY_GLYPHS if velvet_theme else ORBIT_GLYPHS
        for line,yy,size in ((label,cy-7,17),(value,cy+7,18)):
            if not velvet_theme:line=orbit_upper(line)
            raster_fitted(table,line,cx,yy,size,FG,pw-12,12,'center',0 if velvet_theme else 30)
    else:
        text(label,x+w//2,y+16,19,FG,'center',w-12,True)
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
def radio_heart_rect():return logical_rect((413,347,42,27)) if velvet_theme else (396,372,64,38) if rack_theme else RADIO_HEART_RECT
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
    x,y=orbit_content_point(434,360) if velvet_theme else (428,391) if rack_theme else (428,396)
    # Draw each half as a filled ribbon following both boundaries. This
    # leaves the cover untouched inside, independent of polygon fill rules.
    for sign in (-1,1):
        pts=tuple((x+sign*px,y+py) for px,py in HEART_OUTER+tuple(reversed(HEART_INNER)))
        polygon(pts,rack_pens[6] if rack_theme else COLORS[0])
    # Bridge the shared anti-aliased joins without thickening the contour.
    box(x-1,y-7,2,2,rack_pens[6] if rack_theme else COLORS[0])
    box(x-1,y+13,2,2,rack_pens[6] if rack_theme else COLORS[0])
    hit_regions.append(radio_heart_rect())


def progress_row(s,register=True):
    if velvet_theme:
        rack_px(*VELVET_STATUS,rack_pens[2])
        if s.get('audio_source')=='radio':
            if register:
                x,y=orbit_content_point(27,360)
                text(radio_live_label(s),x,y,21,FG,'left',390,True);radio_heart()
            return
        pos=progress_pos(s);dur=num(s.get('duration'));ratio=max(0,min(1,pos/dur)) if dur else 0
        # Derive the time lanes from the visible keys, not separate magic
        # coordinates. Ten true pixels inside the outermost key edges.
        first=velvet_key_rect(0,5,376);last=velvet_key_rect(4,5,376)
        left=first[0]+10;right=last[0]+last[2]-10
        lane=82;gap=10;cy=VELVET_STATUS[1]+VELVET_STATUS[3]//2
        elapsed,total=shorttime(pos),shorttime(dur)
        size=min(23,int(lane/(max(len(elapsed),len(total))*.60)))
        raster_fitted(RACK_GLYPHS,elapsed,left,cy,size,rack_pens[6],lane,23,'left')
        raster_fitted(RACK_GLYPHS,total,right,cy,size,rack_pens[6],lane,23,'right')
        a,b,w,h=logical_rect((left+lane+gap,cy-4,right-left-2*(lane+gap),8))
        console_meter(a,b,w,h,ratio,rack_pens[6],embedded=True)
        return
    if s.get('audio_source')=='radio':
        if register:
            if rack_theme:
                rack_plate(16,372,448,38,True)
                text(radio_live_label(s),28,391,17,rack_pens[8],'left',342)
            else:text(radio_live_label(s),25,398,16,FG,'left',342)
            radio_heart()
        return
    # Wide bar without a solid strip across the cover. Partial ticks only
    # repaint the elapsed time and the bar, never the player buttons.
    pos=progress_pos(s);dur=num(s.get('duration'));ratio=max(0,min(1,pos/dur)) if dur else 0
    mode=config.get('display_mode','full_cover')
    full=mode=='full_cover' and cover_key==(s.get('cover_reference'),'full_cover')
    # Keep the contour edges intact in the large artwork layout.
    left,right=(52,428) if mode=='contour_large' else (28,452)
    if rack_theme:
        rack_plate(16,372,448,38,True)
        console_meter(28,378,424,8,ratio,rack_pens[6],embedded=velvet_theme)
        text(shorttime(pos),28,397,17,rack_pens[8],'left',106)
        text(shorttime(dur),452,397,17,rack_pens[8],'right',106)
        return
    elif console_theme:box(16,378,448,38,BG)
    elif mode=='contour_large':box(44,390,128,26,BG)
    elif not register:
        if not full or not restore_time_background():box(16,378,128,38,BG)
    elif full and time_patch_key!=cover_key:box(16,390,128,26,BG)
    if console_theme:console_meter(left,380,right-left,12,ratio,COLORS[0])
    else:
        box(left,382,right-left,4,TRACK)
        if ratio:box(left,382,int((right-left)*ratio),4,COLORS[0])
    music_time(pos,left,408,'left')
    if register or console_theme:music_time(dur,right,408,'right')

def music():
    if media_start is not None:
        if velvet_theme:
            notice_panel(tr('Lautsprecher wird gestartet …','Starting speaker …') if (state[0] or {}).get('speaker_start')=='pending' else tr('Wiedergabe wird gestartet …','Starting playback …'),kind='progress',rect=(28,176,424,72))
            title_lines(media_start[1],240,278,27,FG,410,True)
            return
        if rack_theme:
            rack_module(16,152,448,170)
            rack_plate(28,164,424,146,True)
            rack_wrapped(media_start[1],42,191,25,rack_pens[8],396,2)
            box(42,235,396,1,rack_pens[7])
            notice_panel(tr('Lautsprecher wird gestartet ...','Starting speaker ...') if (state[0] or {}).get('speaker_start')=='pending' else tr('Wiedergabe wird gestartet ...','Starting playback ...'),kind='progress',rect=(34,243,412,60),embedded=True)
            return
        notice_panel(tr('Lautsprecher wird gestartet ...','Starting speaker ...') if (state[0] or {}).get('speaker_start')=='pending' else tr('Wiedergabe wird gestartet ...','Starting playback ...'),kind='progress',rect=(32,172,416,64))
        title_lines(media_start[1],240,263,24,FG,410,True)
        text(config.get('room_name',''),240,320,21,MUTED,'center',410,True)
        return
    if media_start_error is not None:
        title_lines(media_start_error[0],240,185,26,FG,420,True)
        notice_panel(media_start_error[1],kind='warning',rect=(32,237,416,64))
        btn(tr('Erneut versuchen','Try again'),30,365,204,58)
        btn(tr('Zur Auswahl','Back to selection'),246,365,204,58)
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
        if rack_theme and not takeover_available(s):
            rack_module(16,156,448,166)
            rack_plate(28,170,424,65,True)
            text(tr('Keine Wiedergabe','No playback'),240,202,25,rack_pens[6],'center',400)
            btn(tr('Musik auswählen','Choose music'),28,247,424,62,FG)
            return
        btn(tr('Musik auswählen','Choose music'),48,180 if takeover_available(s) else 220,384,76,COLORS[0])
        if takeover_available(s):
            btn(tr('Musik übernehmen','Take over playback'),48,280,384,76,COLORS[0]);text(s['source'],240,379,22,MUTED,'center',390,True)
        return
    s=display_music(s)
    mode=config.get('display_mode','full_cover');full=mode=='full_cover';cover=mode=='cover';expected=(s.get('cover_reference'),mode)
    dur=num(s.get('duration'));ratio=max(0,min(1,progress_pos(s)/dur)) if dur else 0
    if console_theme:
        OrbitPresentation.player(s,mode,cover_key==expected);return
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
        if console_theme and full:
            console_block(16,281,448,91,BG,(0,18,18,0))
            box(16,281,7,91,COLORS[0])
        title_lines(s.get('title'),240,316 if full else 193,34,FG)
        text(s.get('artist'),240,346 if full else 241,22,FG if full else MUTED,'center',430)
        if not full:text(s.get('album'),240,282,18,MUTED,'center',430)
    progress_row(s)
    control_icons(player_playing(s),s.get('audio_source')=='radio')

@content_draw
def music_tick():
    if (state[0] or {}).get('audio_source')=='radio':return
    s=display_music(state[0] or {});dur=num(s.get('duration'));pos=progress_pos(s);ratio=max(0,min(1,pos/dur)) if dur else 0
    mode=config.get('display_mode','full_cover')
    if console_theme:
        progress_row(s,False)
        if velvet_theme:presto.partial_update(*VELVET_STATUS)
        else:content_update(16,372 if rack_theme else 378,448,38)
        return
    if mode=='contour_large':
        contour(ratio,(32,70,448,476))
        content_update(32,70,4,308);content_update(32,70,416,4);content_update(444,70,4,308)
    elif mode=='cover':
        contour(ratio)
        content_update(110,76,4,258);content_update(110,76,260,4);content_update(366,76,4,258)
    progress_row(s,False);content_update(16,378,448,38)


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

def comfort_command(action,play_label=None,**payload):
    global view,status
    if comfort_scope!=comfort_identity() or not all(comfort_scope or ()):status=tr('Raum oder Konto geändert','Room or account changed');return False
    s=state[0] or {};payload.update(action=action,source=comfort_scope[0],expected_source=comfort_scope[0],expected_account_scope=comfort_scope[1],scoped=True,audio_source=s.get('audio_source'),radio_station_id=s.get('radio_station_id') or s.get('track_id'))
    if action in MEDIA_START_ACTIONS:return begin_media_start(payload,play_label)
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
        else:comfort_command('series_play',play_label=(comfort_series.get('current_episode') or {}).get('name') or comfort_series.get('name'),series_id=comfort_series['id'],album_uri=comfort_series['current'],restart=act=='series_restart')
    elif cat=='series_detail':comfort_command('series_select',series_id=comfort_series['id'],album_uri=item['album_uri'])
    elif cat=='radio_find':comfort_track=item;media_open('radio_dest')
    elif cat in ('radio_dest','radio_playlists'):
        if act=='radio_playlists':media_open('radio_playlists');return
        if not comfort_track:return
        comfort_command('radio_add_favorite' if act=='radio_favorite' else 'radio_add_playlist',category='tracks',value=comfort_track['id'],search_ref=comfort_track['search_ref'],playlist=item.get('id',''))
    elif cat=='bookmarks':comfort_command('bookmark_resume',play_label=item.get('album') or item.get('name'),value=item.get('album_uri'))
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

def velvet_sleep_bank():
    return velvet_theme and media_category=='sleep' and bool(media_items) and all(v.get('action')=='sleep_choose' for v in media_items)

def velvet_sleep_rect(i):
    return (16+(i%2)*226,112+(i//2)*88,216,76) if i<4 else (16,288,442,76)

def velvet_sleep_options():
    return velvet_theme and media_category=='sleep_options'

def velvet_sleep_option_rect(i):
    return (16,112+i*68,442,60)

def media_max():return 0 if velvet_sleep_bank() or velvet_sleep_options() else max(0,len(media_items)*MEDIA_ROW-(MEDIA_BOTTOM-MEDIA_TOP))

def media_open(cat,show=None,name='',offset=0):
    global media_category,media_show,media_show_name,media_offset,media_items,media_pending,media_error,media_serial
    if console_theme and (cat,show)!=(media_category,media_show):interrupt_background()
    media_serial+=1
    media_category=cat;media_show=show;media_show_name=name;media_offset=offset;media_error=''
    if cat in COMFORT_CATS:
        local=comfort_local(cat);media_items=local if local is not None else [];media_pending=local is None;return
    hit=media_cache.get(media_key())
    media_items=hit[1] if hit else [];media_offset=min(media_offset,media_max())
    media_pending=cat is not None and (hit is None or age(hit[0])>=(10000 if cat=='football' or len(hit)>2 or not hit[1] else MEDIA_TTL))

CATEGORY_ROW=52
def category_step():
    n=len(all_media_cats());step=38 if n>6 else 43 if n>5 else CATEGORY_ROW
    if velvet_theme and own_music() and any((state[0] or {}).get('can_'+a) for a in ('shuffle','repeat')):
        step=min(step,(MODE_RECTS[0][1]-MEDIA_TOP-6)//max(1,n))
    return step
def category_row(i):
    step=category_step();return (16,MEDIA_TOP+i*step,432,step-2)

@content_draw
def media_list(partial=False):
    global media_items
    if media_category in ('sleep','comfort','speakers'):
        media_items=comfort_local(media_category) or []
    box(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP,BG)
    hit_regions[:]=[r for r in hit_regions if r[1]<MEDIA_TOP or r[1]>=MEDIA_BOTTOM]
    if velvet_sleep_bank():
        text(tr('Sleep-Timer','Sleep timer'),24,94,19,MUTED,width=432)
        for i,item in enumerate(media_items):
            btn(item['name'],*velvet_sleep_rect(i))
        if partial:content_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)
        return
    if velvet_sleep_options():
        duration=tr('Bis zum Ende','Until end') if comfort_duration=='end' else str(comfort_duration)+' min'
        text('Sleep-Timer · '+duration,24,94,19,MUTED,width=432)
        for i,item in enumerate(media_items):
            x,y,w,h=velvet_sleep_option_rect(i)
            act=item.get('action')
            if act in ('sleep_fade','sleep_save'):
                rack_key(x,y,w,h)
                rack_lamp(x+w-30,y+h//2-3,12,6,comfort_fade if act=='sleep_fade' else comfort_save)
                text(item['name'].rsplit('  ',1)[0],x+14,y+h//2,22,FG,'left',w-50,True)
                rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=PANEL
            else:btn(item['name'],x,y,w,h,COLORS[0])
        if partial:content_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)
        return
    if media_category is None:
        if velvet_theme:
            cats=all_media_cats()
            if cats:rack_module(16,MEDIA_TOP,448,min(MEDIA_BOTTOM-MEDIA_TOP,len(cats)*category_step()))
        for i,cat in enumerate(all_media_cats()):
            x,y,w,h=category_row(i);enabled=cat in media_cats();pen=FG if enabled else MUTED
            if enabled:hit_regions.append((x,y,w,h))
            if rack_theme and enabled and not velvet_theme:rack_key(x+4,y+2,w-8,h-4)
            text(media_name(cat),32,y+h//2,24 if rack_theme else 27,pen,'left',380,True)
            outline(((420,y+h//2-8),(428,y+h//2),(420,y+h//2+8)),FG if rack_theme and enabled else COLORS[0] if enabled else TRACK,2)
            if velvet_theme and i+1<len(all_media_cats()):rack_rule(27,y+h,410)
            elif not rack_theme:box(24,y+h,416,1,TRACK)
        mode_button(0,state[0] or {});mode_button(1,state[0] or {})
    elif not media_items:
        msg=media_error or (tr('Wird geladen ...','Loading ...') if media_pending else tr('Keine Einträge','No items'))
        text(msg,240,240,24,FG,'center',420)
        if not media_pending:btn(tr('Erneut versuchen','Retry'),105,305,270,58)
    else:
        first=media_offset//MEDIA_ROW
        if velvet_theme:rack_module(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)
        # Fast antialiasing while the finger moves; full-quality on release.
        if partial:vector.set_antialiasing(ANTIALIAS_FAST)
        try:
            for i in range(first,min(len(media_items),first+(MEDIA_BOTTOM-MEDIA_TOP)//MEDIA_ROW+2)):
                y=MEDIA_TOP+i*MEDIA_ROW-media_offset;top=max(MEDIA_TOP,y);bottom=min(MEDIA_BOTTOM,y+MEDIA_ROW)
                if bottom<=top:continue
                if MEDIA_TOP+22<=y+MEDIA_ROW//2<=MEDIA_BOTTOM-26:
                    item=media_items[i]
                    if rack_theme and not velvet_theme and bottom-top>=12:rack_key(20,top+2,424,bottom-top-4)
                    if media_category=='football':
                        text(item.get('title') or item.get('name'),24,y+17,21,FG if item.get('available') else MUTED,'left',414,True)
                        text(item.get('date',''),24,y+38,15,MUTED,'left',414,True)
                    else:text(item.get('name') or item.get('title'),24,y+MEDIA_ROW//2,23,FG,'left',414,True)
                    hit_regions.append((16,top,432,bottom-top))
                yy=y+MEDIA_ROW-1
                if velvet_theme and MEDIA_TOP<yy<MEDIA_BOTTOM-1 and i+1<len(media_items):rack_rule(27,yy,410)
                elif not rack_theme and MEDIA_TOP<=yy<MEDIA_BOTTOM:box(24,yy,414,1,TRACK)
        finally:
            if partial:vector.set_antialiasing(ANTIALIAS_BEST)
        if media_max():
            h=max(22,(MEDIA_BOTTOM-MEDIA_TOP)**2//(len(media_items)*MEDIA_ROW))
            box(458,MEDIA_TOP,4,MEDIA_BOTTOM-MEDIA_TOP,TRACK)
            box(458,MEDIA_TOP+int((MEDIA_BOTTOM-MEDIA_TOP-h)*media_offset/media_max()),4,h,COLORS[0])
    if partial:content_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)

@content_draw
def media_release_render():
    media_list()
    content_update(16,MEDIA_TOP,448,MEDIA_BOTTOM-MEDIA_TOP)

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
    return len(ds)>1 or (len(ds)==1 and (velvet_theme or room_has_switch(*ds[0]) or (console_theme and bool((state[1] or {}).get("diagnostics")))))


def room_status_line():
    if lumen_theme and room_grid():
        r=(state[1] or {}).get('room_status') or {}
        hints=(state[1] or {}).get('diagnostics') or []
        if hints:
            room_center_text('! '+(hints[0].get('en' if EN else 'de') or ''),240,101,19,FG,430);return
        readings=[]
        for key,label,unit in (('temperature',tr('Temperatur','Temperature'),r.get('temperature_unit','°C')),('humidity',tr('Luftfeuchte','Humidity'),'%')):
            v=r.get(key)
            if isinstance(v,(int,float)):
                value=('%.1f'%v if key=='temperature' else '%.0f'%v)
                if not EN:value=value.replace('.',',')
                readings.append((label,value+' '+unit))
        for i,(label,v) in enumerate(readings):
            x=240 if len(readings)==1 else 131+i*218
            text(label,x,86,16,MUTED,'center',206)
            text(v,x,113,29,FG,'center',206)
        if len(readings)==2:box(239,82,1,44,lumen_pens[6])
        return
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
    if isinstance(hum,(int,float)):readings.append(('humidifier','%.0f %%'%hum if console_theme else '%g %%'%hum))
    for i,(kind,value) in enumerate(readings):
        cx=240 if len(readings)==1 else 126+i*228
        item=room_fit_ink(value,26,174);l,t,r,b=item[2];width=r-l
        # Centre the complete icon + value group in its half of the status row.
        left=cx-(26+12+width)/2
        room_device_icon(kind,round(left+13),102,COLORS[1],26)
        room_draw_ink(item,left+38+width/2,102,FG)
    if len(readings)==2:box(239,88,2,28,TRACK)


def room_card_rect(i,count):
    if lumen_theme:
        n=min(4,max(1,count));h=(312-(n-1)*6)//n
        return (22,136+(i%4)*(h+6),436,h)
    if console_theme:return OrbitPresentation.room_rect(i,count)
    if count==1:return (16,212,448,162)
    if count==2:return (16,132+i*170,448,162)
    if count==3 and i==2:return (16,302,448,162)
    if count<=4:return (16+(i%2)*228,132+(i//2)*170,220,162)
    # Four stable grid positions on all pages, with a slim pager below.
    return (16+(i%2)*228,132+(i//2)*158,220,150)


def room_page_start(count):return max(0,min(max(0,(count-1)//4*4),room_offset))


def room_page_swipe(sx,sy,x,y):
    global room_offset
    if room_picker or confirmation or view==3 or not room_grid() or sy<132 or len(room_devices())<=4:return False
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
    if orbit_content:x,y=orbit_xy(x,y);size=content_size(size)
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
    if orbit_content:
        mx,my=orbit_xy(cx,cy);pts=[(mx+(x-cx)*ORBIT_SX,my+(y-cy)*ORBIT_SX) for x,y in pts]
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

def rack_climate_controls(kind,dev,rect):
    x,y,w,h=rect
    if not rack_theme or kind!='climate' or h<84 or not dev.get('available') or dev.get('mode')!='value':return None
    if not all(isinstance(dev.get(k),(int,float)) for k in ('value','min','max','step')) or dev['max']<=dev['min'] or dev['step']<=0:return None
    if velvet_theme:
        if h<98:return None
        return ((x+10,y+30,52,40),(x+w-62,y+30,52,40))
    return ((x+10,y+29,52,40),(x+w-62,y+29,52,40))

def rack_room_switch_rect(rect,heading=False):
    x,y,w,h=rect
    if velvet_theme:
        top=y+(18 if heading else 0)
        # Uniform physical-pixel height even if rounding of projected rows differs.
        # 40 logical units × 0.85 = 34 physical px on every row,
        # regardless of rounding. Keep the same rectangle for hit testing.
        return (x+w-110,top+(y+h-top-40)//2,98,40)
    return (x+w-119,y+7,109,h-14)

def rack_climate_step(kind,dev,direction):
    global room_adjust
    rid=room_identity(dev)
    if not rid[0] or not dev.get('available'):return
    if room_adjust is not None and room_adjust[0]!=rid:return
    # Reuse the existing coalesced, room/entity-bound write path and expected state.
    current=room_value(dev);value=round(max(dev['min'],min(dev['max'],current+direction*dev['step'])),4)
    if abs(current-value)<.001:return
    if room_adjust is not None:
        original_state,original_value=room_adjust[3],room_adjust[4]
    else:original_state,original_value=dev.get('state'),dev.get('value')
    if abs(value-dev['value'])<.001 and intent is None:room_adjust=None
    else:room_adjust=(rid,kind,value,original_state,original_value,now())
    interrupt_background();request_render()

def lumen_room_edge(x,y,w,h,reverse,active,fault=False):
    radius=h//2-3;cy=y+h//2
    cx=x+radius+2 if reverse else x+w-radius-2
    end=x+w-3 if reverse else x+3
    # Faded rail ends, drawn in six segments and joined to the curved end.
    layers=((10,1),(6,2),(2,4)) if active else ((2,9 if fault else 6),)
    for width,key in layers:
        ink=lumen_pens[key]
        q=Polygon();q.arc(cx,cy,radius+width//2,180 if reverse else 0,360 if reverse else 180,width)
        d.set_pen(ink);vector.draw(q)
        mid=round(cx+(end-cx)*.48)
        for yy in (cy-radius,cy+radius):
            # Rectangles avoid rounded caps and reduce draw overhead on hardware.
            def strip(a,b,pen):
                d.set_pen(pen);d.rectangle(min(a,b),yy-width//2,max(1,abs(b-a)),width)
            strip(cx,mid,ink)
            for j,pen in enumerate(lumen_fades[key]):
                a=round(mid+(end-mid)*j/16);b=round(mid+(end-mid)*(j+1)/16)
                strip(a,b,pen)

def lumen_room_cards():
    room_card_targets.clear();room_status_line();ds=room_devices();count=len(ds)
    if not ds:room_center_text(tr('Keine Geräte','No devices'),240,240,30,FG,420);return
    start=room_page_start(count)
    for i,(kind,dev) in enumerate(ds[start:start+4]):
        x,y,w,h=room_card_rect(i,count);available=bool(dev.get('available'));direct=room_is_toggle(dev)
        enabled=available and (not direct or dev.get('state') in ('on','off'))
        active=available and (dev.get('state')=='on' if kind!='climate' else dev.get('hvac_action')=='heating')
        fault=not available and (dev.get('diagnostic') or {}).get('severity')=='fault'
        lumen_room_edge(x,y,w,h,i%2==1,active,fault)
        cy=y+h//2
        if kind=='climate':
            for dx in (-11,0,11):
                pts=[(x+36+dx+round(4*math.sin(j*math.pi/6)),cy-15+j*2) for j in range(16)]
                joined_path(pts,COLORS[1],2)
        else:room_device_icon(kind,x+36,cy,COLORS[1] if enabled else MUTED,30)
        label=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
        text(label,x+69,cy-12,22,FG if enabled else MUTED,'left',244,True)
        toggle=room_has_switch(kind,dev) and enabled and dev.get('state') in ('on','off')
        value=device_status(kind,dev)
        sub=(value if not direct else '') if toggle else tr('Solltemperatur','Target temperature') if kind=='climate' else ''
        if sub:text(sub,x+69,cy+13,15,MUTED,'left',240)
        value=tr('Ein','On') if toggle and dev.get('state')=='on' else tr('Aus','Off') if toggle else value
        room_center_text(value,x+w-65,cy,27 if len(value)<12 else 15,COLORS[1] if enabled and (active or not toggle) else MUTED,112)
        if enabled:
            rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=BG;room_card_targets[rect]=room_card_binding(dev)
    if count>4:room_center_text('%d / %d'%(start//4+1,(count+3)//4),240,462,17,MUTED,150)

def room_cards():
    if lumen_theme:lumen_room_cards();return
    if console_theme:OrbitPresentation.room_list();return
    room_card_targets.clear()
    room_status_line();ds=room_devices();count=len(ds)
    if not ds:room_center_text(tr('Keine Geräte','No devices'),240,240,30,FG,420);return
    start=room_page_start(count)
    for i,(kind,dev) in enumerate(ds[start:start+4]):
        x,y,w,h=room_card_rect(i,count);available=bool(dev.get('available'));cx=x+w//2
        direct=room_is_toggle(dev);enabled=available and (not direct or dev.get('state') in ('on','off'))
        surface=FRAME_FILL[1]
        rounded_box(x,y,w,h,surface,22 if custom_theme else 12)
        if custom_theme and enabled:rounded_box(x+5,y+14,4,h-28,COLORS[1],2)
        if enabled:
            rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=surface
            room_card_targets[rect]=room_card_binding(dev)
        pen=FG if enabled else MUTED
        room_device_icon(kind,cx,y+27,COLORS[1] if enabled else MUTED,36)
        label=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
        room_card_title(label,cx,y+round(h*.49),w-24,pen,24 if w>300 else 22)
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
    if orbit_content:
        cx,cy=orbit_xy(cx,cy);newsize=content_size(size)
        factor=newsize/size;l,t,r,b=(v*factor for v in (l,t,r,b));size=newsize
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
    if rack_theme:key_label(rect,label,24,selected);return
    if console_theme:OrbitPresentation.button(label,x,y,w,h);return
    room_center_text(label,x+w/2,y+h/2,24,FG,w-22)

def console_climate_text_layout(label,value,actual,humidity=None):
    cy=room_ring()[1]
    # Fixed, spacious readout bands in the console, independent of the
    # font's ascent/descent approximation. Keep the standard layout intact.
    has_detail=bool(actual or humidity)
    orbit_caption(label,CX,cy-68 if has_detail else cy-38,20,COLORS[1],244,'center')
    orbit_caption(value,CX,cy-18 if has_detail else cy+8,48,COLORS[3],244,'center')
    if has_detail:
        box(CX-34,cy+21,68,2,TRACK)
        if actual:text(actual,CX,cy+49 if humidity else cy+52,21,FG,'center',240,True)
        if humidity:text(humidity,CX,cy+78 if actual else cy+52,21,FG,'center',240,True)
    return

def climate_text_layout(label,value,actual,humidity=None):
    rows=[(label,22,MUTED),(value,54,FG)];gaps=[10]
    if actual or humidity:
        rows.append((None,1,MUTED));gaps.append(14)
        if actual:rows.append((actual,24,FG));gaps.append(12)
        if humidity:rows.append((humidity,24,FG));gaps.append(9 if actual else 12)
    room_center_rows(rows,room_ring()[1],246,gaps)


TIMER_SLIDER=(32,303,416,13)
def rack_timer_unit_rect(i):return (28+144*i,333,136,54)
def rack_timer_unit(i,selected):
    # One main readout; these keys select the unit, never repeat its value.
    rect=rack_timer_unit_rect(i)
    rack_key(*rect,selected,True)
    key_label(rect,(tr('Std.','Hours'),tr('Min.','Min.'),tr('Sek.','Sec.'))[i],22,True)

@content_draw
def ring_region(partial=False):
    if rack_theme and page in (0,1):
        label,v,display,sub,active=ring_info()
        rack_module(16,86,448,318)
        text(label,32,110,21,COLORS[page],width=412)
        if sub and sub!=label:text(sub,240,143,17,MUTED,'center',400)
        rack_plate(28,164,424,128,True)
        text(display,240,228,48,rack_pens[6],'center',400,True)
        if v is not None:console_meter(28,320,424,16,v/100,COLORS[page],True)
        if partial and not asleep:content_update(16,86,448,318)
        return
    if slate_theme and page==3:
        label,v,display,sub,active=ring_info()
        if rack_theme:
            # One instrument: time display, inset fader and three unit keys.
            # Paint the complete region both on entry and every local tick.
            if partial:box(16,86,448,316,BG)
            rack_module(16,86,448,316)
            text(sub or tr('Timer einstellen','Set timer'),32,111,19,COLORS[3] if not velvet_theme else MUTED,width=412,control=True)
            rack_plate(28,139,424,145,True)
            text(display,240,211,59,rack_pens[6],'center',410,True)
            console_meter(*TIMER_SLIDER,(v or 0)/100,COLORS[3],not active,embedded=velvet_theme)
            if not active:
                for i in range(3):rack_timer_unit(i,timer_unit==i)
            if label and active:text(label,240,361,20,MUTED,'center',400,True)
            if partial and not asleep:content_update(16,86,448,316)
            return
        slate_card(16,86,448,254)
        text(sub or tr('Timer einstellen','Set timer'),32,111,19,MUTED,width=412)
        text(display,240,187,59,COLORS[3],'center',410,True)
        console_meter(28,284,424,15,(v or 0)/100,COLORS[3],not active)
        if label:text(label,240,322,17,MUTED,'center',400)
        if partial and not asleep:content_update(16,86,448,254)
        return
    # Volume/print retain the existing rendering contract. Room and timer
    # update only their dynamic ring rectangle when a dial is manipulated.
    if partial and console_theme and page in (0,1):
        label,v,display,sub,full=ring_info()
        if v is not None:
            # The label, actual temperature and action buttons cannot change
            # during the local drag. Only repaint the numeric/slider bands.
            box(16,178,448,135,BG)
            orbit_caption(display,240,220,58,COLORS[3],420,'center')
            console_meter(28,284,424,17,v/100,COLORS[page],True)
            if not asleep:content_update(16,178,448,135)
            return
    local=partial and page in (1,3)
    region=((56,80,368,328) if active_device()[0]=='climate' else (84,110,312,258)) if page==1 else (102,108,276,256)
    if local:box(*region,BG)
    else:box(22,76,436,328,BG)
    label,v,display,sub,full=ring_info()
    if console_theme and page in (0,1) and v is not None:
        box(16,76,448,330,BG)
        orbit_caption(label,240,124,27,COLORS[page],430,'center')
        orbit_caption(display,240,220,58,COLORS[3],420,'center')
        console_meter(28,284,424,17,v/100,COLORS[page],True)
        if sub:text(sub,240,329,21,MUTED,'center',426)
        if page==1 and active_device()[0]=='climate':
            readings=(state[1] or {}).get('room_status') or {}
            t=readings.get('temperature')
            if isinstance(t,(int,float)):text(tr('Ist ','Actual ')+('%.1f'%t).replace('.',',' if not EN else '.')+' °C',240,366,20,MUTED,'center',426)
        if partial and not asleep:content_update(16,76,448,330)
        return
    if page!=1 or v is not None:arc(100,TRACK,full)
    if v is not None:
        arc(v,COLORS[page],full)
        if page in (0,1,3) and not full:
            x,y=gfx.point(v,False,*(room_ring() if page==1 else (R,CY)))
            if orbit_content:
                cy=room_ring()[1] if page==1 else CY;y=cy+(y-cy)*ORBIT_SX/ORBIT_SY
            circle(x,y,7,FG)
    # Separate visual information from the control outline. A larger safe text region
    # and smaller value reduce the clipping risk observed in the test.
    if page==2 and print_key is not None: jpeg_show(print_path,160,148,True)
    y=300 if page==2 and print_key is not None else 243 if page==1 else 230
    if page==1 and v is None and active_device()[1].get('mode')!='value' and active_device()[1].get('toggle') and active_device()[1].get('available'):
        room_switch(active_device()[1].get('state')=='on')
    else:
        if page==3 and console_theme:
            orbit_caption(display,240,y,50,COLORS[3],240,'center')
            if sub:text(sub,240,y+43,22,MUTED,'center',238)
        elif page==3:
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
                if console_theme:console_climate_text_layout(sub,display,actual,humidity)
                else:climate_text_layout(sub,display,actual,humidity)
            elif page==1:
                rows=[(display,size,COLORS[3] if console_theme and v is not None else FG)]
                if sub:rows.append((sub,23,MUTED))
                room_center_rows(rows,room_ring()[1],238,[14] if sub else [])
            else:
                text(display,240,y,size,FG,'center',238)
                if not (page==0 and view==1):text(sub,240,y+34 if page==1 else y+43,23 if page==1 else 20,MUTED,'center',238)
    if not local:
        if label and page==3:title_lines(label,240,373,24,FG,430)
        if page==1:
            if console_theme and not room_grid():orbit_caption(active_device()[1].get('name',''),240,94,23,COLORS[1],430,'center')
            else:room_status_line()
    if partial and not asleep:content_update(*(region if local else (22,76,436,328)))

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
        if room_detail or len(room_devices())>1 or room_has_switch(kind,dev):room_btn(tr('Zurück','Back'),room_back_rect(dev))
        for k,rect in room_action_rects(dev):
            label={'on':tr('Ein','On'),'off':tr('Aus','Off'),'activate':tr('Aktivieren','Activate'),'open':tr('Auf','Open'),'stop':tr('Stopp','Stop'),'close':tr('Zu','Close')}[k]
            room_btn(label,rect)
    elif page==2:
        s=state[2] or {};rem=s.get('remaining');text(timefmt(rem) if rem is not None else '',240,396,16,MUTED,'center')
        btn(tr('Kamera / Modell','Camera / model'),22,420,212,42);btn(tr('Aktionen','Actions'),246,420,212,42,COLORS[2])
    else:
        s=state[3] or {};active=s.get('status') in ('running','firing','alarm')
        if slate_theme:
            if not active:
                vals=(timer_seconds//3600,timer_seconds//60%60,timer_seconds%60)
                for i,k in enumerate((tr('Std.','Hours'),tr('Min.','Min.'),tr('Sek.','Sec.'))):
                    x=16+i*152;rect=rack_timer_unit_rect(i) if rack_theme else (x,366,144,46)
                    if rack_theme:pass # drawn with the slider
                    else:
                        slate_card(*rect,COLORS[3],timer_unit==i)
                        text(k,x+72,378,13,MUTED,'center',130)
                        text('%02d'%vals[i],x+72,397,23,COLORS[3] if timer_unit==i else FG,'center',130)
                    hit_regions.append(rect);button_surfaces[rect]=PANEL
            btn(tr('Vorlagen','Presets'),16,420,216,48,FG,not active)
            btn(tr('Quittieren','Acknowledge') if s.get('status') in ('alarm','firing') else tr('Stoppen','Stop') if active else tr('Starten','Start'),244,420,220,48,COLORS[3])
            return
        if console_theme:
            o=OrbitPresentation;accent=COLORS[3]
            if not active:
                for i,k in enumerate((tr('Std.','Hours'),tr('Min.','Min.'),tr('Sek.','Sec.'))):
                    x=16+i*152;rect=(x,366,144,46);hit_regions.append(rect)
                    pen=FG if timer_unit==i else accent
                    corners=(23,0,0,23) if i==0 else (0,23,23,0) if i==2 else (0,0,0,0)
                    console_block(*rect,pen,corners);button_surfaces[rect]=pen
                    orbit_caption(k,x+72,389,25,o.INK,126,'center')
            for label,rect,pen,corners in (
                (tr('Vorlagen','Presets'),(16,420,216,48),COLORS[1],(24,0,0,24)),
                (tr('Quittieren','Acknowledge') if s.get('status') in ('alarm','firing') else tr('Stoppen','Stop') if active else tr('Starten','Start'),(244,420,220,48),accent,(0,24,24,0))):
                x,y,w,h=rect;hit_regions.append(rect);button_surfaces[rect]=pen
                console_block(*rect,pen,corners);orbit_caption(label,x+w//2,y+h//2,27,o.INK,w-18,'center')
            return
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
    if console_theme:
        OrbitPresentation.room_picker();return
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
    if rack_theme and not velvet_theme:rack_module(10,80,460,394)
    if view==2:
        p=data.get('player',{});sources=p.get('sources',[]) if last.get('id')==av_selected and last.get('action')=='start' else []
        offset=min(av_source_offset,max(0,((len(sources)-1)//4)*4))
        for i,source in enumerate(sources[offset:offset+4]):
            btn(source,18,86+i*77,444,62,COLORS[4],True,p.get('source')==source,True)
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
            if velvet_theme:
                for action,label,x in (('start',tr('Starten','Start'),18),('stop',tr('Beenden','Stop'),246)):
                    if action=='stop' and not row.get('can_stop'):continue
                    executing=same and last.get('status')=='running' and last.get('action')==action
                    w=216
                    rack_key(x,180,w,64)
                    if not data.get('busy'):
                        rect=(x,180,w,64);hit_regions.append(rect);button_surfaces[rect]=PANEL
                    text(label,x+w//2,200,19,FG if executing or not data.get('busy') else MUTED,'center',w-10,True)
                    velvet_key_progress(x,180,w,64,last.get('step',1)-1 if executing else 0,last.get('total',1) if executing else 1)
            else:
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
        y=86+i*77;active=last.get('id')==row['id'] and (last.get('status')=='running' if velvet_theme else last.get('action')=='start' and last.get('status')=='sent')
        btn(row['name'],18,y,444,62,COLORS[4],True,active,True)
    if offset>0:btn('‹',18,416,100,48)
    if offset+4<len(rows):btn('›',362,416,100,48)
    text(str(offset//4+1)+' / '+str((len(rows)+3)//4),240,441,18,MUTED,'center')



# Barlow Condensed Bold glyph subset (SIL OFL; license bundled).
# Original glyph outlines, reduced to integer 1000-em polygons. Orbit only.
ORBIT_GLYPHS={
    'A':(482, '4gECMgBFAQsANQFrADUBbQA0AW4AMwFvADEBcAAvAXAAsABwAK4AcACsAG8AqwBuAKoAbQCqAGsAmgALAJkABwCXAAQAlQACAJEAAACNAAAAGAAAABMAAQAQAAIADgAFAA0ACAAOAA0AoQCxAqIAtQKkALgCpwC6AqoAvAKuALwCNQG8AjkBvAI8AboCPwG4AkEBtQJCAbEC1AENANUBCQDVAQYA0wEDANEBAQDOAQAAygEAAFIBAABOAQAASgECAEgBBABGAQcARQELABgAwgDdABwB3QAeAd0AHwHeACAB3wAgAeAAIAHiAPEA8wHxAPQB8AD1Ae8A9gHvAPYB7gD2Ae0A9gHtAPYB7AD1AesA9AHrAPMBvgDiAL4A4AC/AN8AvwDeAMEA3QDCAN0A'),
    'B':(470, '1gEDOwD1AAAAOAAAADYAAAA0AAEAMwABADEAAgAwAAQALgAFAC0ABwAtAAgALAAKACwADAAsALACLACyAi0AtAItALUCLgC3AjAAuAIxALoCMwC7AjQAuwI2ALwCOAC8At8AvAIFAboCKAG0AkcBqwJjAZ0CfAGMApABdwKgAV4CqwFBArIBIQK0Af0BsQHYAakBtgGcAZoBiAGBAXABbQFvAWwBbgFrAW4BaQFuAWgBbwFnAYsBTgGiATIBsQEQAbsB6wC+AcEAvAGeALUBfQCqAWEAmgFIAIYBMgBuASAAVAESADcBCAAXAQIA9QAAACIAuQA+ArkAoQG5AJ8BugCeAbsAnQG8AJwBvgCcAeIAnAHvAJ0B+wCfAQUBpAEPAaoBFwGyAR4BuwEjAcYBJwHSASkB3wEqAe4BKQH+AScBDAIjARgCHgEjAhgBLQIPATUCBgE7AvsAPwLvAEIC4gBDAr4AQwK8AEMCuwBCAroAQQK5AEACuQA+AiIAMQHWADAB5wAuAfYAKgEEASUBEQEeARwBFgElAQ0BLQEDATIB9wA1AesANgG+ADYBvAA2AbsANQG6ADQBuQAzAbkAMQG5AH8AuQB9ALoAfAC7AHsAvAB6AL4AegDqAHoA9wB7AAIBfgANAYMAFgGJAB4BkgAlAZwAKgGoAC4BtgAwAcUAMQHWAA=='),
    'C':(464, '0AEBfAAiAL0AIgABAiQAIwIrAEICNgBfAkUAeAJYAI8CcACiAooAsQKnALwCxgDCAukAxAIMAcICLAG8AkkBsQJjAaICegGPAo4BeAKdAV8CqAFCAq8BIwKxAQECsQH2AbEB9AGwAfIBsAHxAa8B7wGuAe4BrAHsAaoB6wGpAesBpwHqAaUB6gEwAeUBLAHlASgB5wEmAekBJAHsASQB8AEkAQoCIwEVAiEBHwIeASkCGgExAhQBOQINAT8CBQFFAv0ASALzAEoC6QBLAt8ASgLWAEgCzQBFAsYAPwK/ADkCuQAxArUAKQKyAB8CsAAVAq8ACgKvALEAsACmALIAnAC1AJIAuQCKAL8AggDGAHwAzQB3ANYAdADfAHIA6QBxAPMAcgD9AHQABQF3AA0BfAAUAYIAGgGKAB4BkgAhAZwAIwGmACQBsQAkAcwAJAHOACUB0AAlAdEAJgHTACgB1AApAdYAKwHXACwB1wAuAdgAMAHYAKUB0wCnAdMAqQHSAKoB0gCsAdEArgHQAK8BzgCwAcwAsAHLALEByQCxAccAsQG9AK8BmgCoAXsAnQFeAI4BRAB6AS4AYwEaAEgBCwArAQEADAH6/+kA+P/GAPr/pwABAIoACwBwABoAWAAuAEUARAA2AF4AKwB7ACQAmgAiAL0A'),
    'D':(476, '3AECLQAsAAwALACwAiwAsgItALQCLQC1Ai4AtwIwALgCMQC6AjMAuwI0ALsCNgC8AjgAvALtALwCEAG6AjABtAJNAakCaAGaAn8BhwKTAXACogFXAq0BOwK0ARwCtgH6AbYBwgC0AaAArQGBAKIBZQCTAUwAfwE1AGgBIgBNARMAMAEIABABAgDtAAAAOAAAADYAAAA0AAEAMwABADEAAgAwAAQALgAFAC0ABwAtAAgALAAKACwADAAjAL4AeQDrAHoA9QB7AP8AfgAIAYMAEAGJABcBkQAdAZoAIgGlACYBsAAoAb0AKQHLACkB8QEoAQACJgENAiMBGQIeASQCGAEtAhEBNQIIATsC/wA/AvUAQgLqAEMCvgBDArwAQwK7AEICugBBArkAQAK5AD4CuQB+ALkAfAC6AHsAuwB6ALwAeQC+AHkA'),
    'E':(438, 'tgEBcQCPAUMCvgBDArwAQwK7AEICugBBArkAQAK5AD4CuQCgAbkAngG6AJ0BuwCcAbwAmwG+AJsBNgGbATgBmwE6AZoBOwGaAT0BmQE+AZgBQAGWAUEBlAFBAZMBQgGRAUIBjwFCAS4BQgEsAUEBKgFBASkBQAEnAT4BJgE9ASQBOwEjAToBIwE4ASIBNgEiAb4AIgG8ACIBuwAhAboAIAG5AB8BuQAdAbkAfgC5AHwAugB7ALsAegC8AHkAvgB5AI8BeQCRAXkAkwF4AJQBeACWAXcAmAF2AJkBdACaAXIAmgFxAJsBbwCbAW0AmwEMAJsBCgCaAQgAmgEHAJkBBQCYAQQAlgECAJQBAQCTAQEAkQEAAI8BAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMACwAsAIsALICLQC0Ai0AtQIuALcCMAC4AjEAugIzALsCNAC7AjYAvAI4ALwCjwG8ApEBvAKTAbsClAG7ApYBugKYAbgCmQG3ApoBtQKaAbQCmwGyApsBsAKbAU8CmwFNApoBSwKaAUoCmQFIApgBRgKWAUUClAFEApMBRAKRAUMCjwFDAg=='),
    'F':(421, 'pQEBYACOAUMCvgBDArwAQwK7AEICugBBArkAQAK5AD4CuQCgAbkAngG6AJ0BuwCcAbwAmwG+AJsBNQGbATcBmwE5AZoBOgGaATwBmQE+AZgBPwGWAUABlAFAAZMBQQGRAUEBjwFBAS4BQQEsAUABKgFAASkBPwEnAT4BJgE8ASQBOgEjATkBIwE3ASIBNQEiAb4AIgG8ACIBuwAhAboAIAG5AB8BuQAdAbkADAC5AAoAuAAIALgABwC3AAUAtgAEALQAAgCyAAEAsQABAK8AAACtAAAAOAAAADYAAAA0AAEAMwABADEAAgAwAAQALgAFAC0ABwAtAAgALAAKACwADAAsALACLACyAi0AtAItALUCLgC3AjAAuAIxALoCMwC7AjQAuwI2ALwCOAC8Ao4BvAKQAbwCkgG7ApMBuwKVAboClgG4ApgBtwKZAbUCmQG0ApoBsgKaAbACmgFPApoBTQKZAUsCmQFKApgBSAKWAUYClQFFApMBRAKSAUQCkAFDAo4BQwI='),
    'G':(467, '0wEBkgAiALUAIgAHAiQAKAIrAEYCNgBiAkUAewJYAJACcACjAooAsQKnALwCxgDCAukAxAIMAcICKwG8AkgBsQJjAaMCegGQAo4BegKdAWECqAFFAq8BJwKxAQYCsQHgAbEB3gGwAdwBsAHbAa8B2QGuAdgBrAHWAaoB1QGpAdUBpwHUAaUB1AEwAdQBLgHUASwB1QErAdUBKQHWASgB2AEmAdkBJQHbASUB3AEkAd4BJAHgASQBCAIjARQCIQEeAh4BKAIaATECFAE4Ag0BPwIFAUQC/QBIAvMASgLpAEsC3wBKAtYASALNAEQCxgA/Ar8AOAK5ADECtQAoArIAHgKwABQCrwAIAq8AtACwAKgAsgCeALUAlAC5AIsAvwCEAMYAfQDNAHgA1gB0AN8AcgDpAHEA8wByAP0AdAAFAXgADQF9ABQBhAAaAYsAHgGUACEBngAjAagAJAG0ACQBBAEkAQYBIwEHASIBCAEhAQkBHwEJAfMACQHxAAkB7wAKAe4ACgHsAAsB6gAMAekADgHoABAB6AARAecAEwHnABUB5wBuAecAcAHoAHIB6ABzAekAdQHqAHYB7AB4Ae4AeQHvAHkB8QB6AfMAegGlAXoBpwF6AakBeQGqAXkBrAF4Aa4BdgGvAXUBsAFzAbABcgGxAXABsQFuAbEBtQCvAZQAqAF2AJ0BWgCOAUEAegEsAGMBGQBIAQsAKwEAAAwB+v/pAPj/xgD6/6cAAACKAAsAcAAZAFgALABFAEEANgBaACsAdgAkAJQAIgC1AA=='),
    'H':(480, '4AEBcQAzAbwCqAG8AqoBvAKsAbsCrQG7Aq8BugKwAbgCsgG3ArMBtQKzAbQCtAGyArQBsAK0AQwAtAEKALMBCACzAQcAsgEFALABBACvAQIArQEBAKwBAQCqAQAAqAEAADMBAAAxAQAALwEBAC4BAQAsAQIAKgEEACkBBQAoAQcAKAEIACcBCgAnAQwAJwEdAScBHwEmASABJQEhASQBIgEiASIBvgAiAbwAIgG7ACEBugAgAbkAHwG5AB0BuQAMALkACgC4AAgAuAAHALcABQC2AAQAtAACALIAAQCxAAEArwAAAK0AAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMACwAsAIsALICLQC0Ai0AtQIuALcCMAC4AjEAugIzALsCNAC7AjYAvAI4ALwCrQC8Aq8AvAKxALsCsgC7ArQAugK2ALgCtwC3ArgAtQK4ALQCuQCyArkAsAK5AKABuQCeAboAnQG7AJwBvACbAb4AmwEiAZsBJAGbASUBnAEmAZ0BJwGeAScBoAEnAbACJwGyAigBtAIoAbUCKQG3AioBuAIsAboCLgG7Ai8BuwIxAbwCMwG8Ag=='),
    'I':(230, '5gABLQAsAAwALACwAiwAsgItALQCLQC1Ai4AtwIwALgCMQC6AjMAuwI0ALsCNgC8AjgAvAKtALwCrwC8ArEAuwKyALsCtAC6ArYAuAK3ALcCuAC1ArgAtAK5ALICuQCwArkADAC5AAoAuAAIALgABwC3AAUAtgAEALQAAgCyAAEAsQABAK8AAACtAAAAOAAAADYAAAA0AAEAMwABADEAAgAwAAQALgAFAC0ABwAtAAgALAAKACwADAA='),
    'J':(452, 'xAEBVwAOALQADgD5AA4A+wAPAP0ADwD+ABAAAAESAAIBEwADARUABAEWAAQBGAAFARoABQGPAAUBkQAFAZMABAGUAAQBlgADAZgAAgGZAAABmgD+AJoA/QCbAPsAmwD5AJsAsgCcAKcAnQCdAKAAkwClAIsAqgCDALAAfQC4AHcAwAB0AMgAcgDSAHEA3AByAOUAdADtAHcA9QB9APwAgwABAYsABQGTAAkBnQAKAacACwGyAAsBsAILAbICDAG0AgwBtQINAbcCDgG4AhABugISAbsCEwG7AhUBvAIXAbwCjAG8Ao4BvAKQAbsCkQG7ApMBugKUAbgClgG3ApcBtQKXAbQCmAGyApgBsAKYAbQAlgGTAI8BdQCEAVoAdQFBAGIBLABKARkAMAELABQBAAD0APr/0gD4/7AA+v+RAAAAdQALAFsAGQBEACwAMQBBACEAWgAXAHUAEACTAA4AtAA='),
    'K':(491, '6wEBcQAsAAwALACwAiwAsgItALQCLQC1Ai4AtwIwALgCMQC6AjMAuwI0ALsCNgC8AjgAvAKtALwCrwC8ArEAuwKyALsCtAC6ArYAuAK3ALcCuAC1ArgAtAK5ALICuQCwArkAtAG5ALMBuQCxAboAsAG7ALABvACwAbwArwG9ALABvgCxAb8AsgG/ALMBQAGzAkIBtgJFAbkCRwG7AksBvAJOAbwCygG8As0BvALPAbsC0QG7AtIBugLUAbgC1AG3AtUBtQLVAbMC1AGxAtMBrgI/AY4BPwGMAT4BiwE+AYoBPgGJAT4BiAHbAQ4A2wENANwBDADcAQsA3AEKANwBCADcAQUA2gEDANgBAQDWAQAA0gEAAFUBAABRAQAATQEBAEsBAwBJAQYARwEJAN8ADwHfABAB3gARAd0AEQHdABIB3AASAdsAEQHaABEB2gAQAdkAEAHYAA8BuwDbALoA2QC6ANgAuQDXALkA1gC5ANUAuQAMALkACgC4AAgAuAAHALcABQC2AAQAtAACALIAAQCxAAEArwAAAK0AAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMAA=='),
    'L':(426, 'qgEBPgAsAAwALACwAiwAsgItALQCLQC1Ai4AtwIwALgCMQC6AjMAuwI0ALsCNgC8AjgAvAKtALwCrwC8ArEAuwKyALsCtAC6ArYAuAK3ALcCuAC1ArgAtAK5ALICuQCwArkAfgC5AHwAugB7ALsAegC8AHkAvgB5AJABeQCSAXkAlAF4AJUBeACXAXcAmAF2AJoBdACbAXIAmwFxAJwBbwCcAW0AnAEMAJwBCgCbAQgAmwEHAJoBBQCYAQQAlwECAJUBAQCUAQEAkgEAAJABAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMAA=='),
    'M':(548, 'JAIBdgB7AbwC7wG8AvEBvALzAbsC9AG7AvYBugL4AbgC+QG3AvoBtQL6AbQC+wGyAvsBsAL7AQwA+wEKAPoBCAD6AQcA+QEFAPgBBAD2AQIA9AEBAPMBAQDxAQAA7wEAAHoBAAB4AQAAdgEBAHUBAQBzAQIAcgEEAHABBQBvAQcAbwEIAG4BCgBuAQwAbgHNAW4BzgFuAdABbQHQAW0B0QFsAdEBawHRAWoB0QFqAdABaQHPAWgBzgEaAUQBGAFBARYBPwEVAT0BEwE8ARIBPAERATwBDwE9AQ4BPwEMAUEBCgFEAbwAzgG7AM8BugDQAboA0QG5ANEBuADRAbcA0QG3ANABtgDQAbYAzgG2AM0BtgAMALYACgC1AAgAtQAHALQABQCyAAQAsQACAK8AAQCuAAEArAAAAKoAAAA1AAAAMwAAADEAAQAwAAEALgACACwABAArAAUAKgAHACoACAApAAoAKQAMACkAsAIpALICKgC0AioAtQIrALcCLAC4Ai4AugIwALsCMQC7AjMAvAI1ALwCqAC8AqwAvAKvALsCsgC5ArUAtwK3ALQCEAEVAhEBFAISARMCFAETAhUBFAIWARUCbAG0Am4BtwJwAbkCcwG7AncBvAJ7AbwC'),
    'N':(514, 'AgIBZQBWAbwCygG8AswBvALOAbsCzwG7AtEBugLSAbgC1AG3AtUBtQLVAbQC1gGyAtYBsALWAQwA1gEKANUBCADVAQcA1AEFANIBBADRAQIAzwEBAM4BAQDMAQAAygEAAEYBAABCAQAAPwECAD0BBAA6AQYAOQEKAL0AjQG9AI4BvACPAbsAjwG6AJABugCQAbkAjwG4AI8BtwCOAbcAjQG3AIwBuAAMALgACgC3AAgAtwAHALYABQC0AAQAswACALEAAQCwAAEArgAAAKwAAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMACwAsAIsALICLQC0Ai0AtQIuALcCMAC4AjEAugIzALsCNAC7AjYAvAI4ALwCuwC8Ar8AvALCALoCxAC4AscAtgLIALICRQEvAUUBLgFGAS0BRwEtAUgBLAFIASwBSQEtAUoBLQFLAS4BSwEvAUsBMAFKAbACSgGyAksBtAJLAbUCTAG3Ak4BuAJPAboCUQG7AlIBuwJUAbwCVgG8Ag=='),
    'O':(473, '2QECKwAiAL4AIgD+ASQAIQIrAEACNgBdAkUAdwJZAI4CcAChAosAsQKoALsCyQDCAuwAxAIPAcICMAG7Ak0BsQJoAaECgAGOApMBdwKjAV0CrgFAArUBIQK3Af4BtwG+ALUBmwCuAXwAowFfAJMBRQCAAS4AaAEbAE0BCwAwAQEADwH6/+wA+P/JAPr/qAABAIsACwBwABsAWQAuAEUARQA2AF8AKwB8ACQAmwAiAL4AKwAqAbgAKgEEAikBEAInARwCJAEmAh8BLwIZATgCEgE/AgoBRAIBAUgC9wBKAuwASwLhAEoC1wBIAs8ARALHAD8CwAA4AroALwK1ACYCsgAcArAAEAKvAAQCrwC4ALAArACyAKAAtQCWALoAjQDAAIQAxwB9AM8AeADXAHQA4QByAOwAcQD3AHIAAQF0AAoBeAASAX0AGQGEAB8BjQAkAZYAJwGgACkBrAAqAbgA'),
    'P':(465, '0QECQgC9AegBuwHEAbUBpAGrAYYBnQFrAYsBUwF2AT8BXgEvAUQBJAEnAR0BCAEbAb0AGwG7ABsBugAaAbkAGQG4ABgBuAAWAbgADAC4AAoAtwAIALcABwC2AAUAtAAEALMAAgCxAAEAsAABAK4AAACsAAAANwAAADUAAAAzAAEAMgABADAAAgAuAAQALQAFACwABwAsAAgAKwAKACsADAArALECKwCzAiwAtQIsALYCLQC4Ai4AugIwALsCMgC8AjMAvAI1AL0CNwC9AgEBvQIXAbwCKwG5Aj8BswJRAawCYwGiAnMBlgKCAYkCkAF6ApsBaQKmAVYCrgFDArUBLgK5ARcCvAEAAr0B6AEiADAB5QEvAfYBLQEFAikBEwIkAR8CHAEqAhQBMwILAToCAQE/AvUAQgLpAEMCvQBDArsAQwK6AEICuQBBArgAQAK4AD4CuACOAbgAjAG5AIsBugCKAbsAiQG9AIkB6QCJAfUAigEBAY0BCwGSARQBmQEcAaIBJAGsASkBuAEtAcYBLwHVATAB5QE='),
    'Q':(461, 'zQECUQCrAfcBqwHFAKoBqgCmAZAAnwF4AJYBYQCKAUwAfQE5AG0BKABbARoARwEOADEBBAAwAQMALgEDAC4BAgAtAQAALQH//y0Bqv8tAaj/LAGm/ywBpf8rAaP/KgGi/ygBoP8mAZ//JQGf/yMBnv8hAZ7/rACe/6oAnv+oAJ//pwCf/6UAoP+kAKL/ogCj/6EApf+hAKb/oACo/6AAqv+gAP//oAAAAJ8AAgCfAAMAnQADAJwABACGAA4AcgAaAGAAKABQADkAQgBMADcAYQAuAHgAJwCQACMAqgAiAMUAIgD3ASMADwImACUCKwA7AjIATwI6AGICRQB0AlEAhAJfAJMCbwCfAoAAqgKSALQCpQC7AroAwALPAMMC5gDEAggBwgIoAbsCRAGwAl4BoAJ1AYwCiAFzApgBWQKiATsCqQEaAqsB9wEqAK8AtgCwAKoAsQCfALQAlQC5AIwAvgCEAMQAfQDMAHgA1AB0ANwAcgDmAHEA8AByAPgAdAABAXgACAF9AA4BhAAUAYwAGAGVABwBnwAdAaoAHgG2AB4BBgIdARICHAEdAhgBJwIUATACDgE4AggBPwIBAUQC+ABIAvAASgLmAEsC3ABKAtQASALMAEQCxAA/Ar4AOAK5ADACtAAnArEAHQKwABICrwAGAg=='),
    'R':(471, '1wECXwAyAQoA5QAeAeQAHwHjACEB4gAhAeEAIgHgACIBvgAiAbwAIgG7ACEBugAgAbkAHwG5AB0BuQAMALkACgC4AAgAuAAHALcABQC2AAQAtAACALIAAQCxAAEArwAAAK0AAAA4AAAANgAAADQAAQAzAAEAMQACADAABAAuAAUALQAHAC0ACAAsAAoALAAMACwAsAIsALICLQC0Ai0AtQIuALcCMAC4AjEAugIzALsCNAC7AjYAvAI4ALwCAgG8AhgBuwIsAbgCQAGyAlIBqwJkAaICdAGWAoMBiQKRAXoCnAFpAqYBVwKvAUMCtgEuAroBGAK9AQECvgHpAb0B0gG6AbwBtgGnAbABlAGoAYEBngFwAZMBYAGGAVIBeAFGAWkBOwFoATsBaAE6AWcBOgFmATkBZgE4AWYBOAFmATcBZgE3AWYBNgFmATUBwgEOAMMBCgDDAQYAwQEEAL8BAgC8AQAAuAEAAEABAAA8AQAAOAECADYBBAA0AQYAMgEKACIAuQA+ArkAkwG5AJEBugCQAbsAjwG8AI4BvgCOAesAjgH3AI8BAgGSAQwBlwEVAZ4BHgGmASUBsQEqAb0BLgHKATAB2AExAegBMAH4AS4BBwIqARQCJQEgAh4BKgIVATMCDAE6AgIBPwL3AEIC6wBDAr4AQwK8AEMCuwBCAroAQQK5AEACuQA+Ag=='),
    'S':(444, 'vAEBtgAeAK8AHgDMAB4AzgAfANAAHwDRACAA0wAiANQAIwDWACUA1wAmANcAKADYACoA2ACdANgAnwDYAKEA1wCiANcApADWAKYA1ACnANMAqADRAKgA0ACpAM4AqQDMAKkAtgCqAKoArACfAK8AlQCzAIwAuQCEAMAAfQDHAHgAzwB0ANgAcgDhAHEA6gByAPMAdAD7AHcAAgF9AAkBgwAPAYsAEwGTABYBnQAYAacAGQGyABgBvgAWAckAEgHTAAwB3QAFAeYA+wDvAO8A+gDfAAcBzQAVAbcAJQGkADMBkgBBAYIATQFzAFkBZgBlAVoAcQFPAH0BRACLAToAmgExAKoBKQC7ASMAzQEfAOABHAD0ARsACQIdACoCIwBIAi4AYwI9AHsCUACRAmcAowKAALICnAC8ArsAwgLcAMQC/gDCAh0BvAI5AbECUwGiAmoBjwJ9AXgCjAFfApYBRAKdASUCnwEEAp8B7AGfAeoBngHoAZ4B5wGdAeUBnAHkAZoB4gGYAeEBlwHhAZUB4AGTAeABIAHgAR4B4AEcAeEBGwHhARkB4gEYAeQBFgHlARUB5wEVAegBFAHqARQB7AEUAQcCEwETAhIBHgIOASgCCgExAgQBOAL+AD8C9wBEAu4ASALmAEoC3ABLAtMASgLKAEgCwgBFArsAQAK1ADoCsAAyAqsAKQKoACACpwAVAqYACQKnAP0BqQDyAa0A6AGyAN0BuQDUAcIAygHOAL8B3QCyAe8ApAEEAZQBHAGCATEBcgFDAWMBVAFWAWIBSgFuAT4BeAEyAYIBJQGLARgBkgEKAZkB/ACeAe0AoQHcAKMBywCkAbgAogGWAJsBdwCRAVsAgQFCAG4BLABXARkAPQELACEBAAACAfr/4AD4/8kA+f+0APz/nwAAAIwABwB6AA8AaQAZAFoAJABMADEAQABAADYAUAAtAGEAJwBzACIAhgAfAJoAHgCvAA=='),
    'T':(468, '1AEBTwC8AbACvAFPArwBTQK7AUsCuwFKAroBSAK4AUYCtwFFArUBRAK0AUQCsgFDArABQwIzAUMCMQFDAjABQgIvAUECLgFAAi4BPgIuAQwALgEKAC0BCAAtAQcALAEFACoBBAApAQIAJwEBACYBAQAkAQAAIgEAAK0AAACrAAAAqQABAKgAAQCmAAIApAAEAKMABQCiAAcAogAIAKEACgChAAwAoQA+AqEAQAKgAEECnwBCAp4AQwKcAEMCJABDAiIAQwIgAEQCHwBEAh0ARQIcAEYCGgBIAhkASgIZAEsCGABNAhgATwIYALACGACyAhkAtAIZALUCGgC3AhwAuAIdALoCHwC7AiAAuwIiALwCJAC8ArABvAKyAbwCtAG7ArUBuwK3AboCuAG4AroBtwK7AbUCuwG0ArwBsgK8AbAC'),
    'U':(479, '3wEBVwApAMcAKQCwAikAsgIqALQCKgC1AisAtwIsALgCLgC6AjAAuwIxALsCMwC8AjUAvAKqALwCrAC8Aq4AuwKvALsCsQC6ArIAuAK0ALcCtQC1ArUAtAK2ALICtgCwArYAuQC3AK0AuQChALwAlwDAAI0AxgCFAM0AfgDUAHgA3QB0AOYAcgDwAHEA+gByAAMBdAALAXgAEwF+ABoBhQAfAY0AIwGXACcBoQAoAa0AKQG5ACkBsAIpAbICKgG0AioBtQIrAbcCLAG4Ai4BugIwAbsCMQG7AjMBvAI1AbwCqgG8AqwBvAKuAbsCrwG7ArEBugKyAbgCtAG3ArUBtQK1AbQCtgGyArYBsAK2AccAtAGjAK0BggCiAWQAkwFJAIABMABoARwATgEMADIBAQASAfr/8AD4/80A+v+uAAEAkQAMAHcAHABgADAATABJAD0AZAAyAIIAKwCjACkAxwA='),
    'V':(488, '6AEBMQCmAAsAFwCvAhYAswIWALYCGAC5AhoAuwIdALwCIQC8AqIAvAKmALwCqgC6AqwAuAKuALUCrwCxAvQA+QD0APgA9QD2APYA9gD2APUA9wD1APgA9QD4APYA+QD2APoA+AD6APkAPQGxAj4BtQJAAbgCQgG6AkYBvAJKAbwCxwG8AswBuwLPAboC0QG3AtIBtALRAa8CQQELAEABBwA+AQQAOwECADgBAAA0AQAAswAAAK8AAACsAAIAqQAEAKcABwCmAAsA'),
    'W':(689, 'sQIBXwCcAAsAFQCvAhQAswIUALYCFgC5AhgAuwIbALwCHwC8ApkAvAKdALwCoQC6AqMAuAKlALUCpgCxAt8ASQHfAEgB4ABGAeEARgHhAEUB4gBFAeMARQHjAEYB5ABGAeUASAHlAEkBGwGxAhwBtQIeAbgCIAG6AiQBvAIoAbwCjQG8ApEBvAKVAboClwG4ApkBtQKaAbEC1QFJAdUBSAHWAUYB1wFGAdcBRQHYAUUB2QFFAdkBRgHaAUYB2wFIAdsBSQEOArECDwK1AhECuAITAroCFwK8AhsCvAKRArwClgK7ApkCugKbArcCnAK0ApwCrwIdAgsAHAIHABoCBAAYAgIAFAIAABACAACkAQAAoAEAAJwBAgCaAQQAmAEHAJcBCwBcAX0BXAF+AVsBgAFaAYABWgGBAVkBgQFYAYEBWAGAAVcBgAFWAX4BVgF9ASEBCwAgAQcAHgEEABwBAgAYAQAAFAEAAKkAAAClAAAAogACAJ8ABACdAAcAnAALAA=='),
    'X':(475, '2wEBZwAaAA4AogBbAaIAXAGiAF0BogBfAaIAYAGiAGEBGgCuAhoArwIZALACGQCxAhkAsgIZALQCGQC3AhsAuQIdALsCHwC8AiMAvAKbALwCnwC8AqIAugKkALgCpwC2AqgAsgLrAPIB6wDxAewA8AHtAO8B7QDvAe4A7wHvAO8B7wDvAfAA8AHxAPEB8QDyATQBsgI1AbYCOAG4AjoBugI9AbwCQQG8ArgBvAK7AbwCvQG7Ar8BuwLAAbkCwQG4AsIBtgLCAbQCwgGyAsIBsALBAa4COQFhATkBYAE5AV8BOQFdATkBXAE5AVsBwQEOAMEBDQDCAQwAwgELAMIBCgDCAQgAwgEFAMABAwC+AQEAvAEAALgBAABBAQAAPQEAADoBAgA4AQQANQEGADQBCgDxAMkA8QDKAPAAywDvAMwA7wDMAO4AzADtAMwA7QDMAOwAywDrAMoA6wDJAKcACgCmAAYAowAEAKEAAgCeAAAAmgAAACMAAAAgAAAAHgABABwAAQAbAAMAGgAEABkABgAZAAgAGQAKABkADAAaAA4A'),
    'Y':(474, '2gEBSACmAA0ApgARAaUAFwEZAK4CGQCvAhgAsAIYALECGACyAhgAswIYALYCGgC5AhwAuwIfALwCIwC8Ap4AvAKiALwCpgC6AqgAuAKqALYCrACyAuoAwwHqAMIB6wDBAewAwAHsAMAB7QDAAe4AwAHuAMAB7wDBAfAAwgHwAMMBLgGyAjABtgIyAbgCNAG6AjgBvAI8AbwCtwG8ArkBvAK7AbsCvQG7Ar8BugLAAbgCwQG3AsIBtQLCAbMCwgGxAsEBrgI0ARcBMwERATMBDQAzAQsAMgEJADIBCAAxAQYAMAEEAC4BAwAsAQIAKwECACkBAQAnAQEAsgABALAAAQCuAAIArQACAKsAAwCqAAQAqAAGAKcACACnAAkApgALAKYADQA='),
    'Z':(412, 'nAEBZQAUAAwAFABxABQAdAAUAHcAFQB6ABYAfQAXAIAA7QA9Au0APgLtAD8C7QBAAu0AQQLtAEIC7QBCAuwAQgLrAEMC6gBDAukAQwIgAEMCHgBDAhwARAIbAEQCGQBFAhgARgIWAEgCFQBKAhUASwIUAE0CFABPAhQAsAIUALICFQC0AhUAtQIWALcCGAC4AhkAugIbALsCHAC7Ah4AvAIgALwCeAG8AnoBvAJ8AbsCfQG7An8BugKAAbgCggG3AoMBtQKDAbQChAGyAoQBsAKEAUsChAFIAoQBRQKDAUICggE/AoEBPAKrAH8AqwB+AKsAfQCrAHwAqwB7AKsAegCrAHoArAB6AK0AeQCuAHkArwB5AHgBeQB6AXkAfAF4AH0BeAB/AXcAgAF2AIIBdACDAXIAgwFxAIQBbwCEAW0AhAEMAIQBCgCDAQgAgwEHAIIBBQCAAQQAfwECAH0BAQB8AQEAegEAAHgBAAAgAAAAHgAAABwAAQAbAAEAGQACABgABAAWAAUAFQAHABUACAAUAAoAFAAMAA=='),
    'Ä':(482, '4gEEMgBFAQsANQFrADUBbQA0AW4AMwFvADEBcAAvAXAAsABwAK4AcACsAG8AqwBuAKoAbQCqAGsAmgALAJkABwCXAAQAlQACAJEAAACNAAAAGAAAABMAAQAQAAIADgAFAA0ACAAOAA0AoQCxAqIAtQKkALgCpwC6AqoAvAKuALwCNQG8AjkBvAI8AboCPwG4AkEBtQJCAbEC1AENANUBCQDVAQYA0wEDANEBAQDOAQAAygEAAFIBAABOAQAASgECAEgBBABGAQcARQELABgAwgDdABwB3QAeAd0AHwHeACAB3wAgAeAAIAHiAPEA8wHxAPQB8AD1Ae8A9gHvAPYB7gD2Ae0A9gHtAPYB7AD1AesA9AHrAPMBvgDiAL4A4AC/AN8AvwDeAMEA3QDCAN0AKQD+AEUD/wBSAwIBXwMGAWoDDAF1AxQBfgMdAYYDKAGMAzMBkANAAZMDTQGUA1oBkwNnAZADcgGMA30BhgOGAX4DjgF1A5QBagOYAV8DmwFSA5wBRQObATgDmAEsA5QBIAOOARYDhgEMA3wBBANyAf4CZgH6AloB9wJNAfYCQAH3AjQB+gIoAf4CHgEEAxQBDAMMARYDBgEgAwIBLAP/ADgD/gBFAykARgBFA0cAUgNKAF8DTgBqA1QAdQNcAH4DZQCGA3AAjAN7AJADiACTA5UAlAOiAJMDrwCQA7oAjAPFAIYDzgB+A9YAdQPcAGoD4ABfA+MAUgPkAEUD4wA4A+AALAPcACAD1gAWA84ADAPEAAQDugD+Aq4A+gKiAPcClQD2AogA9wJ8APoCcAD+AmYABANcAAwDVAAWA04AIANKACwDRwA4A0YARQM='),
    'Ö':(473, '2QEEKwAiAL4AIgD+ASQAIQIrAEACNgBdAkUAdwJZAI4CcAChAosAsQKoALsCyQDCAuwAxAIPAcICMAG7Ak0BsQJoAaECgAGOApMBdwKjAV0CrgFAArUBIQK3Af4BtwG+ALUBmwCuAXwAowFfAJMBRQCAAS4AaAEbAE0BCwAwAQEADwH6/+wA+P/JAPr/qAABAIsACwBwABsAWQAuAEUARQA2AF8AKwB8ACQAmwAiAL4AKwAqAbgAKgEEAikBEAInARwCJAEmAh8BLwIZATgCEgE/AgoBRAIBAUgC9wBKAuwASwLhAEoC1wBIAs8ARALHAD8CwAA4AroALwK1ACYCsgAcArAAEAKvAAQCrwC4ALAArACyAKAAtQCWALoAjQDAAIQAxwB9AM8AeADXAHQA4QByAOwAcQD3AHIAAQF0AAoBeAASAX0AGQGEAB8BjQAkAZYAJwGgACkBrAAqAbgAKQD4AEQD+QBRA/wAXgMAAWkDBgF0Aw4BfQMXAYUDIgGLAy0BjwM6AZIDRwGTA1QBkgNhAY8DbAGLA3cBhQOAAX0DiAF0A44BaQOSAV4DlQFRA5YBRAOVATcDkgErA44BHwOIARUDgAEMA3YBAwNsAf0CYAH5AlQB9gJHAfUCOgH2Ai4B+QIiAf0CGAEDAw4BDAMGARUDAAEfA/wAKwP5ADcD+ABEAykAQABEA0EAUQNEAF4DSABpA04AdANWAH0DXwCFA2oAiwN1AI8DggCSA48AkwOcAJIDqQCPA7QAiwO/AIUDyAB9A9AAdAPWAGkD2gBeA90AUQPeAEQD3QA3A9oAKwPWAB8D0AAVA8gADAO+AAMDtAD9AqgA+QKcAPYCjwD1AoIA9gJ2APkCagD9AmAAAwNWAAwDTgAVA0gAHwNEACsDQQA3A0AARAM='),
    'Ü':(479, '3wEDVwApAMcAKQCwAikAsgIqALQCKgC1AisAtwIsALgCLgC6AjAAuwIxALsCMwC8AjUAvAKqALwCrAC8Aq4AuwKvALsCsQC6ArIAuAK0ALcCtQC1ArUAtAK2ALICtgCwArYAuQC3AK0AuQChALwAlwDAAI0AxgCFAM0AfgDUAHgA3QB0AOYAcgDwAHEA+gByAAMBdAALAXgAEwF+ABoBhQAfAY0AIwGXACcBoQAoAa0AKQG5ACkBsAIpAbICKgG0AioBtQIrAbcCLAG4Ai4BugIwAbsCMQG7AjMBvAI1AbwCqgG8AqwBvAKuAbsCrwG7ArEBugKyAbgCtAG3ArUBtQK1AbQCtgGyArYBsAK2AccAtAGjAK0BggCiAWQAkwFJAIABMABoARwATgEMADIBAQASAfr/8AD4/80A+v+uAAEAkQAMAHcAHABgADAATABJAD0AZAAyAIIAKwCjACkAxwApAPwARQP9AFIDAAFfAwQBagMKAXUDEgF+AxsBhgMmAYwDMQGQAz4BkwNLAZQDWAGTA2UBkANwAYwDewGGA4QBfgOMAXUDkgFqA5YBXwOZAVIDmgFFA5kBOAOWASwDkgEgA4wBFgOEAQwDegEEA3AB/gJkAfoCWAH3AksB9gI+AfcCMgH6AiYB/gIcAQQDEgEMAwoBFgMEASADAAEsA/0AOAP8AEUDKQBEAEUDRQBSA0gAXwNMAGoDUgB1A1oAfgNjAIYDbgCMA3kAkAOGAJMDkwCUA6AAkwOtAJADuACMA8MAhgPMAH4D1AB1A9oAagPeAF8D4QBSA+IARQPhADgD3gAsA9oAIAPUABYDzAAMA8IABAO4AP4CrAD6AqAA9wKTAPYChgD3AnoA+gJuAP4CZAAEA1oADANSABYDTAAgA0gALANFADgDRABFAw=='),
    '0':(453, 'xQECNQAeAL8AHgD9ASAAIAInAEACMQBdAkEAeAJUAJACawCjAoUAswKhAL4CwADFAuIAxwL5AMYCDgHDAiMBvgI2AbcCSQGuAloBowJqAZcCeAGIAoQBeQKOAWcClwFUAp4BQAKjASsCpgEUAqcB/QGnAb8ApgGoAKMBkQCeAXwAlwFoAI4BVQCEAUMAeAE0AGoBJQBaARkASQEOADYBBQAjAf7/DgH5//kA9v/iAPX/wAD3/6EA/v+FAAkAawAZAFQALABBAEQAMQBfACcAfAAgAJwAHgC/ACsAGgG3ABoBBQIZARICGAEdAhQBKAIQATECCgE6AgQBQQL9AEcC9ABLAuwATQLiAE4C2ABNAtAASwLIAEcCwABBAroAOgK1ADECsAAoAq0AHQKsABICqwAFAqsAtwCsAKoArQCfALAAlAC1AIsAugCCAMAAewDIAHUA0ABxANgAbwDiAG4A7ABvAPQAcQD9AHUABAF7AAoBggAQAYsAFAGUABgBnwAZAaoAGgG3AA=='),
    '1':(284, 'HAEBOwBzALwC7AC8Au4AvALwALsC8QC7AvMAugL0ALgC9gC3AvcAtQL3ALQC+ACyAvgAsAL4AAwA+AAKAPcACAD3AAcA9gAFAPQABADzAAIA8QABAPAAAQDuAAAA7AAAAHcAAAB1AAAAcwABAHIAAQBwAAIAbgAEAG0ABQBsAAcAbAAIAGsACgBrAAwAawAuAmsALwJqADECaQAxAmgAMgJmADICGQApAhcAKQITACkCEAArAg4ALQIMADACDAA0AgkAigIJAI4CCgCRAgwAlAIPAJYCEgCYAmQAuQJnALoCagC7Am0AvAJwALwCcwC8Ag=='),
    '2':(438, 'tgEBkADIAHkAmQF5AJsBeQCdAXgAngF4AKABdwCiAXYAowF0AKQBcgCkAXEApQFvAKUBbQClAQwApQEKAKQBCACkAQcAowEFAKIBBACgAQIAngEBAJ0BAQCbAQAAmQEAACcAAAAlAAAAIwABACIAAQAgAAIAHgAEAB0ABQAcAAcAHAAIABsACgAbAAwAGwBxABsAdAAcAHgAHQB7AB4AfQAgAIAALwCUADwApQBHALMAUQC/AFgAyAB5APMAlgAaAa8APAHEAFoB1QBzAegAlAH4ALMBAgHQAQkB6wELAQQCCgERAgkBHQIGAScCAgEwAv4AOAL4AD8C8QBEAuoASALiAEoC2QBLAtAASgLIAEgCwQBEAroAPwK0ADgCrwAxAqsAKAKpAB8CpwAUAqcACQKnAOABpwDeAaYA3AGmANsBpQDZAaQA2AGiANYBoADVAZ8A1QGdANQBmwDUASQA1AEiANQBIADVAR8A1QEdANYBHADYARoA2QEZANsBGQDcARgA3gEYAOABGAAPAhwALwIjAEsCLwBmAj8AfQJTAJICagCkAoQAsgKgALwCvgDCAt8AxAL/AMICHQG8AjgBsQJRAaICZgGPAnkBeAKHAV8CkgFDApgBJAKaAQMCmQHuAZcB2gGUAcYBjwGzAYoBoAGCAY0BeQF5AW4BZQFiAVABVAE7AUcBKQE3ARMBJAH5AA4B3AD0ALsAxQB/AMQAfgDEAH0AxAB9AMQAfADEAHsAxAB6AMUAegDGAHkAxwB5AMgAeQA='),
    '3':(436, 'tAEBvQCUAd4AlAHNAJMBvQCTAa4AkQGgAJABkwCLAXcAgwFeAHgBSABqATMAWAEiAEQBEwAtAQcAFAH///gA+v/ZAPj/uQD6/5wA//+BAAgAaAAUAFIAJAA/ADcAMABMACUAYwAeAH0AGgCZABkApAAYAK8AFwC7ABcAxwAXANMAFwDXABkA2wAbAN0AHwDfACMA3wCYAN8AnADfAKAA3QCiANsApADXAKQA0wCkAMoApADBAKUAuACmALAApwCoAKkAngCrAJUArgCNALIAhgC3AIAAvQB6AMMAdgDJAHMA0QByANkAcQDhAHIA6ABzAO4AdgD1AHoA+gB/AP8AhQADAYwABgGTAAkBnAALAaUADAGzAA0BwQAOAdAADgHeAA4B7QAOAf8ADQEPAQwBHgELASsBCQE3AQcBQAEEAUgBAQFPAf0AVQH4AFoB8wBfAe0AYgHnAGUB4ABmAdkAZwHTAGYBzQBlAccAYgHBAF8BuwBaAbkAWQG3AFcBtQBXAbQAVgGzAFYBsQBWAbAAVwGuAFgBrABZAaoAWwFuAJgBbQCaAWsAmwFrAJ0BagCfAWoAoQFqAKMBagCkAWsApgFsAKcBbQCpAeYAPgLnAD8C5wBAAucAQALnAEEC5wBCAucAQwLmAEMC5QBEAuQARALjAEQCLwBEAi0ARAIrAEUCKgBFAigARgImAEgCJQBJAiQASwIkAEwCIwBOAiMAUAIjALACIwCyAiQAtAIkALUCJQC3AiYAuAIoALoCKgC7AisAuwItALwCLwC8AocBvAKJAbwCiwG7AowBuwKOAboCkAG4ApEBtwKSAbUCkgG0ApMBsgKTAbACkwFMApMBSQKSAUYCkQFDApABQAKOAT0CHgGwAR4BrwEdAa4BHQGuAR0BrQEdAawBHQGrAR0BqwEeAaoBHgGqAR8BqgEwAacBQAGiAU8BmgFdAY8BagGCAXUBcwF+AWIBhgFQAYsBPQGPASgBkQEZAZIBCgGTAfsAlAHsAJQB3gA='),
    '4':(484, '5AEBgwDWASQB1gG9ANYBuwDVAbkA1QG4ANQBtgDSAbQA0QGzAM8BsgDOAbIAzAGxAMoBsQCrAbEAqQGxAKgBsACnAa8ApgGuAKYBrACmAQwApgEKAKUBCAClAQcApAEFAKIBBAChAQIAnwEBAJ4BAQCcAQAAmgEAACUBAAAjAQAAIQEBACABAQAeAQIAHAEEABsBBQAaAQcAGgEIABkBCgAZAQwAGQGsABkBrgAYAa8AFwGwABYBsQAUAbEAGgCxABgAsQAWALIAFQCyABMAswASALQAEAC2AA8AuAAPALkADgC7AA4AvQAOAA8BDgASAQ4AFgEPABkBDwAbARAAHgGVALIClgC2ApkAuAKbALoCngC8AqIAvAIhAbwCIwG8AiUBuwInAbsCKQG6AioBuAIrAbcCLAG1AiwBswIsAbECKwGuArMANgGzADQBswAyAbQAMQG1ADABtwAwARQBMAEWATABFwExARgBMgEZATMBGQE1ARkBnQEZAZ8BGgGhARoBogEbAaQBHAGmAR4BpwEgAagBIQGoASMBqQElAakBmgGpAZwBqQGeAagBnwGoAaEBpwGiAaYBpAGkAaUBogGlAaEBpgGfAaYBnQGmATUBpgEzAacBMgGoATEBqQEwAasBMAHKATABzAEwAc4BLwHPAS8B0QEuAdIBLAHUASsB1QEpAdUBKAHWASYB1gEkAQ=='),
    '5':(439, 'twEBrgCgAdoAoAHNAKABwACfAbMAngGnAJ0BmwCaAX4AkgFjAIcBSwB5ATYAZgEjAFEBFAA5AQcAHQH//wAB+v/fAPj/wAD6/6QA/v+KAAYAcwASAF4AIABMADIAPQBGADEAXgApAHkAIwCXACAAswAgALcAIgC7ACQAvQAoAL8ALAC/AKEAvwClAL8AqQC9AKsAuwCtALcArgCzAK4AsACuAK4ArwCqAK8ApwCwAKMAtQCRALwAgwDFAHkA0QBzAN8AcQDnAHIA7gBzAPQAdgD6AHoAAAF+AAQBhAAIAYsACwGSAA4BmwAQAaQAEQGvABIBuQATAcQAEwHQABMB2wATAeQAEgHtABIB9wAQAQIBDwEOAQ0BFwEKAR8BBwEmAQMBLAH+ADEB+QA1AfMAOQHtADsB5gA9Ad8APQHRADwBxQA3AbsAMAGzACcBrgAaAa0AFgGqABMBqAARAaUADwGhAA8BKwAPASkADwEnABABJgAQASQAEQEiABIBIQAUASAAFgEgABcBHwAZAR8AGwEfALACHwCyAiAAtAIgALUCIQC3AiIAuAIkALoCJgC7AicAuwIpALwCKwC8AowBvAKOAbwCkAG7ApEBuwKTAboClAG4ApYBtwKXAbUClwG0ApgBsgKYAbACmAFPApgBTQKXAUsClwFKApYBSAKUAUYCkwFFApEBRAKQAUQCjgFDAowBQwKxAEMCrwBDAq4AQgKtAEECrABAAqwAPgKsAJYBrACVAawAlAGtAJMBrQCSAa4AkgGvAJIBsACSAbAAkgGxAJMBsgCUAbkAmgHBAKAByQCmAdEAqgHaAK4B4wCxAe0AtAH3ALYBAQG3AQsBtwEkAbUBOgGwAU8BqAFhAZwBcgGNAYABewGLAWYBkwFPAZkBNQGcARgBnQEJAZ8B/ACfAe8AoAHkAKAB2gA='),
    '6':(440, 'uAECfgChAdoAoQHRAKEBxgCgAboAoAGtAJ8BngCcAYAAlQFkAIoBTAB7ATYAaQEkAFMBFAA7AQgAIAH//wIB+v/hAPj/wgD6/6YA/v+MAAYAdQASAGAAIABNADIAPgBGADMAXgAqAHkAJQCXACQAoAAiAKoAIgC1ACEAwQAhAM4AHwARAiEAMAInAE0CMgBnAkEAfwJUAJQCagClAoMAswKfALwCvgDCAt8AxAL+AMICGwG8AjYBsgJOAaUCZAGTAnYBfgKEAWcCjwFNApUBMAKXAREClwHzAZcB8QGWAe8BlgHuAZUB7AGUAeoBkgHpAZAB6AGPAegBjQHnAYsB5wEWAecBFAHnARIB6AERAegBDwHpAQ4B6gEMAewBCwHuAQsB7wEKAfEBCgHzAQoBCQIJARMCCAEdAgUBJgICAS4C/QA2AvgAPALyAEIC7ABFAuYARwLfAEgC1wBHAs8ARQLHAEICwQA9ArsANgK2AC8CsgAnAq8AHgKuABQCrQAJAq0ApAGtAKMBrQCiAa4AoQGuAKEBrwCgAbAAoAGxAKABsQChAbIAoQGzAKIBwQCsAc8AtAHeALoB7gC9Af4AvgEZAbwBMgG3AUgBrQFcAaEBbgGQAX4BfAGKAWYBlAFOAZoBMwGdARUBngELAaABAAGgAfQAoQHoAKEB2gA9ABIB5AASAe8AEQH7ABEBBwEPARQBDgEiAQwBKwEKATMBBwE6AQMBQAH/AEYB+gBLAfQATgHuAFEB5wBSAeAAUwHYAFIB0QBRAcsATgHFAEoBwABGAbsAQAG3ADkBtAAyAbIAKQGwACABrwARAa4ABAGtAPgArQDtAK0A5ACtANoArQDPAK4AwgCvALUAsACmALIAnAC0AJMAtwCLALsAhADAAH4AxQB5AMsAdQDRAHIA2ABxAOAAcADoAHEA7wByAPUAdQD7AHoAAAF/AAUBhQAJAY0ADAGVAA4BnwAQAakAEQG7ABEByQASAdUAEgHeABIB5AA='),
    '7':(407, 'lwEBUABTAA4A9gA9AvYAPwL2AEEC9gBCAvQAQwLyAEMChABDAoIAQwKBAEICgABBAn8AQAJ/AD4CfwAbAn8AGQJ+ABcCfgAWAn0AFAJ8ABICegARAngAEAJ3ABACdQAPAnMADwIZAA8CFwAPAhUAEAIUABACEgARAhAAEgIPABQCDgAWAg4AFwINABkCDQAbAg4AsAIOALICDwC0Ag8AtQIQALcCEgC4AhMAugIVALsCFgC7AhgAvAIaALwCgQG8AoMBvAKFAbsChgG7AogBugKKAbgCiwG3AowBtQKMAbQCjQGyAo0BsAKNAUoCjQFIAo0BRgKMAUMCjAFAAosBPALmAAoA5QAGAOIABADgAAIA3QAAANkAAABdAAAAWwAAAFkAAQBXAAEAVQADAFQABABTAAYAUgAIAFIACgBSAAwAUwAOAA=='),
    '8':(440, 'uAEDbwBVAWoBYgFhAW0BVgF2AUsBfwE+AYYBLwGNAR0BkwEKAZcB9gCZAeEAmgHKAJkBuACXAaUAlAGTAJABgACKAW4AgQFZAHUBRgBoATQAWAElAEcBGAA0AQwAIAEDAAoB/f/0APn/3AD4/8QA+f+uAP3/mAADAIQADABxABcAYAAkAFAANABDAEUANwBZAC4AbgAoAH8AJACQACEAowAfALYAHgDKAB8A4AAhAPUAJAAIASoAGwEwACwBNwA7AT8ASAFJAFQBVQBfAWMAaQFlAGoBZgBrAWYAbQFlAG4BYwBvAVYAeQFKAIQBQACQATgAnQExAKsBKgC9ASUAzwEhAOIBHwD1AR4ACAIfAB0CIQAxAiUAQwIqAFUCMQBlAjoAdwJGAIcCUwCWAmIAowJ0AK4ChgC4ApoAvwKvAMUCxQDIAtwAyQLzAMgCCAHFAh0BwAIwAbkCQwGwAlQBpAJjAZgCcQGJAnwBeAKGAWYCjQFVApMBQwKXATACmQEcApoBCAKZAfUBlwHiAZMBzwGOAb0BhwGsAYABngF4AZEBbQGFAWIBewFUAXEBUwFvAVIBbgFSAW0BUwFrAVUBagE9AKkA+wGpAPIBqgDpAawA3wGtANYBsADNAbIAxQG0AL4BuAC4AbsAsgHAAK0BxACpAcoApQHPAKMB1QChAdwAoQHjAKIB6QCjAe8ApgH0AKkB+QCuAf0AswEBAbkBBQG/AQcBxgEJAc4BCwHWAQ0B3wEOAecBDwHxAQ8B+gEPAQQCDgEOAgwBFgILAR4CCAEmAgYBLQIDATQCAAE6AvwAQAL4AEQC8wBJAu4ATALoAE4C4gBQAtwAUALVAFACzwBOAsoATALEAEkCwABEArsAQAK3ADoCtAAzArEALAKvACQCrQAdAqsAFQKqAA0CqQAEAqkA+wE9AA8B0wAPAd8ADgHqAA0B9AALAf4ACQEHAQcBDwEEARcBAQEeAf0AJAH4ACoB9AAuAe4AMgHpADQB4wA2AdwANgHVADUBzwA0AckAMQHDAC4BvgApAboAIwG2AB0BsgAWAbAADgGuAAUBrAD8AKsA8gCqAOkAqQDfAKkA1QCpAMoAqgDAAKoAtgCsAK0ArQClAK8AnACxAJMAtQCMALkAhQC9AH8AwgB6AMgAdgDOAHMA1QByANwAcQDjAHIA6gBzAPAAdgD2AHoA/ACAAAABhgAEAY0ABwGVAAkBnQALAacADAGxAA4BuwAOAcMADwHLAA8B0wA='),
    '9':(435, 'swECfgDUAPj/tAD6/5cAAAB9AAkAZQAXAE8AKAA9AD0ALgBVACQAbwAeAIwAHACrABwAyQAcAMsAHQDNAB0AzgAeANAAIADSACEA0wAjANQAJADUACYA1QAoANUAnQDVAJ8A1QChANQAogDUAKQA0wCmANIApwDQAKgAzgCoAM0AqQDLAKkAyQCpALMAqgCpAKsAnwCuAJYAsQCOALYAhgC7AIAAwAB6AMYAdwDNAHUA1AB0ANwAdQDkAHcA6wB6APIAfwD4AIYA/ACNAAABlQADAZ4ABAGoAAUBswAFARcBBQEYAQUBGQEEARoBBAEaAQMBGgECARsBAQEaAQEBGgEAARoB/wAZAfIADwHkAAgB1QACAcUA/wC1AP4AmgAAAYEABQFrAA8BVwAbAUQALAE1AEABKABWAR8AbgEYAIkBFQCnARQAsgETAL0BEgDJARIA1QESAOIBEgDrARIA9gETAAICEwAPAhQAHgIXADwCHgBYAikAcAI4AIYCSgCYAmAAqAJ4ALQCkwC9ArEAwgLSAMQC8QDCAg0BvgInAbYCPgGqAlQBnAJmAYoCdQF2AoABXgKJAUMCjgElAo8BGQKRAQ0CkQECApIB+AGSAe4BkwGrAJEBjACLAW8AgQFVAHIBPQBgASgASQEXADABCQAUAQAA9QD6/9QA+P89AAUB2AEFAeYBBQH0AQQBAAIEAQwCAwEWAgEBIAL/ACkC/AAxAvgAOAL0AD4C7gBDAugARwLiAEoC2wBLAtMATALLAEsCxABKAr4ARwK4AEICsgA9Aq4ANwKqAC8CpwAnAqUAHQKjABMCogAJAqIA/gGhAPIBoQDmAaEA2AGhAM4BoQDDAaIAtwGjAKkBpACaAaYAkQGoAIkBrACCAbAAfAG0AHYBuQBxAb8AbgHFAGsBzABqAdMAaQHaAGoB4QBrAecAbgHtAHIB8gB2AfcAfAH7AIMB/gCKAQEBkwEDAZwBBAGnAQQBsgEFAb4BBQHLAQUB2AE='),
    ' ':(200, 'yAAA'),
    '.':(223, '3wABKQAhAEsAIgBYACUAZQApAHAALwB7ADcAhABAAIwASwCSAFYAlgBjAJkAcACaAH0AmQCKAJYAlQCSAKAAjACpAIQAsQB7ALcAcAC7AGUAvgBYAL8ASwC+AD4AuwAyALcAJgCxABwAqAASAJ8ACgCVAAQAiQAAAH0A/f9wAPz/YwD9/1cAAABLAAQAQQAKADgAEgAvABwAKQAmACUAMgAiAD4AIQBLAA=='),
    ',':(211, '0wABHgAeAKv/NACTADUAlwA3AJoAOQCcADwAngBAAJ4ApgCeAKsAnQCuAJwAsQCZALIAlgCxAJEAfACp/3sApf94AKL/dgCg/3MAnv9vAJ7/KgCe/ygAnv8mAJ//JACf/yIAoP8gAKL/HwCj/x4Apf8eAKf/HgCp/x4Aq/8='),
    ':':(275, 'EwECKQA8AJgBPQClAUAAsgFEAL0BSgDIAVIA0QFbANkBZgDfAXEA4wF+AOYBiwDnAZgA5gGlAOMBsADfAbsA2QHEANEBzADIAdIAvQHWALIB2QClAdoAmAHZAIsB1gB/AdIAcwHMAGkBxABgAboAVwGwAFEBpABNAZgASgGLAEkBfgBKAXIATQFmAFEBXABXAVIAYAFKAGkBRABzAUAAfwE9AIsBPACYASkAPABQAD0AXQBAAGoARAB1AEoAgABSAIkAWwCRAGYAlwBxAJsAfgCeAIsAnwCYAJ4ApQCbALAAlwC7AJEAxACJAMwAgADSAHUA1gBqANkAXQDaAFAA2QBDANYANwDSACsAzAAhAMQAGAC6AA8AsAAJAKQABQCYAAIAiwABAH4AAgByAAUAZgAJAFwADwBSABgASgAhAEQAKwBAADcAPQBDADwAUAA='),
    '-':(331, 'SwEBLQAYAPcAGABYARgAWgEZAFwBGQBdARoAXwEcAGABHQBiAR8AYwEgAGMBIgBkASQAZAEnAWQBKQFkASsBYwEsAWMBLgFiATABYAExAV8BMgFdATIBXAEzAVoBMwFYATMB9wAzAfUAMgHzADIB8gAxAfAAMAHuAC4B7QAsAewAKwHsACkB6wAnAesAJADrACIA6wAgAOwAHwDsAB0A7QAcAO4AGgDwABkA8gAZAPMAGAD1ABgA9wA='),
    '+':(438, 'tgEBcQCfAWABnwEOAZ8BDAGeAQoBngEJAZ0BBwGcAQYBmgEEAZgBAwGXAQMBlQECAZMBAgEVAQIBEwECARIBAQERAQABEAH/ABAB/QAQAYAAEAF+AA8BfAAPAXsADgF5AAwBeAALAXYACQF1AAgBdQAGAXQABAF0ALIAdACwAHQArgB1AK0AdQCrAHYAqgB4AKgAeQCnAHsApwB8AKYAfgCmAIAApgD9AKYA/wClAAABpAABAaMAAgGhAAIBJAACASIAAgEgAAMBHwADAR0ABAEcAAYBGgAHARkACQEZAAoBGAAMARgADgEYAGABGABiARkAZAEZAGUBGgBnARwAaAEdAGoBHwBrASAAawEiAGwBJABsAaEAbAGjAGwBpABtAaUAbgGmAG8BpgBxAaYA7wGmAPEBpwDzAacA9AGoAPYBqgD4AasA+QGtAPoBrgD6AbAA+wGyAPsBBAH7AQYB+wEIAfoBCQH6AQsB+QEMAfgBDgH2AQ8B9AEPAfMBEAHxARAB7wEQAXEBEAFvAREBbgESAW0BEwFsARUBbAGTAWwBlQFsAZcBawGYAWsBmgFqAZwBaAGdAWcBngFlAZ4BZAGfAWIBnwFgAQ=='),
    '!':(279, 'FwECLQBTAPwARACwAkQAsgJFALQCRQC1AkYAtwJIALgCSQC6AksAuwJMALsCTgC8AlAAvALFALwCxwC8AskAuwLKALsCzAC6As4AuALPALcC0AC1AtAAtALRALIC0QCwAsMA/ADDAPoAwgD4AMIA9wDBAPUAwAD0AL4A8gC8APEAuwDxALkA8AC3APAAXwDwAF0A8ABbAPEAWgDxAFgA8gBWAPQAVQD1AFQA9wBUAPgAUwD6AFMA/AApAD0AUAA+AF0AQQBqAEUAdQBLAIAAUwCJAFwAkQBnAJcAcgCbAH8AngCMAJ8AmQCeAKYAmwCxAJcAuwCRAMQAiQDMAIAA0gB1ANcAagDZAF0A2gBQANkAQwDWADcA0gArAMwAIQDEABgAuwAPALAACQClAAUAmQACAIwAAQB/AAIAcwAFAGcACQBdAA8AVAAYAEsAIQBFACsAQQA3AD4AQwA9AFAA'),
    '?':(437, 'tQEChACHAOoAhwAKAYgAHQGKAC8BjgA/AZQATgGcAFoBpABnAa8AcwG7AIAByACOAdcAmwHjAKYB7gCwAfcAugH/AMMBBgHMAQsB1AEQAd0BEwHoARQB8gEVAf4BFAEKAhMBFgIPASACCwEpAgYBMgL/ADkC+AA+Au8AQgLnAEQC3QBFAtIARALIAEICvwA+ArYAOAKvADACqQAoAqQAHgKhABMCnwAHAp4A+gGeAOoBngDmAZwA4wGaAOEBlgDfAZIA3wEdAOQBGwDkARkA5QEYAOUBFgDmARQA6AETAOkBEgDrARIA7AERAO4BEQDwAREA+gESABECFQAoAhoAPQIiAFECKwBkAjYAdgJDAIYCUgCVAmIAoQJ0AKwChwC2ApwAvQKxAMICyADFAuAAxgICAcQCIQG9Aj4BswJXAaQCbgGQAoEBegKQAWACmwFEAqEBJQKjAQMCogHyAaEB4gGeAdMBmwHFAZYBuAGRAasBjAGgAYYBlgF/AYwBeAGEAXEBfAFpAXMBYAFrAVYBYQFLAVgBQAFOATYBRQEuAT0BJwE0ASABLQEcASUBGAEdARUBFQEUAQsBEwEBARMB6gATAegAEgHmABIB5QARAeMAEAHiAA4B4AAMAd8ACwHfAAkB3gAHAd4AkwDeAJEA3gCPAN8AjgDfAIwA4ACKAOIAiQDjAIgA5QCIAOYAhwDoAIcA6gApAH8ATQCAAFoAgwBnAIcAcgCNAHwAlQCGAJ4AjQCpAJMAtACYAMAAmgDNAJsA2gCaAOcAlwDyAJMA/QCNAAYBhQAOAXwAFAFxABgBZgAbAVoAHAFNABsBQAAYATQAFAEoAA4BHgAGARQA/QAMAPIABgDnAAIA2gD//80A/v/AAP//tAACAKkABgCeAAwAlQAUAI0AHQCHACgAgwAzAIAAQAB/AE0A'),
    '/':(415, 'nwEBIwASAA4A7QCyAu4AtgLxALgC8wC6AvYAvAL6ALwCbwG8AnEBvAJzAbsCdQG7AncBugJ4AbgCeQG3AnoBtQJ6AbMCegGxAnkBrgKeAAoAnQAGAJoABACYAAIAlQAAAJEAAAAcAAAAGgAAABgAAQAWAAEAFAACABMABAASAAUAEQAHABEACQARAAsAEgAOAA=='),
    '°':(359, 'ZwECPQAOAIECDwCTAhIApQIWALYCHADGAiQA1gItAOQCOADyAkQA/gJRAAkDYAASA28AGgN/ACADkAAkA6EAJwOzACgDxQAnA9cAJAPnACAD9wAaAwcBEgMWAQkDIwH+Ai8B8gI6AeQCQwHWAksBxgJRAbYCVQGlAlgBkwJZAYECWAFvAlUBXQJRAUwCSwE7AkMBLAI6AR0CLwEPAiMBAwIWAfgBBwHuAfcA5gHnAOAB1wDcAcUA2QGzANgBoQDZAZAA3AF/AOABbwDmAWAA7gFRAPgBRAADAjgADwItAB0CJAAsAhwAOwIWAEwCEgBdAg8AbwIOAIECKQD+AIEC/QCOAvsAmgL2AKUC8ACvAugAuALfAMEC1gDHAssAywK/AM4CswDPAqcAzgKcAMsCkQDHAocAwQJ+ALgCdgCvAnAApQJsAJoCaQCOAmgAgQJpAHQCbABoAnAAXQJ2AFMCfgBKAocAQQKRADsCnAA3AqcANAKzADMCvwA0AssANwLWADsC3wBBAugASgLwAFMC9gBdAvsAaAL9AHQC/gCBAg=='),
    '%':(766, '/gIFPQAsACcCLQA4Ai8ASAI0AFgCOQBnAkEAdgJKAIQCVACQAmAAnAJsAKYCegCwAokAtwKYAL0CpwDCArcAxALIAMUC2QDEAukAwgL4AL0CBwG3AhYBsAIjAaYCMAGcAjsBkAJFAYQCTgF2AlUBZwJbAVgCXwFIAmEBOAJiAScCYQEWAl8BBgJbAfYBVQHmAU4B2AFFAcoBOwG9ATABsQEjAacBFgGeAQcBlgH4AJEB6QCMAdkAigHIAIkBtwCKAacAjAGYAJEBiQCWAXoAngFsAKcBYACxAVQAvQFKAMoBQQDYATkA5gE0APYBLwAGAi0AFgIsACcCIwCWAA4AAgK0AgQCtwIGArkCCQK7Ag0CvAIRArwCXAK8Al8CvAJhArsCYwK7AmQCuQJlArgCZgK2AmYCtAJmArICZQKwAmQCrgL4AAgA9gAFAPQAAwDxAAEA7QAAAOkAAACeAAAAmwAAAJkAAQCXAAEAlgADAJUABACUAAYAlAAIAJQACgCVAAwAlgAOACkAFwEnAhYBNQITAUECDwFNAggBWAIAAWIC9gBrAuwAcgLhAHcC1QB6AsgAewK7AHoCrgB3AqMAcgKYAGsCjgBiAoYAWAJ/AE0CewBBAngANQJ3ACcCeAAZAnsADAJ/AAAChgD1AY4A6gGYAOIBowDbAa4A1gG7ANMByADSAdUA0wHhANYB7QDbAfcA4gEAAesBCQH1AQ8BAQITAQ0CFgEZAhcBJwI9AJwBlgCdAacAnwG3AKQBxwCpAdYAsQHlALoB8wDEAf8AzwELAdwBFQHqAR4B+AEmAQcCKwEWAjABJgIyATcCMwFIAjIBWAIwAWcCKwF2AiYBhAIeAZICFQGfAgsBqgL/ALQC8wC9AuUAxQLWAMoCxwDPArcA0QKnANIClgDRAoUAzwJ1AMoCZQDFAlUAvQJGALQCOQCqAiwAnwIgAJICFgCEAgwAdgIFAGcC//9YAvr/SAL4/zcC9/8mAvj/FgL6/wcC///4AQUA6gEMANwBFgDPASAAxAEsALoBOQCxAUYAqQFVAKQBZQCfAXUAnQGFAJwBlgApAIcClgCGAqQAgwKwAH8CvAB4AscAcALSAGYC2gBbAuEAUALmAEQC6QA3AuoAKgLpAB4C5gASAuEACALaAP4B0gD2AccA7wG8AOsBsADoAaQA5wGWAOgBiADrAXsA7wFvAPYBZAD+AVoACAJRABICSgAeAkUAKgJCADcCQQBEAkIAUAJFAFwCSgBmAlEAcAJaAHgCZAB/AnAAgwJ8AIYCiACHApYA'),
    '&':(603, 'WwIDigA6AgcAOgIEADgCAwA2AgEANAIAADACAACxAQAArgEAAKoBAQCnAQMApQEEAKIBBwCKASYAiQEnAIcBKACGASgAhQEoAIMBJwBlARYARgEIACUB//8CAfn/3gD3/7sA+f+bAP7/fwAHAGUAFABPACQAPAA4AC4ATwAjAGkAHQCHABsAqAAcAMEAIADZACUA7wAtAAMBOAAWAUQAKAFSADkBYQBJAXMAWgGGAGkBhwBqAYgAbAGIAG0BiABuAYcAcAF2AIgBZwCdAVwArwFSAL8BTADMAUcA2QFDAOYBQADzAT8AAQI+ABACQAAvAkYATAJQAGcCXgB+AnAAkwKGAKUCngCyArkAvALWAMIC9gDEAgwBwwIgAcACNAG8AkcBtQJZAa0CagGjAnkBmAKHAYsCkwF8Ap4BbAKnAVsCrgFJArMBNgK2ASICtwENArYB9QGyAd4BrAHJAaMBtQGYAaIBiwGRAXwBgAFrAW8BWAFfAUMBUAFBAU8BQAFNAUABTAFBAUsBQgFJAV0BJgF8Af0AjAHpAI4B6ACPAecAkAHnAJIB6ACTAekAnAH1AKUBAwGuARIBtwEiAcEBMwHDATcBxgE5AckBOgHNAToB0QE4ASgCBwErAgQBLgIBAS8C/gAuAvoALQL2AB8C3AAQAsMAAQKsAPIBlgDjAYEA4gGAAOIBfgDiAX0A4gF8AOMBegA3Ag8AOAINADkCDAA6AgoAOgIJADoCBwApAMsACwLLAAQCzAD9Ac0A9gHPAPAB0QDqAdQA4wHZANoB3wDQAeYAxQHvALgB8AC3AfIAtgHzALYB9AC2AfYAtwEJAccBFwHYASIB6QEoAfoBKgEMAikBFgIoAR4CJQEnAiEBLgIcATQCFwE6AhABPgIKAUICAgFDAvoARALyAEMC6gBCAuMAPgLdADoC2AA0AtMALgLQACYCzQAeAswAFQLLAAsCIQA1AYkANgGLADcBjAA3AY0ANwGPADYBkAAaAbQA3AABAdsAAgHZAAMB2AADAdcAAwHVAAIBxQDyALkA4wCwANMAqwDDAKkAswCqAKgArACdAK8AlAC0AIsAugCCAMIAewDLAHYA1QByAOAAcADtAG8A+QBwAAcBcwAVAXgAJQGAADUBiQA='),
    '(':(311, 'NwEBPwBwAK3/XQDN/0sA7/87ABMALAA5ACAAYgAVAI0ADAC5AAYA6AACABkBAQBMAQIAfwEGALEBDADgARUADgIgADkCLABiAjsAiQJLAK0CXQDPAnAA7wJyAPICdAD0AncA9gJ6APcCfgD3AvEA9wL0APcC9gD2AvgA9gL5APQC+gDzAvsA8QL8AO8C/ADtAvsA6wL6AOkC2QCZAsAASAKuAPUBowCiAZ8ATQGjAPgArgClAMAAUwDZAAIA+gCz//sAsf/7ALD//ACv//wArv/8AK3//ACq//oAqP/4AKb/9QCl//EApf9+AKX/egCl/3cApv90AKj/cgCq/3AArf8='),
    ')':(311, 'NwEBRADHAO8C2gDPAuwArQL8AIkCCwFiAhgBOgIiAQ8CKwHiATEBswE1AYIBNgFPATUBHAExAesAKwG8ACIBjgAYAWMACwE6APwAEwDsAO//2gDN/8cArf/FAKr/wwCo/8AApv+9AKX/uQCl/0YApf9DAKX/QQCm/z8Apv8+AKj/PACp/zwAq/87AK3/OwCv/zwAsf89ALP/XgADAHcAUwCJAKYAlAD6AJgATwGXAH8BlACtAY8A2gGIAAQCfgAuAnQAVQJoAHwCWwChAkwAxgI9AOkCPADrAjwA7AI7AO0COwDuAjsA7wI7APICPQD0Aj8A9gJCAPcCRgD3ArkA9wK9APcCwAD2AsMA9ALFAPICxwDvAg=='),
    '·':(225, '4QABKQAiACIBIwAvASYAPAEqAEcBMABSATgAWwFBAGMBTABpAVcAbQFkAHABcQBxAX4AcAGLAG0BlgBpAaEAYwGqAFsBsgBSAbgARwG8ADwBvwAvAcAAIgG/ABUBvAAJAbgA/QCyAPMAqgDqAKAA4QCWANsAigDXAH4A1ABxANMAZADUAFgA1wBMANsAQgDhADgA6gAwAPMAKgD9ACYACQEjABUBIgAiAQ=='),
    '…':(709, 'xQIDKQAhAEsAIgBYACUAZQApAHAALwB7ADcAhABAAIwASwCSAFYAlgBjAJkAcACaAH0AmQCKAJYAlQCSAKAAjACpAIQAsQB7ALcAcAC7AGUAvgBYAL8ASwC+AD4AuwAyALcAJgCxABwAqAASAJ8ACgCVAAQAiQAAAH0A/f9wAPz/YwD9/1cAAABLAAQAQQAKADgAEgAvABwAKQAmACUAMgAiAD4AIQBLACkAFAFLABUBWAAYAWUAHAFwACIBewAqAYQAMwGMAD4BkgBJAZYAVgGZAGMBmgBwAZkAfQGWAIgBkgCTAYwAnAGEAKQBewCqAXAArgFlALEBWACyAUsAsQE+AK4BMgCqASYApAEcAJwBEgCSAQoAiAEEAHwBAABwAf3/YwH8/1YB/f9KAQAAPgEEADQBCgAqARIAIgEcABwBJgAYATIAFQE+ABQBSwApAAcCSwAIAlgACwJlAA8CcAAVAnsAHQKEACYCjAAxApIAPAKWAEkCmQBWApoAYwKZAHAClgB7ApIAhgKMAI8ChACXAnsAnQJwAKECZQCkAlgApQJLAKQCPgChAjIAnQImAJcCHACOAhIAhQIKAHsCBABvAgAAYwL9/1YC/P9JAv3/PQIAADECBAAnAgoAHgISABUCHAAPAiYACwIyAAgCPgAHAksA'),
}

orbit_caption_cache={}
orbit_shell_caption_cache={}
orbit_frame_key=None
orbit_player_key=None
orbit_print_key=None
orbit_art_failed=False
orbit_room_key=None
orbit_caption_transform=Transform();orbit_caption_transform.scale(1/8,1/8)
orbit_caption_identity=Transform()

def orbit_upper(value):
    # MicroPython's upper() can be ASCII-only on the device. Explicitly map
    # German glyphs that already exist in the condensed outline table.
    return str(value or '').replace('ä','Ä').replace('ö','Ö').replace('ü','Ü').replace('ß','SS').replace('ẞ','SS').upper()

RACK_GLYPHS={' ': (600, 'WAIA'), '!': (600, 'WAICBAAEAfkA+QC8Al8BvAJTAfkAIQAsAf7/HQH//w8BAwADAQoA9wATAO0AHgDmACoA4gA4AOEARwDiAFUA5gBjAO0AbwD3AHoAAwGDAA8BigAdAY4ALAGPADsBjgBJAYoAVgGDAGIBegBrAW8AcgFjAHYBVQB3AUcAdgE4AHIBKgBrAR4AYgETAFYBCgBJAQMAOwH//ywB/v8='), '"': (600, 'WAICBACSAIcBkgC8Au4AvALuAIcBBABrAYcBawG8AscBvALHAYcB'), '#': (600, 'WAICHABZAAAAeADFABEAxQARAA8BgwAPAZwArQE5AK0BOQD3AagA9wHGALwCFgG8AvcA9wGRAfcBrwG8Av8BvALgAfcBRwL3AUcCrQHVAa0BvAEPASACDwEgAsUAsAHFAJIBAABCAQAAYQHFAMcAxQCpAAAABADTAA8BbAEPAYUBrQHsAK0B'), '$': (600, 'WAIDUgAHAan/BwH2/9gA//+uAA4AiQAjAGoAPgBQAF0APQCBADIAqQAuANUAhgDVAIgAuwCPAKMAmQCNAKgAeAC6AGUA0ABWAOkASwAHAUQABwFNAdYAXAGtAG4BjACDAXIAmgFeALUBUADSAUgA8QFFABQCSAA2AlIAVQJhAHECeACMApMAogK1ALMC2wC/AgcBxgIHARcDTQEXA00BxwJ4AcACnwGzAsABoQLeAYoC9QFuAgYCTwIQAiwCFAIHAr0BBwK7ARkCtQEqAq0BPAKgAU0CkQFcAn4BaQJnAXICTQF5Ak0BjAFQAYsBUgGKAVQBigFXAYkBhQF7Aa0BawHQAVcB7gFCAQUCKAEWAgkBIALmACMCvgAhAqMAHAKKABQCcgAIAlwA+gFHAOkBNADVASQAvgEVAKUBCQCKAQAAbAH5/00B9f9NAan/EgCcABUCnQADAqIA8gGpAOIBtADUAcIAxwHUALoB6wCuAQcBogEHAXoC8QB1AtwAbgLKAGUCugBYAq0ASgKkADoCngApApwAFQISAMwBuADKAc8AxQHkALwB9gCwAQYBnwEUAYkBIgFtAS4BTQE6AU0BQQBqAUYAhAFPAJkBWgCsAWoAugF7AMQBjgDKAaIAzAG4AA=='), '%': (600, 'WAIFIQCmAJIBhwCVAWwAnAFTAKoBPAC8ASoA0wEdAO0BFgALAhMALQIWAE8CHQBtAioAhwI8AJ4CUwCwAmwAvgKHAMUCpgDIAsUAxQLgAL4C+QCwAhABngIiAYcCLwFtAjYBTwI5AS0CNgELAi8B7QEiAdMBEAG8AfkAqgHgAJwBxQCVAaYAkgEhAKYAzgG2ANABxADUAdIA3AHeAOYB6QD0AfEABAL1ABcC9wAtAvUAQwLxAFYC6QBmAt4AdALSAH4CxACGArYAigKmAIwClgCKAogAhgJ6AH4CbgB0AmMAZgJbAFYCVwBDAlUALQJXABcCWwAEAmMA9AFuAOYBegDcAYgA1AGWANABpgDOAQQARgBBABYAcAASAnsCQgJMAiEAsgH0/5MB9/94Af7/XwEMAEgBHgA2ATUAKQFPACIBbQAfAY8AIgGxACkBzwA2AekASAEAAV8BEgF4ASABkwEnAbIBKgHRAScB7AEgAQUCEgEcAgABLgLpADsCzwBCArEARQKPAEICbQA7Ak8ALgI1ABwCHgAFAgwA7AH+/9EB9/+yAfT/IQCyATAAwgEyANABNgDeAT4A6gFIAPUBVgD9AWYAAQJ5AAMCjwABAqUA/QG4APUByADqAdYA3gHgANAB6ADCAewAsgHuAKIB7ACUAegAhgHgAHoB1gBvAcgAZwG4AGMBpQBhAY8AYwF5AGcBZgBvAVYAegFIAIYBPgCUATYAogEyALIBMAA='), '&': (600, 'WAICVQD6APT/2wD2/74A+/+jAAMAigAOAHMAHQBeAC4ATQBCAD4AWQAyAHIAKgCNACUAqwAjAMoAJQDpACsABgE1ACIBRAA8AVYAVQFrAGwBhACAAaEAkwGUAKYBigC5AYEAywF6AN0BdADvAXAAAAJuABICbQAkAnAARgJ5AGUCiACBAp4AmgK4AK4C1wC8AvoAxQIhAcgCRwHFAmkBvQKHAa8CoAGbArUBgwLEAWgCzQFKAtABKQJ9ASkCewE8AnYBTQJtAVsCYQFoAlIBcQJDAXgCMgF9AiABfgILAXwC+AB4AucAcALaAGUCzgBYAsYASALCADgCwAAlAsEAFQLEAAYCyQD2AdAA5gHZANUB5ADEAfIAsQEBAZ0BoAHXAOMBagE8AmoB1wGTAE0CAADqAQAArAFLAJwBOACLAScAdwEYAGIBDABMAQEAMwH6/xcB9f/6APT/FgB3AMwAeQCvAIAAlQCMAH0AnABoAK8AVgDFAEoA3gBCAPoAQAAOAUEAIQFFADIBSwBCAVMAUQFeAF4BagBsAXoAeAGLAM8AWAGoAD0BjQAcAXwA9wB3AMwA'), "'": (600, 'WAIBBAD+AIcB/gC8AloBvAJaAYcB'), '(': (600, 'WAIBNABcAUf/QgFl/yoBhP8SAab//ADI/+YA7f/TABUAwwA+ALQAagCoAJkAoADLAJsAAQGZADkBmwBxAaAApwGoANkBtAAIAsMANALTAF0C5gCFAvwAqgISAcwCKgHuAkIBDQNcASsDtQErA7UBIgOYAQEDfQHfAmMBvAJMAZgCNwFyAiQBSwIUASICBgH4AfsAzAHzAJ0B7wBsAe0AOQHvAAYB8wDVAPsApgAGAXoAFAFQACQBJwA3AQAATAHa/2MBtv99AZP/mAFx/7UBUP+1AUf/'), ')': (600, 'WAIBNACjAEf/owBQ/8AAcf/bAJP/9QC2/wwB2v8hAQAANAEnAEQBUABSAXoAXQGmAGUB1QBpAQYBawE5AWkBbAFlAZ0BXQHMAVIB+AFEASICNAFLAiEBcgIMAZgC9QC8AtsA3wLAAAEDowAiA6MAKwP8ACsDFgENAy4B7gJGAcwCXAGqAnIBhQKFAV0ClQE0AqQBCAKwAdkBuAGnAb0BcQG/ATkBvQEBAbgBywCwAZkApAFqAJUBPgCFARUAcgHt/1wByP9GAab/LgGE/xYBZf/8AEf/'), '*': (600, 'WAIBEgAAAWUAFQE3AWgAwgBAAAoB/ABeAUAAswFoAPoBFQGFAQABVwJYAVcCRAGFAfAB+gEYArMBXAFeARgCCgHwAcIARAE3AVgBZQA='), '+': (600, 'WAIBDAAGAX0ABgE4AUsAOAFLAIQBBgGEAQYBPwJSAT8CUgGEAQ0ChAENAjgBUgE4AVIBfQA='), ',': (600, 'WAIBBACkAIb//ACTAGsBkwD0AIb/'), '-': (600, 'WAIBBACHADoBhwCCAdEBggHRAToB'), '.': (600, 'WAIBIQAsAf7/HQH//w8BAwADAQoA9wATAO0AHgDmACoA4gA4AOEARwDiAFUA5gBjAO0AbwD3AHoAAwGDAA8BigAdAY4ALAGPADsBjgBJAYoAVQGDAGEBegBrAW8AcgFjAHYBVQB3AUcAdgE4AHIBKgBrAR4AYQETAFUBCgBJAQMAOwH//ywB/v8='), '/': (600, 'WAIBBABTAKb/rQH4AgUC+AKqAKb/'), '0': (600, 'WAIDMQAsAfT/BgH3/+IA///AAA0AoAAgAIQAOABrAFUAVQB3AEIAnQA0AMcAKQD2ACMAKAEhAF4BIwCUASkAxgE0APUBQgAfAlUARQJrAGcChACEAqAAnALAAK8C4gC9AgYBxQIsAcgCUwHFAncBvQKZAa8CuAGcAtQBhALtAWcCAwJFAhYCHwIkAvUBLwLGATUClAE3Al4BNQIoAS8C9gAkAscAFgKdAAMCdwDtAVUA1AE4ALgBIACZAQ0AdwH//1MB9/8sAfT/GgB3AF4BeAA9AXsAHQF/AAABhgDkAI0AyQCXALEAogCcAK4AiABwAWkCYAFwAlABdgI+AXkCLAF6AhIBeAL6AHEC4wBnAs4AWAK7AEQCqgAuApsAEwKOAPUBhADUAX0AsAF4AIgBdwBeARoALAFBAEYBQwBeAUoAdQFUAIoBZACdAXcArgGNAL0BqADKAcYA1AHoANsBDAHgATQB4QFeAeABfwHdAZ8B2QG8AdIB2AHLAfMBwQELArYBIAKqATQC5wBSAPcASwAIAUUAGgFCACwBQQA='), '1': (600, 'WAIBCwBGAAAARgBMAPsATAD7AFkCUAA4AlAAeAIXAbwCTwG8Ak8BTAAOAkwADgIAAA=='), '2': (600, 'WAIBSQBKAAAASgBCAH4AbACvAJQA3QC7AAYB4AAsAQQBTgEnAWsBSQGDAWsBlgGNAaQBrwGsAdEBrwH0Aa0BEgKmASwCmwFEAowBWAJ4AWcCYgFzAkgBegIsAXwCFgF7AgIBdwLvAHEC3gBoAs8AXQLCAFECtwBDAq4AMwKnACICogARAp8A/wGeAOwBSwDsAU0ADQJTACwCXQBJAmoAYgJ6AHoCjACOAqIAoAK6AK4C1AC5Au8AwgINAcYCLAHIAl0BxAKIAboCrQGoAswBjwLlAXAC9wFMAgECJAIFAvYBAwLXAf4BuAH2AZsB6gF+AdsBYQHKAUUBtwEqAaIBDwGLAfUAcgHbAFgBwgA9AakAIQGRAAUBeQDoAGIAzABLABgCSwAYAgAA'), '3': (600, 'WAIBewA1AfT/EwH2//QA+v/WAAIAugAOAKAAHACIAC0AdABBAGIAWABTAHIASACOAEEArgA+ANAAlADQAJgAswCgAJkArgCAAMAAagDXAFgA8gBLABIBRAA1AUEAVwFDAHYBSgCQAVYApgFmALgBewDEAZMAzAGuAM4BzQDNAeMAyAH2AMEBCAG3ARgBqwElAZwBMQGMATsBegFEAWYBSgFRAU4BOwFRASQBUgHnAFIB5wCeARwBngE8AaABWQGlAXMBrgGIAbsBmgHLAacB3wGuAfYBsQEQAq8BJgKpATsCnwFNApABXQJ/AWoCaQF0AlABeQI0AXsCGAF5AgABcwLpAGkC1gBaAsYASQK6ADUCsQAfAq0ABgJZAAYCXAAiAmIAPAJrAFQCdwBqAoYAfwKYAJECrQChAsQArwLdALoC+ADCAhUBxgI0AcgCVQHGAnMBwgKPAboCqAGwAr0BowLQAZQC4QGDAu4BcAL4AVsCAAJFAgQCLgIGAhYCBAL9Af4B5QH0Ac8B5gG6AdUBqAHDAZkBrwGMAZoBgwGaAX0BtgFyAdABZQHnAVQB/AFAAQ0CKQEZAg4BIQLvACMCzQAhAq8AHAKTABMCeAAGAl8A9wFIAOQBMwDOASEAtAERAJgBBAB6Afv/WQH2/zUB9P8='), '4': (600, 'WAICCwCCAQAAggGiADMAogAzAOMAcgG8AtYBvALWAe4AOgLuADoCogDWAaIA1gEAAAMAkQDuAIYB7gCGAVoC'), '5': (600, 'WAIBVQAsAfT/CQH2/+kA+//LAAMAsAAPAJcAHgCCAC8AbgBCAF4AWABQAHAARgCJAD4ApAA6AMEAkADBAJcApgChAI0AsAB4AMMAZADZAFUA8gBKAA4BQwAtAUEAUAFEAHABTQCMAVwAowFyALYBiwDDAagAywHJAM4B7ADLAREBwwEyAbUBTgGiAWYBigF6AXABiAFRAZABMAGTARUBkQH8AI0B5QCFAdAAegG+AGwBrQBdAZ4ATAGRADkBQQA5AX0AvALzAbwC8wFvAr8AbwKaAJ8BnwCfAawAqwG6ALYBywDBAd4AywHyANMBCAHZASAB3QE5Ad4BWgHcAXoB1wGXAc0BsgHAAcoBsAHfAZ0B8gGGAQICbAEPAlABGAIxAR0CEAEfAu0AHQLMABgCrAAPAo0AAgJwAPMBVgDgAT4AyQEoALABFgCTAQcAcwH8/1EB9v8sAfT/'), '6': (600, 'WAICWwA6AfT/DgH3/+cA///DAA0ApAAgAIoAOQByAFUAXwB1AFAAmABDAL8AOwDpADYAFQE0AEMBNgB7ATwArwFGAOABVAAOAmYANwJ7AFwClAB7ArAAlgLQAKwC8wC8AhkBxQJCAcgCYgHGAoABwgKcAboCtAGuAssBoQLfAZAC8AF+Av8BagIMAlMCFQI7AhwCIgIgAggC0QEIAsoBIQLAATgCsgFLAqEBXAKNAWoCdgF0Al0BegJCAXwCKgF6AhIBdAL8AGoC5gBcAtMASwLBADQCsQAaAqIA+wGXANkBjgCxAYcAhQGEAFUBiQBVAZYAagGmAH0BugCPAdAAoAHpAK4BBQG4ASMBvgFEAcABYwG+AYABuQGbAbABtQGjAc0BkwHiAYAB9AFrAQQCUwERAjkBGwIcASAC/wAiAt8AIALAABsCogASAoUABgJqAPYBUADjATkAzQElALQBFACZAQYAfAH8/1wB9v86AfT/KQA0AUAAVQFDAHIBSwCMAVkAowFsALUBgwDCAZ4AygG6AM0B2gDKAfoAwgEXAbUBMQGjAUgBjAFcAXIBaQFVAXEBNAF0AR4BcwEJAW8B9QBpAeQAYAHTAFUBxQBIAbgAOgGuACkBpQAXAZ8ABAGbAO8AmgDaAJsAxQCfALAApQCdAK4AiwC4AHoAxQBsANMAXwDkAFQA9QBLAAkBRQAeAUEANAFAAA=='), '7': (600, 'WAIBBwCsAAAAvQFwAj8AcAI/ALwCFAK8AhQCeQIFAQAA'), '8': (600, 'WAIDUwAsAfT/CgH2/+oA+//NAAMAsgAOAJkAHQCDAC4AbwBBAF8AVwBSAG8ASACIAEMAowBBAMAAQwDgAEoA/QBVABgBZAAwAXYARQGKAFcBnwBlAbUAcAG1AHUBoACBAY0AjwF9AJ8BbgCyAWMAxgFbANwBVgD0AVQADgJWACcCWwA/AmMAVgJuAGwCfQCAAo8AkgKjAKECugCvAtQAugLvAMICDAHGAiwByAJLAcYCaAHCAoMBugKcAa8CswGhAsgBkgLZAYAC6AFsAvUBVgL9AT8CAgInAgQCDgICAvQB/QHcAfUBxgHqAbIB2wGfAcsBjwG4AYEBowF1AaMBcAG5AWUBzgFXAeIBRQH0ATABAwIYAQ4C/QAVAuAAFwLAABUCowAQAogABgJvAPkBVwDpAUEA1QEuAL8BHQCmAQ4AiwEDAG4B+/9OAfb/LAH0/yEALAGUAUkBlgFjAZwBegGmAY4BtAGdAcYBqAHaAa8B8AGxAQkCrwEhAqgBNwKdAUsCjgFcAnoBawJjAXUCSQF7AiwBfQIPAXsC9QB1At4AawLKAFwCuwBLArAANwKpACECpwAJAqkA8AGwANoBuwDGAcoAtAHeAKYB9QCcAQ8BlgEsAZQBIQAsAUAATAFCAGkBSQCCAVMAmAFiAKsBdgC4AY0AvwGoAMIBxwC/AeYAuAEAAasBFwGYASoBggE6AWkBRAFMAUsBLAFNAQwBSwHvAEQB1gA6AcAAKgGtABcBoAAAAZkA5gCWAMcAmQCoAKAAjQCtAHYAwABiANYAUwDvAEkADAFCACwBQAA='), '9': (600, 'WAICUwAgAfT/AQH2/+QA+v/IAAIArgAOAJcAGwCCACwAcAA+AGAAUgBSAGkASACBAEEAmgA9ALQAjgC0AJQAmwCeAIQArABxAL4AYADSAFIA6QBIAAMBQgAgAUAARgFEAGgBUgCGAWgAoQGIALcBsADIAeMA1AEgAdoBZwHUAWcBxgFRAbUBPAGjASoBjwEaAXgBDQFcAQQBPQH+ABkB/AD6AP4A3QADAcIADAGoABkBkAApAXsAPAFpAFEBWABpAUwAgwFCAKABPQC9ATsA3QE9APwBQgAaAksANwJYAFICZwBsAnoAgwKQAJcCqACoAsQAtgLhAMACAQHGAiMByAJhAcIClgGyAsMBlQLoAW4CBAI9AhkCBAIlAsIBKQJ5AScCQQEhAg0BGALcAAoCrgD5AYUA5AFgAMwBQQCwASYAkQEQAG4BAABJAff/IAH0/yEAKQFIAUoBSwFoAVMBggFhAZkBdAGrAYsBuAGmAcABwgHDAeIBwAECArgBHgKrATkCmQFQAoIBYwJoAXECSgF5AikBfAIIAXkC6gBxAtAAYwK6AFACpwA5ApoAHgKTAAICkADiAZMAwgGaAKUBpwCLAboAdAHQAGAB6gBTAQgBSwEpAUgB'), ':': (600, 'WAICIQAsAf7/HQH//w8BAwADAQoA9wATAO0AHgDmACoA4gA4AOEARwDiAFUA5gBjAO0AbwD3AHoAAwGDAA8BigAdAY4ALAGPADsBjgBJAYoAVQGDAGEBegBrAW8AcgFjAHYBVQB3AUcAdgE4AHIBKgBrAR4AYQETAFUBCgBJAQMAOwH//ywB/v8hACwBiQEdAYoBDwGOAQMBlQH3AJ4B7QCpAeYAtgHiAMMB4QDSAeIA4AHmAO4B7QD6AfcABQIDAQ4CDwEVAh0BGQIsARoCOwEZAkkBFQJVAQ4CYQEFAmsB+gFyAe4BdgHgAXcB0gF2AcMBcgG2AWsBqQFhAZ4BVQGVAUkBjgE7AYoBLAGJAQ=='), ';': (600, 'WAICIQAsAYkBHQGKAQ8BjgEDAZUB9wCeAe0AqQHmALYB4gDDAeEA0gHiAOAB5gDuAe0A+gH3AAUCAwEOAg8BFQIdARkCLAEaAjsBGQJJARUCVQEOAmEBBQJrAfoBcgHuAXYB4AF3AdIBdgHDAXIBtgFrAakBYQGeAVUBlQFJAY4BOwGKASwBiQEEAKQAhv/8AJMAawGTAPQAhv8='), '<': (600, 'WAIBBwB0AVAAagBeAXQBagLmAWoC3gBhAd4AWwHmAVAA'), '=': (600, 'WAICBABLALMBSwD/AQ0C/wENArMBBABLAL0ASwAJAQ0CCQENAr0A'), '>': (600, 'WAIBBwBzAFAAewFbAXsBYQFzAGoC5ABqAu4BXgHkAFAA'), '?': (600, 'WAICPQDcANMA1wBnAfYAZwEeAWkBQQFwAWABegF6AYkBjwGdAZ4BtgGnAdUBqgH6AagBFwKhATAClQFHAoYBWgJyAWkCWgFzAkABegIiAXwCBQF6AusAdALUAGkCwABaArAASAKjADMCmwAbApcAAAJHAAACSgAdAk8AOAJYAFECZABoAnQAfQKFAJACmgChArAArgLKALoC5QDCAgMBxgIiAcgCUQHFAnsBugKgAakCwAGRAtsBcwLtAVAC+AEoAvwB+wH6AdkB9AG6AesBnwHeAYcBzQFyAboBYAGlAVEBjgFFAXUBOwFcATQBQgEuAScBKwEkAdMAIQD+AP7/7wD//+EAAwDVAAoAyQATAL8AHgC4ACoAtAA4ALMARwC0AFUAuABjAL8AbwDJAHoA1QCDAOEAigDvAI4A/gCPAA0BjgAbAYoAKAGDADQBegA9AW8ARAFjAEgBVQBJAUcASAE4AEQBKgA9AR4ANAETACgBCgAbAQMADQH///4A/v8='), '@': (600, 'WAICbAB1AaL/QQGl/xEBr//mAL//wADW/54A8v+AABMAZwA4AFMAYwBDAJIAOADDADEA+AAvAC8BMABhATUAkAE8ALsBRgDiAVMABgJiACYCdABEAocAXgKcAHQCsgCIAsoAmALjAKUC/QCvAhcBtgIyAbsCTQG8An4BuQKpAa8CzwGfAvABiAIKAmsCHQJJAigCIQIsAvMBLAJrAPABawDoAaQA5AGkANwBlwDSAYoAxgF/ALoBdQCrAW0AmgFnAIgBYwB0AWIAUAFlADABcAASAYAA+ACYAOMAtgDTANkAygACAccAMAHKAF4B0wCHAeIAqgH4AMcBEQHeAS8B7wFQAfkBdAH8AYgB+wGaAfgBqwH0AboB7QHGAeUB0gHcAdwB0QHkAcUB5AHzAeEBEALaASoCzQFBAroBVAKkAWQCigFvAm0BdgJNAXgCMwF2AhkBcAIAAWYC6ABYAtEARgK8AC4CqgASApoA8AGMAMkBgwCcAX0AaAF7AC8BfQAEAYIA2gCKALIAlgCMAKUAaAC4AEgAzwAsAOkAFAAHAQAAKAHx/00B6f91Aeb/AQLm/wECov8hAHoBoQCQAaMApAGqALYBtADGAcQA0wHXANwB8ADiAQ0B5AEvAeIBUQHcAW4B0wGHAcYBmgG2AaoBpAG0AZABuwF6Ab0BZAG7AVABtAE+AaoBLgGaASEBhwEYAW4BEgFRARABLwESAQ0BGAHwACEB1wAuAcQAPgG0AFABqgBkAaMAegGhAA=='), 'A': (600, 'WAICCAAhAAAA/AC8Al0BvAI3AgAA2wEAAKgBrgCwAK4AfQAAAAQAKgFGAsUA9ACTAfQALgFGAg=='), 'B': (600, 'WAIDKABCAAAAQgC8AisBvAJeAbkCigGwArABoALPAYoC5wFvAvgBUQIDAi8CBgIKAgQC7QH+AdIB8wG7AeUBpgHUAZMBwgGEAa8BdwGbAW4BmwFnAbMBXQHJAVAB3gFAAfEBLQEBAhYBDQL9ABQC4AAWAsEAFAKnAA8CjgAHAnYA+wFgAO0BSwDbATgAxgEoAK4BGgCUAQ8AdgEGAFYBAgAzAQAAEwCWAI4BJQGOAUUBkAFgAZUBeAGfAYwBrAGbAbwBpgHQAa0B5wGvAQECrQEaAqYBMAKbAUMCjAFTAngBYAJgAWkCQwFuAiIBcAKWAHACEwCWAE0AKgFNAEwBTwBqAVUAgwFfAJkBbgCqAX8AtgGVAL4BrQDAAckAvQHlALYB/QCpARMBlwEkAYEBMwFnAT0BSQFDASgBRQGWAEUB'), 'C': (600, 'WAIBSwAxAfT/CAH3/+IA//+/AA0AngAhAIIAOgBoAFcAUwB5AEAAnwAyAMkAKAD3ACIAKQEgAF4BIgCTASgAxAEyAPIBQAAcAlMAQwJoAGUCggCCAp4AmwK/AK8C4gC9AggBxQIxAcgCZAHEApIBuQK7AacC3wGMAv0BbAITAkcCIwIdAiwC7gHPAe4ByAEKAr4BJAKvATwCnQFRAocBYgJuAW8CUQF2AjEBeQIIAXQC4wBmAsMATwKoAC4CkgAEAoIA1AF5AJwBdgBeAXkAHwGCAOgAkgC3AKgAjgDDAG0A4wBWAAgBSAAxAUMAUgFFAHABTACJAVgAngFpALABfQC+AZQAyAGuAM8BywAsAssAIQKcABACcgD5AU0A3AEuALoBFACSAQIAZAH4/zEB9P8='), 'D': (600, 'WAICEwBCAAAAQgC8AtUAvAIlAbYCawGkAqUBhwLUAV4C+AErAhEC7wEhAqsBJgJeASECEQERAs0A+AGRANQBXgClATUAawEYACUBBgDVAAAAGwCWAE0A0wBNAP8ATwAmAVYASAFgAGYBbwCAAYIAlgGYAKkBsQC3Ac4AwgHuAMoBEAHOATYB0AFeAc4BhgHKAawBwgHOAbcB7gGpAQsClgEkAoABOgJmAU0CSAFcAiYBZgL/AG0C0wBvApYAbwI='), 'E': (600, 'WAIBDABWAAAAVgC8AgsCvAILAnACqgBwAqoAhwHtAYcB7QE7AaoAOwGqAEwACwJMAAsCAAA='), 'F': (600, 'WAIBCgBbAAAAWwC8AhACvAIQAm4CrwBuAq8AegHdAXoB3QEvAa8ALwGvAAAA'), 'G': (600, 'WAIBVQAlAfT/AQH3/98A//+/AAwAoQAgAIYAOABtAFQAWAB2AEYAnAA4AMYALgD1ACgAKAEmAF4BKACUAS4AxgE5APUBRwAfAlkARQJvAGcCiACEAqQAnALEAK8C5wC9AgwBxQI0AcgCYwHEAo4BugK0AacC1gGOAvIBbgIHAkoCFwIgAiAC8gHDAfIBvAEPArIBKAKlAT8ClAFUAoEBZAJqAXACUQF3AjQBeQILAXQC5wBmAsgATwKtAC4CmAAFAogA1AF/AJ0BfABeAX8AHgGIAOYAmAC2AK0AjQDHAG0A5QBWAAcBSAAsAUMARwFFAF8BSwB1AVYAiAFkAJkBdgCoAYsAtAGhAL4BugDHAdUAzQHwANEBCwHTAScBNwEnATcBbwEpAm8BKQIAANwBAADVAWoA0QFqAMUBUAC3AToApwElAJQBFAB9AQYAZAH8/0YB9v8lAfT/'), 'H': (600, 'WAIBDAAvAAAALwC8AoMAvAKDAI4B1gGOAdYBvAIqArwCKgIAANYBAADWAUIBgwBCAYMAAAA='), 'I': (600, 'WAIBDABjAAAAYwBJAAIBSQACAXMCYwBzAmMAvAL1AbwC9QFzAlYBcwJWAUkA9QFJAPUBAAA='), 'J': (600, 'WAIBJQA0AfT/BAH4/9kAAwC0ABUAlgAuAH4ATwBtAHQAYgCfAF8A0AC0ANAAtgC0ALwAmQDGAIEA0wBsAOQAWQD6AEwAFAFFADMBQgBSAUQAbAFMAIEBWACSAWoAngF/AKcBlwCsAbEArgHOAK4BvAICArwCAgLOAP8BnQD0AXEA5AFMAMwBLACuARQAiwECAGIB+P80AfT/'), 'K': (600, 'WAIBDABSAAAAUgC8AqYAvAKmAHYBuAG8AiMCvAL8AGAB/ABcAScCAAC6AQAApgBBAaYAAAA='), 'L': (600, 'WAIBBgBXAAAAVwC8AqsAvAKrAEwADgJMAA4CAAA='), 'M': (600, 'WAIBDQAyAAAAMgC8AowAvAIsAW8BzAG8AiYCvAImAgAA1AEAANQBGgJMAf8ADAH/AIQAGQKEAAAA'), 'N': (600, 'WAIBCgA5AAAAOQC8Ao8AvALNAZMAzQG8AiACvAIgAgAAyQEAAIsAKQKLAAAA'), 'O': (600, 'WAICMQAsAfT/AwH3/90A//+6AA0AmgAhAH0AOgBkAFcATwB5ADwAoAAuAMoAJAD4AB4AKQEcAF4BHgCTASQAxAEuAPIBPAAcAk8AQwJkAGUCfQCCApoAmwK6AK8C3QC9AgMBxQIsAcgCVQHFAnsBvQKeAa8CvgGbAtsBggL0AWUCCQJDAhwCHAIqAvIBNALEAToCkwE8Al4BOgIpATQC+AAqAsoAHAKgAAkCeQD0AVcA2wE6AL4BIQCeAQ0AewH//1UB9/8sAfT/IQAsAUMAVAFIAHcBVgCXAW0AsgGNAMkBtgDZAeYA4wEeAeYBXgHjAZ4B2QHWAckBBgKyAS8ClwFPAncBZgJUAXQCLAF5AgQBdALgAGYCwQBPAqUALwKPAAYCfwDWAXUAngFyAF4BdQAeAX8A5gCPALYApQCNAMEAbQDgAFYABAFIACwBQwA='), 'P': (600, 'WAICHQBKAAAASgC8AjMBvAJZAboCfAG1ApsBrAK2AZ8CzgGPAuIBfQLzAWkCAQJSAgwCOQITAiACGAIEAhkC6AEYAswBEwKwAQwClwEBAn4B8wFnAeIBUwHOAUEBtgExAZsBJAF8ARsBWQEWATMBFAGeABQBngAAABMAngBhATEBYQFUAWMBcgFqAYsBdgGfAYYBrwGbAboBsgHBAcsBwwHoAcEBBQK6AR4CrwE2Ap8BSgKLAVsCcgFmAlQBbgIxAXACngBwAg=='), 'Q': (600, 'WAICNAAsAfT/AwH3/90A//+6AA0AmgAhAH0AOgBkAFcATwB5ADwAoAAuAMoAJAD4AB4AKQEcAF4BHgCTASQAxAEuAPIBPAAcAk8AQwJkAGUCfQCCApoAmwK6AK8C3QC9AgMBxQIsAcgCVQHFAnsBvQKeAa8CvgGbAtsBggL0AWUCCQJDAhwCHAIqAvIBNALEAToCkwE8Al4BOQIiATEC6gAkArcAEQKIAPkBXwDeAT0AvQEhAJkBCwAvAmv/wQFr/0EB9f88AfX/NgH0/zEB9P8sAfT/IQAsAUMAVAFIAHcBVgCXAW0AsgGNAMkBtgDZAeYA4wEeAeYBXgHjAZ4B2QHWAckBBgKyAS8ClwFPAncBZgJUAXQCLAF5AgQBdALgAGYCwQBPAqUALwKPAAYCfwDWAXUAngFyAF4BdQAeAX8A5gCPALYApQCNAMEAbQDgAFYABAFIACwBQwA='), 'R': (600, 'WAICHQBSAAAAUgC8AikBvAJQAboCcwG1ApIBrQKuAaECxwGSAtwBgQLuAW4C/QFYAggCPwIQAiYCFQILAhcC7gEVAs0BDgKtAQMCkAH0AXQB3wFcAccBSAGpATcBhwErAR8CAAC7AQAALgEfASkBHwGmAB8BpgAAABMApgBsASYBbAFLAW4BawF1AYYBgQGcAZABrAGkAbgBugG/AdMBwQHuAb8BCgK4ASQCrAE6ApwBTQKHAVwCbAFnAkwBbgIlAXACpgBwAg=='), 'S': (600, 'WAIBgwAzAfT/DwH2/+4A+//PAAQAsgAQAJkAHwCCADIAbwBGAF4AXgBSAHgASACUAEIAswBAANMAmADTAJsAtgCjAJsArwCCAMAAbADWAFgA8QBLABABQwAzAUAAVAFCAHABSACJAVMAngFiAK4BcwC6AYYAwQGbAMMBsgDCAcUAvgHWALkB5QCxAfQApwEAAZkBDAGJARgBdgEiAWEBLQFHATcBKgFCAQoBTQHdAF0BtwBvAZcAhAF+AJwBawC2AV0A1AFVAPQBUgAYAlQAMAJYAEgCYQBdAmwAcgJ6AIUCjACWAqAApAK3ALEC0QC7Au0AwgIMAccCLgHIAk4BxgJsAcICiAG6AqIBsAK5AaICzgGSAt8BgALuAWsC+wFUAgMCPAIIAiICCgIGArIBBgKxARQCrgEiAqoBLwKjAT0CmwFKApABVgKEAWACdgFqAmYBcgJUAXgCQAF7AioBfAIQAXoC+AB1AuIAbQLOAGICvgBTArIAQgKrAC8CqQAZAqoACAKtAPkBsgDrAboA3gHDANIBzwDHAd4AvQHwALIBBQGpAR0BngE4AZQBVwGJAXQBfwGQAXMBqQFnAcABWgHUAUwB5gE9AfUBLAECAhkBDQIEARQC7QAZAtQAGgK4ABgCnAATAoIACgJqAP0BUwDtAT4A2gEsAMUBGwCsAQ4AkQECAHQB+v9UAfb/MwH0/w=='), 'T': (600, 'WAIBCAACAQAAAgFwAkYAcAJGALwCEgK8AhICcAJWAXACVgEAAA=='), 'U': (600, 'WAIBLwArAfT/CQH2/+kA+//LAAQArgARAJUAIQB+ADYAagBOAFgAagBLAIkAQQCtADsA1AA5AP8AOQC8Ao0AvAKNAPwAkADSAJgArACmAIwAuQBxANEAXADsAEwACwFDAC0BQABPAUMAbgFMAIkBXACgAXEAswGMAMABrADIAdIAywH8AMsBvAIfArwCHwL/AB0C1AAXAq0ADQKJAP8BagDuAU4A2QE2AMIBIQCoAREAjAEEAG0B+/9NAfb/KwH0/w=='), 'V': (600, 'WAIBBwD6AAAAGwC8AnUAvAIsAW0A4wG8Aj4CvAJeAQAA'), 'W': (600, 'WAIBDQBtAAAAAgC8AlcAvAKeAKAAAQG8AlcBvAK6AaAAAQK8AlYCvALrAQAAiwEAACwBGgLNAAAA'), 'X': (600, 'WAIBDAApAAAA/ABeASkAvAKJALwCLgGqAc8BvAIvArwCWwFfAS8CAADPAQAAKQETAYkAAAA='), 'Y': (600, 'WAIBCQACAQAAAgETAR8AvAJ+ALwCLAFoAdoBvAI5ArwCVgETAVYBAAA='), 'Z': (600, 'WAIBCgBFAAAARQBFAK8BcAJKAHACSgC8AhACvAIQAncCpQBMABQCTAAUAgAA'), '[': (600, 'WAIBIAAKAUf/9ABJ/+EATf/RAFX/xABg/7kAbv+xAH7/rQCR/6sAp/+rAMsCrQDhArEA9AK5AAQDxAASA9EAHQPhACUD9AApAwoBKwOpASsDqQHhAhIB4QIIAd8CAAHbAvwA0wL6AMgC+gCr//wAoP8AAZj/CAGU/xIBkv+pAZL/qQFH/w=='), '\\': (600, 'WAIBBACuAab/UwD4AqsA+AIFAqb/'), ']': (600, 'WAIBIACvAEf/rwCS/0YBkv9QAZT/WAGY/1wBoP9eAav/XgHIAlwB0wJYAdsCUAHfAkYB4QKvAOECrwArA04BKwNkASkDdwElA4cBHQOUARIDnwEEA6cB9AKrAeECrQHLAq0Bp/+rAZH/pwF+/58Bbv+UAWD/hwFV/3cBTf9kAUn/TgFH/w=='), '^': (600, 'WAIBCAA2AHYBBQG8AlMBvAIiAnYBygF2AS4BbgIqAW4CjgB2AQ=='), '_': (600, 'WAIBBABLALP/SwAAAA0CAAANArP/'), '`': (600, 'WAIBBACVARgCwwCBAsMA1wKVAWcC'), 'a': (600, 'WAICRAACAfT/5gD1/8wA+f+1AAAAoAAJAI4AFAB+ACEAcQAwAGYAQABeAFIAWABlAFQAeABTAIwAVgCwAGEAzwByAOkAigAAAakAEQHLAB0B8wAlAR8BJwGnAScBpwExAaABagGJAZIBZAGrATABswEZAbIBBAGuAfEApwHgAJ4B0QCSAcUAgwG8AHEBtgBcAWAAXAFkAHQBawCKAXUAnwGCALIBkQDDAaIA0gG2AN4BywDpAeIA8QH7APcBFQH7ATAB/AFhAfkBjAHuAa8B3QHKAcQB4AGmAe8BhAH4AV0B+wExAfsBAACzAQAArAFNAKUBTQCZATwAiwErAHwBHABqAQ4AVgEDAD4B+/8iAfb/AgH0/x4AEQE+ACgBPwA9AUQAUQFLAGIBVQByAWEAgAFwAIwBgACWAZIAnQGlAKMBugCmAc8ApwHlACYB5QAHAeQA7ADfANcA2ADGAM4AugDCALIAswCtAKMAqwCRAK0AfwCyAG4AugBgAMUAVADUAEoA5QBEAPoAPwARAT4A'), 'b': (600, 'WAICLwA9AfT/IgH1/wgB+v/xAAEA3AAMAMoAGAC6ACcArQA5AKIATACcAEwAkwAAAE4AAABOANACogDQAqIAqQGtALkBugDIAcsA1gHeAOMB8wDuAQoB9gEiAfoBPQH8AVwB+gF5AfQBlQHrAa4B3gHFAc0B2gG5AewBoQH7AYYBBwJnARACRgEVAiEBFwL5ABUC0QAQAqsABwKJAPsBagDsAU8A2gE3AMUBIwCuARIAlAEFAHkB/P9cAfb/PQH0/yEAMgFEAFABRwBrAU8AhAFdAJoBcACrAYoAuAGpAL8BzQDCAfgAvwEjAbgBRwGrAWYBmgGAAYQBkwFrAaEBUAGpATIBrAEUAakB+AChAeAAkwHKAIABuABmAasARwGkACMBoQD4AKQAzQCrAKkAuACKAMoAcADgAF0A+ABPABQBRwAyAUQA'), 'c': (600, 'WAIBUwA0AfT/EwH2//UA/P/YAAUAvAATAKQAJACNADkAegBRAGkAbABbAIsAUgCtAEwA0QBKAPgATAAfAVIAQwFbAGUBaQCEAXoAnwGOALcBpADMAb4A3QHZAOsB9gD0ARQB+gE0AfwBYAH5AYcB8AGpAeIBxwHOAeABtQH0AZgBAwJ4AQ0CUwG3AVMBsAFmAaYBeAGZAYcBiQGUAXcBnwFiAacBTAGrATMBrQEgAawBDgGoAfwAogHrAJkB2wCOAcwAgAG/AHABtABdAasASAGkADABoAAVAZ8A+ACgANsApADAAKsAqAC0AJIAvwCAAMwAbwDbAGEA6wBWAPwATQAOAUcAIAFDADMBQgBNAUQAZAFIAHkBUACKAVsAmQFoAKYBeACwAYoAtwGdAA0CnQABAngA8QFWANwBOgDCASEApQENAIMB//9eAff/NAH0/w=='), 'd': (600, 'WAICLwAbAfT//AD2/98A/P/EAAUAqgASAJMAIwB+ADcAbABPAF0AagBRAIkASACrAEMA0QBBAPkAQwAhAUgARgFRAGcBXQCGAWwAoQF+ALkBkwDNAaoA3gHEAOsB3wD0AfwA+gEbAfwBNwH7AVEB9gFoAe8BfAHlAY8B2QGeAcoBqwG7AbYBqQG2AdACCgLQAgoCAADFAQAAvAFNALYBTQCrAToAnQEoAI0BGQB7AQwAZgECAFAB+v82Afb/GwH0/yEAJgFEAEQBRwBgAU8AeAFdAI4BcACgAYoArQGpALQBzQC3AfgAtAEjAa0BRwGgAWYBjgGAAXgBkwFgAaEBRAGpASYBrAEIAakB7QChAdQAkwG+AIABrQBmAaAARwGZACMBlgD4AJkAzQCgAKkArQCKAL4AcADUAF0A7QBPAAgBRwAmAUQA'), 'e': (600, 'WAICSwAxAfT/DwH2/+8A/P/RAAYAtgAUAJwAJgCGADwAcgBUAGEAcABTAI4ASgCvAEQA0gBCAPgARAAeAUoAQQFTAGIBYACAAXEAnAGFALQBmwDKAbUA3AHRAOoB8AD0ARAB+gEzAfwBVgH6AXYB9AGTAeoBrgHcAcYBygHbAbYB7QGfAfwBhgEIAmsBEAJPARUCMgEXAhQBFwIOARcCCQEXAgQBFgL+ABYC+AAWAvIAFgLsABYC5QCVAOUAmADLAJ0AswCkAJ0ArgCKALoAeADIAGoA1wBdAOgAUwD5AEsACwFGAB4BQgAxAUEASwFCAGIBRwB2AU4AhwFYAJYBZQCiAXQArQGFALYBmAAJApgA/gF3AO8BWADbAT0AwgEkAKUBDwCDAQAAXAH3/zEB9P8SADEBsQEVAa8B+wCoAeIAnQHMAI4BuAB7AagAZAGdAEoBlgAsAcQBLAHAAUkBtwFjAakBegGYAY4BggGdAWoBqAFPAa8BMQGxAQ=='), 'f': (600, 'WAIBMABcACT/XABx/5kAcf+rAHL/ugB1/8YAef/PAID/1gCJ/9sAlf/eAKP/3wC1/98AqAFkAKgBZADwAd8A8AHfAD8C4QBjAugAgQL0AJoCBAGuAhkBvQIyAcgCUQHOAnQB0ALrAdAC6wGEAnkBhAJoAYMCWQGAAk0BewJEAXQCPAFrAjcBXwI0AVECMwE/AjMB8AHrAfAB6wGoATMBqAEzAbX/MQGR/yoBc/8eAVr/DgFG//kAN//gACz/wgAm/58AJP8='), 'g': (600, 'WAIDZAAjAZIACgGTAPIAlwDbAJ0AxgClAKQAfACgAHUAnQBtAJ0AZgCeAF4AogBYAKgAVACxAFEAuwBQAD4BUABoAU4AjgFHALABPQDOAS4A5gEaAPcBAQACAuP/BQLA/wQCqv//AZX/+AGA/+4Bbf/hAVv/0AFL/70BPP+mATD/iwEl/2wBHv9KARn/JAEY//MAGv/GACL/nwAu/30AP/9hAFX/TgBw/0IAkf8+ALb/PwDE/0IA0v9GAN//TADs/1QA9/9dAAMAZgANAHEAFwBkACEAWgAuAFIAPABOAE0ATABfAFAAcQBXAIIAYwCUAJAAzAB7AOYAbAAEAWMAJAFgAEcBYQBfAWYAdQFtAIsBdwCgAYQAtAGTAMYBpQDVAboA4wHQAO4B6gD2AQUB+gEjAfwBNwH7AUoB+QFcAfUBbQHwAScC8AEnArEBygGuAcoBpwHVAZEB3gF6AeIBYQHkAUcB4wEvAd4BGQHXAQMBzgHuAMEB2gCyAcgAoAG5AIwBqwB1AaAAXAGYAEABlAAjAZIAIQAjAdoAOgHcAFAB4QBjAeoAdAH3AIEBBwGLARoBkQEvAZMBRwGRAV8BiwF0AYEBhwF0AZYBYwGjAVABrAE6AbEBIwGzAQsBsQH2AKwB4gCjAdEAlgHDAIcBuQB0AbMAXwGxAEcBswAvAbkAGgHDAAcB0QD3AOIA6gD2AOEACwHcACMB2gAeAJEAuf+UAKT/mwCS/6gAg/+6AHf/0ABt/+kAZv8FAWL/JAFh/0IBY/9dAWf/dQFv/4oBev+cAYj/qAGX/7ABqf+yAb3/sAHN/6sB2/+iAen/lgH0/4UB/v9uAQUAUgEKAC8BCwC+AAsAqgD6/5wA5v+UAND/kQC5/w=='), 'h': (600, 'WAIBLABTAAAAUwDQAqcA0AKnAKUBswC3AcIAyAHUANYB6QDkAQEB7gEZAfYBMwH6AU4B/AF5AfkBngHuAb4B3QHYAcUB7QGnAfwBgwEFAloBCAIrAQgCAAC0AQAAtAEgAbIBQAGsAVwBogF0AZQBiAGCAZgBbQGkAVQBqwE5Aa0BJQGsARMBqAEBAaMB8ACbAeAAkQHSAIUBxgB2AbsAZgGyAFQBrAA/AagAKAGnABABpwAAAA=='), 'i': (600, 'WAICIQAmAUgCGAFJAgoBTQL/AFMC9ABcAusAZgLlAHIC4QB+AuAAjALhAJoC5QCnAusAsgL0ALwC/wDFAgoBywIYAc8CJgHQAjQBzwJBAcsCTQHFAlgBvAJgAbICZwGnAmsBmgJsAYwCawF+AmcBcgJgAWYCWAFcAk0BUwJBAU0CNAFJAiYBSAISAGQAAABkAEgAAgFIAAIBjwEAAZoB/ACiAfQApgHpAKgBdQCoAXUA8AH9APABJAHqAUAB2gFQAb4BVgGXAVYBSAD0AUgA9AEAAA=='), 'j': (600, 'WAICIQBAAUgCMgFJAiUBTQIZAVMCDgFcAgYBZgL/AHIC+wB+AvoAjAL7AJoC/wCnAgYBsgIOAbwCGQHFAiUBywIyAc8CQAHQAk4BzwJcAcsCZwHFAnIBvAJ7AbICgQGnAoUBmgKGAYwChQF+AoEBcgJ7AWYCcgFcAmcBUwJcAU0CTgFJAkABSAIYAD0AJP89AGz/AwFs/w4Bbv8WAXL/GgF7/xwBhv8cAY8BGgGaARYBogEOAaYBAwGoAYsAqAGLAPABFwHwAT4B6gFaAdoBagG+AXABlwFwAX3/agFW/1oBOv8+ASr/FwEk/w=='), 'k': (600, 'WAIBDABvAAAAbwDQAsMA0ALDAB4BkgHwAf0B8AEgARMBIAENARgCAACwAQAAwwACAcMAAAA='), 'l': (600, 'WAIBFgBLAAAASwBIAPQASAD0AG8C8gB6Au4AggLmAIYC2wCIAl0AiAJdANAC7wDQAgMBzwIVAcoCJAHDAjEBuQI7AawCQgGdAkcBiwJIAXcCSAFIAPEBSADxAQAA'), 'm': (600, 'WAIBTQAlAAAAJQDwAWoA8AFzALYBeAC2AX8AxAGIANIBkwDdAaAA6AGtAPEBvQD3Ac4A+wHgAPwB8gD7AQMB9wETAfIBIAHqAS0B3wE3AdMBQAHGAUcBtgFLAbYBUgHEAVwB0gFoAd0BdQHoAYQB8QGVAfcBpwH7AbsB/AHWAfoB7QHyAQAC5gEQAtYBHQLBASYCqQErAo0BLQJvAS0CAADbAQAA2wFiAdoBcwHXAYIB0wGQAcwBmwHEAaQBugGrAa0BrwGeAbABjgGuAYABqgFzAaIBaAGXAV8BiQFYAXkBVAFmAVMBUAFTAQAAAAEAAAABYgH/AHMB/ACCAfgAkAHyAJsB6gCkAeAAqwHTAK8BxACwAbQArgGmAKoBmQCiAY4AlwGEAIkBfQB5AXkAZgF4AFABeAAAAA=='), 'n': (600, 'WAIBKQBYAAAAWADwAZ4A8AGnAKUBrAClAbcAtgHGAMYB1wDVAesA4gEBAe4BGQH2ATMB+gFOAfwBeQH5AZ4B7gG9Ad4B1gHGAeoBqAH5AYQBAQJaAQQCKgEEAgAAsAEAALABIAGuAT8BqQFbAaABcwGTAYgBggGYAW4BpAFWAasBOQGtAR0BqgECAaMB6wCWAdUAhAHDAG4BtgBTAa8ANAGsABABrAAAAA=='), 'o': (600, 'WAICMQAsAfT/CgH2/+oA/P/MAAYAsAAUAJYAJgCAADsAbABTAFsAbgBNAI0ARACuAD4A0gA8APgAPgAeAUQAQgFNAGMBWwCCAWwAnQGAALUBlgDKAbAA3AHMAOoB6gD0AQoB+gEsAfwBTgH6AW4B9AGMAeoBqAHcAcIBygHYAbUB7AGdAf0BggELAmMBFAJCARoCHgEcAvgAGgLSABQCrgALAo0A/QFuAOwBUwDYATsAwgEmAKgBFACMAQYAbgH8/04B9v8sAfT/LQAsAUQAQQFFAFUBSQBoAU8AegFXAIsBYgCZAW8ApgF/ALIBkgC6AacAwQHAAMUB2gDGAfgAxQEWAcEBMAG6AUkBsgFeAaYBcQGZAYEBiwGOAXoBmQFoAaEBVQGnAUEBqwEsAawBFwGrAQQBpwHxAKEB3wCZAc4AjgHAAIEBsgBxAacAXgGeAEkBlwAwAZMAFgGSAPgAlQDNAJ0ApwCrAIgAvwBwANcAXADxAE8ADQFHACwBRAA='), 'p': (600, 'WAICLgBOACT/TgDwAZIA8AGcAJ4BogCeAa0AsQG7AMMBywDTAd8A4QH1AO0BDQH1ASYB+gFCAfwBXwH6AXsB9AGWAesBrgHeAcUBzQHaAbkB7AGhAfsBhgEHAmcBEAJFARUCHwEXAvcAFQLPABACqgAHAokA+gFqAOsBTwDZATcAxAEjAKwBEgCTAQUAdwH8/1oB9v87AfT/IAH2/wYB+v/vAAIA2gAMAMgAGQC5ACcArAA2AKIARgCiACT/IQAxAUQATwFHAGoBTwCDAV0AmQFwAKsBigC4AakAvwHNAMIB+AC/ASMBuAFHAasBZgGZAYABgwGTAWoBoQFPAakBMQGsARMBqQH4AKEB3wCTAckAgAG3AGYBqgBHAaMAIwGgAPgAowDNAKoAqQC3AIoAyQBwAN8AXQD4AE8AEwFHADEBRAA='), 'q': (600, 'WAICLgC5AST/uQFKAK4BOQCiASkAkwEaAIIBDQBuAQIAVwH6/zwB9v8fAfT/AAH2/+MA/P/IAAUArgASAJcAIwCCADcAcABPAGAAagBUAIkASwCqAEYAzwBEAPcARgAfAUsARQFUAGcBYACGAXAAoQGCALkBlgDNAa4A3gHGAOsB4QD0Af0A+gEaAfwBNgH6AVAB9gFoAe4BfQHjAZAB1gGgAccBrgG2AbkBpAG/AaQByQHwAQ0C8AENAiT/IQAqAUQASAFHAGQBTwB8AV0AkgFwAKQBigCxAakAuAHNALsB+AC4ASMBsQFHAaQBZgGSAYABfAGTAWQBoQFIAakBKgGsAQwBqQHwAKEB2ACTAcIAgAGwAGYBowBHAZwAIwGZAPgAnADNAKMAqQCwAIoAwgBwANgAXQDwAE8ADAFHACoBRAA='), 'r': (600, 'WAIBKwBUAAAAVABIANMASADTAI8B0gCaAc0AogHGAKYBuwCoAWEAqAFhAPAB2gDwAeoA7wH4AOwBBAHmAQ8B3gEYAdQBHgHIASIBuQEjAakBIwGUAScBlAEuAawBOAHAAUUB0gFUAeEBZwHtAX0B9QGWAfoBsgH8AQ0C/AENAqMBpgGjAYkBoAFwAZkBWgGMAUgBegE6AWUBLwFMASkBMQEnARMBJwFIAMMBSADDAQAA'), 's': (600, 'WAIBawAxAfT/BAH3/9sA//+3AA0AmAAgAH0AOQBqAFUAXQB2AFYAmwCtAJsAsgCHALoAdgDGAGYA1gBYAOgATQD+AEQAFwFAADMBPgBNAUAAZAFEAHcBTACGAVYAkwFiAJsBcACgAX4AogGNAKABoACaAbAAjwG9AIEBxgBuAc4AWAHUAD0B2gAeAd4A+ADkANYA7QC3APoAmwAJAYQAHAF0ADQBagBPAWcAbwFqAIwBdACnAYQAvwGaANQBtgDmAdYA8gH7APkBJQH8AU4B+gFzAfIBkwHmAa4B1AHEAb8B1QGlAeEBhgHnAWQBlAFkAZEBdQGKAYQBfwGSAXIBngFhAacBTgGuAToBsgEjAbMBDAGyAfgArgHmAKkB1wCgAcsAlwHDAIsBvgB+AbwAcAG+AGIBxABVAc0ASQHaAD4B7AA2AQIBLgEcASkBOwElAVQBIgFtAR0BhAEYAZoBEQGuAQkBwQH/ANEB8wDeAeUA6gHUAPIBwQD2AaoA+AGRAPcBewDyAWYA6wFTAOABQADSATAAwQEhAK4BFACZAQgAggEAAGgB+f9OAfX/MQH0/w=='), 't': (600, 'WAIBIgBgAQAAQAECACMBCAAKARMA9QAhAOQANQDYAE8A0ABwAM4AmADOAKgBUACoAVAA8AGbAPABsgDzAcMA/AHPAAwC1gAiAuQAbwIiAW8CIgHwAegB8AHoAagBIgGoASIBmAAjAYUAJwF0AC0BZwA2AV0AQQFWAFABUABjAU0AeQFMAOgBTADoAQAA'), 'u': (600, 'WAIBKgAJAfT/3wD3/7oAAgCbABIAgQAqAG0ASABeAGwAVgCWAFMAxgBTAPABpwDwAacA0ACpALEArgCVALgAfQDEAGgA1QBYAOoATAACAUUAHgFDADsBRgBVAU0AbQFaAIMBbACVAYIAogGdAKkBvACsAeAArAHwAQAC8AEAAgAAugEAALEBSwCsAUsAoQE6AJIBKgCBARsAbQEOAFcBAgA+Afr/JQH2/wkB9P8='), 'v': (600, 'WAIBBwD7AAAAIQDwAYEA8AEsAVwA2AHwATcC8AFcAQAA'), 'w': (600, 'WAIBDQB8AAAADgDwAWEA8AGoAH0A/QDwAVsB8AGwAX0A9wHwAUsC8AHcAQAAhgEAACwBgQHSAAAA'), 'x': (600, 'WAIBDABJAAAA8gD4AEUA8AGiAPABLAEoAbYB8AETAvABZgH4AA8CAACyAQAALAHJAKUAAAA='), 'y': (600, 'WAIBCQCVACT/DwEwAPIAMAAuAPABiQDwASwBcADYAfABMALwAe0AJP8='), 'z': (600, 'WAIBCgBmAAAAZgBNAIoBogFrAKIBawDwAe0B8AHtAaMByABOAPIBTgDyAQAA'), '{': (600, 'WAIBegCIAUf/ZgFJ/0cBUP8tAVv/FgFq/wMBf//2AJn/7gC4/+sA3P/rAO//7AAAAO4AEQDwACAA8wAwAPYAQAD5AFEA/ABiAP4AdAAAAYgAAQGeAAEBtgAAAcoA+wDdAPQA7QDqAPoA3QAGAc0ADgG5ABIBoQAUAXIAFAFyAF4BoQBeAbkAYAHNAGQB3QBsAeoAeAH0AIUB+wCVAQABqAEBAbwBAQHUAQAB6gH+AP4B/AAQAvkAIgL2ADIC8wBCAvAAUgLuAGEC7AByAusAgwLrAJYC7gC6AvYA2QIDAfMCFgEIAy0BFwNHASIDZgEpA4gBKwPoASsD6AHhApEB4QJ+AeACbQHcAl4B1gJSAc4CSAHCAkIBtAI9AaICPAGNAjwBegI9AWgCPwFXAkIBSAJEATkCRwEqAkoBGwJMAQwCTwH7AVEB6gFSAdcBUgHCAVEBqQFMAZIBRQF9ATsBagEvAVsBIAFNAREBQwH/ADsB/wA3AREBLwEgASUBLwEXATsBCAFFAfUATAHgAFEByQBSAbAAUgGbAFEBiABPAXcATAFmAEoBVwBHAUgARAE5AEIBKgA/ARsAPQEKADwB+P88AeX/PQHQ/0IBvv9IAbD/UgGk/14BnP9tAZb/fgGS/5EBkf/oAZH/6AFH/w=='), '|': (600, 'WAIBBAACAfL+AgHQAlYB0AJWAfL+'), '}': (600, 'WAIBegBwAEf/cACR/8cAkf/aAJL/6wCW//oAnP8GAaT/EAGw/xYBvv8bAdD/HAHl/xwB+P8bAQoAGQEbABYBKgAUATkAEQFIAA4BVwAMAWYACQF3AAcBiAAGAZsABgGwAAcByQAMAeAAEwH1AB0BCAEpARcBOAElAUcBLwFZATcBWQE7AUcBQwE4AU0BKQFbAR0BagETAX0BDAGSAQcBqQEGAcIBBgHXAQcB6gEJAfsBDAEMAg4BGwIRASoCFAE5AhYBSAIZAVcCGwFoAhwBegIcAY0CGwGiAhYBtAIQAcICBgHOAvoA1gLrANwC2gDgAscA4QJwAOECcAArA9AAKwPyACkDEQEiAysBFwNCAQgDVQHzAmIB2QJqAboCbQGWAm0BgwJsAXICagFhAmgBUgJlAUICYgEyAl8BIgJcARACWgH+AVgB6gFXAdQBVwG8AVgBqAFdAZUBZAGFAW4BeAF7AWwBiwFkAZ8BYAG3AV4B5gFeAeYBFAG3ARQBnwESAYsBDgF7AQYBbgH6AGQB7QBdAd0AWAHKAFcBtgBXAZ4AWAGIAFoBdABcAWIAXwFRAGIBQABlATAAaAEgAGoBEQBsAQAAbQHv/20B3P9qAbj/YgGZ/1UBf/9CAWr/KwFb/xEBUP/yAEn/0ABH/w=='), '~': (600, 'WAIBQwCDAfoAdQH7AGcB/ABaAQABTgEEAUIBCQE3AQ8BLAEVASIBGwEXASEBDQEnAQMBLQH6ADIB8AA2AeYAOQHcADoB0gA7AcYAOgG7ADcBsgAxAakAKgGiACABnAAVAZgACAGWAPoATwD6AFQAGwFcADgBaQBQAXgAZAGMAHMBoQB9AboAhAHVAIYB4wCFAfEAhAH+AIEBCgF8ARYBeAEhAXIBLAFsATYBZgFBAWABSwFaAVUBVAFeAU8BaAFLAXIBSAF8AUYBhgFFAZIBRgGdAUoBpgFPAa8BVwG2AWEBvAFsAcABeAHCAYYBCQKGAQQCZQH8AUgB7wEwAeABHAHMAQ0BtwEDAZ4B/ACDAfoA'), 'ä': (600, 'WAIERAACAfT/5gD1/8wA+f+1AAAAoAAJAI4AFAB+ACEAcQAwAGYAQABeAFIAWABlAFQAeABTAIwAVgCwAGEAzwByAOkAigAAAakAEQHLAB0B8wAlAR8BJwGnAScBpwExAaABagGJAZIBZAGrATABswEZAbIBBAGuAfEApwHgAJ4B0QCSAcUAgwG8AHEBtgBcAWAAXAFkAHQBawCKAXUAnwGCALIBkQDDAaIA0gG2AN4BywDpAeIA8QH7APcBFQH7ATAB/AFhAfkBjAHuAa8B3QHKAcQB4AGmAe8BhAH4AV0B+wExAfsBAACzAQAArAFNAKUBTQCZATwAiwErAHwBHABqAQ4AVgEDAD4B+/8iAfb/AgH0/x4AEQE+ACgBPwA9AUQAUQFLAGIBVQByAWEAgAFwAIwBgACWAZIAnQGlAKMBugCmAc8ApwHlACYB5QAHAeQA7ADfANcA2ADGAM4AugDCALIAswCtAKMAqwCRAK0AfwCyAG4AugBgAMUAVADUAEoA5QBEAPoAPwARAT4AIQCMATUCgAE2AnYBOQJsAT8CZAFGAlwBTwJXAVgCVAFjAlMBbgJUAXoCVwGEAlwBjgJkAZcCbAGeAnYBpAKAAacCjAGoApgBpwKiAaQCrAGeArQBlwK7AY4CwAGEAsMBegLEAW4CwwFjAsABWAK7AU8CtAFGAqwBPwKiATkCmAE2AowBNQIhANUANQLJADYCvwA5ArUAPwKsAEYCpQBPAqAAWAKdAGMCnABuAp0AegKgAIQCpQCOAqwAlwK1AJ4CvwCkAskApwLVAKgC4QCnAusApAL1AJ4C/gCXAgUBjgIKAYQCDQF6Ag4BbgINAWMCCgFYAgUBTwL+AEYC9QA/AusAOQLhADYC1QA1Ag=='), 'ö': (600, 'WAIEMQAsAfT/CgH2/+oA/P/MAAYAsAAUAJYAJgCAADsAbABTAFsAbgBNAI0ARACuAD4A0gA8APgAPgAeAUQAQgFNAGMBWwCCAWwAnQGAALUBlgDKAbAA3AHMAOoB6gD0AQoB+gEsAfwBTgH6AW4B9AGMAeoBqAHcAcIBygHYAbUB7AGdAf0BggELAmMBFAJCARoCHgEcAvgAGgLSABQCrgALAo0A/QFuAOwBUwDYATsAwgEmAKgBFACMAQYAbgH8/04B9v8sAfT/LQAsAUQAQQFFAFUBSQBoAU8AegFXAIsBYgCZAW8ApgF/ALIBkgC6AacAwQHAAMUB2gDGAfgAxQEWAcEBMAG6AUkBsgFeAaYBcQGZAYEBiwGOAXoBmQFoAaEBVQGnAUEBqwEsAawBFwGrAQQBpwHxAKEB3wCZAc4AjgHAAIEBsgBxAacAXgGeAEkBlwAwAZMAFgGSAPgAlQDNAJ0ApwCrAIgAvwBwANcAXADxAE8ADQFHACwBRAAhAIgBNQJ8ATYCcgE5AmgBPwJgAUYCWAFPAlMBWAJQAWMCTwFuAlABegJTAYQCWAGOAmABlwJoAZ4CcgGkAnwBpwKIAagClAGnAp4BpAKoAZ4CsAGXArcBjgK8AYQCvwF6AsABbgK/AWMCvAFYArcBTwKwAUYCqAE/Ap4BOQKUATYCiAE1AiEA0QA1AsUANgK7ADkCsQA/AqgARgKhAE8CnABYApkAYwKYAG4CmQB6ApwAhAKhAI4CqACXArEAngK7AKQCxQCnAtEAqALdAKcC5wCkAvEAngL6AJcCAQGOAgYBhAIJAXoCCgFuAgkBYwIGAVgCAQFPAvoARgLxAD8C5wA5At0ANgLRADUC'), 'ü': (600, 'WAIDKgAJAfT/3wD3/7oAAgCbABIAgQAqAG0ASABeAGwAVgCWAFMAxgBTAPABpwDwAacA0ACpALEArgCVALgAfQDEAGgA1QBYAOoATAACAUUAHgFDADsBRgBVAU0AbQFaAIMBbACVAYIAogGdAKkBvACsAeAArAHwAQAC8AEAAgAAugEAALEBSwCsAUsAoQE6AJIBKgCBARsAbQEOAFcBAgA+Afr/JQH2/wkB9P8hAIYBNQJ6ATYCcAE5AmYBPwJeAUYCVgFPAlEBWAJOAWMCTQFuAk4BegJRAYQCVgGOAl4BlwJmAZ4CcAGkAnoBpwKGAagCkgGnApwBpAKmAZ4CrgGXArUBjgK6AYQCvQF6Ar4BbgK9AWMCugFYArUBTwKuAUYCpgE/ApwBOQKSATYChgE1AiEAzwA1AsMANgK5ADkCrwA/AqYARgKfAE8CmgBYApcAYwKWAG4ClwB6ApoAhAKfAI4CpgCXAq8AngK5AKQCwwCnAs8AqALbAKcC5QCkAu8AngL4AJcC/wCOAgQBhAIHAXoCCAFuAgcBYwIEAVgC/wBPAvgARgLvAD8C5QA5AtsANgLPADUC'), 'Ä': (600, 'WAIECAAhAAAA/AC8Al0BvAI3AgAA2wEAAKgBrgCwAK4AfQAAAAQAKgFGAsUA9ACTAfQALgFGAiEAiAEBA3wBAgNyAQUDaAELA2ABEgNYARsDUwEkA1ABLwNPAToDUAFGA1MBUANYAVoDYAFjA2gBagNyAXADfAFzA4gBdAOUAXMDngFwA6gBagOwAWMDtwFaA7wBUAO/AUYDwAE6A78BLwO8ASQDtwEbA7ABEgOoAQsDngEFA5QBAgOIAQEDIQDRAAEDxQACA7sABQOxAAsDqAASA6EAGwOcACQDmQAvA5gAOgOZAEYDnABQA6EAWgOoAGMDsQBqA7sAcAPFAHMD0QB0A90AcwPnAHAD8QBqA/oAYwMBAVoDBgFQAwkBRgMKAToDCQEvAwYBJAMBARsD+gASA/EACwPnAAUD3QACA9EAAQM='), 'Ö': (600, 'WAIEMQAsAfT/AwH3/90A//+6AA0AmgAhAH0AOgBkAFcATwB5ADwAoAAuAMoAJAD4AB4AKQEcAF4BHgCTASQAxAEuAPIBPAAcAk8AQwJkAGUCfQCCApoAmwK6AK8C3QC9AgMBxQIsAcgCVQHFAnsBvQKeAa8CvgGbAtsBggL0AWUCCQJDAhwCHAIqAvIBNALEAToCkwE8Al4BOgIpATQC+AAqAsoAHAKgAAkCeQD0AVcA2wE6AL4BIQCeAQ0AewH//1UB9/8sAfT/IQAsAUMAVAFIAHcBVgCXAW0AsgGNAMkBtgDZAeYA4wEeAeYBXgHjAZ4B2QHWAckBBgKyAS8ClwFPAncBZgJUAXQCLAF5AgQBdALgAGYCwQBPAqUALwKPAAYCfwDWAXUAngFyAF4BdQAeAX8A5gCPALYApQCNAMEAbQDgAFYABAFIACwBQwAhAIgBAQN8AQIDcgEFA2gBCwNgARIDWAEbA1MBJANQAS8DTwE6A1ABRgNTAVADWAFaA2ABYwNoAWoDcgFwA3wBcwOIAXQDlAFzA54BcAOoAWoDsAFjA7cBWgO8AVADvwFGA8ABOgO/AS8DvAEkA7cBGwOwARIDqAELA54BBQOUAQIDiAEBAyEA0QABA8UAAgO7AAUDsQALA6gAEgOhABsDnAAkA5kALwOYADoDmQBGA5wAUAOhAFoDqABjA7EAagO7AHADxQBzA9EAdAPdAHMD5wBwA/EAagP6AGMDAQFaAwYBUAMJAUYDCgE6AwkBLwMGASQDAQEbA/oAEgPxAAsD5wAFA90AAgPRAAED'), 'Ü': (600, 'WAIDLwArAfT/CQH2/+kA+//LAAQArgARAJUAIQB+ADYAagBOAFgAagBLAIkAQQCtADsA1AA5AP8AOQC8Ao0AvAKNAPwAkADSAJgArACmAIwAuQBxANEAXADsAEwACwFDAC0BQABPAUMAbgFMAIkBXACgAXEAswGMAMABrADIAdIAywH8AMsBvAIfArwCHwL/AB0C1AAXAq0ADQKJAP8BagDuAU4A2QE2AMIBIQCoAREAjAEEAG0B+/9NAfb/KwH0/yEAiAEBA3wBAgNyAQUDaAELA2ABEgNYARsDUwEkA1ABLwNPAToDUAFGA1MBUANYAVoDYAFjA2gBagNyAXADfAFzA4gBdAOUAXMDngFwA6gBagOwAWMDtwFaA7wBUAO/AUYDwAE6A78BLwO8ASQDtwEbA7ABEgOoAQsDngEFA5QBAgOIAQEDIQDRAAEDxQACA7sABQOxAAsDqAASA6EAGwOcACQDmQAvA5gAOgOZAEYDnABQA6EAWgOoAGMDsQBqA7sAcAPFAHMD0QB0A90AcwPnAHAD8QBqA/oAYwMBAVoDBgFQAwkBRgMKAToDCQEvAwYBJAMBARsD+gASA/EACwPnAAUD3QACA9EAAQM='), 'ß': (600, 'WAIBlQCFAfT/XAH3/zgBAAAZAQ8A/gAkAOkAPgDZAF0AzwCAAMoAqQAgAakAIwGSACkBfgAxAWwAPQFcAEsBTwBcAUYAcAFBAIYBPwCcAUEArwFFAMABTQDOAVgA2QFlAOIBdADmAYYA6AGZAOcBrADiAb4A3AHMANIB2QDFAeQAtQHvAKEB+QCJAQIBcAELAVoBFgFGASIBNAEwASYBQAEbAVIBFQFnARMBfwEUAYwBFgGYARkBowEeAa0BJAG2ASoBvgEyAcUBOgHMAUIB0wFKAdoBUgHgAVoB5gFiAewBagHzAXAB+gF2AQECewEJAn4BEgKAARwCgQEnAn8BOwJ5AU0CcAFdAmIBagJSAXYCPwF+AikBggIQAYQC8wCCAtkAewLEAG8CswBeAqYASgKcADIClwAXApUA+AGVAAAAQQAAAEEA/QFCABoCRwA2Ak4AUAJYAGgCZAB/AnQAkwKHAKUCnAC0ArUAwALRAMkC7wDOAhEB0AI+Ac0CZQHEAoYBtgKiAaICuAGJAsgBbQLRAU8C1AEuAtMBHgLRAQ8CzgECAskB9gHDAesBvQHiAbYB2QGuAdIBpgHKAZ4BxAGWAb4BjgG4AYYBsgF/Aa0BeQGnAXMBoQFuAZsBawGUAWkBjAFoAYQBaQF5AW0BbwFyAWYBegFeAYYBVgGWAU4BqgFGAcIBPQHfATEB9wEkAQ0CFAEeAgIBLALuADUC1wA7ArwAPQKfADwCiAA4AnEAMQJcACcCSAAbAjYADAIlAPsBFwDoAQoA0gEBALoB+v+hAfX/hQH0/w=='), '°': (600, 'WAICMQAsAaMBGAGkAQYBpwH0AK0B4gC0AdMAvgHEAMoBuADXAa4A5wGlAPgBnwALApsAHwKaADUCmwBKAp8AXgKlAHECrgCCArgAkgLEAJ8C0wCrAuIAtgL0AL4CBgHDAhgBxwIsAcgCQAHHAlIBwwJkAb4CdgG2AoUBqwKUAZ8CoAGSAqsBggK0AXECugFeAr4BSgK/ATUCvgEfAroBCwK0AfgBqwHnAaAB1wGUAcoBhQG+AXYBtAFkAa0BUgGnAUABpAEsAaMBIQAsAeABPAHhAUsB5gFZAe0BZgH3AXABBAJ4ARICfAEjAn4BNgJ8AUgCeAFZAnABaAJmAXQCWQF+AksBhQI8AYoCLAGLAhwBigINAYUC/wB+AvIAdALoAGgC4ABZAtwASALaADYC3AAjAuAAEgLoAAQC8gD3Af8A7QENAeYBHAHhASwB4AE='), '·': (600, 'WAIBIQAsARYBHQEXAQ8BGwEDASIB9wArAe0ANgHmAEIB4gBQAeEAXwHiAG0B5gB7Ae0AhwH3AJIBAwGbAQ8BogEdAaYBLAGnATsBpgFJAaIBVQGbAWEBkgFrAYcBcgF7AXYBbQF3AV8BdgFQAXIBQgFrATYBYQErAVUBIgFJARsBOwEXASwBFgE='), '–': (600, 'WAIBBABfADoBXwCCAfkBggH5AToB'), '—': (600, 'WAIBBAAAADoBAACCAVgCggFYAjoB'), '…': (600, 'WAIDIQBiAP7/UwD//0YAAwA5AAoALgATACUAHgAeACoAGgA4ABkARwAaAFUAHgBjACUAbwAuAHoAOQCDAEYAigBTAI4AYgCPAHAAjgB+AIoAigCDAJUAegCeAG8ApQBjAKkAVQCqAEcAqQA4AKUAKgCeAB4AlQATAIoACgB+AAMAcAD//2IA/v8hACwB/v8eAf//EAEDAAQBCgD4ABMA7wAeAOgAKgDkADgA4wBHAOQAVQDoAGMA7wBvAPgAegAEAYMAEAGKAB4BjgAsAY8AOgGOAEgBigBUAYMAYAF6AGkBbwBwAWMAdAFVAHUBRwB0ATgAcAEqAGkBHgBgARMAVAEKAEgBAwA6Af//LAH+/yEA9gH+/+gB///aAQMAzgEKAMMBEwC6AR4AswEqAK8BOACuAUcArwFVALMBYwC6AW8AwwF6AM4BgwDaAYoA6AGOAPYBjwAFAo4AEgKKAB8CgwAqAnoAMwJvADoCYwA+AlUAPwJHAD4COAA6AioAMwIeACoCEwAfAgoAEgIDAAUC///2Af7/'), 'é': (600, 'WAIDSwAxAfT/DwH2/+8A/P/RAAYAtgAUAJwAJgCGADwAcgBUAGEAcABTAI4ASgCvAEQA0gBCAPgARAAeAUoAQQFTAGIBYACAAXEAnAGFALQBmwDKAbUA3AHRAOoB8AD0ARAB+gEzAfwBVgH6AXYB9AGTAeoBrgHcAcYBygHbAbYB7QGfAfwBhgEIAmsBEAJPARUCMgEXAhQBFwIOARcCCQEXAgQBFgL+ABYC+AAWAvIAFgLsABYC5QCVAOUAmADLAJ0AswCkAJ0ArgCKALoAeADIAGoA1wBdAOgAUwD5AEsACwFGAB4BQgAxAUEASwFCAGIBRwB2AU4AhwFYAJYBZQCiAXQArQGFALYBmAAJApgA/gF3AO8BWADbAT0AwgEkAKUBDwCDAQAAXAH3/zEB9P8SADEBsQEVAa8B+wCoAeIAnQHMAI4BuAB7AagAZAGdAEoBlgAsAcQBLAHAAUkBtwFjAakBegGYAY4BggGdAWoBqAFPAa8BMQGxAQQA+wAYAvsAZwLNAdcCzQGBAg=='), 'è': (600, 'WAIDSwAxAfT/DwH2/+8A/P/RAAYAtgAUAJwAJgCGADwAcgBUAGEAcABTAI4ASgCvAEQA0gBCAPgARAAeAUoAQQFTAGIBYACAAXEAnAGFALQBmwDKAbUA3AHRAOoB8AD0ARAB+gEzAfwBVgH6AXYB9AGTAeoBrgHcAcYBygHbAbYB7QGfAfwBhgEIAmsBEAJPARUCMgEXAhQBFwIOARcCCQEXAgQBFgL+ABYC+AAWAvIAFgLsABYC5QCVAOUAmADLAJ0AswCkAJ0ArgCKALoAeADIAGoA1wBdAOgAUwD5AEsACwFGAB4BQgAxAUEASwFCAGIBRwB2AU4AhwFYAJYBZQCiAXQArQGFALYBmAAJApgA/gF3AO8BWADbAT0AwgEkAKUBDwCDAQAAXAH3/zEB9P8SADEBsQEVAa8B+wCoAeIAnQHMAI4BuAB7AagAZAGdAEoBlgAsAcQBLAHAAUkBtwFjAakBegGYAY4BggGdAWoBqAFPAa8BMQGxAQQAaQEYApcAgQKXANcCaQFnAg=='), 'á': (600, 'WAIDRAACAfT/5gD1/8wA+f+1AAAAoAAJAI4AFAB+ACEAcQAwAGYAQABeAFIAWABlAFQAeABTAIwAVgCwAGEAzwByAOkAigAAAakAEQHLAB0B8wAlAR8BJwGnAScBpwExAaABagGJAZIBZAGrATABswEZAbIBBAGuAfEApwHgAJ4B0QCSAcUAgwG8AHEBtgBcAWAAXAFkAHQBawCKAXUAnwGCALIBkQDDAaIA0gG2AN4BywDpAeIA8QH7APcBFQH7ATAB/AFhAfkBjAHuAa8B3QHKAcQB4AGmAe8BhAH4AV0B+wExAfsBAACzAQAArAFNAKUBTQCZATwAiwErAHwBHABqAQ4AVgEDAD4B+/8iAfb/AgH0/x4AEQE+ACgBPwA9AUQAUQFLAGIBVQByAWEAgAFwAIwBgACWAZIAnQGlAKMBugCmAc8ApwHlACYB5QAHAeQA7ADfANcA2ADGAM4AugDCALIAswCtAKMAqwCRAK0AfwCyAG4AugBgAMUAVADUAEoA5QBEAPoAPwARAT4ABAD5ABgC+QBnAssB1wLLAYEC'), 'à': (600, 'WAIDRAACAfT/5gD1/8wA+f+1AAAAoAAJAI4AFAB+ACEAcQAwAGYAQABeAFIAWABlAFQAeABTAIwAVgCwAGEAzwByAOkAigAAAakAEQHLAB0B8wAlAR8BJwGnAScBpwExAaABagGJAZIBZAGrATABswEZAbIBBAGuAfEApwHgAJ4B0QCSAcUAgwG8AHEBtgBcAWAAXAFkAHQBawCKAXUAnwGCALIBkQDDAaIA0gG2AN4BywDpAeIA8QH7APcBFQH7ATAB/AFhAfkBjAHuAa8B3QHKAcQB4AGmAe8BhAH4AV0B+wExAfsBAACzAQAArAFNAKUBTQCZATwAiwErAHwBHABqAQ4AVgEDAD4B+/8iAfb/AgH0/x4AEQE+ACgBPwA9AUQAUQFLAGIBVQByAWEAgAFwAIwBgACWAZIAnQGlAKMBugCmAc8ApwHlACYB5QAHAeQA7ADfANcA2ADGAM4AugDCALIAswCtAKMAqwCRAK0AfwCyAG4AugBgAMUAVADUAEoA5QBEAPoAPwARAT4ABABnARgClQCBApUA1wJnAWcC'), 'ç': (600, 'WAICUwA0AfT/EwH2//UA/P/YAAUAvAATAKQAJACNADkAegBRAGkAbABbAIsAUgCtAEwA0QBKAPgATAAfAVIAQwFbAGUBaQCEAXoAnwGOALcBpADMAb4A3QHZAOsB9gD0ARQB+gE0AfwBYAH5AYcB8AGpAeIBxwHOAeABtQH0AZgBAwJ4AQ0CUwG3AVMBsAFmAaYBeAGZAYcBiQGUAXcBnwFiAacBTAGrATMBrQEgAawBDgGoAfwAogHrAJkB2wCOAcwAgAG/AHABtABdAasASAGkADABoAAVAZ8A+ACgANsApADAAKsAqAC0AJIAvwCAAMwAbwDbAGEA6wBWAPwATQAOAUcAIAFDADMBQgBNAUQAZAFIAHkBUACKAVsAmQFoAKYBeACwAYoAtwGdAA0CnQABAngA8QFWANwBOgDCASEApQENAIMB//9eAff/NAH0/ygA7AD9/uwAMv9QATL/XQEz/2kBNf9zATn/fAE+/4MBRf+IAU3/iwFX/4wBYv+LAWz/iAF1/4MBff98AYP/cwGI/2kBi/9dAY3/UAGO/xcBjv8XAQcAUAEHAFABwf9ZAcH/cgHA/4kBu/+dAbT/rwGq/70BnP/IAYz/zgF4/9ABYf/OAUr/yAE2/70BJf+uARf/nAEM/4gBBP9xAf/+WAH9/g=='), 'ñ': (600, 'WAICKQBYAAAAWADwAZ4A8AGnAKUBrAClAbcAtgHGAMYB1wDVAesA4gEBAe4BGQH2ATMB+gFOAfwBeQH5AZ4B7gG9Ad4B1gHGAeoBqAH5AYQBAQJaAQQCKgEEAgAAsAEAALABIAGuAT8BqQFbAaABcwGTAYgBggGYAW4BpAFWAasBOQGtAR0BqgECAaMB6wCWAdUAhAHDAG4BtgBTAa8ANAGsABABrAAAADMAfgFDAnEBRAJkAUYCWQFJAk4BTgJFAVMCPAFYAjMBXQIrAWICIwFnAhoBagIRAWwCBwFtAvcAagLqAGMC4gBWAt0ARQKlAEUCqABcAq4AcAK2AIECwgCPAs8AmgLfAKIC8ACnAgMBqQIQAagCHQGmAigBowIyAZ4COwGZAkQBlAJNAY8CVQGKAl0BhQJmAYICcAGAAnoBfwKLAYICmAGJAqEBlgKmAacC3QGnAtsBkQLWAX0CzQFsAsIBXgKzAVICowFKApIBRQJ+AUMC')}

# Exact engraved key glyphs from the bundled licensed Sora.af; native renderer metrics are not used.
SORA_KEY_GLYPHS={
    ' ': (344, 'WAEA'),
    '!': (223, '3wACBQAJ6gm3FbcV6gnqBQAIAAjzFvMWAAgA'),
    '%': (638, 'fgIFBQAZADS3PbciABkASwAS3xDfDt4N3gzdCtwJ3AjbB9kG2AXXBNYE1QTTA9ID0APOA8wDyQPHA8YDxAPDBMAEwAW+Br0GvAe8CLoJuQu4DLgNtw+3EbYTthW2F7cYtxq3G7gcuR25HrofuyC9Ib4ivyPBI8IjxCTFJMgkySTNJM4k0CPRI9Mi1CLVItch2CDZH9oe2x3cHN0b3RreGN4W3xTfEt8wABLXEdcQ1g/WDtUN1A3UDNIM0QvPC80LzAvKC8gLxwzEDMMNwg3BDsAPvxC/Eb4TvhS+Fr4Wvxe/GcAZwRrDG8QbxRvHG8gbyxvMG84b0BrSGtMZ1BnVGNYX1hXXFNcS10kAQgE/AT4APQA7ADoAOP83/jb9Nvw0+zT6M/kz9zL2MvUy8zLxMu8y7DLqMugy5jPlM+M04TXgNd823jjcONw52zvaPdo+2UDZQtlE2UbZSNpJ2krbS9tN3E7eT99Q4VHiUeNS5VLnU+lT6lPsU+9T8FPyUvRS9lL3UflQ+0/8Tv1N/kz/SwBJAEgARgBFAUQBQgExAEH6P/k/+T34Pfc89zv1O/Q68jrvOuw66jrpO+c75TzkPOQ94z7iP+JB4ULhQ+FE4UXhRuJG4kfjSONI5EnlSeZK6ErpSutK7ErvSvFK8krzSfVI90j4R/hG+UX5RPpD+kH6'),
    '&': (520, 'CAICkQA+2T3bPd094D3iPOQ85TznO+o67DnvOfA38jf0QwA1ADD7L/0t/iz+Kv8pACgAJgAkACMBIQEeAR0BGgEZARcBFQETABAADv8M/gv9CvwJ+wf5BvgF9wX1BPQE8wPxA/AC7gLsAuoC6QPmA+UD5ATiBOEF4AbfBt4H3AnbCtkM2A3XD9YO1A3TDdEM0AzPDM0MzAzJDMgMxgzFDcQNww7BDsAPvxC9EL0RvBK7FLoVuRe5GLgauBy3HrcftyK3JLcmtym3KrcvtzO4M8IxwS/BJ8EkwSLBIcEewR3BHMIbwhrDGcMYxBjFF8YXyBfJF8sXzRfPF9AY0RnSGtQb1hzYHtkf2i/sMOsw6THnMuUy4zLhM98z3DPZKNko0EPQQ9k+2SkAFN0Y4Sn0KPUn9ib3JPcj+CH4IPgf+B34HPga+Bj4F/gW9xX3FPYT9hL1EfQQ8xDzD/EO8A7uDu0O7A7qDukO6A7nDuYP5A/jEOIR4RLfE94U3Q=='),
    "'": (193, 'wQABBQAI1Ai3ErcS1AjU'),
    '(': (282, 'GgEBWQAXEhYQFA4TDBEKEAgPBw4FDQMMAQwAC/4K/Qn6CfkI9gfzB/AG7QbrBugG5gbkBuIG4AbdBtoH1wfVB9QI0QjOCcwKygvHC8YMxA7BD78QvBG7ErkUtxW1F7MksyK1ILgfuR67HL0bwBrCGcQYxRfIFssVzBTPE9IT1BPVEtgS2hLcEuAS4hLlEugS6hLsEu4T8BPzFPUU+BX6Fv0X/hgAGQIbBRwHHQgeCiANIg8kEhcS'),
    ')': (282, 'GgEBVgAOEgESAxAFDQcLCAkKBgsEDAINAA7+D/wQ+RH3EvQS8hPwE+4T7BPpE+cU5RTiFN4T3BPaE9cS1BLSEdAQzQ/KD8kOxg3EDMMLwQm+CL0HugW4BLYCtQGzDrMPtBG3ErgUuha9F8AYwhnEGsYbyRzLHc0dzx7RHtQe1h/ZH90f3x/iH+Qf5x/qH+0e7x7yHfQd9hz4HPsb/Rr/GQEYBBYGFAkTCxINEQ4QEA4S'),
    '+': (438, 'tgEBDQAY9hjjBuMG2RjZGMYixiLZNdk14yLjIvYY9g=='),
    ',': (200, 'yAABBQALEAIMC/IV9QsQ'),
    '-': (379, 'ewEBBQAF6gXfLN8s6gXq'),
    '.': (200, 'yAABBQAGAAbyFPIUAAYA'),
    '/': (275, 'EwEBBQACBhayIrINBgIG'),
    '0': (557, 'LQICdAAkASIBIAEfAR0BHAAbABkAGAAXABb/FP4T/RL8EPsO+Q34DfcM9QrzCvIJ8AjuCOwH6QfnBuQG4gbfBtkG1wbVB9IHzgjMCckJyArGCsULwwzBDsAPvw++EbwSuxS6FrkXuBm3G7cdth+2IbYjtSS1JrUotSq2LLYutjC3Mrg0uTW5Nro4uzi8Or07vjy/PcA+wj/EQMZAxkHIQstDzUPPQ9BE00TWRNlE30TgROJE5EPmQ+hD6kLsQu5B70HxQPI/8z/1PvY99zz4O/o6+zn8OP02/jX+MwAxADAALgErASoBKQEmASQBVwAj9yH3H/ce9hz2G/Ua9BjzGPIX8RbwFe4V7RTrFOoT5xPmE+MS4RLfEtsS2hLWE9UT0xPRFM4UzRXLFckWyBfHGMUZxRrDG8Mcwh3CH8EgwSHBI8AlwCbAKMApwSrBLMIuwjDDMMQxxTLGM8c0yDTJNco2yzbNN9A30jfUONY42TjcON444DjiN+Q35jfnN+k26zXtNe808DPxMvMx9C/1LvYt9iv3Kfcn9yX3I/c='),
    '1': (312, 'OAEBBwATABPCA8IDtx+3HwATAA=='),
    '2': (460, 'zAEBjgAHAAfzB/EH7wfuCOwI6wnqCukL5w3mDuUQ5BLjE+IV4SLbI9ol2ibZJ9go1ynWKtQr0yzSLNEszyzOLM0syyzKLMgrxyvFKsQpwyjDKMImwSXBJMAjwCLAIMAfwB3AHMAbwBrAGcEXwRfCFsIVwxTEE8UTxhLHEsgSyhHLEc0GzQbLBsoGxwfFB8QIwwnBCcAKvwu9DLwOuw+6ELkSuBO3FLcWtxe2GrYctR61ILUjtiW2JrYotyq3K7gtuS65L7owuzG8Mr0zvjS/NcE2wjbDN8U3xjfHOMk4yzjMOM440DfSN9M31TbWNtc12TTaM9sy3DDeLuAt4SvhKuIo4yfkGeoX6xbsFe0U7hPuE+8T8BLxEvMS9jn2OQAHAA=='),
    '3': (460, 'zAEBgwAeARwBGgEYARYAFAATABEAEP8O/w39DP0K/An6CPkH+Af3BvUF9AXyBPAE7gTsBOsP6w/sD+0P7hDwEPER8xL0E/UU9RX2FvcX9xj4Gfgb+Bz4Hvgg+CH4I/gk9yb2J/Yo9Sn0KvMq8ivxLO8s7iztLOss6SzoLOcs5ivlKuMq4inhKOAm3yXeI94i3SDdH90d3RvdGt0Z3hfeFt8V4A/WKcMowgfCB7c1tzXFH9Qh1CPUJNUm1SnWK9Ys1y7YMNkw2jLbM9w03TXfNuA24jfkOOY45zjoOOo47DjuOO838TfyNvQ29TX3NPkz+TL7Mfwv/S7+Lf8s/ykAKAAmACQBIgEfAR4B'),
    '4': (482, '4gEBEQAqACrwBPAE4yG2KrwP5RDnKucqzDXMNec+5z7wNfA1ACoA'),
    '5': (468, '1AEBkQAeARwBGgEYARcAFQAUABL/EP4O/Q38DPsL+gr5CfcH9QfzBvIG8QXvBe0F7AXqEOoQ6xHsEe4S8BLyE/MU9BX1FvYX9hn3G/gc+B74H/gh+CL4JPgl9yf3KfYp9Sr0K/Qs8yzyLfEu7y7tL+wv6i/pL+cv5i7lLuMt4SzgLOAr3yreKd0o3CfcJdsk2yPaItoh2h7aHdob2xnbGNwW3BXdFN4T3wjfDLc0tzTCFcIT1RTUFtMY0hnSGtEc0R7RINEi0SPRJdEn0SnSKtIr0y3TLtQw1THWMtYz1zTYNdk22zfcON043zngOeI65DrmOuc66TrqOuw67znxOfI49Dj1N/c2+DX5M/sy/DD9L/4u/ywAKgAoACcBJQEjASEBIAEeAQ=='),
    '6': (497, '8QEClwAiAiECHwEdARwBGgEZABgAFgAU/xP+Ef0Q/Q/8DvoN+Qz4DPcL9gr1CfMI8AjuB+wH6QbnBuUG4gbgBtsG2AbWBtQH0gfQCM4IzAjLCckKyArGDMQMww7BD8ARvxK9E70UvBW7F7oZuhq5HLkeuB+4Ibcktya3Kbcsty+3Mbcztza4NsIzwS3BKsEowSbBJcEjwSDCH8IdwxzDGsQZxRfGFsgVyRTLE80TzxLQEtIR1BHWEdkR3BLbE9kU2BXWF9UY1BnUG9Mc0h7SIdEi0SXRJ9Ep0SvRLNIv0jDTMdMz1DTVNdY21zjYOdo62zvdPN884D3hPeM95D7mPug+6j7sPe498DzyPPM79Tv2Ovc5+Dn5OPo3+zb8NP4z/jL/MAAuACwAKwEpAScBJQIiAkQAIvgg+B/4Hfgb9xr2GfYY9Rb0FvMV8hTxFPAT7hPtE+sT6hPoE+cT5hPkFOMV4hXhFuAX3xjeGd0a3BzcHtsg2yLaJNol2ifbKNsp2yrcK9ws3S3dLt4v4DDhMeIx4zLlMuYy6DLqMuwy7TLuMfAx8DDyL/Mu9C31LPYr9yr3KPgn+CX4JPgi+A=='),
    '7': (438, 'tgEBCwAEzQS3N7c3wxoADgArwirBDsEOzQTN'),
    '8': (482, '4gEDlAAfARwBGgEYARYAEwARAA//Dv4M/Av8CvsJ+Qj4B/cG9gb0BfMF8ATvBO0E7ATqBegF5gbkB+II4QnfC94M3Q7bENsR2hHZENgP2A7XDNYL1QrTCdMI0QjQB88HzQfMB8sHyQfHB8YHxQfECMIIwQnACr4LvQy8DbwOuw+6EbkSuBS4FbcXtxi2GrYcth62ILYitiO2JbYntim3KrcsuC24L7kxujK7M7w1vTW+Nr83wDjCOMM4xDnGOcg5yTnLOcw5zjjPONA30TbTNdU01jPWMtcw2C/ZL9ow2zHbMtw03TXeNt834DjhOeM65DrlO+c76TvqPOs87TvvO/A78TvzOvQ59jn3OPg3+Tb7Nfsz/TL+Mf8v/y0ALAAqACgBJgEkASIBIAEfAUEAHvgc+Br4GPcX9xb2FfUU9RP0EvMR8RHwEO8Q7hDtEOwQ6hDoEOcR5RLkEuMT4hThFuAX4BjfGd8b3xzeHt4g3iLeJN4m3yffKOAq4CvhLOIt4y7kL+Uv5i/nMOgw6TDqMOsw7TDvL/Av8S7zLfMs9Cv1KvYp9yj3Jfgj+CL4Ifge+DoAH9Ud1RvVGtQZ1BfTFtIV0RTRE9ATzxPOEs0SyxLKEsgSxxPGE8UUxRTEFcIWwhfBGMEawBzAHcAewCC/IsAkwCbAJ8AowSnBKsIrwyvELMQtxi3HLckuyi3MLc0tzizQK9Eq0irSKdMo1CbUJdUj1SHVH9U='),
    '9': (497, '8QECmQAhtSK1JLYmtii2Kbcrtyy4LrkvujG7MrszvTS+Nb82wTfCOMQ5xTnHOso6yzvNO8870jzUPNY82DzdPN884jvkO+Y75zrpOus57jjwOPE28zb0NPYz+DL5Mfov+y78Lfwr/ir+KP8mACQAIgAhAB4AGwAZABYAEwAPAAwADPYS9xT3F/ca9x33H/cg9yP2JPYm9Sf0KPMq8ivxLPAt7y3uLu0v6y/pMOgw5jDkMOMx4DHeMdww3i/fL+At4SziK+Mp5CjlJ+Ul5iPmIecg5x7nHOcb5xnnF+cW5hTmEuUR5Q/kDeMM4gvgCd4I3QfcBtoG2QXWBdUF1ATSBNAEzgTMBMsFyQXIBsUGxAfCCMEJwAq+C70LvA27DrsPuRG5ErgUtxW3FrYYthq2G7YdtR61IbVAAB/AIcAjwCXAJ8EowSnCKsMrxCzFLccuyC7JL8svzS/PL9Ev0i7ULtUt1i3XLNgr2SraKdso3CfcJd0j3SLdIN4e3h3dGt0Z3RjcFtwV2xTaE9kS2BLXEdYR1RDTENEQzhDNEMsQyhHJEccSxhPEFMMVwhbCGMEZwBrAHMAdwB/A'),
    ':': (200, 'yAACBQAGAAbyFPIUAAYABQAG3QbPFM8U3Qbd'),
    '?': (416, 'oAECbwAT6hPYG9gd1x7XH9ch1iPWI9Uk1CXTJtIm0SfQJ88nzSjMJ8onySfIJ8cmxibFJcQlwyPCIsEhwSDAH8AdwBzAGsAYwBfAFcEUwhLDEcQQxRDGD8cPyA/JDssOzAPMA8oDyATGBMUFwwXCBsAHvwi+CL0KvAu6DbkOuRC4EbcTtxS2FbYXthm1G7UdtR+2ILYitiO2JbcnuCi4Krkruy28Lr4vvzDAMcIywzLFMsYzyDPJM8szzTPOMtAy0jLTMdQw1jDXL9gu2izbK9wq3SneKN4m3yTgIuAf4R/qE+oFABIAEvMg8yAAEgA='),
    'A': (571, 'OwICCQACABu3L7dKAD0ANuwV7A4AAgAFABnhI8InwjLhGeE='),
    'B': (505, '+QEDSQAJAAm3Ircltye3KrgsuC64L7kwuTG6M7s0vDW8Nr03vji/OcE5wjrEOsU7xzvIO8o7zjvPO9A60jrTOdQ51TjWONc22TXaNNsz2zTcNt033TjeOd874DvhPOI95D3lPeY+6D7pPuo+7T7vPvA98j3zPfU89jv3Ovk6+jn7N/w1/TT+M/8x/y8ALQArACgAJQAJAB8AFeAn4CjhKeEr4SzhLeIu4y/kMOQx5jHnMugy6jLsMu0y7jHwMfEw8y/0LvUt9Sz2LPYq9ir3KPcn9xX3FeAeABXBJMEmwSfBKMIpwirCK8MsxC3FLsYuyC/JL8svzS/OLs8u0C3SLdMs1CvVKtYp1ijWJ9cl1yTXFdcVwQ=='),
    'C': (594, 'UgIBxAAoASYBIwEiAR8AHgAcABoAGf8X/hX9FPwT+xH6D/gO9w32DPUL8wrxCe8I7QfsB+oG5wXlBeMF4gXfBd0F2QXXBdYF1AbRBs8HzgjLCMoJyQrHC8UMxA3CDsAQvxG+Er0TvBS7FroYuRq4HLcetyC2IbYjtiW2J7UptSy1LrYxtjO2NLc2tze4Obk8uj27PrtAvEK+Q79EwUXCRsNHxUjHSMhJykrMSs5Kz0vRP9E+0D7OPc09yzzKO8k7yDrHOcY3xTbENMM0wzLCMcIvwS3BK8ApwCfBJcEjwSHCH8IdwxzEG8UaxhjHF8kWyhXMFM0TzhPPEtES0hLUEdcR2RHbEdwR3hHhEuMS5RLmE+kU6xXsFu4X7xjwGfEa8hvzHfQf9SD2IvYk9yX3KPcq9y33Lvcw9zL2NPU19Tb0N/Q48zrxO/A87z3uPuw+6z/qP+hA5kzmS+lL60rtSfBJ8UjzR/RG9kX3RPhD+UL6Qfs//D79Pf46/zkANwA1ADQAMgEwAS4BKwEoAQ=='),
    'D': (586, 'SgICQgAJAAm3I7cltye3KbcruC64MLkyuTS6Nbs4vDm9O749vz7AP8FAwkHDQsRDxUTHRchGykfLSM1Iz0nQSdJK1UrWStlK20rdSt9K4UrjSeRJ5knnSOlI60fsRu5F70TxQ/NB9ED2P/c++D35PPo6+zj8Nf0z/jL/L/8sACoAKQAmACMACQAxABXCJMImwijCK8Mtwy7EMMQyxTPGNMc1yDfJOMo5zDrNO9A80T3TPdQ91j7YPto+3D7ePt8+4T3jPeU85zvpOuo66zjtN+427zXwNPEz8jLyMPMv9C31K/Uo9ib2JPYV9hXC'),
    'E': (445, 'vQEBDQAJAAm3Nbc1whXCFdYz1jPhFeEV9jX2NQAJAA=='),
    'F': (416, 'oAEBCwAJAAm3M7czwhXCFdcy1zLhFeEVAAkA'),
    'G': (616, 'aAIBvABK5kr0SfVI9kf4RvlF+kL7Qfw//j3/O/86ADkANgA1ADMBMgEvAS0BKwEpASYBJAEjASEAIAAdABwAGf8X/hX9FPsT+xH6EPgO9gz0C/MK8QnwCO4I7AfqBugG5gXlBeMF4QXgBd0F2gXYBdYF0wbRBtAHzgfMCMoJyQrHC8UMxA3CDsEPwBG+Er0UvBa7F7oYuRq4HLcetyG2IrYktie1KbUrtS22MLYytjS3Nbc4uDq5PLo9uz+9Qb5Cv0PARMFFwkbER8VIyEnKSsxKzkrQStE+0T7PPc49zDzLPMo7yDrHOcY4xTbENcMzwjLCL8EuwS3BK8ApwCfBJcEjwSHCIMIewx3EG8UaxhjHF8kWyhXMFM0TzxPQEtMS1BHWEdkR2xHdEd8R4hLjEuUS5hPnE+kU6hXsFu4X7xjwGPEZ8RvzHPQd9B/1IPYi9iX3Jvco9yv3Lfcv9zH3M/c09jb1OPU68zvzPPI98T7wPuYo5ijcUNxQ5krm'),
    'H': (594, 'UgIBDQAJAAm3FbcV1zrXOrdGt0YAOgA64RXhFQAJAA=='),
    'I': (238, '7gABBQAKAAq3FrcWAAoA'),
    'J': (475, '2wEBVwA36DfqN+w37TbvNvE18zX1NPYz9zL5Mfow+y79Lf4r/yoAKQAnACUAIwEiASABHwEdARsBGQEYARYBFQATABIAEP8O/w3+DP0K/An6CPkH9wb1BfME8QTwBO4D7APrA+kD5Q/lD+kP6w/sEO4Q7xHxEfES8hPzFPQV9Rb2F/YY9xr3HPce9x/3Ifci9iT2JfUm9Sf0KPMp8inxKvAq7ivsK+or6SvCDMIMtze3N+g='),
    'K': (520, 'CAIBDQAJAAm3FbcV2jK3QLcl2EcAOAAc3hXeFQAJAA=='),
    'L': (408, 'mAEBBwAJAAm3FbcV9jT2NAAJAA=='),
    'M': (698, 'ugIBDwAJAAm3Grcu5i/mQ7dTt1MASABIxTXxJ/EUxhQACQA='),
    'N': (638, 'fgIBDQAJAAm3Hbc/9kD2QLdMt0wAOAAWwhXCFQAJAA=='),
    'O': (646, 'hgICeAAqAScBJQEjASIAIAAdABv/Gf4X/hX8E/sS+hH5EPgP9w31DfQL8grwCe4I7QjrB+oG6AbnBuUF4wXhBd8F3QXZBdgF1gXTBtIG0AfOB80IywnKCscLxQ3DDsEQwBG/Er0UvBe7GLoZuRy4HbcftyC3IrYktie2KbUrtS21L7YxtjS2Nrc4tzm4O7k9ukC7QbxDvkW/R8BIwknDSsVLxkzITclNyk7MT85Q0VDTUNRR11HZUdtR3lHgUONQ5U/nT+lO603tTe5M8EvySvNI9Uf2RfhE+kL7QPw//T3+PP86ADgANgA0ADMBMQEvASwBKgFiACr3KPcn9yX3I/Yi9iD1HvQc8xvyGfAY7xftFuwV6hPoE+YS5RLjEuIR4BHfEd0R3BHaEdcR1hLUEtMT0RPQFM4VzBbLF8oYyRjIGccaxhzFHcQfwyDCI8IlwSbBKMEqwCzALsEwwTHBM8I0wjXCN8M4xDrFO8Y8xz3IPsk/ykHMQc5Cz0PSRNNE1UTXRdhF2kXcRd5E4EThRONE5EPmQ+dC6UHqQOw/7T7vPPA78jnzOPQ29TT2M/Yx9jD3L/ct9yv3Kvc='),
    'P': (482, '4gECNwAJAAm3Ibcjtya3KLcpuCu4LLguuTC6MbozuzS8Nb02vje/OMA5wTrCO8Q8xjzIPck9yz3MPc49zz3SPdQ91jzYPNk72zvcOt453zjgN+E24jTjM+Qy5THmL+Yt5yvnKegn6CXoIukh6RXpFQAJACMAFcEjwSXCJsIowinDK8QsxC3FLsYuxi/IL8gwyjHMMc0xzjHRMdIx1DDVMNcv2C7ZLdss2yvcKtwp3SjdJt4k3iPeFd4VwQ=='),
    'Q': (646, 'hgIClgA2FTQVMhQwFC8TLhMtEiwSKxEqESkQKA8oDicNJwwmCyYJJgclBSUEJQEjASIAIAAdABv/Gf4X/hX8E/sS+hH5EPgP9w31DfQL8grwCe4I7QjrB+oG6AbnBuUF4wXhBd8F3QXZBdgF1gXTBtIG0AfOB80IywnKCscLxQ3DDsEQwBG/Er0UvBe7GLoZuRy4HbcftyC3IrYktie2KbUrtS21L7YxtjS2Nrc4tzm4O7k9ukC7QbxDvkW/R8BIwknDSsVLxkzITclNyk7MT85Q0VDTUNRR11HZUdtR3lHgUONQ5U/nT+lO603tTe5M8EvySvNI9Uf2RfhE+kL7QPw//T3+PP86ADgANgA0ADIBMAEwBDEGMQcxCDIJMgkzCjQKNQs2CzcLQwtDFTkVNhViACr3KPcn9yX3I/Yi9iD1HvQc8xvyGfAY7xftFuwV6hPoE+YS5RLjEuIR4BHfEd0R3BHaEdcR1hLUEtMT0RPQFM4VzBbLF8oYyRjIGccaxhzFHcQfwyDCI8IlwSbBKMEqwCzALsEwwTHBM8I0wjXCN8M4xDrFO8Y8xz3IPsk/ykHMQc5Cz0PSRNNE1UTXRdhF2kXcRd5E4EThRONE5EPmQ+dC6UHqQOw/7T7vPPA78jnzOPQ29TT2M/Yx9jD3L/ct9yv3Kvc='),
    'R': (527, 'DwICMgAJAAm3I7cltye3KbcruC24LrgwuTK6M7o1uzW8N7w4vjm/OsA7wTzCPMM9xD3HPsg+yj7NPs4+0T7TPtU+1z3YPNs83DveOt454DjhN+E24jXjM+Qy5DDlRAA2ACTnFecVAAkAJAAVwSXBJsEnwijCKsIswyzELsUvxS/GMMgxyTHKMssyzTLPMtEy0jLUMdUx1jDXL9gu2S3aLdss2yrcKdwo3SfdJt0k3RXdFcE='),
    'S': (505, '+QEB5QAiASABHgEdARsBGQEYABYAFQATABL/EP8P/g39DPwL+wr6CfkI+Af2BvQF8gXxBe8E7QTsBOsQ6xDsEO4R7xHwEvES8hPzFPQV9Bb1GPYZ9xv3Hvcf+CH4Ivgk+CX3J/co9yn3K/Yt9S70L/Qw8zHxMvEy7zPuM+wz7DPrM+ky6DHmMeYw5S/kLuQt4yzjKuIo4iXhHeAb4BngGOAV3xTeE94R3Q/cDtsM2gzZCtcJ1gnUCNIH0AfPB80HywfJB8gIxgjFCcQJwgrBC8ALvwy+Db0PuxC6EbkTuBW4FrcYthq2HLYdtiC1IbUjtSW1JrYotiu3LbcuuDC5MbkzujS7Nbw2vTe/OMA5wjnCOsQ7xjvHO8k7yzzMMMwwyy/JL8gvxy7FLcUsxCvDKsIpwijBJsElwCPAIsAgwB7AHcAbwRnCGMIXwxbEFcUUxhTHE8kTyRPLE8wTzhPOFNAU0RXRFtIX0xjUGdQb1RzVHtYm1ifXKdcs1y7YL9gx2TPaNNo22zfcOd063zvgPOI94z3kPuY+5z/pP+o/6z/uP+8+8T7yPfM99Tz2O/c6+Tn6OPs3/DX9NP4z/zEAMAAuAC0AKwAoASYBIwEiAQ=='),
    'T': (445, 'vQEBCQAYABjCAsICtzm3OcIkwiQAGAA='),
    'U': (586, 'SgIBYQAmASQBIgEgAR4AGwAaABf/Fv8U/hP9EvwR+xD6D/gO+A32DPQL8grwCe4J6wjpCOcI5gjjCLcUtxTkFOYU6BXqFewW7hbvF/AY8RnyGvMc9Bz1HvUf9iH2Ivck9yb3J/cp9yr3LPcu9i/2MfUy9DPzNfI28TfvN+447TjsOeo56DrmOuQ6t0a3RuNG5kXnRelF7EXtRO9D8ULzQvRB9kD3QPg/+T76PPs7/Dr9Of43/zUAMwAyADAALgEtASoBKAEmAQ=='),
    'V': (534, 'FgIBCQAaAAK3Drci9ib2ObdFty4AGgA='),
    'W': (779, 'CwMBEAAVAAK3D7ce9iH2Lro7ukr2TPZat2a3VQBBADTLKQAVAA=='),
    'X': (527, 'DwIBDwABABvaA7cRtyLSJNI2t0K3KttFADcAI+Mh4w4AAQA='),
    'Y': (482, '4gEBDQAbABvkF+QBtw23H9sj2zS3P7cq5CfkJwAbAA=='),
    'Z': (482, '4gEBDQAFAAX0L8MuwQbBBrc8tzzEEvUT9jz2PAAFAA=='),
    'a': (430, 'rgECZQAXARUBEwESABAADgAMAAv/Cv4J/Qf8B/sG+gX5BfcE9QT0BPIE8ATvBO0E7ATrBekG5wfmCOUJ5ArjDOIN4g7hD+ER4BPgFt8X3xrfJ98n3ifdJ9wm2ibaJtkl1yTXI9Yi1SHVINQe1B3UG9QY1BTUDtQK1QrLDcoRyhTKGMoayh3KH8oiyiPLJssnzCnNK84szy3QLtEv0jDUMNUx1zHZMtsy3DLfMgApACn2KPcn+Sf6Jvwl/ST+I/4i/yAAHgAdABsBGgEYARcBLAAa+Rj5FvkV+BP4E/cS9xH2EfUQ9BDzD/EP8A/vD+4Q7RDsEesS6hLpE+gU6BXoFucX5xjnGucn5yftJ+4m8CbxJvIl8yX0JPUj9iL3Ifgf+B75HPkb+Rr5'),
    'b': (512, 'AAICUQAmASQBIgEhASABHgAdABsAGf8Y/hf9FfwU+hP5EvcR9REACAAItxS3FNQV0hXRFtAXzxjOGs0bzBzLHcseyiDKIskkySXJJ8koySrJLMkuyjDKMsw0zTbOOM850TrSO9Q81T3XPtg+2j/cP91A30DhQOJA5EDnQOlA60DtP+8+8T3zPPY79zv4Ofo4+zf8Nf40/jL/MAAuAC0ALAEpASgBJgFJACT4Ivgh+B/4Hvcd9xz2G/YZ9Rj0F/MW8RXwFe8U7RTrE+kT6BPkE+MU4RTgFN4V3RXcFtoX2BjYGdca1hvVHNUe1B/TIdMj0yXTJ9Mo0ynUKtQs1S3WL9cw2DHaMtsz3DPdNN804DThNOQ05TTnNOk06jTsM+0z7zLwMvEx8jDzLvQt9iz2Kvcp9yj4J/gm+CT4'),
    'c': (453, 'xQEBoAAfAR0BGwEZARgBFwAVABMAEv8R/g/9DfwM+wv6CvgJ9wj1B/IG8QbwBe0F6wTpBOcE5QTjBOIF4AXfBdwG2wfZB9cI1gnVCtML0gzRDNAOzw/OEM0RzBPLFMsVyhfKGckbyR3JH8khySPJJcknyinKK8stzC7NL80xzzLQM9E00jXTNtU31zfYONo42zjcON4t3i3cLNss2ivYKtcp1yjWJ9Um1CXUJNQj0yHTH9Md0xvUGtQZ1BjVFtYV1xTYE9kS2hLcEd0R3hHfEOEQ4xDlEOgQ6hHrEe0R7hLvE/ET8hTzFvUX9hf2Gfca9xv3HPge+CD4Ifgi+CT4Jvcm9yf2KfUp9Sv0K/Ms8izxLfAt7i3tOe057jjwOPE48zf1Nvc1+DP6Mvwx/DD9Lv4t/ywAKwAoACcBJgEkASIBIQEfAQ=='),
    'd': (512, 'AAICVQAdARwBGgEXABUAFAATABH/EP4O/Q37DPoL+Qr4CPYH9AfzBvIG8QXvBe4F7ATqBOkE5wTkBOIF4AXeBtsG2gbZB9cI1gnVCtML0gvRDc8Ozg/NEc0SzBPLFMsWyhfKGMkayRvJHckfySHJI8klyibKJ8ooyyrMLM0tzi7QL9Ex0jG3PLc8ADMAM/Uy9zL4Mfkv+y/8Lv0s/iv/KgAoACcAJQAjASEBHwEdAUkAIPge+Bz4G/ca9xn2F/UX9RX0FPIT8RLwEu8R7RHsEOoQ6RDoEOUQ4xDiEeAR3hLdEtwT2hTZFNgV1xbWF9YY1RrUHNQe0yDTIdMi0yTTJtQn1CnVKtUr1izXLdgu2S7aL9ww3TDeMd8x4THjMecx6THrMOww7i/vLvEu8i3zLPQr9Sr1KfYn9yb3JPgj+CH4IPg='),
    'e': (460, 'zAECgAAeARwBGgEYARYAFAATABH/EP4P/Q38DfsL+gr4CfcI9gj1B/MH8gbwBe8F7ATqBOkE5wTkBOIF4AXeBd0G2gbZB9gI1gjVCdQL0gzQDc8Ozg/NEc0TyxTLFsoXyhjJGskdyR7JIMkhySPJJcknyinKK8sszC3NLs0vzjHPMdAy0TPSNNM11TbWNtc32TjbONw53jnfOeE54znoEOgQ6hDrEO0R7xHwEvET8xT0FfUW9hj3Gfcb+B34H/gg+CH4I/gl+Cb3J/co9in2KvUr9CzzLPIt8S3wOPA48jfzN/Q29jb3Nfk0+TP7Mvww/S/+Lf8rACkAJwEmASQBIQEgAR4BIAAg0yLTI9Ml1CbUKNUp1irXK9gr2SzaLNst3S3eLuAQ4BDeEdwS2hLZE9gU1xXWFdYX1RjUGdQa0xzTHdMe0yDT'),
    'f': (282, 'GgEBKwAJAAnUAtQCywnLCcgKxgrECsIKwQvADL8MvQ28DrsQuhG5ErkUuBW4F7cYtxq3G7cdtyS3JMAcwBvAGcAYwRfBFsIWwxXEFcUVxxXLJcsl1BXUFQAJAA=='),
    'g': (505, '+QECiAAcFRgVFRQSFBAUDhQOChAKEgoUChcLGwsdCx8LIgskCiYKJwkoCSoIKwgsBi0GLgUuBC8DLwEwADAAMP4w/DD7MPYv+C75Lfos/Cr9Kv4o/if/JQAjACEAHwAdABsAGQAXABYAFP8T/xL+Ef4P/A77DfoM+Qv4CfYI9QfzB/IG8AbvBe0F7AXqBOgE5wTkBOEF3wXdBdwG2wbZB9YI1QnUCtIL0Q3PDs4PzhDNEcwUyxXKF8oayRvJHskgySHJJMklyifKKMsqzCzNLc4uzy/QMNIx0zLVMss7yzv6O/w7/zsAOwE6BDoGOQg4CTgKNws2DDUONA4zEDEQMBEuEi0SLBMqEygUJhQjFCAVHxUcFUgAIPYe9h32G/Ya9Rj1F/QW8xXzFPIU8RPvEu0R7BHqEOgQ5xDlEOQQ4xDhEd8R3hHdEtwT2hPZFNkV1xbWF9YY1RrUG9Mc0x3TH9Mg0yHTI9Mk0yXTJ9Qo1CrVK9Ys1y3YLdkv2y/cMN0w3jDgMOIw5jDoMOkw6y/tLu8u8C3xLPIq8yn0KPUm9SX2I/Yi9iD2'),
    'h': (475, '2wEBSQAIAAi3FLcU1BXSFdEWzxfOGM0ZzBrMG8scyx7KH8ogySLJJMkmySnJKsosyi3LL8swzDDMMc0zzzTQNdE10jbUN9U31zjZONs43TjfOOI4AC0ALeAs3izdLNsr2ivZKtgp1yjWJ9Um1SXUJNQi1CHUH9Qe1B3UHNQa1RnWGNcX2BbZFtoV2xXcFN4U4BThFAAIAA=='),
    'i': (238, '7gACBwALAAvUA9QDyxbLFgALACQADcMMwwvCCsIJwgnACL8Ivge9B7sIugi5CbgKtwu2DLYNtg+1ELYSthO2FLcUuBW5FrsWvBa9Fb4VwBTBE8ITwhLDEMMPww3D'),
    'j': (238, '7gACJwAAFAAKBAoGCggJCAkJCAoICwcLBgwFDAQMAgzUBNQEyxjLGAEXAhcFFwYXCBYJFgoWDBUNFA4UDxMPEhARERASDhIMEwoTCRQGFAUUABQmAA7CDcIMwgvBCsEKwAm+Cb0JvAm7CboJuQq3CrcMtgy1DrUPtRG1ErUTtRS2FbcWuBa5F7oXvBe9Fr4WvxXAFcEUwhPCEsIRwhDCDsI='),
    'k': (445, 'vQEBDQAIAAi3FLcU5SrLNssj4jsALgAa5xTnFAAIAA=='),
    'l': (223, '3wABBwAJAAnAAsACtxW3FQAJAA=='),
    'm': (720, '0AIBhwAIAAjLEcsR1xLWEtQT0xTRFdAVzxfNGMwZyxvLHcoeyiDJIckiySTJJsknySnKKsoryizLLcwvzC/NMM4xzzLQM9E00zTUNdY11DXTNtI30TjPOc46zTvMPMs+yz/KQclDyUXJR8lIyUrJS8lMyk7KT8tQy1HMUs1TzlTPVdBW0lfTV9ZY11jZWdtZ3VnfWeJZAE0ATeBN303dTdxN20zZTNhL10rXStZI1UfURtRE1ELUQdRA1D7UPdU81TvWOtc52DjZN9s33TfeN+A3ACsAK+Ar3irdKtsp2SnYKNcn1ibVJdUk1CPUIdQg1B/UHdQc1BvUGtUZ1hjWF9cW2BXaFdsU3BTeFN8U4BQACAA='),
    'n': (475, '2wEBTgAIAAjLEcsR2BLWE9QT0xTRFdAWzhfNGM0ZzBrLG8sdyh7KIMkhySPJJckmySjJKsoryi3KL8swzDHNMs4zzjPPNNA10TbTNtQ31TfXN9k42zjdON844jgALQAt4CzfLN0s3CvaK9kq2CnXKdYo1ifVJtUl1CPUItQg1B/UHdQb1BvVGdUZ1hjXF9gW2RXaFdwU3RTeFOAU4BQACAA='),
    'o': (505, '+QECZgAfAR0BGwEaARgAFwAVABP/Ef4Q/Q78DfsM+gr4CfcI9Qj0B/IG8QXuBe0F7AXqBOkE5wTjBOIF4QXfBd0G3AbaB9kI1wnWCdUL0wvSDdEN0A/PEM4RzRPMFMsWyxjKGcobyRzJHskgySPJJcknySnKKsosyi7LMMwyzTTPNc820TjSOdQ61jvXPNk92z7dPt8+4T7iP+M/5z/oPuk+6z7tPe898TzzO/Q69Tn3OPg3+jb7Nfwz/TH+MP8uACwAKgAoAScBJQEjASIBHwFLACD4Hvgd+Bv3GvcZ9hf1FvQU8xTyE/AS7hHtEesQ6BDnEOUQ5BDjEeAR3hLcE9sT2hTYFdgW1xfWGdUa1BvUHNQe0x/TINMi0yTTJdMm1CjUKdUq1SvWLdcu2C/ZMNsx3DHeMt8y4DPiM+Mz5TPmM+gz6TLqMuwy7THvMPAw8S/yLvMt9Cz1K/Yp9yf3Jvgk+CP4Ivgg+A=='),
    'p': (512, 'AAICVgAIFAjLEcsR2BLWE9QU0xXRFdEWzxfPGM4azRvMHcsfyiHJIskkySbJJ8kpySvJLckuyjDLMcszzDTNNc43zzjQOdE60jvUPNU91z7YP9o/3EDeQOBA4kDjQORA50DqQOtA7T/uP/A+8z30PPY7+Dr5Ofo4+zf8Nv00/zP/MgAwAC8ALgAsASoBKQEnASUBJAEiASABHwAdABwAGwAa/xj+F/0W/BX7FPkUFAgUSAAk+CL4Ifgf+B73Hfcc9hv2GfUY9BfzFvEV8BXvFO0U6xPpE+gT5BPjFOEU4BTeFd0W2hfZGNca1hvVHNUd1B7UINMi0yPTJdMn0yjTKdQq1CzVLdUu1i/XMdkx2jLbM9wz3jTfNOE04zTlNOY06DTqNOsz7TPuMu8x8TDyMPMu9C71LPYr9yn3KPgm+CX4JPg='),
    'q': (512, 'AAICUQAxFDH4L/ou/C38LP4r/ir/KQAoACYAJQAjASEBHwEeAR0BGgEZARcAFQAUABL/EP4P/g79DfsM+gv5CfcI9gf0BvEG8AXuBewF6wTqBOgE5gTkBOIF4AXdBtsG2QfYCNYJ1QrTCtIL0QzQDs8PzhHNE8wVyxfKGckbyR3JH8khySPJJconyinLKswszS3OLs4v0DDRMtMy1DPWM8s8yzwUMRRKACH4IPge+Bz3GvcZ9hj1F/UW9BXzFPIT8RPwEu8R7RHrEOkQ6BDmEOQQ4hDhEd8R3hLdEtwT2hTZFdgW1xfVGNUZ1BrUHNMe0x/TIdMi0yTTJdMm1CjUKdUr1ivWLNcu2C7ZL9ov2zDdMd4x3zHhMeMx5zHpMeow7DDtL+8v8C7xLfMs9Cr1KfYo9if3Jfcj+CL4Ifg='),
    'r': (304, 'MAEBLAAIAAjLEcsR2xLaEtgT1hPUFNMU0hXRFtAXzxjOGs0bzBzMHcsfyyHKI8okyifKJ9Qj1CHUH9Ue1RzVG9Ya1xnYGNgX2hbbFtwV3RTeFN8U4RTiFOQUAAgA'),
    's': (401, 'kQEBugAbARkBFgEUARIAEAAPAA3/C/4K/gn9CPwH+wb6BfgF9wT1BPMD8Q7xDvIP9BD1EfYS9xP3FPgV+Bf4Gfkb+Rz5Hvkf+CH4Ivck9yT2JfUm9CbzJ/Mn8SfwJu8m7iXtJOwk7CPrIesg6h7qHeoX6RbpFOkS6RDoD+gN5wzmC+YK5QnkCOMI4gfhBuAG3wbeBdwF2wXZBdcG1gbVBtQH0gjQCc8KzwvODM0NzA7LD8sQyhLKE8oVyRfJGskcyR3JH8kiyiPKJcsnyyjMKc0rzizPLdAu0S7SL9Qv1TDXMNgw2iXaJdkl2CTXJNYj1SLVItQg0x/THtMd0hvSGtIY0hbTFdMU1BPUEtUR1hDXENkQ2RDbENwR3RLeE94U3xbfF+AY4B7gH+Eh4SPhJeIn4ijjKuQs5S3mLucv6C/pMOsx7DHtMe4y7zLxMvIx9DH1Mfcw9zD5L/ku+y77Lfwr/Sr+Kf8oACcAJQAkACIAIQEeAR0BGwE='),
    't': (319, 'PwEBLgAV0xXuFfAV8RXyFvQX9Bf1GPYZ9hr3G/cd9yb3JgAeAB0AGgAYABYAFAAT/xH/EP4P/Q78DfsN+gz5C/gL9wv2CvQK8wrwCu0K0wHTAcsKywq7FbsVyybLJtMV0w=='),
    'u': (468, '1AEBTAAaARkBFwEWARQAEwASABAAD/8O/g39DPwL+wv6CvkJ9wn2CPUI8wjyB/AH7gftB+oHyxPLE+sT7RPvE/AU8hXzFfQW9Rf2GPYa9xr3HPcd9x73H/ci9yP3JPYm9Sf0KPMp8irwKu8q7SrsKusqyzbLNgAtAC30LPYs9yv5Kvoq+yn8KP4m/yUAJQAjACIAIAEfAR4BHAEaAQ=='),
    'v': (423, 'pwEBCQATAALLDssc9x73Kss2yyYAEwA='),
    'w': (646, 'hgIBEAA1ACvXIgARAALLDcsZ9xv3JMwyzDz3PvdJy1PLRgA1AA=='),
    'x': (423, 'pwEBDwACABPlA8sPyxveHd4oyzTLJOQ3ACsAHesb6w4AAgA='),
    'y': (416, 'oAEBKgAGFQYKDgoQChIKEwoVCRYIFwgXBxgGGQQZAxoCG/8T/wHLDcsb9h32Kcs1yyQFIwcjCCIJIQshDCANHw8eDx0QGxIaEhgTFhQUFBIUERQPFQ4VBhU='),
    'z': (364, 'bAEBDQAFAAX2INUf1ATUBMssyyzVEfYR9y33LQAFAA=='),
    '°': (289, 'IQECRAAR2BDYDtgN1wvXCtYJ1QjVB9QG0gXRBNAEzwPOA80CywLKAsgCxgLFA8MDwgTABL8Gvge8CLwJugq6DLkOuBC4EbgTtxS3FrgXuBm4G7kcuh67H7wgvSG+IsAiwSPDI8QkxiTIJMkkyiPLI80izyHRINIf0x7VHdUb1hrXGdcX2BXYFNgT2BHYLQAS0BHQENAP0A7PDc4MzQvMC8oLyAvIC8YLxQvEDMMNwg7BD8AQwBHAEr8TvxW/FcAWwBjBGcEZwhrDGsQbxRvHG8gbyhvLGswazRnOGM8XzxbQFdAV0BTQEtA='),
    'Ä': (571, 'OwIECQACABu3L7dKAD0ANuwV7A4AAgAFABnhI8InwjLhGeEpABmwGK8XrxauFa4VrRSsE6sTqhOpE6gUpxSlFaQWoxejGKIZohqiG6Icoh6jH6MgpCCkIaUhpiKnIqgiqSKqIqshrSCtIK4frx6vHa8csBuwGbAoAC+wLq8tryyvK64qrSmsKaopqSmoKacppyqlK6QroyyjLaIvojCiMaIzojSjNaQ2pDalN6Y3pzeoN6k3qjerN6w2rjWuNa80rzOvMrAxsC+w'),
    'Ö': (646, 'hgIEeAAqAScBJQEjASIAIAAdABv/Gf4X/hX8E/sS+hH5EPgP9w31DfQL8grwCe4I7QjrB+oG6AbnBuUF4wXhBd8F3QXZBdgF1gXTBtIG0AfOB80IywnKCscLxQ3DDsEQwBG/Er0UvBe7GLoZuRy4HbcftyC3IrYktie2KbUrtS21L7YxtjS2Nrc4tzm4O7k9ukC7QbxDvkW/R8BIwknDSsVLxkzITclNyk7MT85Q0VDTUNRR11HZUdtR3lHgUONQ5U/nT+lO603tTe5M8EvySvNI9Uf2RfhE+kL7QPw//T3+PP86ADgANgA0ADMBMQEvASwBKgFiACr3KPcn9yX3I/Yi9iD1HvQc8xvyGfAY7xftFuwV6hPoE+YS5RLjEuIR4BHfEd0R3BHaEdcR1hLUEtMT0RPQFM4VzBbLF8oYyRjIGccaxhzFHcQfwyDCI8IlwSbBKMEqwCzALsEwwTHBM8I0wjXCN8M4xDrFO8Y8xz3IPsk/ykHMQc5Cz0PSRNNE1UTXRdhF2kXcRd5E4EThRONE5EPmQ+dC6UHqQOw/7T7vPPA78jnzOPQ29TT2M/Yx9jD3L/ct9yv3KvcoAB+wHrAdrxyvG64arRmsGasZqxmqGagZpxqlGqQbox2jHqIgoiGiIqIjoySjJaQmpCalJ6YnpyeoJ6knqyesJq0mrSWuJa8kryOvIrAgsB+wKQA0sDOwMq8xrzCuMK0vrC+rLqouqS6oL6cvpi+lMKQxozKjM6I0ojaiN6I5ozmjOqM7pDylPKY9pz2oPak9qj2rPKw8rTuuOq85rzivN7A2sDSw'),
    'Ü': (586, 'SgIDYQAmASQBIgEgAR4AGwAaABf/Fv8U/hP9EvwR+xD6D/gO+A32DPQL8grwCe4J6wjpCOcI5gjjCLcUtxTkFOYU6BXqFewW7hbvF/AY8RnyGvMc9Bz1HvUf9iH2Ivck9yb3J/cp9yr3LPcu9i/2MfUy9DPzNfI28TfvN+447TjsOeo56DrmOuQ6t0a3RuNG5kXnRelF7EXtRO9D8ULzQvRB9kD3QPg/+T76PPs7/Dr9Of43/zUAMwAyADAALgEtASoBKAEmAScAG7AarxmvF64XrhatFawVqxWqFagVpxWmFqUWpBejGaMaohyiHaIfoiCjIaMhpCKkIqUjpiOoI6kjqiOsIq0irSGuIa8grx+vHrAcsBuwKAAwsC+wLq8ury2uLK4srSusK6sqqSqoK6crpiulLKQtoy6jMKIyojOiNKI1ozekN6Q4pTimOac5qDmpOao5qzisOKw3rTauNq81rzSwMrAwsA=='),
    'ß': (475, '2wEBsgAiASEBHwEdABoAGvcd9x/4Ivgj+Cb4J/gp9yn3KvYs9iz1LfQu8y/yMPAw7zDtMOsw6TDoL+cv5i7lLeMs4izhK+Eq4CjfJt4l3iTeIt4h3h3eHdUg1SHVI9Qk1CXTJtMn0ijRKNApzinOKcwpyynKKcgpxijGKMQnwybCJcEkwSLAIcAfwB3AHMAbwBrBGcEYwhjDF8MWxRbGFcgVyRXLFM0UAAkACdUD1QPMCcwJyQnHCsYKxAvCDMEMwA2+Dr0PvBC7ErkTuRW4F7cYtxm2G7YetiC2IrYktiW2J7cpuCu5LLktui66L7sxvTK+Mr8zwDTCNMQ0xTXHNcg1yTXKNcw1zjTPNNAz0jPSMtMx1TDWL9ct2CzZLdkv2jDaMtsz2zXdNt433zjhOeI64zrkO+Y76DzqPOs87TzwO/E78zv0OvY59zn4OPo3+zX8NP0z/jL+MP8vAC0AKgApACcBJQEiAQ=='),
    'ä': (430, 'rgEEZQAXARUBEwESABAADgAMAAv/Cv4J/Qf8B/sG+gX5BfcE9QT0BPIE8ATvBO0E7ATrBekG5wfmCOUJ5ArjDOIN4g7hD+ER4BPgFt8X3xrfJ98n3ifdJ9wm2ibaJtkl1yTXI9Yi1SHVINQe1B3UG9QY1BTUDtQK1QrLDcoRyhTKGMoayh3KH8oiyiPLJssnzCnNK84szy3QLtEv0jDUMNUx1zHZMtsy3DLfMgApACn2KPcn+Sf6Jvwl/ST+I/4i/yAAHgAdABsBGgEYARcBLAAa+Rj5FvkV+BP4E/cS9xH2EfUQ9BDzD/EP8A/vD+4Q7RDsEesS6hLpE+gU6BXoFucX5xjnGucn5yftJ+4m8CbxJvIl8yX0JPUj9iL3Ifgf+B75HPkb+Rr5JAARwA/ADsANvwy/DL4LvAu7C7oLuAu3DLYMtQ20DrQPsxCzErMTsxSzFbQWtBe1F7YYtxi4GLkYuxi8GL0Xvha/FcAUwBPAEcApACXAJMAjwCLAIr8hvyC+IL4fvB+7H7sfuR+4ILcgtiG1IbQjtCSzJbMmsyizKLMqtCu0K7Ustiy3LbgtuS26LbstvCy9LL4rvyq/KcAowCfAJcA='),
    'ö': (505, '+QEEZgAfAR0BGwEaARgAFwAVABP/Ef4Q/Q78DfsM+gr4CfcI9Qj0B/IG8QXuBe0F7AXqBOkE5wTjBOIF4QXfBd0G3AbaB9kI1wnWCdUL0wvSDdEN0A/PEM4RzRPMFMsWyxjKGcobyRzJHskgySPJJcknySnKKsosyi7LMMwyzTTPNc820TjSOdQ61jvXPNk92z7dPt8+4T7iP+M/5z/oPuk+6z7tPe898TzzO/Q69Tn3OPg3+jb7Nfwz/TH+MP8uACwAKgAoAScBJQEjASIBHwFLACD4Hvgd+Bv3GvcZ9hf1FvQU8xTyE/AS7hHtEesQ6BDnEOUQ5BDjEeAR3hLcE9sT2hTYFdgW1xfWGdUa1BvUHNQe0x/TINMi0yTTJdMm1CjUKdUq1SvWLdcu2C/ZMNsx3DHeMt8y4DPiM+Mz5TPmM+gz6TLqMuwy7THvMPAw8S/yLvMt9Cz1K/Yp9yf3Jvgk+CP4Ivgg+CgAF8AVwBTAE78SvxK+Eb0RvBC7ELoQuBC3EbcRthK1E7QUtBWzFrMXsxmzGrMbtBy0HLUdth63HrgeuR67HrwdvR29Hb4cvxvAGsAZwBjAF8AnACrAKcAowCe/J78mviW9JbwluyW6Jbkltya2J7UntCi0KbMqsyyzLbMvsy+0MLQxtTK2MrcyuDO6MrsyvDK9Mb4wvzDAL8AuwC3ALMAqwA=='),
    'ü': (468, '1AEDTAAaARkBFwEWARQAEwASABAAD/8O/g39DPwL+wv6CvkJ9wn2CPUI8wjyB/AH7gftB+oHyxPLE+sT7RPvE/AU8hXzFfQW9Rf2GPYa9xr3HPcd9x73H/ci9yP3JPYm9Sf0KPMp8irwKu8q7SrsKusqyzbLNgAtAC30LPYs9yv5Kvoq+yn8KP4m/yUAJQAjACIAIAEfAR4BHAEaAScAFMASwBHAEL8Pvw++Dr0OvA27DboNuQ63DrYOtg+1ELQQtBGzE7MVsxazF7MYtBm0GbUathu3G7gbuhu7G7wavRq+Gb4ZvxjAF8AVwBTAKAAnwCfAJsAlwCS/I74ivCK7IrsiuSK4IrcjtiO1JLQltCazJ7MpsyqzLLMstC20LrUuti+2L7gwuTC6MLsvvC+9L74uvi2/LMArwCrAKcAnwA=='),
}
rack_caption_cache={}
def raster_glyph(table,c,size):
    # PicoVector multi-glyph compound paths occasionally corrupt the first
    # glyph on the LCD. Decode the bundled licensed outlines into bounded,
    # immutable pixel runs; PicoGraphics rectangle owns all glyph drawing.
    key=(0 if table is RACK_GLYPHS else 1 if table is ORBIT_GLYPHS else 2,c,size)
    cached=rack_caption_cache.get(key)
    if cached is not None:return cached
    import binascii,struct
    raw=binascii.a2b_base64(table[c][1]);offset=3
    paths=[]
    for _ in range(raw[2]):
        n=struct.unpack_from('<H',raw,offset)[0];offset+=2
        pts=[]
        for _ in range(n):
            if table is SORA_KEY_GLYPHS:
                x,y=struct.unpack_from('bb',raw,offset);offset+=2
                pts.append((x*size/128,y*size/128))
            else:
                x,y=struct.unpack_from('<hh',raw,offset);offset+=4
                pts.append((x*size/1000,-y*size/1000))
        if pts:paths.append(pts)
    runs=[];bounds=None
    if paths:
        lo=math.floor(min(y for pts in paths for x,y in pts))
        hi=math.ceil(max(y for pts in paths for x,y in pts))
        # Sample each pixel centre with even-odd contour fill (holes included).
        # Merge identical spans on adjacent rows; keep allocation bounded.
        active={}
        for y in range(lo,hi):
            sample=y+.5;cross=[]
            for pts in paths:
                ax,ay=pts[-1]
                for bx,by in pts:
                    if (ay<=sample<by) or (by<=sample<ay):
                        cross.append(ax+(sample-ay)*(bx-ax)/(by-ay))
                    ax,ay=bx,by
            cross.sort();row={}
            for i in range(0,len(cross)-1,2):
                l=math.ceil(cross[i]-.5);r=math.ceil(cross[i+1]-.5)
                if r<=l:continue
                k=(l,r-l);row[k]=active.pop(k,y)
                if bounds is None:bounds=(l,y,r,y+1)
                else:bounds=(min(bounds[0],l),min(bounds[1],y),max(bounds[2],r),max(bounds[3],y+1))
            for (l,w),top in active.items():runs.append((l,top,w,y-top))
            active=row
        for (l,w),top in active.items():runs.append((l,top,w,hi-top))
    # Sizes are bounded by the UI (<100 px); all glyph offsets fit a byte.
    packed=bytearray()
    for x,y,w,h in runs:packed.extend((x+128,y+128,w,h))
    result=(bytes(packed),bounds)
    if len(rack_caption_cache)>=96:rack_caption_cache.pop(next(iter(rack_caption_cache)))
    rack_caption_cache[key]=result
    return result

def raster_plan(table,value,size,gap):
    cursor=0;glyphs=[];bounds=None
    for c in value:
        runs,ink=raster_glyph(table,c,size);left=round(cursor)
        if ink:
            a,b,r,t=ink
            if bounds is None:bounds=(left+a,b,left+r,t)
            else:bounds=(min(bounds[0],left+a),min(bounds[1],b),max(bounds[2],left+r),max(bounds[3],t))
            glyphs.append((left,runs))
        cursor+=(table[c][0]+gap)*size/1000
    return glyphs,bounds

def raster_draw(plan,x,y,pen,align):
    glyphs,bounds=plan
    if not bounds:return True
    l,t,r,b=bounds
    ox=round(x-(l if align=='left' else r if align=='right' else (l+r)/2))
    oy=round(y-(t+b)/2)
    d.set_pen(pen)
    for left,runs in glyphs:
        for i in range(0,len(runs),4):d.rectangle(ox+left+runs[i]-128,oy+runs[i+1]-128,runs[i+2],runs[i+3])
    return True

def raster_run(table,value,x,y,size,pen,align,gap):
    return raster_draw(raster_plan(table,value,size,gap),x,y,pen,align)

def raster_fitted(table,value,x,y,size,pen,width,height,align='center',gap=0):
    # Fit the exact painted pixel bounds, not advance widths or font metrics.
    size=max(8,int(size))
    plan=raster_plan(table,value,size,gap)
    while plan[1] and size>8:
        l,t,r,b=plan[1]
        if r-l<=width and b-t<=height:break
        size=max(8,min(size-1,int(size*min(width/max(1,r-l),height/max(1,b-t)))))
        plan=raster_plan(table,value,size,gap)
    if plan[1] and (plan[1][2]-plan[1][0]>width or plan[1][3]-plan[1][1]>height):
        suffix='...' if '.' in table else ''
        while value and raster_plan(table,value+suffix,size,gap)[1] and raster_plan(table,value+suffix,size,gap)[1][2]-raster_plan(table,value+suffix,size,gap)[1][0]>width:
            value=value[:-1]
        plan=raster_plan(table,value+suffix,size,gap)
    return raster_draw(plan,x,y,pen,align)

def rack_caption(value,x,y,size,pen,width,align):
    if any(c not in RACK_GLYPHS for c in value):return False
    advance=RACK_GLYPHS['0'][0]*size/1000
    count=max(1,int((width-4)/max(1,advance)))
    if len(value)>count:value=value[:max(0,count-3)]+'...'[:count]
    return raster_run(RACK_GLYPHS,value,x,y,size,pen,align,0)

def rack_print(value,x,y,size,pen,width,align):
    # The existing licensed condensed font is the faceplate lettering,
    # including the wordmark. Convert unsupported decorative punctuation.
    value=orbit_upper(value).replace('–','-').replace('—','-').replace('’',"'").replace('²','2')
    if not value or any(c not in ORBIT_GLYPHS for c in value):return False
    return condensed_print(value,x,y,size,pen,width,align,True)

def orbit_caption(value,x,y,size,pen,width,align='left'):
    if slate_theme:text(value,x,y,size,pen,align,width,True);return
    value=orbit_upper(value)
    if not value:return
    if any(c not in ORBIT_GLYPHS for c in value):
        text(value,x,y,size,pen,align,width,True);return
    if orbit_content:x,y=orbit_xy(x,y);size=content_size(size);width=content_size(width)
    condensed_print(value,x,y,size,pen,width,align)

def condensed_print(value,x,y,size,pen,width,align,rack=False):
    gap=30 if rack else 32
    def advance(s):return sum(ORBIT_GLYPHS[c][0]+gap for c in s)
    length=advance(value)
    size=max(10 if rack else 13,min(size,int((width-4)*1000/max(1,length))))
    if advance(value)*size/1000>width-4:
        prefix=value
        while prefix and advance(prefix+'…')*size/1000>width-4:prefix=prefix[:-1].rstrip()
        value=prefix+'…'
    return raster_run(ORBIT_GLYPHS,value,x,y,size,pen,align,gap)

def rack_metrics(readings,rect):
    x,y,w,h=rect;ww=(w-18)//2
    if velvet_theme:
        # A single inset display, directly in the fascia. Both labels and
        # readings belong to the same glass; no surrounding climate card.
        rack_plate(x,y,w,h,True)
        box(x+w//2,y+12,1,max(1,h-24),rack_pens[12])
        for i,(label,v,unit) in enumerate(((tr('Temperatur','Temperature'),readings.get('temperature'),'°C'),(tr('Luftfeuchte','Humidity'),readings.get('humidity'),'%'))):
            cx=x+(w*(2*i+1))//4
            text(label.upper(),cx,y+round(h*.24),14,MUTED,'center',ww-8,True)
            value=(('%.1f'%v).replace('.',',' if not EN else '.') if i==0 else '%d'%round(v))+' '+unit if isinstance(v,(int,float)) else '--'
            text(value,cx,y+round(h*.67),30 if h>=78 else 27,rack_pens[6],'center',ww-14,True)
        return
    rack_module(x,y,w,h)
    for i,(label,v,unit) in enumerate(((tr('Temperatur','Temperature'),readings.get('temperature'),'°C'),(tr('Luftfeuchte','Humidity'),readings.get('humidity'),'%'))):
        left=x+6+i*(ww+6)
        text(label,left+ww//2,y+11,16,rack_pens[16],'center',ww-10)
        value=(('%.1f'%v).replace('.',',' if not EN else '.') if i==0 else '%d'%round(v))+' '+unit if isinstance(v,(int,float)) else '--'
        rack_plate(left,y+23,ww,h-29,True)
        text(value,left+ww//2,y+23+(h-29)//2,29 if h>=72 else 24,rack_pens[6],'center',ww-12)

def rack_wrapped(value,x,y,size,pen,width,lines):
    # Fixed line height; break at word boundaries, last line ellipsizes.
    value=str(value or '').strip()
    if not value:return
    cap=max(1,int((content_size(width)-6)/(content_size(size)*.60)))
    for i in range(lines):
        if len(value)<=cap or i==lines-1:
            text(value,x,y+i*(size+4),size,pen,'left',width);break
        cut=value.rfind(' ',0,cap+1)
        if cut<=0:cut=cap
        text(value[:cut],x,y+i*(size+4),size,pen,'left',width)
        value=value[cut:].strip()

def velvet_room_layout(count):
    ds=room_devices();start=room_page_start(count);visible=ds[start:start+4]
    n=len(visible)
    if not n:return []
    first=[rack_power_kind(kind) and (i==0 or not rack_power_kind(visible[i-1][0])) for i,(kind,dev) in enumerate(visible)]
    gaps=[0 if i and rack_power_kind(kind) and rack_power_kind(visible[i-1][0]) else 8 if i else 0 for i,(kind,dev) in enumerate(visible)]
    end=434 if (state[1] or {}).get('diagnostics') or count>4 else 472
    budget=end-152-sum(gaps)
    desired=[114 if kind=='climate' else 78 if first[i] else 65 for i,(kind,dev) in enumerate(visible)]
    heights=[98 if kind=='climate' else 66 if first[i] else 52 for i,(kind,dev) in enumerate(visible)]
    while sum(heights)>budget:
        j=max(range(n),key=lambda j:heights[j])
        if heights[j]<=48:break
        heights[j]-=1
    while sum(heights)<budget and any(h<t for h,t in zip(heights,desired)):
        for i in range(n):
            if heights[i]<desired[i] and sum(heights)<budget:heights[i]+=1
    y=152;rects=[]
    for gap,h in zip(gaps,heights):
        y+=gap;rects.append((16,y,448,h));y+=h
    return rects

def velvet_room_list(previous,key):
    room_card_targets.clear();damage=[]
    data=state[1] or {};ds=room_devices();count=len(ds);start=room_page_start(count)
    if previous is None or previous[1]!=key[1]:
        rack_metrics(data.get('room_status') or {},(16,80,448,64))
        damage.append((16,80,448,64))
    visible=ds[start:start+4];rects=velvet_room_layout(count)
    if not visible and previous is None:text(tr('Keine Geräte','No devices'),240,250,22,MUTED,'center',410,True)
    # Redraw whole semantic groups, not isolated rows with broken outer
    # corners. Data-only refreshes stay local to the changed group.
    i=0
    while i<len(visible):
        j=i+1
        power=rack_power_kind(visible[i][0])
        if power:
            while j<len(visible) and rack_power_kind(visible[j][0]):j+=1
        x,y,w,h=rects[i];bottom=rects[j-1][1]+rects[j-1][3]
        redraw=previous is None or any(previous[2][k]!=key[2][k] for k in range(i,j))
        if redraw:
            group=(x,y,w,bottom-y);box(*group,BG);rack_module(*group)
            if power:
                kinds={kind for kind,dev in visible[i:j]}
                title=tr('LICHT & STECKDOSEN','LIGHTS & SWITCHES') if len(kinds)>1 else tr('LICHT','LIGHTS') if 'light' in kinds else tr('SCHALTER','SWITCHES')
                text(title,x+13,y+11,13,MUTED,width=w-26,control=True)
            for k in range(i,j):
                kind,dev=visible[k];a,b,c,e=rects[k]
                if k>i:rack_rule(a+11,b,c-22)
                enabled=bool(dev.get('available')) and (not room_is_toggle(dev) or dev.get('state') in ('on','off'))
                name=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
                control=rack_climate_controls(kind,dev,rects[k])
                if control:
                    room_device_icon(kind,a+24,b+16,MUTED,20)
                    text(name,a+42,b+15,19,MUTED,width=c-55,control=True)
                    left,right=control
                    for n,(xx,yy,ww,hh) in enumerate(control):
                        rack_key(xx,yy,ww,hh)
                        box(xx+ww//2-7,yy+hh//2-1,14,3,FG)
                        if n:box(xx+ww//2-1,yy+hh//2-7,3,14,FG)
                    rack_plate(a+62,b+30,c-124,40,True)
                    text(device_status(kind,dev),a+c//2,b+50,30,rack_pens[6],'center',c-140,True)
                    console_meter(a+16,b+e-14,c-32,9,(room_value(dev)-dev['min'])/(dev['max']-dev['min']),rack_pens[6],True)
                else:
                    top=b+(18 if power and k==i else 0)
                    cy=(top+b+e)//2
                    room_device_icon(kind,a+25,cy,MUTED,23)
                    toggle=enabled and room_has_switch(kind,dev) and dev.get('state') in ('on','off')
                    if toggle:
                        on=dev.get('state')=='on'
                        xx,yy,ww,hh=rack_room_switch_rect(rects[k],power and k==i)
                        rack_key(xx,yy,ww,hh,on,True)
                        key_label((xx,yy,ww,hh),tr('Ein','On') if on else tr('Aus','Off'),20,True)
                        detail=on and not room_is_toggle(dev)
                        text(name,a+46,cy-10 if detail else cy,19,FG,width=c-165,control=True)
                        if detail:text(device_status(kind,dev),a+46,cy+11,16,MUTED,width=c-165,control=True)
                    else:
                        # Status is engraved text, never an apparent button.
                        info=device_status(kind,dev)
                        text(name,a+46,cy-8,19,FG if enabled else MUTED,width=c-61,control=True)
                        text(info,a+46,cy+11,16,MUTED,width=c-64,control=True)
                        if enabled:outline(((a+c-20,cy-5),(a+c-14,cy),(a+c-20,cy+5)),MUTED,2)
            damage.append(group)
        for k in range(i,j):
            kind,dev=visible[k]
            if dev.get('available') and (not room_is_toggle(dev) or dev.get('state') in ('on','off')):
                rect=rects[k];hit_regions.append(rect);button_surfaces[rect]=rack_pens[3];room_card_targets[rect]=room_card_binding(dev)
        i=j
    hints=data.get('diagnostics') or []
    if hints:
        rect=(16,440,448,28)
        hit_regions.append(rect);button_surfaces[rect]=BG
        if previous is None:
            text(tr('Hinweise','Notices')+' · '+str(len(hints)),28,454,16,MUTED,width=296,control=True)
            outline(((446,449),(452,454),(446,459)),MUTED,2)
    if count>4 and previous is None:
        text('%d / %d'%(start//4+1,(count+3)//4),416 if hints else 452,454,14,MUTED,'right',68,True)
    return damage

def rack_room_face(rect,above=False,below=False):
    x,y,w,h=rect
    if velvet_theme:
        # A continuous matte bank; thin horizontal seams retain the grouping.
        box(x,y,w,h,BG)
        if not above:box(x,y,w,1,rack_pens[12])
        if not below:box(x,y+h-1,w,1,rack_pens[12])
        return
    box(x,y,w,h,rack_pens[3])
    box(x,y,1,h,rack_pens[12]);box(x+w-1,y,1,h,rack_pens[12])
    if not above:box(x,y,w,1,rack_pens[12])
    if not below:box(x,y+h-1,w,1,rack_pens[12])

def rack_room_list(previous,key):
    room_card_targets.clear();damage=[]
    data=state[1] or {};ds=room_devices();count=len(ds);start=room_page_start(count)
    if previous is None or previous[1]!=key[1]:
        rack_metrics(data.get('room_status') or {},(16,80,448,60))
        damage.append((16,80,448,60))
    visible=ds[start:start+4]
    if not visible and previous is None:
        rack_plate(28,220,424,68,True)
        text(tr('Keine Geräte','No devices'),240,254,24,rack_pens[8],'center',400)
    for i,(kind,dev) in enumerate(visible):
        rect=OrbitPresentation.room_rect(i,count);x,y,w,h=rect
        power=rack_power_kind(kind)
        above=power and i>0 and rack_power_kind(visible[i-1][0])
        below=power and i+1<len(visible) and rack_power_kind(visible[i+1][0])
        if below and previous is None:
            rack_room_face((x,y+h,w,6),True,True)
            rack_rule(x+10,y+h+2,w-20)
        enabled=bool(dev.get('available')) and (not room_is_toggle(dev) or dev.get('state') in ('on','off'))
        if previous is None or previous[2][i]!=key[2][i]:
            rack_room_face(rect,above,below)
            label=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
            value=device_status(kind,dev);control=rack_climate_controls(kind,dev,rect)
            if control:
                text(label,x+12,y+13,21,rack_pens[16],width=w-24)
                left,right=control
                for j,(a,b,c,e) in enumerate(control):
                    rack_key(a,b,c,e)
                    box(a+c//2-8,b+e//2-2,16,4,FG)
                    if j:box(a+c//2-2,b+e//2-8,4,16,FG)
                rack_plate(x+67,y+29,w-134,40,True)
                text(value,x+w//2,y+49,32,rack_pens[6],'center',w-154)
                console_meter(x+14,y+h-12,w-28,6,(room_value(dev)-dev['min'])/(dev['max']-dev['min']),rack_pens[6])
            else:
                room_device_icon(kind,x+25,y+h//2,rack_pens[16] if enabled else MUTED,24)
                a,b,c,e=rack_room_switch_rect(rect)
                toggle=enabled and room_has_switch(kind,dev) and dev.get('state') in ('on','off')
                if toggle:
                    on=dev.get('state')=='on'
                    rack_key(a,b,c,e,on,True)
                    key_label((a,b,c,e),tr('Ein','On') if on else tr('Aus','Off'),23,True)
                    show=on and not room_is_toggle(dev)
                    text(label,x+48,y+19 if show else y+h//2,22,rack_pens[16],width=w-184)
                    if show:
                        text(value,x+48,y+h-16,16,FG,width=w-184)
                else:
                    # An unavailable device has a passive display, never a fake actuator.
                    rack_plate(a-26,b,c+26,e,True)
                    text(value if enabled else tr('Nicht bereit','Unavailable'),a+(c-26)//2,b+e//2,14,rack_pens[6] if enabled else rack_pens[8],'center',c+14)
                    text(label,x+48,y+h//2,21,rack_pens[16] if enabled else MUTED,width=w-204)
            damage.append(rect)
        if enabled:
            hit_regions.append(rect);button_surfaces[rect]=rack_pens[3];room_card_targets[rect]=room_card_binding(dev)
    hints=data.get('diagnostics') or []
    if hints:
        rect=(16,440,448,28)
        hit_regions.append(rect);button_surfaces[rect]=rack_pens[3]
        if previous is None:
            rack_key(*rect);text(tr('Hinweise','Notices')+' · '+str(len(hints)),28,454,16,FG,width=338)
            outline(((438,448),(444,454),(438,460)),FG,2)
    if count>4 and previous is None:
        text('%d / %d'%(start//4+1,(count+3)//4),425,454 if not hints else 454,14,FG,'right',68)
    return damage

# Physical outlines of CURNT extracted from the bundled licensed Sora.af.
# Independent of native text bounds/baseline quantisation; no background bitmap.
VELVET_WORDMARK_OUTLINES=((((29, 76), (26, 75), (21, 75), (20, 74), (16, 72), (14, 70), (12, 69), (7, 64), (3, 56), (2, 55), (2, 53), (1, 50), (0, 48), (0, 31), (1, 28), (1, 26), (2, 25), (3, 22), (3, 21), (4, 20), (6, 16), (7, 15), (9, 11), (11, 10), (15, 6), (23, 2), (25, 2), (27, 1), (32, 1), (34, 0), (39, 0), (41, 1), (46, 1), (47, 2), (49, 2), (50, 3), (52, 4), (55, 5), (56, 6), (57, 6), (59, 7), (62, 10), (63, 12), (65, 14), (67, 18), (67, 19), (69, 23), (69, 26), (70, 28), (58, 28), (57, 27), (57, 25), (56, 24), (56, 22), (54, 20), (54, 19), (52, 17), (50, 16), (49, 15), (45, 13), (44, 13), (42, 12), (40, 12), (38, 11), (36, 11), (34, 12), (30, 12), (28, 13), (26, 13), (24, 14), (21, 17), (19, 18), (18, 20), (17, 21), (16, 23), (14, 25), (14, 26), (13, 28), (13, 31), (12, 34), (12, 44), (13, 46), (13, 49), (14, 52), (15, 54), (16, 55), (17, 57), (22, 62), (26, 64), (27, 65), (29, 65), (31, 66), (43, 66), (47, 64), (48, 64), (49, 63), (50, 63), (56, 57), (57, 55), (57, 54), (58, 53), (58, 51), (59, 49), (71, 49), (70, 52), (70, 54), (69, 56), (68, 59), (68, 60), (67, 62), (66, 63), (65, 65), (60, 70), (58, 71), (56, 73), (53, 74), (52, 75), (47, 75), (45, 76)),), (((107, 76), (105, 75), (101, 75), (98, 74), (97, 74), (95, 73), (91, 69), (90, 67), (89, 67), (84, 57), (84, 54), (83, 52), (83, 2), (95, 2), (95, 51), (96, 53), (96, 55), (97, 57), (97, 58), (101, 62), (103, 63), (103, 64), (105, 64), (106, 65), (108, 65), (109, 66), (119, 66), (121, 65), (122, 65), (124, 64), (126, 62), (128, 61), (129, 60), (130, 58), (130, 57), (131, 56), (131, 55), (132, 53), (132, 51), (133, 49), (133, 2), (145, 2), (145, 49), (144, 50), (144, 56), (141, 62), (141, 63), (140, 65), (139, 66), (139, 67), (137, 69), (135, 70), (132, 73), (128, 75), (123, 75), (121, 76)),), (((163, 75), (163, 2), (195, 2), (197, 3), (200, 3), (204, 5), (205, 5), (207, 6), (207, 7), (209, 7), (210, 9), (214, 13), (214, 14), (215, 15), (215, 18), (216, 19), (216, 34), (215, 35), (214, 38), (214, 39), (213, 41), (212, 41), (211, 43), (210, 44), (209, 44), (207, 46), (205, 47), (204, 47), (202, 48), (222, 75), (208, 75), (190, 50), (175, 50), (175, 75)), ((175, 12), (192, 12), (193, 13), (196, 13), (198, 14), (198, 15), (200, 16), (201, 16), (201, 17), (202, 19), (203, 20), (203, 21), (204, 22), (204, 31), (203, 32), (203, 33), (199, 37), (199, 38), (198, 38), (196, 39), (195, 39), (194, 40), (175, 40))), (((234, 75), (234, 2), (254, 2), (288, 65), (289, 65), (289, 2), (301, 2), (301, 75), (281, 75), (247, 13), (246, 13), (246, 75)),), (((335, 75), (335, 13), (313, 13), (313, 2), (368, 2), (368, 13), (347, 13), (347, 75)),))
VELVET_WORDMARK_EXTENT=(368, 76)
velvet_wordmark_paths=None

def velvet_wordmark_geometry():
    x,y,width=25,38,104
    height=round(VELVET_WORDMARK_EXTENT[1]*width/VELVET_WORDMARK_EXTENT[0])
    return x,y,width,x+width+5,y+height//2-3

def velvet_wordmark(on):
    global velvet_wordmark_paths
    x,y,w,lx,ly=velvet_wordmark_geometry()
    if velvet_wordmark_paths is None:
        scale=w/VELVET_WORDMARK_EXTENT[0];top=y-VELVET_WORDMARK_EXTENT[1]*scale/2
        velvet_wordmark_paths=[]
        for glyph in VELVET_WORDMARK_OUTLINES:
            q=Polygon()
            for contour in glyph:q.path(*[(round((x+px*scale)*8),round((top+py*scale)*8)) for px,py in contour])
            velvet_wordmark_paths.append(q)
    d.set_pen(FG);vector.set_transform(orbit_caption_transform)
    try:
        for glyph in velvet_wordmark_paths:vector.draw(glyph)
    finally:vector.set_transform(orbit_caption_identity)
    velvet_dot(lx,ly,3,on)

# Physical pixel grid shared by the footer navigation and transport. No
# rounding drift or last-button width exception; logical hitboxes are derived
# from it so touch and display use exactly the same geometry.
VELVET_BANK=(18,344,444,133)
VELVET_STATUS=(21,348,438,28)
def velvet_key_rect(i,n,y):
    available=430-5*(n-1)
    left=25+available*i//n+5*i
    return left,y,available*(i+1)//n-available*i//n,43

def logical_rect(rect):
    x,y,w,h=rect
    a,b=orbit_content_point(x,y);c,e=orbit_content_point(x+w,y+h)
    return a,b,c-a,e-b

def velvet_status_rect():return logical_rect(VELVET_STATUS)
def player_rect(i):
    if velvet_theme:return logical_rect(velvet_key_rect(i,5,376))
    if rack_theme:
        # Same outside edges as the progress module, five evenly spaced keys.
        left=16+((448-4*6)*i)//5+6*i
        return left,420,((448-4*6)*(i+1))//5-((448-4*6)*i)//5,48
    return CONTROL_X[i]-36,CONTROL_Y-26,72,52

def velvet_bank_draw():
    velvet_round(*VELVET_BANK,7,rack_pens[2])


class SlatePresentation:
    @staticmethod
    def nav_rect(i):
        n=1+len(console_menu_apps());w=460//n
        if velvet_theme:
            # Match the projected content edge: 25..455.
            return velvet_key_rect(i,n,425)
        return (10+i*w,428,w-5,44) if rack_theme else (10+i*w,426,w-4,44)

    @staticmethod
    def home_rect(i):
        if velvet_theme:
            n=max(1,len(console_menu_apps()));h=min(56,230//n)
            return (25,176+i*h,430,h)
        if rack_theme:
            n=len(console_menu_apps());rows=max(1,(n+1)//2);h=min(108,(234-(rows-1)*8)//rows)
            return (14+(i%2)*230,176+(i//2)*(h+8),222,h)
        return (12+(i%2)*230,180+(i//2)*77,222,70)

    @staticmethod
    def nav_cell(i,app,focused):
        rect=SlatePresentation.nav_rect(i);x,y,w,h=rect
        if velvet_theme and velvet_full_drawn:rack_px(*rect,rack_pens[2])
        else:slate_bg(*rect)
        active=app==focused;pen=COLORS[app] if app>=0 else FG
        if velvet_theme:
            rack_key(x,y,w,h,active,True)
            key_label(rect,'HOME' if app<0 else NAMES[app],20,True,physical_size=True)
            return rect
        if rack_theme:
            rack_key(x,y,w,h,active,True)
            key_label(rect,'HOME' if app<0 else NAMES[app],21,True,physical_size=True)
            return rect
        if active:
            rounded_box(x,y,w,h,pen,9);rounded_box(x+1,y+1,w-2,h-2,FRAME_PRESS[app if app>=0 else 0],8)
        text('Home' if app<0 else NAMES[app].title(),x+w//2,y+h//2,17,pen if active else MUTED,'center',w-5,True)
        return rect

    @staticmethod
    def head(key,overlay=False):
        if not overlay:slate_bg(0,0,480,76)
        if velvet_theme:
            velvet_wordmark(key[7])
            rack_plate(152,14,252 if key[3] else 303,49,True)
            text(key[2],164,38,23,FG,width=230 if key[3] else 282,control=True)
            if key[3]:
                rack_key(410,14,45,49)
                outline(((425,35),(432,42),(439,35)),FG,2)
            return
        if rack_theme:
            # Engraved brand and a recessed context readout on the common faceplate.
            rack_module(14,7,452,64)
            # The brand and the room display share one horizontal baseline.
            rack_print('CURNT',20,39,44,FG,112,'left')
            # The punctuation itself is the power/link lens; its position never moves.
            circle(134,51,6,rack_pens[10])
            circle(134,51,4,rack_pens[6] if key[7] else rack_pens[7])
            rack_plate(152,14,254 if key[3] else 307,50,True)
            text(key[2],165,39,23,rack_pens[6],width=230 if key[3] else 282)
            if key[3]:
                rack_key(412,14,47,50)
                outline(((427,35),(435,43),(443,35)),FG,3)
            return
        text('CURNT.',16,23,25,FG,width=134)
        text('Home' if key[5]<0 else NAMES[key[5]],16,51,19,COLORS[0 if key[5]<0 else key[5]],width=134)
        rounded_box(152,12,318,51,slate_edge,10);rounded_box(153,13,316,49,PANEL,9)
        text(key[2],164,37,23,FG,width=260 if key[3] else 296,control=True)
        if key[3]:outline(((442,32),(450,40),(458,32)),COLORS[1],3)
        circle(139,24,3,COLORS[2] if key[7] else COLORS[3])

    @staticmethod
    def sync(key,old):
        global orbit_frame_key
        if old is None:
            clear();SlatePresentation.head(key)
            if rack_theme and not velvet_theme:rack_module(0,420,480,60)
            for i,app in enumerate([-1]+list(key[0])):SlatePresentation.nav_cell(i,app,key[6])
            orbit_frame_key=key;return None
        damage=[]
        if old[1:6]!=key[1:6] or old[7]!=key[7]:
            SlatePresentation.head(key);damage.append((0,0,480,76))
        if old[0]!=key[0]:
            if rack_theme and not velvet_theme:rack_module(0,420,480,60)
            else:slate_bg(0,420 if velvet_theme else 426,480,60 if velvet_theme else 54)
            for i,app in enumerate([-1]+list(key[0])):SlatePresentation.nav_cell(i,app,key[6])
            damage.append((0,420 if rack_theme else 426,480,60 if rack_theme else 54))
        elif old[6]!=key[6]:
            for i,app in enumerate([-1]+list(key[0])):
                if app in (old[6],key[6]):damage.append(SlatePresentation.nav_cell(i,app,key[6]))
        orbit_frame_key=key
        return damage

    @staticmethod
    def highlight(old):
        global orbit_frame_key
        focus=highlighted if highlighted>=0 else page
        if old[6]==focus:return
        damage=[]
        for i,app in enumerate([-1]+list(old[0])):
            if app in (old[6],focus):damage.append(SlatePresentation.nav_cell(i,app,focus))
        flush_regions(damage);orbit_frame_key=old[:6]+(focus,)+old[7:]

    @staticmethod
    def home():
        readings=home_readings()
        if velvet_theme:
            rack_metrics(readings,(25,80,430,84))
            apps=console_menu_apps()
            if apps:
                a,b,c,e=SlatePresentation.home_rect(0)
                rack_module(a,b,c,e*len(apps))
            for i,app in enumerate(apps):
                x,y,w,h=SlatePresentation.home_rect(i)
                if i:rack_rule(x+12,y,w-24)
                if app==0:
                    m=state[0] or {};label=m.get('title') if own_music(m) else tr('Musik auswählen','Choose music')
                elif app==1:label=config.get('room_name','')
                elif app==2:label=(state[2] or {}).get('printer_name','') or tr('Druckerstatus','Printer status')
                elif app==3:label=tr('Timer einstellen','Set timer')
                else:label=tr('Aktivitäten','Activities')
                text(NAMES[app],x+13,y+h//2,17,MUTED,width=103,control=True)
                text(label,x+119,y+h//2,19,FG,width=w-151,control=True)
                outline(((x+w-21,y+h//2-5),(x+w-15,y+h//2),(x+w-21,y+h//2+5)),MUTED,2)
            notice=current_notice()
            if notice:notice_panel(*notice,rect=(25,348,430,60))
            return
        if rack_theme:
            rack_metrics(readings,(14,80,452,88))
            apps=console_menu_apps()
            for i,app in enumerate(apps):
                x,y,w,h=SlatePresentation.home_rect(i)
                rack_key(x,y,w,h)
                text(NAMES[app],x+13,y+20,25,FG,width=w-26)
                label=''
                if app==0:
                    m=state[0] or {};label=m.get('title') if own_music(m) else tr('Musik auswählen','Choose music')
                elif app==1:label=config.get('room_name','')
                elif app==2:label=(state[2] or {}).get('printer_name','') or tr('Druckerstatus','Printer status')
                elif app==3:label=tr('Timer einstellen','Set timer')
                elif app==4:label=tr('Aktivitäten','Activities')
                rack_plate(x+8,y+h-34,w-16,26,True)
                text(label,x+15,y+h-21,15,rack_pens[8],width=w-30)
            notice=current_notice()
            if notice:notice_panel(*notice,rect=(16,348,448,60))
            return
        (rack_module if rack_theme else slate_card)(12,82,456,89)
        text(tr('Raumklima','Room climate'),25,100,17,COLORS[1],width=235)
        temp=readings.get('temperature');hum=readings.get('humidity')
        if rack_theme:
            rack_plate(22,116,214,44,True);rack_plate(244,116,214,44,True)
        text(('%.1f °C'%temp).replace('.',',' if not EN else '.') if isinstance(temp,(float,int)) else '–',129 if rack_theme else 25,139,32,rack_pens[6] if rack_theme else COLORS[3],'center' if rack_theme else 'left',204 if rack_theme else 225)
        text('%d %%'%round(hum) if isinstance(hum,(float,int)) else '–',351 if rack_theme else 454,139,32,rack_pens[6] if rack_theme else COLORS[3],'center' if rack_theme else 'right',190)
        if rack_theme and not velvet_theme and console_menu_apps():rack_module(10,176,460,232)
        for i,app in enumerate(console_menu_apps()):
            x,y,w,h=SlatePresentation.home_rect(i)
            slate_card(x,y,w,h,COLORS[app],highlighted==app)
            text(NAMES[app],x+13,y+20,21,FG if rack_theme else COLORS[app],width=w-20)
            label=''
            if app==0:
                s=state[0] or {};label=s.get('title') if own_music(s) else tr('Musik auswählen','Choose music')
            elif app==1:label=config.get('room_name','')
            elif app==2:label=(state[2] or {}).get('printer_name','')
            elif app==3:label=tr('Timer einstellen','Set timer')
            elif app==4:label=tr('Aktivitäten','Activities')
            text(label,x+13,y+48,16,FG,width=w-24)
        notice=current_notice()
        if notice:notice_panel(*notice,rect=(16,348,448,60))

    @staticmethod
    def player(s,mode,ready):
        if velvet_theme and mode=='full_cover':
            # Full-display album backdrop is already composited by _render.
            # Floating metadata has no cards; the lower instrument bank
            # is opaque matte with actual native Velvet keys.
            title_lines(s.get('title'),240,321,30,FG,430,True)
            text(s.get('artist'),240,362,19,FG if ready else MUTED,'center',430,True)
            progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio');return
        if velvet_theme:
            rack_module(16,84,448,276)
            if mode!='text':
                # JPEG native half-size remains at its existing coordinates.
                rack_plate(21,91,221,246,True)
                ax,ay=orbit_xy(27,98)
                if ready:jpeg_native(cover_path,ax,ay,True)
                else:text(tr('Kein Cover','No artwork'),131,215,18,MUTED,'center',196,True)
                rack_wrapped(s.get('title'),254,128,25,FG,193,3)
                rack_wrapped(s.get('artist'),254,231,18,MUTED,193,2)
                rack_wrapped(s.get('album'),254,287,15,MUTED,193,2)
            else:
                rack_wrapped(s.get('title'),32,126,35,FG,416,3)
                rack_wrapped(s.get('artist'),32,263,22,MUTED,416,2)
                rack_wrapped(s.get('album'),32,323,17,MUTED,416,1)
            progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio');return
        if rack_theme:
            rack_plate(16,84,448,278,True)
            if mode!='text':
                ax,ay=orbit_xy(27,98)
                if ready:jpeg_native(cover_path,ax,ay,True)
                else:
                    box(27,98,209,235,rack_pens[15])
                    text(tr('Kein Cover','No artwork'),131,215,19,rack_pens[8],'center',196)
                rack_wrapped(s.get('title'),251,121,22,rack_pens[6],200,3)
                box(251,208,191,1,rack_pens[7])
                rack_wrapped(s.get('artist'),251,237,17,rack_pens[8],200,2)
                rack_wrapped(s.get('album'),251,289,15,rack_pens[8],200,2)
            else:
                rack_wrapped(s.get('title'),32,121,35,rack_pens[6],416,3)
                rack_wrapped(s.get('artist'),32,263,22,rack_pens[8],416,2)
                rack_wrapped(s.get('album'),32,323,17,rack_pens[8],416,1)
            progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio');return
        slate_card(16,82,448,282)
        if mode!='text':
            x,y=orbit_xy(28,94)
            if ready:jpeg_native(cover_path,x,y,True)
            else:box(28,94,208,235,TRACK)
            title_lines(s.get('title'),350,173,23,FG,205,True)
            text(s.get('artist'),350,229,17,MUTED,'center',202,True)
            text(s.get('album'),350,271,15,MUTED,'center',202,True)
        else:
            title_lines(s.get('title'),240,178,34,FG,430,True)
            text(s.get('artist'),240,233,24,MUTED,'center',430)
            text(s.get('album'),240,275,19,MUTED,'center',430)
        progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio')

    @staticmethod
    def room(previous,key):
        if velvet_theme:return velvet_room_list(previous,key)
        if rack_theme:return rack_room_list(previous,key)
        room_card_targets.clear();damage=[]
        data=state[1] or {};readings=data.get('room_status') or {};ds=room_devices();count=len(ds)
        if previous is None or previous[1]!=key[1]:
            for i,(label,v,unit) in enumerate(((tr('Temperatur','Temperature'),readings.get('temperature'),'°C'),(tr('Luftfeuchte','Humidity'),readings.get('humidity'),'%'))):
                x=16+i*226
                if rack_theme:
                    if i==0:rack_module(16,78,448,50)
                else:slate_card(x,78,214,50)
                text(label.upper() if rack_theme else label,x+107 if rack_theme else x+10,89,13,COLORS[1],'center' if rack_theme else 'left',194)
                val=(('%.1f'%v).replace('.',',' if not EN else '.') if i==0 else '%d'%round(v))+' '+unit if isinstance(v,(int,float)) else '–'
                if rack_theme:
                    rack_plate(x+6,98,202,26,True);text(val,x+107,111,23,rack_pens[6],'center',186)
                else:text(val,x+204,111,25,COLORS[3],'right',194)
            damage.append((16,78,448,50))
        if not ds and previous is None:text(tr('Keine Geräte','No devices'),240,240,26,MUTED,'center')
        start=room_page_start(count)
        visible=ds[start:start+4]
        for i,(kind,dev) in enumerate(visible):
            x,y,w,h=OrbitPresentation.room_rect(i,count)
            power=rack_theme and rack_power_kind(kind)
            joined_above=power and i>0 and rack_power_kind(visible[i-1][0])
            joined_below=power and i+1<len(visible) and rack_power_kind(visible[i+1][0])
            if joined_below and previous is None:
                box(x,y+h,w,6,rack_pens[0]);box(x+1,y+h,w-2,6,rack_pens[3])
                box(x+8,y+h+2,w-16,1,rack_pens[0])
            enabled=bool(dev.get('available')) and (not room_is_toggle(dev) or dev.get('state') in ('on','off'))
            if previous is None or previous[2][i]!=key[2][i]:
                (rack_module if rack_theme else slate_card)(x,y,w,h)
                if joined_above:box(x+1,y,w-2,1,rack_pens[3])
                if joined_below:box(x+1,y+h-1,w-2,1,rack_pens[3])
                label=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
                text(label,x+13,y+17,21,COLORS[1] if rack_theme and enabled else FG if enabled else MUTED,width=w-26)
                bottom=y+max(30,h-54);bh=y+h-bottom-3;cy=bottom+bh//2
                value=device_status(kind,dev)
                controls=rack_climate_controls(kind,dev,(x,y,w,h))
                if not controls:room_device_icon(kind,x+26,cy,COLORS[1] if enabled else MUTED,25)
                if controls:
                    left,right=controls
                    rack_plate(*left);rack_plate(*right)
                    text('−',left[0]+left[2]//2,left[1]+left[3]//2,25,FG,'center',40,True)
                    text('+',right[0]+right[2]//2,right[1]+right[3]//2,25,FG,'center',40,True)
                    rack_plate(x+68,y+31,w-136,39,True)
                    text(value,x+w//2,y+51,29,rack_pens[6],'center',w-150,True)
                    console_meter(x+14,y+77,w-28,6,(room_value(dev)-dev['min'])/(dev['max']-dev['min']),rack_pens[6],False)
                elif enabled and room_has_switch(kind,dev) and dev.get('state') in ('on','off'):
                    on=dev.get('state')=='on'
                    if rack_theme and not room_is_toggle(dev) and on:
                        rw=min(142,w-210)
                        if rw>60:
                            rack_plate(x+52,bottom+2,rw,bh-4,True)
                            text(value,x+52+rw//2,cy,23,rack_pens[6],'center',rw-8)
                    else:text(value if not room_is_toggle(dev) and on else '',x+52,cy,24,COLORS[3],width=230)
                    if rack_theme:rack_key(x+w-139,bottom+2,126,bh-4,on,True)
                    else:rounded_box(x+w-139,bottom+2,126,bh-4,COLORS[1] if on else TRACK,9)
                    text(tr('Ein','On') if on else tr('Aus','Off'),x+w-76,cy,22,FG if rack_theme else BG if on else FG,'center',116,True)
                elif rack_theme:
                    rack_plate(x+w-156,bottom+2,143,bh-4,True);text(value,x+w-20,cy,23,rack_pens[6] if enabled else rack_pens[8],'right',132)
                else:text(value,x+w-15,cy,23,COLORS[3] if enabled else MUTED,'right',w-70)
                damage.append((x,y,w,h))
            if enabled:
                rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=PANEL;room_card_targets[rect]=room_card_binding(dev)
        hints=data.get('diagnostics') or []
        if hints:
            rect=(16,440,448,28);hit_regions.append(rect);button_surfaces[rect]=PANEL
            if previous is None:
                slate_card(*rect);text(tr('Hinweise','Notices')+' · '+str(len(hints)),28,454,17,COLORS[3],width=350)
        if count>4 and previous is None:text('%d / %d'%(start//4+1,(count+3)//4),452,458,16,MUTED,'right',100)
        return damage

    @staticmethod
    def print_monitor(reuse_image=False):
        s=state[2] or {};label,v,display,sub,full=ring_info()
        if rack_theme:
            name=OrbitPresentation.print_name();job=s.get('job_display') or {}
            if not reuse_image:
                rack_module(16,86,448,193)
                rack_plate(26,104,181,160,True)
                if print_key is not None:
                    xx,yy=orbit_xy(31,108);jpeg_native(print_path,xx,yy,True)
                else:text(tr('Keine Vorschau','No preview'),116,182,15,rack_pens[8],'center',165)
            if velvet_theme:
                # Preserve image patch on status-only updates; draw exactly
                # the same group field in the metadata region as on a full draw.
                box(216,94,240,178,rack_pens[3])
            else:rack_plate(216,94,240,178,True)
            text(sub or tr('Druckerstatus','Printer status'),336,110,17,rack_pens[8],'center',220,True)
            title_lines(job.get('title') or name or s.get('printer_name',''),336,145,21,rack_pens[6],220,True)
            facts=' · '.join(str(job.get(k)) for k in ('nozzle_mm','layer_mm','material') if job.get(k))
            text(facts,336,184,15,rack_pens[8],'center',220,True)
            for i,(label,k) in enumerate(((tr('Düse','Nozzle'),'nozzle'),(tr('Bett','Bed'),'bed'))):
                cx=276+120*i;val=s.get(k)
                text(label,cx,220,15,rack_pens[8],'center',110,True)
                text(('%g °C'%round(val)) if isinstance(val,(int,float)) else '--',cx,245,21,rack_pens[6],'center',110,True)
            if name:hit_regions.append((216,122,244,142));button_surfaces[(216,122,244,142)]=PANEL
            rack_module(16,292,448,117)
            legend=MUTED if velvet_theme else COLORS[2]
            centers=(131,349)
            for i,(label,val) in enumerate(((tr('FORTSCHRITT','PROGRESS'),display),(tr('RESTZEIT','REMAINING'),timefmt(s['remaining']) if s.get('remaining') is not None else '--'))):
                text(label,centers[i],309,16,legend,'center',206,True)
            if velvet_theme:
                rack_plate(28,324,424,49,True);box(240,331,1,35,rack_pens[12])
            else:
                rack_plate(28,324,206,49,True);rack_plate(246,324,206,49,True)
            text(display,centers[0],348,30,rack_pens[6],'center',190,True)
            text(timefmt(s['remaining']) if s.get('remaining') is not None else '--',centers[1],348,30,rack_pens[6],'center',190,True)
            if v is not None:console_meter(28,386,424,13,v/100,rack_pens[6])
            btn((tr('Kamera','Camera') if image_mode=='model' else tr('Modell','Model')) if s.get('camera') else tr('Vorschau','Preview'),16,424,219,44,FG,bool(s.get('camera') or print_key is not None))
            btn(tr('Aktionen','Actions'),245,424,219,44,COLORS[2])
            return
        slate_card(16,86,448,36)
        text(sub or tr('Druckerstatus','Printer status'),28,104,22,COLORS[2],width=420)
        if not reuse_image:
            slate_card(16,126,448,153)
            if print_key is not None:jpeg_native(print_path,ORBIT_X+(ORBIT_W-160)//2,round(ORBIT_Y+(126-76)*ORBIT_SY)+3,True)
            else:text(tr('Keine Vorschau','No preview'),240,205,20,MUTED,'center',380)
        name=OrbitPresentation.print_name();job=s.get('job_display') or {}
        if name:
            slate_card(16,282,448,65);text(job.get('title') or name,28,301,22,FG,width=420)
            facts=' · '.join(str(job.get(k)) for k in ('nozzle_mm','layer_mm','material') if job.get(k))
            text(facts,28,327,16,MUTED,width=418);hit_regions.append((16,279,448,73))
        if rack_theme:rack_plate(16,352,216,40,True);rack_plate(244,352,220,40,True)
        text(display,28,374,34,rack_pens[6] if rack_theme else COLORS[3],width=200)
        if s.get('remaining') is not None:
            text(tr('Restzeit','Remaining'),452,360,13,rack_pens[8] if rack_theme else COLORS[1],'right',210)
            text(timefmt(s['remaining']),452,380,23,rack_pens[6] if rack_theme else COLORS[1],'right',210)
        if v is not None:console_meter(16,399,448,12,v/100,COLORS[2])
        btn((tr('Kamera','Camera') if image_mode=='model' else tr('Modell','Model')) if s.get('camera') else tr('Vorschau','Preview'),22,420,212,42,COLORS[1],bool(s.get('camera') or print_key is not None))
        btn(tr('Aktionen','Actions'),246,420,212,42,COLORS[2])


class OrbitPresentation:
    """Independent 480x480 scene. Shared native widgets own hit-testing and
    commands; this scene owns navigation, surface layout and view selection.
    Kept in the OTA application file so existing USB bootstraps remain valid.
    """
    ELBOW=d.create_pen(204,119,129)
    INK=d.create_pen(18,19,26)
    RAIL=104
    BEND=28
    GAP=4

    @staticmethod
    def shell_state(home=False):
        ctx=(selected_room_name(page) or config.get('room_name','') or tr('Raum wählen','Choose room')) if home or page in (0,1,4) else context_title()
        if page==3 and room_picker:ctx=selected_room_name(3)
        selectable=room_picker and not room_switching or room_header_available()
        focused=highlighted if highlighted>=0 else (-1 if home else page)
        return (tuple(console_menu_apps()),EN,str(ctx or ''),bool(selectable),bool(room_picker),
                -1 if home else page,focused,network_ready)

    @staticmethod
    def frame_logo():
        o=OrbitPresentation
        console_elbow(True,o.ELBOW)
        orbit_caption('CURNT.',10+(o.RAIL+o.BEND)//2,24,28,o.INK,o.RAIL+o.BEND-16,'center')

    @staticmethod
    def frame_context(key):
        o=OrbitPresentation;ctx,selectable,picker=key[2:5]
        left=146;y=8;band=32
        box(left,y,450-left,band,COLORS[1])
        console_block(454,y,16,band,COLORS[4],(0,16,16,0))
        d.set_clip(left,y,450-left-(40 if selectable else 0),band)
        try:orbit_caption(ctx,left+8,y+band//2+1,26,o.INK,450-left-(48 if selectable else 15))
        finally:d.remove_clip()
        if selectable:
            box(410,y,4,band,BG);box(414,y,36,band,FG if picker else COLORS[1])
            if picker:polygon(((421,26),(432,15),(443,26),(439,29),(432,22),(425,29)),o.INK)
            else:polygon(((421,19),(425,16),(432,23),(439,16),(443,19),(432,30)),o.INK)

    @staticmethod
    def frame_title(key):
        module=key[5]
        box(146,40,324,36,BG)
        orbit_caption('HOME' if module<0 else NAMES[module],462,57,30,COLORS[0 if module<0 else module],318,'right')

    @staticmethod
    def frame_head(home=False):
        o=OrbitPresentation;key=o.shell_state(home)
        o.frame_logo();o.frame_context(key);o.frame_title(key)

    @staticmethod
    def header():
        OrbitPresentation.frame_head(False)

    @staticmethod
    def launcher_rect(i):
        n=max(1,len(console_menu_apps()));h=(342-(n-1)*4)//n
        return 10,76+i*(h+4),104,h

    @staticmethod
    def rail_cell(i,app,focused):
        o=OrbitPresentation;x,y,w,h=o.launcher_rect(i)
        selected=focused==app
        box(x,y,w,h,FG if selected else COLORS[app])
        if selected:box(x+7,y+7,6,6,o.INK)
        orbit_caption(NAMES[app],x+w-7,y+h-17,30,o.INK,w-14,'right')
        return (x,y,w,h)

    @staticmethod
    def frame(home=False):
        o=OrbitPresentation;key=o.shell_state(home)
        o.frame_head(home)
        for i,app in enumerate(key[0]):o.rail_cell(i,app,key[6])
        console_elbow(False,o.ELBOW)
        box(146,454,156,16,o.ELBOW);box(306,454,100,16,COLORS[1]);console_block(410,454,60,16,COLORS[4],(0,8,8,0))
        orbit_caption(tr('Verbunden','Connected') if network_ready else 'Offline',106,440,17,o.INK,92,'right')

    @staticmethod
    def sync_shell(home=False):
        global orbit_frame_key
        o=OrbitPresentation;key=o.shell_state(home);old=orbit_frame_key
        if slate_theme:return SlatePresentation.sync(key,old)
        if old is None:
            clear();o.frame(home);orbit_frame_key=key;return None
        damage=[]
        if old[0]!=key[0]:
            box(10,76,104,342,BG)
            for i,app in enumerate(key[0]):o.rail_cell(i,app,key[6])
            damage.append((10,76,104,342))
        elif old[6]!=key[6]:
            for i,app in enumerate(key[0]):
                if app in (old[6],key[6]):damage.append(o.rail_cell(i,app,key[6]))
        if old[2:5]!=key[2:5]:
            o.frame_context(key);damage.append((146,8,324,32))
        if old[5]!=key[5]:
            o.frame_title(key);damage.append((146,40,324,36))
        if old[1]!=key[1] or old[7]!=key[7]:
            # Restore the actual curved footer, not a rectangular patch.
            d.set_clip(10,422,132,48)
            try:
                box(10,422,132,48,BG)
                console_elbow(False,o.ELBOW)
                orbit_caption(tr('Verbunden','Connected') if key[7] else 'Offline',106,440,17,o.INK,92,'right')
            finally:d.remove_clip()
            damage.append((10,422,132,48))
        orbit_frame_key=key
        return damage

    @staticmethod
    def highlight():
        # Touch feedback is local; do not reconcile unrelated frame data here.
        global orbit_frame_key
        o=OrbitPresentation;old=orbit_frame_key
        if old is None:return
        if slate_theme:SlatePresentation.highlight(old);return
        focused=highlighted if highlighted>=0 else (-1 if page<0 else page)
        if old[0]!=tuple(console_menu_apps()) or old[6]==focused:return
        damage=[]
        for i,app in enumerate(old[0]):
            if app in (old[6],focused):damage.append(o.rail_cell(i,app,focused))
        flush_regions(damage)
        orbit_frame_key=old[:6]+(focused,)+old[7:]

    @staticmethod
    def launcher():
        render()

    @staticmethod
    def home_content():
        if slate_theme:SlatePresentation.home();return
        o=OrbitPresentation;apps=console_menu_apps();cx=130
        if not apps:
            text(tr('Keine Apps freigegeben','No apps enabled'),300,220,22,FG,'center',320,True)
        if 0 in apps:
            box(cx,98,155,6,COLORS[0]);orbit_caption(tr('Wiedergabe','Playback'),462,101,23,COLORS[0],170,'right')
            s=state[0] or {}
            if own_music(s) and s.get('title'):
                text(s.get('title'),cx,142,24,FG,'left',328,True)
                text(s.get('artist'),cx,174,18,MUTED,'left',328)
                console_block(cx,204,238,44,COLORS[0],(0,22,22,0))
                orbit_caption(tr('Zum Player','Open player'),cx+119,226,23,o.INK,216,'center')
            else:
                text(tr('Keine Wiedergabe im Raum','No playback in room'),cx,145,20,MUTED,'left',328,True)
                console_block(cx,204,238,44,COLORS[0],(0,22,22,0))
                orbit_caption(tr('Musik auswählen','Choose music'),cx+119,226,23,o.INK,216,'center')
        if 1 in apps:
            # Only show measurements belonging to the selected home room.
            readings=home_readings()
            box(cx,286,155,6,COLORS[1]);orbit_caption(tr('Raum','Room'),462,289,23,COLORS[1],150,'right')
            t=readings.get('temperature');h=readings.get('humidity')
            orbit_caption(('%.1f°'%t).replace('.',',' if not EN else '.') if isinstance(t,(int,float)) else '--',cx,330,38,COLORS[3],155)
            orbit_caption('%d %%'%round(h) if isinstance(h,(int,float)) else '--',462,330,38,COLORS[3],155,'right')
            text(config.get('room_name',''),cx,371,22,FG,'left',328,True)
        notice=current_notice()
        if notice:notice_panel(*notice,rect=(cx,380,338,46))

    @staticmethod
    def room_picker():
        o=OrbitPresentation
        if room_switching:
            orbit_caption(tr('Raum wird gewechselt','Changing room'),240,240,26,COLORS[1],430,'center');return
        choices=room_choices(page)
        if rack_theme:
            if not velvet_theme:rack_module(10,80,460,394)
            text(tr('Raum auswählen','Choose room'),24,96,19,MUTED if velvet_theme else COLORS[1],width=432)
            shown=choices[room_pick_offset:room_pick_offset+6]
            if velvet_theme and shown:rack_module(16,112,448,len(shown)*48-4)
            for i,room in enumerate(shown):
                y=112+i*48;rect=(16,y,448,44)
                active=room.get('id')==selected_room(page)
                default=room.get('id')==config.get('default_room_id') and page!=3
                if velvet_theme:
                    if i:rack_rule(27,y-2,426)
                    # An inset lens at the trailing edge of the choice row.
                    rack_lamp(426,y+19,22,6,active)
                else:
                    rack_key(*rect)
                    rack_lamp(426,y+19,22,6,active)
                text(room.get('name',''),28,y+22,22,FG,width=284 if default else 380,control=True)
                if default:text(tr('Standard','Default'),414,y+22,18,MUTED,'right',116,True)
                hit_regions.append(rect);button_surfaces[rect]=PANEL
            btn(tr('Zurück','Back'),115,420,250,48)
            if len(choices)>6:text('%s / %s'%(room_pick_offset+1,len(choices)),462,408,16,MUTED,'right',150)
            return
        orbit_caption(tr('Raum auswählen','Choose room'),22,93,26,COLORS[1],428)
        for i,room in enumerate(choices[room_pick_offset:room_pick_offset+6]):
            y=112+i*48;rect=(16,y,448,44)
            active=room.get('id')==selected_room(page)
            default=room.get('id')==config.get('default_room_id') and page!=3
            pen=FG if active else COLORS[1]
            console_block(*rect,pen,(0,18,18,0))
            orbit_caption(room.get('name',''),28,y+22,26,o.INK,280 if default else 350)
            if default:orbit_caption(tr('Standard','Default'),400,y+22,18,o.INK,96,'right')
            if active:box(423,y+16,12,12,o.INK)
            hit_regions.append(rect);button_surfaces[rect]=pen
        hit_regions.append((115,420,250,48))
        console_block(115,420,250,48,COLORS[1],(24,24,24,24))
        orbit_caption(tr('Zurück','Back'),240,444,26,o.INK,230,'center')
        if len(choices)>6:orbit_caption('%s / %s'%(room_pick_offset+1,len(choices)),462,408,16,MUTED,150,'right')
    
    @staticmethod
    def room_rect(i,count):
        # Four independently touchable instrument rows; no fake control grid.
        if velvet_theme:
            rects=velvet_room_layout(count)
            return rects[i] if i<len(rects) else (16,152,448,52)
        if rack_theme:
            ds=room_devices();start=room_page_start(count);visible=ds[start:start+4]
            n=len(visible);end=436 if (state[1] or {}).get('diagnostics') or count>4 else 474
            budget=end-146-6*max(0,n-1)
            desired=[104 if kind=='climate' else 78 for kind,dev in visible]
            mins=[88 if kind=='climate' else 54 for kind,dev in visible]
            if sum(mins)>budget:mins=[max(48,budget//max(1,n))]*n
            heights=list(mins)
            while sum(heights)<budget and any(h<target for h,target in zip(heights,desired)):
                for j in range(n):
                    if heights[j]<desired[j] and sum(heights)<budget:heights[j]+=1
            if i>=n:return 16,146,448,52
            return 16,146+sum(heights[:i])+6*i,448,heights[i]
        h=74 if count>=4 else 88 if count==3 else 104
        if (state[1] or {}).get("diagnostics"):h=min(h,(300-6*(min(4,count)-1))//max(1,min(4,count)))
        return 16,132+i*(h+6),448,h

    @staticmethod
    def room_list_key():
        if page!=1 or view!=0 or room_picker or confirmation or not (room_grid() or not room_devices()) or state[1] is None or current_notice():return None
        data=state[1];ds=room_devices();count=len(ds);start=room_page_start(count)
        readings=data.get('room_status') or {}
        rows=tuple((kind,room_card_binding(dev),dev.get('available'),dev.get('name'),dev.get('ambient'),room_has_switch(kind,dev),room_is_toggle(dev),device_status(kind,dev)) for kind,dev in ds[start:start+4])
        return ((data.get('_room_id'),count,start,len(data.get('diagnostics') or []),EN,tuple(kind for kind,dev in ds[start:start+4]) if rack_theme else ()),
                (readings.get('temperature'),readings.get('humidity')),rows)

    @staticmethod
    @content_draw
    def room_list(previous=None,key=None):
        if slate_theme:return SlatePresentation.room(previous,key)
        o=OrbitPresentation;room_card_targets.clear();damage=[]
        data=state[1] or {};readings=data.get('room_status') or {}
        temp=readings.get('temperature');hum=readings.get('humidity')
        climate=previous is None or previous[1]!=key[1]
        if climate and previous is not None:
            rect=(0,76,480,56);box(*rect,BG);damage.append(rect)
        for i,(label,value,pen) in enumerate(((tr('Temperatur','Temperature'),('%.1f'%temp).replace('.',',' if not EN else '.')+'°' if isinstance(temp,(int,float)) else '-',COLORS[1]),(tr('Feuchte','Humidity'),'%d %%'%round(hum) if isinstance(hum,(float,int)) else '-',COLORS[3]))):
            if not climate:continue
            x=16+i*226
            box(x,81,212,4,pen)
            orbit_caption(label,x,94,17,pen,212)
            orbit_caption(value,x+212,115,31,COLORS[3],212,'right')
        ds=room_devices();count=len(ds)
        hints=data.get('diagnostics') or []
        if not ds and previous is None:
            orbit_caption(tr('Keine Geräte','No devices'),240,240,28,MUTED,420,'center')
        if hints:
            rect=(16,440,448,28)
            hit_regions.append(rect);button_surfaces[rect]=BG
            if previous is None:
                box(16,440,448,3,COLORS[3])
                orbit_caption(tr('Hinweise','Notices')+' · '+str(len(hints)),28,458,19,COLORS[3],400)
        start=room_page_start(count)
        for i,(kind,dev) in enumerate(ds[start:start+4]):
            x,y,w,h=o.room_rect(i,count)
            enabled=bool(dev.get('available')) and (not room_is_toggle(dev) or dev.get('state') in ('on','off'))
            pen=COLORS[1] if enabled else TRACK
            toggle=room_has_switch(kind,dev);on=dev.get('state')=='on'
            label=tr('Coverlicht','Cover lights') if dev.get('ambient') else dev.get('name','')
            changed=previous is None or previous[2][i]!=key[2][i]
            if changed:
                if previous is not None:
                    rect=(x,y,w,h);box(*rect,BG);damage.append(rect)
                # The entire upper strip opens value controls; the bottom segment
                # corresponds to the existing toggle hit band (lower 54 pixels).
                console_block(x,y,w,28,pen,(0,14,14,0))
                orbit_caption(label,x+14,y+14,23,o.INK if enabled else FG,w-32)
                bottom=y+max(30,h-54);bh=y+h-bottom-3
                room_device_icon(kind,x+25,bottom+bh//2,COLORS[1] if enabled else MUTED,25)
                value=device_status(kind,dev)
                if not enabled:
                    text(value,x+54,bottom+bh//2,17,MUTED,'left',w-66)
                elif toggle and dev.get('state') in ('on','off'):
                    orbit_caption(value if not room_is_toggle(dev) and on else '',x+52,bottom+bh//2,28,COLORS[3],220)
                    console_block(x+w-140,bottom,140,bh,FG if on else TRACK,(0,bh//2,bh//2,0))
                    orbit_caption(tr('Ein','On') if on else tr('Aus','Off'),x+w-70,bottom+bh//2,25,o.INK if on else FG,124,'center')
                else:
                    orbit_caption(value,x+w-16,bottom+bh//2,32,COLORS[3],w-72,'right')
            if enabled:
                rect=(x,y,w,h);hit_regions.append(rect);button_surfaces[rect]=BG
                room_card_targets[rect]=room_card_binding(dev)
        if count>4 and previous is None:orbit_caption('%d / %d'%(start//4+1,(count+3)//4),452,458 if hints else 461,18,MUTED,100,'right')
        return damage

    @staticmethod
    def control_frame(x,y,w,h,pen,app,enabled,selected):
        if slate_theme:slate_card(x,y,w,h,COLORS[app],selected);return
        console_block(x,y,w,h,pen,(0,min(18,h//2),min(18,h//2),0))
        if enabled and w>=76 and h>=28:box(x,y,4,h,COLORS[app])

    @staticmethod
    def button(label,x,y,w,h):
        # Secondary command surfaces remain dark; the active accent is a
        # readable edge and not a giant block obscuring the label.
        pen=COLORS[page if page>=0 else 1]
        if rack_theme:
            rack_plate(x,y,w,h,False);button_surfaces[(x,y,w,h)]=PANEL;text(label,x+w//2,y+h//2,20,FG,'center',w-12,True);return
        console_block(x,y,w,h,pen,(0,min(18,h//2),min(18,h//2),0))
        button_surfaces[(x,y,w,h)]=pen
        orbit_caption(label,x+w//2,y+h//2,27 if h>=42 else 22,OrbitPresentation.INK,w-20,'center')

    @staticmethod
    def image_frame(x,y,w,h,first,second):
        # The two colours meet only at a black joint. The image is laid into
        # the reserved centre, never clipped by the shaped coloured rail.
        if slate_theme:slate_card(x,y,w,h);return
        b=11;gap=5
        console_block(x,y,w,h,first,(0,18,0,0))
        console_block(x+b,y+b,w-b,h-b,BG,(18,0,0,0))
        console_block(x+b+gap,y+b+gap,w-b-gap,h-b-gap,second,(0,0,18,0))
        console_block(x+b+gap,y+b+gap,w-2*b-gap,h-2*b-gap,BG,(0,0,13,0))

    @staticmethod
    def print_name():
        s=state[2] or {}
        return str(s.get('job_name') or s.get('name') or s.get('file') or s.get('filename') or '')

    @staticmethod
    def filename_lines():
        raw=OrbitPresentation.print_name()
        lines=[];line='';size=content_size(22);width=content_size(416)-8
        vector.set_font_size(size)
        for c in raw:
            if line and vector.measure_text(line+c,0,0)[2]>width:
                lines.append(line);line=c
            else:line+=c
        if line:lines.append(line)
        return lines

    @staticmethod
    def filename_screen():
        lines=OrbitPresentation.filename_lines()
        start=min(print_name_offset,max(0,((len(lines)-1)//9)*9))
        for i,line in enumerate(lines[start:start+9]):text(line,28,106+i*30,22,FG,'left',416)
        if start>0:btn(tr('Vorherige','Previous'),22,386,212,30)
        if start+9<len(lines):btn(tr('Weitere','More'),246,386,212,30)
        btn(tr('Zurück','Back'),115,420,250,42)

    @staticmethod
    def player_body_key():
        if page!=0 or view!=0 or room_picker or confirmation or media_start is not None or media_start_error is not None or takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending' or not own_music():return None
        s=display_music(state[0] or {});mode=config.get('display_mode','full_cover')
        ready=cover_key==(s.get('cover_reference'),mode)
        return (mode,ready,s.get('cover_reference'),s.get('title'),s.get('artist'),s.get('album'),current_notice(),EN)

    @staticmethod
    @content_draw
    def player_controls():
        s=display_music(state[0] or {})
        if not velvet_theme:box(0,372 if rack_theme else 376,480,108 if rack_theme else 104,BG)
        progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio')

    @staticmethod
    def player(s,mode,art_ready):
        # The stock artwork modes keep their source/cache and colour lighting;
        # Orbit composites a compact artwork panel with separate live controls.
        if slate_theme:SlatePresentation.player(s,mode,art_ready);return
        if mode!='text':
            w=200
            x=ORBIT_X+(ORBIT_W-w)//2;y=92
            OrbitPresentation.image_frame(16,80,448,242,COLORS[0],COLORS[1])
            if art_ready:
                jpeg_native(cover_path,x,y,True)
            else:box(102,96,276,202,PANEL)
            title_lines(s.get('title'),240,333,27,FG,416,True)
            text(s.get('artist'),240,363,18,MUTED,'center',426,True)
        else:
            title_lines(s.get('title'),240,193,35,FG,430,True)
            text(s.get('artist'),240,245,24,MUTED,'center',430,True)
            text(s.get('album'),240,285,20,MUTED,'center',430,True)
        progress_row(s);control_icons(player_playing(s),s.get('audio_source')=='radio')

    @staticmethod
    def print_body_key():
        if page!=2 or view!=0 or room_picker or confirmation or current_notice():return None
        return (print_key,print_image_revision,image_mode,EN)

    @staticmethod
    @content_draw
    def print_monitor(reuse_image=False):
        if slate_theme:SlatePresentation.print_monitor(reuse_image);return
        o=OrbitPresentation;s=state[2] or {}
        label,v,display,sub,full=ring_info()
        console_block(16,86,448,36,COLORS[2],(0,18,18,0))
        status_label={'PRINTING':tr('Druck läuft','Printing'),'PAUSED':tr('Pausiert','Paused'),'FINISHED':tr('Fertig','Finished'),'READY':tr('Bereit','Ready'),'IDLE':tr('Bereit','Ready')}.get(str(s.get('state','')).upper(),sub)
        orbit_caption(status_label or tr('Druckerstatus','Printer status'),28,104,24,o.INK,420)
        if not reuse_image:
            o.image_frame(16,126,448,153,COLORS[2],COLORS[1])
            if print_key is not None:
                jpeg_native(print_path,ORBIT_X+(ORBIT_W-160)//2,132,True)
            else:
                text(tr('Keine Vorschau','No preview'),240,205,20,MUTED,'center',380)
        name=o.print_name()
        job=s.get('job_display') or {}
        if name:
            orbit_caption(tr('Druckauftrag','Print job'),28,290,17,COLORS[2],410)
            title=job.get('title') or name
            version=job.get('version')
            if version:title+=' · v'+str(version)
            text(title,28,307,23,FG,'left',418,True)
            hit_regions.append((16,279,448,73))
            facts=[]
            for label,k in ((tr('Düse','Nozzle'),'nozzle_mm'),(tr('Schicht','Layer'),'layer_mm'),(tr('Material','Material'),'material')):
                val=job.get(k)
                if val:
                    val=str(val)
                    if k.endswith('_mm'):val=(val if EN else val.replace('.',','))+' mm'
                    facts.append((label,val))
            if facts:
                w=430//len(facts)
                for i,(label,val) in enumerate(facts):
                    x=28+i*w
                    box(x,320,w-10,3,COLORS[1])
                    orbit_caption(label,x,331,15,COLORS[1],w-10)
                    orbit_caption(val,x,348,22,COLORS[3],w-10)
        orbit_caption(display,28,374,38,COLORS[3],202)
        remaining=s.get('remaining')
        if remaining is not None:
            orbit_caption(tr('Restzeit','Remaining'),452,360,16,COLORS[1],210,'right')
            orbit_caption(timefmt(remaining),452,380,23,COLORS[1],210,'right')
        if v is not None:
            console_meter(16,399,448,12,v/100,COLORS[2])
        # Preserve the existing logical action hitboxes. The image toggle
        # says what the next touch will open, not a redundant generic label.
        for caption,rect,pen,corners in (
            (tr('Kamera','Camera') if image_mode=='model' else tr('Modell','Model'),(22,420,212,42),COLORS[1],(21,0,0,21)) if s.get('camera') else (tr('Vorschau','Preview'),(22,420,212,42),COLORS[1] if print_key is not None else TRACK,(21,0,0,21)),
            (tr('Aktionen','Actions'),(246,420,212,42),COLORS[2],(0,21,21,0))):
            x,y,w,h=rect
            if pen!=TRACK:hit_regions.append(rect);button_surfaces[rect]=pen
            console_block(*rect,pen,corners)
            orbit_caption(caption,x+w//2,y+h//2,24,o.INK,w-14,'center')

    @staticmethod
    @content_draw
    def scene():
        if room_picker:room_picker_screen()
        elif confirmation:confirm_screen()
        elif page==0 and view!=1:music()
        elif page==1 and view==3:
            hints=(state[1] or {}).get('diagnostics') or []
            start=min(max(0,len(hints)-1),room_offset)
            for i,hint in enumerate(hints[start:start+4]):
                y=94+i*75;box(16,y,448,3,COLORS[3])
                title_lines(hint.get('en' if EN else 'de',''),240,y+35,20,FG,426)
            if start>0:btn(tr('Vorherige','Previous'),16,402,212,30)
            if start+4<len(hints):btn(tr('Weitere','More'),252,402,212,30)
            btn(tr('Zurück','Back'),115,438,250,30)
        elif page==1 and (room_grid() or not room_devices()):
            if state[1] is None:text(tr('Raumdaten werden geladen','Loading room data'),240,240,28,FG,'center')
            else:OrbitPresentation.room_list()
        elif page==2 and view==0:OrbitPresentation.print_monitor()
        elif page==2 and view==3:OrbitPresentation.filename_screen()
        elif page==2 and view==1:
            OrbitPresentation.image_frame(6,76,468,300,COLORS[2],COLORS[1])
            if print_key is not None:jpeg_native(print_path,ORBIT_X+(ORBIT_W-320)//2,88)
            btn(tr('Zurück','Back'),115,420,250,42)
        elif page==2 and view==2:
            for i,k in enumerate((state[2] or {}).get('actions',[])[:3]):
                btn({'pause':tr('Druck pausieren','Pause print'),'resume':tr('Fortsetzen','Resume'),'cancel':tr('Druck abbrechen','Cancel print')}.get(k,k),65,125+i*75,350,55,COLORS[2])
            btn(tr('Zurück','Back'),115,420,250,42)
        elif page==4:av_screen()
        elif page==3 and view==1:
            for i,p in enumerate((state[3] or {}).get('presets',[])[:8]):btn(p['name'],30+(i%2)*220,105+(i//2)*72,200,58,COLORS[3],selected=rack_theme and preset==i+1,indicator=rack_theme)
            btn(tr('Manuell','Manual'),115,420,250,42)
        else:ring_region();ring_actions()
        notice=current_notice()
        if notice:notice_panel(*notice,rect=(16,76,448,60))

def render():
    global _theme_spec,theme_render_error
    try:
        _render()
    except Exception as exc:
        if not (slate_theme and not rack_theme):raise
        # Never strand the user on the boot logo if a native SLATE draw
        # fails. Keep the requested theme on the Master unchanged.
        print('CURNT console render:',type(exc).__name__,str(exc))
        failed=_theme_spec
        apply_visual_theme(None)
        _theme_spec=failed;theme_render_error=True
        gc.collect()
        _render()

velvet_full_drawn=False

def _render():
    global dirty,last_local_tick,orbit_frame_key,orbit_player_key,orbit_print_key,orbit_room_key,orbit_art_failed,velvet_full_drawn
    dirty=False;hit_regions.clear();button_surfaces.clear()
    if asleep:return
    if booting:splash();return
    if console_theme:
        started=now();orbit_art_failed=False;o=OrbitPresentation
        player_key=o.player_body_key()
        full_scene=bool(velvet_theme and player_key)
        if full_scene:
            key=o.shell_state(False)
            if velvet_full_drawn and key==orbit_frame_key and player_key==orbit_player_key:
                o.player_controls()
                flush_regions([(18,344,444,78)])
            else:
                # JPEG decoder paints the whole display (no reliance on its
                # clip semantics). The top fades under the header and the
                # bottom exactly into the same opaque black as the key bank.
                slate_bg()
                if player_key[0]=='full_cover' and player_key[1] and not jpeg_native(cover_path,0,0):slate_bg()
                SlatePresentation.head(key,overlay=True)
                slate_bg(0,VELVET_BANK[1],480,480-VELVET_BANK[1])
                velvet_full_drawn=True;velvet_bank_draw()
                for i,app in enumerate([-1]+list(key[0])):SlatePresentation.nav_cell(i,app,key[6])
                o.scene()
                presto.update()
            velvet_full_drawn=True;orbit_frame_key=key
            orbit_player_key=None if orbit_art_failed else player_key
            orbit_print_key=None;orbit_room_key=None;last_local_tick=now()//1000;return
        if velvet_full_drawn:
            # Returning to HOME/another app or a different layout clears
            # album pixels at the edges as well as the persistent shell.
            orbit_frame_key=None;velvet_full_drawn=False
        damage=o.sync_shell(page<0)
        print_scene=o.print_body_key();room_key=o.room_list_key()
        if damage is not None and player_key is not None and player_key==orbit_player_key:
            # Progress, volume, and play-state changes need no JPEG decode
            # or title rasterization. Re-register only the actual controls.
            o.player_controls()
            area=orbit_rect(0,372 if rack_theme else 376,480,108 if rack_theme else 104)
            x,y,w,h=area;body=[(x,y,w,min(h,ORBIT_BOTTOM-y))]
        elif damage is not None and print_scene is not None and print_scene==orbit_print_key:
            # Keep the existing thumbnail, update status/job/metrics/buttons.
            top=orbit_rect(216,94,240,178) if rack_theme else orbit_rect(0,76,480,50);bottom=orbit_rect(0,279,480,201)
            x,y,w,h=bottom;bottom=(x,y,w,min(h,ORBIT_BOTTOM-y))
            for rect in ((bottom,) if rack_theme else (top,bottom)):box(*rect,BG)
            o.print_monitor(True);body=[top,bottom]
        elif damage is not None and room_key is not None and orbit_room_key is not None and room_key[0]==orbit_room_key[0]:
            body=[]
            for rect in o.room_list(orbit_room_key,room_key):
                x,y,w,h=orbit_rect(*rect);body.append((x,y,w,min(h,ORBIT_BOTTOM-y)))
        else:
            box(ORBIT_X,ORBIT_Y,ORBIT_W,ORBIT_BOTTOM-ORBIT_Y,BG)
            if page<0 and not room_picker:o.home_content()
            else:o.scene()
            body=[(ORBIT_X,ORBIT_Y,ORBIT_W,ORBIT_BOTTOM-ORBIT_Y)]
        orbit_player_key=None if orbit_art_failed else player_key;orbit_print_key=None if orbit_art_failed else print_scene;orbit_room_key=room_key
        drawn=now()
        if damage is None:presto.update();count='full'
        else:count=flush_regions(damage+body)
        elapsed=age(started)
        if elapsed>=100:print('CURNT console page',page,'draw ms',time.ticks_diff(drawn,started),'display ms',age(drawn),'regions',count)
        last_local_tick=now()//1000;return
    velvet_full_drawn=False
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
        for i,p in enumerate((state[3] or {}).get('presets',[])[:8]):btn(p['name'],30+(i%2)*220,105+(i//2)*72,200,58,COLORS[3],selected=rack_theme and preset==i+1,indicator=rack_theme)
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
    global home_climate_sample,home_climate_fetch
    rid=control_room_id() if p==1 else config.get('room_id','');pi=printer_index
    if p<0 or not config_ok or not app_enabled(p):return
    if p==1 and separate_home_read():
        rid=config.get('room_id','')
        home_climate_fetch=(rid,now())
        try:
            data=await background_read(read,1,rid,pi)
            if config.get('room_id','')==rid and app_enabled(1) and data.get('_room_id')==rid:
                home_climate_sample=(rid,data.get('room_status') or {})
                if page<0:request_render()
        except BackgroundInterrupted:
            home_climate_fetch=None
        except Exception as exc:
            print('CURNT home climate:',type(exc).__name__)
        return
    was_pending=fetch_pending if p==page else False
    if p==page:fetch_pending=False
    previous_fetch=last_fetch[p];last_fetch[p]=now()
    try:
        previous=state[p];previous_status=status;previous_intent=intent;previous_takeover=takeover_at;previous_volume=volume_intent;previous_player=player_intent
        first=previous is None
        if p==2 and 'printers' in config:data=await background_read(read,p,rid,pi,config['printers'])
        else:data=await background_read(read,p,rid,pi)
        if not app_enabled(p) or (p==1 and rid!=control_room_id()) or (p==2 and pi!=printer_index) or (p==4 and rid!=config.get('room_id','')):return
        state[p]=data;received[p]=now()
        if p==1 and rid==config.get('room_id') and data.get('_room_id')==rid:home_climate_sample=(rid,data.get('room_status') or {})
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
        if console_theme:
            # Cancelled read did not invalidate the last completed sample.
            last_fetch[p]=previous_fetch
            if p==page:fetch_pending=was_pending or previous_fetch is None
        else:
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
    elif console_theme and page<0 and p==1 and previous!=state[p]:request_render()


def select(p,choose_music=False):
    global room_picker,agenda_offset,room_adjust,comfort_direct
    global page,prior_page,view,status,preview,room_index,fetch_pending,highlighted,led_started,led_phase,led_app,reveal_at,room_detail,room_selected,room_offset,active_known
    if p!=page:
        if console_theme:interrupt_background()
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
    page=p
    if not console_theme:leds(True)
    led_ms=age(started);view=0;status='';preview=None;room_index=0;room_selected=None;room_detail=False;room_offset=0;fetch_pending=p>=0 and (state[p] is None or last_fetch[p] is None or age(last_fetch[p])>=(2000 if p==0 else REFRESH_MS[p]) or not console_theme and p!=0);highlighted=-1
    if p==0 and choose_music:
        comfort_direct=False;view=2;media_open(None)
    render()
    ui_ms=age(started)
    if console_theme:
        led_at=now();leds(True);led_ms=age(led_at)
    print("CURNT app",p,"LED ms",led_ms,"render total ms",ui_ms)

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
    global pending,pending_at,status,action_notice
    if not room_switching and pending is None and not command_busy and wlan.isconnected() and config_ok and network_ready:
        pending=(path,payload,page);pending_at=now()
        if console_theme or path=='music/command' and payload.get('action') in ('next','previous','play','pause'):interrupt_background()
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
        if console_theme:interrupt_background()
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
    if console_theme and (page in (0,1) or slate_theme and page==3):
        left,span=(TIMER_SLIDER[0],TIMER_SLIDER[2]) if rack_theme and page==3 else (28,424)
        v=max(0,min(100,round((x-left)*100/span)));a=v*2.7
    else:
        dy=y-(room_ring()[1] if page==1 else CY)
        if console_theme:dy*=ORBIT_SY/ORBIT_SX
        a=(math.degrees(math.atan2(dy,x-CX))-135)%360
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
    if room_picker or confirmation or page<0 or page in (2,4) or (page==1 and view==3) or (page==0 and ((state[0] or {}).get('raumfeld_job')=='pending' or media_start is not None or media_start_error is not None or view!=1 or not own_music() or not (state[0] or {}).get('can_volume'))):return False
    if page==1 and (room_grid() or active_device()[1].get('mode')!='value' or not active_device()[1].get('available')):return False
    if page==3 and (view!=0 or (state[3] or {}).get('status') in ('running','firing','alarm')):return False
    if rack_theme and page==3:
        a,b,w,h=TIMER_SLIDER
        return a-6<=x<=a+w+6 and b-12<=y<=b+h+12
    if console_theme and (page in (0,1) or slate_theme and page==3):return 16<=x<=464 and 260<=y<=325
    cy=room_ring()[1] if page==1 else CY;radius=room_ring()[0] if page==1 else R
    dy=y-cy
    if console_theme:dy*=ORBIT_SY/ORBIT_SX
    rr=(x-CX)**2+dy**2;angle=(math.degrees(math.atan2(dy,x-CX))-135)%360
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
            if console_theme:interrupt_background()
    preview=None


def browse():
    global view,comfort_direct
    comfort_direct=False;view=2;media_open(None);render()


def orbit_frame_target(x,y):
    if slate_theme:
        if 10<=x<146 and 8<=y<70:return -1
        if 152<=x<470 and 8<=y<70 and (room_picker or room_header_available()):return 'room'
        for i,app in enumerate([-1]+console_menu_apps()):
            a,b,w,h=SlatePresentation.nav_rect(i)
            if a<=x<a+w and b<=y<b+h:return app
        return None
    if 10<=x<142 and 8<=y<72:return -1
    if 146<=x<470 and 8<=y<40 and (room_picker or room_header_available()):return 'room'
    if 10<=x<114 and 76<=y<418:
        app=quadrant(x,y)
        if app>=0:return app
    return None

def orbit_content_point(x,y):
    return round((x-ORBIT_X)/ORBIT_SX),round((y-ORBIT_Y)/ORBIT_SY+76)

def orbit_frame_tap(target):
    global room_picker,room_pick_offset,confirmation
    if room_switching:return
    if target=='room':
        if room_picker:room_picker=False;render()
        elif room_header_available():room_picker=True;room_pick_offset=0;render()
    elif isinstance(target,int):
        # An already selected top-level app is a no-op; nested views still
        # return to their app root. Never submit an unconfirmed action.
        if target==page and view==0 and not room_picker and not confirmation:return
        confirmation=None;select(target)

def tap(x,y):
    global agenda_offset,av_selected,av_source_offset
    global room_picker,room_switching,room_pick_offset,last_settings,room_override,timer_room,fetch_pending,intent
    global view,timer_unit,preset,timer_seconds,confirmation,image_mode,print_art_pending,print_name_offset,media_offset,media_pending,media_category,media_show,room_detail,room_selected,room_offset,media_return_offset,media_error,status,media_start,media_start_ack,media_start_error
    if page<0 and not room_picker:
        if av_in_center() and not console_theme and (x-240)**2+(y-240)**2<64**2:select(4);return
        i=quadrant(x,y)
        if i>=0:
            if slate_theme and i==0 and not own_music(state[0] or {}):select(i,True)
            else:select(i)
        elif console_theme and not slate_theme and app_enabled(0) and 130<=x<368 and 204<=y<248:
            s=state[0] or {};select(0,not (own_music(s) and s.get("title")))
        return
    if confirmation:
        if button_at(x,y) is not None:
            c=confirmation;confirmation=None
            if x>=240:queue(c[1],c[2])
            render()
        return
    if console_theme and current_notice() and 76<=y<136:return
    if not console_theme and x<home_width() and y<67:select(-1);return
    if room_picker:
        if room_switching:return
        if y>=420:room_picker=False;render();return
        top,step=(112,48) if console_theme else (82,54)
        i=room_pick_offset+(y-top)//step
        choices=room_choices(page)
        if top<=y<top+6*step and 0<=i<len(choices) and (not console_theme or button_at(x,y) is not None):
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
    if not console_theme and room_header_available() and x>=home_width() and y<66:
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
            if gfx.contains((30,365,204,58),x,y) and media_start_retry:
                payload,label,target,scope=media_start_retry
                if target==config.get('music_target') and scope==(state[0] or {}).get('account_scope'):begin_media_start(payload,label);render()
            elif gfx.contains((246,365,204,58),x,y):media_start_error=None;view=2;render()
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
                    if velvet_sleep_bank() or velvet_sleep_options():
                        rect_fn=velvet_sleep_rect if velvet_sleep_bank() else velvet_sleep_option_rect
                        i=next((i for i in range(len(media_items)) if gfx.contains(rect_fn(i),x,y)),-1)
                    else:i=(media_offset+y-MEDIA_TOP)//MEDIA_ROW
                    if 0<=i<len(media_items):
                        item=media_items[i]
                        if media_category in COMFORT_CATS:comfort_click(item)
                        elif media_category=='football' and item.get('available') is not True:
                            media_pending=True;status=tr('Reportage noch nicht verfügbar','Report not live yet')
                        elif item.get('media_type')=='show' and (state[0] or {}).get('podcast_mode')!='latest':
                            media_return_offset=media_offset;media_open('episodes',item['id'],item.get('name','Podcast'))
                        elif begin_media_start({'action':'play_media','category':media_category,'show':media_show,'value':item['id'],'source':config.get('music_target',''),'expected_account_scope':(state[0] or {}).get('account_scope'),'scoped':True},item.get('name') or item.get('title')):
                            pass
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
            if rack_theme and not takeover_available():
                if gfx.contains((28,247,424,62),x,y):browse()
                return
            if gfx.contains((48,180 if takeover_available() else 220,384,76),x,y):browse()
            elif takeover_available() and gfx.contains((48,280,384,76),x,y):music_command('takeover')
            return
        if radio_heart_rect() in hit_regions and gfx.contains(radio_heart_rect(),x,y):comfort_enter('radio_find',True);return
        if player_touch_index(button_at(x,y)) is not None:
            i=player_touch_index(button_at(x,y))
            if i==0:change_view(1)
            elif i==1:music_command('previous')
            elif i==2:music_command('toggle')
            elif i==3:music_command('next')
            else:browse()
        return
    if page==1:
        if console_theme and view==3:
            if button_at(x,y) is not None:
                if y>=438:view=0;room_offset=0
                elif x<240:room_offset=max(0,room_offset-4)
                else:room_offset+=4
                render()
            return
        if console_theme and view==0 and 440<=y<=468 and (state[1] or {}).get('diagnostics') and (room_grid() or not room_devices()):
            view=3;room_offset=0;render();return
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
                    climate_steps=rack_climate_controls(kind,dev,rect)
                    if climate_steps:
                        for index,step_rect in enumerate(climate_steps):
                            if gfx.contains(step_rect,x,y):
                                rack_climate_step(kind,dev,-1 if index==0 else 1);return
                    if room_is_toggle(dev) or (room_has_switch(kind,dev) and (gfx.contains(rack_room_switch_rect((bx,by,w,h),velvet_theme and rack_power_kind(kind) and (i==0 or not rack_power_kind(ds[start+i-1][0]))),x,y) if rack_theme else x>=bx+w-128 if lumen_theme else y>=by+(max(30,h-54) if console_theme else h-54))):
                        # Send the explicit desired state to the exact card entity.
                        if dev.get('state') in ('on','off'):
                            room_command_for(kind,dev,'off' if dev['state']=='on' else 'on')
                    else:room_selected=dev.get('id');room_detail=True;render()
                    return
            return
        kind,dev=active_device();mode=dev.get('mode')
        if (room_detail or len(room_devices())>1 or room_has_switch(kind,dev)) and gfx.contains(room_back_rect(dev),x,y):
            room_selected=None;room_detail=False;render();return
        if mode!='value' and dev.get('toggle') and 124<=x<=356 and 204<=y<=286:room_command('off' if dev.get('state')=='on' else 'on')
        else:
            for action,rect in room_action_rects(dev):
                if gfx.contains(rect,x,y) and button_at(x,y) is not None:room_command(action);break

    elif page==2:
        s=state[2] or {}
        if view==3 and console_theme:
            if button_at(x,y) is not None:
                if y>=420:view=0
                elif x<240:print_name_offset=max(0,print_name_offset-9)
                else:print_name_offset+=9
                render()
            return
        if view==0 and console_theme and (216<=x<=460 and 122<=y<=264 if rack_theme else 16<=x<=464 and 279<=y<=352) and OrbitPresentation.print_name():
            print_name_offset=0;view=3;render();return
        if view==1:
            if button_at(x,y) is not None:view=0;render()
            return
        if view==2:
            if y>=420 and button_at(x,y) is not None:view=0;render();return
            i=(y-125)//75;actions=s.get('actions',[])[:3]
            if button_at(x,y) is not None and 0<=i<len(actions) and actions[i] in ('pause','resume','cancel'):
                queue('print/prepare',{'printer':s['_printer_id'],'action':actions[i],'target':s.get('job_id'),'state':s.get('state')})
        elif y>=420 and button_at(x,y) is not None:
            if x<240:
                if console_theme and not s.get('camera'):
                    if print_key is not None:view=1;render()
                else:image_mode='camera' if image_mode=='model' else 'model';print_art_pending=True
            else:view=2;render()
        elif (console_theme and 16<=x<=464 and 126<=y<279 and print_key is not None) or (not console_theme and (x-240)**2+(y-240)**2<80**2):view=1;render()
    elif page==3:
        s=state[3] or {};active=s.get('status') in ('running','alarm','firing')
        if view==1:
            i=((y-105)//72)*2+(x//240);ps=s.get('presets',[])
            if y>=420 and button_at(x,y) is not None:preset=0;timer_seconds=int(s.get('manual_seconds',300));view=0
            elif 105<=y<393 and button_at(x,y) is not None and 0<=i<len(ps):preset=i+1;timer_seconds=ps[i]['seconds'];view=0
            render();return
        if not active and rack_theme and any(gfx.contains(rack_timer_unit_rect(i),x,y) for i in range(3)):
            timer_unit=next(i for i in range(3) if gfx.contains(rack_timer_unit_rect(i),x,y));render()
        elif not active and not rack_theme and 366<=y<412 and button_at(x,y) is not None:timer_unit=min(2,max(0,(x-16)//152));render()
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
    global settings_revision,art_retry_at,held_track,held_since,printer_index,home_climate_sample,home_climate_fetch
    old=config;old_control_room=control_room_id();music_data=data.pop('music_state',None)
    revision=data.pop('revision','');unchanged=data.pop('unchanged',False)
    if unchanged:
        if not settings_revision or revision!=settings_revision:raise ValueError('Settings revision mismatch')
        data=dict(old,**data)
    settings_revision=revision;config=data
    apply_visual_theme(data.get('visual_theme'))
    if room_override is not None and not any(r.get('id')==room_override for r in data.get('rooms',[])):room_override=None
    # Keep a removed timer choice invalid (rather than silently redirecting a gong).
    if room_picker and page in (1,3):
        room_pick_offset=max(0,min(room_pick_offset,len(room_choices(page))-6))
        if len(room_choices(page))<=1 and not (page==3 and timer_room):room_picker=False
    if 'default_room_id' in data:
        room_api.requested_room='' if data.get('room_id')==data.get('default_room_id') else data.get('room_id','')
    if room_switching:
        if console_theme and page<0 and old.get('room_id')!=data.get('room_id'):room_override=None
        room_switching=False;room_picker=False;view=0;request_render()
    if old.get('room_id')!=data.get('room_id'):
        home_climate_sample=None;home_climate_fetch=None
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
        if ((page==0 and view!=2) or (console_theme and page<0 and not room_picker)) and (music_changed(prior_music,music_data,volume_intent is not None and prior_volume is volume_intent) or prior_takeover!=takeover_at or prior_volume!=volume_intent or prior_player!=player_intent):request_render()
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
    if not asleep and (not console_theme or old.get('brightness')!=brightness):gfx.apply_brightness(presto,brightness)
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
    elif old!=data and (not console_theme or any(old.get(k)!=data.get(k) for k in set(old)|set(data) if k!='idle')):request_render()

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
    if console_theme and page>=0 and app_enabled(page) and fetch_pending:return page
    if volume_intent is not None and volume_ack is not None and app_enabled(0) and (last_fetch[0] is None or age(last_fetch[0])>=1000):return 0
    if page==0 and app_enabled(0) and last_fetch[0] is None:return 0
    if music_end_window():
        return 0 if last_fetch[0] is None or age(last_fetch[0])>=1000 else None
    if app_enabled(1) and separate_home_read() and (home_climate_fetch is None or home_climate_fetch[0]!=config.get('room_id','') or age(home_climate_fetch[1])>=BACKGROUND_MS[1]):return 1
    candidates=[]
    for i in range(5):
        if not app_enabled(i):continue
        music_pending=i==0 and (volume_intent is not None or player_intent is not None or media_start is not None or takeover_at is not None or (state[0] or {}).get('raumfeld_job')=='pending')
        if i!=page and not (music_pending or (i==1 and (intent is not None or (console_theme and page<0 and not room_picker and config.get('room_id')==control_room_id())))):continue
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
    global player_ack,media_start,media_start_ack,media_start_error,room_switching,action_notice,room_followup,settings_revision,art_retry_at,print_image_revision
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
    if not network_ready or (age(last_settings)>=10000 and pending is None and volume_pending is None and not (console_theme and room_adjust is not None) and not ui_busy and (room_switching or not (page==0 and view==2 and media_pending)) and (room_switching or age(last_settings)>=20000 or (page==0 and (state[0] or {}).get('audio_source')=='radio') or not (music_end_window() or visible_art_due()))):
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
        media_write=path=='music/command' and payload.get('action') in MEDIA_START_ACTIONS
        # On touch release, the input loop may not yet have painted its dirty
        # frame. Complete that render before entering any network operation.
        if dirty and requested_page==page and not asleep:render()
        started=now()
        if console_theme and pending_at is not None:print('CURNT command queue ms',age(pending_at))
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
                media_start=media_start[:6]+(now(),)+media_start[7:]
                if len(media_start)>7:media_start=media_start[:11]+(result.get('confirmed') is True,)+media_start[12:]
            if path=='music/command' and payload.get('action') in ('shuffle','repeat') and result.get('accepted') is not True:raise ValueError('Command not accepted')
            if not media_write and path=='music/command' and payload.get('action','').startswith(('series_','radio_add_','sleep_','bookmark_')):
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
                if isinstance(exc,OSError) or ('Media not accepted' not in str(exc) and 'Playback target changed' not in str(exc) and not any('HTTP '+str(code) in str(exc) for code in (400,401,403,404,409,429))):
                    # A lost HTTP acknowledgement does not prove a failed write.
                    # Observe exact station ID and room, without resending Play.
                    media_start=media_start[:6]+(now(),)+media_start[7:];media_start_ack=now()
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
    if page<0 and not room_picker and not booting and splash_anim is None and reveal_at is None and age(last_touch)>=3000 and age(last_ota)>=15000 and not ui_busy:
        last_ota=now()
        try:
            old=curnt_ota.read_json(curnt_ota.RESULT) if curnt_ota.exists(curnt_ota.RESULT) else {}
            path='update/check?version='+VERSION+'&job='+old.get('job','')+'&result='+old.get('result','')
            available=await background_read(get,path) if console_theme else await get(path)
            if available.get('available') and page<0 and not ui_busy and age(last_touch)>=3000:curnt_ota.poll(VERSION,progress)
        except BackgroundInterrupted:return
        except Exception as exc:print('CURNT OTA:',type(exc).__name__,str(exc))
        return
    expire_held_track()
    if not config_ok:return
    if asleep:return  # settings activity checks above remain active
    if ui_busy or console_theme and (room_adjust is not None or volume_pending is not None):return  # reserve the short local-write window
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
            started=now();size=artwork_size(mode);data=await background_read(fetch_artwork,'music/cover?size='+size)
            # Keep completed artwork while a finger is down; do not download
            # it twice just because a tap overlaps the end of the read.
            while ui_busy and pending is None and not asleep:await asyncio.sleep_ms(12)
            if pending is not None or asleep:
                art_pending=True;return  # newer command/state takes precedence
            if data.get('cover_reference')==s.get('cover_reference')==(state[0] or {}).get('cover_reference') and mode==config.get('display_mode','full_cover') and size==artwork_size(mode) and own_music() and s.get('source')==(state[0] or {}).get('source'):
                if mode=='text' or save_jpeg(data,cover_path):
                    held_track=None;held_since=None
                    cover_key=(s.get('cover_reference'),mode)
                    time_patch_key=None
                    if size=='presto_full':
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
            if pid==(state[2] or {}).get('_printer_id') and mode==image_mode:
                print_key=(pid,s.get('job_id'),mode) if save_jpeg(data,print_path) else None
                print_image_revision+=1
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
    down=False;drag=False;sx=sy=lx=ly=0;gesture=False;swiped=False;scrolling=False;scroll_origin=0;last_reveal_frame=-1;frame_touch=False;frame_target=None;frame_last=None
    try:
        while True:
            presto.touch_poll();x,y,touched=presto.touch_a;ui_busy=touched or down
            orbit_shell=console_theme and not booting and not asleep and not swallow
            orbit_active=orbit_shell and (page>=0 or room_picker)
            if orbit_shell and touched and not down:
                interrupt_background()
                target=orbit_frame_target(x,y)
                if (orbit_active and not (ORBIT_X<=x<470 and ORBIT_Y<=y<ORBIT_BOTTOM)) or target is not None:
                    frame_touch=True;frame_target=target;frame_last=target
            if frame_touch:
                last_touch=now();reset_home_idle()
                if touched:
                    frame_last=orbit_frame_target(x,y)
                    focus=frame_last if isinstance(frame_last,int) and frame_last>=0 and frame_last==frame_target else -1
                    if highlighted!=focus:highlighted=focus;OrbitPresentation.highlight()
                    down=True;await asyncio.sleep_ms(12);continue
                highlighted=-1
                if frame_target is not None and frame_target==frame_last:orbit_frame_tap(frame_target)
                OrbitPresentation.highlight()
                frame_touch=False;frame_target=None;frame_last=None;down=False;ui_busy=False;await asyncio.sleep_ms(12);continue
            if orbit_active:x,y=orbit_content_point(x,y)
            if boot_animation_requested and not booting:boot_animation_requested=False
            if boot_animation_requested and booting and wlan.isconnected() and network_ready and not touched and not down:
                boot_animation_requested=False;booting=False;dirty=False
                if velvet_theme or slate_theme and not rack_theme:
                    # Do not leave a partially painted transition frame.
                    # SLATE starts directly with the complete console.
                    gc.collect();render()
                else:
                    try:
                        boot_logo_effect()
                    except Exception as exc:print('CURNT logo effect:',exc)
                    menu()
                curnt_ota.healthy()
            if touched:
                reset_home_idle();last_touch=now()
                if asleep:wake();swallow=True;drag=False;gesture=False
                if booting:
                    if not down and offline_choice and y>=438 and 120<=x<=360 and not curnt_ota.exists(curnt_ota.JOURNAL):booting=False;render()
                    swallow=True
                if not swallow:
                    if not down:
                        sx=lx=x;sy=ly=y;swiped=False;scrolling=False;scroll_origin=media_offset;drag=button_at(x,y) is None and ring_hit(x,y)
                        gesture=not console_theme and page>=0 and x<home_width() and y<67 and not confirmation and not room_switching
                        if gesture:select(-1);reveal_at=None
                        if drag:adjust(x,y)
                        elif not gesture and (page>=0 or room_picker):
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
                    if page<0 and not room_picker and (gesture or not drag):
                        q=home_target(sx,sy,x,y) if gesture else quadrant(x,y)
                        if q!=highlighted:
                            old=highlighted;highlighted=q;menu_highlight(old,q)
                    lx=x;ly=y
            elif down:
                released=pressed_rect;pressed_rect=None;press_feedback(released,False)
                
                if swallow:swallow=False
                elif scrolling:
                    media_offset=max(0,min(media_max(),scroll_origin+sy-ly));media_release_render()
                elif drag:
                    release_ring()
                    if page in (0,3) or console_theme and page==1:ring_region(True)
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
                if page<0 and not room_picker and highlighted>=0:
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
