"""Shared, Master-owned Hue connection and discovery.

The established hue_ambient.json storage layout is retained for migration and
backup compatibility: connection/inventory are integration data, rooms is
currently the music module's configuration. New modules can use the same
verified connection without a separate pairing.
"""
from __future__ import annotations
from pathlib import Path
from contextlib import contextmanager
import fcntl
import json
from curnt.atomic_io import atomic_write_json
from curnt.services.hue_api import Hue, bridge_identity, local_ip

CONFIG='hue_ambient.json'
RECOVERY='hue_ambient_recovery.json'
PREFIX='CURNT Ambient '


def load(private):
    p=Path(private)/CONFIG
    if not p.exists(): return {'connection':{},'inventory':{},'rooms':{},'outputs':{}}
    doc=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(doc,dict) or not all(isinstance(doc.get(k),dict) for k in ('connection','inventory','rooms')):
        raise ValueError('Hue configuration invalid')
    outputs=doc.get('outputs',{})
    if not isinstance(outputs,dict) or any(not isinstance(mods,dict) or any(not isinstance(cfg,dict) for cfg in mods.values()) for mods in outputs.values()):
        raise ValueError('Hue module output configuration invalid')
    return doc


@contextmanager
def edit(private):
    private=Path(private)
    with (private/'hue_ambient.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        doc=load(private)
        yield doc
        atomic_write_json(private/CONFIG,doc,mode=0o600)


def label(r): return str((r.get('metadata') or {}).get('name') or r['id'])


def compatible(light):
    return (bool((light.get('color') or {}).get('xy'))
            and 'brightness' in (light.get('dimming') or {})
            and 'dynamic_palette' in (light.get('dynamics') or {}).get('status_values',[])
            and not light.get('gradient'))


def members(group,lights):
    children={(c.get('rtype'),c.get('rid')) for c in group.get('children',[])}
    return [l for l in lights if ('light',l['id']) in children or ('device',l.get('owner',{}).get('rid')) in children]


def inventory(hue):
    lights=hue.get('light')
    groups={}
    for kind in ('room','zone'):
        for g in hue.get(kind):
            if label(g).startswith(PREFIX): continue
            lamps={l['id']:label(l) for l in members(g,lights) if compatible(l)}
            if lamps:
                groups[g['id']]={'name':label(g),'type':kind,'lights':lamps}
    return groups


def pair(private,ip):
    ip=local_ip(ip)
    identity=bridge_identity(ip)
    with edit(private) as doc:
        old=doc['connection']
        if old.get('id') and old['id']!=identity:
            raise ValueError('Disable Room Ambient and disconnect the previous bridge first.')
        if old.get('id')==identity and old.get('key'):
            hue=Hue({**old,'ip':ip})
            hue.get('bridge')
        else:
            hue=Hue({'ip':ip,'id':identity})
            response=hue.request('POST','/api',{'devicetype':'CURNT#ambient'},pair=True)
            keys=[x['success']['username'] for x in response if isinstance(x,dict) and x.get('success',{}).get('username')]
            if len(keys)!=1: raise ValueError('Press the Hue Bridge link button and try again.')
            hue.config['key']=keys[0]
            hue.get('bridge')
        doc['connection']=hue.config
        doc['inventory']=inventory(hue)


def refresh(private):
    with edit(private) as doc:
        if not doc['connection']: raise ValueError('Pair Hue Bridge first.')
        hue=Hue(doc['connection']); hue.get('bridge')
        doc['inventory']=inventory(hue)


def disconnect(private):
    with edit(private) as doc:
        from curnt.edition import is_core
        enabled = (any(c.get('enabled') for c in doc['rooms'].values()) if is_core() or not doc.get('module_migration_done') else any(c.get('enabled') for mods in doc.get('outputs',{}).values() for c in mods.values()))
        if enabled or any(c.get('enabled') and c.get('curnt_room') for c in doc['rooms'].values()) or (not is_core() and any(c.get('enabled') for mods in doc.get('outputs',{}).values() for c in mods.values())) or (Path(private)/RECOVERY).exists():
            raise ValueError('Disable all Room Ambient rooms and wait for cleanup first.')
        doc.update(connection={},inventory={},rooms={},outputs={},module_migration_done=False)


def connection(private):
    """Return the paired bridge transport configuration for master-side consumers."""
    return load(private)['connection']
