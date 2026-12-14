#!/usr/bin/env python3
"""Core acceptance smoke on an isolated localhost server; no real provider calls."""
import os, sys, tempfile, threading, urllib.request as u, urllib.error, urllib.parse, http.cookiejar, re, json, io, zipfile
from pathlib import Path
from http.server import ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from curnt.edition import is_core
assert is_core(), 'Run from extracted Core package'
with tempfile.TemporaryDirectory(prefix='curnt-core-test-') as tmp:
    private=Path(tmp)/'private'; private.mkdir()
    os.environ.update(CURNT_PRIVATE_CONFIG=str(private/'config.toml'), CURNT_WEB_AUTH=str(private/'web_auth.toml'), CURNT_PUBLIC_CONFIG=str(ROOT/'config.public.toml'))
    from curnt.web_setup_server_impl import Handler
    from curnt import web_setup as w
    from curnt.services import badgeware
    from curnt.backup import restore_backup, BackupError
    from curnt.config import load_config
    from curnt.core_runtime import CoreRuntime
    from curnt.gen2.state import Generation2Store
    import ssl, base64, http.client
    from curnt.tufty_tls import TuftyHTTPSServer, context, material, IDENTITY, DEVICE_GET, DEVICE_POST
    tls=TuftyHTTPSServer(('127.0.0.1',0),Handler,context(private))
    threading.Thread(target=tls.serve_forever,daemon=True).start()
    _,ca=material(private)
    client_ctx=ssl.create_default_context(cadata=base64.b64decode(ca))
    class LocalTLS(http.client.HTTPSConnection):
        def connect(self):
            http.client.HTTPConnection.connect(self)
            self.sock=self._context.wrap_socket(self.sock,server_hostname=IDENTITY)
    s=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=s.serve_forever,daemon=True).start()
    base='http://127.0.0.1:'+str(s.server_port)
    opener=u.build_opener(u.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    count=0
    def check(path, data=None, expected=200, headers=None, force_http=False):
        global count
        route=urllib.parse.urlsplit(path).path
        if not force_http and route in (DEVICE_GET if data is None else DEVICE_POST):
            conn=LocalTLS('127.0.0.1',tls.server_port,context=client_ctx,timeout=10)
            try:
                conn.request('GET' if data is None else 'POST',path,body=data,headers=headers or {})
                resp=conn.getresponse();code,b=resp.status,resp.read()
                assert code==expected,(path,code,b[:100]); count+=1; return b
            finally:conn.close()
        try:
            req=u.Request(base+path,data=(data if isinstance(data,bytes) else urllib.parse.urlencode(data).encode()) if data is not None else None,headers=headers or {})
            with opener.open(req,timeout=10) as r: code,b=r.status,r.read()
        except urllib.error.HTTPError as e: code,b=e.code,e.read()
        assert code==expected,(path,code,b[:100]); count+=1; return b
    try:
        check('/')
        check('/setup',{'step':'5'},400)
        check('/setup',{'step':'1','language':os.environ.get('CURNT_TEST_LANGUAGE','de'),'device_name':'CoreTest','installation_profile':'spotify_only','multi_role':'master'})
        check('/setup',{'step':'3','username':'tester','password':'test-only-12345','password_repeat':'test-only-12345','timezone':w.system_timezone()})
        check('/setup',{'step':'5'})
        assert w.setup_complete()
        cfg=load_config(); assert not cfg.data['features']['home_assistant']
        store=Generation2Store(private); assert store.local_role()=='active'
        assert not store.node_hardware().capabilities()['display']
        runtime=CoreRuntime(cfg); runtime.publish_ha()
        overview=check('/?page=start')
        from curnt.core_release_notes import latest, DRAFT
        from curnt.version import VERSION
        assert b'id="core-release-notes"' in overview
        history=latest()
        assert re.findall(br'data-stable-release="([^"]+)"',overview)==[row[0].encode() for row in history]
        assert (b'data-release-preview="true"' in overview)==(not history and VERSION.startswith(DRAFT[0]+'rc'))
        assert ('Release notes' if os.environ.get('CURNT_TEST_LANGUAGE','de')=='en' else 'Versionshinweise').encode() in overview
        b=check('/?page=multi'); csrf=re.search(br'name="csrf_token" value="([^"]+)"',b).group(1).decode()
        from curnt.services import hue_ambient
        hue_ambient.atomic_write_json(private/hue_ambient.CONFIG,{'connection':{'id':'test','ip':'192.168.1.20','key':'secret'},'inventory':{'dining':{'name':'Esszimmer','type':'room','lights':{'1':'Hue color lamp 2','2':'Hue color lamp 3'}}},'rooms':{}})
        system=check('/?page=system'); assert b'id="hue-system"' in system and b'id="hue-room-ambient"' not in system
        music=check('/?page=music'); assert b'id="hue-room-ambient"' in music and b'id="hue-system"' not in music and b'<select name="hue_entity"' in music
        check('/music/hue/room',{'csrf_token':csrf,'return_page':'music','hue_room':'dining','hue_enabled':'1','hue_entity':'media_player.spotify_test','hue_source':'Esszimmer','hue_light':'1','hue_brightness':'35','hue_speed':'70','hue_only_on':'1','hue_restore':'1'})
        assert hue_ambient.load(private)['rooms']['dining']['source']=='Esszimmer'
        music=check('/?page=music'); assert b'id="hue-room-ambient"' in music and b'value="70"' in music
        (private/hue_ambient.CONFIG).unlink()
        p=private/'tufty_music.json'
        check('/multi/badgeware/add',{'csrf_token':csrf,'badgeware_name':'Example Tufty','return_page':'multi'})
        check('/multi/badgeware/add',{'csrf_token':csrf,'badgeware_name':'Tufty 2','return_page':'multi'})
        entries=badgeware.entries(badgeware.load(p)); assert len(entries)==2 and len({v['token'] for v in entries.values()})==2
        check('/multi/badgeware/add',{'csrf_token':'bad','badgeware_name':'Nope'})
        assert badgeware.entries(badgeware.load(p))==entries # CSRF refusal redirects to error flash
        # Both editions use identical per-device display settings and token API.
        from curnt.services import spotify_direct, tufty_music_api
        import time
        spotify_direct.save_authorization({'client_id':'test','access_token':'test','refresh_token':'test','expires_at':time.time()+3600},private/'spotify_direct_tokens.json')
        key=next(iter(entries))
        device_url='/?page=device&device=badgeware-'+key
        app_url='/?page=applications&device=badgeware-'+key
        device=check(device_url)
        assert b'name="display_brightness"' in device and b'name="display_mode"' not in device
        assert entries[key]['token'].encode() not in device
        assert b'name="deep_sleep_minutes"' in device
        power_header={'Authorization':'Bearer '+entries[key]['token']}
        check('/api/tufty/power/state',expected=401)
        check('/api/tufty/power/state',expected=426,force_http=True)
        assert json.loads(check('/api/tufty/power/state',headers=power_header))=={'deep_sleep_minutes':0,'idle':False}
        form={'csrf_token':csrf,'badgeware_id':key,'device_visual_settings':'1','display_brightness':'50','caselights_brightness':'12','deep_sleep_settings':'1','deep_sleep_enabled':'1','deep_sleep_minutes':'17'}
        check('/multi/badgeware/device',form)
        assert badgeware.deep_sleep_minutes(badgeware.load(p),key)==17
        active_power=json.loads(check('/api/tufty/power/state',headers=power_header))
        assert active_power['deep_sleep_minutes']==17 and active_power['idle'] is True and isinstance(active_power['timer_activity'],list)
        from unittest.mock import patch
        from curnt.services import tufty_power
        with patch.object(tufty_power,'print_idle',return_value=False) as printer:
            for app in ('music','room','timer'):
                assert json.loads(check('/api/tufty/power/state',headers={**power_header,'X-CURNT-App':app}))['idle'] is True
            assert printer.call_count == 0
            assert json.loads(check('/api/tufty/power/state',headers={**power_header,'X-CURNT-App':'print'}))['idle'] is False
            assert json.loads(check('/api/tufty/power/state',headers=power_header))['idle'] is False
            assert printer.call_count == 2
        other=next(k for k in entries if k!=key)
        assert json.loads(check('/api/tufty/power/state',headers={'Authorization':'Bearer '+entries[other]['token']}))=={'deep_sleep_minutes':0,'idle':False}
        check('/multi/badgeware/device',dict(form,deep_sleep_minutes='0'))
        assert badgeware.deep_sleep_minutes(badgeware.load(p),key)==17
        check('/multi/badgeware/device',dict(form,deep_sleep_enabled=''))
        assert badgeware.deep_sleep_minutes(badgeware.load(p),key)==0
        check('/multi/badgeware/device',{'csrf_token':csrf,'badgeware_id':key,'display_settings':'1','display_brightness':'72'})
        check('/multi/badgeware/device',{'csrf_token':csrf,'badgeware_id':key,'caselights_settings':'1','caselights_enabled':'1','caselights_brightness':'35'})
        assert badgeware.display_brightness(badgeware.load(p),key)==72
        check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key})
        check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'display_mode_settings':'1','display_mode':'text'})
        assert badgeware.display_mode(badgeware.load(p),key)=='text'
        app=check(app_url)
        assert b'value="text" selected' in app and b'name="display_brightness"' not in app
        assert b'<select name="print_provider"' not in app
        print_url='/?page=applications_print&device=badgeware-'+key
        room_url='/?page=applications_room&device=badgeware-'+key
        room_page=check(room_url)
        assert b'name="room_enabled"' in room_page and b'<select name="print_provider"' not in room_page and b'<select name="music_provider"' not in room_page
        check('/api/tufty/music/state',expected=401)
        reply=json.loads(check('/api/tufty/music/state',expected=409,headers={'Authorization':'Bearer '+entries[other]['token']}))
        assert reply['error']=='app_not_configured' and reply['language']==os.environ.get('CURNT_TEST_LANGUAGE','de')
        check('/api/tufty/room/rooms',expected=403)
        for route in ('/api/tufty/room/rooms','/api/tufty/print/printers','/api/tufty/timer/state'):
            reply=json.loads(check(route,expected=409,headers=power_header))
            assert reply['error']=='app_not_configured' and reply['language']==os.environ.get('CURNT_TEST_LANGUAGE','de')
        check('/api/tufty/room/rooms',expected=426,force_http=True)
        check('/api/tufty/room/command',b'{}',expected=426,force_http=True)
        credentials=json.loads(check('/multi/badgeware/token',{'csrf_token':csrf,'badgeware_id':key}))
        assert credentials['token']==entries[key]['token'] and credentials['tls_ca_der_b64']==ca
        check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'room_settings':'add','room_name':'Wohnzimmer'})
        rid=next(iter(badgeware.load(p)['room_control_rooms']))
        room_page=check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'room_settings':'access','room_enabled':'1','room_access':rid})
        assert b'name="room_enabled"' in room_page
        assert json.loads(check('/api/tufty/room/rooms',headers={'Authorization':'Bearer '+entries[key]['token']}))['rooms']==[{'id':rid,'name':'Wohnzimmer'}]
        assert json.loads(check('/api/tufty/room/state?room='+rid,headers={'Authorization':'Bearer '+entries[key]['token']}))['categories']==[]
        printer_page=check(print_url)
        assert b'<select name="print_provider"' in printer_page and b'<select name="music_provider"' not in printer_page
        printer_page=check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'print_settings':'access','print_provider':'prusalink_direct','print_enabled':'1'})
        assert b'<select name="print_provider"' in printer_page and b'<select name="music_provider"' not in printer_page
        assert badgeware.entries(badgeware.load(p))[key]['print_enabled'] is True
        assert badgeware.entries(badgeware.load(p))[key]['print_control'] is False
        check('/multi/badgeware/device',{'csrf_token':'bad','badgeware_id':key,'display_settings':'1','display_brightness':'20','display_mode':'cover'})
        assert badgeware.display_brightness(badgeware.load(p),key)==72 and badgeware.display_mode(badgeware.load(p),key)=='text'
        assert b'data-help-topic="spotify-developer"' in check('/?page=system')
        check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'media_settings':'1','media_artists':'1','media_podcasts':'1','sort_artists':'alphabetical','podcast_mode':'latest'})
        assert badgeware.media_categories(badgeware.load(p),key)==['playlists','podcasts','artists']
        assert badgeware.media_sort(badgeware.load(p),key)['artists']=='alphabetical'
        assert badgeware.podcast_mode(badgeware.load(p),key)=='latest'
        assert b'name="media_podcasts" value="1" checked' in check('/?page=applications&device=badgeware-'+key)
        check('/multi/badgeware/application',{'csrf_token':'bad','badgeware_id':key,'media_settings':'1'})
        assert badgeware.media_categories(badgeware.load(p),key)==['playlists','podcasts','artists']
        assert badgeware.media_sort(badgeware.load(p),key)['artists']=='alphabetical'
        assert badgeware.podcast_mode(badgeware.load(p),key)=='latest'
        token_header={'Authorization':'Bearer '+entries[key]['token']}
        from curnt.services import nfc_tags
        assert b'name="nfc_retention_minutes"' in check('/?page=system')
        check('/system/nfc-assignments',{'csrf_token':csrf,'nfc_retention_present':'1','nfc_retention_enabled':'1','nfc_retention_minutes':'17'})
        assert nfc_tags.retention_minutes(badgeware.load(p))==17
        badgeware.configure_visuals(p,key,72,True,35,nfc_reader_enabled=True)
        assert json.loads(check('/api/tufty/room/rooms',headers=token_header))['nfc_retention_minutes']==17
        check('/api/tufty/nfc/scan',b'{"uid":"AABBCCDD"}',expected=403)
        assert json.loads(check('/api/tufty/nfc/scan',b'{"uid":"AABBCCDD"}',headers=token_header))['uid']=='AABBCCDD'
        check('/system/nfc-assignments',{'csrf_token':'bad','nfc_retention_present':'1'})
        assert nfc_tags.retention_minutes(badgeware.load(p))==17
        check('/system/nfc-assignments',{'csrf_token':csrf,'nfc_retention_present':'1'})
        assert nfc_tags.retention_minutes(badgeware.load(p))==0
        check('/api/tufty/nfc/scan',b'{"uid":"AABBCCDD"}',headers=token_header,expected=403)
        check('/api/tufty/music/media?category=artists',expected=401)
        from unittest.mock import patch, Mock
        fake=Mock();fake.token_path=private/'spotify_direct_tokens.json'
        fake._api.return_value={'artists':{'items':[{'uri':'spotify:artist:abc','name':'Artist'}],'next':None}}
        with patch.object(tufty_music_api,'bridge',return_value=fake):
            assert json.loads(check('/api/tufty/music/media?category=artists',headers=token_header))['items'][0]['id']=='spotify:artist:abc'
            check('/api/tufty/music/media?category=albums',expected=503,headers=token_header)
            assert fake._api.call_count==1
        original=tufty_music_api.get_state
        try:
            tufty_music_api.get_state=lambda *_: {'title':'Test'}
            payload=json.loads(check('/api/tufty/music/state',headers={'Authorization':'Bearer '+entries[key]['token']}))
            assert payload['display_mode']=='text' and payload['display_brightness']==.72
            initial_language=os.environ.get('CURNT_TEST_LANGUAGE','de')
            assert payload['language']==initial_language
            other_language='en' if initial_language=='de' else 'de'
            w.patch_private_scalar('local','language',other_language)
            try:
                for route in ('/api/tufty/music/state','/api/tufty/room/rooms','/api/tufty/room/state?room='+rid):
                    assert json.loads(check(route,headers=token_header))['language']==other_language
            finally:
                w.patch_private_scalar('local','language',initial_language)

            assert payload['media_categories']==['playlists','podcasts','artists'] and payload['podcast_mode']=='latest'
        finally:
            tufty_music_api.get_state=original
        # HA provider selection travels through the same protected HTTP route.
        from curnt import web_post
        from curnt.services import tufty_ha_library
        from curnt.services.tufty_music_bridge import MusicBridge
        from types import SimpleNamespace
        ha_private={'home_assistant':{'url':'http://ha.test:8123','token':'not-a-real-ha-token'}}
        with patch.object(web_post,'read_private',return_value=ha_private):
            check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'music_provider_settings':'1','music_provider':'home_assistant','music_entity':'media_player.spotify_user'})
        assert badgeware.entries(badgeware.load(p))[key]['provider']=='home_assistant'
        assert badgeware.entries(badgeware.load(p))[key]['token']==entries[key]['token']
        assert b'name="music_entity"' in check(app_url)
        assert b'name="podcast_mode"' not in check(app_url)
        fake_ha=MusicBridge(SimpleNamespace(base_url='http://ha.test:8123',token='not-a-real-ha-token'),'media_player.spotify_user')
        with patch.object(tufty_music_api,'bridge',return_value=fake_ha), patch.object(tufty_ha_library,'browse',side_effect=[{'children':[{'can_expand':True,'media_content_id':'current_user_followed_artists','media_content_type':'spotify://current_user_followed_artists'}]},{'children':[{'can_play':True,'media_content_id':'spotify:artist:abc','media_content_type':'spotify://artist','title':'Artist'}]}]):
            payload=json.loads(check('/api/tufty/music/media?category=artists',headers=token_header))
            assert payload['items']==[{'id':'spotify:artist:abc','media_type':'artist','name':'Artist'}]
        with patch.object(tufty_music_api,'get_state',return_value={'title':'HA test'}):
            payload=json.loads(check('/api/tufty/music/state',headers=token_header));assert payload['podcast_mode']=='episodes' and 'artists' in payload['media_categories']
        with patch.object(web_post,'read_private',return_value=ha_private):
            check('/multi/badgeware/application',{'csrf_token':csrf,'badgeware_id':key,'music_provider_settings':'1','music_provider':'spotify_direct','music_entity':''})
        assert badgeware.entries(badgeware.load(p))[key]['provider']=='spotify_direct'
        assert badgeware.podcast_mode(badgeware.load(p),key)=='latest'
        entries=badgeware.entries(badgeware.load(p))
        for page in ('start','multi','system','developer'): check('/?page='+page)
        # Public Core must neither show a token form nor reuse an old Full offer.
        cache=private/'update_available.json'
        cache.write_text(json.dumps({'repository':'M3ro-3D/CURNT','version':'99.0.0','newer':True}))
        (private/'github_update_token').write_text('legacy-private-test-token')
        system=check('/?page=system')
        assert b'value="M3ro-3D/CURNT-Core"' in system
        assert b'name="github_update_token"' not in system and b'legacy-private-test-token' not in system
        assert b'action="/system/update-install"' not in system
        cache.write_text(json.dumps({'repository':'M3ro-3D/CURNT-Core','version':'0.7.3','newer':True}))
        assert b'action="/system/update-install"' not in check('/?page=system')
        cache.write_text(json.dumps({'repository':'M3ro-3D/CURNT-Core','version':VERSION,'newer':True}))
        assert b'action="/system/update-install"' not in check('/?page=system')
        major, minor, patch_version = map(int, VERSION.split('rc', 1)[0].split('hf', 1)[0].split('.'))
        next_version = f'{major}.{minor}.{patch_version+1}'
        cache.write_text(json.dumps({'repository':'M3ro-3D/CURNT-Core','version':next_version,'newer':True}))
        assert b'action="/system/update-install"' in check('/?page=system')
        cache.unlink()

        check('/diagnostics'); check('/api/developer/spotify'); backup=check('/diagnostics/backup')
        with zipfile.ZipFile(io.BytesIO(backup)) as z: assert 'tufty_music.json' in z.namelist() and json.loads(z.read('backup.json'))['edition']=='core'
        restored=Path(tmp)/'restore'; restore_backup(backup,restored); assert badgeware.entries(badgeware.load(restored/'tufty_music.json'))==entries
        # Core never accepts Full backups, even if all zip entries are valid.
        old=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(backup)) as original, zipfile.ZipFile(old,'w') as target:
            for n in original.namelist():
                raw=original.read(n); target.writestr(n,json.dumps({**json.loads(raw),'edition':'full'}) if n=='backup.json' else raw)
        try: restore_backup(old.getvalue(),Path(tmp)/'other')
        except BackupError: pass
        else: raise AssertionError('cross-edition restore accepted')
        # Demonstrate per-device revocation without talking to Spotify.
        key=next(iter(entries)); check('/multi/badgeware/remove',{'csrf_token':csrf,'badgeware_id':key,'return_page':'multi'}); assert key not in badgeware.entries(badgeware.load(p)) and len(badgeware.entries(badgeware.load(p)))==1
        check('/modules',expected=404); check('/api/tufty/music/state',expected=401)
        check('/logout',{'csrf_token':csrf},expected=401)
        check('/?page=multi',expected=401); check('/diagnostics/backup',expected=401)
        print(f'PASS: {count} HTTP checks, setup, isolation, token uniqueness/revocation and backup restore')
    finally:
        s.shutdown(); s.server_close(); tls.shutdown(); tls.server_close()
