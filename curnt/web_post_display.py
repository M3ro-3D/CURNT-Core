from __future__ import annotations
from curnt import web_setup as _ws
from curnt.web_multi import discovery_payload, status_payload, probe_devices, pair_node, remove_node, open_pairing_window
from curnt.backup import create_backup, restore_backup, BackupError, MAX_BACKUP_BYTES
from curnt.gen2.context import merge_config as deep_merge
from curnt.gen2.transport import Authority, MasterNodeClient
from curnt.gen2.config_partition import display_config_from_effective as _display_config_from_current
from curnt.gen2.state import NodeHardware, hardware_from_config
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
system_timezone, tempfile, time, tomllib = _ws.system_timezone, _ws.tempfile, _ws.time, _ws.tomllib
translate_html, urllib, verify_password, write_auth, write_setup_configuration = _ws.translate_html, _ws.urllib, _ws.verify_password, _ws.write_auth, _ws.write_setup_configuration

from curnt.web_save import merge_scopes as _merge_scopes

def handle_display_post(self, form, session) -> None:
    if self.path == "/preview/render":
        if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
            self.action_redirect("Anzeige und Module werden am Master konfiguriert.", page="system", kind="error")
            return
        view = _first(form, "preview_view", "day")
        if view not in {"morning", "day", "evening"}:
            view = "day"
        force_module = _first(form, "preview_module", "") or None
        preview_error = ""
        current_device_id = _first(form, "current_device_id", "")
        base_data = read_private()
        selected, context_data = device_context(CONFIG_PATH, base_data, current_device_id)
        current_device_id = selected.device_id
        try:
            # Preview is an output adapter of this exact display profile.
            # It must not rebuild/validate unrelated global sections.
            config_text = create_configuration(form, context_data, save_scope="preview", validate_display_hardware=selected.local)
            preview_data = tomllib.loads(config_text)
            preview_data = _merge_scopes(context_data, preview_data, ["preview"])
        except Exception as error:
            preview_data = context_data
            preview_error = str(error)
            requested_mode = _first(form, "display_design", "")
            if requested_mode in {"overview", "curnt"}:
                preview_data = deep_merge(preview_data, {"display_design": {"mode": requested_mode}})
        mode = str(dict(preview_data.get("display_design", {})).get("mode", "overview"))
        states, _ = load_ha_entity_cache()
        battery_percent = None
        if not selected.local:
            power_caps = dict(selected.capabilities.get("power", {})) if isinstance(selected.capabilities, dict) and isinstance(selected.capabilities.get("power", {}), dict) else {}
            if bool(power_caps.get("battery_operation", False)):
                cluster = store_for(CONFIG_PATH).load_cluster()
                member = cluster.members.get(selected.device_id) if cluster is not None else None
                stats = dict(getattr(member, "battery_stats", {}) or {}) if member is not None else {}
                from curnt.battery_calibration import display_estimate
                battery_percent, _curve_id = display_estimate(stats)
        image = _browser_display_preview(mode, preview_data, states, view, force_module, battery_percent=battery_percent)
        if not image:
            self.send_json({"image": "", "mode": mode, "view": view, "available": False, "error": preview_error or "Renderer lieferte kein Bild."}, 422)
            return
        self.send_json({"image": image, "mode": mode, "view": view, "available": True, "warning": preview_error})
        return
    if self.path == "/quick-mode":
        mode = _first(form, "display_design", "overview")
        if mode not in {"overview", "curnt"}:
            raise ValueError("Ungültiger Anzeigemodus.")
        current_device_id = _first(form, "current_device_id", "")
        base_data = read_private()
        selected, display_data = device_context(CONFIG_PATH, base_data, current_device_id)
        display_data.setdefault("display_design", {})["mode"] = mode
        save_display_config(CONFIG_PATH, base_data, selected.device_id, _display_config_from_current(display_data))
        self.action_redirect("Anzeige-Design gespeichert.", device=selected.device_id)
        return
    if self.path == "/quick-language":
        language = _first(form, "language", "de")
        if language not in {"de", "en"}:
            raise ValueError("Ungültige Sprache.")
        patch_private_scalar("local", "language", language)
        mark_restart_required()
        self.send_json({"ok": True, "restart_required": True})
        return
    if self.path == "/modules/import-text":
        module_text = _first(form, "module_text").strip()
        if not module_text:
            self.action_redirect("Import fehlgeschlagen: Bitte Bundle-Text einfügen oder eine lokale Bundle-Datei auswählen.", page="module_builder", device=_first(form, "current_device_id", ""), kind="error")
            return
        result = ModuleRegistry(MODULE_REGISTRY_PATH).install_text(module_text)
        if not result.valid or not result.manifest:
            details = "; ".join(f"{issue.path}: {issue.message}" for issue in result.issues)
            self.action_redirect("Import fehlgeschlagen: " + details, page="module_builder", device=_first(form, "current_device_id", ""), kind="error")
            return
        mark_restart_required()
        self.action_redirect(f"Modul {result.manifest.name} {result.manifest.version} wurde installiert. CURNT-Neustart zum Anwenden erforderlich.", page="module_builder", device=_first(form, "current_device_id", ""))
        return
    if self.path == "/modules/import-zip":
        try:
            content = base64.b64decode(_first(form, "zip_data"), validate=True)
        except Exception as error:
            raise ValueError("ZIP-Datei konnte nicht gelesen werden.") from error
        if len(content) > 512_000:
            raise ValueError("ZIP-Datei ist größer als 512 KB.")
        result = ModuleRegistry(MODULE_REGISTRY_PATH).install_zip(content)
        if not result.valid or not result.manifest:
            details = "; ".join(f"{issue.path}: {issue.message}" for issue in result.issues)
            self.action_redirect("Import fehlgeschlagen: " + details, page="module_builder", device=_first(form, "current_device_id", ""), kind="error")
            return
        mark_restart_required()
        self.action_redirect(f"Modul {result.manifest.name} {result.manifest.version} wurde installiert. CURNT-Neustart zum Anwenden erforderlich.", page="module_builder", device=_first(form, "current_device_id", ""))
        return
    if self.path == "/modules/delete":
        module_id = _first(form, "module_id")
        current_device_id = _first(form, "current_device_id", "")
        registry = ModuleRegistry(MODULE_REGISTRY_PATH)
        manifest = next((item for item in registry.list() if item.id == module_id), None)
        if manifest is None:
            raise ValueError("Das Zusatzmodul ist nicht installiert.")
        if not registry.uninstall(module_id):
            raise ValueError("Das Zusatzmodul konnte nicht gelöscht werden.")
        from curnt.services.hue_modules import remove_output
        remove_output(CONFIG_PATH.parent,module=module_id)
        base_data = read_private()
        selected, display_data = device_context(CONFIG_PATH, base_data, current_device_id)
        replace_module_config(display_data, module_id, None)
        design = display_data.setdefault("display_design", {})
        if isinstance(design, dict) and isinstance(design.get("overview_slots"), list):
            design["overview_slots"] = [
                [str(item) for item in slot if str(item) != module_id]
                for slot in design.get("overview_slots", []) if isinstance(slot, list)
            ]
            design["overview_slots"] = [slot for slot in design["overview_slots"] if slot]
        curnt_mode = display_data.setdefault("curnt_mode", {})
        if isinstance(curnt_mode, dict) and isinstance(curnt_mode.get("module_order"), list):
            curnt_mode["module_order"] = [str(item) for item in curnt_mode["module_order"] if str(item) != module_id]
        save_display_config(CONFIG_PATH, base_data, selected.device_id, _display_config_from_current(display_data))
        self.action_redirect(
            f"Zusatzmodul {manifest.name} wurde gelöscht. CURNT-Neustart zum Anwenden erforderlich.",
            device=selected.device_id,
        )
        return
    if self.path == "/modules/assets-reload":
        module_id = _first(form, "module_id")
        current_device_id = _first(form, "current_device_id", "")
        registry = ModuleRegistry(MODULE_REGISTRY_PATH)
        manifest = registry.get(module_id)
        if manifest is None:
            raise ValueError("Das Zusatzmodul ist nicht installiert.")
        if not manifest.remote_assets:
            raise ValueError("Dieses Zusatzmodul deklariert keine externen Assets.")
        manifest, warnings, status = registry.reload_remote_assets(module_id)
        base_data = read_private()
        selected, display_data = device_context(CONFIG_PATH, base_data, current_device_id)
        message = (
            f"{manifest.name}: Externe Assets geprüft – {status['valid']}/{status['total']} gültig, "
            f"{status['missing']} fehlend, {status['invalid']} ungültig."
        )
        if warnings:
            message += " Fehlgeschlagen: " + "; ".join(warnings)
        self.action_redirect(message, device=selected.device_id)
        return
    if self.path == "/modules/toggle":
        module_id = _first(form, "module_id")
        current_device_id = _first(form, "current_device_id", "")
        registry = ModuleRegistry(MODULE_REGISTRY_PATH)
        manifest = next((item for item in registry.list() if item.id == module_id), None)
        if manifest is None:
            raise ValueError("Das Modul ist nicht installiert.")
        base_data = read_private()
        selected, display_data = device_context(CONFIG_PATH, base_data, current_device_id)
        configs = load_module_configs(display_data)
        module_config = dict(configs.get(module_id, {}))
        module_config["enabled"] = checked(_first(form, "enabled"))
        replace_module_config(display_data, module_id, module_config)
        save_display_config(CONFIG_PATH, base_data, selected.device_id, _display_config_from_current(display_data))
        self.send_json({"ok": True, "module_id": module_id, "enabled": bool(module_config["enabled"]), "restart_required": True})
        return
    if self.path in {"/modules/configure", "/modules/preview"}:
        module_id = _first(form, "module_id")
        current_device_id = _first(form, "current_device_id", "")
        registry = ModuleRegistry(MODULE_REGISTRY_PATH)
        manifest = next((item for item in registry.list() if item.id == module_id), None)
        if manifest is None:
            raise ValueError("Das Modul ist nicht installiert.")
        base_data = read_private()
        selected, display_data = device_context(CONFIG_PATH, base_data, current_device_id)
        configs = load_module_configs(display_data)
        existing = dict(configs.get(module_id, {}))
        module_enabled = checked(_first(form, "module_enabled"))
        cached_states, _ = load_ha_entity_cache()
        module_config = build_custom_module_config(
            manifest,
            form,
            existing,
            module_enabled=module_enabled,
            setting_prefix="custom_",
            entity_states=cached_states,
        )
        replace_module_config(display_data, module_id, module_config)
        save_display_config(CONFIG_PATH, base_data, selected.device_id, _display_config_from_current(display_data))
        if self.path == "/modules/preview":
            if not module_enabled:
                raise ValueError("Das Modul muss vor der Vorschau aktiviert werden.")
            # Content preview is scoped to the selected DisplayConfig.
            states, _ = load_ha_entity_cache()
            mode = str(dict(display_data.get("display_design", {})).get("mode", "overview"))
            image_uri = _browser_display_preview(mode, display_data, states, "day", f"custom_module:{module_id}")
            if not image_uri:
                raise ValueError("Die Vorschau konnte nicht gerendert werden.")
            message = f"Vorschau für {manifest.name} wurde gerendert."
        else:
            message = f"Konfiguration für {manifest.name} wurde gespeichert."
        self.action_redirect(message, device=selected.device_id)
        return
    raise RuntimeError("POST route not handled by handle_display_post: " + self.path)
