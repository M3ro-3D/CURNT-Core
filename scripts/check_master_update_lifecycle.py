#!/usr/bin/env python3
"""Offline lifecycle tests: real web handlers, simulated installer and systemd."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from curnt import master_update_status as status
from curnt.version import VERSION
from curnt.web_auth import SessionStore
import apply_master_update as worker

class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.private = Path(self.temp.name)
        self.auth = self.private / "web_auth.toml"
        self.auth.write_text("test-only")
        self.sessions = SessionStore()
        self.cookie, self.session = self.sessions.create("test")
        self.rid = status.queue(self.private, cookie=self.cookie, session=self.session,
                                auth_path=self.auth, device="master")

    def state(self):
        return status.read(self.private)

    def test_request_is_scoped(self):
        self.assertTrue(status.owns(self.state(), self.rid, self.cookie))
        self.assertFalse(status.owns(self.state(), self.rid, "wrong-cookie"))
        self.assertFalse(status.owns(self.state(), "wrong-request", self.cookie))
        self.assertEqual(status.queue(self.private,cookie=self.cookie,session=self.session,
                                     auth_path=self.auth,device="master"), self.rid)
        with self.assertRaises(ValueError):
            status.queue(self.private,cookie="other",session=self.session,auth_path=self.auth,device="master")

    def test_install_reboot_only_after_success(self):
        def install(progress):
            progress("downloading", VERSION)
            self.assertEqual(self.state()["phase"], "downloading")
            progress("installing", VERSION)
            self.assertEqual(self.state()["phase"], "installing")
            return "installed"
        def reboot(args, **kw):
            self.assertEqual(self.state()["phase"], "rebooting")
            self.assertTrue((self.private/"update_result").read_text().startswith("ok\n"))
        with patch.object(worker,"install_latest",side_effect=install),patch.object(worker.subprocess,"run",side_effect=reboot) as call:
            worker.apply(self.private)
            call.assert_called_once_with(["/bin/systemctl","--no-block","reboot"],check=True)
        self.assertEqual(status.public_status(self.state(),VERSION)["phase"],"rebooting")
        with patch.object(status,"boot_id",return_value="new-boot"),patch.object(status,"main_active",return_value=False):
            self.assertEqual(status.public_status(self.state(),VERSION)["phase"],"starting")
            self.assertEqual(status.public_status(self.state(),"0.8.3")["phase"],"error")
        with patch.object(status,"boot_id",return_value="new-boot"),patch.object(status,"main_active",return_value=True):
            self.assertEqual(status.public_status(self.state(),VERSION)["phase"],"complete")
            fresh = SessionStore()
            sid = status.resume_session(self.private,request=self.rid,cookie=self.cookie,auth_path=self.auth,installed_version=VERSION,sessions=fresh)
            self.assertTrue(sid)
            self.assertNotEqual(sid,self.cookie)
            self.assertEqual(fresh.get(sid).username,"test")
            self.assertIsNone(status.resume_session(self.private,request=self.rid,cookie=self.cookie,auth_path=self.auth,installed_version=VERSION,sessions=fresh))

    def test_current_no_reboot(self):
        with patch.object(worker,"install_latest",return_value="current"),patch.object(worker.subprocess,"run") as call:
            worker.apply(self.private)
            call.assert_not_called()
        self.assertEqual(self.state()["phase"],"current")

    def test_download_failure_no_reboot(self):
        with patch.object(worker,"install_latest",side_effect=RuntimeError("download error")),patch.object(worker.subprocess,"run") as call:
            with self.assertRaises(RuntimeError):worker.apply(self.private)
            call.assert_not_called()
        self.assertEqual(self.state()["phase"],"error")
        self.assertTrue((self.private/"update_result").read_text().startswith("error\n"))

    def test_install_failure_recovers_config_only(self):
        def fail(progress):
            progress("installing",VERSION)
            raise RuntimeError("installation error")
        with patch.object(worker,"install_latest",side_effect=fail),patch.object(worker.subprocess,"run") as call:
            with self.assertRaises(RuntimeError):worker.apply(self.private)
            call.assert_called_once_with(["/bin/systemctl","--no-block","start","curnt-config.service","curnt-update.path"],check=True)
        self.assertEqual(self.state()["phase"],"error")

    def test_no_session_resume_after_logout_or_auth_change(self):
        state=self.state(); status.worker_phase(self.private,state,"rebooting",VERSION)
        with patch.object(status,"boot_id",return_value="new"),patch.object(status,"main_active",return_value=True):
            self.auth.write_text("changed")
            self.assertIsNone(status.resume_session(self.private,request=self.rid,cookie=self.cookie,auth_path=self.auth,installed_version=VERSION,sessions=SessionStore()))
            self.auth.write_text("test-only")
            status.revoke_resume(self.private,self.cookie)
            self.assertIsNone(status.resume_session(self.private,request=self.rid,cookie=self.cookie,auth_path=self.auth,installed_version=VERSION,sessions=SessionStore()))

    def test_manual_legacy_boundary(self):
        installer=(ROOT/"scripts/install.sh").read_text()
        self.assertIn('CURNT_MANAGED_UPDATE:-0',installer)
        self.assertIn('/proc/self/cgroup',installer)
        self.assertIn('--on-active=10s /bin/systemctl --no-block reboot',installer)

    def test_interrupted_boot(self):
        with patch.object(status,"boot_id",return_value="new"):
            self.assertEqual(status.public_status(self.state(),VERSION)["phase"],"error")


class HTTP(unittest.TestCase):
    def test_real_post_and_status_return(self):
        # Set the web config path before first import; no real /opt/curnt access.
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            config=p/"config.toml"; config.write_text('[local]\nlanguage="de"\n')
            with patch.dict(os.environ,{"CURNT_PRIVATE_CONFIG":str(config),"CURNT_WEB_AUTH":str(p/"web_auth.toml")}):
                from curnt import web_setup as ws
                from curnt.web_setup_server_impl import Handler
                from curnt.web_auth import write_auth
                from curnt.gen2.state import Generation2Store
                # Running standalone in an isolated test directory.
                Generation2Store(p).ensure_node(name="Test",room="Test")
                write_auth(ws.AUTH_PATH,"test","test-password-123")
                ws.SETUP_COMPLETE_PATH.touch()
                sid,session=ws.SESSIONS.create("test")
                class Quiet(Handler):
                    def log_message(self,*a):pass
                class NoRedirect(HTTPRedirectHandler):
                    def redirect_request(self,*a,**kw):return None
                srv=ThreadingHTTPServer(("127.0.0.1",0),Quiet)
                t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
                opener=build_opener(NoRedirect())
                def req(path,data=None,cookie=sid):
                    headers={"Cookie":"curnt_session="+cookie} if cookie else {}
                    if data is not None:headers["Content-Type"]="application/x-www-form-urlencoded"
                    try:r=opener.open(Request("http://127.0.0.1:"+str(srv.server_port)+path,
                                               data=urlencode(data).encode() if data is not None else None,headers=headers),timeout=10)
                    except HTTPError as err:r=err
                    with r:return r.code,r.headers,r.read()
                try:
                    code,_,body=req("/system/update-install",{"csrf_token":session.csrf_token})
                    self.assertEqual(code,200,body[:500])
                    self.assertIn(b"Update wird installiert",body)
                    rid=status.read(p)["request"]
                    url="/api/master-update-status?request="+rid
                    self.assertEqual(req(url,cookie="")[0],404)
                    self.assertEqual(json.loads(req(url)[2])["phase"],"queued")
                    state=status.read(p);status.worker_phase(p,state,"rebooting",VERSION)
                    ws.SESSIONS.delete(sid) # model the in-memory session being lost at reboot
                    with patch.object(status,"boot_id",return_value="after-reboot"),patch.object(status,"main_active",return_value=True):
                        self.assertEqual(json.loads(req(url)[2])["phase"],"complete")
                        code,headers,_=req("/system/update-return?request="+rid)
                        self.assertEqual(code,303)
                        self.assertEqual(headers["Location"],"/?page=system#update")
                        self.assertIn("curnt_session=",headers["Set-Cookie"])
                        self.assertNotIn(sid,headers["Set-Cookie"])
                        self.assertFalse(req("/system/update-return?request="+rid)[1].get("Set-Cookie"))
                finally:
                    srv.shutdown();srv.server_close();t.join()

if __name__=="__main__":unittest.main()
