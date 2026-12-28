#!/usr/bin/env python3
"""VELVET native renderer: grouped room controls, touch regions, boot and local refresh."""
from pathlib import Path
from PIL import ImageChops
from curnt.services.theme_extensions import presto_spec
import sys
ROOT=Path(__file__).resolve().parents[1]
adapter=ROOT/'scripts/render_presto_console_rc5.py'
g={'__file__':str(adapter),'__name__':'rc33_test'}
exec(compile(adapter.read_text().split('def dev(id,name,**kw):')[0],str(adapter),'exec'),g)
ns=g['ns'];display=ns['d'];out=Path(sys.argv[1]) if len(sys.argv)>1 else None
def equal(a,b):return ImageChops.difference(a,b).getbbox() is None
def save(name):
    if out:out.mkdir(parents=True,exist_ok=True);display.im.save(out/(name+'.png'))
def full():
    ns['orbit_frame_key']=None;ns['render']()
ns['apply_visual_theme'](presto_spec('velvet',led='red'))
ns['config'].update(room_name='Esszimmer',music_target='Esszimmer',rooms=[{'id':'r','name':'Esszimmer'},{'id':'w','name':'Wohnzimmer'}],apps=[True]*5)
heat=dict(id='heat',name='Heizung Esszimmer',available=True,mode='value',value=18,min=5,max=30,step=.5,unit='°C')
def lamp(i):return dict(id='light'+str(i),name='Hue color lamp '+str(i),available=False,mode='switch',toggle=True,diagnostic={'de':'Gerät nicht verfügbar'})
lights=[lamp(2),lamp(3)]
room=dict(_room_id='r',room_status={'temperature':18.2,'humidity':67.35},categories=[{'kind':'climate','devices':[heat]},{'kind':'light','devices':lights}],diagnostics=[{'de':'Gerät nicht verfügbar'}]*2)
media=dict(playing=False,source='Esszimmer',media_categories=['playlists','podcasts','artists','albums','tracks','radio','football'])
ns['state'][:]=[media,room,{'printer_name':'CORE One'},{'status':'idle'},{'activities':[]}]
ns.update(page=1,view=0,room_picker=False,room_detail=False,network_ready=True,booting=False)
full();save('66-velvet-room-offline-red')
rects=ns['velvet_room_layout'](3)
assert rects[1][1]+rects[1][3]==rects[2][1],rects
assert list(ns['room_card_targets'])==[rects[0]]
assert all(r not in ns['hit_regions'] for r in rects[1:])
# Data-only reevaluation preserves the exact render, even across a shared group.
lights[0].update(available=True,state='on')
ns['render']();partial=display.im.copy();full();assert equal(partial,display.im)
assert rects[1] in ns['room_card_targets']
# A press and release, without a state change, must not leave a stray marker.
ns['press_feedback'](rects[1],True);ns['press_feedback'](rects[1],False);ns['render']()
assert equal(partial,display.im)
lights[0].update(available=False,state='off')
ns['render']()
# The two-column metric panel and navigation stay aligned with the single bank.
ns.update(page=-1,view=0);full();save('67-velvet-home-red')
for n in range(1,6):
    ns['config']['apps']=[i<n for i in range(5)];full()
    assert ns['SlatePresentation'].nav_rect(0)[0]==25
    last=ns['SlatePresentation'].nav_rect(n);assert last[0]+last[2]==455
    for i,app in enumerate(ns['console_menu_apps']()):
        x,y,w,h=ns['SlatePresentation'].home_rect(i);assert ns['quadrant'](x+w//2,y+h//2)==app
# No category row may cover shuffle or repeat.
ns['config']['apps']=[True]*5
media.update(title='Test',can_shuffle=True,can_repeat=True)
ns.update(page=0,view=2,media_category=None)
full()
assert all(y+h<=ns['MODE_RECTS'][0][1] for x,y,w,h in [ns['category_row'](i) for i in range(len(ns['all_media_cats']()))])
# Uniform backdrop at every splash stage outside the actual marks.
ns['boot_backdrop']()
assert set(display.im.crop((0,0,480,180)).getdata())=={ns['BOOT_BG']}
assert display.im.getpixel((180,180))==display.im.getpixel((310,310))==ns['BOOT_BG']
save('68-boot-backdrop')
g['time'].sleep_ms=lambda ms:None
ns['boot_logo_effect']()
assert display.im.getpixel((203,203))==display.im.getpixel((276,276))==ns['BOOT_BG']
save('69-boot-hub')
print('PASS: offline lamps are readable, noninteractive statuses in a shared bank; room press/release and partial redraw parity; dynamic HOME/navigation; media layout; uniform startup backdrop')
