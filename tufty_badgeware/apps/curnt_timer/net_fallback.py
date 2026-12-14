"""Local CURNT connection helper for Badgeware apps.

A hostname may use its previously verified private LAN IP on DNS failure.
Every connection must verify the configured private CA. POST is never retried. A cached IP must match the
configured hostname/port so changing the master URL invalidates old records.
"""
import json
import socket
import time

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

_last_failure=None

def send(base,path,payload,headers,wifi,cache_path):
    global _last_failure
    try:
        if payload is None and 'X-CURNT-Version' not in headers:
            try:
                with open('/system/curnt_tufty_release.txt') as f:version=f.read().strip()
                if version:headers=dict(headers);headers['X-CURNT-Version']=version
            except OSError:pass
        response=_send(base,path,payload,headers,wifi,cache_path)
        _last_failure=None
        return response
    except Exception as exc:
        failure=str(exc)
        if failure != _last_failure:
            print('CURNT HTTPS:',type(exc).__name__,failure)
            _last_failure=failure
        raise


def _send(base,path,payload,headers,wifi,cache_path):
    from curnt_shared_config import TLS_CA_DER_B64
    from curnt_tls_client import request, endpoint
    if not wifi.is_connected():raise OSError('wifi_not_connected')
    base=base.rstrip('/')
    host,port=endpoint(base)
    if _private(host):return request(base,path,payload,headers,TLS_CA_DER_B64)
    cache=_load(cache_path,base)
    # Never retry a POST. Use a known IP only if the normal DNS lookup fails,
    # and keep the original CA and TLS server identity for every connection.
    try: ip=_resolved(host,port)
    except Exception:ip=None
    if not ip:ip=cache
    if not ip:raise OSError('CURNT master not resolved')
    response=request(base,path,payload,headers,TLS_CA_DER_B64,ip=ip)
    if 200<=response.status_code<500:_save(cache_path,base,ip)
    return response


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
