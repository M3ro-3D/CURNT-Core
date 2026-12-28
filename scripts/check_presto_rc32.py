#!/usr/bin/env python3
"""Native scene regression: Master renderer selection and protected footer pixels."""
from pathlib import Path
from PIL import ImageChops
from curnt.services.theme_extensions import presto_spec, velvet_spec, SLATE, RACK, validate
ROOT=Path(__file__).resolve().parents[1]
adapter=ROOT/'scripts/render_presto_console_rc5.py'
g={'__file__':str(adapter),'__name__':'rc32_test'}
exec(compile(adapter.read_text().split('def dev(id,name,**kw):')[0],str(adapter),'exec'),g)
ns=g['ns']
# The API uses a distinct selector; it cannot enter the generic console
# dispatch of older clients. Other platforms keep their existing contract.
for color in ('red','blue','violet'):
    native=presto_spec('velvet',led=color)
    assert native['layout']=='velvet'
    assert velvet_spec(color)['layout']=='console'
    ns['apply_visual_theme'](native)
    assert ns['console_theme'] and ns['slate_theme'] and ns['rack_theme'] and ns['velvet_theme']
    assert ns['ORBIT_X']==10
    ns.update(page=0,view=0,orbit_frame_key=None)
    ns['render']()
    assert ns['orbit_frame_key'] is not None
    assert ns['velvet_led_pen'] in ns['d'].im.crop((0,0,145,76)).getdata()
    # Backward compatibility: a new node can still render the legacy master spec.
    ns['apply_visual_theme'](velvet_spec(color))
    assert ns['velvet_theme'] and ns['console_theme']
    ns['apply_visual_theme'](RACK)
    assert ns['rack_theme'] and not ns['velvet_theme']
    ns['apply_visual_theme'](SLATE)
    assert ns['slate_theme'] and not ns['rack_theme']
# Generic layout still routes to its own scene, not the native hardware themes.
theme=validate(dict(SLATE,id='orbit-test',label='Orbit regression',
                    palette=dict(SLATE['palette'],track='#2C3B45',muted='#C7D5E0')))
ns['apply_visual_theme'](theme)
assert ns['console_theme'] and not ns['slate_theme'] and not ns['velvet_theme']
ns['config']['apps']=[True]*5
ns['state'][:]=[{'playing':False,'source':'Wohnzimmer','media_categories':['playlists']},
               {'categories':[],'room_status':{}},{},{'status':'idle'},{'activities':[]}]
# Compare the entire elbow to the shell before app drawing. The old
# rectangular content clear (122,76,348,374) erases a wedge from this mask.
crop=(0,426,480,480)
def shell_pixels():
    ns['clear']()
    ns['OrbitPresentation'].frame(ns['page']<0)
    return ns['d'].im.crop(crop).copy()
for page in (-1,0,1,2,3,4):
    ns.update(page=page,view=0,orbit_frame_key=None,room_picker=False,network_ready=True)
    expected=shell_pixels()
    ns['render']()
    assert ImageChops.difference(expected,ns['d'].im.crop(crop)).getbbox() is None,('full',page)
    ns['render']()
    assert ImageChops.difference(expected,ns['d'].im.crop(crop)).getbbox() is None,('partial',page)
    ns['network_ready']=False
    ns['render']()
    actual=ns['d'].im.crop(crop).copy()
    assert ImageChops.difference(actual,shell_pixels()).getbbox() is None,('status',page)
print('PASS: native Velvet from Master (3 LED colours), legacy Master compatibility, Rack/Slate/Orbit switching, pristine footer on full/partial/connection redraw in all apps')
