"""Instrument layout and data/paint regression using production scene code."""
from pathlib import Path
import asyncio,sys
from PIL import Image,ImageChops,ImageDraw
from curnt.services.theme_extensions import presto_spec,RACK
ROOT=Path(__file__).resolve().parents[1]
adapter=ROOT/'scripts/render_presto_console_rc5.py'
g={'__file__':str(adapter),'__name__':'rc37_test'}
exec(compile(adapter.read_text().split('def dev(id,name,**kw):')[0],str(adapter),'exec'),g)
ns=g['ns'];display=ns['d'];out=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/rc37-preview')
out.mkdir(parents=True,exist_ok=True)
def same(a,b):return ImageChops.difference(a,b).getbbox() is None
def full():ns['orbit_frame_key']=None;ns['render']()
def save(name):display.im.save(out/(name+'.png'))
def dev(id,name,**kwargs):return dict(id=id,name=name,available=True,**kwargs)
ns['config'].update(room_id='r',room_name='Wohnzimmer',default_room_id='r',music_target='Wohnzimmer',rooms=[{'id':'r','name':'Wohnzimmer'},{'id':'e','name':'Esszimmer'}],apps=[True]*4+[False],display_mode='cover')
room=dict(_room_id='r',room_status=dict(temperature=19.0,humidity=59),categories=[
    dict(kind='climate',devices=[dev('h','Heizung Wohnzimmer',mode='value',value=19,min=5,max=30,step=.5,unit='°C')]),
    dict(kind='switch',devices=[dev('s','ZwischensteckerSchrankRouter',mode='switch',state='on',toggle=True)]),
    dict(kind='light',devices=[dev('l','Wohnzimmer Ambient',mode='value',value=30,state='off',toggle=True,min=0,max=100,step=1,unit='%'),dev('l2','Wohnzimmerschränke',mode='switch',state='off',toggle=True)])])
music=dict(playing=True,source='Wohnzimmer',title='In Motion',artist='Ambient Sessions',album='Night Lines',cover_reference='fixture',position=236,duration=458,track_id='track1')
printer=dict(printer_name='Miau',state='PRINTING',name='Metal Coins - X2',job_display=dict(title='Metal Coins - X2',nozzle_mm=.4,layer_mm=.2,material='PLA'),progress=34,remaining=6660,nozzle=210,bed=60,camera=True,actions=['pause','cancel'])
ns['state'][:]=[music,room,printer,{'status':'idle'},{}]
art=Image.new('RGB',(320,240),(68,72,78));draw=ImageDraw.Draw(art)
for i in range(3):
    draw.rectangle((30+i*90,80,100+i*90,170),fill=(238,153,29));draw.ellipse((35+i*90,77,95+i*90,135),fill=(170,100,16))
art.save(out/'print-fixture.jpg')
ns.update(print_key=('fixture',1,'model'),print_path=str(out/'print-fixture.jpg'),now=lambda:0,received=[0]*5,network_ready=True,booting=False,view=0,room_picker=False,room_detail=False,page=1)
for name,theme in [('velvet',presto_spec('velvet',led='red')),('rack',RACK)]:
    ns['apply_visual_theme'](theme)
    ns.update(page=1,view=0,room_picker=False);full();save(name+'-room')
    ns.update(room_picker=True);full();save(name+'-picker')
    ns.update(page=3,room_picker=False,timer_seconds=300,timer_unit=1);full();save(name+'-timer')
    x,y,w,h=ns['TIMER_SLIDER'];assert ns['ring_hit'](x+w//2,y+h//2)
    assert not ns['ring_hit'](x+w//2,360)
    ns['adjust'](x+w//2,y+h//2)
    partial=display.im.copy();full();assert same(partial,display.im),(name,'timer local/full')
    ns['tap'](32+66,360);assert ns['timer_unit']==0
    ns.update(page=2,view=0);full();save(name+'-print')
    printer['remaining']-=60;printer['progress']+=1
    ns['render']();partial=display.im.copy();full()
    assert same(partial,display.im),(name,'print local/full',ImageChops.difference(partial,display.im).getbbox())
    ns.update(page=0,view=0,cover_key=None)
    full();save(name+'-player')
    rects=[ns['player_rect'](i) for i in range(5)]
    for i,rect in enumerate(rects):
        x,y,w,h=rect
        assert ns['player_touch_index'](ns['button_at'](x+w//2,y+h//2))==i
    if name=='rack':assert rects[0][0]==16 and rects[-1][0]+rects[-1][2]==464
    # True ink edges and first glyph remain stable on repeated raster runs.
    p=ns['rack_pens'][6]
    for v in ('00:05:00','01:50:00','Wohnzimmer'):
        display.im.paste(ns['BG'],(0,0,480,480));ns['rack_caption'](v,240,240,32,p,400,'center')
        im=display.im.copy()
        for i in range(2):
            display.im.paste(ns['BG'],(0,0,480,480));ns['rack_caption'](v,240,240,32,p,400,'center')
            assert same(im,display.im)
        b=ImageChops.difference(im,Image.new('RGB',(480,480),ns['BG'])).getbbox()
        assert b and abs((b[0]+b[2])/2-240)<=1 and abs((b[1]+b[3])/2-240)<=1,(v,b)
    ns.update(page=-1,view=0,room_picker=False);full();save(name+'-home')
# Home does not render readings from a different ROOM override.
ns.update(room_override='e',page=-1,room_picker=False,home_climate_sample=None,home_climate_fetch=None)
ns['state'][1]=dict(_room_id='e',room_status=dict(temperature=99,humidity=1),categories=[])
assert ns['home_readings']()=={}
async def read(fn,p,rid,pi):
    assert rid=='r'
    return dict(_room_id=rid,room_status=dict(temperature=19,humidity=59),categories=[])
ns['background_read']=read
assert ns['separate_home_read']() and ns['next_due_app']()==1
asyncio.run(ns['refresh'](1))
assert ns['home_readings']()==dict(temperature=19,humidity=59)
assert ns['state'][1]['_room_id']=='e'
ns['config']['room_id']='new';assert ns['home_readings']()=={}
full();save('no-climate-values')
print('PASS: Rack/Velvet instrument geometry, timer selection/drag, print local/full, transport hit targets, repeatable outline raster and HOME room isolation')
