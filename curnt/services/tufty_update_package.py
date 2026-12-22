"""Per-device bundled Tufty OTA payload. Never ship credentials or bootstrap."""
import io, os, re, stat, tempfile, zipfile
from curnt.services import badgeware, tufty_download
from curnt.version import VERSION

SHARED = ('curnt_tufty_ui.py','curnt_nfc_context.py','curnt_power.py','curnt_power_boot.py',
          tufty_download.FONT_OTA_PATH,'curnt_tufty_release.txt')
APP_LEAVES = frozenset(('__init__.py','icon.png','pn532_i2c.py','dock_passive.py','dock_charge.py',
                       'dock_reader.py','net_fallback.py','tap_acceleration.py','curnt_session.py'))
CHUNK = 16384

def bundled(path, key):
    doc = badgeware.load(path)
    item = badgeware.entries(doc).get(key)
    if not item or badgeware.hardware_type(item) != 'tufty':
        raise ValueError('Tufty required')
    apps = tufty_download.enabled_apps(doc,key)
    if not apps:
        raise ValueError('Keine Tufty-App aktiviert / No Tufty app enabled')
    root = tufty_download.ASSET_ROOT
    names = list(SHARED)
    for app in apps:
        folder = root/'apps'/app
        names.extend('apps/'+app+'/'+p.name for p in sorted(folder.iterdir())
                     if p.name in APP_LEAVES and p.is_file())
        if 'apps/'+app+'/__init__.py' not in names:
            raise ValueError('Missing app entry point')
    payload = {}
    for name in names:
        p = root/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>512*1024:
            raise ValueError('Invalid Tufty payload: '+name)
        data = p.read_bytes()
        if name.endswith('.py'): compile(data,name,'exec')
        payload[name] = data
    if payload['curnt_tufty_release.txt'].decode().strip() != VERSION:
        raise ValueError('Tufty release mismatch')
    return 'tufty_bundled', VERSION, payload


# Same immutable bootstrap and credential exclusions as the bundled updater.
BOOTSTRAP_FILES = {'curnt_tls_client.py','curnt_tufty_ota.py','apps/curnt_update/__init__.py','apps/curnt_update/icon.png'}
DOC_FILES = {'README-INSTALL.txt','ICON-LICENSE.txt','LICENSE','licenses/Sora-OFL.txt'}
MAX_TOTAL = 6*1024*1024

def package_path(path): return path.parent/'tufty_uploaded_release.zip'

def parse(raw):
    if not raw or len(raw)>MAX_TOTAL: raise ValueError('Invalid Tufty ZIP size')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            entries=z.infolist();names=set();payload={};total=0
            if not 1<=len(entries)<=140:raise ValueError('Invalid Tufty ZIP entry count')
            for i in entries:
                n=i.filename;total+=i.file_size
                # Normalize USB name to legacy Bootstrap 2 wire name; reject duplicate aliases.
                if n == tufty_download.FONT_USB_PATH:n = tufty_download.FONT_OTA_PATH
                if n in names or i.flag_bits&1 or stat.S_IFMT(i.external_attr>>16) not in (0,stat.S_IFREG) or i.file_size>512*1024 or total>MAX_TOTAL:
                    raise ValueError('Invalid Tufty ZIP entry')
                names.add(n)
                if n in DOC_FILES:continue
                if n in BOOTSTRAP_FILES:
                    if z.read(i)!=(tufty_download.ASSET_ROOT/n).read_bytes():raise ValueError('Tufty bootstrap changed: USB installation required')
                    continue
                parts=n.split('/')
                if n not in SHARED and not (len(parts)==3 and parts[0]=='apps' and parts[1] in tufty_download.APP_LABELS and parts[2] in APP_LEAVES):raise ValueError('Disallowed Tufty file: '+n[:100])
                data=z.read(i)
                if n.endswith('.py'):compile(data,n,'exec')
                payload[n]=data
            if not set(SHARED).issubset(payload):raise ValueError('Missing shared Tufty files')
            version=payload['curnt_tufty_release.txt'].decode().strip()
            if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:(?:rc|hf|ht)[0-9]+)?',version) or len(version)>48:raise ValueError('Invalid Tufty version')
            if not any(n.startswith('apps/') and n.endswith('/__init__.py') for n in payload):raise ValueError('Missing Tufty app')
            return version,payload
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,SyntaxError,UnicodeError,OverflowError) as exc:raise ValueError('Invalid Tufty package') from exc

def selected(path,key,source=None):
    if source=='tufty_uploaded' or (source is None and package_path(path).is_file()):
        version,payload=parse(package_path(path).read_bytes())
        apps=tufty_download.enabled_apps(badgeware.load(path),key)
        if not apps:raise ValueError('No Tufty app enabled')
        # Never install a partial application set or an unexpected app. Require
        # every file in the corresponding bundled app, including helpers/icons.
        _,_,required=bundled(path,key)
        if not set(required).issubset(payload):raise ValueError('Uploaded ZIP lacks enabled Tufty application files')
        return 'tufty_uploaded',version,{n:data for n,data in payload.items() if n in SHARED or n.split('/')[1] in apps}
    if source not in (None,'tufty_bundled'):raise ValueError('Tufty package mismatch')
    return bundled(path,key)

def save(path,raw):
    version,_=parse(raw)
    dest=package_path(path);dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.tufty-release-',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return version
