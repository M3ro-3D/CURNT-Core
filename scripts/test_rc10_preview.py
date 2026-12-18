import tempfile,unittest,json,os
from pathlib import Path
from curnt.services import spotify_bookmarks as b,room_control as rc,pairing_qr as qr
from curnt.services import tufty_music_api as api
from unittest.mock import patch

class Provider:
    def __init__(self,path,auth):
        self.token_path=path;self.authorization_id=auth;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps({'authorization_id':auth}))
        self.live={'device':{'name':'Wohnzimmer','id':'device'},'item':{'uri':'spotify:track:Chapter1','name':'Kapitel 1','duration_ms':100000,'album':{'uri':'spotify:album:Book1','name':'Buch'}},'progress_ms':45321}
    def _api(self,path):
        assert path=='/me/player';return self.live

class Preview(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.p=Provider(self.root/'spotify_direct_tokens.json','test-a')
    def tearDown(self):self.temp.cleanup()
    def test_roundtrip(self):
        item=b.save(self.p,'Wohnzimmer','spotify:track:Chapter1',False)
        self.assertEqual(item['position_ms'],45321)
        self.assertEqual(b.find(self.p,'spotify:album:Book1'),item)
        self.assertEqual(b.playback_body('spotify:album:Book1',item),{'context_uri':'spotify:album:Book1','offset':{'uri':'spotify:track:Chapter1'},'position_ms':45321})
        self.assertEqual(b.path_for(self.p).stat().st_mode&0o777,0o600)
        b.remove(self.p,'spotify:album:Book1');self.assertEqual(b.list_items(self.p),[])
    def test_update(self):
        b.save(self.p,'Wohnzimmer','spotify:track:Chapter1',False);self.p.live['progress_ms']=999
        b.save(self.p,'Wohnzimmer','spotify:track:Chapter1',False)
        self.assertEqual(len(b.list_items(self.p)),1);self.assertEqual(b.list_items(self.p)[0]['position_ms'],999)
    def test_account(self):
        b.save(self.p,'Wohnzimmer','spotify:track:Chapter1',False)
        other=Provider(self.root/'spotify-accounts'/'second'/'spotify_direct_tokens.json','test-b')
        self.assertEqual(b.list_items(other),[])
        new=Provider(self.p.token_path,'test-c')
        self.assertEqual(b.list_items(new),[])
        with self.assertRaises(ValueError):b.list_items(self.p)
    def test_wrong_track_or_room(self):
        for room,track in [('Küche','spotify:track:Chapter1'),('Wohnzimmer','spotify:track:Chapter2')]:
            with self.assertRaises(ValueError):b.save(self.p,room,track,False)
        self.assertEqual(b.list_items(self.p),[])
    def test_group(self):
        self.p.live['device']['name']='Wohnzimmer, Küche'
        self.assertEqual(b.save(self.p,'Küche','spotify:track:Chapter1',True)['position_ms'],45321)
    def test_invalid_position(self):
        for x in [-1,100000,None,False]:
            self.p.live['progress_ms']=x
            with self.assertRaises(ValueError):b.save(self.p,'Wohnzimmer','spotify:track:Chapter1',False)
    def test_album_from_start(self):
        self.assertEqual(b.playback_body('spotify:album:Book1'),{'context_uri':'spotify:album:Book1'})
        with self.assertRaises(ValueError):b.playback_body('spotify:album:Book2',{'album_uri':'spotify:album:Book1','track_uri':'spotify:track:Chapter1','position_ms':1})
    def test_untagged_room(self):
        p=self.root/'tufty_music.json';rid=rc.configure_room_identity(p,'Schlafzimmer');doc=json.loads(p.read_text())
        self.assertEqual(doc['room_control_rooms'][rid]['docks'],[]);self.assertEqual(doc['room_control_rooms'][rid]['name'],'Schlafzimmer');self.assertNotIn('nfc_room_assignments',doc)
        rc.configure_room_identity(p,'Gästezimmer',rid);self.assertEqual(json.loads(p.read_text())['room_control_rooms'][rid]['name'],'Gästezimmer')
        with self.assertRaises(ValueError):rc.configure_room_identity(p,'Gästezimmer')
    def test_qr(self):
        text='SERVER_URL = "https://master.local:8443"\nAPI_TOKEN = "'+('A'*32)+'"\nTLS_CA_DER_B64 = "QUJD"\n'
        self.assertTrue(qr.compact_payload(text).startswith('CURNT2:'));self.assertEqual(qr.pairing_image(text).error_correction,qr.qrcode.constants.ERROR_CORRECT_M)
    def test_command_guard(self):
        with self.assertRaises(ValueError):api.command({'hardware':'android','provider':'spotify_direct'},{},{'action':'bookmark_save','source':'Wohnzimmer'})
        with self.assertRaises(ValueError):api.command({'hardware':'android','provider':'spotify_direct','presto_music_target':'Wohnzimmer'},{},{'action':'bookmark_save','source':'Küche','_android_client':True})
if __name__=='__main__':unittest.main(verbosity=2)
