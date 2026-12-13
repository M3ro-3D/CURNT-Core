"""Presto-only cooperative TLS transport; stable OTA/Tufty transport is unchanged."""
import asyncio, time, socket, ssl, json, errno, select
from curnt_tls_client import endpoint, verified_context, IDENTITY, MAX_BODY, Response

_context=None
_ca=None
_addr=None
_host=None
_WANT=tuple(t for t in (getattr(ssl,'SSLWantReadError',None),getattr(ssl,'SSLWantWriteError',None)) if t is not None)
_RETRY=(errno.EAGAIN, getattr(errno,'EWOULDBLOCK',errno.EAGAIN),getattr(errno,'EINPROGRESS',115),getattr(errno,'EALREADY',114))

def _remaining(deadline):
    n=time.ticks_diff(deadline,time.ticks_ms())
    if n<=0:raise OSError('CURNT TLS deadline')
    return n

async def _io(fn,arg,deadline):
    while True:
        _remaining(deadline)
        try: result=fn(arg)
        except OSError as exc:
            if not isinstance(exc,_WANT) and (not exc.args or exc.args[0] not in _RETRY):raise
            result=None
        if result is not None:return result
        await asyncio.sleep_ms(5)

async def _write(stream,data,deadline):
    view=memoryview(data);pos=0
    while pos<len(view):
        n=await _io(stream.write,view[pos:pos+4096],deadline)
        if not n:raise OSError('TLS write incomplete')
        pos+=n
        await asyncio.sleep_ms(0)

async def _response(stream,deadline):
    buf=bytearray()
    while True:
        idx=buf.find(b'\r\n\r\n')
        if idx>=0:break
        if len(buf)>=16384:raise OSError('HTTP headers too large')
        chunk=await _io(stream.read,1024,deadline)
        if not chunk:raise OSError('HTTP headers truncated')
        buf.extend(chunk)
        await asyncio.sleep_ms(0)
    if idx>16384:raise OSError('HTTP headers too large')
    lines=bytes(buf[:idx]).split(b'\r\n');status=lines[0].split()
    if len(status)<2 or not status[0].startswith(b'HTTP/'):raise OSError('Invalid HTTP response')
    code=int(status[1]);length=None
    if len(lines)>65:raise OSError('Too many headers')
    for line in lines[1:]:
        name,sep,value=line.partition(b':')
        if not sep or len(line)>8192:raise OSError('Invalid HTTP header')
        name=name.lower()
        if name==b'content-length':
            if length is not None:raise OSError('Duplicate content length')
            length=int(value.strip())
        if name==b'transfer-encoding':raise OSError('Unexpected transfer encoding')
    if length is None or not 0<=length<=MAX_BODY:raise OSError('Invalid response length')
    body=bytearray(buf[idx+4:]);del buf
    if len(body)>length:raise OSError('Unexpected response bytes')
    while len(body)<length:
        chunk=await _io(stream.read,min(4096,length-len(body)),deadline)
        if not chunk:raise OSError('TLS response truncated')
        body.extend(chunk)
        await asyncio.sleep_ms(0)
    return Response(code,bytes(body))

def reset_address():
    global _addr,_host
    _addr=None;_host=None

async def request(base,path,payload,headers,ca_b64,timeout_ms=6000):
    global _context,_ca,_addr,_host
    host,port=endpoint(base)
    if not path.startswith('/api/tufty/') or any(c in path for c in ('\r','\n',' ')):raise ValueError('Invalid API path')
    if time.localtime()[0]<2025:raise OSError('CURNT TLS needs a valid device clock')
    if _context is None or _ca!=ca_b64:
        _context=verified_context(ca_b64);_ca=ca_b64
    # The generated CURNT config uses an IP. Hostnames require a blocking DNS
    # resolution on MicroPython; cache until reconnect/error, never change TLS identity.
    if _addr is None or _host!=host:
        _addr=socket.getaddrinfo(host,port,0,socket.SOCK_STREAM)[0];_host=host
    addr=_addr;deadline=time.ticks_add(time.ticks_ms(),timeout_ms)
    sock=socket.socket(addr[0],addr[1],addr[2]);stream=None
    try:
        sock.setblocking(False)
        try:sock.connect(addr[-1])
        except OSError as exc:
            if not exc.args or exc.args[0] not in _RETRY:raise
        poll=select.poll();poll.register(sock,select.POLLOUT)
        while True:
            _remaining(deadline);events=poll.poll(0)
            if events:
                if events[0][1]&(select.POLLERR|select.POLLHUP):raise OSError('TCP connection failed')
                if events[0][1]&select.POLLOUT:break
            await asyncio.sleep_ms(5)
        poll.unregister(sock)
        # Credentials can only pass through this CERT_REQUIRED stream, with fixed SNI/CN.
        stream=_context.wrap_socket(sock,server_hostname=IDENTITY,do_handshake_on_connect=False)
        stream.setblocking(False)
        body=b'' if payload is None else json.dumps(payload).encode('utf-8')
        lines=[('GET' if payload is None else 'POST')+' '+path+' HTTP/1.0','Host: '+host+':8443','Connection: close','Content-Length: '+str(len(body))]
        for k,v in headers.items():
            if any(c in str(k)+str(v) for c in ('\r','\n')):raise ValueError('Invalid header')
            lines.append(str(k)+': '+str(v))
        await _write(stream,('\r\n'.join(lines)+'\r\n\r\n').encode('utf-8'),deadline)
        if body:await _write(stream,body,deadline)
        return await _response(stream,deadline)
    except Exception:
        reset_address();raise
    finally:
        try:
            if stream is not None:stream.close()
        finally:sock.close()
