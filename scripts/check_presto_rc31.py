#!/usr/bin/env python3
"""Run actual client drawing and media-start state machine via Desktop adapter."""
from pathlib import Path
import asyncio
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'scripts/render_presto_rc28.py').read_text().split('def dev(id,name,**kw):')[0]
g={'__file__':str(ROOT/'scripts/render_presto_rc28.py'),'__name__':'rc30_test'};exec(compile(source,'desktop_adapter','exec'),g);ns=g['ns']
clock=[1000];ns.update(now=lambda:clock[0],age=lambda t:clock[0]-t)
g['time'].sleep_ms=lambda ms:clock.__setitem__(0,clock[0]+ms)
ns['presto'].updates.clear();ns['boot_logo_effect']()
assert ns['presto'].updates[:2]==[(160,160,160,160),(0,400,480,80)]
assert all(u==(174,174,132,132) for u in ns['presto'].updates[2:])
assert len(ns['presto'].updates)<=6 and clock[0]-1000<=280
print('PASS: startup uses bounded small region, no image sequence/full update')
ns.update(page=0,view=2,media_category='playlists',media_items=[{'id':'spotify:playlist:foo','name':'DreamNChill','media_type':'playlist'}],media_offset=0,pending=None,command_busy=False,media_start=None,media_start_error=None,media_start_ack=None)
ns['state'][0]={'playing':False,'source':'Pixel 8','track_id':'old','title':'Old','position':12,'media_categories':['playlists']}
ns['render']();ns['tap'](100,103)
assert ns['pending'][1]['action']=='play_media' and ns['media_start'][1]=='DreamNChill' and ns['view']==0
assert any('Wiedergabe wird gestartet' in t[0] for t in ns['vector'].bounds)
ns['tap'](100,103);assert ns['pending'][1]['value']=='spotify:playlist:foo'
ns['media_start_ack']=clock[0];clock[0]+=15000
ns['media_start_check'](ns['state'][0]);assert ns['media_start'] is not None
live=dict(source='Wohnzimmer',playing=True,track_id='new',title='New',position=1,spotify_context_uri='spotify:playlist:foo')
ns['media_start_check'](live,False);assert ns['media_start'] is not None
ns['media_start_check'](live);assert ns['media_start'] is None
print('PASS: immediate feedback, stale 15s response retained, new playback confirms')
ns.update(media_start=('Wohnzimmer','DreamNChill','id','old',12,False,clock[0]),media_start_ack=clock[0],pending=None)
clock[0]+=35001;ns['media_start_check']({},False);assert ns['media_start_error'] and ns['media_start'] is None
ns['render']();ns['tap'](340,390);assert ns['view']==2 and ns['media_start_error'] is None
print('PASS: timeout, back to cached selection')
# room grid occupies available space without covering the pagination footer.
for count in range(2,12):
 rects=[ns['room_card_rect'](i,count) for i in range(min(count,4))]
 assert all(y>=132 and y+h<=464 for x,y,w,h in rects)
 if count>4:assert max(y+h for x,y,w,h in rects)<=425
 for i,(x,y,w,h) in enumerate(rects):
  for xx,yy,ww,hh in rects[i+1:]:assert x+w<=xx or xx+ww<=x or y+h<=yy or yy+hh<=y
print('PASS: room layout bounds and no card overlap')
# Shared room selection through the real header and confirmed settings response.
ns.update(page=0,view=0,media_start=None,media_start_error=None,pending=None,command_busy=False,room_picker=False,room_switching=False,player_intent=None,volume_intent=None,volume_pending=None,takeover_at=None,intent=None)
ns['config'].update(rooms=[{'id':'r','name':'Wohnzimmer','music_target':'Wohnzimmer'},{'id':'k','name':'Küche','music_target':'Küche'},{'id':'e','name':'Esszimmer','music_target':'Esszimmer'}],default_room_id='r')
ns['render']();ns['tap'](400,35);assert ns['room_picker']
ns['tap'](130,163);assert ns['room_switching'] and ns['room_api'].requested_room=='k'
ns['apply_settings'](dict(ns['config'],room_id='k',room_name='Küche',music_target='Küche',idle=True,music_state={'source':'Küche','playing':True,'title':'Test'}))
assert not ns['room_picker'] and ns['config']['room_id']=='k' and ns['state'][1] is None
ns['select'](1);assert ns['config']['room_id']=='k'
ns['tap'](400,35);assert ns['room_picker'];ns['tap'](100,103)
assert ns['room_api'].requested_room=='r'
ns['apply_settings'](dict(ns['config'],room_id='r',room_name='Wohnzimmer',music_target='Wohnzimmer',idle=True))
assert ns['room_api'].requested_room==''
print('PASS: room header, selection, stale data cleared, shared room and return to default')

# rc31 new UI contracts: no labels in launcher, safe notice placement, single switch.
ns.update(page=-1,booting=False,network_ready=True,status='',volume_notice=None,player_notice=None)
ns['vector'].bounds.clear();ns['render']();assert not any(t[0] in ns['NAMES'] for t in ns['vector'].bounds)
ns['network_ready']=False;ns['vector'].bounds.clear();ns['render']();assert any(t[0]=='Master nicht erreichbar' for t in ns['vector'].bounds)
assert all(0<=a<=b<=480 and 0<=c<=d<=480 for _,(a,c,b,d),_ in ns['vector'].bounds)
ns['network_ready']=True;ns['vector'].bounds.clear();ns['render']();assert not ns['vector'].bounds
ns['state'][1]={'_room_id':'r','room_status':{'temperature':20.8,'humidity':54},'categories':[{'kind':'light','devices':[{'id':'switch','name':'Wohnzimmerschränke','available':True,'mode':'switch','toggle':True,'state':'on'},{'id':'dim','name':'Ambient','available':True,'mode':'value','toggle':True,'value':30,'state':'on'}]}]}
ns.update(page=1,room_detail=False,room_selected=None,room_picker=False)
ns['vector'].bounds.clear();ns['render']();assert not any(t[0] in ('Temperatur','Luftfeuchte') for t in ns['vector'].bounds)
ns.update(room_detail=True,room_selected='switch');ns['vector'].bounds.clear();ns['render']()
assert sum(t[0]=='Ein' for t in ns['vector'].bounds)==1
assert (124,204,232,82) in ns['hit_regions'] and (115,420,250,48) in ns['hit_regions'] and (246,420,212,48) not in ns['hit_regions']
ns['tap'](240,444);assert not ns['room_detail']
ns['network_ready']=False;ns['vector'].bounds.clear();ns['render']();assert any(t[0]=='Master nicht erreichbar' for t in ns['vector'].bounds)
assert not ns['room_header_available']()
print('PASS: icon-only menu, disconnect/recovery panel, climate row, single switch and centered back target')
