#!/usr/bin/env python3
"""Render the production app functions using a Pillow graphics API adapter.
Not a PicoVector emulator: font metrics and anti-aliasing are approximations.
No network, no device writes. Screens are synthetic data fixtures.
"""
import ast,sys,types,time,math,os
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageChops
ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'presto_badgeware';ASSETS=APP/'curnt_presto_assets'
sys.path.insert(0,str(APP))
class Display:
 def __init__(self):self.im=Image.new('RGB',(480,480));self.pen=(0,0,0);self.clip=None
 def get_bounds(self):return (480,480)
 def create_pen(self,*a):return a
 def set_pen(self,p):self.pen=p
 def paint(self,fn):
  if self.clip:
   layer=self.im.copy();fn(ImageDraw.Draw(layer));x,y,w,h=self.clip;self.im.paste(layer.crop((x,y,x+w,y+h)),(x,y))
  else:fn(ImageDraw.Draw(self.im))
 def rectangle(self,x,y,w,h):
  if w>0 and h>0:self.paint(lambda p:p.rectangle((x,y,x+w-1,y+h-1),fill=self.pen))
 def clear(self):self.rectangle(0,0,480,480)
 def set_clip(self,*a):self.clip=a
 def remove_clip(self):self.clip=None
class Presto:
 def __init__(self,**kw):self.display=Display();self.updates=[]
 def auto_ambient_leds(self,*a):pass
 def update(self):self.updates.append(('full',))
 def partial_update(self,*a):self.updates.append(a)
 def set_backlight(self,*a):pass
 def set_led_rgb(self,i,*rgb):self.updates.append(('led',i,rgb))
class PNG:
 def __init__(self,d):self.d=d
 def open_file(self,p):self.p=ASSETS/Path(p).name
 def decode(self,x,y):
  im=Image.open(self.p).convert('RGBA');self.d.im.paste(im,(x,y),im)
class Polygon:
 def path(self,*pts):
  if getattr(self,'shape',(None,))[0]=='paths':self.shape[1].append(pts)
  else:self.shape=('paths',[pts])
 def rectangle(self,x,y,w,h,corners=(0,0,0,0),stroke=0):self.shape=('rect',(x,y,w,h,corners,stroke))
 def circle(self,*a):self.shape=('circle',a)
 def arc(self,*a):self.shape=('arc',a)
class Transform:
 def __init__(self):self.sx=self.sy=1
 def scale(self,sx,sy):self.sx*=sx;self.sy*=sy
class Vector:
 def __init__(self,d):self.d=d;self.size=24;self.missing=set();self.bounds=[];self.transform=Transform()
 def set_transform(self,t):self.transform=t
 def set_antialiasing(self,*a):pass
 def set_font(self,p,size):self.size=size;return True
 def set_font_size(self,n):self.size=n
 def font(self):return ImageFont.truetype('/usr/share/fonts/truetype/artifacts/lato/Lato_400Regular.ttf',self.size)
 def measure_text(self,s,x,y):
  a,b,c,d=self.font().getbbox(s,anchor='ls');return a,b,c-a,d-b
 def text(self,s,x,y):
  # The device's font placement differs from Pillow. Approximate the observed
  # vertical offset in rc25 hardware photos; retain the production text layout.
  y-=round(self.size*.42);font=self.font();a,b,c,d=font.getbbox(s,anchor='ls')
  self.bounds.append((s,(x+a,y+b,x+c,y+d),self.d.clip))
  self.d.paint(lambda p:p.text((x,y),s,font=font,fill=self.d.pen,anchor='ls'))
 def draw(self,q):
  k,a=q.shape;pen=self.d.pen
  if k=='paths' and (self.transform.sx!=1 or self.transform.sy!=1):
   paths=[[(x*self.transform.sx,y*self.transform.sy) for x,y in pts] for pts in a]
   xs=[x for pts in paths for x,y in pts];ys=[y for pts in paths for x,y in pts]
   l=math.floor(min(xs))-2;t=math.floor(min(ys))-2;r=math.ceil(max(xs))+3;b=math.ceil(max(ys))+3
   mask=Image.new('L',((r-l)*4,(b-t)*4));draw=ImageDraw.Draw(mask)
   # Match the native even-odd polygon fill, including outline holes.
   mask=Image.new('1',mask.size)
   for pts in paths:
    layer=Image.new('1',mask.size);ImageDraw.Draw(layer).polygon([((x-l)*4,(y-t)*4) for x,y in pts],fill=1)
    mask=ImageChops.logical_xor(mask,layer)
   mask=mask.convert('L').resize((r-l,b-t),Image.Resampling.LANCZOS)
   if self.d.clip:
    x,y,w,h=self.d.clip;layer=self.d.im.copy();layer.paste(pen,(l,t,r,b),mask)
    self.d.im.paste(layer.crop((x,y,x+w,y+h)),(x,y))
   else:self.d.im.paste(pen,(l,t,r,b),mask)
   return
  def f(p):
   if k=='paths':
    mask=Image.new('1',(480,480))
    for pts in a:
     layer=Image.new('1',(480,480));ImageDraw.Draw(layer).polygon(pts,fill=1);mask=ImageChops.logical_xor(mask,layer)
    p.bitmap((0,0),mask,fill=pen)
   elif k=='rect':
    x,y,w,h,cs,stroke=a
    pts=[]
    for i,(cx,cy) in enumerate(((x,y),(x+w-1,y),(x+w-1,y+h-1),(x,y+h-1))):
     r=max(0,min(cs[i],w//2,h//2)); ox=cx+(r if i in (0,3) else -r);oy=cy+(r if i in (0,1) else -r)
     for angle in range(180+90*i,271+90*i,5):
      rad=math.radians(angle);pts.append((ox+r*math.cos(rad),oy+r*math.sin(rad)))
    p.polygon(pts,fill=pen if not stroke else None,outline=pen if stroke else None,width=max(1,stroke))
   elif k=='circle':
    x,y,r,*stroke=a;coords=(x-r,y-r,x+r,y+r)
    if stroke:p.ellipse(coords,outline=pen,width=stroke[0])
    else:p.ellipse(coords,fill=pen)
   else:
    x,y,r,lo,hi,w=a;pts=[];n=max(2,int(hi-lo)+1)
    for radius,indices in ((r,range(n)),(max(0,r-w),range(n-1,-1,-1))):
     for i in indices:
      z=math.radians(90-(lo+(hi-lo)*i/(n-1)));pts.append((x+radius*math.cos(z),y+radius*math.sin(z)))
    p.polygon(pts,fill=pen)
  self.d.paint(f)
class WLAN:
 PM_NONE=0
 def __init__(self,*a):pass
 def config(self,**kw):pass
 def isconnected(self):return True
class JPEG:
 def __init__(self,d):self.d=d
 def open_file(self,p):self.p=p
 def decode(self,x,y,scale):
  im=Image.open(self.p).convert('RGB')
  if scale:im=im.resize((im.width//2,im.height//2))
  self.d.im.paste(im,(x,y))
sys.modules['jpegdec']=types.SimpleNamespace(JPEG=JPEG,JPEG_SCALE_HALF=1,JPEG_SCALE_FULL=0)
sys.modules.update(presto=types.SimpleNamespace(Presto=Presto),pngdec=types.SimpleNamespace(PNG=PNG),picovector=types.SimpleNamespace(Polygon=Polygon,PicoVector=Vector,Transform=Transform,ANTIALIAS_FAST=0,ANTIALIAS_BEST=1),network=types.SimpleNamespace(WLAN=WLAN,STA_IF=0))
time.ticks_ms=lambda:int(time.monotonic()*1000);time.ticks_add=lambda a,b:a+b;time.ticks_diff=lambda a,b:a-b
src=ast.parse((APP/'curnt_presto_app.py').read_text());src.body.pop() # omit asyncio.run(run()) only
ns={'__name__':'preview'};exec(compile(src,str(APP/'curnt_presto_app.py'),'exec'),ns)
ns.update(booting=False,config_ok=True,network_ready=True,EN=False,config={'apps':[True]*4,'room_name':'Wohnzimmer','music_target':'Wohnzimmer','display_mode':'cover','room_id':'r','brightness':.5})
def dev(id,name,**kw):return dict(id=id,name=name,available=True,**kw)
room={'_room_id':'r','room_status':{'temperature':18.9,'humidity':55},'categories':[{'kind':'climate','devices':[dev('heat','Heizung Wohnzimmer',mode='value',value=19,min=5,max=30,step=.5,unit='°C')]},{'kind':'light','devices':[dev('dim','Wohnzimmer Ambient',mode='value',value=50,state='off',toggle=True,min=0,max=100,step=1,unit='%'),dev('switch','Wohnzimmerschränke',mode='switch',state='off',toggle=True)]}]}
media={'playing':False,'source':'Pixel 8','media_categories':list(ns['all_media_cats']()),'podcast_mode':'episodes'}
ns['state'][:]=[media,room,{'printer_name':'CORE One','progress':64,'state':'printing','remaining':1810,'actions':['pause','cancel']},{'status':'idle','presets':[{'name':'Tee','seconds':180},{'name':'Kochen','seconds':600}]}]
items=[{'name':n,'id':str(i),'media_type':'playlist'} for i,n in enumerate(['Seven Stars Festival Official Playlist','DreamNChill','DnB Power','Festival2026','Slowstuff','Eine weitere Playlist','Playlist Nummer sieben','Achte Playlist','Neunte Playlist'])]
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/presto-preview');out.mkdir(parents=True,exist_ok=True)
def shot(name,**kw):
 ns.update(**kw);ns['vector'].bounds.clear();ns['render']();ns['d'].im.save(out/(name+'.png'))
 for rect in ns['hit_regions']:
  x,y,w,h=rect;assert w>0 and h>0 and x>=0 and y>=0 and x+w<=480 and y+h<=480,(name,rect)
 for txt,(x,y,xx,yy),clip in ns['vector'].bounds:
  if clip is None:assert x>=-1 and y>=-1 and xx<=481 and yy<=481,(name,txt,(x,y,xx,yy))
import json
theme=json.loads(Path(sys.argv[2]).read_text())
# First paint on a cold SLATE boot: no music, no climate data, no
# pre-warmed vector caches. Retain the exact source rendering path.
from curnt.services.theme_extensions import SLATE
saved_state=ns['state'][:]
ns['state'][:]=[None]*5
ns['apply_visual_theme'](SLATE)
ns.update(page=-1,view=0,booting=False)
ns['presto'].updates.clear()
shot('00-slate-cold-start')
assert ns['presto'].updates==[('full',)],ns['presto'].updates
assert ns['slate_theme'] and not ns['theme_render_error']
# An actual render error must not strand the screen or retry endlessly
# on identical settings. Switching the theme allows a fresh attempt.
old_home=ns['SlatePresentation'].home
def broken_home():
    raise MemoryError('simulated SLATE graphics allocation failure')
ns['SlatePresentation'].home=staticmethod(broken_home)
ns['render']()
assert ns['theme_render_error'] and not ns['slate_theme']
assert ns['current_notice']()[0]=='SLATE nicht darstellbar'
ns['apply_visual_theme'](SLATE)
assert not ns['slate_theme']
ns['SlatePresentation'].home=staticmethod(old_home)
ns['apply_visual_theme'](None)
ns['apply_visual_theme'](SLATE)
assert ns['slate_theme'] and not ns['theme_render_error']
ns['render']()
ns['state'][:]=saved_state[:4]
print('PASS: SLATE cold first render and visible recovery after simulated graphics failure')
ns['apply_visual_theme'](theme)
ns['config']['apps']=[True]*5
# RC28 fixture predates AV. Preserve the 5th state slot.
ns['state'].append({'activities':[]})
shot('01-console',page=-1)
for i,app in enumerate(ns['console_menu_apps']()):
 x,y,w,h=ns['console_menu_rect'](i);assert ns['quadrant'](x+w//2,y+h//2)==app
 assert ns['quadrant'](x+w//2,y+h)==-1
assert ns['quadrant'](160,20)==-1
ns['config']['apps']=[True,False,True,False,True]
shot('01b-console-3-apps',page=-1)
assert ns['console_menu_apps']()==[0,2,4]
for i,app in enumerate(ns['console_menu_apps']()):
 x,y,w,h=ns['console_menu_rect'](i);assert ns['quadrant'](x+w//2,y+h//2)==app
ns['config']['apps']=[False]*5
shot('01c-console-no-apps',page=-1)
assert ns['quadrant'](160,100)==-1
for bits in range(32):
 ns['config']['apps']=[bool(bits&(1<<i)) for i in range(5)]
 allowed=[i for i in range(5) if bits&(1<<i)]
 assert ns['console_menu_apps']()==allowed
 for i in range(5):
  x,y,w,h=ns['console_menu_rect'](i);expected=allowed[i] if i<len(allowed) else -1
  assert ns['quadrant'](x+w//2,y+h//2)==expected
ns['config']['apps']=[True]*5
orig=ns['select'];selected=[];ns['select']=lambda p:selected.append(p)
for i in range(5):
 x,y,w,h=ns['console_menu_rect'](i);ns['tap'](x+w//2,y+h//2)
assert selected==list(range(5))
ns['select']=orig
ns['config']['rooms']=[{'id':'r','name':'Wohnzimmer'},{'id':'e','name':'Esszimmer'}]
ns['state'][4]={'activities':[{'id':'film','name':'Filmabend'},{'id':'rad','name':'Radio'}]}
shot('01d-av',page=4,view=0)
assert ns['home_width']()==142
shot('02-bibliothek',page=0,view=2,media_category=None)
ns['state'][0]['media_categories']=['playlists'];shot('03-kategorien-deaktiviert')
ns['state'][0]['media_categories']=list(ns['all_media_cats']());shot('04-playlists',media_category='playlists',media_items=items,media_offset=0)
shot('05-scroll',media_offset=100)
shot('06-leer',media_items=[],media_pending=False,media_offset=0)
shot('07-laedt',media_pending=True)
shot('08-fehler',media_pending=False,media_error='Master nicht erreichbar')
shot('09-room',page=1,view=0,room_detail=False,room_selected=None)
shot('10-thermostat',room_detail=True,room_selected='heat')
shot('11-dimmer',room_selected='dim')
shot('12-schalter',room_selected='switch')
shot('13-timer',page=3,view=0,room_detail=False)
shot('14-timer-vorlagen',view=1)
shot('15-print',page=2,view=0)
# Exercise a real thumbnail, long filename, preview touch and camera control.
art=Image.new('RGB',(320,240),(85,85,85));d=ImageDraw.Draw(art)
d.polygon(((30,140),(160,35),(285,130),(160,220)),fill=(216,142,64))
d.ellipse((118,94,202,154),fill=(65,65,65))
art.save(out/'print-fixture.jpg')
ns['print_path']=str(out/'print-fixture.jpg')
ns['print_key']=('p',1,'model')
ns['state'][2].update(camera=True,job_name='OneTopBackpanel_Right_v2 (7)_0.4n_0.2mm_PLA_COREONEINDX_3m.bgcode')
from curnt.services.print_job_display import describe
ns['state'][2]['job_display']=describe(ns['state'][2])
shot('15b-print-model')
ns['tap'](240,298)
assert ns['view']==3
shot('15e-print-filename')
ns['tap'](240,441)
assert ns['view']==0
ns['tap'](240,190)
assert ns['view']==1
shot('15c-print-full')
ns['view']=0
ns['state'][2]['camera']=False
shot('15d-print-no-camera')
ns['tap'](120,441)
assert ns['view']==1
ns['print_key']=None
shot('16-print-aktionen',view=2)
shot('17-music-auswahl',page=0,view=0)
ns['state'][0].update(playing=True,source='Wohnzimmer',title='Word Scramble',artist='Zeds Dead, Subtronics, Tape B',duration=178,position=22,cover_reference='fixture',can_volume=True)
# Use the actual Master artwork path with a controlled synthetic cover source.
from unittest.mock import patch
import io,base64
sys.path.insert(0,str(ROOT))
from curnt.services import tufty_cover
art=Image.new('RGB',(480,480));draw=ImageDraw.Draw(art)
for i in range(0,480,12):draw.rectangle((i,0,i+12,480),fill=(i//2,110,210-i//3))
for i in range(8):draw.ellipse((35+i*24,35+i*24,445-i*24,445-i*24),outline=(240,210,120),width=6)
buf=io.BytesIO();art.save(buf,'PNG');raw=buf.getvalue()
class Reply(io.BytesIO):pass
class Opener:
 def open(self,*a,**kw):return Reply(raw)
ns['received'][0]=ns['now']()
ref='https://i.scdn.co/image/'+'a'*40
ns['state'][0]['cover_reference']=ref;ns['cover_path']=str(out/'fixture.jpg')
for mode,size in (('cover','presto_clean'),('text',None),('full_cover','presto_clean'),('contour_large','presto_clean')):
 ns['config']['display_mode']=mode
 if size:
  with patch.object(tufty_cover.urllib.request,'build_opener',return_value=Opener()):jpeg,_=tufty_cover.cover_data(ref,size=size)
  Path(ns['cover_path']).write_bytes(base64.b64decode(jpeg));ns['cover_key']=(ref,mode)
 shot('18-music-'+mode,page=0,view=0)


# Actual player hit rectangle and feedback still use original control geometry.
ns.update(page=0,view=0,pending=None,command_busy=False,player_intent=None,player_ack=None,player_notice=None)
ns['state'][0].update(playing=True,source='Wohnzimmer',track_id='track1')
ns['render']();ns['presto'].updates.clear()
ns['tap'](240,442)
assert ns['pending'][1]['action']=='pause'
assert ns['presto'].updates==[ns['orbit_rect'](204,416,72,52)],ns['presto'].updates
# A native partial update must never cover the physical frame.
for app in range(5):
 ns.update(page=app,view=0,room_picker=False,confirmation=None)
 for i,target in enumerate(ns['console_menu_apps']()):
  x,y,w,h=ns['console_menu_rect'](i);assert ns['orbit_frame_target'](x+w//2,y+h//2)==target
 assert ns['orbit_frame_target'](30,25)==-1
 assert ns['orbit_frame_target'](118,200) is None
# The default timer output is a long label. Test actual frame clipping and
# no header/rail change after a partial timer redraw.
ns.update(page=3,view=0,timer_room='',pending=None,command_busy=False)
ns['config']['timer_rooms']=[{'id':'e','name':'Esszimmer'}]
shot('13b-timer-std-output')
frame=ns['d'].im.copy()
ns['presto'].updates.clear();ns['ring_region'](True)
assert ns['presto'].updates
for x,y,w,h in ns['presto'].updates:assert x>=122 and y>=76 and x+w<=470 and y+h<=450
for r in ((0,0,480,76),(0,76,122,450),(0,450,480,480)):
 assert ImageChops.difference(frame.crop(r),ns['d'].im.crop(r)).getbbox() is None,r
# Inverse touch mapping must preserve the logical controls.
for x,y in [(240,442),(115,420),(75,120),(440,350)]:
 a,b=ns['orbit_xy'](x,y);u,v=ns['orbit_content_point'](a,b);assert abs(u-x)<=1 and abs(v-y)<=1,(x,y,u,v)

# Home uses the same authenticated selection flow as Music, including touch.
ns.update(page=-1,view=0,room_picker=False,room_switching=False,confirmation=None,
          pending=None,command_busy=False,player_intent=None,media_start=None,media_start_error=None,status='')
ns['config'].update(rooms=[{'id':'r','name':'Wohnzimmer'},{'id':'e','name':'Esszimmer'},{'id':'k','name':'Küche'}],default_room_id='r')
# Actual upper band on Home is interactive; picker remains in shared shell.
shot('20-home-picker-closed')
assert ns['orbit_frame_target'](200,24)=='room'
ns['orbit_frame_tap']('room')
assert ns['room_picker'] and ns['page']==-1
shot('21-home-picker')
assert ns['orbit_frame_target'](432,24)=='room'
x,y=ns['orbit_xy'](100,160+20)
assert ns['button_at'](*ns['orbit_content_point'](x,y)) is not None
ns['tap'](*ns['orbit_content_point'](x,y))
assert ns['room_switching'] and ns['room_api'].requested_room=='e'
new=dict(ns['config'],visual_theme=theme,room_id='e',room_name='Esszimmer',music_target='Esszimmer',idle=False)
ns['apply_settings'](new)
assert not ns['room_switching'] and not ns['room_picker'] and ns['control_room_id']()=='e'
assert ns['state'][1] is None
shot('22-home-switched')
ns['config'].update(room_id='k',room_name='Küche',music_target='Küche')
shot('23-german-room',page=0,view=0)
assert not any(t in ('KÜCHE','RAUM AUSWÄHLEN') for t,_,_ in ns['vector'].bounds)
ns['orbit_frame_tap']('room');shot('24-music-picker')
assert ns['room_picker']
ns['orbit_frame_tap']('room');assert not ns['room_picker']
# Home CTA must follow its visible label: select directly, never twice.
ns.update(page=-1,view=0,room_picker=False,room_switching=False,media_start=None,media_start_error=None)
ns['state'][0]=dict(media,source='Wohnzimmer',title='Existing playback')
ns['config'].update(room_id='k',room_name='Küche',music_target='Küche')
ns['render']()
ns['tap'](240,226)
assert ns['page']==0 and ns['view']==2 and ns['media_category'] is None
shot('28-home-direct-library')
ns['select'](-1)
ns['state'][0].update(source='Küche',title='Existing playback')
ns['render']()
ns['tap'](240,226)
assert ns['page']==0 and ns['view']==0
# Subsequent redraw leaves all surrounding shell pixels intact.
ns['presto'].updates.clear();ns['render']()
assert ns['presto'].updates==[ns['orbit_rect'](0,376,480,104)],ns['presto'].updates
print('PASS: Home CTA opens library/player directly; unchanged shell redraw is partial')
ns['apply_visual_theme'](None)
shot('19-standard',page=-1)
assert not ns['console_theme']
print('PASS: framed console renders, available-app touch targets, standard fallback')

# RC15 built-in theme: same published settings payload, no downloaded .curnt.
from curnt.services.theme_extensions import SLATE
ns['apply_visual_theme'](SLATE)
ns['state'][1]=room
room['categories'][1]['devices'][0]['state']='on'
assert ns['slate_theme'] and ns['console_theme']
ns['config']['apps']=[True]*5
ns.update(room_picker=False,room_detail=False,room_selected=None,room_offset=0,confirmation=None,media_start=None,media_start_error=None)
shot('28-slate-home',page=-1,view=0)
for i,app in enumerate([-1]+ns['console_menu_apps']()):
 x,y,w,h=ns['SlatePresentation'].nav_rect(i)
 assert ns['orbit_frame_target'](x+w//2,y+h//2)==app
for i,app in enumerate(ns['console_menu_apps']()):
 x,y,w,h=ns['SlatePresentation'].home_rect(i)
 assert ns['quadrant'](x+w//2,y+h//2)==app
shot('29-slate-room',page=1,view=0)
ns['state'][1]['room_status']['temperature']=21.2
shot('29b-slate-room-update')
shot('30-slate-thermostat',room_detail=True,room_selected='heat')
ns.update(timer_seconds=300,timer_unit=1)
shot('31-slate-timer',page=3,view=0)
assert ns['ring_hit'](240,290)
ns['adjust'](240,290)
assert 1700<=ns['timer_seconds']<=1900
shot('31b-slate-timer-adjust')
shot('32-slate-print',page=2,view=0,print_key=('p',1,'model'))
shot('33-slate-print-preview',view=1)
ns['config'].update(display_mode='cover',music_target='Wohnzimmer',room_id='r',room_name='Wohnzimmer')
ns['state'][0].update(source='Wohnzimmer',playing=True,title='Midnight Signals',artist='Northbound',album='Electronic Sessions',cover_reference=ref)
ns.update(cover_key=(ref,'cover'),media_category=None)
shot('34-slate-player',page=0,view=0)
ns['music_tick']()
shot('35-slate-volume',view=1)
shot('36-slate-library',view=2)
shot('37-slate-picker',page=-1,view=0,room_picker=True)
ns['apply_visual_theme'](theme)
assert not ns['slate_theme'] and ns['ORBIT_X']==122
shot('38-console-return',page=1,view=0,room_picker=False)
print('PASS: SLATE native views, timer adjustment, navigation, live update and console restoration')

from curnt.services.theme_extensions import RACK
ns['apply_visual_theme'](RACK)
assert ns['rack_theme'] and ns['console_theme']
ns.update(page=-1,view=0,room_picker=False,room_detail=False,room_selected=None,room_offset=0,confirmation=None)
shot('40-rack-home')
shot('41-rack-room',page=1)
# RACK's inline climate keys share the existing scoped/coalesced set path.
heat=ns['room_devices']()[0][1]
controls=ns['rack_climate_controls']('climate',heat,ns['room_card_rect'](0,len(ns['room_devices']())))
if controls:
    old=heat['value'];old_adjust=ns['room_adjust'];old_intent=ns['intent']
    ns['room_adjust']=None;ns['intent']=None
    plus=controls[1]
    ns['tap'](plus[0]+plus[2]//2,plus[1]+plus[3]//2)
    assert ns['room_adjust'][:3]==(ns['room_identity'](heat),'climate',min(heat['max'],old+heat['step']))
    ns['render']()
    partial=ns['d'].im.copy()
    ns['orbit_frame_key']=None;ns['render']()
    assert ImageChops.difference(partial,ns['d'].im).getbbox() is None
    ns['room_adjust']=old_adjust;ns['intent']=old_intent;ns['render']()
    print('PASS: RACK climate step target and dirty-region equivalence')

# Join the light and switch rows visually without changing their individual controls.
old_cats=ns['state'][1]['categories']
old_theme=ns['rack_theme']
try:
    light_cat=old_cats[1]
    lamps=light_cat['devices']
    ns['state'][1]['categories']=[{'kind':'switch','devices':[lamps[1]]},old_cats[0],{'kind':'light','devices':[lamps[0]]}]
    ns['orbit_frame_key']=None
    ns['render']()
    assert [kind for kind,dev in ns['room_devices']()]==['switch','light','climate']
    assert len(ns['room_card_targets'])==3
    shot('41b-rack-grouped-room',page=1)
    old_state=lamps[1]['state']
    lamps[1]['state']='on' if old_state=='off' else 'off'
    ns['render']()
    partial=ns['d'].im.copy()
    ns['orbit_frame_key']=None;ns['render']()
    assert ImageChops.difference(partial,ns['d'].im).getbbox() is None
    lamps[1]['state']=old_state
    print('PASS: RACK grouped light/switch rows and dirty-region equivalence')
finally:
    ns['state'][1]['categories']=old_cats
    ns['orbit_frame_key']=None
    ns['render']()

shot('42-rack-timer',page=3,timer_seconds=300,timer_unit=1)
shot('43-rack-print',page=2,print_key=('p',1,'model'))
shot('44-rack-player',page=0,cover_key=(ref,'cover'))
# The recessed lamp is always present; playback toggles only its fill.
lamp=ns['orbit_xy'](ns['CONTROL_X'][2],ns['CONTROL_Y']+20)
assert ns['d'].im.getpixel(lamp)==ns['rack_pens'][6]
ns['state'][0]['playing']=False
ns['render']()
assert ns['d'].im.getpixel(lamp)==ns['rack_pens'][7]
ns['state'][0]['playing']=True;ns['render']()
assert ns['d'].im.getpixel(lamp)==ns['rack_pens'][6]
print('PASS: RACK Presto lamp on during playback, dark when paused')

shot('45-rack-volume',view=1)
shot('46-rack-library',view=2)
shot('47-rack-picker',page=-1,view=0,room_picker=True)
# Real-world reported Rack cases: no playback, launching media, offline lamps,
# five hardware nav keys and a long track/artist/album.
ns['config']['apps']=[True,True,True,True,False]
ns.update(room_picker=False,room_switching=False,view=0,media_start=None)
old_music=ns['state'][0]
ns['state'][0]=dict(media,source='',playing=False,raumfeld_action='')
shot('48-rack-idle',page=0)
assert ns['button_at'](30,300)==(28,247,424,62)
ns['tap'](30,300)
assert ns['view']==2
shot('49-rack-pending',view=0,media_start=('Wohnzimmer','4444 OF A KIND','x',None,0,False,ns['now']()))
ns['media_start']=None
ns['state'][0]=old_music
ns['state'][0].update(title='Spring 0 - 2012',artist='Max Richter, Konzerthaus Kammerorchester Berlin',album='Recomposed By Max Richter: Vivaldi, The Four Seasons')
shot('50-rack-long-metadata',page=0,view=0)
ns['music_tick']()
old_room=ns['state'][1]
ns['state'][1]={'_room_id':'r','room_status':{'temperature':18.1,'humidity':69},'categories':[old_cats[0],{'kind':'light','devices':[dict(dev('l2','Hue color lamp 2',mode='value',toggle=True),available=False),dict(dev('l3','Hue color lamp 3',mode='value',toggle=True),available=False)]}],'diagnostics':[{'de':'Offline'},{'de':'Offline'}]}
shot('51-rack-offline-room',page=1,view=0,room_offset=0)
assert len(ns['room_card_targets'])==1
ns['state'][1]=old_room
print('PASS: RACK idle button hit, pending playback, long metadata, offline device layout and 5-key shell')
ns['apply_visual_theme'](SLATE)
assert not ns['rack_theme']
print('PASS: RACK views and SLATE restoration')
from curnt.services.theme_extensions import velvet_spec
ns['apply_visual_theme'](velvet_spec())
assert ns['velvet_theme'] and ns['rack_theme']
ns['config']['apps']=[True,True,True,True,False]
ns.update(room_picker=False,room_switching=False,view=0,media_start=None)
shot('52-velvet-home',page=-1)
shot('53-velvet-room',page=1,room_offset=0)
shot('54-velvet-player-violet',page=0,view=0)
for selected,expected in [('red',(255,82,91)),('blue',(85,169,255))]:
    ns['apply_visual_theme'](velvet_spec(selected))
    assert ns['velvet_led_pen']==expected and ns['rack_pens'][6]==(229,231,236)
    shot('54-velvet-player-'+selected,page=0,view=0)
    assert expected in ns['d'].im.getdata()
shot('55-velvet-timer',page=3,timer_seconds=300,timer_unit=1)
shot('56-velvet-print',page=2)
shot('57-velvet-library',page=0,view=2)
ns['apply_visual_theme'](SLATE)
ns['apply_visual_theme'](RACK)
assert not ns['velvet_theme'] and ns['rack_pens'][6]==(255,149,72)
print('PASS: VELVET native screens, selectable LED colors, RACK palette restoration')
ns['apply_visual_theme'](velvet_spec('red'))
headkey=ns['OrbitPresentation'].shell_state(False)
keyon=headkey[:7]+(True,)+headkey[8:]
keyoff=headkey[:7]+(False,)+headkey[8:]
ns['SlatePresentation'].head(keyon)
led_xy=ns['velvet_wordmark_geometry']()[3:]
assert ns['d'].im.getpixel(led_xy)==(255,82,91)
ns['SlatePresentation'].head(keyoff)
assert ns['d'].im.getpixel(led_xy)==ns['rack_pens'][7]
ns['apply_visual_theme'](RACK)
ns['SlatePresentation'].head(keyon)
assert ns['d'].im.getpixel((134,51))==ns['rack_pens'][6]
ns['SlatePresentation'].head(keyoff)
assert ns['d'].im.getpixel((134,51))==ns['rack_pens'][7]
print('PASS: wordmark punctuation on/off and LED color in both families')
ns['apply_visual_theme'](velvet_spec())
ns.update(page=1,view=0,room_offset=0,room_picker=False)
ns['orbit_frame_key']=None; ns['render']()
lights=ns['state'][1]['categories'][1]['devices']
old=lights[0]['state']; lights[0]['state']='on' if old=='off' else 'off'
ns['render']();partial=ns['d'].im.copy()
ns['orbit_frame_key']=None;ns['render']()
assert ImageChops.difference(partial,ns['d'].im).getbbox() is None
lights[0]['state']=old
print('PASS: VELVET integrated room partial redraw equivalence')

# RC30: visual states remain visible on the real native presentation, not
# only on each isolated drawing helper. Compare a local timer redraw to a
# full frame, including the inactive lenses and unframed navigation surface.
ns['config']['apps']=[True,True,True,True,False]
ns['apply_visual_theme'](velvet_spec('red'))
ns.update(page=3,view=0,room_picker=False,timer_seconds=300,timer_unit=1,preset=0)
ns['orbit_frame_key']=None
shot('58-velvet-new-timer')
ns['timer_seconds']=600;ns['ring_region'](True)
partial=ns['d'].im.copy()
ns['orbit_frame_key']=None;ns['render']()
assert ImageChops.difference(partial,ns['d'].im).getbbox() is None
print('PASS: VELVET manual timer dirty-region equivalence')
ns.update(preset=1,view=1)
shot('59-velvet-preset-keys')
def lamp_at(x,y,w,h):
    a,b,c,e=ns['orbit_rect'](x,y,w,h)
    return ns['d'].im.getpixel((a+c//2,b+e//2))
assert lamp_at(119,154,22,6)==ns['velvet_led_pen']
assert lamp_at(339,154,22,6)==ns['rack_pens'][7]
ns['config'].update(rooms=[{'id':'r','name':'Wohnzimmer'},{'id':'k','name':'Küche'}],room_id='r',room_name='Wohnzimmer')
ns.update(page=0,view=0,room_picker=True,room_pick_offset=0)
shot('60-velvet-room-picker')
assert lamp_at(426,131,22,6)==ns['velvet_led_pen']
assert lamp_at(426,179,22,6)==ns['rack_pens'][7]
print('PASS: VELVET preset and room selection permanently visible on/off lenses')

# RC31: bank uses the same geometry for hit-testing and rendering, and
# selecting a duration opens the existing confirmation path without starting.
ns['config']['apps']=[True,True,True,True,True]
ns.update(room_picker=False,room_switching=False,view=2,page=0,media_category='sleep',media_offset=0,media_start=None)
ns['state'][0].update(can_sleep_timer=True,can_sleep_end=True,can_sleep_save=True,can_volume=True,sleep_timer={})
ns['comfort_scope']=ns['comfort_identity']()
shot('61-velvet-sleep-pads')
assert ns['velvet_sleep_bank']() and ns['media_max']()==0
for i in range(5):
    x,y,w,h=ns['velvet_sleep_rect'](i)
    assert ns['button_at'](x+w//2,y+h//2)==(x,y,w,h)
x,y,w,h=ns['velvet_sleep_rect'](2)
ns['tap'](x+w//2,y+h//2)
assert ns['media_category']=='sleep_options' and ns['comfort_duration']==45
shot('62-velvet-sleep-options')
x,y,w,h=ns['velvet_sleep_option_rect'](0)
ns['tap'](x+w//2,y+h//2);assert ns['comfort_fade']
shot('63-velvet-sleep-options-selected')
ns['state'][4]={'activities':[{'id':'av','name':'Fernsehen','can_stop':True}], 'room':'r','busy':True,'last':{'id':'av','action':'start','status':'running','step':3,'total':5}}
ns.update(page=4,view=1,av_selected='av')
shot('64-velvet-av-sequence')
assert ns['button_at'](100,210) is None
assert ns['velvet_led_pen'] in ns['d'].im.crop((20,175,235,230)).getdata()
ns['state'][4]['busy']=False;ns['state'][4]['last']={}
shot('65-velvet-av-idle')
assert ns['button_at'](100,210) is not None
print('PASS: VELVET sleep pad touch mapping, option selection and disabled executing AV key')
