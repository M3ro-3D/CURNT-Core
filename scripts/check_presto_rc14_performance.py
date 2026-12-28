#!/usr/bin/env python3
"""Pixel-equivalence and operation-budget regression for the persistent shell.
Uses the existing Pillow adapter; not a measurement of native device latency.
Pass preview directory and console theme path, both outside the release.
"""
import runpy,sys,asyncio
from pathlib import Path
from PIL import ImageChops
from unittest.mock import Mock
preview=Path(sys.argv[1])
ctx=runpy.run_path(str(Path(__file__).with_name('render_presto_console_rc5.py')))
n=ctx['ns'];theme=ctx['theme'];room=ctx['room'];media=ctx['media'];o=n['OrbitPresentation'];d=n['d'];presto=n['presto']
n['apply_visual_theme'](theme)
fixed=n['now']()
n['now']=lambda:fixed
n.update(page=-1,view=0,highlighted=-1,room_picker=False,room_switching=False,confirmation=None,
         status='',action_notice=None,player_notice=None,volume_notice=None,media_start=None,media_start_error=None,
         takeover_at=None,preview=None,room_detail=False,room_selected=None,room_offset=0,pending=None,command_busy=False)
n['config'].update(apps=[True]*5,room_name='Wohnzimmer',room_id='r',music_target='Wohnzimmer',
                   rooms=[{'id':'r','name':'Wohnzimmer'},{'id':'e','name':'Esszimmer'}],default_room_id='r')
n['state'][1]=room
def same_as_full():
    img=d.im.copy();hits=list(n['hit_regions']);targets=dict(n['room_card_targets'])
    n['orbit_frame_key']=None;n['render']()
    diff=ImageChops.difference(img,d.im).getbbox()
    assert diff is None,('Incremental differs from fresh draw',n['page'],n['view'],diff)
    assert hits==n['hit_regions']
    if n['page']==1:assert targets==n['room_card_targets']
def updates(label,max_area=None,max_count=None):
    a=presto.updates[:];assert all(len(x)==4 for x in a),a
    area=sum(w*h for x,y,w,h in a)
    if max_area is not None:assert area<=max_area,(label,area,a)
    if max_count is not None:assert len(a)<=max_count,(label,a)
    print(label,area,'pixels',len(a),'rectangles')
    return a
n['render']()
presto.updates.clear();n['highlighted']=1;o.highlight()
a=updates('HOME highlight',8000,1);assert a==[o.launcher_rect(1)]
same_as_full()
presto.updates.clear();n['highlighted']=-1;o.highlight()
updates('HOME highlight release',8000,1);same_as_full()
# Switching between every app preserves static panels and exact fresh-draw result.
for target in (0,1,2,3,4,-1):
    presto.updates.clear();n['select'](target)
    updates('App switch '+str(target),175000,5);same_as_full()
# Changes in the room title and connection status don't repaint the logo.
n['select'](1)
n['config']['room_name']='Esszimmer';presto.updates.clear();n['render']();updates('Room name',145000);same_as_full()
n['config']['room_name']='Wohnzimmer';n['render']()
n['network_ready']=False;n['render']();same_as_full()
n['network_ready']=True;n['render']();same_as_full()
# All hit targets rebuilt from current device state, including partial rows.
n['state'][1]['room_status']['temperature']=22.1
presto.updates.clear();n['render']();updates('ROOM climate',19000,1);same_as_full()
dev=n['state'][1]['categories'][1]['devices'][0]
dev['state']='on';dev['value']=65
presto.updates.clear();n['render']();updates('ROOM device',30000,1);same_as_full()
presto.updates.clear();n['render']();assert presto.updates==[]
# Real decoding is skipped on print/music status-only updates.
native=n['jpeg_native'];n['jpeg_native']=Mock(wraps=native)
n['state'][2].update(progress=64,remaining=1800,camera=True,job_name='Part_0.4n_0.2mm_PLA.bgcode')
n['print_path']=str(preview/'print-fixture.jpg');n['print_key']=('p',1,'model')
n['select'](2);n['jpeg_native'].reset_mock()
n['state'][2].update(progress=65,remaining=1740)
presto.updates.clear();n['render']();updates('PRINT metrics',85000,2)
assert n['jpeg_native'].call_count==0;same_as_full()
n['print_image_revision']+=1;n['jpeg_native'].reset_mock();n['render']();assert n['jpeg_native'].call_count==1
ref='https://i.scdn.co/image/'+'a'*40
n['state'][0]=dict(media,source='Wohnzimmer',title='Word Scramble',artist='Zeds Dead',playing=True,position=10,duration=178,cover_reference=ref,can_volume=True)
n['config']['display_mode']='cover';n['cover_path']=str(preview/'fixture.jpg');n['cover_key']=(ref,'cover')
n['received'][0]=fixed;n['select'](0);n['jpeg_native'].reset_mock()
n['state'][0]['playing']=False
presto.updates.clear();n['render']();updates('MUSIC playback controls',34000,1)
assert n['jpeg_native'].call_count==0;same_as_full()
n['state'][0]['title']='New title';n['jpeg_native'].reset_mock();n['render']();assert n['jpeg_native'].call_count==1
n['jpeg_native']=native
# Slider repaint does not repaint its header nor the shell.
n.update(view=1,preview=50);n['render']()
n['preview']=80;presto.updates.clear();n['ring_region'](True)
updates('VOLUME adjustment',42000,1);same_as_full()
# No command is cancelled; queued console writes can preempt only a read.
n.update(pending=None,command_busy=False,room_switching=False,background_task=Mock(),background_interrupted=False)
assert n['queue']('timer/command',{'command':'stop'})
n['background_task'].cancel.assert_called_once()
assert n['pending'][0]=='timer/command'
n['background_task']=None;n['pending']=None
# Cancellation retains last completed sample and visible-app fetch goes first.
n['last_fetch'][1]=fixed-300;prior=n['last_fetch'][1]
async def interrupted(*a):raise n['BackgroundInterrupted']()
orig=n['background_read'];n['background_read']=interrupted
n.update(page=1,fetch_pending=True)
asyncio.run(n['refresh'](1))
assert n['last_fetch'][1]==prior and n['fetch_pending']
n['background_read']=orig
assert n['next_due_app']()==1
# Fresh cached app state doesn't force a new network call on re-entry.
n['last_fetch'][1]=fixed;n['select'](0);n['select'](1);assert not n['fetch_pending']
print('PASS: frame, ROOM, PRINT, MUSIC, input/queue and cache invalidation contracts')
