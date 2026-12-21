"""Optional master-only native Hue ambience. The bridge animates; CURNT only
recalls/updates its own temporary scene on playback changes. Never poll Spotify
again or modify a user's saved Hue scene. A durable recovery record is written
before any light change, and manual overrides end that room's session.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import fcntl
import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import urlparse
from urllib.request import build_opener, Request
from io import BytesIO
from PIL import Image

from curnt.atomic_io import atomic_write_json
from curnt.lighting.artwork import spotify_palette
from curnt.services.hue_api import Hue, xy
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt.services.spotify_runtime import runtime_dir
from curnt.services.tufty_cover import NoRedirect

LOG=logging.getLogger(__name__)
from curnt.services.hue_bridge import (CONFIG, RECOVERY, PREFIX, load, edit, label,
    compatible, members, inventory, pair, refresh, disconnect)
POLL=5


def eligible(light, only_on):
    return (compatible(light) and (not only_on or light.get('on',{}).get('on') is True)
            and light.get('mode')=='normal'
            and (light.get('dynamics') or {}).get('status')=='none'
            and (light.get('effects') or {}).get('status','no_effect')=='no_effect'
            and ((light.get('effects_v2') or {}).get('status') or {}).get('effect','no_effect')=='no_effect'
            and (light.get('timed_effects') or {}).get('status','no_effect')=='no_effect')


def configure(private,room,*,enabled,entity,source,lights,brightness,speed,only_on,restore,curnt_room=None):
    from curnt.services import room_ambient
    with edit(private) as doc:
        if not doc['connection']: raise ValueError('Pair Hue Bridge first.')
        previous=doc['rooms'].get(room,{})
        link=previous.get('curnt_room','') if curnt_room is None else curnt_room
        if link and any(key!=room and cfg.get('curnt_room')==link for key,cfg in doc['rooms'].items()):
            raise ValueError('A CURNT room can have only one ambient configuration.')
        # Allow disabling a room removed from the bridge inventory.
        if not enabled:
            if room in doc['rooms']:
                doc['rooms'][room]['enabled']=False
                if curnt_room is not None:
                    if link: doc['rooms'][room]['curnt_room']=link
                    else: doc['rooms'][room].pop('curnt_room',None)
            if room not in doc['inventory']: return
        available=doc['inventory'].get(room)
        if not available: raise ValueError('Unknown Hue room/zone. Refresh Hue inventory.')
        if not (entity==DIRECT_ENTITY_ID or re.fullmatch(r'media_player\.[a-z0-9_]+',entity)):
            if not enabled: return
            raise ValueError('Select a Spotify playback entity.')
        if len(source)>256 or any(ord(c)<32 for c in source) or (enabled and entity==DIRECT_ENTITY_ID and not source):
            raise ValueError('Select an exact Spotify playback device for this room.')
        if not 1<=brightness<=100 or not 0<=speed<=100:
            raise ValueError('Invalid Hue brightness or speed.')
        lights=list(dict.fromkeys(lights))
        if any(rid not in available['lights'] for rid in lights) or (enabled and not lights):
            if not enabled: return
            raise ValueError('Select compatible lights in the Hue room/zone.')
        if enabled and (room_ambient.conflicts(doc,room,lights) or (not link and any(key!=room and cfg.get('enabled') and set(lights)&set(cfg.get('lights',[])) for key,cfg in doc['rooms'].items()))):
            raise ValueError('A light can belong to only one enabled CURNT Ambient room.')
        doc['rooms'][room]={'enabled':enabled,'entity':entity,'source':source,'lights':lights,
                           'brightness':brightness,'speed':speed,'only_on':only_on,'restore':restore,
                           'name':available['name'],**({'curnt_room':link} if link else {})}


def playback_status(client,cfg,private_dir=None):
    if cfg.get('color'):
        from curnt.models import EntityState
        return EntityState('curnt.hue_effect','playing',{'media_content_id':cfg['color'],'entity_picture':'hue:'+cfg['color']}),'ready'
    entity_id=cfg['entity']
    if cfg.get('source'):
        from curnt.services.music_display_state import radio_entity,room_id
        native=client.get(DIRECT_ENTITY_ID)
        radio=(native.attributes.get('_radio_rooms') or {}).get(cfg['source']) if native else None
        if radio and radio.get('playing') is True:return radio_entity(room_id(cfg['source']),radio),'ready'
    if entity_id!=DIRECT_ENTITY_ID and not client.is_available(): return None,'source_unavailable'
    entity=client.get(entity_id)
    if entity is None: return None,'source_unavailable'
    if entity.state!='playing': return None,'not_playing'
    from curnt.services import raumfeld_multiroom as multiroom
    if cfg['source'] and not multiroom.matches(str(entity.attributes.get('source') or ''),cfg['source'],multiroom.enabled(private_dir)): return None,'other_device'
    if entity_id==DIRECT_ENTITY_ID and entity.last_updated:
        try:
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(entity.last_updated)).total_seconds()
            if age<0 or age>90: return None,'stale_playback'
        except (ValueError,TypeError): return None,'stale_playback'
    return entity,'ready'


def selected_playback(client,cfg,private_dir=None):
    return playback_status(client,cfg,private_dir)[0]


def reachable(light, connectivity):
    # Hue's zigbee_connectivity resource belongs to the device, not the light.
    # No record (e.g. non-Zigbee hardware) is not proof of disconnection.
    return bool(light) and connectivity.get((light.get('owner') or {}).get('rid'),'connected')=='connected'


def connectivity_map(hue):
    return {r.get('owner',{}).get('rid'):r.get('status') for r in hue.get('zigbee_connectivity') if r.get('owner',{}).get('rid') and r.get('status')}


def speed_to_hue(speed):
    return 0.0 if not speed else round(.5+.5*(speed-1)/99,4)


def track_key(entity):
    a=entity.attributes
    return tuple(str(a.get(k) or '') for k in ('media_content_id','media_title','media_artist','media_album_name','entity_picture'))


def fetch_cover(client,entity):
    """Use original cover pixels. Do not send HA credentials to another host."""
    ref=str(entity.attributes.get('entity_picture') or '')
    headers={'User-Agent':'CURNT Room Ambient'}
    from curnt.services.radio_artwork import easter_cover
    special=easter_cover(entity.attributes.get('media_artist'),entity.attributes.get('media_title'))
    if special:ref=special
    if special or entity.attributes.get('audio_source')=='radio':
        from curnt.services.radio_artwork import display_image
        return display_image(ref, entity.attributes.get('station_logo'))
    if ref.startswith('/') and not ref.startswith('//'):
        parsed=urlparse(ref)
        if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path!='/api/media_player_proxy/'+entity.entity_id:
            return None
        base=getattr(client,'base_url','')
        if not base: return None
        url=base+ref
        headers['Authorization']='Bearer '+client.token
    elif re.fullmatch(r'https://i\.scdn\.co/image/[a-fA-F0-9]{20,128}',ref):
        url=ref
    else: return None
    with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=5) as response:
        raw=response.read(4*1024*1024+1)
    if len(raw)>4*1024*1024: raise ValueError('Cover too large')
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>2048*2048: raise ValueError('Cover dimensions too large')
        return im.convert('RGB')


def snapshot(light):
    state={'on':{'on':bool(light['on']['on'])},'dimming':{'brightness':light['dimming']['brightness']},'dynamics':{'duration':1000}}
    ct=light.get('color_temperature') or {}
    if ct.get('mirek_valid') and ct.get('mirek') is not None:
        state['color_temperature']={'mirek':ct['mirek']}
    else: state['color']={'xy':light['color']['xy']}
    return state


def scene_payload(zone,ids,colours,brightness,speed,scene_name):
    # Black is not a chromaticity; use a very dim neutral for achromatic black.
    # All other colours are the actual family representatives, not averages.
    palette=[]
    for rgb in colours:
        c='%02x%02x%02x'%rgb
        palette.append({'color':{'xy':xy(c if c!='000000' else 'ffffff')},
                        'dimming':{'brightness':max(1,brightness if c!='000000' else 1)}})
    if not palette: raise ValueError('No cover palette available')
    # A monochrome/single-lamp palette has no second colour to cycle.
    if len(set(colours))<2: speed=0
    actions=[{'target':{'rtype':'light','rid':rid},'action':{'on':{'on':True},**palette[i%len(palette)]}}
             for i,rid in enumerate(ids)]
    return {'type':'scene','metadata':{'name':scene_name},'group':{'rtype':'zone','rid':zone},
            'actions':actions,'palette':{'color':palette,'dimming':[],'color_temperature':[]},
            'speed':speed_to_hue(speed),'auto_dynamic':bool(speed)}


def find_owned(hue,kind,rec):
    if not re.fullmatch(r'CURNT Ambient [0-9a-f]{8}',rec.get('name','')):
        raise ValueError('Invalid Hue recovery resource name')
    rid=rec.get(kind)
    if rid:
        # List lookup also handles a resource that has already been deleted.
        return next((r for r in hue.get(kind) if r['id']==rid and label(r)==rec['name']),None)
    return next((r for r in hue.get(kind) if label(r)==rec['name']),None)


def verify_zone(zone,ids):
    return {(c.get('rtype'),c.get('rid')) for c in zone.get('children',[])}=={('light',rid) for rid in ids}


def verify_scene(scene,zone,ids):
    return scene.get('group')=={'rtype':'zone','rid':zone} and {(a['target']['rtype'],a['target']['rid']) for a in scene.get('actions',[])}=={('light',rid) for rid in ids}


def clip_xy(point,gamut):
    """Project expected static colour onto a reported Hue gamut triangle."""
    if not gamut or not all(k in point for k in ('x','y')): return point
    try:
        p=(float(point['x']),float(point['y']))
        pts=[(float(gamut[k]['x']),float(gamut[k]['y'])) for k in ('red','green','blue')]
        def cross(a,b,p): return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
        edges=list(zip(pts,pts[1:]+pts[:1]))
        signs=[cross(a,b,p) for a,b in edges]
        if all(v>=0 for v in signs) or all(v<=0 for v in signs): return point
        options=[]
        for a,b in edges:
            dx,dy=b[0]-a[0],b[1]-a[1]
            t=max(0.,min(1.,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)))
            options.append((a[0]+t*dx,a[1]+t*dy))
        x,y=min(options,key=lambda q:(q[0]-p[0])**2+(q[1]-p[1])**2)
        return {'x':x,'y':y}
    except (KeyError,ValueError,TypeError,ZeroDivisionError): return point


def controlled(light,rec,rid):
    if not light or light.get('on',{}).get('on') is not True: return False
    if light.get('mode')!='normal': return False
    if (light.get('effects') or {}).get('status','no_effect')!='no_effect': return False
    if ((light.get('effects_v2') or {}).get('status') or {}).get('effect','no_effect')!='no_effect': return False
    if (light.get('timed_effects') or {}).get('status','no_effect')!='no_effect': return False
    dyn=(light.get('dynamics') or {}).get('status')
    if rec['speed']:
        if dyn!='dynamic_palette': return False
        # All normal palette entries have one brightness. Black entries can
        # intentionally be dim, so only check dynamics in that special case.
        if rec.get('variable_brightness'): return True
        return abs(float(light['dimming']['brightness'])-rec['brightness'])<=5
    if dyn!='none': return False
    observed=rec.get('expected',{}).get(rid)
    if not observed: return False
    current=(light.get('color') or {}).get('xy') or {}
    original=clip_xy((observed.get('color') or {}).get('xy') or {}, (light.get('color') or {}).get('gamut'))
    return (set(current)>= {'x','y'} and set(original)>={'x','y'}
            and max(abs(current[k]-original[k]) for k in ('x','y'))<=.025
            and abs(float(light['dimming']['brightness'])-observed['dimming']['brightness'])<=3)


class HueAmbient:
    def __init__(self,private,client,*,hue_factory=Hue,master_check=None,cover_loader=None):
        self.private=Path(private); self.client=client; self.ha=client
        self.module_outputs=None; self.prepare_module_outputs=None; self.room_outputs_allowed=lambda: True; self.owners={}
        self.hue_factory=hue_factory
        self.master_check=master_check or self._master
        self.cover_loader=cover_loader or (lambda entity:fetch_cover(client,entity))
        self.recovery_path=self.private/RECOVERY
        self.status_path=runtime_dir(self.private)/'hue_ambient_status.json'
        self.stop_event=threading.Event(); self.wake=threading.Event(); self.thread=None
        self.records={}; self.live={}; self.blocked=set(); self.runtime_revisions={}; self.hue=None; self.bridge_id=None
        self.status={}; self._loaded=False; self.retry={}; self.connectivity={}; self.unreachable=set(); self._published_status=None

    def _master(self):
        from curnt.gen2.state import Generation2Store
        return Generation2Store(self.private).local_role() in {'active','standalone'}

    def _spotify_cover(self,entity): return self.cover_loader(entity)

    def _save(self):
        if self.records:
            atomic_write_json(self.recovery_path,{'bridge_id':self.bridge_id,'rooms':self.records},mode=0o600)
        else: self.recovery_path.unlink(missing_ok=True)

    def _status(self,room,status): self.status[room]=status

    def _report(self):
        # Status consumers use the values, not the file's modification time.
        report={'rooms':dict(self.status),'bridge_id':self.bridge_id,'modules':dict(self.owners)}
        if report!=self._published_status or not self.status_path.exists():
            atomic_write_json(self.status_path,report,mode=0o600)
            self._published_status=report

    def _current_config(self,room,cfg):
        doc=load(self.private)
        return (doc['connection'].get('id')==self.bridge_id and
                self._enabled(doc).get(room)==cfg and self.master_check() and not self.stop_event.is_set())

    def _cleanup(self,room,*,manual=False,lights=None):
        rec=self.records[room]
        self.connectivity=connectivity_map(self.hue)
        # Always verify ownership of both the scene and zone before any write.
        scene=find_owned(self.hue,'scene',rec)
        zone=find_owned(self.hue,'zone',rec)
        ids=list(rec['lights'])
        owns=bool(zone and scene and verify_zone(zone,ids) and verify_scene(scene,zone['id'],ids))
        active=(scene or {}).get('status',{}).get('active')
        if owns and rec.get('recall_attempted') and active in {'dynamic_palette','static'}:
            for rid,original in rec['lights'].items():
                # Re-read directly before restoring, rather than relying on
                # the state sampled before a potentially slow scene update.
                current=self.hue.get('light',rid)
                l=current[0] if len(current)==1 else None
                if rid in self.unreachable or not reachable(l,self.connectivity): continue
                if not controlled(l,rec,rid): continue
                if rec['restore']:
                    self.hue.put('light',rid,original)
                elif rec['speed']:
                    # Stop native animation, leaving the current colour intact.
                    self.hue.put('light',rid,snapshot(l))
        if scene: self.hue.delete('scene',scene['id'])
        if zone: self.hue.delete('zone',zone['id'])
        del self.records[room]; self.live.pop(room,None); self._save()
        self._status(room,'manual_override' if manual else 'idle')

    def _start_scene(self,room,cfg,lamps,colours,key):
        effective_speed=cfg['speed'] if len(set(colours))>1 else 0
        ids=[l['id'] for l in lamps]
        rec={'name':PREFIX+secrets.token_hex(4),'lights':{l['id']:snapshot(l) for l in lamps},
             'restore':cfg['restore'],'speed':effective_speed,'brightness':cfg['brightness'],
             'variable_brightness':any(max(c)==0 for c in colours),'recall_attempted':False}
        # Serialize just the durable claim against disconnect/config saves.
        # Never hold the UI's config lock across Hue requests.
        with (self.private/'hue_ambient.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if not self._current_config(room,cfg): return
            self.records[room]=rec; self._save()
        zone=self.hue.create('zone',{'type':'zone','metadata':{'name':rec['name'],'archetype':'other'},'children':[{'rtype':'light','rid':rid} for rid in ids]})
        rec['zone']=zone; self._save()
        actual=self.hue.get('zone',zone)
        if len(actual)!=1 or not verify_zone(actual[0],ids): raise RuntimeError('Hue zone membership mismatch')
        payload=scene_payload(zone,ids,colours,cfg['brightness'],effective_speed,rec['name'])
        rec['expected']={a['target']['rid']:a['action'] for a in payload['actions']}
        self._save()
        scene=self.hue.create('scene',payload); rec['scene']=scene; self._save()
        actual=self.hue.get('scene',scene)
        if len(actual)!=1 or not verify_scene(actual[0],zone,ids): raise RuntimeError('Hue scene membership mismatch')
        self.connectivity=connectivity_map(self.hue)
        current={l['id']:l for l in self.hue.get('light') if l['id'] in ids}
        if any(not reachable(current.get(rid),self.connectivity) for rid in ids):
            self._cleanup(room); self._status(room,'waiting_lights'); return
        if set(current)!=set(ids) or not all(eligible(l,cfg['only_on']) for l in current.values()):
            raise RuntimeError('Hue light state changed before activation')
        # Recheck source and authority after the network round trips.
        entity=selected_playback(self.client,cfg,self.private)
        if not self._current_config(room,cfg) or entity is None or track_key(entity)!=key:
            raise RuntimeError('Playback, settings or master authority changed before Hue activation')
        rec['lights']={rid:snapshot(l) for rid,l in current.items()}
        rec['recall_attempted']=True; self._save()
        self.hue.put('scene',scene,{'recall':{'action':'dynamic_palette' if effective_speed else 'static','duration':1000}})
        self.live[room]={'config':cfg,'key':key,'colours':colours,'grace':time.monotonic()+3,'confirmed':False}
        self._status(room,'starting')

    def _update_scene(self,room,cfg,colours,key):
        rec=self.records[room]; live=self.live[room]
        effective_speed=cfg['speed'] if len(set(colours))>1 else 0
        if colours==live['colours'] and cfg==live['config']:
            live['key']=key; return
        ids=list(rec['lights']); zone=self.hue.get('zone',rec['zone']); scene=self.hue.get('scene',rec['scene'])
        if len(zone)!=1 or len(scene)!=1 or not verify_zone(zone[0],ids) or not verify_scene(scene[0],rec['zone'],ids):
            raise RuntimeError('Hue scene or zone changed')
        body=scene_payload(rec['zone'],ids,colours,cfg['brightness'],effective_speed,rec['name'])
        for field in ('type','group','metadata'): body.pop(field)
        entity=selected_playback(self.client,cfg,self.private)
        if not self._current_config(room,cfg) or entity is None or track_key(entity)!=key: return
        self.connectivity=connectivity_map(self.hue)
        current={l['id']:l for l in self.hue.get('light')}
        if any(not reachable(current.get(rid),self.connectivity) for rid in ids):
            self._cleanup(room); self._status(room,'waiting_lights'); return
        if not all(controlled(current.get(rid),rec,rid) for rid in ids):
            self._cleanup(room,manual=True); self.blocked.add(room); return
        self.hue.put('scene',rec['scene'],body)
        if not self._current_config(room,cfg): return
        rec.update(speed=effective_speed,brightness=cfg['brightness'],restore=cfg['restore'],
                   variable_brightness=any(max(c)==0 for c in colours),
                   expected={a['target']['rid']:a['action'] for a in body['actions']}); self._save()
        self.hue.put('scene',rec['scene'],{'recall':{'action':'dynamic_palette' if effective_speed else 'static','duration':5000}})
        live.update(config=cfg,key=key,colours=colours,grace=time.monotonic()+6,confirmed=False)
        self._status(room,'starting')

    def _check(self,room,lights):
        live=self.live[room]; rec=self.records[room]
        if time.monotonic()<live['grace']: return None
        scene=self.hue.get('scene',rec['scene'])
        expected='dynamic_palette' if rec['speed'] else 'static'
        if len(scene)!=1 or scene[0].get('status',{}).get('active')!=expected:
            return False
        if not verify_scene(scene[0],rec['zone'],rec['lights']): return False
        if not all(controlled(lights.get(rid),rec,rid) for rid in rec['lights']): return False
        live['confirmed']=True; self._status(room,'active'); return True

    def _enabled(self,doc):
        if self.module_outputs is not None:
            if not self.room_outputs_allowed(): return {}
            outputs=self.module_outputs(doc)
            owned={light for cfg in outputs.values() for light in cfg.get('lights',[])}
            for group,cfg in doc['rooms'].items():
                if cfg.get('curnt_room') and cfg.get('enabled') and group not in outputs and not owned.intersection(cfg.get('lights',[])):
                    outputs[group]=cfg
                    owned.update(cfg.get('lights',[]))
            return outputs
        return {r:c for r,c in doc['rooms'].items() if c.get('enabled') is True}

    def _palette(self,entity,count):
        if entity.entity_id=='curnt.hue_effect':
            colour=entity.attributes['media_content_id']
            return [tuple(bytes.fromhex(colour))]
        value=spotify_palette(self,entity,count=count)
        return value[0] if value else None

    def tick(self):
        if not (self.private/CONFIG).exists() and not self.records: return
        if not self.master_check():
            # This process has lost authority: do not recall any more scenes.
            # Restore on its own bridge if possible, then stop output.
            if self.hue:
                for room in list(self.records): self._cleanup(room)
            return
        doc=load(self.private)
        connection=doc['connection']
        if not connection: return
        if not self._loaded:
            self.bridge_id=connection['id']; self.hue=self.hue_factory(connection)
            if self.recovery_path.exists():
                recovery=json.loads(self.recovery_path.read_text())
                if recovery['bridge_id']!=self.bridge_id: raise RuntimeError('Hue recovery belongs to a different bridge')
                self.records=recovery['rooms']
                for room in list(self.records): self._cleanup(room)
            self._loaded=True
        if connection['id']!=self.bridge_id:
            if self.records: raise RuntimeError('Hue bridge changed during active recovery')
            self.bridge_id=connection['id']; self.hue=self.hue_factory(connection)
        elif self.hue.config!=connection: self.hue=self.hue_factory(connection)
        if self.prepare_module_outputs is not None:
            self.prepare_module_outputs(doc)
            doc=load(self.private)
        enabled=self._enabled(doc)
        revisions={r:c.get('runtime_revision') for r,c in enabled.items()}
        for r,revision in revisions.items():
            if revision and revision!=self.runtime_revisions.get(r):
                self.blocked.discard(r)
        self.runtime_revisions=revisions
        self.owners={r:c.get('module','') for r,c in enabled.items()}
        observed={r:playback_status(self.client,c,self.private) for r,c in enabled.items()}
        playing={r:pair[0] for r,pair in observed.items()}
        self.status={r:self.status.get(r,'idle') for r in enabled}
        self.retry={r:v for r,v in self.retry.items() if r in enabled}
        if any(playing.values()) or self.records:
            self.connectivity=connectivity_map(self.hue)
        else: self.connectivity={}
        self.blocked.intersection_update(r for r,e in playing.items() if e is not None)
        # Retire prior sessions first, including disabled rooms and source changes.
        for room in list(self.records):
            if room not in self.live or playing.get(room) is None:
                self._cleanup(room)
            elif (set(enabled[room]['lights'])!=set(self.live[room]['config']['lights']) or enabled[room]['only_on']!=self.live[room]['config']['only_on']) or ((self.module_outputs is None or enabled[room].get('curnt_room')) and any(enabled[room][k]!=self.live[room]['config'][k] for k in ('entity','source'))):
                self._cleanup(room)
                if self.module_outputs is None or enabled[room].get('curnt_room'): self.blocked.add(room)
        if not any(playing.values()) and not self.records:
            self.status={r:observed[r][1] for r in enabled}; self._report(); return
        lights={l['id']:l for l in self.hue.get('light')}
        self.unreachable={rid for rid,l in lights.items() if not reachable(l,self.connectivity)}
        for room,cfg in enabled.items():
            entity=playing[room]
            if entity is None: self._status(room,observed[room][1]); continue
            if room in self.blocked: self._status(room,'manual_override'); continue
            if room in self.retry and time.monotonic()<self.retry[room][0]:
                self._status(room,'retry_wait'); continue
            key=track_key(entity)
            if not key[-1]: self._status(room,'waiting_cover'); continue
            try:
                if room in self.live:
                    rec=self.records[room]
                    offline={rid for rid in rec['lights'] if not reachable(lights.get(rid),self.connectivity)}
                    if offline:
                        # Power loss is not a manual override; leave offline lamps alone.
                        # Retire the scene once, and let remaining eligible lamps start a new one.
                        self.unreachable.update(offline)
                        remaining=set(rec['lights'])-offline
                        manual=any(not controlled(lights.get(rid),rec,rid) for rid in remaining)
                        self._cleanup(room,manual=manual,lights=lights)
                        if manual: self.blocked.add(room)
                        else: self._status(room,'waiting_lights')
                        continue
                    checked=self._check(room,lights)
                    if checked is None: continue
                    if not checked:
                        self._cleanup(room,manual=True,lights=lights); self.blocked.add(room); continue
                    live=self.live[room]
                    extra=[rid for rid in cfg['lights'] if rid not in self.records[room]['lights'] and rid in lights and reachable(lights[rid],self.connectivity) and eligible(lights[rid],cfg['only_on'])]
                    if extra:
                        self._cleanup(room); self._status(room,'starting'); continue
                    if key==live['key'] and cfg==live['config']: continue
                    # HA may announce a new album before its proxy reference changes.
                    if key[:2]!=live['key'][:2] and key[3]!=live['key'][3] and key[4]==live['key'][4]: continue
                    colours=self._palette(entity,len(self.records[room]['lights']))
                    if colours: self._update_scene(room,cfg,colours,key)
                else:
                    group_id=cfg.get('group',room)
                    group=doc['inventory'].get(group_id)
                    if not group: self._status(room,'refresh_required'); continue
                    current=self.hue.get(group['type'],group_id)
                    if len(current)!=1: self._status(room,'refresh_required'); continue
                    membership={l['id'] for l in members(current[0],list(lights.values()))}
                    if not set(cfg['lights'])<=membership:
                        self._status(room,'refresh_required'); continue
                    lamps=[lights[rid] for rid in cfg['lights'] if rid in lights and reachable(lights[rid],self.connectivity) and eligible(lights[rid],cfg['only_on'])]
                    if not lamps: self._status(room,'waiting_lights'); continue
                    colours=self._palette(entity,len(lamps))
                    if not colours: self._status(room,'waiting_cover'); continue
                    self._start_scene(room,cfg,lamps,colours,key)
                self.retry.pop(room,None)
            except Exception:
                failures=self.retry.get(room,(0,0))[1]+1
                self.retry[room]=(time.monotonic()+min(300,15*2**min(failures-1,5)),failures)
                if failures==1: LOG.exception('Hue Ambient room %s failed',room)
                else: LOG.warning('Hue Ambient room %s retry delayed (%s failures)',room,failures)
                if room in self.records:
                    # The next tick retries cleanup if transport is unavailable.
                    self.live.pop(room,None)
                    # Ambiguous state after a recall: don't take over a manual change.
                    # Before recall, cleanup is safe and the room may retry with backoff.
                    if self.records[room].get('recall_attempted'): self.blocked.add(room)
                    try: self._cleanup(room)
                    except Exception: LOG.exception('Hue Ambient recovery pending')
                self._status(room,'error')
        self._report()

    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop_event.clear()
        def run():
            failures=0
            try:
                while not self.stop_event.is_set():
                    delay=POLL
                    try:
                        self.tick(); failures=0
                    except Exception:
                        failures+=1; delay=min(300,15*2**min(failures-1,5))
                        if failures==1: LOG.exception('Hue Ambient tick failed')
                        try:
                            self.status={r:'bridge_unavailable' for r in self._enabled(load(self.private))}; self._report()
                        except (OSError,ValueError): pass
                    self.wake.wait(delay); self.wake.clear()
            finally:
                if self.hue:
                    for room in list(self.records):
                        try: self._cleanup(room)
                        except Exception: LOG.exception('Hue Ambient shutdown recovery pending')
                try: self._report()
                except OSError: pass
        self.thread=threading.Thread(target=run,name='hue-ambient',daemon=True); self.thread.start()

    def stop(self):
        self.stop_event.set(); self.wake.set()
        if self.thread: self.thread.join(timeout=8)
