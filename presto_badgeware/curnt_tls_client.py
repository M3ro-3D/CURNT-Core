"""CURNT Tufty HTTPS transport. Never send credentials on an unverified socket."""
import socket
import ssl
import json
import binascii
import time

IDENTITY = 'curnt-master.local'
MAX_BODY = 2 * 1024 * 1024
_context=None
_context_ca=None

class Response:
    def __init__(self,status,body):
        self.status_code=status
        self.content=body
    def json(self):
        return json.loads(self.content)
    def close(self):
        self.content=b''


def endpoint(base):
    if not base.startswith('https://') or not base.endswith(':8443'):
        raise ValueError('CURNT requires https://MASTER:8443')
    host=base[8:-5]
    if not host or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-' for c in host):
        raise ValueError('Invalid master address')
    return host,8443


def verified_context(ca_b64):
    if not ca_b64:
        raise ValueError('CURNT TLS CA missing; download new configuration')
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.load_verify_locations(cadata=binascii.a2b_base64(ca_b64))
    return ctx


def _write_all(stream,data):
    sent=0
    while sent<len(data):
        n=stream.write(data[sent:])
        if not n: raise OSError('TLS write incomplete')
        sent+=n


def _read_exact(stream,n):
    buf=bytearray(n)
    pos=0
    while pos<n:
        chunk=stream.read(min(n-pos,4096))
        if not chunk: raise OSError('TLS response truncated')
        buf[pos:pos+len(chunk)]=chunk
        pos+=len(chunk)
    return bytes(buf)


def request(base,path,payload,headers,ca_b64,ip=None,sink=None):
    host,port=endpoint(base)
    if not path.startswith('/api/tufty/') or any(c in path for c in ('\r','\n',' ')):
        raise ValueError('Invalid API path')
    global _context,_context_ca
    if time.localtime()[0]<2025:
        raise OSError('CURNT TLS needs a valid device clock')
    if _context is None or _context_ca != ca_b64:
        _context=verified_context(ca_b64)
        _context_ca=ca_b64
    ctx=_context
    addr=socket.getaddrinfo(ip or host,port,0,socket.SOCK_STREAM)[0]
    sock=socket.socket(addr[0],addr[1],addr[2])
    stream=None
    try:
        sock.settimeout(15)
        sock.connect(addr[-1])
        # CERT_REQUIRED and the installation CA are mandatory; the fixed TLS
        # name is independent of the routing address (including cached IPs).
        stream=ctx.wrap_socket(sock,server_hostname=IDENTITY,do_handshake_on_connect=True)
        body=b'' if payload is None else json.dumps(payload).encode('utf-8')
        lines=[('GET' if payload is None else 'POST')+' '+path+' HTTP/1.0',
               'Host: '+host+':8443','Connection: close','Content-Length: '+str(len(body))]
        for k,v in headers.items():
            if any(c in str(k)+str(v) for c in ('\r','\n')): raise ValueError('Invalid header')
            lines.append(str(k)+': '+str(v))
        _write_all(stream,('\r\n'.join(lines)+'\r\n\r\n').encode('utf-8'))
        if body: _write_all(stream,body)
        status=stream.readline().split()
        if len(status)<2 or not status[0].startswith(b'HTTP/'): raise OSError('Invalid HTTP response')
        code=int(status[1]);length=None
        for _ in range(64):
            line=stream.readline()
            if line in (b'\r\n',b'\n'):break
            if not line or len(line)>8192:raise OSError('Invalid HTTP header')
            name,sep,value=line.partition(b':')
            if not sep:raise OSError('Invalid HTTP header')
            if name.lower()==b'content-length':
                if length is not None:raise OSError('Duplicate content length')
                length=int(value.strip())
            if name.lower()==b'transfer-encoding':raise OSError('Unexpected transfer encoding')
        else: raise OSError('Too many headers')
        if length is None or not 0<=length<=MAX_BODY:raise OSError('Invalid response length')
        if sink is not None and code==200:
            remaining=length
            while remaining:
                chunk=stream.read(min(remaining,4096))
                if not chunk: raise OSError('TLS response truncated')
                if sink.write(chunk)!=len(chunk): raise OSError('Flash write incomplete')
                remaining-=len(chunk)
            return Response(code,b'')
        return Response(code,_read_exact(stream,length))
    finally:
        try:
            if stream is not None:stream.close()
        finally:sock.close()
