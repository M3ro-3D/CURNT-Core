"""Stable Presto OTA bootstrap (not itself updated over OTA)."""
import os,json,time
try: import hashlib
except ImportError: import uhashlib as hashlib
try: import binascii
except ImportError: import ubinascii as binascii
JOURNAL='/curnt_ota_journal.json'
TRIAL='/curnt_ota_trial'
HEALTHY='/curnt_ota_healthy'
RESULT='/curnt_ota_result.json'
INSTALLED='/curnt_ota_installed.json'
APP_FILES=('curnt_presto_app.py','curnt_presto_api.py','curnt_presto_splash.py')
ASSETS=('Sora.af','splash.bin','splash_start.png','splash_end.png','hub.png')+tuple('%s%d.png'%(p,i) for p in ('logo','menu') for i in range(4))
ALLOWED=APP_FILES+tuple('curnt_presto_assets/'+a for a in ASSETS)


def exists(path):
    try: os.stat(path); return True
    except OSError as e:
        if e.args[0]==2: return False
        raise

def remove(path):
    if exists(path): os.remove(path)
def sync():
    if hasattr(os,'sync'): os.sync()
def write_json(path,value):
    with open(path+'.tmp','w') as f: json.dump(value,f)
    sync(); os.rename(path+'.tmp',path); sync()
def read_json(path):
    with open(path) as f: return json.load(f)
def mark(path):
    with open(path,'wb') as f: f.write(b'1')
    sync()
def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while True:
            b=f.read(4096)
            if not b: break
            h.update(b)
    return binascii.hexlify(h.digest()).decode()
def path_for(name):
    if not isinstance(name,str) or len(name)>100: raise ValueError('Unsafe update path')
    leaf=name.split('/')[-1]
    safe=bool(leaf) and all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-' for c in leaf) and not leaf.startswith('.') and not any(leaf.endswith(x) for x in ('.ota-old','.ota-new','.tmp'))
    if not safe or not ((name==leaf and leaf.startswith('curnt_presto_') and leaf.endswith('.py')) or (name=='curnt_presto_assets/'+leaf and any(leaf.endswith(x) for x in ('.png','.bin','.af','.jpg','.rgb','.dat')))):
        raise ValueError('Unsafe update path')
    return '/'+name

def result(job,value): write_json(RESULT,{'job':job,'result':value})

def finish(j,ok):
    # HEALTHY is retained until journal removal. Repeating cleanup is safe.
    for entry in j['changed']:
        p=path_for(entry['name'])
        if not ok:
            if exists(p+'.ota-old'):
                remove(p); os.rename(p+'.ota-old',p); sync()
            elif not entry['existed'] and not exists(p+'.ota-new'):
                remove(p)
        remove(p+'.ota-new'); remove(p+'.ota-old')
    if ok: write_json(INSTALLED,j['files'])
    result(j['job'],'ok' if ok else 'failed')
    sync(); remove(JOURNAL); sync(); remove(TRIAL); remove(HEALTHY); sync()

def boot():
    if not exists(JOURNAL):
        remove(TRIAL); remove(HEALTHY); return
    j=read_json(JOURNAL)
    if exists(HEALTHY): finish(j,True)
    elif exists(TRIAL): finish(j,False)
    else:
        # Mark trial before touching any live file. A reset rolls back.
        mark(TRIAL)
        try:
            for entry in j['changed']:
                p=path_for(entry['name'])
                if entry['existed']: os.rename(p,p+'.ota-old'); sync()
                if not entry.get('delete'): os.rename(p+'.ota-new',p); sync()
        except Exception as exc:
            print('CURNT rollback:',exc); finish(j,False)

def healthy():
    if exists(JOURNAL):
        mark(HEALTHY); finish(read_json(JOURNAL),True)

def failed():
    if exists(JOURNAL) and not exists(HEALTHY): finish(read_json(JOURNAL),False)


def request(path,sink=None):
    import curnt_shared_config as cfg
    from curnt_tls_client import request as req
    r=req(cfg.SERVER_URL,'/api/tufty/update/'+path,None,{'Authorization':'Bearer '+cfg.API_TOKEN},cfg.TLS_CA_DER_B64,sink=sink)
    try:
        if r.status_code!=200: raise OSError('OTA HTTP %s'%r.status_code)
        if sink is None: return r.json()
    finally: r.close()


def poll(version,progress):
    # Called only by the idle hub; no app action can interrupt a commit.
    if exists(JOURNAL): return False
    old=read_json(RESULT) if exists(RESULT) else {}
    response=request('check?version='+version+'&job='+old.get('job','')+'&result='+old.get('result',''))
    if not response.get('available'): return True
    job=response['job']; manifest=response['files']; target=response['version']
    if len(job)!=24 or any(c not in '0123456789abcdef' for c in job): raise ValueError('Invalid update job')
    if not isinstance(manifest,list) or not 1<=len(manifest)<=128: raise ValueError('Unsupported manifest')
    names=[f['name'] for f in manifest]
    if len(set(names))!=len(names) or not set(APP_FILES).issubset(names): raise ValueError('Unexpected update files')
    for name in names: path_for(name)
    previous=read_json(INSTALLED) if exists(INSTALLED) else ALLOWED
    for name in previous: path_for(name)
    managed=set(names)|set(previous)
    changed=[]
    try:
        # Clear only our own abandoned staging files from interrupted downloads.
        for name in managed:
            p=path_for(name); remove(p+'.ota-new')
            if exists(p+'.ota-old'): raise OSError('Unresolved rollback file')
        for i,f in enumerate(manifest):
            p=path_for(f['name']); n=f['size']; h=f['sha256']
            if not isinstance(n,int) or not 0<=n<=2097152 or len(h)!=64 or any(c not in '0123456789abcdef' for c in h): raise ValueError('Invalid file metadata')
            if exists(p) and os.stat(p)[6]==n and digest(p)==h: continue
            changed.append({'name':f['name'],'existed':exists(p),'index':i,'size':n,'sha256':h})
        downloads=list(changed)
        for name in previous:
            if name not in names and exists(path_for(name)): changed.append({'name':name,'existed':True,'delete':True,'size':0})
        st=os.statvfs('/')
        if sum(f['size'] for f in changed)+65536>st[0]*st[3]: raise OSError('Not enough flash for safe update')
        progress(0,len(downloads))
        for i,f in enumerate(downloads):
            p=path_for(f['name'])+'.ota-new'
            with open(p,'wb') as out: request('file?job='+job+'&i='+str(f['index']),out)
            if os.stat(p)[6]!=f['size'] or digest(p)!=f['sha256']: raise OSError('Update hash mismatch')
            if f['name'].endswith('.py'):
                with open(p) as inp: compile(inp.read(),f['name'],'exec')
            progress(i+1,len(downloads))
        sync()
        write_json(JOURNAL,{'job':job,'version':target,'changed':changed,'files':names})
        import machine
        machine.reset()
    except Exception:
        if not exists(JOURNAL):
            for name in managed: remove(path_for(name)+'.ota-new')
            result(job,'failed')
        raise
    return True
