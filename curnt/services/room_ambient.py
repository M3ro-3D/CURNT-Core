"""Room-scoped control of the existing native Hue ambient worker.

The API confirms the saved switch, not a physical lamp change. The worker
owns all scene management, manual override and recovery.
"""
import json
from pathlib import Path
from curnt.services import hue_bridge
from curnt.services.spotify_runtime import runtime_dir
from curnt.services.spotify_direct import DIRECT_ENTITY_ID

ENTITY='curnt.hue_ambient'
PAIR='switch|'+ENTITY
STATUS={
    'active':('Aktiv','Active'), 'starting':('Wird gestartet','Starting'),
    'not_playing':('Wartet auf Musik','Waiting for music'),
    'other_device':('Wartet auf Musik in diesem Raum','Waiting for music in this room'),
    'waiting_cover':('Wartet auf Albumcover','Waiting for artwork'),
    'waiting_lights':('Wartet auf Leuchten','Waiting for lights'),
    'manual_override':('Manuell übersteuert','Manually overridden'),
    'bridge_unavailable':('Hue Bridge nicht erreichbar','Hue bridge unavailable'),
    'source_unavailable':('Musikquelle nicht erreichbar','Music source unavailable'),
    'stale_playback':('Wartet auf Wiedergabestatus','Waiting for playback state'),
    'refresh_required':('Hue-Geräteliste aktualisieren','Refresh Hue inventory'),
    'retry_wait':('Erneuter Versuch','Retrying'), 'error':('Hue-Fehler','Hue error'),
}

def linked(doc,rid):
    matches=[(key,cfg) for key,cfg in doc['rooms'].items() if cfg.get('curnt_room')==rid]
    return matches[0] if rid and len(matches)==1 else (None,None)

def usable(doc,group,cfg):
    return bool(doc['connection'] and cfg and cfg.get('entity') and
                (cfg['entity']!=DIRECT_ENTITY_ID or cfg.get('source')) and cfg.get('lights') and
                set(cfg['lights'])<=set(doc['inventory'].get(group,{}).get('lights',{})))

def conflicts(doc,group,lights):
    from curnt.edition import is_core
    lamps=set(lights)
    return any(key!=group and cfg.get('enabled') and (is_core() or cfg.get('curnt_room')) and lamps.intersection(cfg.get('lights',[]))
               for key,cfg in doc['rooms'].items()) or (
        not is_core() and any(cfg.get('enabled') and lamps.intersection(cfg.get('lights',[]))
                             for mods in doc.get('outputs',{}).values() for cfg in mods.values()))

def device(private,rid):
    try:
        doc=hue_bridge.load(private)
        group,cfg=linked(doc,rid)
        if not cfg: return None
        enabled=bool(cfg.get('enabled'))
        valid=usable(doc,group,cfg)
        status='off' if not enabled else 'idle'
        if enabled:
            try:
                info=json.loads((runtime_dir(private)/'hue_ambient_status.json').read_text())
                if info.get('bridge_id')==doc['connection'].get('id'):
                    status=info.get('rooms',{}).get(group,'idle')
            except (OSError,ValueError,TypeError,AttributeError): pass
        de,en=(('Aus','Off') if not enabled else STATUS.get(status,('Bereit · wartet auf Musik','Ready · waiting for music')))
        if not valid: de,en='Hue-Einrichtung prüfen','Check Hue setup'
        elif not enabled and conflicts(doc,group,cfg.get('lights',[])): de,en='Leuchten anderweitig verwendet','Lights assigned elsewhere'
        return {'id':ENTITY,'name':'Albumcover-Beleuchtung','name_en':'Album artwork lighting',
                'state':'on' if enabled else 'off','available':bool(valid or enabled),
                'mode':'toggle','toggle':True,'value':None,'min':0,'max':100,'step':1,
                'ambient':True,'ambient_status':status,'status_de':de,'status_en':en}
    except (OSError,ValueError,TypeError,AttributeError,KeyError): return None

def set_enabled(private,rid,action,expected,value):
    if action not in ('on','off') or value is not None: raise ValueError('Unsupported ambient action')
    with hue_bridge.edit(private) as doc:
        group,cfg=linked(doc,rid)
        if not cfg: raise ValueError('Ambient is not configured for this room')
        current='on' if cfg.get('enabled') else 'off'
        if expected!=current: raise ValueError('Configuration changed')
        if action=='on' and (not usable(doc,group,cfg) or conflicts(doc,group,cfg['lights'])):
            raise ValueError('Hue setup unavailable or lights in use')
        cfg['enabled']=action=='on'
        if action=='on':
            import secrets
            cfg['runtime_revision']=secrets.token_hex(8)
    return device(private,rid)

def permitted(path,header,rid):
    """Call only after ordinary ROOM authorization; honor explicit overrides."""
    import hmac
    from curnt.services import badgeware
    doc=badgeware.load(path)
    for key,item in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''),'Bearer '+item['token']):
            target=doc if key=='legacy' else item
            override=target.get('room_control_overrides',{})
            return isinstance(override,dict) and (rid not in override or (isinstance(override[rid],list) and PAIR in override[rid]))
    return False

def category(d):
    return [{'kind':'switch','main':ENTITY,'devices':[d],'slot_id':ENTITY}] if d else []


def unlink(private,rid):
    """Deleting a CURNT room must not leave a running Hue session behind."""
    if not (Path(private)/hue_bridge.CONFIG).exists(): return
    with hue_bridge.edit(private) as doc:
        for cfg in doc['rooms'].values():
            if cfg.get('curnt_room')==rid:
                cfg['enabled']=False
                cfg.pop('curnt_room',None)
                cfg.pop('runtime_revision',None)
