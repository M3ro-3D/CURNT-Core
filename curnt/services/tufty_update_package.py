"""Per-device bundled Tufty OTA payload. Never ship credentials or bootstrap."""
from curnt.services import badgeware, tufty_download
from curnt.version import VERSION

SHARED = ('curnt_tufty_ui.py','curnt_nfc_context.py','curnt_power.py','curnt_power_boot.py',
          'system/assets/fonts/CURNT-Sora-Medium.af','curnt_tufty_release.txt')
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
