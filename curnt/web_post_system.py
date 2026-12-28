from __future__ import annotations
from curnt.edition import is_core
import secrets
import hashlib
from curnt import web_setup as _ws
from curnt.gen2.capabilities import NodeCapabilities
from curnt.web_multi import discovery_payload, status_payload, probe_devices, pair_node, remove_node, open_pairing_window
from curnt.backup import create_backup, restore_backup, BackupError, MAX_BACKUP_BYTES
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.transport import Authority, MasterNodeClient, TransportUnavailable
from curnt.gen2.config_partition import display_config_from_effective as _display_config_from_current, global_toml_only
from curnt.gen2.state import NodeHardware, hardware_from_config
from curnt.configuration.hardware import node_hardware_gpio_conflicts
from curnt.web_node_hardware import node_hardware_from_web_form
from curnt.web_context import device_context, devices as web_devices, store_for, save_display_config, ensure_local
from curnt.web_http import WebHTTPMixin
from curnt.web_custom_module_config import build_custom_module_config
AUTH_PATH, BaseHTTPRequestHandler, CONFIG_PATH, HA_PAGE_STATUS = _ws.AUTH_PATH, _ws.BaseHTTPRequestHandler, _ws.CONFIG_PATH, _ws.HA_PAGE_STATUS
MODULES, MODULE_REGISTRY_PATH, CLUSTER_PATH = _ws.MODULES, _ws.MODULE_REGISTRY_PATH, _ws.CLUSTER_PATH
ModuleRegistry, Path = _ws.ModuleRegistry, _ws.Path
SESSIONS, SESSION_COOKIE, VERSION = _ws.SESSIONS, _ws.SESSION_COOKIE, _ws.VERSION
SETUP_COMPLETE_PATH, SETUP_STATE_PATH = _ws.SETUP_COMPLETE_PATH, _ws.SETUP_STATE_PATH
_first = _ws._first
_browser_display_preview = _ws._browser_display_preview
analyze_states, analyze_transport_states = _ws.analyze_states, _ws.analyze_transport_states
validate_entity_reference = _ws.validate_entity_reference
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

from curnt.config_transaction import rollback_files, snapshot_versions, assert_versions_unchanged
from curnt.web_atomic_text import write_if_changed
from curnt.web_global_preflight import prepare_global_text
from curnt.web_entity_scope import entity_fields_for_scopes, validate_warning_entities
from curnt.web_save_authority import may_update_module_switch, may_update_device_identity
from curnt.web_save_authority_extra import may_write_display_config
from curnt.web_save import merge_scopes as _merge_scopes, parse_scopes as _parse_scopes, validate_module_scopes
from curnt.display.refresh import configured_refresh_seconds

def _run_local_test_request(action: str, *, payload: dict | None = None, timeout: float = 25.0) -> dict:
    request_path = CONFIG_PATH.with_name("test_request.json")
    ack_path = CONFIG_PATH.with_name("test_request_ack.json")
    request_id = f"web:{time.time_ns()}"
    request = {"action": str(action), "request_id": request_id}
    if isinstance(payload, dict):
        request.update(payload)
    payload = json.dumps(request, ensure_ascii=False)
    fd, temporary = tempfile.mkstemp(dir=request_path.parent, prefix=".test-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(payload)
    os.chmod(temporary, 0o600)
    os.replace(temporary, request_path)
    deadline = time.monotonic() + max(1.0, float(timeout))
    while time.monotonic() < deadline:
        try:
            value = json.loads(ack_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            value = {}
        if str(value.get("request_id", "")) == request_id:
            if not bool(value.get("applied", False)):
                raise ValueError(str(value.get("error", "Hardwaretest wurde nicht bestätigt.")))
            return dict(value.get("result", {})) if isinstance(value.get("result", {}), dict) else {}
        time.sleep(0.1)
    raise ValueError(f"Aktion {action} wurde innerhalb des Zeitlimits nicht bestätigt.")


def _run_local_hardware_test(action: str, *, timeout: float = 25.0) -> dict:
    return _run_local_test_request(action, timeout=timeout)


def handle_system_post(self, form, session) -> None:
    if self.path.startswith("/meshcore/"):
        self.send_error(404); return
    if self.path in {"/bluetooth/scan", "/meshcore/channels", "/meshcore/send", "/meshcore/options", "/meshcore/send-options", "/meshcore/channel/add", "/meshcore/channel/remove", "/meshcore/chat/delete", "/meshcore/contacts/refresh", "/bluetooth/enable", "/bluetooth/connect", "/bluetooth/reconnect", "/bluetooth/disconnect", "/bluetooth/remove"}:
        store = store_for(CONFIG_PATH)
        if store.local_role() not in {"active", "standalone"}:
            raise ValueError("Bluetooth-Companions werden ausschließlich am aktiven Master verwaltet.")
        from curnt.integrations.bluetooth import BluetoothManager
        manager = BluetoothManager(CONFIG_PATH.parent)
        if self.path == "/bluetooth/scan":
            found = manager.scan(15)
            self.send_json({"ok": True, "adapter": manager.adapter_state(), "devices": [item.__dict__ for item in found]})
            return
        if self.path == "/meshcore/options":
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            app_store=MeshMessageStore(CONFIG_PATH.parent)
            app_store.set_retention(_first(form, "channel_retention", "3months").strip())
            app_store.set_global_send_defaults(_first(form, "send_scope", "").strip(), int(_first(form, "path_hash_size", "1") or 1))
            self.redirect("/?page=apps")
            return
        if self.path == "/meshcore/send-options":
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            kind=_first(form,"kind","").strip(); target=_first(form,"target","").strip().lower()
            inherit=_first(form,"inherit","") == "on"
            MeshMessageStore(CONFIG_PATH.parent).set_conversation_send_settings(kind,target,inherit=inherit,scope=_first(form,"send_scope","").strip(),path_hash_size=int(_first(form,"path_hash_size","1") or 1))
            self.redirect("/?page=apps&mesh_thread="+urllib.parse.quote(("channel:"+target) if kind=="channel" else "direct",safe=""))
            return
        if self.path == "/meshcore/chat/delete":
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            kind=_first(form,"kind","").strip().lower(); target=_first(form,"target","").strip().lower()
            if kind not in {"channel","direct"} or not target:
                raise ValueError("Ungültiger MeshCore-Chat.")
            MeshMessageStore(CONFIG_PATH.parent).delete_conversation(kind,target)
            # History deletion is local only: Companion contact/channel and the
            # conversation's send/light settings remain untouched.
            self.redirect("/?page=apps")
            return
        if self.path == "/meshcore/send":
            base = read_private()
            _, effective = device_context(CONFIG_PATH, base, None)
            cfg = dict(dict(effective.get("modules", {})).get("meshcoretastic", {}))
            kind = _first(form, "kind", "").strip()
            target = _first(form, "target", "").strip().lower()
            text_value = _first(form, "message", "").strip()
            if kind not in {"channel", "direct"}:
                raise ValueError("Unbekanntes MeshCore-Ziel.")
            if not text_value:
                raise ValueError("Nachricht ist leer.")
            if kind == "direct":
                byte_limit = 160
            else:
                try:
                    mesh_state = json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                except Exception:
                    mesh_state = {}
                device = dict(mesh_state.get("device", {}) or {})
                own_name = str(device.get("adv_name") or device.get("name") or "").strip()
                if not own_name:
                    raise ValueError("Companion-Name ist noch nicht bekannt. Bitte MeshCore zuerst einmal abrufen.")
                byte_limit = max(0, 160 - len(own_name.encode("utf-8")) - 2)
            if len(text_value.encode("utf-8")) > byte_limit:
                raise ValueError(f"MeshCore-Nachricht ist zu lang ({len(text_value.encode('utf-8'))}/{byte_limit} Byte).")
            from datetime import datetime, timezone
            from curnt.modules.meshcoretastic.models import MeshMessage
            from curnt.modules.meshcoretastic.store import MeshMessageStore
            store_messages = MeshMessageStore(CONFIG_PATH.parent)
            send_context = store_messages.conversation_send_settings(kind, target)
            now = datetime.now(timezone.utc)
            channel_name = ""; recipient = ""
            if kind == "channel":
                try:
                    channel_state = json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                except Exception:
                    channel_state = {}
                from curnt.modules.meshcoretastic.channels import channel_key
                current_channel = next((x for x in channel_state.get("channels", []) if isinstance(x, dict) and str(x.get("key") or channel_key(x.get("name"), x.get("secret"))) == target), None)
                if current_channel is None:
                    raise ValueError("Channel ist auf dem Companion nicht mehr vorhanden.")
                channel_name = str(current_channel.get("name") or target)
                channel_index = int(current_channel.get("index", current_channel.get("id", -1)))
            else:
                # The conversation already carries the stable MeshCore public-key
                # prefix.  Do not require a live BLE contact-list lookup merely
                # because the user pressed Send.
                from curnt.modules.meshcoretastic.contacts import is_full_public_key, resolve_contact
                contact_public_key=""
                for old in reversed(store_messages.page("direct", target, limit=100)):
                    pdata=dict(old.protocol_data or {})
                    candidate=str(pdata.get("recipient") or (old.sender if not pdata.get("outgoing") else "") or "").strip()
                    key=str(pdata.get("contact_public_key","") or "").strip().lower()
                    if candidate and not recipient: recipient=candidate
                    if is_full_public_key(key) and key.startswith(target): contact_public_key=key; break
                if not contact_public_key:
                    try:
                        state=json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
                    except Exception:
                        state={}
                    resolved=resolve_contact(state.get("contacts",[]), target)
                    if is_full_public_key(resolved.get("public_key","")):
                        contact_public_key=str(resolved.get("public_key","")).lower()
                        recipient=str(resolved.get("name") or recipient or target)
                recipient = recipient or target
            mid = "meshcore:out:" + hashlib.sha256(f"{now.timestamp()}|{kind}|{target}|{text_value}".encode()).hexdigest()[:32]
            store_messages.append(MeshMessage(
                mid, "meshcore-ble", kind, "Ich", text_value, now,
                channel_id=target if kind == "channel" else "", channel_name=channel_name, channel_index=channel_index if kind == "channel" else None,
                protocol_data={
                    "outgoing": True, "recipient": recipient,
                    "contact_prefix": target if kind == "direct" else "",
                    "contact_public_key": contact_public_key if kind == "direct" else "",
                    "delivery_status": "pending", "send_attempts": 0, "attempt_counter_version": 2,
                    "channel_key": target if kind == "channel" else "", "channel_index": channel_index if kind == "channel" else None,
                    "send_scope": str(send_context.get("scope", "") or ""),
                    "path_hash_size": int(send_context.get("path_hash_size", 1) or 1),
                }, received_at=now,
            ))
            # The web process never opens BLE itself. Signal the runtime that an
            # outbox item exists so its *next* short BLE session need not wait for
            # the normal receive interval.
            try:
                (CONFIG_PATH.parent / "meshcoretastic_outbox.wake").touch()
            except OSError:
                pass
            if str(self.headers.get("X-CURNT-MeshCore", "")) == "1":
                self.send_json({"ok": True, "message_id": mid, "kind": kind, "target": target})
            else:
                self.redirect("/?page=apps&mesh_queued=1&mesh_thread=" + urllib.parse.quote(("channel:" + target) if kind == "channel" else "direct", safe=""))
            return
        if self.path == "/meshcore/channel/add":
            name=_first(form,"channel_name","").strip()
            channel_type=_first(form,"channel_type","hashtag").strip().lower()
            secret=_first(form,"channel_secret","").strip().lower()
            if not name or len(name.encode("utf-8")) > 32:
                raise ValueError("Channel-Name fehlt oder ist länger als 32 Byte.")
            if channel_type == "hashtag":
                # MeshCore hashtag channels use the first 16 bytes of SHA-256
                # over the canonical #name. No user-managed secret is needed.
                canonical = "#" + name.lstrip("#")
                secret = hashlib.sha256(canonical.encode("utf-8")).digest()[:16].hex()
                name = canonical
            elif channel_type == "private":
                if len(secret) != 32 or any(ch not in "0123456789abcdef" for ch in secret):
                    raise ValueError("Für einen privaten Channel werden genau 32 Hex-Zeichen als Secret benötigt.")
            else:
                raise ValueError("Unbekannter Channel-Typ.")
            try:
                state=json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
            except Exception:
                state={}
            used={int(x.get("index",x.get("id",-1))) for x in state.get("channels",[]) if isinstance(x,dict) and str(x.get("index",x.get("id",""))).isdigit()}
            # Pending management operations reserve their slot immediately too.
            # Otherwise two quick additions can target the same Companion slot.
            try:
                pending_ops=json.loads((CONFIG_PATH.parent / "meshcoretastic_management.json").read_text(encoding="utf-8"))
            except Exception:
                pending_ops=[]
            used.update(int(x.get("index")) for x in pending_ops if isinstance(x,dict) and int(x.get("schema_version",0) or 0)==2 and str(x.get("op",""))=="set_channel" and str(x.get("index","")).isdigit())
            slot=next((idx for idx in range(1,8) if idx not in used),None)
            if slot is None:
                raise ValueError("Es ist kein freier privater Channel-Slot (1–7) verfügbar.")
            from curnt.atomic_io import atomic_write_json
            op_path=CONFIG_PATH.parent / "meshcoretastic_management.json"
            try:
                queued=json.loads(op_path.read_text(encoding="utf-8"))
                if not isinstance(queued,list): queued=[]
            except Exception:
                queued=[]
            queued=[x for x in queued if isinstance(x,dict) and int(x.get("schema_version",0) or 0)==2]
            queued.append({"schema_version":2,"id":f"channel:{time.time_ns()}","op":"set_channel","index":slot,"name":name,"secret":secret,"created_at":time.time()})
            atomic_write_json(op_path,queued,mode=0o600,preserve_owner=True)
            try: (CONFIG_PATH.parent / "meshcoretastic_outbox.wake").touch()
            except OSError: pass
            self.redirect("/?page=apps&mesh_channel_queued=1&mesh_thread="+urllib.parse.quote("channel:"+str(slot),safe=""))
            return
        if self.path == "/meshcore/channel/remove":
            channel_target = _first(form, "channel_id", "").strip().lower()
            from curnt.modules.meshcoretastic.channels import channel_key, channel_slot
            try:
                channel_state=json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
            except Exception:
                channel_state={}
            channels=[x for x in channel_state.get("channels",[]) if isinstance(x,dict)]
            if channel_target == "hashtag:public":
                raise ValueError("Der öffentliche Channel kann nicht entfernt werden.")
            slot=channel_slot(channels, channel_target)
            if slot is None or slot < 1 or slot > 31:
                raise ValueError("Channel ist auf dem Companion nicht mehr vorhanden.")
            from curnt.atomic_io import atomic_write_json
            op_path = CONFIG_PATH.parent / "meshcoretastic_management.json"
            try:
                queued = json.loads(op_path.read_text(encoding="utf-8"))
                if not isinstance(queued, list): queued = []
            except Exception:
                queued = []
            # One pending operation owns a slot. Replacing it is deterministic
            # and avoids a later stale add resurrecting a channel after delete.
            queued = [x for x in queued if not (isinstance(x, dict) and str(x.get("index", "")) == str(slot))]
            queued.append({"schema_version": 2, "id": f"channel-delete:{time.time_ns()}", "op": "delete_channel", "index": slot, "created_at": time.time()})
            atomic_write_json(op_path, queued, mode=0o600, preserve_owner=True)
            try: (CONFIG_PATH.parent / "meshcoretastic_outbox.wake").touch()
            except OSError: pass
            self.redirect("/?page=apps&mesh_channel_delete_queued=1")
            return
        if self.path == "/meshcore/contacts/refresh":
            companion_id = _first(form, "companion_id", "").strip()
            paired = [x for x in manager.status() if x.paired and x.enabled]
            item = next((x for x in paired if x.companion_id == companion_id), None) if companion_id else (paired[0] if len(paired) == 1 else None)
            if item is None:
                raise ValueError("Bitte zuerst einen gekoppelten MeshCore-Companion auswählen.")
            from curnt.modules.meshcoretastic.backend import MeshCorePoller
            from curnt.atomic_io import atomic_write_json
            contacts = MeshCorePoller(item.address).discover_contacts()
            state_path = CONFIG_PATH.parent / "meshcoretastic_state.json"
            try:
                mesh_state=json.loads(state_path.read_text(encoding="utf-8"))
                if not isinstance(mesh_state,dict): mesh_state={}
            except Exception:
                mesh_state={}
            mesh_state["contacts"]=contacts
            atomic_write_json(state_path,mesh_state,mode=0o600,preserve_owner=True)
            self.redirect("/?page=apps&mesh_contacts_refreshed=1")
            return
        if self.path == "/meshcore/channels":
            companion_id = _first(form, "companion_id", "").strip()
            paired = [x for x in manager.status() if x.paired and x.enabled]
            item = next((x for x in paired if x.companion_id == companion_id), None) if companion_id else (paired[0] if len(paired) == 1 else None)
            if item is None:
                raise ValueError("Bitte zuerst einen gekoppelten MeshCore-Companion auswählen.")
            from curnt.modules.meshcoretastic.backend import MeshCorePoller
            from curnt.atomic_io import atomic_write_json
            result = MeshCorePoller(item.address).discover_channels()
            # One central discovered-state truth feeds both the MeshCore app and
            # the Display module drawer. A manual refresh therefore survives a
            # page reload instead of existing only in this HTTP response.
            state_path = CONFIG_PATH.parent / "meshcoretastic_state.json"
            try:
                mesh_state = json.loads(state_path.read_text(encoding="utf-8"))
                if not isinstance(mesh_state, dict): mesh_state = {}
            except Exception:
                mesh_state = {}
            if not bool(result.get("channels_ok", False)):
                raise RuntimeError("MeshCore-Channel-Snapshot ist unvollständig; vorhandener Channel-Stand bleibt erhalten.")
            mesh_state["channels"] = list(result.get("channels", []))
            mesh_state["device"] = dict(result.get("device", {}))
            # Contacts are an independent snapshot. A failed contact read must not
            # erase the last-known-good cache while refreshing channels.
            if bool(result.get("contacts_ok", False)):
                mesh_state["contacts"] = list(result.get("contacts", []))
            atomic_write_json(state_path, mesh_state, mode=0o600, preserve_owner=True)
            self.send_json({"ok": True, "channels": result.get("channels", []), "device": result.get("device", {}), "contacts": mesh_state.get("contacts", [])})
            return
        if self.path == "/bluetooth/enable":
            self.send_json({"ok": True, "adapter": manager.enable()})
            return
        if self.path == "/bluetooth/connect":
            item = manager.connect(_first(form, "address", ""), _first(form, "name", ""), _first(form, "pin", ""))
            self.send_json({"ok": True, "device": item.__dict__})
            return
        companion_id = _first(form, "companion_id", "").strip()
        if not companion_id:
            raise ValueError("Companion-ID fehlt.")
        if self.path == "/bluetooth/reconnect":
            item = next((x for x in manager.status() if x.companion_id == companion_id), None)
            if item is None:
                raise ValueError("Bluetooth-Companion ist nicht mehr gespeichert.")
            from dataclasses import replace
            item = replace(item, connected=False, enabled=True)
            manager.store.upsert(item)
            self.send_json({"ok": True, "device": item.__dict__, "requested": "enabled"})
            return
        if self.path == "/bluetooth/remove":
            manager.disconnect(companion_id, remove_pairing=True)
        else:
            manager.disconnect(companion_id, pause=True)
        self.send_json({"ok": True})
        return
    if self.path == "/logout":
        from curnt.master_update_status import revoke_resume
        revoke_resume(CONFIG_PATH.parent, self.session_id())
        SESSIONS.delete(self.session_id())
        self.redirect("/", cookie=f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
        return
    if self.path == "/lighting/control":
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
            raise ValueError("Das dauerhafte Grundlicht wird am aktiven Master gesteuert.")
        base_data = read_private()
        selected, context_data = device_context(CONFIG_PATH, base_data, _first(form, "current_device_id", ""))
        caps = NodeCapabilities.from_raw(selected.capabilities).lighting
        if not caps.present:
            raise ValueError("Für dieses CURNT ist keine Beleuchtung eingerichtet.")
        on = _first(form, "light_on", "0") == "1"
        raw_brightness = _first(form, "brightness", "")
        brightness = None
        if raw_brightness:
            brightness = max(1.0, min(100.0, float(raw_brightness)))
        request = {
            "type": "web_action", "event_id": f"web-light:{time.time_ns()}",
            "device_id": selected.device_id, "action": "light_control",
            "on": on, "brightness": brightness, "timestamp": int(time.time()),
        }
        queue = CONFIG_PATH.with_name("master_events.jsonl")
        queue.parent.mkdir(parents=True, exist_ok=True)
        import fcntl
        lock = queue.with_name(queue.name + ".lock")
        with lock.open("a+", encoding="utf-8") as lock_handle:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
            with queue.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(request, ensure_ascii=False, separators=(",", ":")) + "\n")
                handle.flush(); os.fsync(handle.fileno())
            os.chmod(queue, 0o600)
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        self.send_json({"ok": True, "on": on, "brightness": brightness})
        return
    if self.path == "/system/update-token":
        from curnt.atomic_io import atomic_write_text
        from curnt.update_release import token_path
        store = store_for(CONFIG_PATH)
        if store.local_role() not in {"active", "standalone"}:
            raise ValueError("Der GitHub-Zugang wird am aktiven Master eingerichtet.")
        token = _first(form, "github_update_token", "").strip()
        path = token_path(CONFIG_PATH)
        if _first(form, "remove_token", "") == "1":
            path.unlink(missing_ok=True)
            CONFIG_PATH.with_name("update_available.json").unlink(missing_ok=True)
            self.action_redirect("GitHub-Zugang wurde entfernt.", page="system", device=_first(form, "current_device_id", ""))
            return
        if is_core():
            raise ValueError("Für öffentliche Core-Releases ist kein GitHub-Token erforderlich.")
        if not token:
            raise ValueError("Bitte einen GitHub-Token eingeben.")
        atomic_write_text(path, token + "\n", mode=0o600, preserve_owner=True)
        CONFIG_PATH.with_name("update_available.json").unlink(missing_ok=True)
        self.action_redirect("GitHub-Zugang wurde gespeichert. Der Token wird nicht wieder angezeigt.", page="system", device=_first(form, "current_device_id", ""))
        return
    if self.path == "/system/update-check":
        from curnt.update_release import latest_release, load_token
        store = store_for(CONFIG_PATH)
        if store.local_role() not in {"active", "standalone"}:
            raise ValueError("CURNT-Updates werden am aktiven Master installiert.")
        try:
            token = "" if is_core() else load_token(CONFIG_PATH)
            if not token and not is_core():
                raise ValueError("GitHub-Zugang ist nicht eingerichtet.")
            release = latest_release(token=token)
            cache = CONFIG_PATH.with_name("update_available.json")
            cache.write_text(json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            os.chmod(cache, 0o600)
            if release["newer"]:
                message = f"CURNT {release['version']} ist als Stable-Update verfügbar."
            else:
                message = f"CURNT {VERSION} ist aktuell."
            self.action_redirect(message, page="system", device=_first(form, "current_device_id", ""))
        except Exception as error:
            self.action_redirect(f"Updateprüfung fehlgeschlagen: {error}", page="system", device=_first(form, "current_device_id", ""), kind="error")
        return
    if self.path == "/system/update-install":
        store = store_for(CONFIG_PATH)
        if store.local_role() not in {"active", "standalone"}:
            raise ValueError("CURNT-Updates werden am aktiven Master installiert.")
        from curnt.master_update_status import queue
        from curnt.web_master_update import render_update
        request = queue(CONFIG_PATH.parent, cookie=self.session_id(), session=session,
                        auth_path=AUTH_PATH, device=_first(form, "current_device_id", ""))
        self.send_html(render_update(request, _ws._ui_language()))
        return
    if self.path == "/system/reboot":
        base_data = read_private()
        store = store_for(CONFIG_PATH)
        identity, _, _, _ = ensure_local(store, base_data)
        requested = _first(form, "current_device_id", identity.device_id) or identity.device_id
        selected, _ = device_context(CONFIG_PATH, base_data, requested)
        request_token = f"web-reboot:{time.time_ns()}"
        if selected.local:
            marker = CONFIG_PATH.with_name("reboot_request")
            marker.write_text(request_token + "\n", encoding="utf-8")
            os.chmod(marker, 0o600)
            self.send_html(render_restarting("system", selected.device_id))
            return
        cluster = store.load_cluster()
        if cluster is None or cluster.active_master_id != identity.device_id:
            raise ValueError("Nur der aktive Master kann ein anderes CURNT neu starten.")
        member = cluster.members.get(selected.device_id)
        if member is None or not member.secret or member.reachable == "unreachable":
            raise ValueError("Das ausgewählte CURNT ist nicht erreichbar.")
        client = MasterNodeClient(Authority(cluster.cluster_id, cluster.active_master_id, cluster.master_epoch), timeout=3.0)
        client.action(member, "reboot", {"request_token": request_token})
        self.action_redirect(
            f"Neustart für {selected.name} wurde angefordert. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar.",
            page="system", device=selected.device_id,
        )
        return
    if self.path == "/reload":
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
            self.action_redirect("Home Assistant wird am aktiven Master geprüft und konfiguriert.", page="system", kind="error")
            return
        try:
            states = home_assistant_states()
            save_ha_entity_cache(states)
            HA_PAGE_STATUS["connected"] = True
            message = f"Home Assistant verbunden. {len(simple_entities(states))} Entitäten erkannt."
        except Exception as error:
            HA_PAGE_STATUS["connected"] = False
            message = f"Home-Assistant-Verbindung fehlgeschlagen: {error}"
        self.action_redirect(message, kind="error" if not HA_PAGE_STATUS.get("connected", False) else "info")
        return
    if self.path == "/diagnostics/events-clear":
        from curnt.diagnostic_events import clear_events
        clear_events()
        self.action_redirect("Diagnose-Ereignisse wurden gelöscht.", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""))
        return
    if self.path == '/system/rooms':
        if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
            self.action_redirect('Nur auf dem Master verfügbar.',page='system',kind='error');return
        from curnt.services.room_control import configure_room_identity
        try:
            if _first(form,'speaker_edit','')=='1' or _first(form,'speaker_delete','')=='1':
                from curnt.services import unified_audio as ua
                args=(CONFIG_PATH.parent/'tufty_music.json',_first(form,'speaker_id',''))
                self._curnt_speaker_id=_first(form,'speaker_id','')
                self._curnt_speaker_add=not self._curnt_speaker_id
                kwargs={'expected':_first(form,'speaker_revision',''),'ha_states':_ws.load_ha_entity_cache()[0]}
                if _first(form,'speaker_delete','')=='1':ua.delete_speaker(*args,**kwargs)
                else:
                    if any('speaker_route_'+r not in form for r in ua.ROLES if r!='alexa'):raise ValueError('Unvollständige Lautsprechereinstellungen – bitte aktualisieren')
                    if 'speaker_power_entity' in form:
                        kwargs.update(power_entity=_first(form,'speaker_power_entity',''),power_timeout=_first(form,'speaker_power_timeout',''))
                    self._curnt_speaker_id=ua.save_speaker(*args,_first(form,'speaker_name',''),{r:_first(form,'speaker_route_'+r,'') for r in ua.ROLES if 'speaker_route_'+r in form},**kwargs)
                self.action_redirect('Lautsprecher gespeichert.',page='speakers',kind='success');return
            elif _first(form,'speaker_merge','')=='1':
                from curnt.services.unified_audio import merge
                merge(CONFIG_PATH.parent/'tufty_music.json',_first(form,'speaker_primary',''),_first(form,'speaker_secondary',''),ha_states=_ws.load_ha_entity_cache()[0])
                self.action_redirect('Lautsprecher zusammengeführt.',page='speakers',kind='success');return
            elif _first(form,'room_speaker_present','')=='1' and 'room_settings' not in form:
                from curnt.services.unified_audio import save_room
                save_room(CONFIG_PATH.parent/'tufty_music.json',_first(form,'room_id',''),_first(form,'room_speaker_id',''),ha_states=_ws.load_ha_entity_cache()[0])
            elif _first(form,'room_settings','')=='import':
                from curnt.services.room_control import import_areas,catalog
                from curnt.web_setup_cache import load_ha_area_cache
                areas={v['area']:v.get('area_name') or v['area'] for v in catalog(_ws.load_ha_entity_cache()[0]).values() if v['area']}
                areas.update(load_ha_area_cache() or {})
                count=import_areas(CONFIG_PATH.parent/'tufty_music.json',form.get('area_ids',[]),areas)
                self.action_redirect(f'{count} Räume übernommen.',page='rooms',kind='success');return
            elif 'room_settings' in form:
                from curnt.services.room_control import configure
                configure(CONFIG_PATH.parent/'tufty_music.json',None,form,ha_states=(_ws.load_ha_entity_cache()[0] if _first(form,'room_settings','') in ('add','save') else ()))
            elif _first(form,'room_targets_present','')=='1':
                from curnt.services.room_targets import save,PROVIDERS
                save(CONFIG_PATH.parent/'tufty_music.json',None if _first(form,'room_keep_name','')=='1' else _first(form,'room_name',''),_first(form,'room_id',''),{p:'__keep_legacy__' if _first(form,'room_keep_'+p,'')=='1' else _first(form,'room_target_'+p,'__keep_legacy__') for p in PROVIDERS},_first(form,'room_music_priority','spotify_direct'))
            else:configure_room_identity(CONFIG_PATH.parent/'tufty_music.json',_first(form,'room_name',''),_first(form,'room_id',''))
            self.action_redirect('Raum gespeichert.',page='rooms',kind='success')
        except ValueError as exc:
            self.action_redirect(str(exc),page='speakers' if any(_first(form,k,'')=='1' for k in ('speaker_merge','speaker_edit','speaker_delete')) else 'rooms',kind='error')
        return
    if self.path == '/system/nfc-assignments':
        if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
            self.action_redirect('Nur auf dem Master verfügbar.',page='system',kind='error');return
        from curnt.services.nfc_tags import known, configure_global, configure_catalogue, configure_retention
        if _first(form,'nfc_retention_present','')=='1':
            try:
                configure_retention(CONFIG_PATH.parent/'tufty_music.json',
                    _first(form,'nfc_retention_enabled','')=='1',_first(form,'nfc_retention_minutes',''))
                self.action_redirect('NFC-Zuordnungen gespeichert.',page='rooms',kind='success')
            except ValueError as exc:
                self.action_redirect(str(exc),page='rooms',kind='error')
            return
        from curnt.services.badgeware import load
        data=load(CONFIG_PATH.parent/'tufty_music.json')
        assignments={}
        targets={}
        for uid in known(data):
            value=_first(form,'nfc_room_'+uid,'')
            if value: assignments[uid]=value
        for rid in (data.get('room_control_rooms') or {}):
            value=_first(form,'nfc_source_'+rid,'')
            if value: targets[rid]=value
        try:
            if _first(form, 'nfc_catalogue_present', '') == '1':
                visible=form.get('nfc_tag_uid', [])
                if isinstance(visible,str): visible=[visible]
                visible=list(visible)
                configure_catalogue(
                    CONFIG_PATH.parent/'tufty_music.json', visible,
                    {uid:_first(form,'nfc_name_'+uid,'') for uid in visible},
                    {uid:_first(form,'nfc_room_'+uid,'') for uid in visible},
                    ({uid:_first(form,'nfc_music_'+uid,'') for uid in visible}
                     if _first(form,'nfc_tag_music_present','')=='1'
                     else {rid:_first(form,'nfc_source_'+rid,'') for rid in (data.get('room_control_rooms') or {})}),
                    new_uid=_first(form,'nfc_new_uid',''),
                    new_name=_first(form,'nfc_new_name',''),
                    new_room=_first(form,'nfc_new_room',''),
                    new_music=_first(form,'nfc_new_music',''),
                    speakers=({uid:_first(form,'nfc_speaker_'+uid,'') for uid in visible}
                              if _first(form,'nfc_speakers_present','')=='1' else None),
                    new_speaker=_first(form,'nfc_new_speaker',''),
                    remove_uid=_first(form,'nfc_remove_uid',''),
                )
            else:
                # Older open browser tabs keep the previous save contract.
                configure_global(CONFIG_PATH.parent/'tufty_music.json',assignments,targets)
            self.action_redirect('NFC-Zuordnungen gespeichert.',page='rooms',kind='success')
        except ValueError as exc:
            self.action_redirect(str(exc),page='rooms',kind='error')
        return
    if self.path == '/system/nfc-tag':
        if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
            self.action_redirect('Nur auf dem Master verfügbar.',page='system',kind='error');return
        from curnt.services.nfc_tags import set_name
        try:
            set_name(CONFIG_PATH.parent/'tufty_music.json',_first(form,'nfc_uid'),_first(form,'nfc_name'),remove=_first(form,'nfc_action')=='remove')
            self.action_redirect('NFC-Tag gespeichert.',page='rooms',kind='success')
        except ValueError as exc:
            self.action_redirect(str(exc),page='rooms',kind='error')
        return
    if self.path == "/diagnostics/restore":
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
            self.action_redirect("Backup und Wiederherstellung werden am Master verwaltet.", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""), kind="error")
            return
        try:
            encoded = _first(form, "backup_data")
            if not encoded:
                raise BackupError("Bitte eine CURNT-Backup-ZIP auswählen.")
            payload = base64.b64decode(encoded, validate=True)
            if len(payload) > MAX_BACKUP_BYTES:
                raise BackupError("Backup-Datei ist zu groß.")
            manifest = restore_backup(payload, CONFIG_PATH.parent)
            request_path = CONFIG_PATH.with_name("apply_request")
            request_path.write_text(str(time.time()), encoding="utf-8")
            os.chmod(request_path, 0o600)
            message = f"Backup aus CURNT {manifest.get('curnt_version','?')} wurde wiederhergestellt. CURNT übernimmt die Konfiguration neu."
            self.action_redirect(message, page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""))
        except Exception as error:
            self.action_redirect(f"Backup konnte nicht wiederhergestellt werden: {error}", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""), kind="error")
        return
    if self.path == "/diagnostics/reload":
        if _first(form,'speaker_socket_choices','')=='1':
            if store_for(CONFIG_PATH).local_role() not in {'active','standalone'}:
                self.send_json({'error':'Only available on the master'},403);return
            try:
                from curnt.services.speaker_power import switch_options
                states=home_assistant_states();save_ha_entity_cache(states)
                self.send_json({'sockets':switch_options(states)})
            except Exception:
                self.send_json({'error':'Home Assistant unavailable'},503)
            return
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
            self.action_redirect("Home Assistant wird am Master geprüft und konfiguriert.", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""), kind="error")
            return
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                states = home_assistant_states()
                save_ha_entity_cache(states)
                count = len(simple_entities(states))
                HA_PAGE_STATUS["connected"] = True
                message = f"Home Assistant verbunden. {count} Entitäten erkannt."
                last_error = None
                break
            except Exception as error:
                last_error = error
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
        if last_error is not None:
            HA_PAGE_STATUS["connected"] = False
            message = f"Home-Assistant-Verbindung nach 3 Versuchen fehlgeschlagen: {last_error}"
        self.action_redirect(message, page=_first(form,"return_page","") if _first(form,"return_page","") in {"integrations","speakers"} else "system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""), kind="error" if last_error is not None else "info")
        return
    if self.path == "/test":
        action = _first(form, "test_action")
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"} and action not in {"backlight", "touch"}:
            self.action_redirect("Auf einem Satellite sind nur lokale Hardwaretests verfügbar.", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""), kind="error")
            return
        if action == "preview_current":
            view = _first(form, "preview_view", "day")
            force_module = _first(form, "preview_module", "") or None
            current_device_id = _first(form, "current_device_id", "")
            base_data = read_private()
            selected, context_data = device_context(CONFIG_PATH, base_data, current_device_id)
            from curnt.diagnostic_events import record_event
            record_event(
                severity="info", component="preview", device_id=selected.device_id,
                message="Manuelle E-Paper-Vorschau angefordert.",
                details=f"view={view}; module={force_module or 'gesamt'}; local={selected.local}",
            )
            config_text = create_configuration(form, context_data, save_scope="preview", validate_display_hardware=selected.local)
            preview_data = tomllib.loads(config_text)
            preview_data = _merge_scopes(context_data, preview_data, ["preview"])
            mode = str(dict(preview_data.get("display_design", {})).get("mode", "overview"))
            states, _ = load_ha_entity_cache()
            image_uri = _browser_display_preview(mode, preview_data, states, view, force_module)
            if not image_uri or "," not in image_uri:
                raise ValueError("Die Vorschau konnte nicht gerendert werden.")
            png = base64.b64decode(image_uri.split(",", 1)[1])
            if not selected.local:
                from io import BytesIO
                from PIL import Image
                store = store_for(CONFIG_PATH)
                identity, _, _, _ = ensure_local(store, base_data)
                cluster = store.load_cluster()
                if cluster is None or cluster.active_master_id != identity.device_id:
                    raise ValueError("Dieses CURNT ist nicht der aktive Master.")
                member = cluster.members.get(selected.device_id)
                if member is None or not member.secret or member.reachable == "unreachable":
                    raise ValueError("Das ausgewählte CURNT ist nicht erreichbar.")
                client = MasterNodeClient(Authority(cluster.cluster_id, cluster.active_master_id, cluster.master_epoch), timeout=3.0)
                try:
                    # The preview framebuffer may contain unsaved form data, so
                    # the runtime cannot recreate it. The master defines its
                    # lifetime; the node starts that lifetime only after Apply.
                    panel = (NodeCapabilities.from_raw(selected.capabilities).display.panel or "waveshare_7in5_v2")
                    interval_seconds = configured_refresh_seconds(dict(context_data.get("display", {})), panel)
                    # Manual CURNT previews are deliberately short-lived. The
                    # node starts this lifetime only after the frame was actually
                    # applied, so slow E-Paper writes never eat into the 3-minute
                    # viewing window. Overview keeps its existing panel cadence.
                    preview_lifetime_seconds = 180 if mode == "curnt" else interval_seconds
                    preview_generation = secrets.token_hex(16)
                    record_event(
                        severity="info", component="preview", device_id=selected.device_id,
                        message="Manuelle Vorschau wird an Display-Node gesendet.",
                        details=f"mode={mode}; lifetime={preview_lifetime_seconds}s; generation={preview_generation}",
                    )
                    accepted = client.frame(
                        member,
                        Image.open(BytesIO(png)).convert("1").copy(),
                        transient_seconds=preview_lifetime_seconds,
                        transient_generation=preview_generation,
                        hardware_override=True,
                        force_apply=True,
                        frame_priority="temporary",
                        input_enabled=False,
                        display_mode=mode,
                    )
                    accepted_frame_id = str(accepted.get("frame_id", ""))
                    accepted_action_id = str(accepted.get("accepted_id", ""))
                    if not accepted_frame_id or not accepted_action_id:
                        raise ValueError("Der Display-Node hat den Vorschauauftrag nicht vollständig bestätigt.")
                    record_event(
                        severity="info", component="preview", device_id=selected.device_id,
                        message="Display-Node hat manuelle Vorschau angenommen.",
                        details=f"frame={accepted_frame_id[:12]}; action={accepted_action_id[:12]}; priority=temporary; override=1",
                    )
                    # The exact action is accepted by the authenticated node.
                    # Do not keep the entire web request/skeleton blocked while
                    # slow E-Paper hardware finishes its physical refresh. The
                    # node owns the temporary lifetime from actual Apply onward.
                    queue = CONFIG_PATH.with_name("master_events.jsonl")
                    request = {
                        "type": "web_action",
                        "event_id": f"web-preview:{time.time_ns()}",
                        "device_id": selected.device_id,
                        "action": "preview_hold",
                        "node_lifecycle": True,
                        "lifetime_seconds": preview_lifetime_seconds,
                        "generation": preview_generation,
                        "timestamp": int(time.time()),
                    }
                    queue.parent.mkdir(parents=True, exist_ok=True)
                    import fcntl
                    lock = queue.with_name(queue.name + ".lock")
                    with lock.open("a+", encoding="utf-8") as lock_handle:
                        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
                        with queue.open("a", encoding="utf-8") as handle:
                            handle.write(json.dumps(request, ensure_ascii=False, separators=(",", ":")) + "\n")
                        os.chmod(queue, 0o600)
                        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
                except TransportUnavailable as error:
                    cluster.mark_unreachable(selected.device_id)
                    store.save_cluster(cluster)
                    record_event(
                        severity="error", component="preview", device_id=selected.device_id,
                        message="Manuelle E-Paper-Vorschau fehlgeschlagen.", details=str(error),
                    )
                    self.action_redirect(
                        "Vorschau konnte nicht auf dem ausgewählten E-Paper angezeigt werden: " + str(error),
                        page="display", device=selected.device_id, kind="error",
                    )
                    return
                except Exception as error:
                    # The authenticated node answered but rejected/failed the
                    # operation; do not convert an application/hardware error
                    # into a false offline state. Surface the concrete reason in
                    # the same display page instead of a generic expert error.
                    record_event(
                        severity="error", component="preview", device_id=selected.device_id,
                        message="Manuelle E-Paper-Vorschau fehlgeschlagen.", details=str(error),
                    )
                    self.action_redirect(
                        "Vorschau konnte nicht auf dem ausgewählten E-Paper angezeigt werden: " + str(error),
                        page="display", device=selected.device_id, kind="error",
                    )
                    return
            else:
                try:
                    image_path = CONFIG_PATH.with_name("preview_image.png")
                    image_path.write_bytes(png)
                    os.chmod(image_path, 0o600)
                    _run_local_test_request(
                        "preview_image",
                        payload={"path": str(image_path)},
                        timeout=120.0,
                    )
                except Exception as error:
                    record_event(
                        severity="error", component="preview", device_id=selected.device_id,
                        message="Manuelle E-Paper-Vorschau fehlgeschlagen.", details=str(error),
                    )
                    self.action_redirect(
                        "Vorschau konnte nicht auf dem ausgewählten E-Paper angezeigt werden: " + str(error),
                        page="display", device=selected.device_id, kind="error",
                    )
                    return
            self.action_redirect(
                "Vorschau wurde vom Display-Node angenommen und wird auf dem E-Paper angewendet. Die normale Anzeige kehrt beim nächsten planmäßigen Refresh zurück.",
                page="display", device=selected.device_id,
            )
            return
        allowed = {"backlight", "touch", "wifi_qr", "normal_display"}
        if action not in allowed:
            raise ValueError("Unbekannter Test.")

        # Hardware diagnostics execute on the node that owns the selected
        # physical hardware.  A Satellite handles its own local request; an
        # active Master uses the authenticated node action channel for a
        # selected remote device.  Never fall back to testing the Master.
        if action in {"backlight", "touch"}:
            local_role = store_for(CONFIG_PATH).local_role()
            if local_role in {"satellite", "standby"}:
                result = _run_local_hardware_test(action)
                detail = ""
                if action == "backlight" and result:
                    detail = f" · {result.get('active_pixels', 0)} LEDs · GPIO {result.get('gpio', '?')} · Power-Scale {result.get('power_scale', '?')}"
                self.action_redirect("Hardwaretest ausgeführt" + detail + ".", page="system" if is_core() else "diagnostics", device=_first(form, "current_device_id", ""))
                return

            base_data = read_private()
            current_device_id = _first(form, "current_device_id", "")
            selected, _ = device_context(CONFIG_PATH, base_data, current_device_id)
            if selected.local:
                result = _run_local_hardware_test(action)
            else:
                store = store_for(CONFIG_PATH)
                identity, _, _, _ = ensure_local(store, base_data)
                cluster = store.load_cluster()
                if cluster is None or cluster.active_master_id != identity.device_id:
                    raise ValueError("Dieses CURNT ist nicht der aktive Master.")
                member = cluster.members.get(selected.device_id)
                if member is None or not member.secret or member.reachable == "unreachable":
                    raise ValueError("Das ausgewählte CURNT ist nicht erreichbar.")
                client = MasterNodeClient(Authority(cluster.cluster_id, cluster.active_master_id, cluster.master_epoch), timeout=3.0)
                remote = client.action(member, "hardware_test", {"action": action, "request_id": f"web:{time.time_ns()}"})
                result = dict(remote.get("result", {})) if isinstance(remote.get("result", {}), dict) else {}
            if action == "backlight":
                if not result or not bool(result.get("driver_initialized", False)) or int(result.get("active_pixels", 0) or 0) <= 0:
                    raise ValueError("Der Lichttest wurde ohne bestätigte aktive Pixel zurückgemeldet.")
                message = (
                    f"LED-Ausgabe gesendet: {result.get('active_pixels', 0)} LEDs · GPIO {result.get('gpio', '?')} · "
                    f"{result.get('type', '?').upper()} {result.get('pixel_order', '?')} · "
                    f"Power-Scale {result.get('power_scale', '?')}."
                )
            else:
                message = "Hardwaretest bestätigt: " + action
            self.action_redirect(message, page="diagnostics", device=selected.device_id)
            return

        base_data = read_private()
        current_device_id = _first(form, "current_device_id", "")
        selected, _ = device_context(CONFIG_PATH, base_data, current_device_id)
        if selected.local:
            request_path = CONFIG_PATH.with_name("test_request.json")
            payload = json.dumps({"action": action}, ensure_ascii=False)
            fd, temporary = tempfile.mkstemp(dir=request_path.parent, prefix=".test-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.chmod(temporary, 0o600)
            os.replace(temporary, request_path)
        else:
            # Web -> active runtime is a durable local request, not a remote
            # hardware shortcut. The runtime owns Presentation and renders the
            # newest desired state for exactly this device_id.
            queue = CONFIG_PATH.with_name("master_events.jsonl")
            request = {
                "type": "web_action",
                "event_id": f"web:{time.time_ns()}",
                "device_id": selected.device_id,
                "action": action,
                "timestamp": int(time.time()),
            }
            queue.parent.mkdir(parents=True, exist_ok=True)
            import fcntl
            lock = queue.with_name(queue.name + ".lock")
            with lock.open("a+", encoding="utf-8") as lock_handle:
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
                with queue.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(request, ensure_ascii=False, separators=(",", ":")) + "\n")
                os.chmod(queue, 0o600)
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        self.action_redirect("Test wurde angefordert: " + action, device=selected.device_id)
        return
    if self.path == "/save":
        store = store_for(CONFIG_PATH)
        if store.local_role() in {"satellite", "standby"}:
            self.action_redirect("Diese Konfiguration wird am Master verwaltet.", page="system", kind="error")
            return

        current_password = _first(form, "current_web_password")
        new_username = _first(form, "new_web_username")
        new_password = _first(form, "new_web_password")
        # Stage credentials; never mutate authentication before validating the
        # requested configuration and its save authority.
        credential_change_requested = bool(current_password or new_username or new_password)

        # Capture versions before reading the inputs used to build a candidate.
        # Verify again inside the commit lock, preventing a stale candidate
        # from overwriting another /save transaction.
        version_paths = [CONFIG_PATH, AUTH_PATH, store.node_path, store.cluster_path,
                         store.module_defaults_path]
        version_paths.extend(store.displays_dir.glob("*.json"))
        initial_versions = snapshot_versions(version_paths)
        base_data = read_private()
        identity, _, _, _ = ensure_local(store, base_data)
        # The selected device is part of the /save request target itself.  This
        # prevents stale/duplicated hidden form state from redirecting a remote
        # DisplayConfig transaction to the local master.  The hidden field is
        # retained for backwards compatibility with older rendered pages.
        request_query = getattr(self, "_curnt_request_query", {}) or {}
        request_device_id = str((request_query.get("device") or [""])[0]).strip()
        posted_device_id = _first(form, "current_device_id", "").strip()
        current_device_id = request_device_id or posted_device_id or identity.device_id
        selected, context_data = device_context(CONFIG_PATH, base_data, current_device_id)
        # Include a selected display that did not yet exist at candidate time.
        selected_display_path = store.displays_dir / f"{selected.device_id}.json"
        if selected_display_path not in initial_versions:
            initial_versions[selected_display_path] = None
        save_scope_raw = _first(form, "save_scope", "display") or "display"
        save_scopes = _parse_scopes(save_scope_raw)
        if "display_enabled" in save_scopes and not selected.local:
            raise ValueError("Display-Aktivierung ist nur am lokalen CURNT konfigurierbar.")
        # Validate the target registry before generating or persisting changes.
        if any(scope.startswith(("module:", "module_switch:")) for scope in save_scopes):
            validate_module_scopes(
                save_scopes,
                {manifest.id for manifest in ModuleRegistry(MODULE_REGISTRY_PATH).list()},
            )
        # A declarative module switch is independent of its configuration.
        # Work from the exact stored device document, not a generated full-form
        # draft. In particular a headless master's other fields are irrelevant.
        custom_manifests = {m.id: m for m in ModuleRegistry(MODULE_REGISTRY_PATH).list()}
        custom_only = all(scope.partition(":")[0] in {"module", "module_switch"}
                          and scope.partition(":")[2] in custom_manifests for scope in save_scopes)
        if custom_only and not credential_change_requested:
            raw = store.require_display_config(selected.device_id)
            effective = load_module_configs(context_data)
            edits = {scope.partition(":")[2] for scope in save_scopes if scope.startswith("module:")}
            switches = {scope.partition(":")[2] for scope in save_scopes if scope.startswith("module_switch:")}
            # Old clients submitted a single module scope for both operations.
            # New clients explicitly distinguish the two.
            legacy = "custom_switch_protocol" not in form
            for module_id in sorted(edits | switches):
                own = dict(load_module_configs(raw).get(module_id, {}))
                current = dict(effective.get(module_id, {}))
                switch = module_id in switches or (legacy and module_id in edits and f"custom_module_present_{module_id}" in form)
                if switch:
                    if f"custom_module_present_{module_id}" not in form:
                        raise ValueError(f"Aktivierung für {module_id} fehlt.")
                    if (module_id in switches or f"custom_{module_id}_partial_present" not in form
                            or f"custom_{module_id}_enabled_present" in form):
                        own["enabled"] = checked(_first(form, f"custom_module_enabled_{module_id}"))
                        current["enabled"] = own["enabled"]
                if module_id in edits:
                    states, _ = load_ha_entity_cache()
                    updated = build_custom_module_config(
                        custom_manifests[module_id], form, current,
                        module_enabled=bool(current.get("enabled", False)),
                        setting_prefix=f"custom_{module_id}_", entity_states=states,
                        partial=f"custom_{module_id}_partial_present" in form,
                        allow_disabled_edit=True,
                    )
                    own.update(updated)
                replace_module_config(raw, module_id, own)
            paths = [CONFIG_PATH, selected_display_path, store.module_defaults_path, CONFIG_PATH.with_name("restart_required")]
            with rollback_files(paths):
                assert_versions_unchanged(initial_versions)
                if edits:
                    # Learn/compact global source values only for edited modules.
                    from curnt.module_defaults import learn_module_defaults, compact_display_overrides
                    manifests = [custom_manifests[mid] for mid in edits]
                    edited = {"custom_modules": {mid: load_module_configs(raw)[mid] for mid in edits}}
                    def learn(current):
                        learned = learn_module_defaults(current, edited, manifests)
                        current.clear(); current.update(learned)
                    defaults, _ = store.mutate_module_defaults(learn)
                    compacted = compact_display_overrides(edited, defaults, manifests)
                    for mid in edits:
                        replace_module_config(raw, mid, load_module_configs(compacted)[mid])
                previous = store.require_display_config(selected.device_id)
                if raw != previous:
                    store.save_display(selected.device_id, raw)
                if store.require_display_config(selected.device_id) != raw:
                    raise RuntimeError("Modulkonfiguration konnte nicht verifiziert gespeichert werden.")
                if raw != previous or edits:
                    marker = CONFIG_PATH.with_name("restart_required")
                    marker.write_text("pending\n", encoding="utf-8")
                    marker.chmod(0o600)
                    from curnt.gen2.standby import note_master_change
                    try:
                        note_master_change(store, critical=False)
                    except Exception:
                        pass
            self.action_redirect("Änderungen gespeichert.", kind="success", page=_first(form, "return_page", "modules"), device=selected.device_id)
            return
        staged_credentials = None
        if credential_change_requested:
            if "system" not in save_scopes:
                raise ValueError("Zugangsdaten dürfen nur mit den Systemeinstellungen gespeichert werden.")
            auth = load_auth(AUTH_PATH)
            if not verify_password(current_password, auth.get("password_hash", "")):
                raise ValueError("Das aktuelle Webpasswort ist nicht korrekt.")
            if new_password != _first(form, "new_web_password_repeat"):
                raise ValueError("Die beiden neuen Passwörter stimmen nicht überein.")
            staged_credentials = (new_username or auth["username"], new_password or current_password)
        # create_configuration consumes the complete staged form. Scopes only
        # decide which parts of that draft belong to this global Save action.
        save_scope = "system" if "system" in save_scopes else "hardware" if "hardware" in save_scopes else save_scopes[0]
        generation_form = form
        if save_scope == "system" and _first(form,"return_page","") == "integrations" and "home_assistant_feature_present" in form:
            generation_form = dict(form)
            generation_form["daily_reboot_enabled"] = ["on" if bool(context_data.get("system",{}).get("daily_reboot_enabled",True)) else ""]
        # Entity fields may be typed manually.  Validate only module source fields
        # against the current HA cache; condition semantics are intentionally not
        # touched here.  An unavailable/empty cache does not invalidate an
        # existing configuration.
        states_for_validation, _ = load_ha_entity_cache()
        entity_roles = (
            "indoor_temperature", "outside_temperature", "temperature", "temperature_today_min", "temperature_today_max",
            "temperature_tomorrow_min", "temperature_tomorrow_max", "precipitation",
            "precipitation_probability", "weather_forecast", "wind_speed", "wind_gusts", "public_transport",
            "football_primary", "football_secondary", "spotify_entity", "printer",
            "printer_material", "printer_progress", "printer_finish",
            "printer_nozzle_temperature", "printer_bed_temperature",
        )
        # A system/device/hardware save must not be blocked by stale HA
        # fields belonging to an unrelated presentation form.
        authorized_entity_fields = entity_fields_for_scopes(save_scopes, entity_roles)
        if authorized_entity_fields:
            for field_name in entity_roles:
                if field_name not in authorized_entity_fields:
                    continue
                if field_name not in generation_form:
                    continue
                if field_name.startswith("printer") and _first(generation_form,"printer_provider",str(dict(context_data.get("printer",{})).get("provider","prusalink"))) == "prusalink_direct":
                    continue
                if field_name == "spotify_entity" and _first(generation_form, "music_provider", str(dict(context_data.get("spotify", {})).get("provider", "spotify"))) == "spotify_direct":
                    continue
                value = _first(generation_form, field_name).strip()
                if not value:
                    continue
                check = validate_entity_reference(states_for_validation, value)
                if check.get("checked") and not check.get("ok"):
                    raise ValueError(f"{field_name}: {check.get('message', 'Ungültige Home-Assistant-Entity.')}")
        if validate_warning_entities(save_scopes):
            for value in generation_form.get("nina_entity", []):
                entity_id = str(value).strip()
                if not entity_id:
                    continue
                check = validate_entity_reference(states_for_validation, entity_id)
                if check.get("checked") and not check.get("ok"):
                    raise ValueError("Warnentität: " + str(check.get("message") or "Ungültige Home-Assistant-Entity."))
        generated_text = create_configuration(generation_form, context_data, save_scope=save_scope, validate_display_hardware=selected.local)
        generated_data = tomllib.loads(generated_text)
        requested_timezone = ""
        if selected.local and "system" in save_scopes:
            requested_timezone = str(dict(generated_data.get("local", {})).get("timezone", "")).strip()
        generated_data = _merge_scopes(context_data, generated_data, save_scopes)

        # Preflight GlobalConfig serialization before *any* device/display
        # persistence.  A malformed or conflicting global TOML document must
        # not leave the other configuration owners partially updated.
        global_write_authorized = "system" in save_scopes
        existing_global_text = CONFIG_PATH.read_text(encoding="utf-8") if CONFIG_PATH.exists() else ""
        global_text = prepare_global_text(
            existing_global_text, generated_text,
            system_scope=global_write_authorized, exists=CONFIG_PATH.exists(),
        )

        # DisplayConfig is the sole persistent owner of presentation,
        # module, scheduling and desired light/input behaviour.
        display_cfg = _display_config_from_current(generated_data)
        # Mixed native/custom edits share this transaction. Only explicit
        # custom scopes may change settings; old full forms retain their
        # historical activation semantics, new forms have a separate switch.
        custom_manifests = {manifest.id: manifest for manifest in ModuleRegistry(MODULE_REGISTRY_PATH).list()}
        touched_custom_ids = {
            scope.split(":", 1)[1]
            for scope in save_scopes
            if scope.startswith("module:") and scope.split(":", 1)[1] in custom_manifests
        }
        # ``enabled`` is device-owned presentation state.  A complete Display
        # form is authoritative for every rendered module switch, independent
        # of dirty-scope bookkeeping and independent of inherited module
        # defaults.  Persist the switch directly first; only drawer/config-field
        # edits need the narrower module:<id> rebuild below.
        # Only an explicitly selected display/module scope may change a
        # declarative module switch. Presence markers in unrelated system or
        # device submissions are not authority to edit presentation state.
        for module_id in custom_manifests:
            if not may_update_module_switch(save_scopes, module_id):
                continue
            if "custom_switch_protocol" in form and f"module_switch:{module_id}" not in save_scopes:
                continue
            if f"custom_module_present_{module_id}" not in form:
                continue
            # A Flow partial form may carry the old full-form presence marker
            # while editing an unrelated drawer section. Only the explicit
            # enabled marker makes that switch authoritative in sparse mode.
            if (f"module_switch:{module_id}" not in save_scopes and f"custom_{module_id}_partial_present" in form
                    and f"custom_{module_id}_enabled_present" not in form):
                continue
            existing = dict(load_module_configs(display_cfg).get(module_id, {}))
            existing["enabled"] = checked(_first(form, f"custom_module_enabled_{module_id}"))
            replace_module_config(display_cfg, module_id, existing)
        custom_configs = load_module_configs(display_cfg)
        for module_id in touched_custom_ids:
            manifest = custom_manifests[module_id]
            existing = dict(custom_configs.get(module_id, {}))
            module_enabled = bool(existing.get("enabled", False))
            module_config = build_custom_module_config(
                manifest,
                form,
                existing,
                module_enabled=module_enabled,
                setting_prefix=f"custom_{module_id}_",
                entity_states=states_for_validation,
                # Flow submissions explicitly opt into sparse-field semantics.
                # Existing full-form submissions retain their original contract.
                partial=(f"custom_{module_id}_partial_present" in form),
                allow_disabled_edit=True,
            )
            replace_module_config(display_cfg, module_id, module_config)
        # Validate local hardware before any DisplayConfig write. A rejected GPIO
        # assignment must not leave a partially persisted display transaction.
        candidate_hardware = None
        previous_hardware = None
        if selected.local and "hardware" in save_scopes:
            previous_hardware = store.node_hardware()
            if previous_hardware is None:
                raise RuntimeError("Lokale NodeHardware fehlt.")
            candidate_hardware = node_hardware_from_web_form(form, previous_hardware)
            conflicts = node_hardware_gpio_conflicts(candidate_hardware)
            if conflicts:
                details = "; ".join(f"GPIO {pin}: {', '.join(owners)}" for pin, owners in sorted(conflicts.items()))
                raise ValueError("GPIO-Konflikt in der lokalen Hardware: " + details)

        # Best-effort grouped rollback for all local files modified by the save.
        # This does not provide crash consistency; cooperating commits are serialized.
        commit_paths = [
            CONFIG_PATH,
            CONFIG_PATH.with_name("restart_required"),
            CONFIG_PATH.with_name("hardware_ready"),
        ]
        if may_write_display_config(save_scopes):
            commit_paths.extend((
                store.displays_dir / f"{selected.device_id}.json",
                store.module_defaults_path,
            ))
        if selected.local and (may_update_device_identity(save_scopes)
                               or "hardware" in save_scopes):
            commit_paths.append(store.node_path)
        if selected.local and may_update_device_identity(save_scopes):
            commit_paths.append(store.cluster_path)
        if staged_credentials is not None:
            commit_paths.append(AUTH_PATH)
        with rollback_files(commit_paths):
            assert_versions_unchanged(initial_versions)
            # System, identity and physical-hardware forms are not authorized to
            # rewrite presentation state. In particular, avoid compacting and
            # replacing DisplayConfig on unrelated Flow saves.
            if may_write_display_config(save_scopes):
                if not any(scope == "display" or scope.startswith(("module:", "module_switch:")) for scope in save_scopes):
                    from curnt.web_save import merge_narrow_display_settings
                    previous_display = store.require_display_config(selected.device_id)
                    canonical_display_cfg = merge_narrow_display_settings(previous_display, generated_data, save_scopes)
                    if canonical_display_cfg != previous_display:
                        store.save_display(selected.device_id, canonical_display_cfg)
                        mark_restart_required()
                        from curnt.gen2.standby import note_master_change
                        note_master_change(store, critical=False)
                else:
                    canonical_display_cfg = save_display_config(CONFIG_PATH, base_data, selected.device_id, display_cfg)
                # Compare against the canonical post-compaction representation.
                persisted_display = store.require_display_config(selected.device_id)
                if persisted_display != canonical_display_cfg:
                    raise RuntimeError("DisplayConfig konnte nicht verifiziert gespeichert werden.")

            # Identity and physical hardware are local node ownership. A
            # remote CURNT can never have these rewritten by the master.
            if selected.local:
                if may_update_device_identity(save_scopes):
                    device = dict(generated_data.get("device", {}))
                    previous_identity = store.node_identity()
                    updated_identity = store.update_node_identity(
                        name=str(device.get("name", identity.name)),
                        room=str(device.get("room", identity.room)),
                    )
                    if previous_identity is not None and (
                        previous_identity.name != updated_identity.name
                        or previous_identity.room != updated_identity.room
                    ):
                        mark_restart_required()
                    cluster = store.load_cluster()
                    if cluster is not None and cluster.active_master_id == updated_identity.device_id:
                        member = cluster.members.get(updated_identity.device_id)
                        if member is not None:
                            member.name = updated_identity.name
                            member.room = updated_identity.room
                            cluster.members[updated_identity.device_id] = member
                            store.save_cluster(cluster)
                if "hardware" in save_scopes:
                    # Candidate and GPIO conflicts were checked before persistence.
                    updated_hardware = store.update_node_hardware(candidate_hardware)
                    if updated_hardware.revision != previous_hardware.revision:
                        mark_restart_required()

            # config.toml contains GlobalConfig only. The generated full
            # form is deliberately partitioned rather than persisted whole.
            # Module-only saves must never rewrite GlobalConfig. The form generator
            # materializes unrelated defaults and hidden controls; using that draft
            # here would overwrite global settings and discard unknown TOML roots.
            # Only an explicit system scope authorizes GlobalConfig changes.
            # Device, display, hardware, buttons and module scopes are not global
            # configuration edits. Preserve the original TOML verbatim for those.
            # Avoid rewriting unchanged GlobalConfig on module/device Flow saves.
            if write_if_changed(CONFIG_PATH, global_text):
                mark_restart_required()
            # Schedule the external side effect only after the config file has
            # been successfully replaced; an earlier validation/write failure
            # must never change the host timezone.
            if staged_credentials is not None:
                write_auth(AUTH_PATH, *staged_credentials)

            # Readiness marker is part of the same rollback boundary.
            hardware_ready = CONFIG_PATH.with_name("hardware_ready")
            hardware_ready.touch(exist_ok=True)
            os.chmod(hardware_ready, 0o600)

        # Session state must not change until all rollback-protected writes succeed.
        if staged_credentials is not None:
            session.username = staged_credentials[0]

        # Host timezone is external to the file rollback; it is not part of the transaction.  If the
        # privileged timezone helper fails, the configuration is ALREADY saved.
        # Never report the entire save as failed (which invites a blind retry).
        timezone_warning = ""
        if requested_timezone:
            try:
                if requested_timezone != system_timezone():
                    request_system_timezone(requested_timezone)
            except Exception as exc:
                timezone_warning = (
                    "Konfiguration gespeichert, aber die Systemzeitzone konnte "
                    "nicht übernommen werden: " + str(exc)
                )

        return_page = _first(form, "return_page", "display")
        if timezone_warning:
            self.action_redirect(timezone_warning, page=return_page,
                                 device=selected.device_id, kind="error")
        else:
            self.action_redirect("Änderungen gespeichert.", kind="success", page=return_page, device=selected.device_id)
        return
    if self.path == "/apply":
        return_page = _first(form, "return_page", "start")
        request_path = CONFIG_PATH.with_name("apply_request")
        fd, temporary = tempfile.mkstemp(dir=request_path.parent, prefix=".apply-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(str(time.time()))
        os.chmod(temporary, 0o600)
        os.replace(temporary, request_path)
        self.send_html(render_restarting(return_page, _first(form, "current_device_id", "")))
        return
    raise RuntimeError("POST route not handled by handle_system_post: " + self.path)
import urllib.parse
