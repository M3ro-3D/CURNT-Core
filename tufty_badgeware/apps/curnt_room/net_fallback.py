"""Local CURNT connection helper for Badgeware apps.

GET may fall back to a previously verified private LAN IP. POST is never
retried: once transmitted its result may be unknown. A cached IP must match the
configured hostname/port so changing the master URL invalidates old records.
"""
import json
import socket
import time

_bad_until=0
_last_resolve=0

def _parts(base):
    if not base.startswith('http://'):
        return None
    value=base[7:].split('/',1)[0]
    if '@' in value or '[' in value:
        return None
    host,sep,port=value.partition(':')
    # MicroPython lacks some CPython string predicates: validate ASCII DNS/IP explicitly.
    # Preserve the original allowed host format without importing extra modules.
    cleaned = host.replace('-', '').replace('.', '')
    allowed = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    if not cleaned or any(ch not in allowed for ch in cleaned):
        return None
    try:port=int(port) if sep else 80
    except ValueError:return None
    if not 1<=port<=65535:return None
    return host,port

def _private(ip):
    try:parts=[int(v) for v in ip.split('.')]
    except ValueError:return False
    if len(parts)!=4 or any(v<0 or v>255 for v in parts):return False
    return parts[0]==10 or (parts[0]==172 and 16<=parts[1]<=31) or (parts[0]==192 and parts[1]==168) or parts[0]==127

def _load(path,base):
    try:
        with open(path,'r') as f: data=json.load(f)
        if data.get('host')==base and _private(data.get('ip','')):return data['ip']
    except Exception:pass
    return None

def _save(path,base,ip):
    if not _private(ip) or _load(path,base)==ip:return
    try:
        with open(path,'w') as f:json.dump({'host':base,'ip':ip},f)
    except Exception:pass # Cache is optional and never blocks operations.

def _resolved(host,port):
    try:
        for row in socket.getaddrinfo(host,port):
            ip=row[-1][0]
            if _private(ip):return ip
    except Exception:pass
    return None

def send(base,path,payload,headers,requests,wifi,cache_path):
    global _bad_until,_last_resolve
    # Once Wi-Fi has joined, never call connect() again from a request.
    # The working CURNT CONNECTION CHECK uses is_connected() + requests.get().
    # Connection and retry timing belongs to WiFiConnection.ready().
    if not wifi.is_connected():
        raise OSError('wifi_not_connected')
    base=base.rstrip('/')
    p=_parts(base)
    if p and _private(p[0]):
        # Explicit LAN IP: exact transport proven by the diagnostic app.
        # Avoid a needless cache read and DNS/fallback logic on every request.
        url=base+path
        return (requests.get(url,headers=headers) if payload is None else
                requests.post(url,data=json.dumps(payload),headers=headers))
    cache=_load(cache_path,base) if p else None
    fallback=('http://'+cache+(':'+str(p[1]) if p[1]!=80 else '')) if cache else ''
    # Only use fallback when it came from an actually successful hostname request.
    now=time.ticks_ms()
    stale=time.ticks_diff(_bad_until,now)>0 if hasattr(time,'ticks_diff') else _bad_until>now
    first=fallback if stale and fallback else base
    choices=[first]
    if payload is None:
        other=base if first!=base else fallback
        if other and other!=first:choices.append(other)
    for i,target in enumerate(choices):
        try:
            url=target+path
            result=requests.get(url,headers=headers) if payload is None else requests.post(url,data=json.dumps(payload),headers=headers)
            if target==base:
                _bad_until=0
                if p and not _private(p[0]) and 200<=result.status_code<500:
                    if not _last_resolve or (time.ticks_diff(now,_last_resolve)>=600000 if hasattr(time,'ticks_diff') else now-_last_resolve>=600000):
                        _last_resolve=now
                        ip=_resolved(p[0],p[1]);_save(cache_path,base,ip)
            return result
        except Exception:
            if target==base:
                # Sticky fallback after hostname failure, retry periodic DNS via GET.
                _bad_until=time.ticks_add(now,60000) if hasattr(time,'ticks_add') else now+60000
            if i==len(choices)-1:raise
    return None


class WiFiConnection:
    """Tick Badgeware's asynchronous STA join without delaying HTTP by POLL_MS.

    Badgeware wifi.connect() starts association on the first call and advances
    its retry/timeout state machine on subsequent calls. Never restart WLAN
    when already connected and never run the connection loop in a blocking wait.
    """
    def __init__(self, wifi_module, interval_ms=250):
        self.wifi = wifi_module
        self.interval_ms = interval_ms
        self.next_tick = None

    def ready(self, now=None):
        if self.wifi is None:
            return False
        if now is None:
            now = time.ticks_ms()
        try:
            # Cheap check each UI frame: no socket, DNS or HTTP call.
            if self.wifi.is_connected():
                self.next_tick = None
                return True
        except (AttributeError, OSError):
            pass
        if self.next_tick is not None and time.ticks_diff(now, self.next_tick) < 0:
            return False
        self.next_tick = time.ticks_add(now, self.interval_ms)
        try:
            # This also advances Badgeware's internal timeout/retry handling.
            return bool(self.wifi.connect())
        except (OSError, RuntimeError):
            return False
