from __future__ import annotations
from curnt import web_setup as _ws
from curnt.web_multi import discovery_payload, status_payload, probe_devices, pair_node, remove_node, open_pairing_window
from curnt.backup import create_backup, restore_backup, BackupError, MAX_BACKUP_BYTES
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.transport import Authority, MasterNodeClient
from curnt.gen2.config_partition import display_config_from_effective as _display_config_from_current
from curnt.gen2.state import hardware_from_config
from curnt.web_context import device_context, devices as web_devices, store_for, save_display_config, ensure_local
from curnt.web_http import WebHTTPMixin
AUTH_PATH, BaseHTTPRequestHandler, CONFIG_PATH, HA_PAGE_STATUS = _ws.AUTH_PATH, _ws.BaseHTTPRequestHandler, _ws.CONFIG_PATH, _ws.HA_PAGE_STATUS
MODULES, MODULE_REGISTRY_PATH, CLUSTER_PATH = _ws.MODULES, _ws.MODULE_REGISTRY_PATH, _ws.CLUSTER_PATH
ModuleRegistry, Path = _ws.ModuleRegistry, _ws.Path
SESSIONS, SESSION_COOKIE, VERSION = _ws.SESSIONS, _ws.SESSION_COOKIE, _ws.VERSION
SETUP_COMPLETE_PATH, SETUP_STATE_PATH = _ws.SETUP_COMPLETE_PATH, _ws.SETUP_STATE_PATH
_first = _ws._first
_browser_display_preview = _ws._browser_display_preview
analyze_states, analyze_transport_states = _ws.analyze_states, _ws.analyze_transport_states
search_entities, validate_entity_reference = _ws.search_entities, _ws.validate_entity_reference
available_timezones, base64, checked, create_configuration = _ws.available_timezones, _ws.base64, _ws.checked, _ws.create_configuration
hmac, html = _ws.hmac, _ws.html
load_ha_entity_cache, load_ha_runtime_status, save_ha_entity_cache, home_assistant_states = _ws.load_ha_entity_cache, _ws.load_ha_runtime_status, _ws.save_ha_entity_cache, _ws.home_assistant_states
json, load_auth, load_module_configs, load_setup_state = _ws.json, _ws.load_auth, _ws.load_module_configs, _ws.load_setup_state
mark_restart_required, os, patch_private_scalar, read_private = _ws.mark_restart_required, _ws.os, _ws.patch_private_scalar, _ws.read_private
render_diagnostics, render_login, render_module_builder = _ws.render_diagnostics, _ws.render_login, _ws.render_module_builder
render_page, render_restarting, render_setup_wizard = _ws.render_page, _ws.render_restarting, _ws.render_setup_wizard
replace_module_config, save_setup_state, setup_complete, simple_entities = _ws.replace_module_config, _ws.save_setup_state, _ws.setup_complete, _ws.simple_entities
system_timezone, tempfile, time, tomllib = _ws.system_timezone, _ws.tempfile, _ws.time, _ws.tomllib
translate_html, urllib, verify_password, write_auth, write_setup_configuration = _ws.translate_html, _ws.urllib, _ws.verify_password, _ws.write_auth, _ws.write_setup_configuration




class WebGetMixin:
    def do_GET(self) -> None:
        try:
            self._do_GET()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception("Webseite %s konnte nicht gerendert werden", self.path)
            try:
                from curnt.diagnostic_events import record_event
                record_event(severity="error", component="web", message=f"Webseite {self.path} konnte nicht gerendert werden.", details=str(error))
            except Exception:
                pass
            try:
                if self.path.split('?',1)[0].startswith('/api/tufty/'):
                    # Device and Web Remote clients consume JSON; traceback details
                    # stay in the local diagnostic journal, not the API response.
                    self.send_json({'error':'internal_error'},500)
                    return
                import html as _html
                message = _html.escape(str(error).strip() or "Unbekannter Renderfehler")
                self.send_html(
                    "<!doctype html><html lang='de'><head><meta charset='utf-8'><title>CURNT</title></head>"
                    "<body style='font-family:system-ui,sans-serif;max-width:760px;margin:8vh auto;padding:24px'>"
                    "<h1>CURNT.</h1><h2>Die Seite konnte nicht geladen werden</h2>"
                    "<p>Der Fehler wurde protokolliert.</p><pre>" + message + "</pre>"
                    "<p><a href='/'>Erneut versuchen</a></p></body></html>",
                    500,
                )
            except (BrokenPipeError, ConnectionResetError):
                return

    def _do_GET(self) -> None:
        print_path = urllib.parse.urlparse(self.path).path
        if print_path in ('/api/tufty/music/state','/api/tufty/room/rooms','/api/tufty/room/state','/api/tufty/print/printers','/api/tufty/print/state','/api/tufty/timer/state') and self.headers.get('X-CURNT-Version'):
            # HTTPS allowlist is checked before this dispatcher. Only an authenticated
            # registered Tufty may report its own installed version.
            if store_for(CONFIG_PATH).local_role() in {'active','standalone'}:
                from curnt.services.badgeware_update import record_version
                try:record_version(CONFIG_PATH.parent/'tufty_music.json',self.headers.get('Authorization'),self.headers.get('X-CURNT-Version'))
                except (ValueError,OSError):pass
        if print_path.startswith("/api/meshcore/"):
            self.send_error(404); return
        if print_path.startswith('/api/tufty/timer/chime/'):
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_error(403); return
            from curnt.services.tufty_timer_audio import serve_chime
            serve_chime(self, CONFIG_PATH.parent / 'tufty_music.json'); return
        if print_path in ('/api/tufty/update/check','/api/tufty/update/file'):
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.badgeware_update import handle
            return handle(self, CONFIG_PATH.parent / 'tufty_music.json')
        if print_path == '/api/tufty/room/reminders':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.room_reminders import handle
            return handle(self,CONFIG_PATH.parent/'tufty_music.json','GET')
        if print_path == '/api/tufty/av/state':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.av import handle
            return handle(self,CONFIG_PATH.parent/'tufty_music.json','GET',read_private())
        if print_path == '/api/tufty/agenda/state':
            return self.send_json({'error':'not_found'},404)
        if print_path == '/agenda':
            return self.send_error(404)
        if print_path == '/api/tufty/presto/settings':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_json({'error':'master_only'},403)
            from curnt.services.presto_settings import handle
            return handle(self,CONFIG_PATH.parent/'tufty_music.json',read_private())
        if print_path == '/api/tufty/power/state':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error':'master_only'},403); return
            from curnt.services.tufty_power import handle
            handle(self, CONFIG_PATH.parent / 'tufty_music.json', read_private()); return
        if print_path == '/api/tufty/timer/state':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error': 'master_only'}, 403); return
            from curnt.services.tufty_timer import handle
            handle(self, CONFIG_PATH.parent / 'tufty_music.json', 'GET'); return
        if print_path in {"/api/tufty/room/rooms", "/api/tufty/room/state", "/api/tufty/room/entity"}:
            if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:
                self.send_json({"error":"master_only"},403); return
            from curnt.services.room_control import handle
            handle(self, CONFIG_PATH.parent / "tufty_music.json", "GET", read_private()); return
        if print_path in {"/api/tufty/print/"+x for x in ("printers","state","image","files")}:
            if store_for(CONFIG_PATH).local_role() not in {"active","standalone"}:
                self.send_json({"error":"master_only"},403); return
            from curnt.services.tufty_print_api import handle
            handle(self, CONFIG_PATH.parent / "tufty_music.json", "GET", private=read_private()); return
        from curnt.edition import is_core
        if is_core():
            path = urllib.parse.urlparse(self.path).path
            allowed = {'/av/setup', '/', '/health', '/favicon.png', '/favicon.ico', '/system/spotify/callback', '/api/tufty/music/sources', '/api/tufty/music/playlists', '/api/tufty/music/media', '/api/tufty/music/cover', '/api/tufty/music/state', '/api/tufty/timer/speakers', '/api/developer/spotify', '/api/apply-status', '/api/master-update-status', '/system/update-return', '/api/device-updates', '/api/ha-entities', '/api/ha-entity-check', '/api/ha-connection', '/diagnostics', '/diagnostics/backup', '/api/tufty/nfc/last'}
            if path not in allowed and not path.startswith(('/assets/fonts/','/api/tufty/timer/chime/')):
                self.send_error(404)
                return
        media_url = urllib.parse.urlparse(self.path)
        if media_url.path == '/api/tufty/music/media':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error':'master_only'},403)
                return
            from curnt.services.tufty_music_api import handle_media
            handle_media(self, read_private(), urllib.parse.parse_qs(media_url.query))
            return
        if media_url.path in {'/api/tufty/music/playlists', '/api/tufty/music/state', '/api/tufty/music/cover', '/api/tufty/music/sources'} and store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
            self.send_json({'error': 'master_only'}, 403)
            return
        if self.path == '/api/tufty/music/sources':
            from curnt.services.tufty_music_api import handle_sources
            handle_sources(self, read_private())
            return
        if media_url.path == '/api/tufty/music/cover':
            from curnt.services.tufty_cover import handle_cover
            params = urllib.parse.parse_qs(media_url.query)
            if set(params) - {'size','format'} or params.get('size', ['small']) not in (['small'], ['full'], ['presto'], ['presto_full'], ['presto_large'], ['presto_clean'], ['presto_velvet_full']) or params.get('format',['json']) not in (['json'],['binary']) or (params.get('format')==['binary'] and not params.get('size',['small'])[0].startswith('presto')):
                self.send_json({'error':'invalid_cover_size'}, 400)
                return
            if params.get('format')==['binary']:
                handle_cover(self, read_private(), size=params['size'][0], binary=True)
            else:
                handle_cover(self, read_private(), size=params.get('size', ['small'])[0])
            return
        if self.path == '/api/tufty/music/playlists':
            from curnt.services.tufty_music_api import handle_playlists
            handle_playlists(self, read_private())
            return
        if self.path == '/api/tufty/music/state':
            from curnt.services.tufty_music_api import handle_get
            handle_get(self, read_private())
            return
        if self.path.split('?', 1)[0] == '/system/spotify/callback':
            from curnt.services.spotify_oauth_setup import complete
            from urllib.parse import urlsplit, parse_qs
            session = self.session()
            if not session:
                self.send_error(401); return
            if store_for(CONFIG_PATH).local_role() in {'satellite', 'standby'}:
                self.send_error(403); return
            query = parse_qs(urlsplit(self.path).query)
            if 'error' in query:
                from curnt.services.spotify_oauth_setup import PENDING
                PENDING.pop(self.session_id(), None)
                self.send_html('Spotify-Autorisierung abgebrochen. <a href="/?page=integrations#spotify-system">Zurück zu Integrationen</a>', 400)
                return
            try:
                client_id = complete(self.session_id(), (query.get('state') or [''])[0], (query.get('code') or [''])[0])
            except (ValueError, PermissionError) as exc:
                self.send_html('Spotify-Autorisierung fehlgeschlagen: '+__import__('html').escape(str(exc))+' <a href="/?page=integrations#spotify-system">Zurück zu Integrationen</a>', 400)
                return
            self.redirect('/?page=integrations#spotify-system')
            return
        if print_path in {"/api/master-update-status", "/system/update-return"}:
            from curnt import master_update_status as update_status
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            request = (query.get("request") or [""])[0]
            state = update_status.read(CONFIG_PATH.parent)
            cookie = self.session_id()
            if not update_status.owns(state, request, cookie):
                return self.send_json({"error": "not_found"}, 404) if print_path.startswith("/api/") else self.redirect("/?page=system#update")
            status = update_status.public_status(state, VERSION)
            if print_path.startswith("/api/"):
                return self.send_json(status)
            if status["phase"] not in {"complete", "current"}:
                return self.redirect("/?page=system#update")
            target = update_status.target_url(state)
            if self.session():
                return self.redirect(target)
            if setup_complete() and AUTH_PATH.exists():
                sid = update_status.resume_session(CONFIG_PATH.parent, request=request, cookie=cookie,
                                                    auth_path=AUTH_PATH, installed_version=VERSION, sessions=SESSIONS)
                if sid:
                    return self.redirect(target, cookie=f"{SESSION_COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict")
            return self.redirect(target)
        if self.path == "/health":
            self.send_html("OK")
            return
        if self.path.startswith("/favicon.png") or self.path == "/favicon.ico":
            # Canonical project favicon source:
            # DoubleheavenMono_avatar_white_on_black_small_gap.png.
            favicon = Path(__file__).resolve().parent.parent / "assets" / "web" / "favicon.png"
            if not favicon.exists():
                self.send_error(404)
                return
            payload = favicon.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-cache, max-age=0")
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path.startswith("/assets/fonts/"):
            filename = self.path.rsplit("/", 1)[-1]
            if filename not in {"Sora-Regular.ttf", "Sora-Medium.ttf", "Sora-SemiBold.ttf", "Sora-Bold.ttf", "Sora-ExtraBold.ttf"}:
                self.send_error(404)
                return
            font_path = Path("/opt/curnt/assets/fonts") / filename
            if not font_path.exists():
                self.send_error(404)
                return
            payload = font_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "font/ttf")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(payload)
            return
        if not setup_complete():
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            try:
                step = int((query.get("step") or ["0"])[0])
            except ValueError:
                step = 0
            setup_nodes = []
            if step == 1 and not is_core():
                try:
                    setup_nodes = _ws.discover_devices(timeout=3.0)
                except Exception:
                    setup_nodes = []
            self.send_html(render_setup_wizard(step, discovered_nodes=setup_nodes))
            return
        if not AUTH_PATH.exists():
            self.send_html("Lokaler Webzugang fehlt. Die Installation ist unvollständig; bitte CURNT nicht mit erfundenen Standardzugängen fortsetzen.", 503)
            return
        session = self.session()
        if not session:
            self.send_html(render_login(), 401)
            return
        if print_path == '/av/setup':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}: return self.send_error(403)
            query=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.redirect("/?"+urllib.parse.urlencode({"page":"av","room":(query.get("room") or [""])[0]}))
        if print_path == '/api/silk-discovery':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                self.send_json({'error':'master_only'},403);return
            from curnt.services.silk_discovery import render
            lang=(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('lang') or ['de'])[0]
            self.send_json({'html':render(CONFIG_PATH.parent,lang)});return
        if print_path == '/api/device-updates':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                self.send_json({'error':'master_only'},403);return
            from curnt.web_badgeware import update_overview
            lang=(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('lang') or ['de'])[0]
            self.send_json({'html':update_overview(CONFIG_PATH.parent/'tufty_music.json',lang)});return
        if urllib.parse.urlparse(self.path).path == '/api/tufty/nfc/last':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                self.send_json({'error':'master_only'},403); return
            from curnt.services.nfc_tags import last_seen
            query=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            key=str((query.get('device') or [''])[0])
            try: self.send_json(last_seen(CONFIG_PATH.parent / 'tufty_music.json', key))
            except KeyError: self.send_json({'error':'unknown_device'},404)
            return
        if urllib.parse.urlparse(self.path).path == '/api/tufty/timer/speakers':
            if store_for(CONFIG_PATH).local_role() not in {'active', 'standalone'}:
                self.send_json({'error':'master_only'},403);return
            from curnt.services import tufty_audio_outputs as outputs
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            source = (query.get('source') or ['raumfeld'])[0]
            if source not in ('raumfeld','ha','cached'):
                self.send_json({'error':'Unbekannte Audioquelle'},400);return
            try:
                if source == 'raumfeld':
                    from curnt.services.silk_discovery import refresh_raumfeld
                    refresh_raumfeld(CONFIG_PATH.parent)
                elif source == 'ha':
                    outputs.refresh_ha(CONFIG_PATH.parent)
                from curnt.services import dlna_audio
                speakers=outputs.cached_outputs(CONFIG_PATH.parent)
                if (query.get('include_dlna') or ['0'])[0]=='1':speakers+=dlna_audio.cached(CONFIG_PATH.parent)
                self.send_json({'speakers': speakers})
            except (OSError,ValueError,RuntimeError) as exc:
                # No credentials or failed HA scan must not erase the existing list.
                self.send_json({'error':str(exc) or 'Lautsprechersuche nicht verfügbar'},503)
            return
        from curnt import web_badgeware
        requested_url = urllib.parse.urlparse(self.path)
        if requested_url.path in {"/", "/modules", "/diagnostics"}:
            requested_query = urllib.parse.parse_qs(requested_url.query)
            requested_device = str((requested_query.get("device") or [""])[0])
            if requested_device.startswith(web_badgeware.PREFIX):
                key = requested_device[len(web_badgeware.PREFIX):]
                store = store_for(CONFIG_PATH)
                if store.local_role() not in {"active", "standalone"} or key not in web_badgeware.items(store.private_dir / "tufty_music.json"):
                    self.send_error(404)
                    return
                if requested_url.path != "/" or requested_query.get("page") not in (["applications"], ["applications_print"], ["applications_room"], ["applications_timer"], ["device"]) or requested_query.get("landing") == ["1"]:
                    self.redirect(web_badgeware.url(key, "applications"))
                    return
                flash = SESSIONS.pop_flash(self.session_id())
                self.send_html(self.current_page(flash or "", active_page=requested_query["page"][0], current_device_id=requested_device))
                return
        if self.path.split('?', 1)[0] == '/api/developer/spotify':
            from curnt.web_developer import allowed
            if not allowed(store_for(CONFIG_PATH).local_role()):
                self.send_json({'error': 'master_only'}, 403)
                return
            from curnt.services.spotify_developer import read
            self.send_json(read(CONFIG_PATH.parent))
            return
        if self.path.startswith("/api/meshcore/statuses"):
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            from curnt.modules.meshcoretastic.delivery import delivery_view
            statuses={}
            for m in MeshMessageStore(CONFIG_PATH.parent).outgoing():
                pdata=dict(m.protocol_data or {})
                if bool(pdata.get("outgoing",False)):
                    statuses[m.message_id]=delivery_view(pdata)
            last_success=""
            try:
                import json as _json
                state=_json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                last_success=str(dict(state.get("connection",{})).get("last_success","") or "")
            except Exception:
                pass
            self.send_json({"statuses":statuses,"last_success":last_success}); return
        def _meshcore_sender_name(message):
            pdata=dict(message.protocol_data or {})
            if message.type != "direct" or bool(pdata.get("outgoing",False)):
                return message.sender
            prefix=str(pdata.get("contact_prefix") or pdata.get("pubkey_prefix") or "").strip().lower()
            if not prefix:
                return message.sender
            try:
                import json as _json
                from curnt.modules.meshcoretastic.contacts import resolve_contact
                state=_json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                resolved=resolve_contact(state.get("contacts",[]),prefix)
                if resolved.get("public_key"):
                    return str(resolved.get("name") or message.sender)
            except Exception:
                pass
            return message.sender
        def _meshcore_display_text(message, sender_name):
            text=str(message.text or "")
            pdata=dict(message.protocol_data or {})
            if message.type == "channel" and not bool(pdata.get("outgoing",False)):
                prefix=str(sender_name or "")+":"
                if prefix != ":" and text.startswith(prefix):
                    return text[len(prefix):].lstrip()
            return text
        if self.path.startswith("/api/meshcore/channel-heads"):
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            store_messages=MeshMessageStore(CONFIG_PATH.parent)
            self.send_json({"channels":store_messages.latest_incoming_channel_heads()}); return
        if self.path.startswith("/api/meshcore/updates"):
            parsed_mesh = urllib.parse.urlparse(self.path); params = urllib.parse.parse_qs(parsed_mesh.query)
            kind=str((params.get("kind") or [""])[0]); target=str((params.get("target") or [""])[0])[:160]; after=str((params.get("after") or [""])[0])[:80]; after_id=str((params.get("after_id") or [""])[0])[:180]
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            from curnt.modules.meshcoretastic.delivery import delivery_view
            store_messages=MeshMessageStore(CONFIG_PATH.parent)
            tz=system_timezone()
            try:
                from zoneinfo import ZoneInfo
                zone=ZoneInfo(tz)
            except Exception:
                zone=None
            def detail(m):
                pdata=dict(m.protocol_data or {}); outgoing=bool(pdata.get("outgoing",False))
                stamp=m.received_at or m.timestamp
                display_stamp=m.timestamp
                local=display_stamp.astimezone(zone) if zone else display_stamp
                hops=None
                if not outgoing:
                    try:
                        raw=pdata.get("path_len")
                        if raw is not None: hops=int(raw)
                    except (TypeError,ValueError): hops=None
                hash_size=None
                if not outgoing:
                    try:
                        raw_size=pdata.get("path_hash_size")
                        if raw_size is not None and int(raw_size) in {1,2,3,4}: hash_size=int(raw_size)
                    except (TypeError,ValueError): hash_size=None
                sender_name=_meshcore_sender_name(m)
                return {"id":m.message_id,"kind":m.type,"text":_meshcore_display_text(m,sender_name),"sender":sender_name,"outgoing":outgoing,"time":stamp.isoformat(),"display_time":local.strftime("%d.%m.%Y · %H:%M"),"hops":hops,"path_hash_size":hash_size,"snr":m.snr}
            messages=[detail(m) for m in store_messages.since(kind,target,after,after_id=after_id,limit=100)]
            statuses={}
            for m in store_messages.page(kind,target,limit=100):
                pdata=dict(m.protocol_data or {})
                if bool(pdata.get("outgoing",False)):
                    statuses[m.message_id]=delivery_view(pdata)
            last_success=""
            try:
                import json as _json
                state=_json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                last_success=str(dict(state.get("connection",{})).get("last_success","") or "")
            except Exception:
                pass
            self.send_json({"messages":messages,"statuses":statuses,"last_success":last_success}); return
        if self.path.startswith("/api/meshcore/messages"):
            parsed_mesh = urllib.parse.urlparse(self.path); params = urllib.parse.parse_qs(parsed_mesh.query)
            kind=str((params.get("kind") or [""])[0]); target=str((params.get("target") or [""])[0])[:160]; before=str((params.get("before") or [""])[0])[:80]
            try: limit=int((params.get("limit") or ["50"])[0])
            except ValueError: limit=50
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            tz=system_timezone()
            try:
                from zoneinfo import ZoneInfo
                zone=ZoneInfo(tz)
            except Exception:
                zone=None
            result=[]
            for m in MeshMessageStore(CONFIG_PATH.parent).page(kind,target,limit=limit,before=before):
                stamp=m.received_at or m.timestamp
                display_stamp=m.timestamp
                local=display_stamp.astimezone(zone) if zone else display_stamp
                pdata=dict(m.protocol_data or {})
                outgoing=bool(pdata.get("outgoing",False))
                if outgoing:
                    from curnt.modules.meshcoretastic.delivery import delivery_view
                    delivery=delivery_view(pdata)
                else:
                    delivery={"state":"","label":"","attempts":0,"error":""}
                hops=None
                if not outgoing:
                    try:
                        raw=pdata.get("path_len")
                        if raw is not None: hops=int(raw)
                    except (TypeError,ValueError): hops=None
                hash_size=None
                if not outgoing:
                    try:
                        raw_size=pdata.get("path_hash_size")
                        if raw_size is not None and int(raw_size) in {1,2,3,4}: hash_size=int(raw_size)
                    except (TypeError,ValueError): hash_size=None
                sender_name=_meshcore_sender_name(m)
                result.append({"id":m.message_id,"kind":m.type,"text":_meshcore_display_text(m,sender_name),"sender":sender_name,"outgoing":outgoing,"delivery_status":delivery["state"],"delivery_status_label":delivery["label"],"delivery_error":delivery["error"],"time":stamp.isoformat(),"display_time":local.strftime("%d.%m.%Y · %H:%M"),"hops":hops,"path_hash_size":hash_size,"snr":m.snr})
            self.send_json({"messages":result}); return
        if self.path.startswith("/wake-timing.csv"):
            parsed_history = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed_history.query)
            device_id = str((params.get("device") or [""])[0])[:160]
            store = store_for(CONFIG_PATH)
            cluster = store.load_cluster()
            if not device_id or cluster is None or device_id not in cluster.members:
                self.send_error(404)
                return
            from curnt.node_diagnostics import wake_timing_csv_bytes
            payload = wake_timing_csv_bytes(store.private_dir, device_id)
            safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in device_id)[:80]
            self.send_csv(payload, f"curnt-wake-timing-{safe}.csv")
            return
        if self.path.startswith("/battery-history.csv"):
            parsed_history = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed_history.query)
            device_id = str((params.get("device") or [""])[0])[:160]
            store = store_for(CONFIG_PATH)
            cluster = store.load_cluster()
            if not device_id or cluster is None or device_id not in cluster.members:
                self.send_error(404)
                return
            from curnt.battery_history import csv_bytes
            from curnt.battery_calibration import CURVE_ID, NODE_CURVE_ID, curve_id_for, node_full_voltage, reference_for_legacy_ee04
            curve = str((params.get("curve") or [""])[0])[:60]
            stats = cluster.members[device_id].battery_stats
            if curve not in ("", CURVE_ID, NODE_CURVE_ID):
                self.send_error(400)
                return
            if curve and (reference_for_legacy_ee04(stats) is None or
                          (curve == NODE_CURVE_ID and curve_id_for(stats) != NODE_CURVE_ID)):
                self.send_error(400)
                return
            full = node_full_voltage(stats) if curve == NODE_CURVE_ID else None
            payload = csv_bytes(store.private_dir, device_id, reference_curve=curve, full_voltage_v=full)
            safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in device_id)[:80]
            suffix = ("-reference-v1" if curve == CURVE_ID else "-node-reference-v2" if curve else "")
            self.send_csv(payload, f"curnt-battery-{safe}" + suffix + ".csv")
            return
        if self.path.startswith("/api/apply-status"):
            pending = CONFIG_PATH.with_name("apply_request").exists() or CONFIG_PATH.with_name("restart_required").exists()
            self.send_json({"pending": pending})
            return
        if self.path.startswith("/api/ha-entities"):
            parsed_search = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed_search.query)
            query_text = str((params.get("q") or [""])[0])[:120]
            field_name = str((params.get("field") or [""])[0])[:80]
            preferred_device = str((params.get("device") or [""])[0])[:160]
            domain = str((params.get("domain") or [""])[0])[:40]
            try:
                limit = int((params.get("limit") or ["25"])[0])
            except ValueError:
                limit = 25
            states, updated_at = load_ha_entity_cache()
            self.send_json({
                "results": search_entities(states, query_text, field_name=field_name, preferred_device=preferred_device, domain=domain, limit=limit),
                "updated_at": updated_at,
                "count": len(states),
            })
            return
        if self.path.startswith("/api/ha-entity-check"):
            parsed_search = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed_search.query)
            entity_id = str((params.get("entity_id") or [""])[0])[:255]
            field_name = str((params.get("field") or [""])[0])[:80]
            domain = str((params.get("domain") or [""])[0])[:40]
            from curnt.web_setup_cache import load_ha_entity_reference
            row, catalog_available, updated_at = load_ha_entity_reference(entity_id)
            payload = validate_entity_reference([row] if row else [], entity_id, field_name=field_name, domain=domain, catalog_available=catalog_available)
            payload["updated_at"] = updated_at
            self.send_json(payload, 200 if payload.get("ok") else 422)
            return
        if self.path.startswith("/api/ha-connection"):
            if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
                self.send_json({"managed_by_master": True}, 403)
                return
            status = load_ha_runtime_status()
            connected = bool(status.get("connected", False))
            HA_PAGE_STATUS["connected"] = connected
            self.send_json({"connected": connected, "fresh": bool(status.get("fresh", False)), "last_contact": status.get("last_contact", "")})
            return
        if self.path.startswith("/api/multi/discover"):
            self.send_json(discovery_payload(CLUSTER_PATH))
            return
        if self.path.startswith("/api/multi/status"):
            self.send_json(status_payload(CLUSTER_PATH))
            return
        if urllib.parse.urlparse(self.path).path == "/modules/ai-context":
            if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
                self.send_error(403)
                return
            context_path = Path(__file__).resolve().parent.parent / "docs" / "AI_MODULE_CONTEXT.md"
            if not context_path.exists():
                self.send_error(404)
                return
            payload = context_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="CURNT_AI_MODULE_CONTEXT_{VERSION}.md"')
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-cache, max-age=0")
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path == "/diagnostics/backup":
            if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
                self.redirect("/diagnostics")
                return
            payload = create_backup(CONFIG_PATH.parent, VERSION)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            self.send_zip(payload, f"curnt-backup-{stamp}.zip")
            return
        if urllib.parse.urlparse(self.path).path == "/diagnostics":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            requested = str((query.get("device") or [""])[0])
            base_data = read_private()
            selected_device, diagnostic_data = device_context(CONFIG_PATH, base_data, requested)
            flash = SESSIONS.pop_flash(self.session_id())
            message = flash if flash else ""
            if is_core():
                self.redirect('/?page=system')
            else:
                self.send_html(render_diagnostics(diagnostic_data, session.username, session.csrf_token, message, current_device_id=selected_device.device_id))
            return
        if self.path.startswith("/modules") and urllib.parse.urlparse(self.path).path == "/modules":
            if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
                self.redirect("/?page=system")
                return
            module_query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            selected = str((module_query.get("device") or [""])[0])
            selected_device, display_data = device_context(CONFIG_PATH, read_private(), selected)
            flash = SESSIONS.pop_flash(self.session_id())
            message = flash if flash else ""
            self.send_html(render_module_builder(session.username, session.csrf_token, message, data=display_data, current_device_id=selected_device.device_id))
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/":
            self.send_error(404)
            return
        query = urllib.parse.parse_qs(parsed.query)
        active_page = str((query.get("page") or ["start"])[0])
        current_device_id = str((query.get("device") or [""])[0])
        if (query.get('landing') or [''])[0] == '1' and current_device_id:
            from curnt.device_start_web import available_from_html, preference_path, selected_destination
            # Render once through the existing capability-aware navigation.
            # No counter is changed by this GET, including refresh/reload.
            try:
                selected, _ = device_context(CONFIG_PATH, read_private(), current_device_id)
            except KeyError:
                self.send_error(404)
                return
            document = self.current_page(active_page='device', current_device_id=selected.device_id)
            allowed = available_from_html(document)
            if not allowed:
                self.send_error(503)
                return
            self.redirect(selected_destination(preference_path(CONFIG_PATH), selected.device_id, allowed))
            return
        flash = SESSIONS.pop_flash(self.session_id())
        message = flash if flash else ""
        self.send_html(self.current_page(message, active_page=active_page, current_device_id=current_device_id))
