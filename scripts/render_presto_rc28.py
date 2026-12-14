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
 def font(self):return ImageFont.truetype('/usr/share/fonts/truetype/lato/Lato-Medium.ttf',self.size)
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
   self.d.im.paste(pen,(l,t,r,b),mask);return
  def f(p):
   if k=='paths':
    mask=Image.new('1',(480,480))
    for pts in a:
     layer=Image.new('1',(480,480));ImageDraw.Draw(layer).polygon(pts,fill=1);mask=ImageChops.logical_xor(mask,layer)
    p.bitmap((0,0),mask,fill=pen)
   elif k=='rect':
    x,y,w,h,cs,stroke=a;p.rounded_rectangle((x,y,x+w-1,y+h-1),radius=cs[0],fill=pen if not stroke else None,outline=pen if stroke else None,width=max(1,stroke))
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
shot('01-orbital',page=-1)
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
for mode,size in (('cover','presto'),('text',None),('full_cover','presto_full'),('contour_large','presto_large')):
 ns['config']['display_mode']=mode
 if size:
  with patch.object(tufty_cover.urllib.request,'build_opener',return_value=Opener()):jpeg,_=tufty_cover.cover_data(ref,size=size)
  Path(ns['cover_path']).write_bytes(base64.b64decode(jpeg));ns['cover_key']=(ref,mode)
 shot('18-music-'+mode,page=0,view=0)

# Real production navigation & cache paths (no network).
ns.update(page=0,view=2,media_error='',media_pending=False,media_category=None,media_show=None)
ns['render']();ns['tap'](100,108);assert ns['media_category']=='playlists' and ns['media_pending']
ns['media_cache'][('playlists',None)]=(ns['now'](),items);ns['media_open']('playlists');assert ns['media_items'] is items and not ns['media_pending']
ns['media_offset']=ns['media_max']();ns['media_list'](True);assert ns['presto'].updates[-1]==(16,78,448,332)
ns['media_back']();assert ns['media_category'] is None
print('PASS: production renderer fixtures, on-screen hit bounds, visible text bounds (approximate metrics), library navigation, cache hit and scroll region')

# LED feedback starts before rendering, without the 100ms cadence gate.
ns['config'].update(led_enabled=True,led_brightness=.5);ns['page']=-1;ns['presto'].updates.clear()
ns['select'](1)
assert ns['presto'].updates[0][0]=='led' and any(ns['presto'].updates[0][2])
assert ns['presto'].updates[-1]==('full',)
ns['select'](-1);assert all(rgb==(0,0,0) for rgb in ns['led_sent'])
from curnt_presto_ambient import pulse_weight
assert 0<pulse_weight(0)<pulse_weight(90)<pulse_weight(180)==pulse_weight(599)==1
assert 1>pulse_weight(940)>pulse_weight(1279)>0 and pulse_weight(1280) is None
print('PASS: LED signal before app render, immediate off on Home, fade envelope')

# Partial menu and button feedback must not transfer a full frame.
ns['presto'].updates.clear();ns['highlighted']=0;ns['menu_highlight'](-1,0)
assert ns['presto'].updates==[(0,0,240,240)]
ns['page']=1;ns['render']();ns['presto'].updates.clear();rect=ns['hit_regions'][0]
ns['press_feedback'](rect,True);ns['press_feedback'](rect,False)
assert len(ns['presto'].updates)==2 and all(u[-1]==2 for u in ns['presto'].updates)
assert not ns['music_changed']({'position':1,'title':'T'},{'position':2,'title':'T'})
assert ns['music_changed']({'position':1,'title':'T'},{'position':2,'title':'U'})
print('PASS: quadrant-only update, local button feedback, volatile music-state filtering')

# A slow full draw must not consume the fade. A synthetic 2s drawing stall
# advances the pulse by only one bounded step, then the fade continues.
ns['select'](1);ns['led_started']-=2000;ns['last_led']-=2000
ns['leds']();assert 0<ns['led_phase']<=80 and ns['led_started'] is not None
assert any(ns['led_sent'][0]);print('PASS: long synchronous draw cannot swallow LED fade')

# Player: actual production tap path, local feedback, stale provider state and confirmation.
ns.update(page=0,view=0,pending=None,command_busy=False,player_intent=None,player_ack=None,player_notice=None)
ns['state'][0].update(playing=True,source='Wohnzimmer',track_id='track1')
ns['render']();ns['presto'].updates.clear()
ns['tap'](240,442)
assert ns['pending'][1]['action']=='pause'
assert ns['presto'].updates==[(204,416,72,52)]
assert ns['player_playing'](ns['state'][0]) is False
ns['d'].im.save(out/'19-pause-ausstehend.png')
ns['tap'](240,442);assert ns['pending'][1]['action']=='pause'
ns['player_ack']=ns['now']()-15000;ns['check_player'](ns['state'][0]);assert ns['player_intent'] is not None
ns['check_player'](dict(ns['state'][0],playing=False));assert ns['player_intent'] is None
print('PASS: player tap immediately updates only control, explicit pause, no duplicate, stale 15s state, confirmation')
# Test Master targeted path using real MusicBridge and Spotify client request construction.
from curnt.services import tufty_music_api as music_api
from curnt.services.tufty_music_bridge import MusicBridge
from curnt.models import EntityState
from unittest.mock import Mock
conf={'hardware':'presto','presto_music_target':'Wohnzimmer','provider':'home_assistant'}
payload={'action':'pause','value':None,'source':'Wohnzimmer','expected_source':'Wohnzimmer','scoped':True}
ha=Mock();ha.base_url='http://ha.invalid';ha.token='fixture';ha.get.return_value=EntityState('media_player.music','playing',{'source':'Wohnzimmer','supported_features':1})
with patch.object(music_api,'bridge',return_value=MusicBridge(ha,'media_player.music')),patch('urllib.request.urlopen') as post:
 post.return_value.__enter__.return_value.status=200
 assert music_api.command(conf,{},payload)['accepted'] and ha.get.call_count==1 and post.call_count==1
 assert post.call_args.args[0].full_url.endswith('/media_pause')
 ha.get.return_value=EntityState('media_player.music','playing',{'source':'Küche','supported_features':1})
 try:music_api.command(conf,{},payload)
 except ValueError:pass
 else:raise AssertionError('wrong target accepted')
 assert post.call_count==1
conf['provider']='spotify_direct';music=Mock();music.command.return_value={'accepted':True}
with patch.object(music_api,'bridge',return_value=music),patch.object(music_api,'native_state',return_value={'source':'Wohnzimmer','device_id':'d'}) as cached:
 assert music_api.command(conf,{},payload)['accepted'];cached.assert_called_once_with();music.command.assert_called_once_with('pause',device_id='d')
print('PASS: explicit pause single HA state read + single write, wrong room rejected, Spotify targeted command')

# Home tap must not relaunch the top-left app; preserve intentional drag.
for p in (0,1,2,3):
 ns.update(page=p,view=0);ns['select'](-1)
 assert ns['home_target'](42,36,42,36)==-1
 assert ns['home_target'](42,36,48,42)==-1
 assert ns['home_target'](42,36,146,146)==0
 ns['tap'](42,36);assert ns['page']==-1
assert ns['quadrant'](146,146)==0 and ns['quadrant'](334,146)==1 and ns['quadrant'](334,334)==2 and ns['quadrant'](146,334)==3
print('PASS: stationary Home gestures and intentional drag; circular menu hit targets')
ns.update(page=0,view=2,media_category='playlists');assert ns['context_title']()=='Playlist auswählen'
ns['view']=1;assert ns['context_title']()=='Lautstärke'
ns.update(page=1,view=0,room_detail=True,room_selected='heat');assert ns['context_title']()=='Heizung Wohnzimmer'
ns['state'][1]['categories'][0]['devices'][0]['value']=21.5;shot('20-thermostat-215')
print('PASS: context headings and fixed thermostat layout')
