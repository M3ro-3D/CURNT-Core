"""Conservative device inventory maintenance; configured identities never inferred from names."""
import hashlib
import json
from pathlib import Path
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware, av_ir, av

def orphan_plan(doc):
    """Only dead room keys and references to explicitly absent logical speakers.
    Never delete a configured device, command, credential or historical record."""
    rooms=doc.get('room_control_rooms') or {}
    speakers=doc.get('logical_speakers') or {}
    plan=[]
    for field in ('room_speaker_ids','av_ir_commands','av_activities'):
        for rid,value in (doc.get(field) or {}).items():
            if rid not in rooms:
                # Do not destroy saved commands/activities; flag for manual recovery.
                if field=='room_speaker_ids':plan.append((field,rid,value))
            elif field=='room_speaker_ids' and value and value not in speakers:
                # A legacy speaker may still be reconstructed from discovery. Leave it alone.
                continue
    return sorted(plan,key=lambda x:(x[0],x[1]))

def revision(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def cleanup(path,expected):
    with badgeware.locked(path) as doc:
        plan=orphan_plan(doc)
        if expected!=revision(plan):raise ValueError('Konfiguration geändert – bitte erneut prüfen.')
        for field,key,_ in plan:doc[field].pop(key,None)
        if plan:atomic_write_json(path,doc,mode=0o600)
        return len(plan)

def bridge_cache(path):
    try:return json.loads((Path(path)/'ir_bridge_inventory.json').read_text())
    except (OSError,ValueError):return {}

def scan_bridges(path,ha):
    import time
    try:
        senders,learners=av_ir.bridge_capabilities(ha)
        result={'at':int(time.time()),'ok':True,'senders':senders,'learners':list(learners)}
    except (OSError,RuntimeError,ValueError,TypeError):
        result={**bridge_cache(path),'ok':False}
    atomic_write_json(Path(path)/'ir_bridge_inventory.json',result,mode=0o600)
    return result

def bridge_refs(doc):
    result={}
    for rid,rows in (doc.get('av_ir_commands') or {}).items():
        for eid,row in rows.items():
            if row.get('bridge'):result.setdefault(row['bridge'],[]).append((rid,eid))
    return result

def replace_bridge(path,old,new,ha,expected):
    if old==new or new not in av_ir.bridges(ha):raise ValueError('Bitte eine andere erkannte IR-Bridge auswählen.')
    with badgeware.locked(path) as doc:
        refs=bridge_refs(doc).get(old,[])
        if not refs or revision(refs)!=expected:raise ValueError('IR-Zuordnungen geändert – bitte erneut prüfen.')
        for rid,eid in refs:doc['av_ir_commands'][rid][eid]['bridge']=new
        atomic_write_json(path,doc,mode=0o600)
        return len(refs)

def findings(doc):
    rooms=doc.get('room_control_rooms') or {}
    out=[]
    for field in ('av_activities','av_ir_commands'):
        for rid,rows in (doc.get(field) or {}).items():
            if rid not in rooms and rows:out.append(('AV', 'Gespeicherte Einträge ohne Raum · '+rid, 'Saved entries without room · '+rid,'/?page=av'))
    for rid in rooms:
        commands=av_ir.commands(doc,rid)
        for aid,activity in av.activities(doc,rid).items():
            if any(step.get('entity','').startswith('ir.') and step['entity'] not in commands for phase in ('start','stop') for step in av.sequence(activity,phase)):
                out.append((activity.get('name',aid),'IR-Befehl fehlt','IR command missing','/?page=av&room='+rid))
    return out

def replace_remote(path,key,expected):
    """Rotate only a physical remote credential, preserving the stable profile."""
    import secrets
    from curnt.services import badgeware_update
    with badgeware_update.LOCK, badgeware.locked(path) as doc:
        item=badgeware.entries(doc).get(key)
        if not item or item.get('web_remote') or revision([key,item.get('token')])!=expected:
            raise ValueError('Geräteprofil geändert oder nicht ersetzbar.')
        states=badgeware_update._load(path)
        if states.get(key,{}).get('state') in ('queued','downloading'):
            raise ValueError('Laufendes Update zuerst abschließen oder abbrechen.')
        target=doc if key=='legacy' else doc['badgeware'][key]
        target['token']=secrets.token_urlsafe(32)
        atomic_write_json(path,doc,mode=0o600)
        if key in states:
            states.pop(key)
            badgeware_update._save(path,states)
