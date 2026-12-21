"""CURNT.AV: room-scoped activities using installed Home Assistant integrations.

Only explicitly configured entities and a fixed action vocabulary are exposed to
clients. Ordered sequences execute asynchronously on the master; HA scripts can
own specialized transitions. No implicit power-off and no replay after restart.
"""
import json
import re
import threading
import time
import uuid
from urllib.parse import urlsplit, parse_qs
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware, tufty_power, av_ir
from curnt.services.room_control import HA
from curnt.services.ha_scoped_states import read_one, entity_id

MAX_ACTIVITIES = 12
START_DOMAINS = {'script', 'scene', 'media_player', 'switch', 'ir'}
STOP_DOMAINS = START_DOMAINS
MAX_STEPS = 16
MAX_DELAY = 300
MAX_TOTAL_DELAY = 900
ICONS = {'tv', 'game', 'cinema', 'music', 'other'}
_LOCK = threading.RLock()
_RECENT = {}
_BUSY = set()

def activities(doc, room):
    if room not in doc.get('room_control_rooms', {}):
        return {}
    rows = (doc.get('av_activities') or {}).get(room, {})
    return rows if isinstance(rows, dict) else {}

def eligible(item):
    return item.get('web_remote') is True or badgeware.hardware_type(item) in ('presto','android')

def enabled(doc, key, item):
    return eligible(item) and item.get('av_enabled') is True and bool(badgeware.presto_room_choices(doc, key))

def catalog(ha,doc=None,room=None,*,states=None):
    out = {}
    for eid, row in (ha.states() if states is None else states).items():
        try: entity_id(eid)
        except ValueError: continue
        if eid.split('.')[0] not in START_DOMAINS-{'ir'}: continue
        attrs = row.get('attributes') or {}
        out[eid] = str(attrs.get('friendly_name') or eid)
    if doc is not None:out.update(av_ir.catalog(doc,room))
    return dict(sorted(out.items(), key=lambda pair: pair[1].casefold()))

def check_entity(value, domains, known, required=False):
    if not value and not required: return ''
    if entity_id(value).split('.')[0] not in domains or value not in known:
        raise ValueError('Bitte eine passende bekannte Home-Assistant-Entität auswählen.')
    return value

def sequence(row, phase):
    """Read both RC1 single actions and RC3 sequences without rewriting on GET."""
    key=phase+'_steps'
    if key in row:
        return row[key]
    eid=row.get(phase)
    if not eid:return []
    domain=eid.split('.')[0]
    return [{'entity':eid,'action':'off' if phase=='stop' and domain in ('switch','media_player') else 'on','delay':0}]

def validate_steps(steps, phase, known):
    if not isinstance(steps,list) or len(steps)>MAX_STEPS or (phase=='start' and not steps):
        raise ValueError('Start benötigt mindestens einen Schritt; maximal 16 Schritte pro Ablauf.')
    result=[]
    for step in steps:
        if not isinstance(step,dict):raise ValueError('Ungültiger Schritt.')
        eid=check_entity(step.get('entity'),START_DOMAINS,known,True)
        domain=eid.split('.')[0];action=step.get('action')
        allowed={'on'} if domain in ('script','scene','ir') else {'on','off'} if domain=='switch' else {'on','off','source'}
        if action not in allowed:raise ValueError('Aktion passt nicht zur ausgewählten Entität.')
        delay=step.get('delay',0)
        if type(delay) is not int or not 0<=delay<=MAX_DELAY:raise ValueError('Wartezeit: 0–300 ganze Sekunden pro Schritt.')
        item={'entity':eid,'action':action,'delay':delay}
        if action=='source':
            value=step.get('value')
            if not isinstance(value,str) or not value.strip() or len(value)>160:raise ValueError('Eingangsname erforderlich.')
            item['value']=value.strip()
        result.append(item)
    if sum(step['delay'] for step in result)>MAX_TOTAL_DELAY:raise ValueError('Maximal 900 Sekunden Wartezeit pro Ablauf.')
    return result

def save(path, room, aid, values, known):
    name = str(values.get('name', '')).strip()
    if not 1 <= len(name) <= 64 or any(ord(x)<32 for x in name):
        raise ValueError('Name muss 1–64 Zeichen enthalten.')
    icon = values.get('icon', 'other')
    if icon not in ICONS: raise ValueError('Ungültiges Symbol.')
    row = {'name': name, 'icon': icon,
           'start_steps': validate_steps(sequence(values,'start'),'start',known),
           'stop_steps': validate_steps(sequence(values,'stop'),'stop',known),
           'player': check_entity(values.get('player'), {'media_player'}, known)}
    with _LOCK, badgeware.locked(path) as doc:
        if (str(path),room) in _BUSY:raise ValueError('Ablauf läuft noch. Bitte zuerst abwarten.')
        if room not in doc.get('room_control_rooms', {}): raise ValueError('Unbekannter Raum.')
        registry=doc.setdefault('av_activities', {})
        rows=registry.setdefault(room, {})
        if aid and aid not in rows: raise ValueError('Aktivität nicht gefunden.')
        if not aid and len(rows)>=MAX_ACTIVITIES: raise ValueError('Maximal 12 Aktivitäten pro Raum.')
        aid=aid or uuid.uuid4().hex
        rows[aid]=row
        atomic_write_json(path,doc,mode=0o600)
    return aid

def delete(path, room, aid):
    with _LOCK, badgeware.locked(path) as doc:
        if (str(path),room) in _BUSY:raise ValueError('Ablauf läuft noch. Bitte zuerst abwarten.')
        rows=activities(doc,room)
        if aid not in rows: raise ValueError('Aktivität nicht gefunden.')
        del rows[aid]
        if not rows: doc['av_activities'].pop(room,None)
        atomic_write_json(path,doc,mode=0o600)

def permissions(path, keys):
    with badgeware.locked(path) as doc:
        allowed={key for key,item in badgeware.entries(doc).items() if eligible(item)}
        if not set(keys)<=allowed: raise ValueError('Geräteliste geändert.')
        for key in allowed:
            doc['badgeware'][key]['av_enabled']=key in keys
        atomic_write_json(path,doc,mode=0o600)

def scope(path, header, room):
    doc=badgeware.load(path)
    key,item=tufty_power.authorized(doc,header)
    if key is None or not enabled(doc,key,item): raise PermissionError()
    if room not in badgeware.presto_room_choices(doc,key): raise PermissionError()
    return activities(doc,room)

def live(ha, player):
    row=read_one(ha.state,player)
    if not row or row.get('state') in ('unknown','unavailable'): return {'available':False}
    a=row.get('attributes') or {}
    features=a.get('supported_features',0)
    if type(features) is not int: features=0
    sources=a.get('source_list')
    return {'available':True,'name':str(a.get('friendly_name') or player),'state':str(row.get('state','')),
            'source':str(a.get('source') or ''),'sources':[s for s in sources if isinstance(s,str) and len(s)<=160][:60] if isinstance(sources,list) and features&2048 else [],
            'volume':a.get('volume_level') if type(a.get('volume_level')) in (int,float) and 0<=a['volume_level']<=1 else None,
            'volume_step':bool(features&1024),'volume_set':bool(features&4),
            'mute':a.get('is_volume_muted') if features&8 and type(a.get('is_volume_muted')) is bool else None}

def snapshot(path, room, rows, private):
    k=(str(path),room)
    with _LOCK:
        last=dict(_RECENT.get(k,{})); busy=k in _BUSY
    if last.get('id') not in rows: last={}
    deadline=last.pop('wait_until',None)
    if last.get('phase')=='waiting' and deadline is not None:
        import math
        last['wait_seconds']=max(0,math.ceil(deadline-time.monotonic()))
    result={'room':room,'activities':[{'id':aid,'name':v['name'],'icon':v['icon'],'can_stop':bool(sequence(v,'stop')),'has_player':bool(v.get('player'))} for aid,v in rows.items()],
            'last':{key:value for key,value in last.items() if key!='at'},'busy':busy}
    selected=rows.get(last.get('id'),{})
    if selected.get('player') and last.get('action')=='start' and last.get('status')=='sent':
        try: result['player']=live(HA(private),selected['player'])
        except Exception: result['player']={'available':False}
    return result

def invoke(ha, row, action, value):
    player=check_entity(row.get('player'),{'media_player'},{row.get('player')},True)
    state=live(ha,player)
    if not state['available'] or state['state'] in ('off','standby'): raise ValueError('Wiedergabegerät nicht bereit.')
    data={'entity_id':player}
    if action=='source' and isinstance(value,str) and value in state['sources']:
        service='select_source';data['source']=value
    elif action in ('volume_up','volume_down') and state['volume_step']:
        service=action
    elif action=='volume' and state['volume_set'] and type(value) in (int,float) and 0<=value<=100:
        service='volume_set';data['volume_level']=value/100
    elif action=='mute' and type(value) is bool and state['mute'] is not None:
        service='volume_mute';data['is_volume_muted']=value
    else: raise ValueError('Funktion nicht verfügbar.')
    ha.service('media_player',service,data)

def execute_step(ha, step):
    eid=step['entity'];domain=entity_id(eid).split('.')[0];action=step['action']
    if domain not in START_DOMAINS:raise ValueError('Ungültige Entität.')
    if domain=='ir':
        if action!='on':raise ValueError('Ungültiger IR-Befehl.')
        av_ir.send(ha,step['_ir']);return
    if action=='source' and domain=='media_player':
        invoke(ha,{'player':eid},'source',step.get('value'));return
    if action=='on':service='turn_on'
    elif action=='off' and domain in ('switch','media_player'):service='turn_off'
    else:raise ValueError('Ungültige Aktion.')
    ha.service(domain,service,{'entity_id':eid})

def step_display(step):
    eid=step['entity']
    return {'step_name':(' · '.join(str(step['_ir'].get(k,'')) for k in ('device','name')).strip(' ·') or 'IR') if '_ir' in step else eid.split('.',1)[-1].replace('_',' ').strip(),
            'step_action':step['action'], 'step_source':step.get('value','')}

def execute_sequence(key, aid, phase, steps, private):
    """Bounded background job. Abort remaining steps on first failure."""
    try:
        ha=HA(private)
        for i,step in enumerate(steps,1):
            with _LOCK:
                _RECENT[key].update(step=i,phase='waiting' if step['delay'] else 'sending',wait_seconds=step['delay'],wait_until=time.monotonic()+step['delay'],**step_display(step))
            if step['delay']:time.sleep(step['delay'])
            # Room and IR registry can change during a delay, even though
            # editing the activity itself is blocked while it runs.
            doc=badgeware.load(key[0])
            row=activities(doc,key[1]).get(aid)
            if not row:raise ValueError('Aktivität oder Raum entfernt.')
            current=sequence(row,phase)
            if validate_steps(current,phase,{s.get('entity') for s in current if isinstance(s,dict)}) != [{k:v for k,v in s.items() if k!='_ir'} for s in steps]:
                raise ValueError('Aktivität wurde geändert.')
            if '_ir' in step and av_ir.commands(doc,key[1]).get(step['entity'])!=step['_ir']:
                raise ValueError('IR-Befehl wurde geändert.')
            with _LOCK:_RECENT[key].update(phase='sending',wait_seconds=0)
            execute_step(ha,step)
        with _LOCK:_RECENT[key].update(status='sent',phase='',at=time.monotonic())
    except Exception:
        with _LOCK:_RECENT[key].update(status='failed',phase='',at=time.monotonic(),wait_seconds=0)
    finally:
        with _LOCK:_BUSY.discard(key)

def command(path, room, rows, data, private):
    aid=data.get('id');action=data.get('action')
    if not isinstance(aid,str) or aid not in rows or not isinstance(action,str): raise ValueError('Ungültige Aktivität.')
    k=(str(path),room)
    with _LOCK:
        if k in _BUSY: raise BlockingIOError()
        if activities(badgeware.load(path),room).get(aid)!=rows[aid]:raise ValueError('Aktivität wurde geändert.')
        previous=_RECENT.get(k,{})
        if action in ('start','stop'):
            steps=sequence(rows[aid],action)
            if not steps:raise ValueError('Keine Aktion eingerichtet.')
            # Validate persisted data too, including legacy data. Never replay after restart.
            steps=validate_steps(steps,action,{s.get('entity') for s in steps if isinstance(s,dict)})
            if previous.get('id')==aid and previous.get('action')==action and time.monotonic()-previous.get('at',0)<2:raise BlockingIOError()
            ir_rows=av_ir.commands(badgeware.load(path),room)
            for step in steps:
                if step['entity'].startswith('ir.'):
                    if step['entity'] not in ir_rows:raise ValueError('IR-Befehl nicht verfügbar.')
                    step['_ir']=dict(ir_rows[step['entity']])
                    from curnt.services.av_ir_learning import busy
                    if busy(step['_ir']['bridge']):raise BlockingIOError('IR-Bridge beschäftigt.')
            _BUSY.add(k)
            _RECENT[k]={'id':aid,'action':action,'at':time.monotonic(),'status':'running','step':1,'total':len(steps),'phase':'waiting' if steps[0]['delay'] else 'sending','wait_seconds':steps[0]['delay'],'wait_until':time.monotonic()+steps[0]['delay'],**step_display(steps[0])}
            try:
                threading.Thread(target=execute_sequence,args=(k,aid,action,steps,private),daemon=True,name='curnt-av').start()
            except Exception:
                _BUSY.discard(k);_RECENT[k].update(status='failed',phase='');raise
            return {'accepted':True,'confirmed':False,'queued':True}
        if previous.get('id')!=aid or previous.get('action')!='start' or previous.get('status')!='sent':
            raise ValueError('Aktivität zuerst starten.')
        _BUSY.add(k)
    try:
        invoke(HA(private),rows[aid],action,data.get('value'))
        return {'accepted':True,'confirmed':False}
    finally:
        with _LOCK: _BUSY.discard(k)

def handle(h,path,method,private):
    try:
        q=parse_qs(urlsplit(h.path).query)
        if method=='POST':
            size=int(h.headers.get('Content-Length','0'))
            if not 0<size<=4096: raise ValueError('Ungültige Anfrage.')
            data=json.loads(h.rfile.read(size))
            if not isinstance(data,dict): raise ValueError('Ungültige Anfrage.')
            room=data.get('room')
        else: room=(q.get('room') or [''])[0]
        if not isinstance(room,str): raise ValueError('Ungültiger Raum.')
        rows=scope(path,h.headers.get('Authorization'),room)
        result=command(path,room,rows,data,private) if method=='POST' else snapshot(path,room,rows,private)
        return h.send_json(result)
    except PermissionError: return h.send_json({'error':'Nicht freigegeben'},403)
    except BlockingIOError: return h.send_json({'error':'Aktion läuft bereits.'},409)
    except (ValueError,TypeError,KeyError): return h.send_json({'error':'Aktion oder Konfiguration nicht verfügbar.'},400)
    except Exception: return h.send_json({'error':'Home Assistant nicht erreichbar oder Befehl nicht bestätigt.'},503)
