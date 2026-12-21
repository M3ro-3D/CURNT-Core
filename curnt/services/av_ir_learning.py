"""One-shot IR learning via the existing authenticated HA connection.

No new listening port, polling of HA state, permanent event subscription or
persistent recording. Each draft is scoped to the logged-in admin and room.
"""
from contextlib import contextmanager
import hashlib
import json
import math
import re
import secrets
import threading
import time
from urllib.parse import urlsplit, urlunsplit

from curnt.services import av_ir, badgeware

EVENT='esphome.curnt_ir_learned'
CAPTURE_SECONDS=25
DRAFT_SECONDS=600
MAX_SESSIONS=32
_LOCK=threading.RLock()
_DRAFTS={}
_ACTIVE={}
_TRANSMITTING=set()

def raw_to_pronto(raw,frequency=38000):
    """A demodulating receiver supplies signed microseconds, not carrier Hz.
    Normalize alternating marks/spaces. Append a trailing gap if needed.
    """
    if frequency not in (36000,38000,40000):
        raise ValueError('Unterstützte Trägerfrequenzen: 36, 38 und 40 kHz.')
    if not isinstance(raw,str) or len(raw)>10000 or not raw.startswith('raw:'):
        raise ValueError('Ungültiges IR-Signal.')
    values=raw[4:].split(',')
    if not 8<=len(values)<=1022 or any(not re.fullmatch(r'-?[0-9]{1,6}',v) for v in values):
        raise ValueError('Kein vollständiger IR-Befehl. Bitte kurz erneut drücken.')
    pulses=[int(v) for v in values]
    if pulses[0]<0:pulses=pulses[1:]
    if len(pulses)<8 or sum(abs(v) for v in pulses)<2000:
        raise ValueError('IR-Signal zu kurz.')
    if any((v<=0 if i%2==0 else v>=0) or not 50<=abs(v)<=100000 for i,v in enumerate(pulses)):
        raise ValueError('IR-Signal unvollständig oder gestört.')
    if len(pulses)%2:pulses.append(-20000)
    # A final inter-frame space is not measured reliably; preserve at least
    # 20 ms so the transmitter can finish one frame cleanly.
    pulses[-1]=-max(abs(pulses[-1]),20000)
    divisor=round(1e6/(frequency*.241246))
    unit=divisor*.241246
    words=[0,divisor,len(pulses)//2,0]+[max(1,round(abs(v)/unit)) for v in pulses]
    if any(v>65535 for v in words):raise ValueError('IR-Signal zu lang.')
    return av_ir.pronto(' '.join(f'{v:04X}' for v in words))

def _identity(path,room,owner):
    return str(path),room,hashlib.sha256(str(owner).encode()).hexdigest()

def _prune():
    now=time.monotonic()
    for token,d in list(_DRAFTS.items()):
        if d['state'] not in ('arming','waiting') and token not in _ACTIVE.values() and (now-d['updated']>DRAFT_SECONDS or (d['state'] in ('saved','cancelled') and now-d['updated']>5)):
            del _DRAFTS[token]

def _lookup(path,room,owner,token):
    _prune()
    d=_DRAFTS.get(token)
    if not d or d['scope']!=_identity(path,room,owner):
        raise ValueError('Lernvorgang nicht gefunden oder abgelaufen.')
    return d

def _update(d,state,**data):
    d.update(state=state,updated=time.monotonic(),**data)

def _public(d):
    result={'token':d['token'],'state':d['state'],'frequency':d['frequency']}
    if d['state']=='waiting':result['remaining']=max(0,math.ceil(d['deadline']-time.monotonic()))
    if d['state']=='captured':result['code']=d['code']
    if 'message' in d:result['message']=d['message']
    return result

def status(path,room,owner,token):
    with _LOCK:return _public(_lookup(path,room,owner,token))

def cancel(path,room,owner,token):
    with _LOCK:
        d=_lookup(path,room,owner,token)
        if d['state'] in ('arming','waiting','captured'):
            d['cancel'].set();d.pop('code',None);_update(d,'cancelled')
        return _public(d)

def draft(path,room,owner,token):
    with _LOCK:
        d=_lookup(path,room,owner,token)
        if d['state']!='captured':raise ValueError('Noch kein IR-Befehl erkannt.')
        return {'bridge':d['bridge'],'code':d['code'],'frequency':d['frequency']}

def consumed(path,room,owner,token):
    with _LOCK:
        d=_lookup(path,room,owner,token);d.pop('code',None);_update(d,'saved')

def busy(bridge):
    with _LOCK:return bridge in _ACTIVE or bridge in _TRANSMITTING

@contextmanager
def transmission(bridge):
    """Don't record the bridge's own emitted IR, or overlap its sends."""
    with _LOCK:
        if bridge in _ACTIVE or bridge in _TRANSMITTING:
            raise ValueError('IR-Bridge ist beschäftigt. Lernvorgang zuerst beenden.')
        _TRANSMITTING.add(bridge)
    try:yield
    finally:
        with _LOCK:_TRANSMITTING.discard(bridge)

def start(path,room,owner,bridge,frequency,ha):
    if room not in badgeware.load(path).get('room_control_rooms',{}):
        raise ValueError('Unbekannter Raum.')
    if frequency not in (36000,38000,40000):raise ValueError('Ungültige Trägerfrequenz.')
    if bridge not in av_ir.bridge_capabilities(ha)[1]:
        raise ValueError('Die gewählte Bridge unterstützt Anlernen noch nicht.')
    with _LOCK:
        _prune()
        if bridge in _ACTIVE or bridge in _TRANSMITTING:
            raise ValueError('Diese IR-Bridge ist beschäftigt.')
        if len(_DRAFTS)>=MAX_SESSIONS:
            for old,entry in sorted(_DRAFTS.items(),key=lambda pair:pair[1]['updated']):
                if old not in _ACTIVE.values() and entry['state'] in ('saved','cancelled','failed','timeout'):
                    del _DRAFTS[old]
                    if len(_DRAFTS)<MAX_SESSIONS:break
        if len(_ACTIVE)>=4 or len(_DRAFTS)>=MAX_SESSIONS:
            raise ValueError('Zu viele Lernvorgänge. Bitte beenden oder warten.')
        token='curnt_'+secrets.token_hex(16)
        d={'token':token,'scope':_identity(path,room,owner),'bridge':bridge,
           'frequency':frequency,'state':'arming','updated':time.monotonic(),
           'cancel':threading.Event()}
        _DRAFTS[token]=d;_ACTIVE[bridge]=token
        try:threading.Thread(target=_worker,args=(d,ha),daemon=True,name='curnt-ir-learn').start()
        except Exception:
            _DRAFTS.pop(token,None);_ACTIVE.pop(bridge,None);raise
        return _public(d)

def _ws_url(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError('Ungültige Home-Assistant-Adresse.')
    return urlunsplit(('wss' if p.scheme=='https' else 'ws',p.netloc,p.path.rstrip('/')+'/api/websocket','',''))

def _recv(ws):
    raw=ws.recv()
    if not isinstance(raw,(str,bytes)) or len(raw)>65536:raise ValueError('Ungültige HA-Ereignisantwort.')
    value=json.loads(raw)
    if not isinstance(value,dict):raise ValueError('Ungültige HA-Ereignisantwort.')
    return value

def _connect(ha):
    import websocket
    ws=websocket.create_connection(_ws_url(ha.url),timeout=5,redirect_limit=0,http_no_proxy=["*"])
    try:
        if _recv(ws).get('type')!='auth_required':raise RuntimeError('HA authentication required')
        ws.send(json.dumps({'type':'auth','access_token':ha.token}))
        if _recv(ws).get('type')!='auth_ok':raise RuntimeError('HA authentication failed')
        ws.send(json.dumps({'id':1,'type':'subscribe_events','event_type':EVENT}))
        result=_recv(ws)
        if result.get('type')!='result' or result.get('id')!=1 or result.get('success') is not True:
            raise RuntimeError('HA event subscription failed')
        ws.settimeout(1)
        return ws
    except Exception:
        ws.close();raise

def capture_event(message,d):
    if message.get('type')!='event' or message.get('id')!=1:return None
    event=message.get('event')
    if not isinstance(event,dict) or event.get('event_type')!=EVENT:return None
    data=event.get('data')
    if not isinstance(data,dict) or data.get('nonce')!=d['token']:return None
    bridge=data.get('bridge')
    if not isinstance(bridge,str) or bridge.replace('-','_')!=d['bridge'].removesuffix('_send_pronto'):
        return None
    return raw_to_pronto(data.get('timings'),d['frequency'])

def _worker(d,ha):
    ws=None;armed=False;received=False
    prefix=d['bridge'].removesuffix('_send_pronto')
    try:
        ws=_connect(ha)
        if d['cancel'].is_set():return
        # The subscription is ready before the node is armed.
        armed=True
        ha.service('esphome',prefix+'_learn_pronto',{'nonce':d['token']})
        with _LOCK:
            if d['cancel'].is_set():return
            _update(d,'waiting',deadline=time.monotonic()+CAPTURE_SECONDS)
        import websocket
        while not d['cancel'].is_set() and time.monotonic()<d['deadline']:
            try:message=_recv(ws)
            except (TimeoutError,websocket.WebSocketTimeoutException):continue
            try:code=capture_event(message,d)
            except ValueError as exc:
                # The node sends only one detected frame; arm again explicitly.
                with _LOCK:
                    if not d['cancel'].is_set():_update(d,'failed',message=str(exc))
                return
            if code:
                with _LOCK:
                    if not d['cancel'].is_set():
                        received=True
                        _update(d,'captured',code=code)
                        # The firmware disarms before sending the event.
                        _ACTIVE.pop(d['bridge'],None)
                return
        with _LOCK:
            if not d['cancel'].is_set():_update(d,'timeout',message='Kein IR-Signal erkannt. Empfang, Sichtkontakt und Freigabe der HA-Aktionen an der Bridge prüfen.')
    except Exception:
        with _LOCK:
            if not d['cancel'].is_set():_update(d,'failed',message='IR-Lernverbindung fehlgeschlagen. ESPHome und Home Assistant prüfen.')
    finally:
        if ws is not None:
            try:ws.close()
            except Exception:pass
        if armed and not received:
            try:ha.service('esphome',prefix+'_cancel_learning',{'nonce':d['token']})
            except Exception:pass  # ESPHome also disarms automatically.
        with _LOCK:
            if _ACTIVE.get(d['bridge'])==d['token']:_ACTIVE.pop(d['bridge'],None)
