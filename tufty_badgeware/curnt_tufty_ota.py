"""Stable Tufty application updater. Installed over USB, never itself an OTA payload.
The early launcher hook must run on every boot, before launching any CURNT app.
"""
import os, json
try: import hashlib
except ImportError: import uhashlib as hashlib
try: import binascii
except ImportError: import ubinascii as binascii
ROOT='/system'
JOURNAL=ROOT+'/curnt_tufty_ota_journal.json'
COMMITTED=ROOT+'/curnt_tufty_ota_committed'
RESULT=ROOT+'/curnt_tufty_ota_result.json'
VERSION_FILE='curnt_tufty_release.txt'
CHUNK=16384
BOOT_HOOK_RAN=False
BOOTSTRAP=2
SHARED=('curnt_tufty_ui.py','curnt_nfc_context.py','curnt_power.py','curnt_power_boot.py',
        'system/assets/fonts/CURNT-Sora-Medium.af',VERSION_FILE)
APPS=('curnt_music','curnt_room','curnt_print','curnt_timer','curnt_hub')
LEAVES=('__init__.py','icon.png','pn532_i2c.py','dock_passive.py','dock_charge.py','dock_reader.py','net_fallback.py','tap_acceleration.py','curnt_session.py')

def exists(p):
    try: os.stat(p); return True
    except OSError as e:
        if e.args[0]==2: return False
        raise

def sync():
    if hasattr(os,'sync'): os.sync()

def remove(p):
    if exists(p): os.remove(p)

def write_json(p,value):
    # Journal creation never replaces an existing journal. Results are advisory.
    with open(p+'.tmp','w') as f: json.dump(value,f)
    sync()
    if exists(p): os.remove(p)
    os.rename(p+'.tmp',p); sync()

def read_json(p):
    with open(p) as f:return json.load(f)

def digest(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        while True:
            b=f.read(4096)
            if not b:break
            h.update(b)
    return binascii.hexlify(h.digest()).decode()

def path_for(n):
    if n in SHARED:
        if n.startswith('system/'):return ROOT+n[6:]
        return ROOT+'/'+n
    if isinstance(n,str):
        parts=n.split('/')
        if len(parts)==3 and parts[0]=='apps' and parts[1] in APPS and parts[2] in LEAVES:
            return ROOT+'/'+n
    raise ValueError('Unsafe update path')

def mkdirs(p):
    parent=p.rsplit('/',1)[0]
    if not exists(parent):
        mkdirs(parent); os.mkdir(parent)

def release():
    try:
        with open(path_for(VERSION_FILE)) as f: return f.read().strip()
    except OSError:return 'unknown'

def finish(j,ok):
    # Idempotent after interruption. A new live file without a backup is
    # removed on rollback only when it had not existed before staging.
    for e in j['changed']:
        p=path_for(e['name'])
        if not ok:
            if exists(p+'.ota-old'):
                remove(p);os.rename(p+'.ota-old',p);sync()
            elif not e['existed'] and not exists(p+'.ota-new'):
                remove(p);sync()
        remove(p+'.ota-new');remove(p+'.ota-old');sync()
    write_json(RESULT,{'job':j['job'],'result':'ok' if ok else 'failed'})
    remove(JOURNAL);sync();remove(COMMITTED);sync()

def writable(operation):
    # Partition geometry verified on Badgeware bw-1.29.0-gc, 2026-09-23.
    # Never format or guess offsets on an unknown firmware.
    u=os.uname()
    if u.release!='1.29.0' or 'bw-1.29.0-gc' not in u.version or '2026-09-23' not in u.version or 'Tufty 2350' not in u.machine:
        raise OSError('Unsupported Badgeware build')
    import rp2, vfs
    flash=rp2.Flash()
    size=flash.ioctl(4,0)*flash.ioctl(5,0)
    if size<=1024*1024:raise OSError('Invalid flash geometry')
    bdev=rp2.Flash(start=0,len=size-1024*1024)
    before=sorted(os.listdir(ROOT))
    cwd=os.getcwd()
    os.chdir('/')
    try:
        vfs.umount(ROOT)
    except Exception:
        os.chdir(cwd)
        raise
    mounted=False
    try:
        vfs.mount(vfs.VfsFat(bdev),ROOT,readonly=False)
        mounted=True
        if sorted(os.listdir(ROOT))!=before:raise OSError('Unexpected system partition')
        return operation()
    finally:
        try:
            if mounted:sync()
        finally:
            if mounted:vfs.umount(ROOT)
            vfs.mount(vfs.VfsFat(bdev),ROOT,readonly=True)
            os.chdir(cwd)


def boot():
    global BOOT_HOOK_RAN
    BOOT_HOOK_RAN=False
    if exists(JOURNAL):writable(lambda:finish(read_json(JOURNAL),exists(COMMITTED)))
    elif exists(COMMITTED):writable(lambda:remove(COMMITTED))
    BOOT_HOOK_RAN=True

def request(path,raw=False):
    from curnt_shared_config import SERVER_URL,API_TOKEN,TLS_CA_DER_B64
    from curnt_tls_client import request as req
    r=req(SERVER_URL.rstrip('/'),'/api/tufty/update/'+path,None,{'Authorization':'Bearer '+API_TOKEN},TLS_CA_DER_B64)
    try:
        if r.status_code==409 and path.startswith('check?'):raise OSError('Bootstrap / Freigabe prüfen (409)')
        if r.status_code!=200:raise OSError('OTA HTTP %s'%r.status_code)
        return r.content if raw else r.json()
    finally:r.close()

def check():
    old=read_json(RESULT) if exists(RESULT) else {}
    return request('check?bootstrap='+str(BOOTSTRAP)+'&version='+release()+'&job='+old.get('job','')+'&result='+old.get('result',''))

def validate(response):
    job=response['job'];manifest=response['files'];target=response['version']
    if not isinstance(job,str) or len(job)!=24 or any(c not in '0123456789abcdef' for c in job):raise ValueError('Invalid job')
    if not isinstance(target,str) or not 1<=len(target)<=48 or any(c not in '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ._-' for c in target):raise ValueError('Invalid version')
    if not isinstance(manifest,list) or not 1<=len(manifest)<=64:raise ValueError('Invalid manifest')
    names=set()
    for e in manifest:
        name=e['name'];path_for(name);n=e['size'];h=e['sha256']
        if name in names or type(n) is not int or not 0<=n<=524288 or not isinstance(h,str) or len(h)!=64 or any(c not in '0123456789abcdef' for c in h):raise ValueError('Invalid file metadata')
        names.add(name)
    if not set(SHARED).issubset(names) or not any('apps/'+app+'/__init__.py' in names for app in APPS):raise ValueError('Incomplete payload')
    return job,manifest,target

def power_allowed(badge):
    # USB or a verified battery reading strictly above 50 percent.
    try:
        if badge.usb_connected() is True:return True
    except Exception:pass
    try:
        level=badge.battery_level()
        return type(level) in (int,float) and 50 < level <= 100
    except Exception:return False


def install(response,progress,has_power):
    if not BOOT_HOOK_RAN:raise OSError('Boot hook required')
    if exists(JOURNAL):raise OSError('Unresolved journal')
    if not has_power():raise OSError('USB power or battery above 50% required')
    validate(response)
    result=writable(lambda:_install_writable(response,progress,has_power))
    try:check()
    except Exception:pass
    return result

def _install_writable(response,progress,has_power):
    job,manifest,target=validate(response)
    changed=[]
    try:
        for i,e in enumerate(manifest):
            p=path_for(e['name']);mkdirs(p)
            if exists(p+'.ota-old'):raise OSError('Unresolved backup')
            remove(p+'.ota-new')
            if exists(p) and os.stat(p)[6]==e['size'] and digest(p)==e['sha256']:continue
            changed.append({'name':e['name'],'existed':exists(p),'index':i,'size':e['size'],'sha256':e['sha256']})
        st=os.statvfs(ROOT)
        if sum(e['size'] for e in changed)+131072>st[0]*st[3]:raise OSError('Not enough flash')
        total=sum(e['size'] for e in changed);done=0;progress(done,total)
        for e in changed:
            p=path_for(e['name'])+'.ota-new';offset=0
            with open(p,'wb') as f:
                while offset<e['size']:
                    if not has_power():raise OSError('USB power or battery above 50% required')
                    data=request('file?job='+job+'&i='+str(e['index'])+'&offset='+str(offset),True)
                    if len(data)!=min(CHUNK,e['size']-offset):raise OSError('Truncated update block')
                    f.write(data);offset+=len(data);done+=len(data);del data;progress(done,total)
            if os.stat(p)[6]!=e['size'] or digest(p)!=e['sha256']:raise OSError('Update hash mismatch')
        sync()
        if not has_power():raise OSError('USB power or battery above 50% required')
        # Revalidate approval and timer idle after the last downloaded byte.
        latest=check()
        if not latest.get('available') or latest.get('job')!=job or latest.get('files')!=manifest:raise OSError('Update no longer approved')
        if not has_power():raise OSError('USB power or battery above 50% required')
        j={'job':job,'changed':changed,'version':target}
        write_json(JOURNAL,j)
        for e in changed:
            p=path_for(e['name'])
            if e['existed']:os.rename(p,p+'.ota-old');sync()
            os.rename(p+'.ota-new',p);sync()
        # Check the whole installed payload before discarding the backups.
        for e in manifest:
            p=path_for(e['name'])
            if os.stat(p)[6]!=e['size'] or digest(p)!=e['sha256']:raise OSError('Installed hash mismatch')
        if release()!=target:raise OSError('Installed version mismatch')
        with open(COMMITTED,'wb') as f:f.write(b'1')
        sync();finish(j,True)
    except Exception:
        if exists(JOURNAL):finish(read_json(JOURNAL),exists(COMMITTED))
        else:
            for e in changed:remove(path_for(e['name'])+'.ota-new')
            write_json(RESULT,{'job':job,'result':'failed'})
        raise
    return True
