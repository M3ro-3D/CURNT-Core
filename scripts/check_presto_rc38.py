"""Measure actual LCD raster ink and control bounds, not only logical positions."""
from pathlib import Path
import runpy,sys
from PIL import Image,ImageChops
from curnt.services.theme_extensions import presto_spec

g=runpy.run_path(str(Path(__file__).with_name('check_presto_rc37.py')))
ns=g['ns'];display=g['display']
def bbox_color(im,rect,col):
    x,y,w,h=rect
    crop=im.crop((x,y,x+w,y+h))
    mask=Image.new('L',crop.size);mask.putdata([255 if p==col else 0 for p in crop.getdata()])
    b=mask.getbbox()
    assert b is not None,(rect,col)
    return b[0]+x,b[1]+y,b[2]+x,b[3]+y
ns['apply_visual_theme'](presto_spec('velvet',led='red'))
ns.update(orbit_content=False)
for n in (3,4,5,6):
    for i in range(n):
        rect=ns['velvet_key_rect'](i,n,425)
        for on in (True,False):
            display.im.paste(ns['BG'],(0,0,480,480))
            ns['rack_key'](*rect,on,True)
            ns['key_label'](rect,'MUSIC',20,True)
            x,y,w,h,cx,cy,ly=ns['key_geometry'](rect,True)
            b=bbox_color(display.im,(x,y,w,ly-y-4),ns['FG'])
            assert abs((b[0]+b[2])/2-cx)<=1 and abs((b[1]+b[3])/2-cy)<=1,(rect,b,cx,cy)
            lc=ns['velvet_led_pen'] if on else ns['rack_pens'][7]
            b=bbox_color(display.im,(x,y,w,h),lc)
            assert b==(cx-3,ly-3,cx+4,ly+4),(rect,b)
            assert y+h-ly==13
ns['orbit_content']=True
for y in (237,300,363):
    rect=ns['rack_room_switch_rect']((16,y,448,63))
    assert ns['key_geometry'](rect,True)[3]==34
    display.im.paste(ns['BG'],(0,0,480,480))
    ns['rack_key'](*rect,True,True)
    ns['key_label'](rect,'Ein',20,True)
    x,y,w,h,cx,cy,ly=ns['key_geometry'](rect,True)
    b=bbox_color(display.im,(x,y,w,ly-y-4),ns['FG'])
    assert abs((b[0]+b[2])/2-cx)<=1 and abs((b[1]+b[3])/2-cy)<=1
for d in (294,7200,356400):
    display.im.paste(ns['BG'],(0,0,480,480))
    ns['progress_row']({'duration':d,'position':d//2,'playing':False})
    first=ns['velvet_key_rect'](0,5,376);last=ns['velvet_key_rect'](4,5,376)
    left=first[0]+10;right=last[0]+last[2]-10
    p=ns['rack_pens'][6]
    for lane in ((left,348,82,28),(right-82,348,82,28)):
        b=bbox_color(display.im,lane,p)
        assert left<=b[0]<b[2]<=right, b
    assert bbox_color(display.im,(left,348,82,28),p)[0]==left
    assert bbox_color(display.im,(right-82,348,82,28),p)[2]==right+1 or bbox_color(display.im,(right-82,348,82,28),p)[2]==right
print('PASS: measured physical key label centres, same lens diameter and inset, time ink bounded by outer key edges')
