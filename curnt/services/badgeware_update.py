"""Explicit, authenticated application-file updates; never firmware or credentials."""
import hashlib,json,re,secrets,threading,time,logging
from urllib.parse import urlsplit,parse_qs
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware,badgeware_package as packages,tufty_update_package as tufty_packages
from curnt.services.tufty_power import authorized,timer_idle
from curnt.version import VERSION
LOCK=threading.RLock()
LOG=logging.getLogger(__name__)


def files():
    return packages.manifest(packages.bundled()[1])

def _hardware(path,key):
    item=badgeware.entries(badgeware.load(path)).get(key)
    if not item: raise ValueError('Badgeware device required')
    hardware=badgeware.hardware_type(item)
    if hardware=="android": raise ValueError("Android uses APK updates")
    return hardware

def _selected(path,key,source=None):
    if _hardware(path,key)=='tufty':
        return tufty_packages.selected(path,key,source)
    if source not in (None,'bundled','uploaded'): raise ValueError('Presto package mismatch')
    return packages.selected(path,source)

def available(path,key=None):
    with LOCK:
        source,version,_=packages.selected(path) if key is None else _selected(path,key)
        return {'source':source,'version':version}

def _ensure_idle(path,hardware=None):
    entries=badgeware.entries(badgeware.load(path))
    if any(s.get('state') in ('queued','downloading') and k in entries and (hardware is None or badgeware.hardware_type(entries[k])==hardware) for k,s in _load(path).items()):
        raise ValueError('Zuerst laufende Update-Aufträge abschließen / Finish pending updates first')

def upload(path,key,raw):
    hardware=_hardware(path,key)
    with LOCK:
        _ensure_idle(path,hardware)
        return (tufty_packages if hardware=='tufty' else packages).save(path,raw)

def use_bundled(path,key):
    hardware=_hardware(path,key)
    with LOCK:
        _ensure_idle(path,hardware)
        (tufty_packages if hardware=='tufty' else packages).package_path(path).unlink(missing_ok=True)

def state_path(path): return path.parent/'badgeware_updates.json'
def _load(path):
    try: return json.loads(state_path(path).read_text())
    except FileNotFoundError: return {}
def status(path,key):
    with LOCK: return _load(path).get(key,{})
def _save(path,doc): atomic_write_json(state_path(path),doc)
def version_key(value):
    match=re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:(rc|hf|ht)(\d+))?',str(value))
    if not match or len(str(value))>48:return None
    a,b,c,kind,number=match.groups()
    return (int(a),int(b),int(c),kind != 'rc',int(number or 0))

def is_newer(installed,target):
    old,new=version_key(installed),version_key(target)
    return old is not None and new is not None and new>old

def _job(old,source,version,payload):
    manifest=packages.manifest(payload)
    return {**old,'job':secrets.token_hex(12),'target':version,'source':source,'files':manifest,'state':'queued','sent':0,'requested':[],'total':sum(f['size'] for f in manifest)}

def record_version(path,header,version):
    # Authenticated Tufty heartbeat; version is device-reported, not inferred.
    if not version or version_key(version) is None:return
    key,item=authorized(badgeware.load(path),header)
    if key is None or badgeware.hardware_type(item)!='tufty':return
    with LOCK:
        doc=_load(path);s=doc.setdefault(key,{})
        if s.get('installed')==version:return
        s['installed']=version;_save(path,doc)

def overview(path):
    with LOCK:
        doc=_load(path);rows=[]
        for key,item in badgeware.entries(badgeware.load(path)).items():
            s=doc.get(key,{})
            try:
                # Avoid hashing/compiling every file on each Overview render.
                hardware=badgeware.hardware_type(item)
                if hardware=='android': continue
                if hardware=='tufty' and not tufty_packages.package_path(path).is_file():
                    if not tufty_packages.tufty_download.enabled_apps(badgeware.load(path),key):continue
                    target=VERSION
                elif hardware=='presto' and not packages.package_path(path).is_file():target=VERSION
                else:target=_selected(path,key)[1]
            except (ValueError,OSError):continue
            installed=s.get('installed')
            if not version_key(installed) or is_newer(installed,target) or (s.get('target')==target and s.get('state') in ('queued','downloading')):
                rows.append({'key':key,'name':item['name'],'hardware':hardware,'installed':installed if version_key(installed) else None,'target':target,'state':s.get('state') if s.get('target')==target else None})
        return rows

def queue(path,key):
    with LOCK:
        source,version,payload=_selected(path,key)
        doc=_load(path); old=doc.get(key,{})
        if old.get('state') in ('queued','downloading'): raise ValueError('Update already queued; cancel first')
        doc[key]=_job(old,source,version,payload)
        _save(path,doc)
def cancel(path,key):
    with LOCK:
        doc=_load(path); old=doc.get(key,{})
        if old.get('state')=='queued' or (old.get('state')=='downloading' and _hardware(path,key)=='tufty'): old['state']='cancelled'; _save(path,doc)
        else: raise ValueError('Only a queued update can be cancelled')


def handle(h,path):
    key,item=authorized(badgeware.load(path),h.headers.get('Authorization'))
    if key is None: return h.send_json({'error':'unauthorized'},403)
    hardware=badgeware.hardware_type(item)
    if hardware=='android':return h.send_json({'error':'android_apk_required'},403)
    u=urlsplit(h.path); q=parse_qs(u.query)
    def val(k):
        v=q.get(k,['']); return v[0] if len(v)==1 else ''
    with LOCK:
        doc=_load(path); s=doc.setdefault(key,{})
        if u.path.endswith('/check'):
            version=val('version'); job=val('job'); result=val('result')
            if not re.fullmatch(r'[A-Za-z0-9._-]{1,48}',version): return h.send_json({'error':'version'},400)
            if hardware=='tufty' and val('bootstrap')!='2': return h.send_json({'error':'bootstrap_required'},409)
            s['installed']=version
            if job and job==s.get('job') and result in ('ok','failed'):
                s['state']='installed' if result=='ok' and version==s.get('target') else 'failed'
            s['seen']=int(time.time())//30*30
            # Replace a queued obsolete Presto upload before any bytes have
            # been requested. An already downloading job stays atomic.
            if hardware=='presto' and s.get('state')=='queued' and s.get('source')=='uploaded' and is_newer(s.get('target'),VERSION):
                s['state']='superseded'
            if s.get('state') in ('queued','downloading'):
                try:
                    _,target,payload=_selected(path,key,s.get('source','bundled'))
                    if s.get('target')!=target or s.get('files')!=packages.manifest(payload): s['state']='failed'
                except (ValueError,OSError): s['state']='failed'
            package_error=False
            if s.get('state') not in ('queued','downloading'):
                try:
                    # No forced downgrade, no automatic retry after a failed or
                    # cancelled job with the same target. Manual queue remains.
                    # Fast path: no ZIP override and installed current/newer.
                    uploaded=(tufty_packages if hardware=='tufty' else packages).package_path(path).is_file()
                    if uploaded or version=='unknown' or is_newer(version,VERSION):
                        source,target,payload=_selected(path,key)
                        blocked=s.get('state') in ('failed','cancelled') and s.get('target')==target and s.get('source')==source
                        if not blocked and (is_newer(version,target) or version=='unknown') and timer_idle(path,key):
                            s=doc[key]=_job(s,source,target,payload)
                except (ValueError,OSError) as exc:
                    package_error=True
                    LOG.warning('Badgeware OTA package unavailable (%s): %s',hardware,str(exc))
            _save(path,doc)
            if package_error:return h.send_json({'available':False,'reason':'package_unavailable'})
            if s.get('state') not in ('queued','downloading') or not timer_idle(path,key): return h.send_json({'available':False})
            return h.send_json({'available':True,'job':s['job'],'version':s['target'],'files':s['files']})
        if u.path.endswith('/file'):
            if val('job')!=s.get('job') or s.get('state') not in ('queued','downloading') or not timer_idle(path,key): return h.send_json({'error':'not_approved'},409)
            try:
                i=int(val('i')); manifest=s['files']
                _,target,payload=_selected(path,key,s.get('source','bundled'))
                if s.get('target')!=target or manifest!=packages.manifest(payload) or not 0<=i<len(manifest): raise ValueError('Invalid file index')
                f=manifest[i]; data=payload[f['name']]
                if len(data)!=f['size'] or hashlib.sha256(data).hexdigest()!=f['sha256']: raise ValueError('changed')
            except (ValueError,KeyError,IndexError,AssertionError,OSError): return h.send_json({'error':'file'},409)
            if hardware=='tufty':
                try:
                    offset=int(val('offset'))
                    if offset<0 or offset>len(data) or offset%tufty_packages.CHUNK: raise ValueError('offset')
                except ValueError: return h.send_json({'error':'offset'},400)
                data=data[offset:offset+tufty_packages.CHUNK]
                complete=offset+len(data)==f['size']
            else: complete=True
            s['state']='downloading'
            if complete:
                s['requested']=sorted(set(s.get('requested',[]))|{i})
            s['sent']=sum(manifest[k]['size'] for k in s['requested']); _save(path,doc)
        else: return h.send_json({'error':'route'},404)
    h.send_response(200); h.send_header('Content-Type','application/octet-stream'); h.send_header('Content-Length',str(len(data))); h.send_header('Cache-Control','no-store'); h.end_headers(); h.wfile.write(data)
