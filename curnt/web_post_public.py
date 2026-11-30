from __future__ import annotations

from curnt.ha_connection import fetch_states
from curnt import web_setup as _ws
from curnt.web_multi import discovery_payload, status_payload, probe_devices, pair_node, remove_node, open_pairing_window
from curnt.backup import create_backup, restore_backup, BackupError, MAX_BACKUP_BYTES
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.transport import Authority, MasterNodeClient
from curnt.gen2.config_partition import display_config_from_effective as _display_config_from_current
from curnt.gen2.state import NodeHardware, hardware_from_config
from curnt.display.refresh import panel_default_refresh_seconds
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
available_timezones, base64, checked, create_configuration = _ws.available_timezones, _ws.base64, _ws.checked, _ws.create_configuration
hmac, html = _ws.hmac, _ws.html
load_ha_entity_cache, load_ha_runtime_status, save_ha_entity_cache, home_assistant_states = _ws.load_ha_entity_cache, _ws.load_ha_runtime_status, _ws.save_ha_entity_cache, _ws.home_assistant_states
json, load_auth, load_module_configs, load_setup_state = _ws.json, _ws.load_auth, _ws.load_module_configs, _ws.load_setup_state
mark_restart_required, os, patch_private_scalar, read_private = _ws.mark_restart_required, _ws.os, _ws.patch_private_scalar, _ws.read_private
render_diagnostics, render_login, render_module_builder = _ws.render_diagnostics, _ws.render_login, _ws.render_module_builder
render_page, render_restarting, render_setup_wizard = _ws.render_page, _ws.render_restarting, _ws.render_setup_wizard
replace_module_config, save_setup_state, setup_complete, simple_entities = _ws.replace_module_config, _ws.save_setup_state, _ws.setup_complete, _ws.simple_entities
system_timezone, request_system_timezone, tempfile, time, tomllib = _ws.system_timezone, _ws.request_system_timezone, _ws.tempfile, _ws.time, _ws.tomllib
translate_html, urllib, verify_password, write_auth, write_setup_configuration = _ws.translate_html, _ws.urllib, _ws.verify_password, _ws.write_auth, _ws.write_setup_configuration


def handle_public_post(self, form) -> None:
    from curnt.edition import is_core
    core = is_core()
    if not setup_complete() and self.path == "/setup-restore":
        try:
            encoded = _first(form, "backup_data")
            if not encoded:
                raise BackupError("Bitte eine CURNT-Backup-ZIP auswählen.")
            payload = base64.b64decode(encoded, validate=True)
            if len(payload) > MAX_BACKUP_BYTES:
                raise BackupError("Backup-Datei ist zu groß.")
            restore_backup(payload, CONFIG_PATH.parent)
            read_private()
            hardware_ready = CONFIG_PATH.with_name("hardware_ready")
            hardware_ready.touch(exist_ok=True)
            os.chmod(hardware_ready, 0o600)
            SETUP_COMPLETE_PATH.write_text("complete\n", encoding="utf-8")
            os.chmod(SETUP_COMPLETE_PATH, 0o600)
            SETUP_STATE_PATH.unlink(missing_ok=True)
            request_path = CONFIG_PATH.with_name("apply_request")
            request_path.write_text(str(time.time()), encoding="utf-8")
            os.chmod(request_path, 0o600)
            auth = load_auth(AUTH_PATH)
            username = str(auth.get("username", "curnt"))
            session_id, _ = SESSIONS.create(username)
            self.redirect("/", cookie=f"{SESSION_COOKIE}={session_id}; Path=/; HttpOnly; SameSite=Strict")
        except Exception as error:
            self.send_html(render_setup_wizard(0, str(error)), 400)
        return
    if not setup_complete() and self.path == "/setup":
        try:
            step = max(1, min(5, int(_first(form, "step", "1"))))
            if _first(form, "direction", "next") == "back":
                self.send_html(render_setup_wizard(max(1, step - (2 if core else 1))))
                return
            state = load_setup_state()
            if core and step in {3,5} and int(state.get("core_step",0)) < step-2:
                raise ValueError("Bitte die vorherigen Einrichtungsschritte abschließen.")
            if core and step == 1:
                state.pop("core_step",None)
            if step == 1:
                language = _first(form, "language", "de")
                if language not in {"de", "en"}: raise ValueError("Ungültige Sprache.")
                state["language"] = language
                state["device_name"] = _first(form, "device_name", "CURNT").strip() or "CURNT"
                state["device_room"] = _first(form, "device_room", "").strip()
                role = _first(form, "multi_role", "master").strip().lower()
                if role not in ({"master"} if core else {"master", "satellite"}):
                    raise ValueError("Ungültige CURNT-Multi-Rolle.")
                state["multi_role"] = role
                profile = _first(form, "installation_profile", str(state.get("installation_profile", "home_assistant"))).strip().lower()
                if profile not in ({"home_assistant", "spotify_only"} if core else {"home_assistant", "meshcore"}):
                    raise ValueError("Ungültiges Installationsprofil.")
                state["installation_profile"] = profile
            elif step == 2:
                if core:
                    raise ValueError("Core benötigt keine Hardware-Konfiguration.")
                local_display_enabled = checked(_first(form, "local_display_enabled"))
                panel = _first(form, "panel", str(dict(state.get("hardware", {})).get("panel", "waveshare_7in5_v2")))
                if local_display_enabled and panel not in {"waveshare_7in5_v2", "waveshare_7in5b_v1", "waveshare_7in5b_v2", "waveshare_7in5b_v3_bwr", "gooddisplay_gdey075t7"}:
                    raise ValueError("Bitte das tatsächlich angeschlossene E-Ink-Panel auswählen.")
                if panel not in {"waveshare_7in5_v2", "waveshare_7in5b_v1", "waveshare_7in5b_v2", "waveshare_7in5b_v3_bwr", "gooddisplay_gdey075t7"}:
                    panel = "waveshare_7in5_v2"
                state["hardware"] = {"panel": panel, "local_display_enabled": local_display_enabled, "hat_revision": _first(form, "hat_revision", "2.3"), "orientation": "portrait", "lighting": _first(form, "lighting", "none"), "touch_count": max(0, min(2, int(_first(form, "touch_count", "0"))))}
            elif step == 3:
                password = _first(form, "password")
                if password != _first(form, "password_repeat"):
                    raise ValueError("Die Passwörter stimmen nicht überein.")
                write_auth(AUTH_PATH, _first(form, "username"), password)
                timezone = _first(form, "timezone") or system_timezone()
                if timezone not in available_timezones():
                    raise ValueError("Die Systemzeitzone konnte nicht zuverlässig übernommen werden.")
                if timezone != system_timezone():
                    request_system_timezone(timezone)
                if str(state.get("multi_role", "master")) == "satellite":
                    # Satellites never connect to HA themselves. Display content, modules
                    # and presentation come from the master; physical hardware remains local.
                    state["access"] = {"timezone": timezone, "url": "", "token": "", "username": _first(form, "username")}
                    state["ha_status"] = "über Master"
                    state["modules"] = []
                    state["display"] = {"mode": "overview", "refresh_interval_seconds": panel_default_refresh_seconds(str(dict(state.get("hardware", {})).get("panel", "waveshare_7in5_v2")))}
                else:
                    if str(state.get("installation_profile", "home_assistant")) in {"meshcore", "spotify_only"}:
                        state["access"] = {"timezone": timezone, "url": "", "token": "", "username": _first(form, "username")}
                        state["ha_status"] = "nicht verwendet"
                    else:
                        url = _first(form, "ha_url", "http://homeassistant.local:8123").rstrip("/")
                        token = _first(form, "ha_token")
                        state["access"] = {"timezone": timezone, "url": url, "token": token, "username": _first(form, "username")}
                        try:
                            states = fetch_states(url, token, user_agent=f"CURNT/{VERSION}")
                            state["ha_status"] = f"verbunden · {len(states)} Entitäten"
                        except Exception:
                            state["ha_status"] = "nicht verbunden – später korrigierbar"
            elif step == 4:
                if core:
                    raise ValueError("Core benötigt keine Modul-Konfiguration.")
                if str(state.get("multi_role", "master")) != "satellite" and str(state.get("installation_profile", "home_assistant")) == "meshcore":
                    from curnt.integrations.bluetooth import BluetoothManager
                    manager = BluetoothManager(CONFIG_PATH.parent)
                    action = _first(form, "setup_mesh_action", "").strip().lower()
                    pair_address = _first(form, "setup_mesh_pair_address", "").strip()
                    if pair_address:
                        action = "pair"
                    if action == "scan":
                        state["mesh_scan"] = [item.__dict__ for item in manager.scan(15)]
                        save_setup_state(state)
                        self.send_html(render_setup_wizard(4))
                        return
                    if action == "pair":
                        item = manager.connect(pair_address, "", "123456")
                        if item.protocol != "meshcore":
                            raise ValueError("Das gekoppelte Gerät wurde nicht als MeshCore-Companion erkannt.")
                        state["mesh_companion_id"] = item.companion_id
                        state["mesh_scan"] = []
                    state["modules"] = ["meshcoretastic"]
                else:
                    allowed = {module_id for module_id, _, _ in MODULES}
                    state["modules"] = [value for value in form.get("module", []) if value in allowed]
            elif step == 5:
                # The first-run wizard intentionally starts with Overview. Display
                # policy and presentation details belong to the normal web UI.
                state["display"] = {"mode": "overview", "refresh_interval_seconds": panel_default_refresh_seconds(str(dict(state.get("hardware", {})).get("panel", "waveshare_7in5_v2")))}
                # Generation 2 has exactly one setup persistence path.
                # write_setup_configuration() validates the materialized form and
                # partitions it into GlobalConfig, node.json, cluster.json and
                # displays/<device_id>.json. Never reconstruct node/display state
                # afterwards from the global-only config.toml.
                write_setup_configuration(state)
                hardware_ready = CONFIG_PATH.with_name("hardware_ready")
                hardware_ready.touch(exist_ok=True); os.chmod(hardware_ready, 0o600)
                SETUP_COMPLETE_PATH.write_text("complete\n", encoding="utf-8"); os.chmod(SETUP_COMPLETE_PATH, 0o600)
                SETUP_STATE_PATH.unlink(missing_ok=True)
                request_path = CONFIG_PATH.with_name("apply_request")
                request_path.write_text(str(time.time()), encoding="utf-8"); os.chmod(request_path, 0o600)
                session_id, _ = SESSIONS.create(str(dict(state.get("access", {})).get("username", "curnt")))
                target_page = "system" if core or str(state.get("multi_role", "master")) == "satellite" else "display"
                self.send_html(render_restarting(target_page), cookie=f"{SESSION_COOKIE}={session_id}; Path=/; HttpOnly; SameSite=Strict")
                return
            if core:
                state["core_step"] = step
            save_setup_state(state)
            next_step = 5 if step == 3 and str(state.get("multi_role", "master")) == "satellite" else min(5, step + 1)
            if core:
                next_step = {1: 3, 3: 5}.get(step, next_step)
            self.send_html(render_setup_wizard(next_step))
        except Exception as error:
            try:
                save_setup_state(locals().get("state", load_setup_state()))
            except Exception:
                pass
            self.send_html(render_setup_wizard(locals().get("step", 1), str(error)), 400)
        return
    if self.path == "/setup-account":
        self.send_html("Die initiale Kontoanlage ist ausschließlich über die lokale Konsole erlaubt.", 403)
        return
    if self.path == "/login":
        client_key = str(self.client_address[0] if self.client_address else "unknown")
        allowed, retry_after = _ws.LOGIN_LIMITER.allowed(client_key)
        if not allowed:
            self.send_html(render_login(f"Zu viele fehlgeschlagene Anmeldungen. Bitte in {retry_after} Sekunden erneut versuchen."), 429)
            return
        auth = load_auth(AUTH_PATH)
        username = _first(form, "username")
        if not hmac.compare_digest(username, auth.get("username", "")) or not verify_password(_first(form, "password"), auth.get("password_hash", "")):
            _ws.LOGIN_LIMITER.failed(client_key)
            self.send_html(render_login("Benutzername oder Passwort ist falsch."), 401)
            return
        _ws.LOGIN_LIMITER.succeeded(client_key)
        session_id, _ = SESSIONS.create(username)
        self.redirect("/", cookie=f"{SESSION_COOKIE}={session_id}; Path=/; HttpOnly; SameSite=Strict")
        return
    raise RuntimeError("POST route not handled by handle_public_post: " + self.path)
