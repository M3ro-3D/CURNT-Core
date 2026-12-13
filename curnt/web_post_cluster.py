from __future__ import annotations
from curnt import web_setup as _ws
from curnt.web_multi import discovery_payload, status_payload, probe_devices, pair_node, remove_node, open_pairing_window
from curnt.gen2.standby import remove_offline_standby, handover_to_standby
from curnt.backup import create_backup, restore_backup, BackupError, MAX_BACKUP_BYTES
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.transport import Authority, MasterNodeClient
from curnt.gen2.config_partition import display_config_from_effective as _display_config_from_current
from curnt.gen2.state import NodeHardware, hardware_from_config, normalize_lighting_segments
from curnt.configuration.hardware import node_hardware_gpio_conflicts
from curnt.web_node_hardware import node_hardware_from_web_form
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
system_timezone, tempfile, time, tomllib = _ws.system_timezone, _ws.tempfile, _ws.time, _ws.tomllib
translate_html, urllib, verify_password, write_auth, write_setup_configuration = _ws.translate_html, _ws.urllib, _ws.verify_password, _ws.write_auth, _ws.write_setup_configuration


def handle_cluster_post(self, form, session) -> None:
    return_device = _first(form, "current_device_id", "")
    if self.path == "/multi/esp-firmware-upload":
        store = store_for(CONFIG_PATH)
        if store.local_role() != "active":
            self.action_redirect("Nur der aktive Master kann ESP32-Firmware bereitstellen.", page="multi", kind="error")
            return
        profile = _first(form, "firmware_profile").strip()
        version = _first(form, "firmware_version").strip()
        upload = getattr(self, "_curnt_upload_files", {}).get("firmware_file")
        if not upload:
            raise ValueError("Bitte eine .bin-Firmwaredatei auswählen.")
        filename, payload = upload
        cluster = store.load_cluster()
        compatible = []
        if cluster is not None:
            from curnt.gen2.capabilities import NodeCapabilities
            from curnt.esp_firmware_catalog import firmware_target_key
            for member in cluster.members.values():
                caps = NodeCapabilities.from_raw(member.capabilities)
                if (caps.system.platform == "esp32"
                    and str(caps.system.raw.get("update_transport", "curnt")).strip().lower() != "esphome"
                    and firmware_target_key(member.capabilities, member.version) == profile):
                    compatible.append(member.device_id)
        if not compatible:
            raise ValueError("Für dieses Firmwareprofil ist aktuell kein gekoppelter ESP32-Node bekannt.")
        from curnt.esp_firmware_catalog import stage
        entry = stage(store.private_dir, profile=profile, version=version, firmware=payload, original_name=filename)
        self.action_redirect(
            f"ESP32-Firmware {entry['version']} für {profile} bereitgestellt · SHA-256 {entry['sha256'][:12]}… · {len(compatible)} kompatible Node(s).",
            page="multi",
        )
        return
    if self.path == "/satellite/system-save":
        store = store_for(CONFIG_PATH)
        if store.local_role() not in {"satellite", "standby"}:
            self.action_redirect("Diese lokale Gerätekonfiguration ist nur auf einem Satellite verfügbar.", page="system", device=return_device, kind="error")
            return
        save_part = _first(form, "save_part", "device_hardware").strip().lower()
        if save_part not in {"device_hardware", "web_access"}:
            raise ValueError("Unbekannter Speicherbereich.")

        hardware_changed = False
        if save_part == "device_hardware":
            identity = store.node_identity()
            name = _first(form, "device_name", identity.name if identity else "CURNT").strip() or "CURNT"
            room = _first(form, "device_room", identity.room if identity else "").strip()
            requested_role = _first(form, "multi_role", store.local_role()).strip().lower()
            if requested_role and requested_role != store.local_role():
                raise ValueError("Die Verbundrolle kann hier nicht geändert werden. Masterautorität wird ausschließlich über den autorisierten Standby-/Takeover-Pfad geändert.")
            store.update_node_identity(name=name, room=room)

            # Physical hardware is local node truth. Satellite/standby may edit
            # it here; the master only learns the resulting capability revision
            # on HELLO and can never overwrite it.
            previous_hardware = store.node_hardware()
            if previous_hardware is None:
                raise RuntimeError("Lokale NodeHardware fehlt.")
            candidate_hardware = node_hardware_from_web_form(form, previous_hardware)
            conflicts = node_hardware_gpio_conflicts(candidate_hardware)
            if conflicts:
                details = "; ".join(f"GPIO {pin}: {', '.join(owners)}" for pin, owners in sorted(conflicts.items()))
                raise ValueError("GPIO-Konflikt in der lokalen Hardware: " + details)
            updated_hardware = store.update_node_hardware(candidate_hardware)
            hardware_changed = updated_hardware.revision != previous_hardware.revision
            if hardware_changed:
                request_path = CONFIG_PATH.with_name("apply_request")
                request_path.write_text(f"local-hardware:{updated_hardware.revision}\n", encoding="utf-8")
                os.chmod(request_path, 0o600)

        if save_part == "web_access":
            current_password = _first(form, "current_web_password")
            new_username = _first(form, "new_web_username")
            new_password = _first(form, "new_web_password")
            if current_password or new_username or new_password:
                auth = load_auth(AUTH_PATH)
                if not verify_password(current_password, auth.get("password_hash", "")):
                    raise ValueError("Das aktuelle Webpasswort ist nicht korrekt.")
                if new_password != _first(form, "new_web_password_repeat"):
                    raise ValueError("Die beiden neuen Passwörter stimmen nicht überein.")
                write_auth(AUTH_PATH, new_username or auth["username"], new_password or current_password)
                session.username = new_username or auth["username"]

        if hardware_changed:
            self.send_html(render_restarting("system", _first(form, "current_device_id", "")))
        elif save_part == "web_access":
            self.action_redirect("Lokaler Webzugang gespeichert.", page="system", device=return_device)
        else:
            self.action_redirect("Name, Raum und lokale Hardware gespeichert.", page="system", device=return_device)
        return
    if self.path == "/multi/pairing-window":
        if store_for(CONFIG_PATH).local_role() != "satellite":
            self.action_redirect(
                "Dieses CURNT ist Master. Sein lokales Display wird direkt angesteuert und benötigt kein Pairing.",
                page="system", kind="error",
            )
            return
        open_pairing_window(CONFIG_PATH.parent)
        self.action_redirect("Pairing-Code erzeugt. Er bleibt im Bereich CURNT-Verbund bis zum Ablauf sichtbar.", page="multi", device=return_device)
        return
    if self.path in {"/device/maintenance", "/multi/maintenance"}:
        store = store_for(CONFIG_PATH)
        if store.local_role() != "active":
            self.action_redirect("Nur der aktive Master kann Remote-Wartung anfordern.", page="diagnostics", device=return_device, kind="error")
            return
        action = _first(form, "maintenance_action").strip()
        device_id, _, verb = action.partition(":")
        device_id = device_id.strip()
        if verb not in {"enable", "disable"}:
            raise ValueError("Ungültige Wartungsaktion.")
        requested = verb == "enable"
        cluster = store.load_cluster()
        if cluster is None or device_id not in cluster.members:
            raise ValueError("Unbekanntes CURNT-Gerät.")
        from curnt.gen2.capabilities import NodeCapabilities
        member = cluster.members[device_id]
        caps = NodeCapabilities.from_raw(member.capabilities)
        power_caps = caps.raw.get("power", {})
        if not isinstance(power_caps, dict):
            power_caps = {}
        if caps.system.platform != "esp32" or not (power_caps.get("battery_operation", False) and power_caps.get("deep_sleep_enabled", False)):
            raise ValueError("Dieses Gerät unterstützt keinen ferngesteuerten Akku-Wartungsmodus.")
        from curnt.gen2.power_control import set_maintenance
        set_maintenance(store.private_dir, device_id, requested)
        name = cluster.members[device_id].name or device_id
        self.action_redirect((f"Wartungsmodus für {name} vorgemerkt – wird beim nächsten Aufwachen aktiviert." if requested else f"Wartungsmodus für {name} wird beim nächsten Kontakt beendet."), page="diagnostics", device=device_id)
        return
    if self.path == "/multi/preflight-standby-replacement":
        from curnt.gen2.standby import preflight_standby_replacement
        result = preflight_standby_replacement(store_for(CONFIG_PATH), _first(form, "target_device_id"))
        self.action_redirect(result["message"], page="multi", device=return_device)
        return
    if self.path == "/multi/replace-standby":
        if _first(form, "confirm_replace_standby") != "yes":
            raise ValueError("Standby-Wechsel muss ausdrücklich bestätigt werden.")
        store = store_for(CONFIG_PATH)
        if store.local_role() != "active":
            raise ValueError("Nur der aktive Master darf den Standby wechseln.")
        from curnt.gen2.standby import run_standby_replacement
        result = run_standby_replacement(store, _first(form, "target_device_id"))
        self.action_redirect("Standby-Wechsel bestätigt: alter Standby bleibt Satellite, neuer Standby ist eingerichtet.", page="multi", device=return_device)
        return
    if self.path == "/multi/configure-standby":
        store = store_for(CONFIG_PATH)
        if store.local_role() != "active":
            self.action_redirect("Nur der aktive Master kann einen Standby festlegen.", page="multi", device=return_device, kind="error")
            return
        from curnt.gen2.standby import configure_standby
        revision = configure_standby(store, _first(form, "target_device_id"))
        self.action_redirect(f"Standby-Master eingerichtet. DR-Backup Revision {revision} wurde bestätigt.", page="multi", device=return_device)
        return
    if self.path == "/multi/handover":
        store = store_for(CONFIG_PATH)
        if store.local_role() != "active":
            self.action_redirect("Nur der aktive Master kann die Masterrolle übergeben.", page="multi", device=return_device, kind="error")
            return
        if _first(form, "confirm_handover") != "yes":
            raise ValueError("Die Masterübergabe muss ausdrücklich bestätigt werden.")
        handover_to_standby(store)
        self.send_html(render_restarting("system", _first(form, "current_device_id", "")))
        return
    if self.path == "/multi/takeover":
        store = store_for(CONFIG_PATH)
        if store.local_role() != "standby":
            self.action_redirect("Dieses CURNT ist nicht der autorisierte Standby-Master.", page="system", device=return_device, kind="error")
            return
        if _first(form, "confirm_takeover") != "yes":
            raise ValueError("Die Notfallübernahme muss ausdrücklich bestätigt werden.")
        from curnt.gen2.standby import takeover
        _, _, epoch, failures = takeover(store)
        # Runtime role changes immediately through the existing root-owned
        # restart path. This is not a configuration Apply mechanism.
        request_path = CONFIG_PATH.with_name("apply_request")
        request_path.write_text(f"takeover:{epoch}\n", encoding="utf-8")
        os.chmod(request_path, 0o600)
        self.send_html(render_restarting("system", _first(form, "current_device_id", "")))
        return
    if self.path == "/multi/pair":
        values = {key: _first(form, key) for key in ("host", "port", "pairing_code", "copy_from_device")}
        try:
            node = pair_node(CLUSTER_PATH, values)
            self.send_json({"ok": True, "node": node.public_dict()})
        except Exception as error:
            message = str(error).strip() or "Verbindung konnte nicht hergestellt werden."
            self.send_json({"ok": False, "error": message[:300]}, 409)
        return
    if self.path == "/multi/remove":
        device_id = _first(form, "device_id").strip()
        removed, remote_unpaired = remove_node(CLUSTER_PATH, device_id)
        if removed and device_id:
            from curnt.services.hue_modules import remove_output
            remove_output(CONFIG_PATH.parent,device=device_id)
            # Web and runtime are separate process concerns. Queue an explicit
            # volatile-state drop so remove → pair never depends on restarting
            # the active master process.
            queue = CONFIG_PATH.with_name("master_events.jsonl")
            event = {
                "type": "web_action",
                "event_id": f"drop-device-runtime:{device_id}:{time.time_ns()}",
                "device_id": device_id,
                "action": "drop_device_runtime",
                "timestamp": int(time.time()),
            }
            queue.parent.mkdir(parents=True, exist_ok=True)
            import fcntl
            lock = queue.with_name(queue.name + ".lock")
            with lock.open("a+", encoding="utf-8") as lock_handle:
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
                with queue.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
                os.chmod(queue, 0o600)
                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        if not removed:
            message = "CURNT war bereits entfernt."
        elif remote_unpaired:
            message = "CURNT wurde entkoppelt und aus dem Verbund entfernt."
        else:
            message = "CURNT wurde aus dem Verbund entfernt; das Gerät war nicht erreichbar."
        self.action_redirect(message, page="multi", device=return_device)
        return
    if self.path == "/multi/remove-offline-standby":
        if _first(form, "confirm_remove_offline_standby") != "yes":
            raise ValueError("Das Entfernen des CURNT-Satellites wurde nicht bestätigt.")
        store = store_for(CONFIG_PATH)
        removed_id=remove_offline_standby(store)
        from curnt.services.hue_modules import remove_output
        remove_output(CONFIG_PATH.parent,device=removed_id)
        self.action_redirect("CURNT-Satellite wurde entfernt.", page="multi", device=return_device)
        return
    if self.path == "/multi/retry":
        self.send_json(probe_devices(CLUSTER_PATH))
        return
    raise RuntimeError("POST route not handled by handle_cluster_post: " + self.path)
