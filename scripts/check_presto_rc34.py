#!/usr/bin/env python3
"""Verify physical-pixel Velvet punctuation, matte material and full-cover compositor."""
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw
from unittest.mock import patch,Mock
import base64,io,tempfile,sys
from curnt.services.theme_extensions import presto_spec,RACK,SLATE
from curnt.services import tufty_cover
ROOT=Path(__file__).resolve().parents[1]
adapter=ROOT/'scripts/render_presto_console_rc5.py'
g={'__file__':str(adapter),'__name__':'rc34_test'}
exec(compile(adapter.read_text().split('def dev(id,name,**kw):')[0],str(adapter),'exec'),g)
ns=g['ns'];display=ns['d']
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/rc34-preview')
out.mkdir(parents=True,exist_ok=True)
def same(a,b):return ImageChops.difference(a,b).getbbox() is None
ns['apply_visual_theme'](presto_spec('velvet',led='red'))
ns['config'].update(room_name='Esszimmer',music_target='Esszimmer',rooms=[{'id':'r','name':'Esszimmer'},{'id':'w','name':'Wohnzimmer'}],apps=[True]*4+[False])
ns['state'][:]=[{'playing':False,'source':'Esszimmer'},{'_room_id':'r','room_status':{'temperature':17.9,'humidity':67},'categories':[]},{},{'status':'idle'},{'activities':[]}]
ns.update(page=-1,view=0,room_picker=False,room_detail=False,network_ready=True,booting=False)
ns['vector'].bounds.clear();ns['render']()
display.im.save(out/'rc34-home.png')
x,y,size,lx,ly=ns['velvet_wordmark_geometry']()
# The exact vector geometry is independent of the platform text baseline.
ink=(x,y-round(ns['VELVET_WORDMARK_EXTENT'][1]*size/ns['VELVET_WORDMARK_EXTENT'][0])/2,x+size,y+round(ns['VELVET_WORDMARK_EXTENT'][1]*size/ns['VELVET_WORDMARK_EXTENT'][0])/2)
assert 0<=lx-3-ink[2]<=3,(ink,lx,ly)
assert abs(ly+3-ink[3])<=4,(ink,lx,ly)
assert display.im.getpixel((lx,ly))==ns['velvet_led_pen']
ns['network_ready']=False;ns['render']()
assert display.im.getpixel((lx,ly))==ns['rack_pens'][7]
ns['network_ready']=True;ns['render']()
# Black fascia and all key fill interiors are solid rather than banded.
assert len(set(display.im.crop((0,0,10,480)).getdata()))==1
nx,ny,nw,nh=ns['SlatePresentation'].nav_rect(0)
assert len(set(display.im.crop((nx+3,ny+8,nx+5,ny+nh-8)).getdata()))==1
# One recessed readout; a single edge only, no exterior box.
assert display.im.getpixel((28,80+40))==ns['rack_pens'][4]
assert display.im.getpixel((24,80+40))==ns['BG']
# The server path prepares a genuine 480x480 artwork asset without a network
# request. Use synthetic album artwork so no external material is necessary.
art=Image.new('RGB',(480,480),(31,39,59));d=ImageDraw.Draw(art)
for i in range(0,480):
    d.line((0,i,480,i),fill=(int(15+35*i/480),int(35+50*i/480),int(64+40*i/480)))
for radius in range(190,18,-20):
    d.ellipse((250-radius,188-radius,250+radius,188+radius),outline=(201,142,85) if radius%40==30 else (118,177,177),width=7)
d.polygon(((30,320),(130,90),(240,310)),fill=(154,89,73))
buf=io.BytesIO();art.save(buf,'PNG')
ref='https://i.scdn.co/image/'+'b'*40
with tempfile.TemporaryDirectory() as tmp, patch.object(tufty_cover,'_RAM',Path(tmp)), patch.object(tufty_cover,'_read_original',return_value=buf.getvalue()):
    encoded,palette=tufty_cover.cover_data(ref,size='presto_velvet_full')
    old,_=tufty_cover.cover_data(ref,size='presto_full')
    new=base64.b64decode(encoded)
    asset=Image.open(io.BytesIO(new))
    assert asset.size==(480,480)
    assert max(abs(c-p) for c,p in zip(asset.getpixel((250,400)),(12,13,15)))<=2
    assert asset.getpixel((250,180))!=asset.getpixel((250,400))
    assert new!=base64.b64decode(old)
    assert tufty_cover.presto_art_size({'hardware':'presto','presto_theme':'velvet'},'full_cover')=='presto_velvet_full'
    assert tufty_cover.presto_art_size({'hardware':'android','presto_theme':'velvet'},'full_cover')=='presto_full'
    packed=tufty_cover.binary_artwork({'cover_reference':ref,'jpeg':encoded,'palette':palette})
    assert bytes(ns['room_api'].unpack_artwork(packed)['jpeg_raw'])==new
    from curnt.services import tufty_music_api as api
    cfg={'hardware':'presto','presto_theme':'velvet','token':'a'*40,'provider':'spotify_direct','presto_music_target':'Esszimmer'}
    tufty_cover.remember_cover(cfg,ref)
    handler=Mock();handler.headers={};handler.wfile=io.BytesIO()
    with patch.object(api,'authenticated_config',return_value=cfg),patch.object(api,'settings',return_value={}),patch.object(api,'get_state',side_effect=AssertionError('redundant playback query')):
        tufty_cover.handle_cover(handler,{},size='presto_velvet_full',binary=True)
    handler.send_response.assert_called_once_with(200)
    assert bytes(ns['room_api'].unpack_artwork(handler.wfile.getvalue())['jpeg_raw'])==new
    with patch.object(api,'authenticated_config',return_value=None),patch.object(api,'settings',return_value={}):
        tufty_cover.handle_cover(handler,{},size='presto_velvet_full',binary=True)
    handler.send_json.assert_called_with({'error':'unauthorized'},401)
path=out/'rc34-artwork.jpg';path.write_bytes(new)
ns['config']['display_mode']='full_cover'
ns['state'][0].update(title='Still in Motion',artist='Ambient Sessions',album='Night Lines',cover_reference=ref,playing=True,position=72,duration=226,track_id='track1')
ns.update(page=0,view=0,cover_key=(ref,'full_cover'),cover_path=str(path),held_track=None,received=[0]*5,now=lambda:0,orbit_frame_key=None)
assert ns['artwork_size']('full_cover')=='presto_velvet_full'
ns['presto'].updates.clear();ns['render']()
assert ns['velvet_full_drawn'] and ns['presto'].updates==[('full',)]
assert display.im.getpixel((1,180))!=ns['BG'] # edge-to-edge artwork, not a card
assert display.im.getpixel((lx,ly))==ns['velvet_led_pen']
display.im.save(out/'rc34-full-cover.png')
before=display.im.copy()
ns['presto'].updates.clear();ns['render']()
assert len(ns['presto'].updates)==1 and ns['presto'].updates[0][1]>=330
assert same(before,display.im)
# Play/pause, elapsed time changes and pressed key do not decode over the art.
ns['state'][0]['playing']=False;ns['state'][0]['position']=73
ns['render']();partial=display.im.copy()
assert same(before.crop((0,0,480,330)),partial.crop((0,0,480,330)))
ns['orbit_frame_key']=None;ns['render']();assert same(partial,display.im)
rect=ns['player_rect'](2)
for i in range(5):
    nav=ns['SlatePresentation'].nav_rect(i);key=ns['velvet_key_rect'](i,5,376)
    assert (nav[0],nav[2],nav[3])==(key[0],key[2],key[3]),(nav,key)
assert rect in ns['hit_regions']
ns['press_feedback'](rect,True);assert not same(partial,display.im)
ns['press_feedback'](rect,False);assert same(partial,display.im)
# Connection LED change recomposites the header from the artwork, and
# leaving the mode clears even the outermost pixel columns.
ns['network_ready']=False;ns['render']()
assert display.im.getpixel((lx,ly))==ns['rack_pens'][7]
ns['network_ready']=True;ns['render']()
ns.update(page=-1,view=0);ns['render']()
assert not ns['velvet_full_drawn'] and display.im.getpixel((1,180))==ns['BG']
ns.update(page=0,view=0,cover_key=None)
ns['render']();assert ns['velvet_full_drawn'] and display.im.getpixel((1,180))==ns['BG']
# Theme switches retain their own render and original artwork sizes.
ns['apply_visual_theme'](RACK);ns['render']();assert not ns['velvet_full_drawn'] and ns['artwork_size']('full_cover')=='presto_clean'
ns['apply_visual_theme'](SLATE);ns['render']();assert not ns['velvet_full_drawn']
print('PASS: metric-relative wordmark dot, matte fascia/key and single inset climate display; genuine server full-cover JPEG/binary response; edge-to-edge player, partial/full parity, press feedback, connectivity and theme/scene switches')
