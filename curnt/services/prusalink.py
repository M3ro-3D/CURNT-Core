"""Local PrusaLink v1 client; credentials remain on the master."""
import io
import hashlib
import json
import subprocess
import urllib.request as u
from urllib.parse import urlsplit, quote
from PIL import Image

MAX_BODY = 4 * 1024 * 1024
IDLE = {'IDLE','READY','FINISHED','STOPPED'}

def fingerprint(config):
    return hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()


class NoRedirect(u.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_url(url, schemes):
    p = urlsplit(url)
    if p.scheme not in schemes or not p.hostname or p.fragment or any(ord(c)<32 for c in url):
        raise ValueError('Ungültige URL')
    _ = p.port
    return p


def validate_config(name, url, secret, camera, auth='key', username='maker'):
    p = validate_url(url, ('http','https'))
    if p.username or p.password or p.path not in ('','/') or p.query:
        raise ValueError('PrusaLink URL ohne Pfad oder Zugangsdaten eingeben')
    if not 1 <= len(name) <= 64 or not 1 <= len(secret) <= 256 or auth not in ('key','digest') or not 1 <= len(username) <= 64:
        raise ValueError('Ungültige Druckerkonfiguration')
    if camera:
        validate_url(camera, ('rtsp','rtsps','http','https'))
    return dict(name=name, url=url.rstrip('/'), secret=secret, camera=camera, auth=auth, username=username)


class PrusaLink:
    def __init__(self, config):
        self.config = config
        self.url = config['url']
        pm = u.HTTPPasswordMgrWithDefaultRealm()
        pm.add_password(None,self.url,config.get('username','maker'),config['secret'])
        self.opener = u.build_opener(u.ProxyHandler({}), NoRedirect(),u.HTTPDigestAuthHandler(pm))

    def request(self,path,method='GET',binary=False):
        # References from firmware must remain on the configured printer.
        parsed=urlsplit(path)
        if not path.startswith('/') or path.startswith('//') or parsed.netloc or parsed.scheme or parsed.fragment or '\\' in path:
            raise ValueError('Invalid printer reference')
        headers={'Accept':'application/json' if not binary else 'image/*'}
        if self.config.get('auth','key')=='key': headers['X-Api-Key']=self.config['secret']
        req=u.Request(self.url+path,method=method,headers=headers,data=b'' if method in ('POST','PUT') else None)
        with self.opener.open(req,timeout=4) as res:
            raw=res.read(MAX_BODY+1)
            if len(raw)>MAX_BODY: raise ValueError('Response too large')
            if method!='GET': return None
            return raw if binary else json.loads(raw) if raw else None

    def state(self):
        s=self.request('/api/v1/status')
        p=s['printer']; j=s.get('job') or {}; job={}
        if j.get('id') is not None:
            job=self.request('/api/v1/job') or {}
            if job.get('id') != j['id']: raise ValueError('Job changed during read')
        f=job.get('file') or {}; meta=f.get('meta') or {}
        return dict(state=p['state'],job_id=j.get('id'),name=f.get('display_name') or f.get('name') or '',
                    progress=j.get('progress',job.get('progress')),remaining=j.get('time_remaining',job.get('time_remaining')),elapsed=j.get('time_printing',job.get('time_printing')),material=meta.get('filament_type') or meta.get('material_name'),
                    nozzle=p.get('temp_nozzle'),bed=p.get('temp_bed'),target_nozzle=p.get('target_nozzle'),target_bed=p.get('target_bed'),speed=p.get('speed'),
                    thumbnail=(f.get('refs') or {}).get('thumbnail'))

    def files(self, folder='/usb'):
        validate_folder(folder)
        rows=(self.request('/api/v1/files'+quote(folder,safe='/')) or {}).get('children') or []
        result=[]
        for f in rows:
            name=f.get('name','')
            if not name or '/' in name or '\\' in name or name in ('.','..') or f.get('type') not in ('PRINT_FILE','FOLDER'): continue
            result.append(dict(path=folder+'/'+name,name=f.get('display_name') or name,folder=f['type']=='FOLDER',read_only=f.get('read_only') is not False))
        return result

    def file_identity(self,path):
        validate_folder(path)
        f=self.request('/api/v1/files'+quote(path,safe='/'))
        if f.get('type')!='PRINT_FILE' or type(f.get('size')) is not int or type(f.get('m_timestamp')) is not int:
            raise ValueError('File identity unavailable')
        return dict(name=f.get('display_name') or f['name'],size=f['size'],timestamp=f['m_timestamp'],read_only=f.get('read_only') is not False)

    def execute(self, action, target):
        if action in ('pause','resume','cancel'):
            path='/api/v1/job/'+str(target)
            self.request(path if action=='cancel' else path+'/'+action, 'DELETE' if action=='cancel' else 'PUT')
        elif action in ('start','delete'):
            validate_folder(target)
            self.request('/api/v1/files'+quote(target,safe='/'), 'POST' if action=='start' else 'DELETE')
        else: raise ValueError('Unsupported action')


def validate_folder(path):
    if not isinstance(path,str) or len(path)>512 or not path.startswith('/usb') or path.split('/')[1]!='usb' or any(x in ('','.','..') for x in path.split('/')[1:]) or '\\' in path or any(ord(c)<32 for c in path):
        raise ValueError('Invalid USB path')


def jpeg(raw):
    if len(raw)>MAX_BODY: raise ValueError('Image too large')
    with Image.open(io.BytesIO(raw)) as img:
        if img.width*img.height>12_000_000: raise ValueError('Image too large')
        img.thumbnail((320,240))
        img=img.convert('RGBA')
        bg=Image.new('RGB',img.size,(18,18,18)); bg.paste(img,mask=img.getchannel('A'))
        out=io.BytesIO(); bg.save(out,'JPEG',quality=75); return out.getvalue()


def camera_frame(url):
    p=validate_url(url,('rtsp','rtsps','http','https'))
    if p.scheme.startswith('rtsp'):
        # One bounded snapshot on demand, no persistent decoder on the master.
        cmd=['ffmpeg','-nostdin','-loglevel','error','-rtsp_transport','tcp','-i',url,'-an','-frames:v','1','-vf','scale=320:240:force_original_aspect_ratio=decrease','-f','image2pipe','-vcodec','mjpeg','pipe:1']
        raw=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=30,check=True).stdout
    else:
        opener=u.build_opener(u.ProxyHandler({}),NoRedirect())
        with opener.open(url,timeout=4) as res: raw=res.read(MAX_BODY+1)
    return jpeg(raw)
