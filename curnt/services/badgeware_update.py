"""Explicit, authenticated application-file updates; never firmware or credentials."""
import hashlib,json,re,secrets,threading,time
from urllib.parse import urlsplit,parse_qs
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware,badgeware_package as packages,tufty_update_package as tufty_packages
from curnt.services.tufty_power import authorized,timer_idle
from curnt.version import VERSION
LOCK=threading.RLock()


def files():
    return packages.manifest(packages.bundled()[1])

def _hardware(path,key):
    item=badgeware.entries(badgeware.load(path)).get(key)
    if not item: raise ValueError('Badgeware device required')
    return badgeware.hardware_type(item)

def _selected(path,key,source=None):
    if _hardware(path,key)=='tufty':
        if source not in (None,'tufty_bundled'): raise ValueError('Tufty package mismatch')
        return tufty_packages.bundled(path,key)
    if source=='tufty_bundled': raise ValueError('Presto package mismatch')
    return packages.selected(path,source)

def available(path,key=None):
    with LOCK:
        source,version,_=packages.selected(path) if key is None else _selected(path,key)
        return {'source':source,'version':version}

def _presto(path,key):
    item=badgeware.entries(badgeware.load(path)).get(key)
    if not item or badgeware.hardware_type(item)!='presto': raise ValueError('Presto required')

def _ensure_idle(path):
    if any(s.get('state') in ('queued','downloading') for s in _load(path).values()):
        raise ValueError('Zuerst laufende Update-Aufträge abschließen / Finish pending updates first')

def upload(path,key,raw):
    _presto(path,key)
    with LOCK:
        _ensure_idle(path)
        return packages.save(path,raw)

def use_bundled(path,key):
    _presto(path,key)
    with LOCK:
        _ensure_idle(path)
        packages.package_path(path).unlink(missing_ok=True)

def state_path(path): return path.parent/'badgeware_updates.json'
def _load(path):
    try: return json.loads(state_path(path).read_text())
    except FileNotFoundError: return {}
def status(path,key):
    with LOCK: return _load(path).get(key,{})
def _save(path,doc): atomic_write_json(state_path(path),doc)
def queue(path,key):
    with LOCK:
        source,version,payload=_selected(path,key)
        manifest=packages.manifest(payload)
        doc=_load(path); old=doc.get(key,{})
        if old.get('state') in ('queued','downloading'): raise ValueError('Update already queued; cancel first')
        doc[key]={**old,'job':secrets.token_hex(12),'target':version,'source':source,'files':manifest,'state':'queued','sent':0,'requested':[],'total':sum(f['size'] for f in manifest)}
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
            if s.get('state') in ('queued','downloading'):
                try:
                    _,target,payload=_selected(path,key,s.get('source','bundled'))
                    if s.get('target')!=target or s.get('files')!=packages.manifest(payload): s['state']='failed'
                except (ValueError,OSError): s['state']='failed'
            _save(path,doc)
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
