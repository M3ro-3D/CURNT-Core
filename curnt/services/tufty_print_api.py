"""Master-owned Print Monitor API; two-step one-time confirmation for every write."""
import base64
import hmac
import json
import logging
import secrets
import threading
import time
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.error import HTTPError
from curnt.services import badgeware
from curnt.services.prusalink import PrusaLink, IDLE, jpeg, camera_frame, validate_config, fingerprint
from curnt.atomic_io import atomic_write_json
from curnt.services.print_job_display import describe as describe_print_job

LOCK=threading.RLock()
PENDING={}
CACHE={}
FRAMES={}
TTL=15
# RTSP decoding is expensive on the Pi Zero 2 W. Never hold the HTTP handler
# while FFmpeg negotiates a stream (measured >10 seconds on a Buddy3D).
CAMERA_LOCK=threading.Lock()
CAMERA_SLOTS=threading.BoundedSemaphore(1)
CAMERA_FRAMES={}
CAMERA_WORKERS={}
CAMERA_ATTEMPTS={}
CAMERA_GENERATION=0
logger=logging.getLogger(__name__)


def _camera_snapshot(key, url, generation):
    try:
        raw=camera_frame(url)  # FFmpeg has a 30-second initial-frame limit.
        encoded=base64.b64encode(raw).decode('ascii')
        with CAMERA_LOCK:
            if generation==CAMERA_GENERATION:
                CAMERA_FRAMES[key]=(time.monotonic(),{'source':'camera','jpeg':encoded})
    except (OSError, ValueError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        # Never log the configured URL: it can contain camera credentials.
        logger.warning('Prusa-Kamera: Standbild fehlgeschlagen (%s)',type(exc).__name__)
    except Exception as exc:
        logger.warning('Prusa-Kamera: unerwarteter Fehler (%s)',type(exc).__name__)
    finally:
        with CAMERA_LOCK:
            CAMERA_WORKERS.pop(key,None)
        CAMERA_SLOTS.release()


def _get_camera_frame(config):
    key=fingerprint(config)
    now=time.monotonic()
    with CAMERA_LOCK:
        existing=CAMERA_FRAMES.get(key)
        # One active decoder at most across all printers. Failure cooldown 15s.
        since=now-CAMERA_ATTEMPTS.get(key,-1000)
        due=since >= (10 if existing else 15)
        if due and key not in CAMERA_WORKERS and CAMERA_SLOTS.acquire(blocking=False):
            CAMERA_ATTEMPTS[key]=now
            thread=threading.Thread(target=_camera_snapshot,args=(key,config['camera'],CAMERA_GENERATION),daemon=True,name='curnt-prusa-camera')
            CAMERA_WORKERS[key]=thread
            try:
                thread.start()
            except RuntimeError:
                # Failed startup must not permanently consume the decoder slot.
                CAMERA_WORKERS.pop(key,None)
                CAMERA_SLOTS.release()
                logger.warning('Prusa-Kamera: Worker konnte nicht gestartet werden')
        return existing[1] if existing is not None and now-existing[0] < 120 else None


def configure(path,key,form,*,ha_states=()):
    def v(k,d=''): return (form.get(k) or [d])[0]
    with LOCK, badgeware.locked(path) as doc:
        mode=v('print_settings')
        if mode=='access' and key not in badgeware.entries(doc): raise ValueError('Device not found')
        if mode=='access' and key is None: raise ValueError('Device not found')
        if mode!='access' and key is not None: raise ValueError('Configure printers under System')
        printers=doc.setdefault('prusa_printers',{})
        if mode=='access':
            target=doc if key=='legacy' else doc['badgeware'][key]
            provider=v('print_provider',target.get('print_provider','prusalink_direct'))
            if provider not in ('prusalink_direct','home_assistant'): raise ValueError('Unknown printer provider')
            if provider=='home_assistant':
                from curnt.services.tufty_print_ha import groups
                selected=v('print_ha_id',target.get('print_ha_id',''))
                config=groups(ha_states).get(selected)
                if config is None and selected==target.get('print_ha_id'): config=target.get('print_ha_config')
                if not config and v('print_enabled')=='1': raise ValueError('Select HA printer')
                if config: target.update(print_ha_id=selected,print_ha_config=config)
            target['print_provider']=provider
            target['print_enabled']=v('print_enabled')=='1'
            if provider=='prusalink_direct': target['print_control']=target['print_enabled'] and v('print_control')=='1' 
        elif mode=='save':
            pid=v('printer_id')
            if pid and pid not in printers: raise ValueError('Printer not found')
            if not pid and len(printers)>=16: raise ValueError('Printer limit')
            old=printers.get(pid,{})
            config=validate_config(v('printer_name').strip(),v('printer_url').strip(),v('printer_secret') or old.get('secret',''),v('printer_camera').strip(),v('printer_auth','key'),v('printer_username','maker'))
            printers[pid or secrets.token_hex(12)]=config
        elif mode=='remove':
            if v('printer_id') not in printers: raise ValueError('Printer not found')
            del printers[v('printer_id')]
        else: raise ValueError('Unknown setting')
        atomic_write_json(path,doc,mode=0o600)
        CACHE.clear(); FRAMES.clear(); PENDING.clear()
        global CAMERA_GENERATION
        with CAMERA_LOCK:
            CAMERA_GENERATION+=1
            CAMERA_FRAMES.clear()
            CAMERA_ATTEMPTS.clear()


def printer_registry(doc,key,item):
    target=doc if key=='legacy' else item
    if target.get('print_enabled') is not True:return {}
    if target.get('print_provider')=='home_assistant':
        config=target.get('print_ha_config')
        return {'ha-'+target['print_ha_id']:config} if config and target.get('print_ha_id') else {}
    return doc.get('prusa_printers',{})


def authenticate(path,header):
    doc=badgeware.load(path)
    for key,item in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''),'Bearer '+item['token']):
            target=doc if key=='legacy' else item
            if target.get('print_enabled') is True:
                if target.get('print_provider')=='home_assistant':
                    return key,item['token'],False,printer_registry(doc,key,item),badgeware.display_brightness(doc,key)
                return key,item['token'],target.get('print_control') is True,printer_registry(doc,key,item),badgeware.display_brightness(doc,key)
    raise PermissionError('unauthorized')


def _ambient_for_auth(path, key):
    doc = badgeware.load(path)
    return {**badgeware.display_ambient_settings(doc,key),**badgeware.caselight_settings(doc,key),**badgeware.nfc_settings(doc,key)}

def state(client,config,fresh=False,*,source=None):
    key=fingerprint(config)
    with LOCK:
        now=time.monotonic(); cached=CACHE.get(key)
        if not fresh:
            if cached and cached[1] is not None and 0<=now-cached[0]<3:return cached[1]
            if source is not None and config.get('provider')!='home_assistant':
                from curnt.services.prusa_runtime import read_printer_sample
                sample=read_printer_sample(*source,config)
                if sample is not None and (cached is None or sample[0]>=cached[0]):
                    CACHE[key]=sample;return sample[1]
        # Live checks bypass both caches. The start stamp prevents a central
        # poll that started before a write from replacing a newer local sample.
        stamp=time.monotonic();result=client.state();CACHE[key]=(stamp,result);return result


def choices(s):
    if type(s.get('job_id')) is int:
        if s['state']=='PRINTING': return ['pause','cancel']
        if s['state']=='PAUSED': return ['resume','cancel']
    if s['state'] in IDLE and s.get('job_id') is None: return ['start','delete']
    return []


def plan(client,config,action,target,expected):
    s=state(client,config,True)
    if action not in choices(s) or expected!=s['state']: raise ValueError('Printer state changed or action unavailable')
    if action in ('pause','resume','cancel'):
        if type(target) is not int or target!=s['job_id']: raise ValueError('Job changed')
        return dict(action=action,target=target,state=s['state'],name=s['name'])
    f=client.file_identity(target)
    if action=='delete' and f['read_only']: raise ValueError('Read-only file')
    return dict(action=action,target=target,state=s['state'],name=f['name'],file=f)


def prepare(auth,pid,client,config,payload):
    if not auth[2]: raise PermissionError('Monitoring only')
    cmd=plan(client,config,payload.get('action'),payload.get('target'),payload.get('state'))
    token=secrets.token_urlsafe(24)
    now=time.monotonic()
    for k,v in list(PENDING.items()):
        if v['expires']<=now or v['device']==auth[0]: del PENDING[k]
    PENDING[token]=dict(device=auth[0],credential=auth[1],pid=pid,config=fingerprint(config),cmd=cmd,expires=now+TTL)
    return dict(nonce=token,expires_in=TTL,action=cmd['action'],name=cmd['name'],printer=config['name'])


def confirm(auth,pid,client,config,payload):
    nonce=payload.get('nonce')
    if not isinstance(nonce,str): raise ValueError('Confirmation required')
    pending=PENDING.get(nonce)
    if not pending or pending['device']!=auth[0] or pending['credential']!=auth[1]: raise ValueError('Invalid confirmation')
    del PENDING[nonce]  # consume before any network request, even on failure
    if not auth[2] or pending['expires']<=time.monotonic() or pending['pid']!=pid or pending['config']!=fingerprint(config): raise ValueError('Confirmation expired or changed')
    cmd=pending['cmd']
    if plan(client,config,cmd['action'],cmd['target'],cmd['state'])!=cmd: raise ValueError('Target changed')
    if pending['expires']<=time.monotonic(): raise ValueError('Confirmation expired')
    try: client.execute(cmd['action'],cmd['target'])
    finally: CACHE[fingerprint(config)]=(time.monotonic(),None)
    return {'ok':True,'accepted':True}


def get_image(client,config,mode,*,source=None):
    # Camera works independently of PrusaLink's current job/status. This lets
    # users view a printer even if its API is temporarily unavailable.
    if mode=='camera' and config.get('camera'):
        result=_get_camera_frame(config)
        if result is not None:
            return result
    # Model image is the fallback; status polling remains on its existing path.
    try:
        current=state(client,config,source=source)
    except Exception:
        current={}
    key=(fingerprint(config),'model',current.get('job_id'),current.get('name'))
    now=time.monotonic()
    if key in FRAMES and now-FRAMES[key][0]<10:
        return FRAMES[key][1]
    result={'source':'none'}
    try:
        ref=current.get('thumbnail')
        if ref:
            result={'source':'model','jpeg':base64.b64encode(jpeg(client.request(ref,binary=True))).decode('ascii')}
    except Exception as exc:
        logger.debug('Prusa-Modellvorschau nicht verfügbar: %s',type(exc).__name__)
    for k,v in list(FRAMES.items()):
        if now-v[0]>30: FRAMES.pop(k,None)
    FRAMES[key]=(time.monotonic(),result)
    return result


def handle(handler,path,method,*,private=None):
    try:
        from curnt.services.tufty_app_status import check
        if method=='GET' and urlsplit(handler.path).path.endswith('/printers') and check(Path(path),handler.headers.get('Authorization'),'print'):
            return handler.send_json({'error':'app_not_configured'},409)
        auth=authenticate(path,handler.headers.get('Authorization'))
        url=urlsplit(handler.path); endpoint=url.path.rsplit('/',1)[-1]; query=parse_qs(url.query)
        data={}
        if method=='POST':
            n=int(handler.headers.get('Content-Length','0'))
            if not 0<n<=4096: raise ValueError('Invalid body')
            raw=handler.rfile.read(n)
            if len(raw)!=n: raise ValueError('Incomplete body')
            data=json.loads(raw)
            if not isinstance(data,dict): raise ValueError('Invalid body')
        if endpoint=='printers' and method=='GET':
            return handler.send_json({'printers':[{'id':k,'name':v['name']} for k,v in auth[3].items()], 'control':auth[2],'brightness':auth[4],**_ambient_for_auth(path,auth[0])})
        pid=data.get('printer') if method=='POST' else (query.get('printer') or [''])[0]
        if not isinstance(pid,str) or pid not in auth[3]: raise ValueError('Unknown printer')
        config=auth[3][pid]
        if config.get('provider')=='home_assistant':
            from curnt.services.tufty_print_ha import HAClient
            client=HAClient(config,private or {})
        else: client=PrusaLink(config)
        with LOCK:
            # Re-read credentials/config after acquiring the serialization lock.
            current=authenticate(path,handler.headers.get('Authorization'))
            if current[:3]!=auth[:3] or current[3].get(pid)!=config: raise ValueError('Configuration changed')
            if endpoint=='state' and method=='GET':
                s=dict(state(client,config,source=(Path(path).parent,pid))); s.pop('thumbnail',None); s['job_display']=describe_print_job(s); s.update(actions=choices(s) if auth[2] else [],printer_name=config['name'],camera=bool(config['camera']),brightness=auth[4],**_ambient_for_auth(path,auth[0])); result=s
            elif endpoint=='image' and method=='GET': result=get_image(client,config,'model' if (query.get('mode') or [''])[0]=='model' else 'camera',source=(Path(path).parent,pid))
            elif endpoint=='files' and method=='GET': result={'files':client.files((query.get('folder') or ['/usb'])[0])} if auth[2] else {'files':[]}
            elif endpoint=='prepare' and method=='POST': result=prepare(auth,pid,client,config,data)
            elif endpoint=='confirm' and method=='POST': result=confirm(auth,pid,client,config,data)
            else: raise ValueError('Invalid endpoint')
        handler.send_json(result)
    except PermissionError: handler.send_json({'error':'unauthorized_or_disabled'},403)
    except (ValueError,KeyError,TypeError): handler.send_json({'error':'rejected','outcome':'rejected'},400)
    except HTTPError as exc: handler.send_json({'error':'printer_http','outcome':'rejected' if 400<=exc.code<500 else 'unknown'},503)
    except Exception: handler.send_json({'error':'unavailable','outcome':'unknown'},503)
