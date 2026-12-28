#!/usr/bin/env python3
"""Build synchronized Full/Core release packages from the canonical Full source tree."""
import argparse, hashlib, gzip, io, json, tarfile, sys, re
from check_release_identity import check as check_release_identity
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
SKIP={'private','cache','preview','logs','venv','.venv','.git','.pytest_cache','__pycache__','waveshare_epd'}
CORE_SKIP={'audit','docs','examples','flow_browser_fixture.html','firmware','curnt/drivers','curnt/app.py','curnt/app_runtime.py','curnt/app_rendering.py','curnt/app_events.py','curnt/satellite_runtime.py','curnt/boot_splash.py','systemd/curnt-splash.service','systemd/curnt-lighting.service','systemd/curnt-bluetooth-prepare.service','systemd/curnt-multi-node.service','systemd/curnt-satellite-update.service','systemd/curnt-satellite-update.path','tests'}
# The Core release delivers user help from curnt/web_help.py, not historical
# root-level RC journals, screenshots or the old browser fixture.
CORE_ROOT_DOCS={'CURNT_0.8.1_GUIDE.md','CURNT_0.8.2_GUIDE.md','CURNT_0.8.3_GUIDE.md','INTEGRATIONS.md','INTEGRATIONS.en.md','INTEGRATION_MAINTENANCE.md','RC35_ALEXA_EXPERIMENTAL.md','CORE_EDITION.md','README.md','DEBIAN_X86_64.md',
                'KNOWN_ISSUES.md','THIRD_PARTY_NOTICES.md','LICENSE_AUDIT.md',
                'STORY.md','INSTALLATION.md','USER_GUIDE.md','SECURITY.md','TESTING.md'}
# Public Core documentation contains stable-to-stable notes only. Keep the
# 0.7.x public release history; RC journals remain in the canonical Full tree.
CORE_STABLE_NOTES=re.compile(r'PATCHNOTES_(\d+)\.(\d+)\.(\d+)(?:(?:hf|ht)\d+)?\.md\Z')
def public_stable_notes(rel):
    match=CORE_STABLE_NOTES.fullmatch(rel)
    return bool(match and tuple(map(int,match.groups())) >= (0,7,1))

def filtered(rel):
    if rel.startswith('firmware/ir_bridge/'):return False
    if rel.startswith(('docs/core/', 'docs/screenshots/')):
        return False
    if rel.startswith('core_public_docs/'):
        return True
    if '/' not in rel and rel.endswith('.md') and rel not in CORE_ROOT_DOCS and not public_stable_notes(rel):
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
    from curnt.integration_catalog import markdown
    for filename, language in (('INTEGRATIONS.md','de'),('INTEGRATIONS.en.md','en')):
        if (ROOT/filename).read_text(encoding='utf-8') != markdown(language):
            raise SystemExit('Integration reference is stale: '+filename)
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
        if p.is_file(): files[rel]=(p.read_bytes(),0o755 if p.stat().st_mode&0o111 else 0o644)
    digest=hashlib.sha256()
    for rel,(data,mode) in files.items(): digest.update(rel.encode()+b'\0'+str(mode).encode()+b'\0'+hashlib.sha256(data).digest())
    out.mkdir(parents=True,exist_ok=True)
    for edition in ('full','core'):
        name=('curnt-' if edition=='full' else 'curnt-core-')+version
        entries={k:(transform(k,d) if edition=='core' else d,m) for k,(d,m) in files.items() if edition=='full' or not filtered(k)}
        if edition=='core':
            for k,(data,mode) in files.items():
                if k.startswith('core_public_docs/'):
                    public_path=k.split('/',1)[1]
                    if not filtered(public_path):
                        entries[public_path]=(data,mode)
        entries['EDITION']=((edition+'\n').encode(),0o644)
        entries['BUILD_MANIFEST.json']=(json.dumps({'version':version,'edition':edition,'source_sha256':digest.hexdigest(),'exclusions':sorted(CORE_SKIP)+['root-level historical Markdown files'] if edition=='core' else []},indent=2).encode()+b'\n',0o644)
        with (out/(name+'.tar.gz')).open('wb') as raw, gzip.GzipFile(filename='',fileobj=raw,mtime=0,mode='wb') as gz, tarfile.open(fileobj=gz,mode='w') as tar:
            for rel,(data,mode) in sorted(entries.items()):
                ti=tarfile.TarInfo(name+'/'+rel);ti.size=len(data);ti.mode=mode;ti.mtime=0;tar.addfile(ti,io.BytesIO(data))
        print(name, len(entries), digest.hexdigest())
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);build(p.parse_args().output)
