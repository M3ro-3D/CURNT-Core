"""Credential-free Presto UI test package; explicit allowlist."""
import io
import zipfile
from pathlib import Path
from curnt.services import badgeware
ROOT=Path(__file__).resolve().parents[2]/'presto_badgeware'
FILES=('main.py','curnt_presto_app.py','curnt_presto_gfx.py','curnt_presto_ambient.py','curnt_ota.py','curnt_tls_client.py','curnt_presto_api.py','curnt_presto_transport.py','curnt_presto_splash.py',
       'INSTALLATION.md','LICENSE','Sora-OFL.txt','OrbitCondensed-OFL.txt','RackMono-OFL.txt','CURNT-Logo-Four-Colors.svg')
ASSETS=('Sora.af','splash.bin','splash_start.png','splash_end.png','hub.png')+tuple(
    '%s%d.png'%(prefix,i) for prefix in ('logo','menu') for i in range(4))

def archive():
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name in FILES+tuple('curnt_presto_assets/'+a for a in ASSETS):
            z.writestr(name,(ROOT/name).read_bytes())
    return out.getvalue()

def archive_for_device(path,key):
    item=badgeware.entries(badgeware.load(path)).get(key)
    if not item or badgeware.hardware_type(item)!='presto':
        raise ValueError('Presto nicht gefunden')
    from curnt.services.tufty_download import enabled_apps
    if not enabled_apps(badgeware.load(path),key):
        raise ValueError('Für dieses Presto-Gerät ist noch keine Anwendung aktiviert.')
    return archive()
