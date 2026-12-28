"""Small master-side read-only home health projection.

HA data comes from the existing runtime cache; never fetch the HA catalogue
from a remote request. Only an independently paired Hue bridge is probed.
Neither absence, a sleeping sensor nor an old battery value proves a hub fault.
"""
from __future__ import annotations
from pathlib import Path
import hashlib, html, time, json, logging
from datetime import datetime
from collections import defaultdict
from curnt.atomic_io import atomic_write_json

LOG = logging.getLogger(__name__)
FILE = 'home_health.json'
MAX_AGE = 150
BATTERY_LOW = 15
CONTROL = {'light','switch','climate','cover','fan','humidifier','lock','valve','alarm_control_panel'}
READINGS = {'temperature','humidity','motion','occupancy','presence','door','window','opening','smoke','moisture','gas','carbon_monoxide','illuminance','water','power','energy','aqi','carbon_dioxide'}
BAD = {'unknown','unavailable',None,''}


def read(root):
    try:
        data=json.loads((Path(root)/FILE).read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError): return {}


def label(value):
    return str(value or '')[:120]


def scope(private):
    ha=private.get('home_assistant') or {}
    return hashlib.sha256((str(ha.get('url',''))+'\0'+str(ha.get('token',''))).encode()).hexdigest()


def row_meta(row):
    return row.get('_curnt') or {}


def relevant(row):
    eid=row.get('entity_id',''); domain=eid.split('.')[0]
    return domain in CONTROL or (domain in ('sensor','binary_sensor') and (row.get('attributes') or {}).get('device_class') in READINGS)


def incident(key,name,de,en,entities=(),severity='warning',detail='',detail_en=''):
    return {'id':key,'name':label(name),'de':de,'en':en,'entities':sorted(set(entities)),
            'severity':severity,'detail':detail,'detail_en':detail_en}


def power_key(row):
    """Stable HA device identity; entity ID only when registry metadata is absent."""
    dev=row_meta(row).get('device_id')
    return 'device:'+dev if isinstance(dev,str) and dev else 'entity:'+row['entity_id']


def monitored_devices(states):
    devices={}
    for row in states:
        eid=row.get('entity_id','')
        if not isinstance(eid,str) or '.' not in eid:continue
        # Registry devices are selectable regardless of their entity domains.
        # Entity-only identities are included when the health monitor uses them.
        if not row_meta(row).get('device_id') and not (relevant(row) or connectivity(row) or eid.startswith('media_player.')):continue
        key=power_key(row)
        name=label(row_meta(row).get('device_name') or (row.get('attributes') or {}).get('friendly_name') or eid)
        item=devices.setdefault(key,{'name':name,'entities':[]})
        if eid not in item['entities']:item['entities'].append(eid)
    return devices


def connectivity(row):
    return row.get('entity_id','').startswith('binary_sensor.') and (row.get('attributes') or {}).get('device_class')=='connectivity'


def power_policy(root, current_scope):
    from curnt.services import badgeware
    policy=badgeware.load(Path(root)/'tufty_music.json').get('home_health_power') or {}
    if not isinstance(policy,dict) or policy.get('scope')!=current_scope:return {}
    items=policy.get('devices')
    return items if isinstance(items,dict) else {}


def set_power_policy(root, private, key, enable):
    """Only administrators choose known registry devices; persist in backed-up settings."""
    from curnt.services import badgeware
    root=Path(root); current_scope=scope(private); snap=fresh_snapshot(root,private)
    known=snap.get('monitored_devices') or snap.get('light_devices') or {}
    path=root/'tufty_music.json'
    with badgeware.locked(path) as config:
        previous=config.get('home_health_power') or {}
        selected=dict(previous['devices']) if isinstance(previous,dict) and previous.get('scope')==current_scope and isinstance(previous.get('devices'),dict) else {}
        keys=list(dict.fromkeys(key if isinstance(key,list) else [key]))
        if not keys or len(keys)>500 or any(not isinstance(k,str) or not k for k in keys):raise ValueError('Bitte mindestens ein Gerät auswählen.')
        if enable:
            if snap.get('ha')!='ok' or any(k not in known for k in keys):raise ValueError('Gerät nicht mehr eindeutig erkannt. Bitte Übersicht aktualisieren.')
            for k in keys:selected[k]=known[k]['name']
        elif all(k in selected for k in keys):
            for k in keys:selected.pop(k)
        else:raise ValueError('Keine solche Einstellung vorhanden.')
        config['home_health_power']={'scope':current_scope,'devices':selected}
        atomic_write_json(path,config,mode=0o600)
    # Apply on the next scheduled worker check without pretending the device recovered.
    # The snapshot itself remains read-only and policy is evaluated on each sample.


def optional_entities(states, selected):
    return {r['entity_id'] for r in states if isinstance(r.get('entity_id'),str)
            and power_key(r) in selected}


def analyse(states, previous_batteries=None, optional_power=()):
    """Pure projection: only registry IDs establish physical-device relations."""
    by_device=defaultdict(list)
    roots={}
    batteries={}
    old=previous_batteries or {}
    for row in states:
        eid=row.get('entity_id','')
        if not isinstance(eid,str) or '.' not in eid:continue
        meta=row_meta(row); dev=meta.get('device_id') or eid
        by_device[dev].append(row)
        root=meta.get('root_device_id')
        if meta.get('device_id') and root and root!=dev:
            roots[dev]=(root,label(meta.get('root_device_name') or 'Hub'))
        a=row.get('attributes') or {}; dc=a.get('device_class')
        if dc=='battery' and eid.startswith('sensor.') and a.get('unit_of_measurement')=='%':
            try:
                value=float(row.get('state'))
                if 0<=value<=100:
                    batteries[eid]={'device':dev,'value':value,'at':label(row.get('last_updated') or row.get('last_changed'))}
            except (TypeError,ValueError):pass
            if eid not in batteries and old.get(eid,{}).get('device')==dev:batteries[eid]=old[eid]
    faults={}; grouped=defaultdict(list); out=[]; optional=set(optional_power)
    # A selected device may be intentionally offline. Upstream connectivity
    # evidence and battery faults are never suppressed by this policy.
    explicit_off={dev for dev,rows in by_device.items() if any(
        connectivity(r) and r.get('state')=='off' for r in rows)}
    optional_only={dev for dev,rows in by_device.items() if rows and all(r['entity_id'] in optional for r in rows)}
    explicit_off-=optional_only-{root for root,_ in roots.values()}
    for dev,rows in by_device.items():
        # HA connectivity sensors are explicit evidence, not inferred heartbeat.
        watched=[r for r in rows if relevant(r)]
        upstream_off=dev in roots and roots[dev][0] in explicit_off
        bad=[r for r in watched if r.get('state')=='unavailable' and (r['entity_id'] not in optional or upstream_off)]
        if bad:
            faults[dev]=bad
            if dev in roots:grouped[roots[dev][0]].append(dev)
    covered=set()
    for root,children in grouped.items():
        if root not in explicit_off and len(children)<2:continue
        name=roots[children[0]][1]
        ids=[r['entity_id'] for d in children for r in faults[d]]
        confirmed=root in explicit_off
        de='Hub meldet Verbindungsstörung' if confirmed else 'Mögliche Hub-Störung'
        en='Hub reports a connection fault' if confirmed else 'Possible hub outage'
        group=incident('hub:'+root,name,de,en,ids,'fault' if confirmed else 'warning',
                       f'{len(children)} Geräte betroffen',f'{len(children)} devices affected')
        group['affected']=[]
        for child in children:
            r=by_device[child][0]
            readings=[v for v in batteries.values() if v['device']==child]
            last=min(readings,key=lambda v:v['value']) if readings else None
            group['affected'].append({'name':label(row_meta(r).get('device_name') or (r.get('attributes') or {}).get('friendly_name') or r['entity_id']),
                                      'battery':last['value'] if last else None,'at':last['at'] if last else ''})
        out.append(group)
        covered.update(children)
        if confirmed:covered.add(root)
    for dev,rows in by_device.items():
        first=rows[0];meta=row_meta(first)
        name=meta.get('device_name') or (first.get('attributes') or {}).get('friendly_name') or dev
        affected=[r['entity_id'] for r in rows if relevant(r)]
        reports=[v for v in batteries.values() if v['device']==dev]
        # An unavailable battery sensor contributes historical context only.
        last=min(reports,key=lambda v:v['value']) if reports else None
        detail=(f"Batterie zuletzt {last['value']:g} %" + (f" · {last['at'][:16].replace('T',' ')}" if last['at'] else '')) if last else ''
        detail_en=(f"Last battery reading {last['value']:g} %" + (f" · {last['at'][:16].replace('T',' ')}" if last['at'] else '')) if last else ''
        if dev not in covered and (dev in faults or dev in explicit_off):
            ids=[r['entity_id'] for r in faults.get(dev,[])]
            if dev in explicit_off:ids.extend(r['entity_id'] for r in rows if connectivity(r) and r.get('state')=='off')
            out.append(incident('device:'+dev,name,'Gerät meldet Verbindungsstörung' if dev in explicit_off else 'Gerät nicht verfügbar',
                                'Device reports a connection fault' if dev in explicit_off else 'Device unavailable',ids or affected,'fault',detail,detail_en))
        current=[batteries[r['entity_id']]['value'] for r in rows if r['entity_id'] in batteries and r.get('state') not in BAD and (r.get('attributes') or {}).get('device_class')=='battery']
        low=any(r['entity_id'].startswith('binary_sensor.') and (r.get('attributes') or {}).get('device_class')=='battery' and r.get('state')=='on' for r in rows)
        if low or any(v<=BATTERY_LOW for v in current):
            out.append(incident('battery:'+dev,name,'Batterie schwach','Low battery',affected,'warning',detail,detail_en))
    return out,batteries


def update_history(previous, active, now, keep=()):
    """Bounded incident history. A lost upstream source is not recovery."""
    before={r['id']:r for r in previous.get('open',[])}
    history=list(previous.get('history',[]))
    current=[]
    for row in active:
        row=dict(row)
        row['since']=before.get(row['id'],{}).get('since',now)
        current.append(row)
    keys={r['id'] for r in current}
    for key,row in before.items():
        if key in keys:continue
        if key in keep or any(prefix.endswith(':') and key.startswith(prefix) for prefix in keep):current.append(row);continue
        history.insert(0,{**row,'ended':now})
    return current,history[:60]


def sample(root, private, states, stamp, runtime, *, now=None, hue=None, config_mtime=0):
    """Publish a bounded snapshot; stale data cannot become a fresh diagnosis."""
    from curnt.features import home_assistant_enabled
    now=int(time.time() if now is None else now)
    prior=read(root); current_scope=scope(private)
    if prior.get('scope')!=current_scope:prior={}
    configured=home_assistant_enabled(private) and bool((private.get('home_assistant') or {}).get('url') and (private.get('home_assistant') or {}).get('token'))
    fresh=bool(stamp and 0<=now-stamp<=MAX_AGE and stamp>=config_mtime)
    runtime_fresh=bool(runtime.get('updated_at') and 0<=now-runtime['updated_at']<=MAX_AGE and runtime['updated_at']>=config_mtime)
    ha='disabled' if not configured else 'offline' if runtime_fresh and runtime.get('connected') is False else 'ok' if fresh and runtime_fresh and runtime.get('connected') is True else 'unknown'
    active=[]; battery=prior.get('batteries',{}); keep=[]
    selected=power_policy(root,current_scope)
    devices=monitored_devices(states) if ha=='ok' else {}
    optional=optional_entities(states,selected) if ha=='ok' else set()
    allowed_offline={r['entity_id'] for r in states if r.get('entity_id') in optional and (r.get('state')=='unavailable' or connectivity(r) and r.get('state')=='off')}
    # Do not keep a reclassified incident as an open fault, nor falsely record a recovery.
    if ha=='offline':
        active.append(incident('ha','Home Assistant','Verbindung nicht verfügbar','Connection unavailable',severity='fault'))
    elif ha=='ok':
        found,battery=analyse(states,battery,optional);active.extend(found)
        active_ids={r['id'] for r in active}
        if allowed_offline:
            reclassified=[r for r in prior.get('open',[]) if r['id'] not in active_ids
                           and r['id'].startswith(('device:','hub:')) and set(r.get('entities',[])) & allowed_offline]
            if reclassified:
                prior={**prior,'open':[r for r in prior.get('open',[]) if r not in reclassified],
                       'history':[{**r,'ended':now,'ended_reason':'policy'} for r in reclassified]+prior.get('history',[])}
    if ha in ('offline','unknown'):keep.extend(['hub:','device:','battery:'])
    if ha=='unknown':keep.append('ha')
    if ha=='ok':
        # No battery measurement is not a measured recovery.
        battery_reported=set()
        entity_reported={r['entity_id'] for r in states if isinstance(r.get('entity_id'),str) and r.get('state') not in BAD}
        for r in states:
            if (r.get('attributes') or {}).get('device_class')=='battery' and r.get('state') not in BAD:
                eid=r.get('entity_id','');dev=row_meta(r).get('device_id') or eid
                if eid.startswith('binary_sensor.') and r.get('state') in ('on','off') or eid in battery and battery[eid].get('at')==label(r.get('last_updated') or r.get('last_changed')):
                    battery_reported.add(dev)
        for old in prior.get('open',[]):
            key=old['id']
            if key.startswith('battery:') and key[8:] not in battery_reported:keep.append(key)
            elif key.startswith(('device:','hub:')) and old.get('entities') and not set(old['entities']).issubset(entity_reported):keep.append(key)

    if hue and hue.get('status')=='offline':
        active.append(incident('hue','Philips Hue Bridge','Bridge-Verbindung nicht verfügbar','Bridge connection unavailable',severity='fault'))
    elif hue and hue.get('status')=='unknown':keep.append('hue')
    opened,history=update_history(prior,active,now,keep)
    visible_ids={r['id'] for r in active}
    visible=[r for r in opened if r['id'] in visible_ids]
    doc={'at':now,'ha':ha,'ha_at':stamp if fresh else None,'scope':current_scope,'hue':hue or {},
         'open':opened,'incidents':visible,'history':history,'batteries':battery,'monitored_devices':devices,'optional_power_entities':sorted(optional),'expected_offline':sorted(allowed_offline),
         'sensor_areas':{r['entity_id']:row_meta(r).get('area_id') for r in states if ha=='ok' and relevant(r) and r['entity_id'].startswith(('sensor.','binary_sensor.')) and row_meta(r).get('area_id')}}
    atomic_write_json(Path(root)/FILE,doc,mode=0o600)
    return doc


def tick(root):
    from curnt.web_setup import read_private, CONFIG_PATH
    from curnt.web_setup_cache import load_ha_entity_cache, HA_RUNTIME_STATUS_PATH
    from curnt.services import hue_bridge
    from curnt.services.hue_api import Hue
    now=int(time.time()); prior=read(root)
    if 0<=now-prior.get('at',0)<30:return
    private=read_private()
    try:runtime=json.loads(HA_RUNTIME_STATUS_PATH.read_text())
    except (OSError,ValueError):runtime={}
    states,stamp=load_ha_entity_cache()
    hue={}
    try:
        connection=hue_bridge.connection(root)
        if connection:
            identity=hashlib.sha256(str(connection.get('id','')).encode()+str(connection.get('ip','')).encode()+str(connection.get('key','')).encode()).hexdigest()
            cached=prior.get('hue',{})
            if cached.get('identity')==identity and 0<=now-cached.get('at',0)<120:hue=cached
            else:
                try:
                    Hue(connection).get('bridge');status='ok'
                except Exception:status='offline'
                hue={'identity':identity,'status':status,'at':now}
    except Exception: hue={'status':'unknown','at':now}
    sample(root,private,states,stamp,runtime,now=now,hue=hue,config_mtime=CONFIG_PATH.stat().st_mtime)


def fresh_snapshot(root, private=None):
    doc=read(root)
    if not 0<=time.time()-doc.get('at',0)<=MAX_AGE:return {}
    if private is not None and doc.get('scope')!=scope(private):return {}
    return doc


def diagnostics_for(doc,eid):
    rows=[r for r in doc.get('incidents',[]) if eid in r.get('entities',[])]
    rows.sort(key=lambda r:(not r['id'].startswith('hub:'),r['severity']!='fault',r['id']))
    if not rows:
        if eid in doc.get('expected_offline',[]):
            return optional_power_hint()
        return {}
    row=rows[0]
    # No other room names, entities, counts, or raw registry IDs on remote clients.
    prefix=row['name']+': ' if row['id'].startswith('hub:') else ''
    return {'de':label(prefix+row['de']), 'en':label(prefix+row['en']), 'severity':row['severity']}


def optional_power_hint():
    return {'de':'Nicht erreichbar · zeitweise normal','en':'Unavailable · temporarily expected','severity':'neutral'}


def annotate(doc,device):
    hint=diagnostics_for(doc,device['id'])
    if not device.get('available'):
        if not hint or hint.get('severity')=='warning' and hint.get('de')=='Batterie schwach':
            hint=(optional_power_hint() if device['id'] in doc.get('optional_power_entities',[])
                  else {'de':'Gerät nicht verfügbar','en':'Device unavailable','severity':'fault'})
    elif hint and not hint['de'].endswith('Batterie schwach'):
        hint={} # live available state takes precedence over stale outage snapshot
    device['diagnostic']=hint
    return device


def room_alerts(doc, room, ids):
    # Explicitly mapped HA area permits read-only sensor health, not control
    # access. Hidden control entities and other room information stay private.
    allowed=set(ids)
    if room.get('area'):
        allowed.update(eid for eid,area in doc.get('sensor_areas',{}).items() if area==room['area'])
    result=[]
    for row in doc.get('incidents',[]):
        if row['id']=='ha' or allowed.intersection(row.get('entities',[])):
            result.append({'de':label(row['name']+': '+row['de']),
                           'en':label(row['name']+': '+row['en']),'severity':row['severity']})
    return result[:8]


def render(root, language='de'):
    en=language=='en';t=lambda de,eng:eng if en else de;esc=lambda s:html.escape(str(s),quote=True)
    doc=fresh_snapshot(root)
    rows=doc.get('incidents',[])
    ha=doc.get('ha','unknown'); hue=doc.get('hue',{}).get('status')
    marker={'ok':('●',t('Verbunden','Connected'),'#21834e'),'offline':('●',t('Nicht verfügbar','Unavailable'),'#b14b4b'),'unknown':('○',t('Status unbekannt','Status unknown'),'#85857d')}
    status=t('Keine Auffälligkeiten in den geprüften Verbindungen','No issues in checked connections') if doc and ha=='ok' and not rows and not doc.get('open') and hue not in ('unknown','offline') else t('Status wird geprüft','Checking status') if not doc or ha=='unknown' else t('Keine weiteren Hinweise','No further alerts')
    def item(name,st):
        mark,desc,color=marker.get(st,marker['unknown'])
        return '<div class="silk-discovery-row"><span style="color:'+color+'">'+mark+'</span><div><strong>'+esc(name)+'</strong><small>'+esc(desc)+'</small></div></div>'
    def fault(row, historical=False):
        de,en_text=row['de'],row['en']
        detail=row.get('detail_en' if en else 'detail','')
        start=datetime.fromtimestamp(row['since']).strftime('%d.%m. %H:%M')
        when=(t('Seit ','Since ')+start if not historical else start+' – '+datetime.fromtimestamp(row['ended']).strftime('%d.%m. %H:%M'))
        reclassified=row.get('ended_reason')=='policy'
        if reclassified:when+=' · '+t('Bewertung geändert','Classification changed')
        link='/?page=integrations#ha-integration' if row['id']=='ha' else '/?page=integrations#hue-system' if row['id']=='hue' else '/?page=rooms'
        return '<div class="silk-discovery-row"><span style="color:'+('#b14b4b' if row['severity']=='fault' and not historical else '#a77b32')+'">'+('○' if reclassified else '✓' if historical else '!')+'</span><div><strong>'+esc(row['name'])+'</strong><small>'+esc(t(de,en_text)+(' · '+detail if detail else '')+' · '+when)+'</small></div>'+('' if historical else '<a href="'+link+'">'+t('Prüfen','Review')+'</a>')+'</div>'
    out='<section class="silk-discovery" id="home-health"><h2>'+t('Zuhause-Status','Home status')+'</h2>'
    if doc and len(doc.get('open',[]))>len(rows):status=t('Einige Zustände noch nicht verifizierbar','Some states not yet verifiable')
    out+='<p>'+esc((str(len(rows))+' '+t('aktuelle Hinweise','active alerts')) if rows else status)+'</p>'
    out+=item('CURNT Master','ok')
    if ha!='disabled' and not any(r['id']=='ha' for r in rows):out+=item('Home Assistant',ha)
    if hue and not any(r['id']=='hue' for r in rows):out+=item('Philips Hue Bridge',hue)
    for row in rows:
        out+=fault(row)
        if row.get('affected'):
            out+='<details><summary>'+t('Betroffene Geräte','Affected devices')+'</summary><ul>'
            for device in row['affected']:
                value=device.get('battery')
                desc=(t(' · Batterie zuletzt ',' · Last battery reading ')+f'{value:g} %'+(' · '+device['at'] if device.get('at') else '')) if value is not None else t(' · Batteriestatus unbekannt',' · Battery status unknown')
                out+='<li>'+esc(device['name']+desc)+'</li>'
            out+='</ul></details>'
    if doc.get('at'):out+='<small>'+t('Letzte Prüfung: ','Last check: ')+datetime.fromtimestamp(doc['at']).strftime('%d.%m. %H:%M')+'</small>'
    if doc.get('history'):out+='<details><summary>'+t('Störungsverlauf','Incident history')+'</summary>'+''.join(fault(r,True) for r in doc['history'][:20])+'</details>'
    return out+'</section>'

def render_power_settings(root, csrf, private, language='de'):
    t=lambda de,en:en if language=='en' else de
    esc=lambda v:html.escape(str(v),quote=True)
    snap=fresh_snapshot(root,private); selected=power_policy(root,scope(private))
    known=snap.get('monitored_devices') or snap.get('light_devices') or {}
    if not known and not selected:return ''
    def form(operation, body):
        return ('<form method="post" action="/system/device-inventory" class="silk-power-policy-form">'
                '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'">'
                '<input type="hidden" name="return_page" value="start">'
                '<input type="hidden" name="operation" value="'+operation+'">'+body+'</form>')
    out='<section class="silk-discovery" id="home-power-settings"><details><summary>'+t('Zeitweise nicht verfügbare Geräte','Devices that may be temporarily unavailable')+'</summary>'
    out+='<p class="hint">'+t('Ausgewählte Geräte dürfen zeitweise nicht erreichbar sein (z. B. ausgeschaltete Fernseher, Lautsprecher oder Leuchten). Die Regel gilt für alle Entitäten des zugeordneten Geräts. Echte Hub- und Home-Assistant-Störungen sowie Batteriewarnungen bleiben sichtbar.','Selected devices may be temporarily unavailable (e.g. powered-off TVs, speakers or lights). This rule applies to all associated entities. Actual hub and Home Assistant faults and battery warnings remain visible.')+'</p>'
    for key,name in sorted(selected.items(),key=lambda item:str(item[1]).casefold()):
        out+=form('health_power_remove','<div class="silk-discovery-row"><span>○</span><strong>'+esc(name)+'</strong><input type="hidden" name="power_device" value="'+esc(key)+'"><button class="secondary">'+t('Entfernen','Remove')+'</button></div>')
    available=[(k,v) for k,v in known.items() if k not in selected]
    if available:
        options=''.join('<label><input type="checkbox" name="power_device" value="'+esc(key)+'"> '+esc(value['name'])+'</label>' for key,value in sorted(available,key=lambda item:item[1]['name'].casefold()))
        out+=form('health_power_add','<input type="search" class="health-device-search" placeholder="'+t('Geräte suchen …','Find devices …')+'" aria-label="'+t('Geräte suchen','Find devices')+'"><div class="silk-power-device-list">'+options+'</div><button class="secondary">'+t('Nichtverfügbarkeit für ausgewählte Geräte zulassen','Allow unavailability for selected devices')+'</button>')
    elif not selected:out+='<p class="hint">'+t('Keine Geräte erkannt.','No devices detected.')+'</p>'
    return out+'''</details></section><script>(()=>{const q=document.querySelector('#home-power-settings .health-device-search');if(q)q.addEventListener('input',()=>{const v=q.value.trim().toLocaleLowerCase();q.nextElementSibling.querySelectorAll('label').forEach(l=>{l.hidden=!l.textContent.toLocaleLowerCase().includes(v);l.style.display=l.hidden?'none':'';});});})();</script>'''
