"""Validate operator-supplied Presto packages without executing or extracting them."""
import ast, hashlib, io, os, re, stat, tempfile, zipfile
from curnt.services import presto_download

BOOTSTRAP={'main.py','curnt_ota.py','curnt_tls_client.py'}
DOCS={'INSTALLATION.md','LICENSE','Sora-OFL.txt','OrbitCondensed-OFL.txt','RackMono-OFL.txt','CURNT-Logo-Four-Colors.svg'}
REQUIRED={'curnt_presto_app.py','curnt_presto_api.py','curnt_presto_splash.py'}
MAX_FILE=2*1024*1024
MAX_TOTAL=6*1024*1024


def version(data):
    tree=ast.parse(data.decode('utf-8'))
    versions=[n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VERSION' for t in n.targets) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str)]
    if len(versions)!=1 or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:(?:rc|hf|ht)[0-9]+)?',versions[0]) or len(versions[0])>48:
        raise ValueError('Ungültige Presto-Version / Invalid Presto version')
    return versions[0]


def allowed(name):
    leaf=name.rsplit('/',1)[-1]
    return len(name)<=100 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',leaf) is not None and (name==leaf and leaf.startswith('curnt_presto_') and leaf.endswith('.py') or name=='curnt_presto_assets/'+leaf and leaf.endswith(('.png','.bin','.af','.jpg','.rgb','.dat')))


def package_path(path): return path.parent/'presto_uploaded_release.zip'


def parse(raw):
    if not raw or len(raw)>MAX_TOTAL: raise ValueError('Presto-ZIP zu groß oder leer / Invalid ZIP size')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            entries=z.infolist(); names=set(); payload={}; bootstrap=set(); total=0
            if not 1<=len(entries)<=140: raise ValueError('Invalid ZIP entry count')
            for i in entries:
                n=i.filename; total+=i.file_size
                kind=stat.S_IFMT(i.external_attr>>16)
                if n in names or i.flag_bits&1 or kind not in (0,stat.S_IFREG) or i.file_size>MAX_FILE or total>MAX_TOTAL:
                    raise ValueError('Invalid ZIP entry')
                names.add(n)
                if n in BOOTSTRAP:
                    if z.read(i)!=(presto_download.ROOT/n).read_bytes():
                        raise ValueError('Bootstrap geändert: USB-Installation nötig / Bootstrap changed: USB installation required')
                    bootstrap.add(n)
                elif n in DOCS: continue
                elif allowed(n):
                    data=z.read(i)
                    if n.endswith('.py'): compile(data,n,'exec')
                    payload[n]=data
                else: raise ValueError('Nicht erlaubter Dateiname / Disallowed file: '+n[:100])
            if not REQUIRED.issubset(payload) or bootstrap!=BOOTSTRAP or not any(n.startswith('curnt_presto_assets/') for n in payload) or len(payload)>128:
                raise ValueError('Kein vollständiges Presto-Paket / Not a complete Presto package')
            return version(payload['curnt_presto_app.py']),payload
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,SyntaxError,UnicodeError,OverflowError) as exc:
        raise ValueError('Ungültiges Presto-Paket / Invalid Presto package') from exc


def manifest(payload):
    return [{'name':n,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()} for n,data in sorted(payload.items())]


def bundled():
    root=presto_download.ROOT
    names=tuple(n for n in presto_download.FILES if allowed(n))+tuple('curnt_presto_assets/'+a for a in presto_download.ASSETS)
    payload={n:(root/n).read_bytes() for n in names}
    from curnt.version import VERSION
    target=version(payload['curnt_presto_app.py'])
    if target!=VERSION:raise ValueError('Presto release mismatch')
    return target,payload


def selected(path,source=None):
    if source=='uploaded':
        v,payload=parse(package_path(path).read_bytes()); return 'uploaded',v,payload
    if source is None and package_path(path).is_file():
        try:
            v,payload=parse(package_path(path).read_bytes())
            from curnt.version import VERSION
            from curnt.services.badgeware_update import is_newer
            # A historical manually uploaded ZIP must not freeze Presto on
            # an older release after a Master upgrade. Preserve it on disk;
            # explicit source lookups for active jobs still address that ZIP.
            if not is_newer(v,VERSION):return 'uploaded',v,payload
        except (ValueError,OSError):
            # Incompatible/missing bootstrap in an old package: use the
            # validated bundled release rather than hiding all OTA updates.
            pass
    v,payload=bundled(); return 'bundled',v,payload


def save(path,raw):
    v,payload=parse(raw)
    dest=package_path(path); dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.presto-release-',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return v
