"""Read-only LAN inventory. No credential transmission, pairing or implicit room assignment."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ipaddress, json, socket, threading, time, html, logging
from urllib.parse import urlsplit, urlencode, urljoin
from curnt.atomic_io import atomic_write_json
from curnt.services import dlna_audio

LOG=logging.getLogger(__name__)
CACHE='silk_discovery.json'
TYPES={'_home-assistant._tcp.local.':'home_assistant','_mass._tcp.local.':'music_assistant','_music-assistant._tcp.local.':'music_assistant','_hue._tcp.local.':'hue','_prusalink._tcp.local.':'prusa','_sonos._tcp.local.':'sonos'}
LOCK=threading.Lock()
SCAN_LOCK=threading.RLock()
RUNNING=set()
LAST={}
INTERVAL=300

def local_ip(value):
    try:
        ip=ipaddress.IPv4Address(value)
        return str(ip) if any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')) else ''
    except (ValueError,TypeError):return ''

def clean(value):return ''.join(c for c in str(value or '') if ord(c)>=32)[:160].strip()

def classify(manufacturer,model,name):
    text=' '.join((manufacturer,model,name)).casefold()
    if 'amazon' in manufacturer.casefold() and 'echo' in model.casefold():return 'alexa'
    if 'sonos' in text:return 'sonos'
    if 'sonoro' in text or 'meisterstück' in text or 'meisterstueck' in text:return 'sonoro'
    if 'raumfeld' in text or 'teufel' in text:return 'raumfeld'
    if 'philips hue' in text or 'hue bridge' in text:return 'hue'
    return 'dlna'

def headers(raw):
    lines=raw.decode('latin-1').splitlines()
    if not lines or not lines[0].startswith('HTTP/1.1 200'):return {}
    return {k.lower().strip():v.strip() for line in lines[1:] for k,sep,v in [line.partition(':')] if sep}

def ssdp(timeout=2):
    urls={}; rows=[]
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(.18);sock.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
        for st in ('urn:schemas-upnp-org:device:MediaRenderer:1','urn:schemas-upnp-org:device:ZonePlayer:1','upnp:rootdevice'):
            sock.sendto(('M-SEARCH * HTTP/1.1\r\nHOST:239.255.255.250:1900\r\nMAN:"ssdp:discover"\r\nMX:1\r\nST:'+st+'\r\n\r\n').encode(),('239.255.255.250',1900))
        end=time.monotonic()+timeout
        while time.monotonic()<end and len(urls)<48:
            try: raw,addr=sock.recvfrom(8192)
            except socket.timeout:continue
            h=headers(raw); ip=local_ip(addr[0]); usn=clean(h.get('usn','')).split('::')[0]
            if not ip or not usn:continue
            # Sonos: only use broadcast discovery information; no undocumented control/description endpoints.
            if 'zoneplayer' in h.get('st','').lower() or 'sonos' in h.get('server','').lower() or usn.upper().startswith('UUID:RINCON_'):
                rows.append(dict(kind='sonos',id=usn,name='Sonos',ip=ip,url='',protocol='SSDP'));continue
            try:
                url=dlna_audio.location(h.get('location',''))
                if urlsplit(url).hostname==ip:urls[url]=(ip,usn)
            except (ValueError,TypeError):continue
    def probe(item):
        url,(ip,usn)=item
        try:
            root=dlna_audio.xml(dlna_audio.safe_open(url,timeout=1.5))
            devices=[d for d in root.iter() if d.tag.rsplit('}',1)[-1]=='device']
            out=[]
            for d in devices:
                name=clean(d.findtext('{*}friendlyName'));model=clean(d.findtext('{*}modelName'));maker=clean(d.findtext('{*}manufacturer'));uid=clean(d.findtext('{*}UDN'))
                if not name or not uid:continue
                typ=d.findtext('{*}deviceType') or '';kind=classify(maker,model,name)
                if kind=='dlna' and 'MediaRenderer:' not in typ:continue
                if kind=='sonos':continue
                if kind in ('raumfeld','sonoro','dlna') and 'MediaRenderer:' not in typ:continue
                av=any((v.findtext('{*}serviceType') or '').startswith('urn:schemas-upnp-org:service:AVTransport:') and v.findtext('{*}controlURL') and urlsplit(urljoin(url,v.findtext('{*}controlURL'))).netloc==urlsplit(url).netloc for v in d.findall('./{*}serviceList/{*}service'))
                out.append(dict(kind=kind,id=uid,name=name,model=model,ip=ip,url=url,protocol='SSDP',avtransport=av))
            return out
        except (OSError,ValueError,RuntimeError,dlna_audio.ET.ParseError):return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for found in pool.map(probe,urls.items()):rows.extend(found)
    return rows

def mdns(timeout=3):
    from zeroconf import Zeroconf,ServiceBrowser,IPVersion
    rows=[];names=set();guard=threading.Lock()
    class Listener:
        def add_service(self,z,typ,name):
            with guard:
                if len(names)<40:names.add((typ,name))
        update_service=add_service
        def remove_service(self,z,typ,name):pass
    z=Zeroconf(ip_version=IPVersion.V4Only)
    browsers=[]
    try:
        for typ in TYPES:
            browsers.append(ServiceBrowser(z,typ,Listener()))
        time.sleep(timeout)
        with guard:entries=list(names)
        def resolve(entry):
            typ,name=entry
            info=z.get_service_info(typ,name,timeout=1000)
            if not info or not info.port:return None
            ip=next((x for x in map(local_ip,info.parsed_addresses()) if x),'')
            if not ip:return None
            kind=TYPES[typ]; label=clean(name.removesuffix('.'+typ)) or kind
            props={k.decode('utf-8','replace'):v.decode('utf-8','replace') for k,v in info.properties.items() if isinstance(k,bytes) and isinstance(v,bytes)}
            scheme='https' if props.get('scheme')=='https' or props.get('ssl','').lower() in ('true','1') else 'http'
            return dict(kind=kind,id=clean(props.get('uuid') or props.get('bridgeid') or name),name=label,ip=ip,url=f'{scheme}://{ip}:{info.port}',protocol='mDNS')
        with ThreadPoolExecutor(max_workers=8) as pool:rows=[r for r in pool.map(resolve,entries) if r]
    finally:
        # Directly constructed ServiceBrowser instances own worker threads.
        # Zeroconf.close() alone does not cancel them (observed on Overwatch).
        try:
            for browser in browsers:
                try:browser.cancel()
                except Exception:LOG.exception("mDNS browser cancellation failed")
        finally:z.close()
    return rows

def consolidate(rows):
    # Collapse only same protocol identity + endpoint; conflicting endpoints remain visible.
    out={}
    for r in rows:
        key=(r['kind'],r['id'].casefold(),r['ip'],r.get('url',''))
        out[key]=r
    return sorted(out.values(),key=lambda x:(x['kind'],x['name'].casefold(),x['ip']))[:100]

def read(path):
    try:
        d=json.loads((Path(path)/CACHE).read_text());return d if isinstance(d,dict) else {}
    except (OSError,ValueError):return {}

def raumfeld_topology(devices):
    """Read-only identification of physical renderers, not virtual zone URLs."""
    from curnt.services.raumfeld_live import ZoneClient
    from curnt.services.unified_audio import uuid_value
    hosts=sorted({local_ip(r.get('ip')) for r in devices if r.get('kind')=='raumfeld'}-{''})[:12]
    def probe(host):
        try:
            snap=ZoneClient(host).snapshot()
            rooms=snap['unassigned']+[r for z in snap['zones'] for r in z['rooms']]
            pairs=[(uuid_value(uid),r['name']) for r in rooms for uid in r['renderers']]
            if snap['mode'].lower() not in ('singleroom','multiroom') or not rooms or any(not r['renderers'] or not r['name'] or not uuid_value(r['udn']) for r in rooms) or any(not uid for uid,_ in pairs) or len({uid for uid,_ in pairs})!=len(pairs):return None
            return host,dict(pairs)
        except Exception:return None
    physical={};conflicts=set();confirmed=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(probe,hosts):
            if not result:continue
            host,pairs=result;confirmed.append(host)
            for uid,name in pairs.items():
                if uid in physical and physical[uid]!=name:conflicts.add(uid)
                physical[uid]=name
    return {'hosts':confirmed,'rooms':{uid:name for uid,name in physical.items() if uid not in conflicts}}

def physical_room(snapshot,location,identity=''):
    from curnt.services.unified_audio import uuid_value
    topology=snapshot.get('raumfeld_topology') or {}
    return (topology.get('rooms') or {}).get(uuid_value(identity),'')
    
def virtual_renderer(snapshot,location,identity):
    topology=snapshot.get('raumfeld_topology') or {}
    return bool(identity and urlsplit(location).hostname in topology.get('hosts',[]) and not physical_room(snapshot,location,identity))

def _identities(previous,devices):
    identities=dict(previous.get('audio_identity',{}))
    for r in devices:
        if r.get('kind')=='raumfeld' and r.get('avtransport') and r.get('url'):
            identities.setdefault(r['url'],r['id'])
    return dict(list(identities.items())[-240:])

def refresh_raumfeld(path):
    """Manual and periodic discovery must publish the same inventory."""
    from curnt.services.unified_audio import refresh_groups
    path=Path(path)
    with SCAN_LOCK:
        previous=read(path)
        found=ssdp()
        if not any(r.get('kind')=='raumfeld' and r.get('avtransport') for r in found):raise RuntimeError('Keine Raumfeld-Lautsprecher gefunden; Zuordnungen bleiben erhalten')
        topology=raumfeld_topology(found)
        devices=consolidate([r for r in previous.get('devices',[]) if r.get('protocol')!='SSDP']+found)
        repairs=reconcile_audio(path,devices,previous.get('audio_identity',{}),topology)
        data={**previous,'devices':devices,'audio_identity':_identities(previous,devices),'raumfeld_topology':topology,'repairs':repairs,'at':int(time.time()),'errors':[e for e in previous.get('errors',[]) if e not in ('SSDP','audio inventory')]}
        atomic_write_json(path/CACHE,data,mode=0o600)
        refresh_groups(path,data)
        return data

def scan(path):
    with SCAN_LOCK:return _scan(path)

def _scan(path):
    path=Path(path);rows=[];errors=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={n:pool.submit(f) for n,f in [('SSDP',ssdp),('mDNS',mdns)]}
        for n,f in jobs.items():
            try:rows.extend(f.result())
            except Exception as exc:errors.append(n);LOG.warning('Discovery %s: %s',n,type(exc).__name__)
    previous=read(path)
    if errors:rows.extend(r for r in previous.get('devices',[]) if r.get('protocol') in errors)
    from curnt.services import music_assistant as ma
    ma_rows=[];ma_status='disabled';ma_scope=''
    if ma.enabled(path):
        try:
            api=ma.client(path);ma_scope=api.scope;ma_rows=ma.player_options(ma.player_catalogue(api,fresh=True));ma_status='ok'
        except (OSError,ValueError,RuntimeError):ma_rows=previous.get('ma_players',[]) if previous.get('ma_scope')==ma_scope else [];ma_status='offline'
    devices=consolidate(rows)
    repairs=[]
    topology=previous.get('raumfeld_topology',{}) if 'SSDP' in errors else raumfeld_topology(devices)
    if 'SSDP' not in errors:
        try:repairs=reconcile_audio(path,devices,previous.get('audio_identity',{}),topology)
        except (OSError,ValueError,RuntimeError) as exc:LOG.warning('Audio inventory: %s',type(exc).__name__);errors.append('audio inventory')
    history=previous.get('ma_identity_history',previous.get('ma_players',[])) if previous.get('ma_scope')==ma_scope else []
    if ma_status=='ok':
        repairs.extend(reconcile_ma(path,ma_rows,history))
        current_ids={r['identity'] for r in ma_rows if r.get('identity')}
        history=list({r['value']:r for r in [*[x for x in history if x.get('identity') not in current_ids],*ma_rows] if r.get('identity')}.values())[-200:]
    elif ma_status=='offline':history=previous.get('ma_identity_history',[])
    data={'audio_identity':_identities(previous,devices),'raumfeld_topology':topology,'repairs':repairs,'at':int(time.time()),'devices':devices,'errors':errors,'ma_players':ma_rows,'ma_status':ma_status,'ma_scope':ma_scope or previous.get('ma_scope',''),'ma_identity_history':history}
    try: data.update(ha_inventory(path,previous))
    except (OSError,ValueError,RuntimeError) as exc: LOG.warning('HA inventory: %s',type(exc).__name__)
    atomic_write_json(path/CACHE,data,mode=0o600)
    from curnt.services.unified_audio import refresh_groups
    refresh_groups(path,data)
    return data

def reconcile_audio(path,devices,identities,topology=None):
    """Repair native endpoint only when the old and new identity are proven identical.
    Configured room names and active timer runs are not changed.
    """
    from curnt.services import badgeware,tufty_timer_audio as audio
    live={};seen={};observations=[]
    for r in devices:
        if r.get('kind')!='raumfeld' or not r.get('avtransport'):continue
        try:url=audio.validate_location(r['url'])
        except (KeyError,ValueError,TypeError):continue
        uid=r['id'].casefold();seen.setdefault(url,set()).add(uid)
        observations.append((url,uid,r))
    by_url={url:next(iter(ids)) for url,ids in seen.items() if len(ids)==1}
    for url,uid,r in observations:
        if by_url.get(url)==uid and identities.get(url,uid).casefold()==uid:live.setdefault(uid,{})[url]=r
    snap={'raumfeld_topology':topology or {}}
    path=Path(path);registry=path/'tufty_music.json'
    with badgeware.locked(registry) as doc:
        saved=audio.cached_speakers(path); remap={}; updated={}; repairs=[]
        def references(obj):
            if isinstance(obj,dict):
                for v in obj.values():yield from references(v)
            elif isinstance(obj,(list,tuple)):
                for v in obj:yield from references(v)
            elif isinstance(obj,str) and obj.startswith('http://'):yield obj
        referenced=set(references(doc))
        for row in saved:
            old=row['location'];uid=identities.get(old,'').casefold()
            choices=live.get(uid,{})
            if by_url.get(old)!=uid and len(choices)==1 and not virtual_renderer(snap,next(iter(choices)),uid):
                new=next(iter(choices));remap[old]=new;repairs.append(row['name']);updated[new]={'name':choices[new]['name'],'location':new}
            elif not live or old in referenced or old in by_url:updated[old]=row
        # Prefer physical endpoints; never let temporary zone descriptions crowd them out.
        ordered=sorted(live.items(),key=lambda item:(not any(physical_room(snap,u,item[0]) for u in item[1]),all(virtual_renderer(snap,u,item[0]) for u in item[1]),item[0]))
        for uid,choices in ordered:
            if len(choices)==1 and len(updated)<64:
                url,r=next(iter(choices.items()));updated.setdefault(url,{'name':r['name'],'location':url})
        if remap:
            # Exact reference replacement in known persistent configuration only.
            from curnt.services.unified_audio import repair_routes
            changed=repair_routes(doc,'raumfeld_chime',remap)
            for key in ('nfc_tag_audio_targets','presto_timer_room_targets'):
                for rid,target in (doc.get(key) or {}).items():
                    if isinstance(target,str) and target in remap:doc[key][rid]=remap[target];changed=True
            if changed:atomic_write_json(registry,doc,mode=0o600)
            remaining=set(references(doc))
            for row in saved:
                if row['location'] in remaining:updated.setdefault(row['location'],row)
        referenced=set(references(doc))
        result=sorted(updated.values(),key=lambda row:row['location'] not in referenced)
        if result!=saved:audio.save_speakers(path,result)
    return repairs


def ha_udns(client,domains):
    from curnt.services.unified_audio import uuid_value
    from curnt.services.tufty_audio_outputs import HA_ID
    ids=[eid for eid,d in domains.items() if d=='dlna_dmr' and HA_ID.fullmatch(eid)]
    if not ids:return {}
    template=('{% set ns = namespace(out={}) %}{% for eid in '+json.dumps(ids)+' %}'
              '{% set c = device_attr(eid, "connections") %}{% if c %}'
              '{% set ns.out = dict(ns.out, **{eid: c | list}) %}{% endif %}{% endfor %}{{ ns.out | to_json }}')
    try: result=client.request('/api/template',{'template':template})
    except Exception:return {}
    if not isinstance(result,dict):return {}
    out={}
    for eid,connections in result.items():
        if eid not in ids or not isinstance(connections,list):continue
        found={uuid_value(c[1]) for c in connections if isinstance(c,(list,tuple)) and len(c)==2 and c[0]=='upnp'}-{''}
        if len(found)==1:out[eid]=found.pop()
    return out

def ha_inventory(path,previous):
    from curnt.web_setup import CONFIG_PATH,read_private,credentials
    from curnt.web_setup_cache import load_ha_entity_cache
    from curnt.services import tufty_audio_outputs as audio
    from curnt.services.room_control import HA
    from curnt.features import home_assistant_enabled
    import hashlib
    if Path(path).resolve()!=CONFIG_PATH.parent.resolve():return {}
    cfg=read_private()
    if not home_assistant_enabled(cfg):return {}
    try:url,token=credentials(cfg)
    except RuntimeError:return {}
    scope=hashlib.sha256((url+'\0'+token).encode()).hexdigest()
    states,stamp=load_ha_entity_cache()
    if not stamp or time.time()-stamp>600 or stamp<int(CONFIG_PATH.stat().st_mtime):return {'ha_scope':scope,'ha_status':'stale'}
    records=audio.catalogue(states)
    if records!=audio.cached_ha(path):audio.save_ha(path,records)
    # Integration provenance from authenticated HA, never guess from friendly name.
    ids=[r['location'][len(audio.HA_PREFIX):] for r in records]
    domains=previous.get('ha_domains',{}) if previous.get('ha_scope')==scope else {}
    if sorted(ids)!=sorted(previous.get('ha_ids',[])) or previous.get('ha_scope')!=scope or 'ha_udns' not in previous or time.time()-previous.get('ha_domain_at',0)>3600:
        domains=audio.discover_group_domains(HA(cfg),ids,extra_domains={'alexa_devices','alexa_media','dlna_dmr'})
        udns=ha_udns(HA(cfg),domains)
        domain_at=int(time.time())
    else:domain_at=previous.get('ha_domain_at',0);udns=previous.get('ha_udns',{})
    return {'ha_scope':scope,'ha_status':'ok','ha_ids':ids,'ha_domains':domains,'ha_domain_at':domain_at,'ha_outputs':records,'ha_udns':udns}

def reconcile_ma(path,current,previous):
    from curnt.services import badgeware
    registry=Path(path)/'tufty_music.json';out=[]
    def index(rows):
        result={}
        for r in rows:
            if r.get('identity'):result.setdefault(r['identity'],[]).append(r)
        return result
    before=index(previous);after=index(current);present={r['value'] for r in current}
    mapping={}
    for key,old in before.items():
        new=after.get(key,[])
        if len(old)==len(new)==1 and old[0]['value'] not in present and new[0].get('available'):
            mapping[old[0]['value']]=new[0]['value']
    if not mapping:return out
    with badgeware.locked(registry) as doc:
        for rid,row in (doc.get('room_music_targets') or {}).items():
            value=row.get('music_assistant') if isinstance(row,dict) else None
            if value in mapping:row['music_assistant']=mapping[value];out.append('Music Assistant: '+rid)
        from curnt.services.unified_audio import repair_routes
        if repair_routes(doc,'music_assistant',mapping):out.append('Music Assistant: logical speaker')
        if out:atomic_write_json(registry,doc,mode=0o600)
    return out

def start_worker(path,is_master):
    def run():
        while True:
            try:
                if is_master():
                    from curnt.services import raumfeld_multiroom
                    raumfeld_multiroom.migrate(path)
                    ensure(path)
                    from curnt.services import spotify_connect
                    try:spotify_connect.daily_tick(path)
                    except Exception as exc:LOG.warning('Spotify Connect daily check: %s',type(exc).__name__)
                    from curnt.services import home_health
                    try:home_health.tick(path)
                    except Exception as exc:LOG.warning('Home health: %s',type(exc).__name__)
                    from curnt.services import alexa
                    alexa.schedule(path,'discover')
            except Exception as exc:LOG.warning('Discovery role check: %s',type(exc).__name__)
            time.sleep(30)
    threading.Thread(target=run,name='curnt-lan-discovery',daemon=True).start()


def ensure(path, *, force=False):
    path=Path(path);key=str(path.resolve())
    with LOCK:
        if key in RUNNING or (not force and time.monotonic()-LAST.get(key,-INTERVAL)<INTERVAL):return
        RUNNING.add(key);LAST[key]=time.monotonic()
    def run():
        try:scan(path)
        except Exception as exc:LOG.warning('Discovery inventory: %s',type(exc).__name__)
        finally:
            with LOCK:RUNNING.discard(key)
    threading.Thread(target=run,name='curnt-lan-inventory',daemon=True).start()

def problems(path,snapshot):
    from curnt.services import badgeware,room_targets,music_assistant as ma
    doc=badgeware.load(Path(path)/'tufty_music.json');out=[]
    options=snapshot.get('ma_players',[]);status=snapshot.get('ma_status')
    from curnt.services import alexa
    if alexa.enabled(path) and alexa.status(path) in ('dependency','auth','error','stale'):
        out.append(('Amazon Alexa','Anmeldung oder Verbindung prüfen','Check sign-in or connection','/?page=integrations#alexa-integration'))
    from curnt.services import unified_audio as ua
    inventory=ua.inventory(path,snapshot=snapshot,doc=doc)
    speakers=ua.groups(doc,inventory)
    for pair,assigned in ua.owners(speakers).items():
        if len(assigned)>1:out.append(('Lautsprecher','Anbindung mehrfach zugeordnet','Connection assigned more than once','/?page=speakers#logical-speakers'))
    for rid,room in (doc.get('room_control_rooms') or {}).items():
        if rid in (doc.get('room_speaker_ids') or {}) and doc['room_speaker_ids'][rid] and doc['room_speaker_ids'][rid] not in speakers:
            out.append((room.get('name',rid),'Lautsprecherzuordnung fehlt','Speaker assignment missing','/?page=rooms#room-'+rid+'/music'))
        if ua.selected(doc,rid) is None and ua.legacy_refs(doc,rid) and not ua.legacy_match(doc,rid,speakers):
            out.append((room.get('name',rid),'Bisherige Audioziele zusammenführen','Review previous audio assignments','/?page=rooms#room-'+rid+'/music'))
    for sid,g in speakers.items():
        routes=g['routes'];radio=routes.get('radio_browser')
        if radio and (('radio_browser',radio) in inventory or inventory.get(('raumfeld_chime',routes.get('raumfeld_chime')),{}).get('native_room')) and not ua.route_eligible(inventory,'radio_browser',radio,routes):
            out.append((g['name'],'Webradio-Zuordnung nicht kompatibel','Incompatible web radio assignment','/?page=speakers#logical-speakers'))
        if not g['routes'] and (sid in (doc.get('room_speaker_ids') or {}).values() or ua.SPEAKER_PREFIX+sid in (doc.get('nfc_tag_audio_targets') or {}).values()):
            out.append((g['name'],'Keine Anbindung zugeordnet','No connection assigned','/?page=speakers#logical-speakers'))
    if status=='offline':out.append(('Music Assistant','Verbindung nicht verfügbar','Connection unavailable','/?page=integrations#music-assistant'))
    for rid,room in (doc.get('room_control_rooms') or {}).items():
        target=room_targets.explicit(doc,rid).get('music_assistant')
        if not target or status!='ok':continue
        hits=[r for r in options if r.get('value')==target or not target.startswith(ma.PLAYER_ID_PREFIX) and r.get('name')==target]
        if len(hits)!=1 or not hits[0].get('available') or not target.startswith(ma.PLAYER_ID_PREFIX) or hits[0].get('problem'):
            de,en=('Lautsprecherzuordnung mehrdeutig','Ambiguous speaker assignment') if len(hits)>1 else ('Lautsprecher nicht gefunden','Speaker not found') if not hits else ('Lautsprecher vorübergehend nicht verfügbar','Speaker currently unavailable') if not hits[0].get('available') else ('Bisherige Namenszuordnung – Player auswählen','Legacy name assignment – select player') if not target.startswith(ma.PLAYER_ID_PREFIX) else ('Lautsprecher derzeit nicht unabhängig steuerbar','Speaker cannot currently be controlled independently')
            out.append((room.get('name',rid),de,en,'/?page=rooms#room-'+rid+'/music'))
    needed=set()
    for key,item in badgeware.entries(doc).items():
        if item.get('hardware') in ('android','presto') and item.get('provider')=='music_assistant':
            needed.update(badgeware.presto_room_choices(doc,key))
    for rid in needed:
        if not room_targets.explicit(doc,rid).get('music_assistant') and status=='ok':
            name=(doc.get('room_control_rooms') or {}).get(rid,{}).get('name',rid)
            out.append((name,'Music-Assistant-Lautsprecher noch nicht zugeordnet','Music Assistant speaker not assigned','/?page=rooms#room-'+rid+'/music'))
    # Only report configured outputs; never equate absence in a scan with removal.
    from curnt.services.tufty_timer_audio import cached_speakers
    if snapshot.get('at') and 'SSDP' not in snapshot.get('errors',[]):
        native=[r for r in snapshot.get('devices',[]) if r.get('kind')=='raumfeld' and r.get('avtransport')]
        known={r.get('url') for r in native};remembered=snapshot.get('audio_identity',{});ambiguous={r['url'] for r in native if len({x['url'] for x in native if x['id'].casefold()==r['id'].casefold()})>1 or remembered.get(r['url'],r['id']).casefold()!=r['id'].casefold()}
        for rid,value in badgeware.presto_timer_targets(doc).items():
            if value.startswith('http://') and (value not in known or value in ambiguous):
                out.append(((doc.get('room_control_rooms') or {}).get(rid,{}).get('name',rid),'Gonglautsprecher mehrdeutig' if value in ambiguous else 'Gonglautsprecher nicht gefunden','Ambiguous chime speaker' if value in ambiguous else 'Chime speaker not discovered','/?page=rooms#room-'+rid+'/chime'))
        for uid in (doc.get('nfc_tag_audio_targets') or {}):
            value=ua.nfc_chime(doc,uid)
            if isinstance(value,str) and value.startswith('http://') and (value not in known or value in ambiguous):
                out.append(('NFC · '+uid,'Gonglautsprecher mehrdeutig' if value in ambiguous else 'Gonglautsprecher nicht gefunden','Ambiguous chime speaker' if value in ambiguous else 'Chime speaker not discovered','/?page=rooms#nfc-tags'))
    return out

def render(path,language='de',snapshot=None):
    path=Path(path);snap=read(path) if snapshot is None else snapshot;en=language=='en';t=lambda d,e:e if en else d;esc=lambda x:html.escape(str(x),quote=True)
    rows=problems(path,snap);devices=snap.get('devices',[])
    from curnt.services.home_health import render as home_health_panel
    out='<section id="silk-discovery">'+home_health_panel(path,language)+'<section class="silk-discovery"><h2>'+t('Hinweise & Entdeckungen','Alerts & discoveries')+'</h2>'; shown=0
    for name,de,eng,link in rows:
        out+='<div class="silk-discovery-row"><span class="silk-discovery-warning">!</span><div><strong>'+esc(name)+'</strong><small>'+esc(t(de,eng))+'</small></div><a href="'+esc(link)+'">'+t('Beheben','Resolve')+'</a></div>'
    from curnt.services import music_assistant as ma,hue_bridge
    try:paired=bool(hue_bridge.load(path)['connection'])
    except (OSError,ValueError):paired=False
    try:
        from curnt.web_setup import read_private,credentials
        from curnt.features import home_assistant_enabled
        ha_on=home_assistant_enabled(read_private()) and bool(credentials())
    except Exception:ha_on=False
    from curnt.services import unified_audio as ua,badgeware
    doc=badgeware.load(path/'tufty_music.json')
    inventory=ua.inventory(path,snapshot=snap,doc=doc)
    assigned=ua.owners(ua.groups(doc,inventory))
    assigned_uuids={ua.uuid_value(inventory.get(pair,{}).get('identity')) for pair in assigned}-{''}
    targets={'home_assistant':('Home Assistant','ha-integration','home_assistant_url'),'music_assistant':('Music Assistant','music-assistant','url'),'hue':('Philips Hue','hue-system','hue_ip'),'prusa':('PrusaLink','prusalink-system','printer_url')}
    labels={'sonos':'Sonos','sonoro':'sonoro','raumfeld':'Teufel Raumfeld','dlna':'UPnP / DLNA'}
    for d in devices:
        k=d.get('kind'); ip=d.get('ip',''); name=d.get('name','')
        if not local_ip(ip):continue
        if k=='alexa':
            from curnt.services import alexa
            if alexa.enabled(path):continue
            title='Amazon Echo';desc=t('Möglicher Echo-Netzwerkfund · Anmeldung erforderlich','Possible Echo discovery · sign-in required');link='/?page=integrations#alexa-integration';action=t('Einrichten','Set up')
        elif k in targets:
            if k=='music_assistant' and ma.enabled(path) or k=='home_assistant' and ha_on or k=='hue' and paired:continue
            title,anchor,field=targets[k]; value=ip if k=='hue' else d.get('url','')
            # only advertised service origins, never a credential or auto-save
            if k!='hue':
                u=urlsplit(value)
                if u.hostname!=ip or u.scheme not in ('http','https') or u.path not in ('','/') or u.username or u.password: value=''
            link='/?'+urlencode({'page':'printers' if k=='prusa' else 'integrations','discovery_field':field,'discovery_value':value})+'#'+('printer-add' if k=='prusa' else anchor)
            desc=t('Dienst gefunden','Service discovered');action=t('Einrichten','Set up')
        else:
            if k not in labels:continue
            if ('raumfeld_chime',d.get('url')) in assigned or ua.uuid_value(d.get('id')) in assigned_uuids:continue
            if k=='raumfeld' and virtual_renderer(snap,d.get('url',''),d.get('id')):continue
            title=name if k!='sonos' else 'Sonos';desc=labels[k]+(' · '+t('Nur erkannt – Steuerung nicht geprüft','Discovered only – control not verified') if k!='raumfeld' else '')
            link='/?page=speakers';action=t('Audioausgabe','Audio outputs') if k=='raumfeld' else t('Kompatibilität','Compatibility')
        shown+=1
        out+='<div class="silk-discovery-row"><span class="silk-discovery-found">+</span><div><strong>'+esc(title)+'</strong><small>'+esc(desc)+'</small></div><a href="'+esc(link)+'">'+action+'</a></div>'
    for r in snap.get('ha_outputs',[]):
        eid=r.get('location','').removeprefix('ha:');domain=snap.get('ha_domains',{}).get(eid)
        if domain not in ('alexa_devices','alexa_media') or ('ha_chime',r.get('location')) in assigned:continue
        shown+=1;out+='<div class="silk-discovery-row"><span class="silk-discovery-found">+</span><div><strong>'+esc(r['name'])+'</strong><small>Alexa · '+t('über Home Assistant erkannt – Wiedergabe nicht geprüft','Discovered via Home Assistant – playback not verified')+'</small></div><a href="/?page=speakers">'+t('Audioausgabe','Audio outputs')+'</a></div>'
    if not snap:out+='<p class="hint">'+t('CURNT sucht nach Geräten und Diensten in deinem Netzwerk.','CURNT is looking for devices and services on your network.')+'</p>'
    elif not rows and not shown:out+='<p class="hint">'+t('Keine neuen Geräte erkannt.','No new devices discovered.')+'</p>'
    if snap.get('errors'):out+='<p class="hint">'+t('Netzwerkerkennung teilweise nicht verfügbar.','Network discovery partially unavailable.')+' '+esc(', '.join(snap['errors']))+'</p>'
    return out+'</section></section>'

PREFILL_JS='''<script>(()=>{const p=new URLSearchParams(location.search), f=p.get('discovery_field'),v=p.get('discovery_value');if(!v||!['home_assistant_url','url','hue_ip','printer_url'].includes(f))return;const el=document.getElementById(location.hash.slice(1));if(!el)return;if(el.tagName==='DIALOG'&&!el.open)el.showModal();try{const u=new URL(f==='hue_ip'?'http://'+v:v),a=u.hostname.split('.').map(Number);if(a.length!==4||a.some(x=>!Number.isInteger(x)||x<0||x>255)||!(a[0]===10||a[0]===172&&a[1]>=16&&a[1]<=31||a[0]===192&&a[1]===168)||!['http:','https:'].includes(u.protocol)||u.username||u.password||u.pathname!=='/'||u.search||u.hash)return;}catch(e){return;}const field=Array.from(el.querySelectorAll('input')).find(x=>x.name===f&&!x.value);if(field){for(let node=field;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true;if(f==='home_assistant_url'){const on=el.querySelector('[name=home_assistant_enabled]');if(on)on.checked=true;}field.value=v;field.dispatchEvent(new Event('input',{bubbles:true}));}})();</script>'''
