from __future__ import annotations

from curnt import web_setup as _ws
from curnt.web_context import store_for
from curnt.web_post_public import handle_public_post
from curnt.web_post_cluster import handle_cluster_post
from curnt.web_post_display import handle_display_post
from curnt.web_post_system import handle_system_post

AUTH_PATH = _ws.AUTH_PATH
CONFIG_PATH = _ws.CONFIG_PATH
_first = _ws._first
read_private = _ws.read_private
render_login = _ws.render_login
render_page = _ws.render_page
read_private = _ws.read_private
setup_complete = _ws.setup_complete
urllib = _ws.urllib

# Shared route family: dispatch, Core admission and Master-only policy.
SPOTIFY_CONNECT_PATHS = {'/system/spotify/connect-enable', '/system/spotify/connect-disable'}

HUE_PATHS = {'/system/hue/pair','/system/hue/refresh','/system/hue/disconnect','/system/hue/room','/music/hue/room','/modules/hue'}

PUBLIC_PATHS = {"/setup-restore", "/setup", "/setup-account", "/login"}
CLUSTER_PATHS = {
    "/satellite/system-save", "/multi/pairing-window", "/multi/configure-standby",
    "/multi/handover", "/multi/takeover", "/multi/pair", "/multi/remove", "/multi/maintenance", "/device/maintenance",
    "/multi/remove-offline-standby", "/multi/retry", "/multi/esp-firmware-upload",
    "/multi/preflight-standby-replacement", "/multi/replace-standby",
}
DISPLAY_PATHS = {
    "/preview/render", "/quick-mode", "/quick-language", "/modules/import-text",
    "/modules/import-zip", "/modules/delete", "/modules/toggle", "/modules/configure", "/modules/preview", "/modules/assets-reload",
}
SYSTEM_PATHS = {
    "/system/rooms", "/system/nfc-tag", "/system/nfc-assignments", "/system/spotify/start", "/system/spotify/complete", "/system/spotify/test", "/system/spotify/devices", "/system/spotify/disconnect", "/system/spotify/extra-playlist", "/logout", "/reload", "/diagnostics/restore", "/diagnostics/reload", "/diagnostics/events-clear",
    "/test", "/save", "/apply", "/system/reboot", "/system/update-token", "/system/update-check", "/system/update-install", "/lighting/control",
    "/bluetooth/scan", "/meshcore/channels", "/meshcore/send", "/meshcore/options", "/meshcore/send-options", "/meshcore/channel/add", "/meshcore/channel/remove", "/meshcore/chat/delete", "/meshcore/contacts/refresh", "/bluetooth/enable", "/bluetooth/connect", "/bluetooth/reconnect", "/bluetooth/disconnect", "/bluetooth/remove",
}
JSON_POST_PATHS = {
    "/modules/hue",
    "/multi/badgeware/token", "/multi/badgeware/ha-areas",
    "/preview/render", "/quick-language", "/modules/toggle", "/multi/pair", "/multi/retry", "/lighting/control",
    "/bluetooth/scan", "/meshcore/channels", "/meshcore/send", "/bluetooth/enable", "/bluetooth/connect", "/bluetooth/reconnect", "/bluetooth/disconnect", "/bluetooth/remove",
}

SATELLITE_MASTER_ONLY_PATHS = {
    "/system/rooms", "/system/nfc-tag", "/system/nfc-assignments", "/system/spotify/start", "/system/spotify/complete", "/system/spotify/test", "/system/spotify/devices", "/system/spotify/disconnect", "/system/spotify/extra-playlist",
    "/multi/pair", "/multi/remove", "/multi/handover", "/multi/remove-offline-standby",
    "/multi/preflight-standby-replacement", "/multi/replace-standby",
    "/preview/render", "/quick-mode", "/quick-language",
    "/modules/import-text", "/modules/import-zip", "/modules/delete",
    "/modules/configure", "/modules/preview", "/modules/assets-reload", "/reload", "/system/update-token", "/system/update-check", "/system/update-install",
}


class WebPostMixin:
    def do_POST(self) -> None:
        if self.path == '/api/tufty/nfc/scan':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                return self.send_json({'error':'master_only'},403)
            from curnt.services import badgeware,nfc_tags
            import json
            path=CONFIG_PATH.parent/'tufty_music.json'
            try:
                doc=badgeware.load(path)
                auth=self.headers.get('Authorization')
                if self.headers.get('X-CURNT-Android')=='1':
                    from curnt.services.android_nfc import scan
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=1024: raise ValueError('Invalid body')
                    data=json.loads(self.rfile.read(size))
                    if not isinstance(data,dict): raise ValueError('Invalid body')
                    return self.send_json(scan(path,auth,data.get('uid')))
                key=nfc_tags.key_from_auth(doc,auth)
                if key is None or not badgeware.nfc_settings(doc,key)['nfc_retention_minutes']:
                    return self.send_json({'error':'unauthorized'},403)
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=1024: raise ValueError('Invalid body')
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict): raise ValueError('Invalid body')
                _,uid=nfc_tags.observe(path,auth,data.get('uid'))
                return self.send_json({'ok':True,'uid':uid})
            except (ValueError,TypeError,KeyError):
                return self.send_json({'error':'invalid_scan'},400)
            except PermissionError:
                return self.send_json({'error':'unauthorized'},403)
        if self.path == '/api/tufty/room/reminders':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.room_reminders import handle
            return handle(self,CONFIG_PATH.parent/'tufty_music.json','POST')
        if self.path == '/api/tufty/av/command':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.av import handle
            return handle(self,CONFIG_PATH.parent/'tufty_music.json','POST',read_private())
        if self.path == '/api/tufty/timer/command':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error': 'master_only'}, 403); return
            from curnt.services.tufty_timer import handle
            handle(self, CONFIG_PATH.parent / 'tufty_music.json', 'POST'); return
        if self.path in {"/api/tufty/room/command", "/api/tufty/room/dock"}:
            if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:
                self.send_json({"error":"master_only"},403); return
            from curnt.services.room_control import handle
            handle(self, CONFIG_PATH.parent / "tufty_music.json", "POST", read_private()); return
        if self.path in {"/api/tufty/print/prepare","/api/tufty/print/confirm"}:
            if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:
                self.send_json({"error":"master_only"},403); return
            from curnt.services.tufty_print_api import handle
            handle(self, CONFIG_PATH.parent / "tufty_music.json", "POST", private=read_private()); return
        if self.path == '/api/tufty/music/command':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error': 'master_only'}, 403)
                return
            from curnt.services.tufty_music_api import handle_post
            handle_post(self, read_private())
            return
        try:
            request_url = urllib.parse.urlparse(self.path)
            self._curnt_request_query = urllib.parse.parse_qs(request_url.query)
            self.path = request_url.path
            if self.path in ("/multi/esp-firmware-upload", "/multi/badgeware/timer-audio-upload", "/multi/badgeware/update-upload", "/system/theme-extension-upload"):
                form, self._curnt_upload_files = self.multipart_form()
            else:
                form = self.form()
            # Every full-page form carries its originating UX context. Keep it
            # on the request so all handlers that call current_page() return to
            # the place where the action was started instead of guessing from
            # a POST endpoint or falling back to Start.
            self._curnt_return_page = _first(form, "return_page", "")
            self._curnt_room_id = _first(form, "room_chime_id", "") or _first(form, "room_id", "")
            self._curnt_room_part = "chime" if self.path == "/system/presto-timer-rooms" else "music" if _first(form,"room_targets_present","")=="1" or _first(form,"room_speaker_present","")=="1" else "controls"
            self._curnt_edit_module = _first(form, "editing_module_id", "") if self.path == "/save" else ""
            self._curnt_return_device = ((self._curnt_request_query.get("device") or [""])[0] if self.path == "/save" else "") or _first(form, "current_device_id", "")

            if self.path in PUBLIC_PATHS:
                handle_public_post(self, form)
                return

            session = self.session()
            if not session:
                self.send_html(render_login("Bitte erneut anmelden."), 401)
                return
            self.require_csrf(form, session)
            from curnt.edition import is_core
            if is_core():
                allowed = {'/system/theme-extension-upload','/system/theme-extension-remove','/system/velvet-led','/system/device-inventory','/av/setup','/system/header-weather','/system/dlna-audio','/system/presto-timer-rooms','/system/raumfeld-multiroom','/system/raumfeld-radio','/system/radio-browser','/system/ard-sounds','/system/music-assistant','/system/alexa','/system/prusalink','/multi/badgeware/update','/multi/badgeware/update-upload','/multi/badgeware/add','/multi/badgeware/remove','/multi/badgeware/token','/multi/badgeware/app-package','/multi/badgeware/ha-areas','/multi/badgeware/application','/multi/badgeware/device','/multi/badgeware/apps','/multi/badgeware/media-defaults','/multi/badgeware/timer-audio-upload','/api/developer/spotify/playlists','/device-nav/configure','/device-nav/select','/system/rooms','/system/nfc-tag','/system/nfc-assignments','/system/spotify/start','/system/spotify/complete','/system/spotify/test','/system/spotify/devices','/system/spotify/disconnect','/system/spotify/extra-playlist','/system/spotify/series-settings','/logout','/reload','/diagnostics/restore','/diagnostics/reload','/diagnostics/events-clear','/save','/apply','/system/reboot','/system/update-token','/system/update-check','/system/update-install'}
                if self.path not in allowed | HUE_PATHS | SPOTIFY_CONNECT_PATHS:
                    self.send_error(404)
                    return
                if self.path == '/save':
                    from curnt.web_save import parse_scopes
                    if not set(parse_scopes(_first(form, 'save_scope', ''))).issubset({'system','device'}):
                        self.send_error(403)
                        return

            if self.path == '/system/velvet-led':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:return self.send_error(403)
                from curnt.services.theme_extensions import set_velvet_led
                set_velvet_led(CONFIG_PATH.parent,_first(form,'velvet_led',''))
                return self.action_redirect("VELVET LED-Farbe gespeichert.",page="system")

            if self.path in ('/system/theme-extension-upload','/system/theme-extension-remove'):
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:return self.send_error(403)
                from curnt.services import theme_extensions
                if self.path.endswith('-upload'):
                    filename,contents=(getattr(self,'_curnt_upload_files',{}).get('theme_file') or ('',b''))
                    theme_extensions.install(CONFIG_PATH.parent,filename,contents)
                    return self.action_redirect("Design-Erweiterung installiert.",page="system")
                theme_extensions.remove(CONFIG_PATH.parent)
                return self.action_redirect("Design-Erweiterung entfernt.",page="system")

            if self.path == '/av/setup':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_error(403)
                from curnt.web_av import post
                return post(self,CONFIG_PATH.parent/'tufty_music.json',read_private(),session.csrf_token,form)
            if self.path == '/system/agenda':
                return self.send_error(404)
            if self.path == '/system/header-weather':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:return self.send_json({'error':'master_only'},403)
                from curnt.services import weather_header
                from curnt.web_setup_cache import load_ha_entity_cache
                states,_=load_ha_entity_cache()
                weather_header.configure(CONFIG_PATH.parent/'tufty_music.json',{k:_first(form,'weather_'+k,'') for k in weather_header.FIELDS},_first(form,'weather_fallback','')=='1',states,private=read_private(),inherit=not is_core() and _first(form,'weather_inherit','')=='1')
                self.action_redirect('Wetter gespeichert.',page='system')
                return
            if self.path == '/system/dlna-audio':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    return self.send_json({'error':'master_only'},403)
                from curnt.services import dlna_audio,tufty_audio_outputs
                op=_first(form,'operation','');p=CONFIG_PATH.parent
                try:
                    if op=='dlna':dlna_audio.refresh(p)
                    elif op=='dlna_clear':(p/dlna_audio.FILE).unlink(missing_ok=True)
                    else:raise ValueError('Invalid DLNA operation')
                    return self.send_json({'speakers':tufty_audio_outputs.cached_outputs(p)+dlna_audio.cached(p)})
                except (OSError,ValueError,RuntimeError) as exc:
                    return self.send_json({'error':str(exc)},503)

            if self.path == '/system/presto-timer-rooms':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import badgeware
                rid=_first(form,'room_chime_id','')
                mapping={k[5:]:_first(form,k,'') for k in form if k.startswith('gong_')}
                if rid and set(mapping)!={rid}:raise ValueError('Ungültiges Gongziel')
                badgeware.configure_presto_timer_targets(CONFIG_PATH.parent/'tufty_music.json',mapping,partial=bool(rid))
                self.action_redirect('Gongziele gespeichert.',page='rooms',kind='success');return

            if self.path == '/system/alexa':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import alexa,badgeware
                op=_first(form,'operation','');p=CONFIG_PATH.parent
                self._curnt_integration_panel='alexa-integration'
                try:
                    if op in ('start','finish') and not alexa.secure_setup(self):raise ValueError('Amazon-Anmeldung nur über den lokalen SSH-Tunnel möglich.')
                    if op=='start':
                        url=alexa.start(p,self.session_id(),_first(form,'domain',''),_first(form,'email',''))
                        return self.send_html(alexa.enrollment_html(url,session.csrf_token))
                    if op=='finish':
                        alexa.finish(p,self.session_id(),_first(form,'redirect',''));msg='Alexa-Anmeldung und Geräteabruf erfolgreich.'
                    elif op=='disconnect':
                        msg='Alexa getrennt.' if alexa.disconnect(p) else 'Alexa lokal getrennt. Amazon-Geräteregistrierung bei Bedarf im Amazon-Konto entfernen.'
                    elif op in ('enable','disable'):
                        alexa.set_enabled(p,op=='enable');msg='Alexa aktiviert.' if op=='enable' else 'Alexa deaktiviert.'
                        if op=='enable':alexa.schedule(p,'discover')
                    elif op=='discover':
                        alexa.request(p,'discover');msg='Alexa-Geräte aktualisiert.'
                    else:
                        target=_first(form,'target','')
                        doc=badgeware.load(p/'tufty_music.json')
                        assigned=[g for g in (doc.get('logical_speakers') or {}).values() if g.get('routes',{}).get('alexa')==target]
                        if not target or len(assigned)!=1:raise ValueError('Eindeutigen Lautsprecher zuerst zuordnen.')
                        if op=='state':alexa.request(p,'state',target);msg='Alexa-Status aktualisiert.'
                        else:
                            volume=int(_first(form,'volume','-1')) if op=='volume' else None
                            alexa.request(p,'command',target,op,_first(form,'phrase',''),volume);msg='Alexa-Auftrag übermittelt – Wiedergabe noch nicht bestätigt.'
                    self.action_redirect(msg,page='integrations',kind='success');return
                except (ValueError,OSError,RuntimeError,KeyError):
                    self.action_redirect('Alexa: Aktion fehlgeschlagen. Verbindung, Zuordnung und gegebenenfalls sicheren Anmeldeweg prüfen.',page='integrations',kind='error');return

            if self.path == '/system/music-assistant':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import music_assistant as ma
                from urllib.error import HTTPError, URLError
                try:
                    if _first(form,'operation','')=='pause':
                        ma.configure(CONFIG_PATH.parent,False,'','')
                    else:
                        ma.configure(CONFIG_PATH.parent,_first(form,'enabled','')=='1',_first(form,'url',''),_first(form,'token',''))
                except ValueError as exc:
                    reason = str(exc)
                    message = {
                        'Music Assistant: server address required': 'Music Assistant: Server-Adresse fehlt.',
                        'Music Assistant: access token required': 'Music Assistant: Zugangstoken fehlt. Bei geänderter Adresse einen neuen Token eingeben.',
                        'Music Assistant: invalid token': 'Music Assistant: Ungültiger Zugangstoken.',
                    }.get(reason, 'Music Assistant: Ungültige Server-Adresse oder Konfiguration.')
                    self.action_redirect(message,page='integrations',kind='error');return
                except HTTPError as exc:
                    message = ('Music Assistant: Zugangstoken abgelehnt (401/403).' if exc.code in (401,403) else
                               'Music Assistant: API nicht gefunden. Eigene Music-Assistant-Adresse prüfen.' if exc.code==404 else
                               'Music Assistant: Server hat die Anfrage abgelehnt.')
                    self.action_redirect(message,page='integrations',kind='error');return
                except (URLError,TimeoutError,ConnectionError):
                    self.action_redirect('Music Assistant: Server nicht erreichbar oder TLS-Verbindung fehlgeschlagen.',page='integrations',kind='error');return
                except RuntimeError:
                    self.action_redirect('Music Assistant: Ungültige API-Antwort. Music-Assistant-Adresse und Server prüfen.',page='integrations',kind='error');return
                self.action_redirect('Music Assistant: Einstellungen gespeichert.',page='integrations',kind='success');return

            if self.path == '/system/ard-sounds':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import ard_sounds
                ard_sounds.options(CONFIG_PATH.parent,_first(form,'enabled','')=='1')
                self.action_redirect('ARD Sounds: Einstellungen gespeichert.',page='integrations',kind='success');return

            if self.path == '/system/radio-browser':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import radio_browser as rb
                op=_first(form,'operation','');p=CONFIG_PATH.parent
                self._curnt_integration_panel='audio' if op=='map' else ''
                if op=='options':rb.options(p,_first(form,'enabled','')=='1')
                elif op=='map':rb.map_room(p,_first(form,'room',''),_first(form,'entity',''))
                elif op=='search':rb.search(p,_first(form,'query',''))
                elif op=='add':rb.add(p,_first(form,'station',''))
                elif op=='remove':rb.remove(p,_first(form,'station',''))
                elif op=='logo':rb.set_logo(p,_first(form,'station',''),_first(form,'logo',''))
                else:raise ValueError('Invalid Radio Browser operation')
                self.action_redirect('Radio Browser: Suche abgeschlossen.' if op=='search' else 'Radio Browser: Einstellungen gespeichert.',page='speakers' if op=='map' else 'integrations',kind='info' if op=='search' else 'success');return

            if self.path == '/system/raumfeld-radio':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import raumfeld_radio
                part=_first(form,'part','')
                self._curnt_integration_panel='artwork' if part=='artwork' else ''
                raumfeld_radio.save_options(CONFIG_PATH.parent,None if part=='artwork' else _first(form,'enabled','')=='1',None if part=='radio' else _first(form,'album_art','')=='1')
                self.action_redirect('Raumfeld Radio gespeichert.',page='integrations',kind='success');return

            if self.path == '/system/raumfeld-multiroom':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services import raumfeld_multiroom as multiroom
                multiroom.migrate(CONFIG_PATH.parent)
                self.action_redirect('Raumfeld-Gruppierung wird automatisch erkannt.',page='speakers',kind='success');return

            if self.path in HUE_PATHS:
                if self.path=='/modules/hue' and is_core():
                    self.send_error(404); return
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403); return
                from curnt.web_hue import handle
                handle(self,CONFIG_PATH.parent,form); return

            if self.path == '/multi/badgeware/timer-audio-upload':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_json({'error':'master_only'},403);return
                from curnt.services import badgeware
                from curnt.services.tufty_timer_sounds import upload
                key=_first(form,'badgeware_id','')
                if key not in badgeware.entries(badgeware.load(CONFIG_PATH.parent / 'tufty_music.json')):
                    self.send_error(404);return
                filename,contents=(getattr(self,'_curnt_upload_files',{}).get('timer_audio_upload') or ('',b''))
                upload(CONFIG_PATH.parent,filename,contents)
                self.action_redirect('Timer-Klangdatei hinzugefügt.',page='applications_timer',device='badgeware-'+key)
                return
            if self.path == "/multi/badgeware/ha-areas":
                if store_for(CONFIG_PATH).local_role() not in {"active", "standalone"}:
                    self.send_json({"error": "master_only"}, 403); return
                from curnt.features import home_assistant_enabled
                private = read_private()
                if not home_assistant_enabled(private):
                    self.send_json({"error": "home_assistant_disabled"}, 503); return
                try:
                    from curnt.integrations.home_assistant.registry import fetch_area_registry
                    from curnt.web_setup_cache import save_ha_area_cache
                    url, token = _ws.credentials(private)
                    areas = fetch_area_registry(url, token, timeout=6.0)
                    save_ha_area_cache(areas)
                    self.send_json({"areas": areas})
                except Exception:
                    # Do not expose auth tokens, HA URLs, or exceptions to clients.
                    self.send_json({"error": "ha_areas_unavailable"}, 503)
                return
            if self.path == "/system/device-inventory":
                if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:return self.send_error(403)
                from curnt.services import device_registry as registry, silk_discovery, av
                page=_first(form,"return_page","multi")
                if page not in {"multi","speakers","printers","ir-bridges","start"}:page="multi"
                self._curnt_return_page=page
                path=CONFIG_PATH.parent/"tufty_music.json"
                op=_first(form,"operation","")
                if op in ("health_power_add","health_power_remove"):
                    from curnt.services import home_health
                    home_health.set_power_policy(path.parent,read_private(),form.get("power_device",[]),op=="health_power_add")
                    page="start"
                    message="Erreichbarkeitsregel gespeichert. Diagnose wird bei der nächsten Prüfung aktualisiert."
                elif op=="scan":
                    silk_discovery.ensure(path.parent,force=True)
                    message="Netzwerksuche gestartet. Ergebnisse nach Abschluss aktualisieren."
                elif op=="ir_scan":
                    try:client=av.HA(read_private())
                    except ValueError:raise ValueError("Home Assistant zuerst verbinden.")
                    result=registry.scan_bridges(path.parent,client)
                    message="IR-Dienste aktualisiert." if result.get("ok") else "Home Assistant / IR-Dienste nicht erreichbar."
                elif op=="ir_replace":
                    count=registry.replace_bridge(path,_first(form,"old",""),_first(form,"new",""),av.HA(read_private()),_first(form,"revision",""))
                    message=str(count)+" IR-Befehle umgestellt."
                elif op=="printer_check":
                    from curnt.services.prusa_runtime import printers
                    from curnt.services.prusalink import PrusaLink
                    cfg=printers(path.parent).get(_first(form,"printer_id",""))
                    if not cfg:raise ValueError("Drucker nicht vorhanden.")
                    try:
                        PrusaLink(cfg).state()
                        message="Drucker "+cfg["name"]+": Statusabfrage erfolgreich."
                    except (OSError,ValueError,RuntimeError,KeyError):
                        message="Drucker "+cfg["name"]+": Statusabfrage fehlgeschlagen. URL und Zugangsdaten prüfen."
                elif op=="remote_replace":
                    key=_first(form,"badgeware_id","")
                    registry.replace_remote(path,key,_first(form,"revision",""))
                    self.action_redirect("Fernbedienung ersetzen: neue Konfiguration aufspielen / erneut koppeln.",page="device",device="badgeware-"+key);return
                elif op=="cleanup":
                    count=registry.cleanup(path,_first(form,"revision",""))
                    message=str(count)+" verwaiste Zuordnungen entfernt."
                else:raise ValueError("Unbekannte Geräteaktion.")
                self.action_redirect(message,page=page);return
            if self.path == "/system/prusalink":
                if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:
                    self.send_json({"error":"master_only"},403); return
                from curnt.services.tufty_print_api import configure
                configure(CONFIG_PATH.parent / "tufty_music.json", None, form)
                self.action_redirect("PrusaLink gespeichert.", page="printers"); return
            if self.path == '/multi/badgeware/update-upload':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
                from curnt.services import badgeware_update
                key=_first(form,'badgeware_id','')
                self._curnt_return_device='badgeware-'+key
                self._curnt_return_page='device'
                _,contents=(getattr(self,'_curnt_upload_files',{}).get('presto_package') or ('',b''))
                version=badgeware_update.upload(CONFIG_PATH.parent/'tufty_music.json',key,contents)
                self.action_redirect('Geräte-Paket bereit: '+version,page='device',device='badgeware-'+key); return
            if self.path == '/multi/badgeware/update':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
                from curnt.services import badgeware_update
                key=_first(form,'badgeware_id','')
                action={'cancel':badgeware_update.cancel,'bundled':badgeware_update.use_bundled,'queue':badgeware_update.queue}.get(_first(form,'update_action',''))
                if action is None: raise ValueError('Ungültiger Update-Auftrag')
                action(CONFIG_PATH.parent/'tufty_music.json',key)
                self.action_redirect('Update-Auftrag gespeichert.',page='device',device='badgeware-'+key); return
            if self.path in {"/multi/badgeware/add", "/multi/badgeware/remove", "/multi/badgeware/token", "/multi/badgeware/app-package", "/multi/badgeware/application", "/multi/badgeware/device", "/multi/badgeware/apps", "/multi/badgeware/media-defaults"}:
                from curnt.services import badgeware
                store = store_for(CONFIG_PATH)
                if store.local_role() not in {"active", "standalone"}:
                    self.send_json({"error": "master_only"}, 403)
                    return
                path = CONFIG_PATH.parent / "tufty_music.json"
                key = _first(form, "badgeware_id", "")
                if self.path.endswith("/apps"):
                    badgeware.configure_app_matrix(path,_first(form,'revision',''),form.get('app',[]))
                    self.action_redirect("Anwendungen gespeichert.",page="multi",kind="success");return
                elif self.path.endswith("/media-defaults"):
                    from curnt.services.tufty_library import CATEGORIES
                    badgeware.configure_media_defaults(path,[x for x in CATEGORIES if _first(form,'media_'+x,'')=='1'],{x:_first(form,'sort_'+x,'') for x in CATEGORIES},_first(form,'podcast_mode',''))
                    self.action_redirect("Bibliotheksstandards gespeichert.",page="multi",kind="success");return
                elif self.path.endswith("/token"):
                    item = badgeware.entries(badgeware.load(path)).get(key)
                    if not item:
                        self.send_json({"error":"not_found"},404)
                    else:
                        from curnt.tufty_tls import material
                        _, ca = material(CONFIG_PATH.parent)
                        if item.get("web_remote") is True:
                            self.send_json({"tls_ca_der_b64":ca}); return
                        if _first(form,"android_qr","")=="1":
                            import re, io, base64, qrcode
                            master_url=_first(form,"master_url","")
                            if badgeware.hardware_type(item) not in ("presto","android") or not re.fullmatch(r"https://[A-Za-z0-9.-]+:8443",master_url):
                                self.send_json({"error":"Invalid Android profile or master address"},400);return
                            from curnt.services.pairing_qr import pairing_image
                            config=f'SERVER_URL = "{master_url}"\nTLS_CA_DER_B64 = "{ca}"\nAPI_TOKEN = "{item["token"]}"\n'
                            qr=pairing_image(config)
                            image=io.BytesIO();qr.make_image(fill_color="black",back_color="white").save(image,format="PNG")
                            self.send_json({"qr_png":base64.b64encode(image.getvalue()).decode("ascii")})
                        else:
                            self.send_json({"token":item["token"],"tls_ca_der_b64":ca})
                elif self.path.endswith("/app-package"):
                    from curnt.services.tufty_download import archive_for_device
                    self._curnt_return_page = "device"
                    self._curnt_return_device = "badgeware-" + key
                    item = badgeware.entries(badgeware.load(path)).get(key,{})
                    if badgeware.hardware_type(item)=="android":
                        raise ValueError("Android wird als APK installiert.")
                    if badgeware.hardware_type(item)=="presto":
                        from curnt.services.presto_download import archive_for_device as presto_archive
                        self.send_zip(presto_archive(path,key), "CURNT-Presto-"+_ws.VERSION+".zip")
                        return
                    archive = archive_for_device(path, key)
                    self.send_zip(archive, "CURNT-Tufty-Apps.zip")
                    return
                elif self.path.endswith("/add"):
                    hardware = _first(form, "badgeware_hardware", "tufty")
                    key = badgeware.add(path, _first(form, "badgeware_name", ""), hardware=hardware)
                    self.action_redirect(({"presto":"Presto hinzugefügt.","android":"Android hinzugefügt.","web":"Web Remote hinzugefügt."}.get(hardware,"Tufty hinzugefügt.")), page="device", device="badgeware-" + key, kind="success")
                elif self.path.endswith("/device"):
                    self._curnt_return_page = "device"
                    self._curnt_return_device = "badgeware-" + key
                    if "web_credentials" in form:
                        from curnt.web_remote_auth import configure
                        configure(path,key,_first(form,"web_username",""),_first(form,"web_password",""))
                    elif "web_revoke" in form:
                        from curnt.web_remote_auth import revoke_all
                        revoke_all(path,key)
                    elif "convert_android" in form:
                        raise ValueError("Gerätetyp kann nicht nachträglich geändert werden. Android-Gerät separat hinzufügen.")
                    elif 'header_weather_settings' in form:
                        badgeware.configure_header_weather(path,key,_first(form,'header_weather_enabled','')=='1')
                    elif "personalization_settings" in form:
                        badgeware.configure_personalization(path,key,display_name=_first(form,'display_name','') if 'display_name' in form else None,spotify_profile=_first(form,'spotify_profile','default') if 'spotify_profile' in form else None)
                    elif "presto_standby_settings" in form:
                        badgeware.configure_presto_standby(path,key,int(_first(form,'presto_idle_seconds','')))
                    elif "silk_room_access" in form:
                        if 'fixed_room' not in form: raise ValueError('Standardraum fehlt.')
                        badgeware.configure_presto_room_access(path,key,_first(form,'fixed_room',''),form.get('presto_room_access',[]))
                    elif "presto_room_settings" in form:
                        badgeware.configure_presto_room(path,key,_first(form,'fixed_room',''),_first(form,'presto_music_target',''), {rid:_first(form,'presto_target_'+rid,'') for rid in form.get('presto_room_access',[])} if 'presto_room_choices_present' in form else None)
                    elif "device_visual_settings" in form:
                        sleep_minutes = None
                        if "deep_sleep_settings" in form:
                            sleep_minutes = 0
                            if _first(form,"deep_sleep_settings","")=="duration" or _first(form,"deep_sleep_enabled","")=="1":
                                sleep_minutes = int(_first(form,"deep_sleep_minutes",""))
                                if not 0 <= sleep_minutes <= 1440: raise ValueError("Ungültige Tiefschlafzeit.")
                        badgeware.configure_visuals(path,key,int(_first(form,"display_brightness","")),
                                                   _first(form,"caselights_enabled","")=="1",
                                                   int(_first(form,"caselights_brightness","")),
                                                   _first(form,"display_auto_brightness","")=="1",
                                                   int(_first(form,"display_brightness_min","10")),
                                                   int(_first(form,"display_brightness_max","100")),
                                                   _first(form,"nfc_reader_enabled","")=="1",
                                                   sleep_minutes,
                                                   int(_first(form,"presto_idle_seconds","")) if "presto_idle_seconds" in form else None,
                                                   _first(form,"presto_theme","") if "presto_theme" in form else None,
                                                   _first(form,"tufty_theme","") if "tufty_theme" in form else None)
                    elif "display_settings" in form and "caselights_settings" not in form:
                        badgeware.configure_display(path, key, int(_first(form, "display_brightness", "")))
                    elif "caselights_settings" in form and "display_settings" not in form:
                        badgeware.configure_lights(path, key, _first(form, "caselights_enabled", "") == "1", int(_first(form, "caselights_brightness", "12")))
                    else:
                        raise ValueError("Ungültige Geräteeinstellung.")
                    self.action_redirect("Geräteeinstellungen gespeichert.", page="device", device="badgeware-" + key, kind="success")
                elif self.path.endswith("/application"):
                    self._curnt_return_page = "applications_timer" if "timer_settings" in form else "applications_room" if "room_settings" in form else "applications_print" if "print_settings" in form else "applications"
                    self._curnt_return_device = "badgeware-" + key
                    doc = badgeware.load(path)
                    item = badgeware.entries(doc).get(key)
                    if item is None:
                        raise ValueError("Badgeware-Gerät nicht gefunden.")
                    cfg = {**doc, **item}
                    docks = cfg.get("docks") or {}
                    if "dock_mappings" in form:
                        docks = {}
                        for line in _first(form, "dock_mappings", "").splitlines():
                            if not line.strip():
                                continue
                            uid, sep, target = line.partition("=")
                            if not sep or uid.strip() in docks:
                                raise ValueError("Ungültige Dock-Zuordnung.")
                            docks[uid.strip()] = target.strip()
                    if "timer_settings" in form:
                        from curnt.services.tufty_timer import configure
                        configure(path, key, form)
                    elif "room_settings" in form:
                        from curnt.services.room_control import configure
                        configure(path,key,form,ha_states=(_ws.load_ha_entity_cache()[0] if _first(form, 'room_settings', '') in ('add','save') else ()))
                    elif "print_settings" in form:
                        from curnt.services.tufty_print_api import configure
                        configure(path,key,form,ha_states=(_ws.load_ha_entity_cache()[0] if _first(form,'print_settings','')=='access' and _first(form,'print_provider',cfg.get('print_provider','prusalink_direct'))=='home_assistant' else ()))
                    elif "music_dock_settings" in form:
                        from curnt.services.nfc_tags import configure_music
                        configure_music(path,key,form)
                    elif "music_all_settings" in form:
                        from curnt.services.tufty_library import CATEGORIES
                        active_music = item.get('application') == 'curnt_music'
                        badgeware.configure_music_page(
                            path, key,
                            provider=_first(form,'music_provider',''),
                            entity_id=_first(form,'music_entity',''),
                            private=read_private(),
                            spotify_profile=_first(form,'spotify_profile','default') if 'spotify_profile' in form else None,
                            mode=_first(form,'display_mode','') if active_music and badgeware.hardware_type(item)!='android' else None,
                            categories=[x for x in CATEGORIES if _first(form,'media_'+x,'')=='1'] if active_music else None,
                            sorting={x:_first(form,'sort_'+x,'') for x in CATEGORIES if 'sort_'+x in form} if active_music else None,
                            podcast=_first(form,'podcast_mode','') if 'podcast_mode' in form else None,
                            media_scope=_first(form,'media_scope','') if 'media_scope' in form else None,
                            insert=_first(form,'dock_insert_action',cfg.get('dock_insert_action','transfer')) if 'dock_mappings' in form else None,
                            remove=_first(form,'dock_remove_action',cfg.get('dock_remove_action','continue')) if 'dock_mappings' in form else None,
                            docks=docks if 'dock_mappings' in form else None,
                        )
                        if 'fixed_room' in form:
                            badgeware.configure_fixed_room(path, key, _first(form, 'fixed_room', ''))
                    elif "music_provider_settings" in form:
                        badgeware.configure_provider(path,key,_first(form,"music_provider",""),_first(form,"music_entity",""),read_private())
                    elif "media_settings" in form:
                        from curnt.services.tufty_library import CATEGORIES
                        badgeware.configure_media(path, key, [x for x in CATEGORIES if _first(form, "media_"+x, "") == "1"], sorting={x:_first(form,"sort_"+x,"") for x in CATEGORIES if "sort_"+x in form}, podcast=_first(form,"podcast_mode","") if "podcast_mode" in form else None)
                    elif "display_mode_settings" in form:
                        badgeware.configure_display_mode(path, key, _first(form, "display_mode", ""))
                    elif "display_settings" in form:
                        badgeware.configure_display(path, key, int(_first(form, "display_brightness", "")), mode=_first(form, "display_mode", "") if "display_mode" in form else None)
                    elif "caselights_settings" in form:
                        badgeware.configure_lights(path, key, _first(form, "caselights_enabled", "") == "1", int(_first(form, "caselights_brightness", "12")))
                    elif "dock_mappings" not in form and "dock_insert_action" not in form and "dock_remove_action" not in form:
                        badgeware.configure_application(path, key)
                    else:
                        badgeware.configure_application(path, key, insert=_first(form, "dock_insert_action", cfg.get("dock_insert_action", "transfer")), remove=_first(form, "dock_remove_action", cfg.get("dock_remove_action", "continue")), docks=docks)
                    if _first(form,"room_settings","") in ("assignment", "order") and self.headers.get("X-CURNT-Partial")=="1":
                        self.send_response(204)
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        return
                    # A precise, transient result message instead of the ambiguous
                    # "Anwendung gespeichert". No persistence or API change.
                    if "timer_settings" in form:
                        feedback = "Timer-Konfiguration gespeichert."
                    elif "room_settings" in form:
                        scope = _first(form, "room_settings", "")
                        room_name = _first(form, "room_name", "").strip()
                        if scope == "save":
                            feedback = f"Raum „{room_name}“ gespeichert."
                        elif scope == "add":
                            feedback = "Raum hinzugefügt."
                        elif scope == "remove":
                            feedback = "Raum entfernt."
                        elif scope == "settings":
                            feedback = "ROOM CONTROL-Einstellungen gespeichert."
                        elif scope in ("order", "move_room"):
                            feedback = "Raumreihenfolge gespeichert."
                        elif scope == "room_scope":
                            feedback = "Bedienumfang gespeichert."
                        else:
                            feedback = "Raumzuordnung gespeichert."
                    elif "print_settings" in form:
                        feedback = "PRINT MONITOR-Einstellungen gespeichert."
                    elif "music_dock_settings" in form:
                        feedback = "MUSIC REMOTE-NFC-Zuordnungen gespeichert."
                    elif "music_all_settings" in form:
                        feedback = "MUSIC REMOTE-Konfiguration gespeichert."
                    elif "music_provider_settings" in form:
                        feedback = "Musikquelle gespeichert."
                    elif "media_settings" in form:
                        feedback = "Medienauswahl gespeichert."
                    elif "display_mode_settings" in form:
                        feedback = "Player-Layout gespeichert."
                    elif "dock_mappings" in form or "dock_insert_action" in form or "dock_remove_action" in form:
                        feedback = "NFC-Einstellungen gespeichert."
                    else:
                        feedback = "MUSIC REMOTE-Einstellungen gespeichert."
                    self.action_redirect(feedback, page=self._curnt_return_page, device="badgeware-" + key, kind="success")
                else:
                    badgeware.remove(path, key)
                    self.action_redirect("Badgeware-Gerät entfernt.", page="multi")
                return

            satellite_role = store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}
            if satellite_role and self.path in SATELLITE_MASTER_ONLY_PATHS | SPOTIFY_CONNECT_PATHS:
                self.send_html(self.current_page("Diese Funktion wird zentral am Master verwaltet.", active_page="system"), 403)
                return

            if self.path == '/api/developer/spotify/playlists':
                from curnt.web_developer import allowed
                if not allowed(store_for(CONFIG_PATH).local_role()):
                    self.send_json({'error': 'master_only'}, 403)
                    return
                from curnt.services.spotify_developer import fetch_playlists
                payload, status = fetch_playlists(CONFIG_PATH.parent)
                self.send_json(payload, status)
                return

            if self.path == '/device-nav/configure':
                from curnt.device_start_preferences import configure
                from curnt.device_start_web import available_from_html, preference_path
                from curnt.web_context import device_context
                device_id = _first(form, 'device', '')
                try:
                    selected, _ = device_context(CONFIG_PATH, read_private(), device_id)
                except KeyError:
                    self.send_error(404)
                    return
                if selected.device_id != device_id:
                    self.send_error(400)
                    return
                document = self.current_page(active_page='device', current_device_id=device_id)
                available = available_from_html(document)
                if not configure(preference_path(CONFIG_PATH), device_id,
                                 _first(form, 'mode', ''), _first(form, 'fixed', ''), available):
                    self.send_error(400)
                    return
                self.redirect('/?page=device&device=' + urllib.parse.quote(device_id, safe=''))
                return
            if self.path == '/device-nav/select':
                from curnt.device_start_preferences import record_selection
                from curnt.device_start_web import available_from_html, destination, preference_path
                from curnt.web_context import device_context
                device_id = _first(form, 'device', '')
                page = _first(form, 'page', '')
                if device_id.startswith('badgeware-'):
                    from curnt import web_badgeware
                    key = device_id[len('badgeware-'):]
                    if key not in web_badgeware.items(CONFIG_PATH.parent / 'tufty_music.json'):
                        self.send_error(404); return
                    if page not in {'device','applications','applications_print','applications_room','applications_timer'}:
                        self.send_error(400); return
                    self.redirect(web_badgeware.url(key,page))
                    return
                try:
                    selected, _ = device_context(CONFIG_PATH, read_private(), device_id)
                except KeyError:
                    self.send_error(404)
                    return
                if selected.device_id != device_id:
                    self.send_error(400)
                    return
                document = self.current_page(active_page='device', current_device_id=device_id)
                available = available_from_html(document)
                if not record_selection(preference_path(CONFIG_PATH), device_id, page, available):
                    self.send_error(400)
                    return
                self.redirect(destination(device_id, page))
                return
            if self.path in CLUSTER_PATHS:
                handle_cluster_post(self, form, session)
                return
            if self.path in DISPLAY_PATHS:
                handle_display_post(self, form, session)
                return
            if self.path == '/system/spotify/start':
                from curnt.services.spotify_oauth_setup import begin
                from curnt.services.spotify_profiles import token_path,slot
                from curnt.services.spotify_direct import credentials
                profile=slot(_first(form,'spotify_profile','default'))
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:self.send_error(403);return
                client_id=_first(form,'spotify_client_id','');redirect_uri=_first(form,'spotify_redirect_uri','')
                if _first(form,'reuse_spotify_app','')=='1':
                    app=credentials(token_path(profile,CONFIG_PATH.parent))
                    if not app.get('client_id'):app=credentials(token_path('second' if profile=='default' else 'default',CONFIG_PATH.parent))
                    client_id=app.get('client_id','');redirect_uri=app.get('redirect_uri','')
                self.redirect(begin(self.session_id(),client_id,redirect_uri,account=profile))
                return
            if self.path in SPOTIFY_CONNECT_PATHS:
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services.spotify_profiles import token_path,slot
                from curnt.services.spotify_direct import credentials,token_lock
                from curnt.services.spotify_oauth_setup import begin,PENDING
                from curnt.services.spotify_connect_grant import disable
                profile=slot(_first(form,'spotify_profile','default'))
                path=token_path(profile,CONFIG_PATH.parent)
                with token_lock(CONFIG_PATH.parent/'spotify-account-registration'):
                    auth=credentials(path)
                    if self.path.endswith('connect-disable'):
                        disable(path)
                        PENDING.pop(self.session_id(),None)
                        self.redirect('/?page=integrations#spotify-system');return
                    if _first(form,'allow_local_streaming','')!='1':
                        raise ValueError('Lokale Streaming-Freigabe muss ausdrücklich bestätigt werden.')
                    if not auth.get('refresh_token') or not auth.get('authorization_id') or not auth.get('spotify_identity'):
                        raise ValueError('Spotify-Konto zuerst prüfen beziehungsweise verbinden.')
                    self.redirect(begin(self.session_id(),auth['client_id'],auth['redirect_uri'],
                        account=profile,connect_auth=auth['authorization_id']))
                return
            if self.path == '/system/spotify/complete':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services.spotify_oauth_setup import complete_from_redirect
                complete_from_redirect(self.session_id(), _first(form, 'spotify_callback_url', ''), expected_account=_first(form, 'spotify_profile', '') or None)
                self.redirect('/?page=integrations#spotify-system')
                return
            if self.path == '/system/spotify/devices':
                from curnt.services.spotify_runtime import request_devices
                from curnt.services.spotify_direct import authorized_client_id
                from curnt.services.spotify_profiles import token_path
                profile_path=token_path(_first(form,'spotify_profile','default'),CONFIG_PATH.parent)
                if not authorized_client_id(profile_path):
                    self.send_error(409)
                    return
                request_devices(profile_path.parent)
                self.action_redirect('Spotify-Geräteliste wird bei der nächsten regulären Abfrage aktualisiert.',page='integrations')
                return
            if self.path == '/system/spotify/test':
                from curnt.services.spotify_oauth_setup import status
                from curnt.services.spotify_direct import authorized_client_id
                from curnt.services.spotify_profiles import token_path
                path=token_path(_first(form,'spotify_profile','default'),CONFIG_PATH.parent)
                client_id = authorized_client_id(path)
                result = status(client_id,path) if client_id else {'connected': False}
                message = 'Spotify-Verbindung erfolgreich.' if result['connected'] else 'Spotify-Verbindung nicht verfügbar. Autorisierung und Netzverbindung prüfen.'
                self.action_redirect(message,page='integrations',kind='success' if result['connected'] else 'error')
                return
            if self.path == '/system/spotify/series-settings':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services.spotify_profiles import token_path
                from curnt.services.spotify_listening import set_enabled
                from curnt.services.spotify_direct import authorized_client_id
                path=token_path(_first(form,'spotify_profile','default'),CONFIG_PATH.parent)
                if not authorized_client_id(path):
                    self.send_error(409);return
                set_enabled(path, _first(form,'series_enabled','')=='1')
                self.redirect('/?page=integrations#spotify-system')
                return
            if self.path == '/system/spotify/extra-playlist':
                if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                    self.send_error(403);return
                from curnt.services.spotify_extra_playlists import save
                save(_first(form,'name',''), _first(form,'link',''), remove=_first(form,'operation','')=='remove', token_path=CONFIG_PATH.parent/'spotify_direct_tokens.json')
                self.action_redirect('Zusätzliche Playlists gespeichert.',page='integrations');return
            if self.path == '/system/spotify/disconnect':
                from curnt.services.spotify_direct import disconnect
                from curnt.services.spotify_oauth_setup import PENDING
                PENDING.pop(self.session_id(), None)
                from curnt.services.spotify_profiles import token_path
                from curnt.services.spotify_direct import token_lock
                with token_lock(CONFIG_PATH.parent/'spotify-account-registration'):
                    path=token_path(_first(form,'spotify_profile','default'),CONFIG_PATH.parent)
                    from curnt.services.spotify_connect_grant import disable
                    disable(path)
                    disconnect(path)
                self.redirect('/?page=integrations#spotify-system')
                return
            if self.path in SYSTEM_PATHS:
                handle_system_post(self, form, session)
                return
            self.send_error(404)
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception("Webaktion %s fehlgeschlagen", self.path)
            try:
                from curnt.diagnostic_events import record_event
                record_event(severity="error", component="web", message=f"Webaktion {self.path} fehlgeschlagen.", details=str(error))
            except Exception:
                pass
            session = self.session()
            if not AUTH_PATH.exists():
                self.send_html("Webzugang fehlt. Bitte die Konsolen-Ersteinrichtung ausführen.", 503)
            elif not session:
                self.send_html(render_login(str(error)), 400)
            else:
                message = str(error).strip() or "Die Aktion ist fehlgeschlagen."
                if self.path in JSON_POST_PATHS:
                    self.send_json({"ok": False, "error": message[:500]}, 400)
                else:
                    # Full-page mutations use one PRG error path as well. This
                    # keeps the user in the originating context and prevents a
                    # validation/hardware error from throwing them onto a
                    # separate technical error page.
                    try:
                        self.action_redirect("Aktion fehlgeschlagen: " + message, kind="error")
                    except Exception:
                        import html
                        escaped = html.escape(message)
                        self.send_html(
                            "<!doctype html><html lang='de'><head><meta charset='utf-8'><title>CURNT</title></head>"
                            "<body style='font-family:system-ui,sans-serif;max-width:760px;margin:8vh auto;padding:24px'>"
                            "<h1>CURNT.</h1><h2>Aktion fehlgeschlagen</h2><p>" + escaped + "</p>"
                            "<p><a href='/'>Zurück zur Oberfläche</a></p></body></html>",
                            400,
                        )
