#!/usr/bin/env python3
"""Build synchronized Full/Core release packages from the canonical Full source tree."""
import argparse, hashlib, gzip, io, json, tarfile, sys
from check_release_identity import check as check_release_identity
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
SKIP={'private','cache','preview','logs','venv','.venv','.git','.pytest_cache','__pycache__','waveshare_epd'}
CORE_SKIP={'audit','docs','examples','flow_browser_fixture.html','firmware','curnt/drivers','curnt/app.py','curnt/app_runtime.py','curnt/app_rendering.py','curnt/app_events.py','curnt/satellite_runtime.py','curnt/boot_splash.py','systemd/curnt-splash.service','systemd/curnt-lighting.service','systemd/curnt-bluetooth-prepare.service','systemd/curnt-multi-node.service','systemd/curnt-satellite-update.service','systemd/curnt-satellite-update.path','tests'}
# The Core release delivers user help from curnt/web_help.py, not historical
# root-level RC journals, screenshots or the old browser fixture.
CORE_ROOT_DOCS={'CORE_EDITION.md','README.md','DEBIAN_X86_64.md',
                'KNOWN_ISSUES.md','THIRD_PARTY_NOTICES.md','LICENSE_AUDIT.md',
                'STORY.md','PATCHNOTES_0.7.7.md','PATCHNOTES_0.7.7rc34.md','PATCHNOTES_0.7.7rc33.md','PATCHNOTES_0.7.7rc32.md','PATCHNOTES_0.7.7rc31.md','PATCHNOTES_0.7.7rc30.md','PATCHNOTES_0.7.7rc29.md','PATCHNOTES_0.7.7rc28.md','PATCHNOTES_0.7.7rc27.md','PATCHNOTES_0.7.7rc26.md','PATCHNOTES_0.7.7rc25.md','PATCHNOTES_0.7.7rc24.md','PATCHNOTES_0.7.7rc23.md','PATCHNOTES_0.7.7rc22.md','PATCHNOTES_0.7.7rc21.md','PATCHNOTES_0.7.7rc20.md','PATCHNOTES_0.7.7rc19.md','PATCHNOTES_0.7.7rc18.md','PATCHNOTES_0.7.7rc17.md','PATCHNOTES_0.7.7rc16.md','PATCHNOTES_0.7.7rc15.md','PATCHNOTES_0.7.7rc14.md','PATCHNOTES_0.7.7rc13.md','PATCHNOTES_0.7.7rc12.md','PATCHNOTES_0.7.7rc11.md','PATCHNOTES_0.7.7rc10.md','PATCHNOTES_0.7.7rc9.md','PATCHNOTES_0.7.7rc8.md','PATCHNOTES_0.7.7rc7.md','PATCHNOTES_0.7.7rc6.md','PATCHNOTES_0.7.7rc5.md','PATCHNOTES_0.7.7rc4.md','PATCHNOTES_0.7.7rc3.md','PATCHNOTES_0.7.7rc2.md','PATCHNOTES_0.7.7rc1.md','PATCHNOTES_0.7.6.md','PATCHNOTES_0.7.5.md','PATCHNOTES_0.7.5rc3.md','PATCHNOTES_0.7.5rc2.md','PATCHNOTES_0.7.5rc1.md','PATCHNOTES_0.7.4.md','PATCHNOTES_0.7.3.md','PATCHNOTES_0.7.3rc4.md','PATCHNOTES_0.7.3rc3.md','PATCHNOTES_0.7.3rc2.md','PATCHNOTES_0.7.3rc1.md','PATCHNOTES_0.7.1.md','PATCHNOTES_0.7.2.md','INSTALLATION.md','USER_GUIDE.md','SECURITY.md','TESTING.md'}
def filtered(rel):
    if rel.startswith(('docs/core/', 'docs/screenshots/')):
        return False
    if rel.startswith('core_public_docs/'):
        return True
    if '/' not in rel and rel.endswith('.md') and rel not in CORE_ROOT_DOCS:
        return True
    return any(rel==x or rel.startswith(x+'/') for x in CORE_SKIP)
def transform(rel,data):
    if rel=='requirements.txt':
        return ('\n'.join(l for l in data.decode().splitlines() if not l.startswith(('gpiozero','rpi-ws281x','meshcore')))+'\n').encode()
    if rel=='systemd/curnt.service':
        return ('\n'.join(l for l in data.decode().replace('CURNT ePaper Dashboard','CURNT Core Edition').replace('curnt-splash.service curnt-lighting.service','network-online.target').splitlines() if not l.startswith(('SupplementaryGroups=','Environment=GPIOZERO_PIN_FACTORY=','ConditionPathExists=/opt/curnt/private/hardware_ready')))+'\n').encode()
    if rel=='systemd/curnt-restart.service':
        return ('\n'.join(l for l in data.decode().splitlines() if 'configure_addressable_led_system' not in l and 'restart curnt-lighting.service' not in l)+'\n').encode()
    return data

def build(out):
    if (ROOT/'EDITION').read_text().strip()!='full': raise SystemExit('Build from canonical full tree only')
    # A source release must pass its own identity contract before packaging.
    identity_errors = check_release_identity(ROOT)
    if identity_errors:
        raise SystemExit('Release-Identität ungültig: ' + '; '.join(identity_errors))
    version=(ROOT/'VERSION').read_text().strip()
    from curnt.core_release_notes import validate_history
    validate_history(version)
    files={}
    for p in sorted(ROOT.rglob('*')):
        rel=p.relative_to(ROOT).as_posix()
        if any(x in SKIP for x in p.relative_to(ROOT).parts) or p.suffix in ('.pyc','.pyo') or rel in {'EDITION','BUILD_MANIFEST.json'}: continue
        if p.is_symlink(): raise ValueError('Unexpected symlink '+rel)
        if p.is_file(): files[rel]=(p.read_bytes(),p.stat().st_mode&0o777)
    digest=hashlib.sha256()
    for rel,(data,mode) in files.items(): digest.update(rel.encode()+b'\0'+str(mode).encode()+b'\0'+hashlib.sha256(data).digest())
    out.mkdir(parents=True,exist_ok=True)
    for edition in ('full','core'):
        name=('curnt-' if edition=='full' else 'curnt-core-')+version
        entries={k:(transform(k,d) if edition=='core' else d,m) for k,(d,m) in files.items() if edition=='full' or not filtered(k)}
        if edition=='core':
            for k,(data,mode) in files.items():
                if k.startswith('core_public_docs/'):
                    entries[k.split('/',1)[1]]=(data,mode)
        entries['EDITION']=((edition+'\n').encode(),0o644)
        entries['BUILD_MANIFEST.json']=(json.dumps({'version':version,'edition':edition,'source_sha256':digest.hexdigest(),'exclusions':sorted(CORE_SKIP)+['root-level historical Markdown files'] if edition=='core' else []},indent=2).encode()+b'\n',0o644)
        with (out/(name+'.tar.gz')).open('wb') as raw, gzip.GzipFile(filename='',fileobj=raw,mtime=0,mode='wb') as gz, tarfile.open(fileobj=gz,mode='w') as tar:
            for rel,(data,mode) in sorted(entries.items()):
                ti=tarfile.TarInfo(name+'/'+rel);ti.size=len(data);ti.mode=mode;ti.mtime=0;tar.addfile(ti,io.BytesIO(data))
        print(name, len(entries), digest.hexdigest())
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);build(p.parse_args().output)
