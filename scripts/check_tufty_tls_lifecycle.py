#!/usr/bin/env python3
"""Isolated real TLS tests for certificate rotation, live reload and backup."""
import base64, io, json, ssl, socket, sys, tempfile, threading, time, zipfile
from datetime import timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from unittest.mock import patch
from cryptography import x509
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from curnt import tufty_tls as tls, backup
from curnt.edition import is_core

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200);self.end_headers();self.wfile.write(b'ok')
    def log_message(self,*a): pass

def files(path):
    path.mkdir(exist_ok=True,parents=True)
    (path/'config.toml').write_text('test=true\n')
    (path/'web_auth.toml').write_text('test=true\n')
    (path/'node.json').write_text(json.dumps({'identity':{'device_id':'test'}}))
    (path/'cluster.json').write_text(json.dumps({'members':{'test':{}},'active_master_id':'test'}))
    (path/'tufty_music.json').write_text('{"token":"test-only"}')

def data(path):return json.loads((path/backup.TLS_IDENTITY).read_text())
def serial(path):return x509.load_pem_x509_certificate(data(path)['leaf'].encode()).serial_number

def connect(server,ca):
    ctx=ssl.create_default_context(cadata=base64.b64decode(ca))
    with socket.create_connection(('127.0.0.1',server.server_port),timeout=4) as raw:
        with ctx.wrap_socket(raw,server_hostname=tls.IDENTITY) as sock:
            serial=x509.load_der_x509_certificate(sock.getpeercert(binary_form=True)).serial_number
            sock.sendall(b'GET / HTTP/1.0\r\n\r\n'); assert b'200' in sock.recv(4096)
            return serial

def alter_zip(payload,transform):
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(payload)) as old,zipfile.ZipFile(out,'w') as new:
        for name in old.namelist():
            value=transform(name,old.read(name))
            if value is not None:new.writestr(name,value)
    return out.getvalue()

with tempfile.TemporaryDirectory() as tmp:
    a,b,c=(Path(tmp)/i for i in ('a','b','c'))
    for p in (a,b,c):files(p)
    now=tls._now()
    # Near-expiry leaf valid in real wall-clock time, generated in simulated past.
    with patch.object(tls,'_now',return_value=now-timedelta(days=350)):
        _,ca=tls.material(a); first=serial(a);ctx=tls.context(a)
    server=tls.TuftyHTTPSServer(('127.0.0.1',0),Handler,ctx,a)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        assert connect(server,ca)==first
        server._next_refresh=0
        for i in range(50):
            if serial(a)!=first and server._identity_stamp==server._stamp():break
            time.sleep(.1)
        renewed=serial(a);assert renewed!=first and connect(server,ca)==renewed
        assert tls.material(a)[1]==ca and serial(a)==renewed
        assert data(a)['ca_key']
        print('PASS: near-expiry leaf renewed live; original CA still trusted')
        saved=backup.create_backup(a,'test')
        with zipfile.ZipFile(io.BytesIO(saved)) as z:
            assert backup.TLS_IDENTITY in z.namelist()
            assert [n for n in z.namelist() if n.startswith('tufty_tls/')]==[backup.TLS_IDENTITY]
        _,foreign=tls.material(b); assert foreign!=ca
        backup.restore_backup(saved,b)
        assert tls.material(b)[1]==ca and data(b)==data(a)
        assert (b/backup.TLS_IDENTITY).stat().st_mode&0o777==0o600
        assert (b/'tufty_tls').stat().st_mode&0o777==0o700
        assert (b/'tufty_music.json').read_text()==(a/'tufty_music.json').read_text()
        print('PASS: backup restores matching CA, keys and token state')
        legacy=alter_zip(saved,lambda n,v:None if n==backup.TLS_IDENTITY else v)
        _,other=tls.material(c);backup.restore_backup(legacy,c);assert tls.material(c)[1]==other
        print('PASS: legacy backup preserves local CA')
        before=data(c)
        broken=alter_zip(saved,lambda n,v:json.dumps({**json.loads(v),'ca_key':before['ca_key']}).encode() if n==backup.TLS_IDENTITY else v)
        try:backup.restore_backup(broken,c)
        except backup.BackupError:pass
        else:raise AssertionError('Mismatched CA/key accepted')
        assert data(c)==before
        print('PASS: mismatched CA/key rejected before restore')
        # Restore a different master identity while HTTPS is running.
        backup.restore_backup(backup.create_backup(c,'test'),a)
        for i in range(50):
            if server._identity_stamp==server._stamp():break
            time.sleep(.1)
        assert connect(server,other)==serial(a)
        try:connect(server,ca)
        except ssl.SSLCertVerificationError:pass
        else:raise AssertionError('Old CA accepted after identity restore')
        print('PASS: live identity restore reloads listener; previous CA rejected')
    finally:server.shutdown();server.server_close()
    # Simulate the rc3 10-year leaf using the original code's material.
    with patch.object(tls,'_now',return_value=now+timedelta(days=4000)):
        try:tls.material(b)
        except ValueError:pass
        else:raise AssertionError('Expired CA silently replaced')
    assert data(b)['ca']==data(a)['ca'] or tls._pem(x509.load_der_x509_certificate(base64.b64decode(ca)))==data(b)['ca']
    print('PASS: expired CA fails closed, not silently replaced')
