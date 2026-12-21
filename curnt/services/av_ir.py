"""Local IR catalogue and scoped ESPHome command registry.

OpenInfrared data is imported separately by the operator. CURNT never downloads
or sends codes on its own, and exposes no arbitrary HA service calls.
"""
import io
import json
import re
import uuid
import zipfile
from urllib.request import urlopen
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware

SOURCE='https://github.com/openinfrared/database'
ZIP_URL=SOURCE+'/archive/refs/heads/main.zip'
MAX_ZIP=32*1024*1024
MAX_DATA=96*1024*1024
_SERVICE=re.compile(r'[a-z0-9_]{1,100}_send_pronto\Z')

def pronto(raw):
    if not isinstance(raw,str) or len(raw)>10240:
        raise ValueError('Ungültiger Pronto-Hex-Code.')
    tokens=raw.split()
    if not 6<=len(tokens)<=2048 or any(not re.fullmatch('[0-9A-Fa-f]{4}',t) for t in tokens):
        raise ValueError('Pronto-Hex benötigt vierstellige Hex-Wörter.')
    n=[int(t,16) for t in tokens]
    if n[0]!=0 or not n[1] or n[2]+n[3]==0 or len(n)!=4+2*(n[2]+n[3]):
        raise ValueError('Nur vollständige modulierte Pronto-Rohcodes (0000) werden unterstützt.')
    period=n[1]*.241246
    if not 20000<=1e6/period<=70000 or any(w==0 for w in n[4:]) or sum(n[4:])*period>5e6 or any(w*period>100000 for w in n[4::2]):
        raise ValueError('IR-Signal außerhalb des unterstützten Bereichs.')
    return ' '.join(t.upper() for t in tokens)

def bridge_capabilities(ha):
    """Discover only the named ESPHome IR service contract, not arbitrary services."""
    services={}
    for domain in ha.request('/api/services'):
        if domain.get('domain')=='esphome':
            services.update(domain.get('services') or {})
    def has_field(service,field):
        detail=services.get(service)
        return isinstance(detail,dict) and field in (detail.get('fields') or {})
    senders={service:service.removesuffix('_send_pronto').replace('_',' ')
             for service in services if _SERVICE.fullmatch(service) and has_field(service,'data')}
    learners={service:label for service,label in senders.items()
              if has_field(service.removesuffix('_send_pronto')+'_learn_pronto','nonce')
              and has_field(service.removesuffix('_send_pronto')+'_cancel_learning','nonce')}
    return senders,learners

def bridges(ha):
    return bridge_capabilities(ha)[0]

def db_path(path):return path.parent/'av_ir_database.json'
def read_db(path):
    try:
        with db_path(path).open(encoding='utf-8') as f:return json.load(f)
    except (OSError,ValueError):return {}
def parse_zip(data):
    if len(data)>MAX_ZIP:raise ValueError('IR-Datenbank zu groß.')
    models={};skipped=0;total=0;license_text=''
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if len(z.infolist())>30000:raise ValueError('Zu viele Dateien.')
        for item in z.infolist():
            if item.is_dir():continue
            parts=item.filename.split('/')
            if any(p in ('','..','.') for p in parts) or any('\\' in p for p in parts):continue
            if len(parts)==2 and parts[-1]=='LICENSE.txt' and item.file_size<100000:
                license_text=z.read(item).decode('utf-8');continue
            if len(parts)!=4 or not parts[-1].lower().endswith('.json'):continue
            total+=item.file_size
            if total>MAX_DATA:raise ValueError('Entpackte IR-Datenbank zu groß.')
            if item.file_size>1024*1024:skipped+=1;continue
            key='/'.join(parts[1:])[:-5]
            if len(key)>250:skipped+=1;continue
            try:row=json.loads(z.read(item))
            except (ValueError,UnicodeError):skipped+=1;continue
            if not isinstance(row,dict):skipped+=1;continue
            commands={}
            for name,code in row.items():
                if not 1<=len(name)<=120:continue
                try:commands[name]=pronto(code)
                except ValueError:skipped+=1
            if commands:models[key]=commands
    if not models or not license_text:raise ValueError('Keine lesbare OpenInfrared-Datenbank mit Lizenz gefunden.')
    return {'source':SOURCE,'license':license_text,'models':models,'skipped':skipped}

def import_db(path):
    with urlopen(ZIP_URL,timeout=20) as response:
        data=response.read(MAX_ZIP+1)
    result=parse_zip(data)
    atomic_write_json(db_path(path),result,mode=0o600)
    return len(result['models'])

def commands(doc,room):
    if room not in doc.get('room_control_rooms',{}):return {}
    return (doc.get('av_ir_commands') or {}).get(room,{}) or {}

def caption(row):return row['device']+' · '+row['name']
def catalog(doc,room):return {eid:caption(row) for eid,row in commands(doc,room).items()}

def name(value):
    value=str(value).strip()
    if not 1<=len(value)<=80 or any(ord(c)<32 for c in value):raise ValueError('Gerät und Befehl: 1–80 Zeichen.')
    return value

def save(path,room,values,ha,*,learned=False,replace_id=""):
    bridge=values.get('bridge','')
    if bridge not in bridges(ha):raise ValueError('Bitte eine erreichbare ESPHome-IR-Bridge auswählen.')
    model=values.get('model','');command=values.get('command','')
    if model:
        code=read_db(path).get('models',{}).get(model,{}).get(command)
        if not code:raise ValueError('IR-Befehl in der Datenbank nicht gefunden.')
    else:code=values.get('code','')
    row={'device':name(values.get('device','')),'name':name(values.get('name') or command),'bridge':bridge,'code':pronto(code),'model':model,'command':command}
    if learned:row['origin']='learned'
    with badgeware.locked(path) as doc:
        if room not in doc.get('room_control_rooms',{}):raise ValueError('Unbekannter Raum.')
        registry=doc.setdefault('av_ir_commands',{}).setdefault(room,{})
        if replace_id and replace_id not in registry:raise ValueError('Der zu ersetzende Befehl wurde entfernt.')
        if any(eid!=replace_id and old.get('device','').casefold()==row['device'].casefold() and old.get('name','').casefold()==row['name'].casefold() for eid,old in registry.items()):
            raise ValueError('Ein Befehl mit diesem Namen existiert für das Gerät bereits. Bitte neu anlernen oder anders benennen.')
        if not replace_id and len(registry)>=200:raise ValueError('Maximal 200 IR-Befehle pro Raum.')
        eid=replace_id or 'ir.'+uuid.uuid4().hex;registry[eid]=row
        atomic_write_json(path,doc,mode=0o600)
        return eid

def edit(path,room,eid,values,ha):
    bridge=values.get('bridge','')
    if bridge not in bridges(ha):raise ValueError('Bitte eine erreichbare ESPHome-IR-Bridge auswählen.')
    device=name(values.get('device',''));label=name(values.get('name',''))
    with badgeware.locked(path) as doc:
        rows=commands(doc,room)
        if eid not in rows:raise ValueError('IR-Befehl nicht vorhanden.')
        if any(key!=eid and row.get('device','').casefold()==device.casefold() and row.get('name','').casefold()==label.casefold() for key,row in rows.items()):
            raise ValueError('Dieser Befehlsname existiert für das Gerät bereits.')
        rows[eid].update(device=device,name=label,bridge=bridge)
        atomic_write_json(path,doc,mode=0o600)
        
def delete(path,room,eid):
    with badgeware.locked(path) as doc:
        rows=commands(doc,room)
        if eid not in rows:raise ValueError('IR-Befehl nicht vorhanden.')
        from curnt.services.av import activities,sequence
        for activity in activities(doc,room).values():
            if any(step.get('entity')==eid for phase in ('start','stop') for step in sequence(activity,phase)):
                raise ValueError('IR-Befehl wird noch in einer Aktivität verwendet.')
        del rows[eid]
        if not rows:doc['av_ir_commands'].pop(room,None)
        atomic_write_json(path,doc,mode=0o600)

def send(ha,row):
    bridge=row.get('bridge','')
    if not _SERVICE.fullmatch(bridge) or bridge not in bridges(ha):
        raise ValueError('IR-Bridge nicht verfügbar.')
    from curnt.services.av_ir_learning import transmission
    with transmission(bridge):
        ha.service('esphome',bridge,{'data':pronto(row.get('code'))})
