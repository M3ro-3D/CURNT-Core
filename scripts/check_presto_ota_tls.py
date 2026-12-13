#!/usr/bin/env python3
"""Local TLS acceptance; MicroPython stream API is adapted only for CPython tests."""
from pathlib import Path
import sys
import ssl
import socket
import base64
import tempfile
import threading
import http.client
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'presto_badgeware'))
from curnt import tufty_tls as tls
import curnt_tls_client as client

with tempfile.TemporaryDirectory() as tmp:
    private=Path(tmp)/'master'
    foreign=Path(tmp)/'foreign'
    directory,ca=tls.material(private)
    assert tls.material(private)[1]==ca
    assert tls.material(foreign)[1]!=ca
    assert directory.stat().st_mode & 0o777==0o700
    assert all((directory/x).stat().st_mode & 0o777==0o600 for x in ('identity.json','server.key','server.pem'))
    counter=0
    accepted=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def send_json(self,d,status=200):
            raw=json.dumps(d).encode();self.send_response(status);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            if tls.allowed(self,'GET'):
                accepted.append(('GET',self.path,self.headers.get('Authorization')))
                if self.path=='/api/tufty/update/file':
                    body=b'CURNT' * 32768; self.send_response(200); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
                else: self.send_json({'ok':True})
        def do_POST(self):
            if tls.allowed(self,'POST'):
                body=self.rfile.read(int(self.headers['Content-Length']));accepted.append(('POST',self.path,self.headers.get('Authorization'),json.loads(body)))
                self.send_json({'ok':True})
    web=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server=tls.TuftyHTTPSServer(('127.0.0.1',0),Handler,tls.context(private))
    for s in (web,server):threading.Thread(target=s.serve_forever,daemon=True).start()
    class Secure(http.client.HTTPSConnection):
        def connect(self):
            http.client.HTTPConnection.connect(self)
            self.sock=self._context.wrap_socket(self.sock,server_hostname=tls.IDENTITY)
    trusted=ssl.create_default_context(cadata=base64.b64decode(ca))
    def call(method,path,expected,secure):
        global counter
        conn=Secure('127.0.0.1',server.server_port,context=trusted,timeout=5) if secure else http.client.HTTPConnection('127.0.0.1',web.server_port,timeout=5)
        try:
            conn.request(method,path,body='{}' if method=='POST' else None,headers={'Authorization':'Bearer test-only'})
            resp=conn.getresponse();resp.read();assert resp.status==expected,(method,path,resp.status,expected);counter+=1
        finally:conn.close()
    try:
        for method,routes in [('GET',tls.DEVICE_GET),('POST',tls.DEVICE_POST)]:
            for path in sorted(routes):
                before=len(accepted);call(method,path,426,False);assert len(accepted)==before
                call(method,path,200,True)
        for path in ('/','/health','/diagnostics/backup','/api/tufty/nfc/last','/api/tufty/timer/speakers','/api/tufty/timer/chime/test'):
            call('GET',path,404,True)
        for path in ('/','/api/tufty/nfc/last','/api/tufty/timer/speakers','/api/tufty/timer/chime/test'):
            call('GET',path,200,False)
        call('POST','/multi/badgeware/token',404,True)
        # Real TLS verification: no HTTP request is delivered for either failed handshake.
        for trust,name in [(tls.material(foreign)[1],tls.IDENTITY),(ca,'incorrect.invalid')]:
            before=len(accepted);ctx=ssl.create_default_context(cadata=base64.b64decode(trust))
            try:
                with socket.create_connection(('127.0.0.1',server.server_port),timeout=5) as raw:
                    with ctx.wrap_socket(raw,server_hostname=name):raise AssertionError('Untrusted peer accepted')
            except ssl.SSLCertVerificationError:pass
            assert len(accepted)==before;counter+=1
        # Actual Tufty HTTP serialization/parser over real TLS. Only adapt
        # MicroPython's stream methods and the test's ephemeral socket port.
        class Stream:
            def __init__(self,sock):self.sock=sock;self.reader=sock.makefile('rb')
            def write(self,b):return self.sock.write(b)
            def read(self,n):return self.reader.read(n)
            def readline(self):return self.reader.readline()
            def close(self):self.reader.close();self.sock.close()
        class Adapt:
            def __init__(self,ctx):self.ctx=ctx
            def wrap_socket(self,*a,**kw):return Stream(self.ctx.wrap_socket(*a,**kw))
        def context(ca_b64):return Adapt(ssl.create_default_context(cadata=base64.b64decode(ca_b64)))
        # Leave verified_context itself covered separately by CPython's ssl implementation.
        assert client.verified_context(ca).verify_mode==ssl.CERT_REQUIRED
        with patch.object(client,'endpoint',return_value=('127.0.0.1',server.server_port)),patch.object(client,'verified_context',side_effect=context):
            response=client.request('https://127.0.0.1:8443','/api/tufty/music/state',None,{'Authorization':'Bearer test-only'},ca)
            assert response.status_code==200 and response.json()=={'ok':True};response.close();counter+=1
            response=client.request('https://127.0.0.1:8443','/api/tufty/music/command',{'command':'test'}, {'Authorization':'Bearer test-only','Content-Type':'application/json'},ca)
            assert response.status_code==200 and accepted[-1][-1]=={'command':'test'};counter+=1
            import io
            sink=io.BytesIO(); r=client.request('https://127.0.0.1:8443','/api/tufty/update/file',None,{'Authorization':'Bearer test-only'},ca,sink=sink)
            assert r.status_code==200 and r.content==b'' and sink.getvalue()==b'CURNT'*32768; r.close(); counter+=1
            before=len(accepted)
            try:client.request('https://127.0.0.1:8443','/api/tufty/music/state',None,{'Authorization':'Bearer test-only'},tls.material(foreign)[1])
            except ssl.SSLCertVerificationError:pass
            else:raise AssertionError('Client accepted foreign CA')
            assert len(accepted)==before;counter+=1
        for base in ('http://127.0.0.1:8080','https://127.0.0.1:8080','https://evil@127.0.0.1:8443'):
            try:client.endpoint(base)
            except ValueError:pass
            else:raise AssertionError('Invalid endpoint allowed')
            counter+=1
        try:client.verified_context('')
        except ValueError:pass
        else:raise AssertionError('Missing CA accepted')
        counter+=1
        print('PASS: %d TLS/transport checks (real local TLS; CPython stream adapter, not Presto hardware)'%counter)
    finally:
        web.shutdown();server.shutdown();web.server_close();server.server_close()
