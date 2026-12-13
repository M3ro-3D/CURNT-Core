#!/usr/bin/env python3
"""Exercise the new transport with real local TLS, using CPython tick adapters.
RP2350 mbedTLS and timing still require device verification.
"""
import asyncio, time, sys, tempfile, threading, ssl, json, base64
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'presto_badgeware')]
from curnt import tufty_tls as tls
import curnt_presto_transport as transport

class Handler(BaseHTTPRequestHandler):
    seen=[]
    def log_message(self,*a):pass
    def reply(self,data):
        Handler.seen.append((self.path,self.headers.get('Authorization'),data))
        body=json.dumps({'ok':True}).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):self.reply(None)
    def do_POST(self):self.reply(json.loads(self.rfile.read(int(self.headers['Content-Length']))))

async def test(port,ca,foreign):
    async def sleep_ms(n):await asyncio.sleep(n/1000)
    def context(ca_b64):return ssl.create_default_context(cadata=base64.b64decode(ca_b64))
    with patch.object(time,'ticks_ms',lambda:int(time.monotonic()*1000),create=True),patch.object(time,'ticks_add',lambda a,b:a+b,create=True),patch.object(time,'ticks_diff',lambda a,b:a-b,create=True),patch.object(asyncio,'sleep_ms',sleep_ms,create=True),patch.object(transport,'endpoint',return_value=('127.0.0.1',port)),patch.object(transport,'verified_context',side_effect=context):
        async def req(ca_b64,payload=None):return await transport.request('https://127.0.0.1:8443','/api/tufty/music/state',payload,{'Authorization':'Bearer test-only','Content-Type':'application/json'},ca_b64)
        heartbeat=[]
        async def run_with_heartbeat():
            task=asyncio.create_task(req(ca))
            while not task.done():heartbeat.append(1);await asyncio.sleep(.001)
            return await task
        resp=await run_with_heartbeat();assert resp.json()=={'ok':True};assert len(heartbeat)>1;resp.close()
        resp=await req(ca,{'action':'test'});assert resp.json()=={'ok':True};resp.close()
        assert Handler.seen[-1][2]=={'action':'test'}
        before=len(Handler.seen)
        for trust,name in ((foreign,tls.IDENTITY),(ca,'wrong.invalid')):
            with patch.object(transport,'IDENTITY',name):
                try:await req(trust)
                except ssl.SSLCertVerificationError:pass
                else:raise AssertionError('unverified peer accepted')
            assert len(Handler.seen)==before
        # No downgrade to plaintext, even on invalid URL.
        try:await transport.request('https://127.0.0.1:8443','/invalid',None,{},ca)
        except ValueError:pass
        else:raise AssertionError('path accepted')

with tempfile.TemporaryDirectory() as tmp:
    private=Path(tmp)/'master';_,ca=tls.material(private);_,foreign=tls.material(Path(tmp)/'foreign')
    server=tls.TuftyHTTPSServer(('127.0.0.1',0),Handler,tls.context(private));threading.Thread(target=server.serve_forever,daemon=True).start()
    try:asyncio.run(test(server.server_port,ca,foreign))
    finally:server.shutdown();server.server_close()
print('PASS: new cooperative transport: authenticated GET/POST, heartbeat, foreign CA rejection, hostname rejection, path restriction (CPython adapters)')
