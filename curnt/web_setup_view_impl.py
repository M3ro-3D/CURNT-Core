from __future__ import annotations

from curnt.web_flow_layout import FLOW_LAYOUT_CSS
from curnt.web_node_hardware import render_refresh_policy, render_full_refresh_driver, REFRESH_POLICY_CSS
from curnt.web_module_flow_fields import render_module_outputs, render_module_views, render_module_conditions, condition_entities, render_condition_catalog
from datetime import datetime
from zoneinfo import ZoneInfo
import re
from curnt.gen2.capabilities import NodeCapabilities
from curnt.gen2.compatibility import member_compatibility
from curnt.version import NODE_PROTOCOL_VERSION, NODE_RUNTIME_SCHEMA_VERSION
from curnt.gen2.liveness import member_ui_reachability
from curnt import web_setup as _ws
from curnt.time_windows import DEFAULT_NIGHT_END
from curnt.lighting.patterns import normalize_baseline_led_pattern
CONFIG_PATH, DiscoveryResult, MODULES = _ws.CONFIG_PATH, _ws.DiscoveryResult, _ws.MODULES
MODULE_REGISTRY_PATH = _ws.MODULE_REGISTRY_PATH
ModuleRegistry, Path = _ws.ModuleRegistry, _ws.Path
from curnt.web_context import devices as web_devices, display_label, store_for
from curnt.web_setup_client import render_client_script
from curnt.web_loading import PAGE_LOADER_BOOT_SCRIPT, PAGE_LOADER_CSS, PAGE_LOADER_HTML, PAGE_LOADER_SCRIPT, render_action_bar, render_flash_message
from curnt.display.refresh import configured_refresh_seconds, panel_default_refresh_seconds, panel_minimum_refresh_seconds
from curnt.module_policy import auto_foreground_enabled, conditional_display_sources, curnt_screen_refresh_triggers, module_condition_logic, module_conditions, refresh_minutes as module_refresh_minutes, refresh_triggers as module_refresh_triggers
from curnt.presentation_runtime import module_manager_for_config
from curnt.modules.registry import module_definition
from curnt.module_outputs import builtin_output_capabilities, custom_output_capabilities, configured_outputs
from curnt.integrations.home_assistant.light_state import HALightStateStore
from curnt.web_help import help_trigger, render_help_drawer
REFRESH_TRIGGER_LABELS, SETUP_STEPS, SORA_CSS = _ws.REFRESH_TRIGGER_LABELS, _ws.SETUP_STEPS, _ws.SORA_CSS
SystemProbe, time, TransportSetupAnalysis = _ws.SystemProbe, _ws.time, _ws.TransportSetupAnalysis
VERSION, WEATHER_FIELDS = _ws.VERSION, _ws.WEATHER_FIELDS
_best_matching_group, _browser_display_preview, _get = _ws._best_matching_group, _ws._browser_display_preview, _ws._get
_integration_groups, _stored_nina_entities = _ws._integration_groups, _ws._stored_nina_entities
printer_device_groups = _ws.printer_device_groups
html, json = _ws.html, _ws.json
load_module_configs, load_setup_state = _ws.load_module_configs, _ws.load_setup_state
read_private, urllib = _ws.read_private, _ws.urllib
def render_page(message: str = "", entities: list[dict[str, str]] | None = None, data: dict | None = None, csrf_token: str = "", username: str = "", discovery: DiscoveryResult | None = None, transport_setup: TransportSetupAnalysis | None = None, ha_states: list[dict] | None = None, active_page: str = "start", ha_connected: bool | None = None, ha_entity_count: int | None = None, ha_cache_updated_at: int | None = None, current_device_id: str = "", *, auxiliary_body: str | None = None, auxiliary_css: str = "", auxiliary_script: str = "", initial_module: str = "", badgeware_key: str = "") -> str:
    from curnt.edition import is_core
    core = is_core()
    if core and not badgeware_key:
        active_page = {"device": "multi", "diagnostics": "system", "developer": "system"}.get(active_page, active_page)
        if active_page not in {"start", "multi", "system"}:
            active_page = "start"
    if active_page == "design":
        active_page = "display"
    if active_page not in {"start", "display", "buttons", "device", "hardware", "multi", "system", "diagnostics", "apps", "modules", "developer", "applications", "applications_print", "applications_room", "applications_timer"}:
        active_page = "start"
    modules_workspace = active_page == "modules"
    def page_classes(page: str, *, first: bool = False, visible: bool = True) -> str:
        if ("hardware" if active_page == "device" else active_page) != page or not visible:
            return ""
        return " page-active" + (" page-first" if first else "")
    entities = entities or []
    ha_states = ha_states or []
    discovery = discovery or DiscoveryResult()
    transport_setup = transport_setup or TransportSetupAnalysis()
    data = (data or read_private())
    timezone = str(_get(data, "local", "timezone", default="Europe/Berlin"))
    modules = dict(data.get("modules", {}))
    display_design = "curnt" if _get(data, "display_design", "mode", default="overview") == "curnt" else "overview"
    def mode_visibility(mode):
        return "" if display_design == mode else " hidden"
    report_schedule = _ws.view_schedule_from_config(data)
    entities_data = dict(data.get("entities", {}))
    if str(entities_data.get("printer", "")).startswith("curnt.prusalink_"):
        entities_data.pop("printer", None)
        entities_data.update(dict(data.get("printer", {}).get("ha_entities", {}) or {}))
    wifi_data = dict(data.get("wifi_qr", {}))
    def enabled(module_id: str, default=True) -> bool:
        if module_id in modules:
            return bool(dict(modules[module_id]).get("enabled", default))
        return bool(default)
    def value(name: str, default="") -> str:
        return html.escape(str(entities_data.get(name, default)), quote=True)
    def module_card(module_id: str, label: str, description: str) -> str:
        state = enabled(module_id)
        return (
            f'<div class="module-row" data-module-row="{module_id}">'
            f'<button type="button" class="module-open" data-open-module="{module_id}" aria-label="{html.escape(label)} konfigurieren">'
            f'<span class="module-copy"><b>{html.escape(label)}</b><small>{html.escape(description)}</small></span></button>'
            f'<label class="module-switch" title="Modul aktivieren oder deaktivieren">'
            f'<input type="checkbox" name="module_{module_id}" data-module-toggle="{module_id}"{" checked" if state else ""}>'
            f'<span class="module-switch-label" data-module-switch-label>{"AN" if state else "AUS"}</span>'
            f'<span class="module-switch-track" aria-hidden="true"><span class="module-switch-knob"></span></span></label>'
            f'<span class="module-row-actions"><button type="button" class="module-configure-button" data-open-module="{module_id}" aria-label="{html.escape(label)} konfigurieren">Konfigurieren&nbsp; ›</button></span>'
            f'</div>'
        )
    def entity_field(name: str, label: str, help_text: str = "", *, empty_label: str = "Bitte auswählen", auto_select: bool = True, preferred_device: str = "") -> str:
        current = str(entities_data.get(name, ""))
        candidates = discovery.candidates.get(name, [])
        if auto_select and not current and len(candidates) == 1:
            current = candidates[0].entity_id
            entities_data[name] = current
        suggestion_html = ""
        if candidates:
            def suggestion_button(candidate) -> str:
                return (
                    f'<button type="button" class="entity-suggestion" data-entity-value="{html.escape(candidate.entity_id, quote=True)}">'
                    f'<b>{html.escape(candidate.name)}</b><small>{html.escape(candidate.entity_id)}</small></button>'
                )
            primary = "".join(suggestion_button(candidate) for candidate in candidates[:3])
            remaining = ""
            if len(candidates) > 3:
                remaining = (
                    f'<details class="entity-suggestions-more"><summary>Weitere {len(candidates) - 3} anzeigen</summary>'
                    + "".join(suggestion_button(candidate) for candidate in candidates[3:]) + '</details>'
                )
            suggestion_html = (
                f'<details class="entity-suggestions entity-picker-addon"><summary>{len(candidates)} passende Sensoren gefunden · Vorschläge anzeigen</summary>'
                f'<div class="entity-suggestions-list">{primary}{remaining}</div></details>'
            )
        hint = help_text
        if not candidates:
            hint += (" " if hint else "") + "Suche in Home Assistant oder trage die Entity-ID direkt ein."
        return (
            f'<label class="entity-picker-label">{html.escape(label)}'
            f'<div class="entity-picker" data-entity-picker data-field="{html.escape(name, quote=True)}" data-device="{html.escape(preferred_device, quote=True)}">'
            f'<input name="{html.escape(name, quote=True)}" value="{html.escape(current, quote=True)}" placeholder="{html.escape(empty_label, quote=True)}" autocomplete="off" spellcheck="false" data-entity-input>'
            f'<div class="entity-search-results" data-entity-results hidden></div><span class="entity-validation" data-entity-validation></span></div>'
            f'{suggestion_html}<small>{html.escape(hint)}</small></label>'
        )
    transport_config = dict(data.get("public_transport", {}))
    existing_directions = [item for item in transport_config.get("directions", []) if isinstance(item, dict)]
    transport_rows: list[str] = []
    if transport_setup.available:
        for sample in transport_setup.samples:
            line_text = ", ".join(sample.lines) or "–"
            selected_group = ""
            for index, direction in enumerate(existing_directions, 1):
                destination = " ".join(sample.destination.casefold().split())
                terms = [" ".join(str(term).casefold().split()) for term in direction.get("destination_terms", [])]
                if any(destination == term or destination in term or term in destination for term in terms if term):
                    selected_group = str(index)
                    break
            options = '<option value="">Weitere Fahrten</option>' + ''.join(f'<option value="{index}"{" selected" if selected_group == str(index) else ""}>Fahrtrichtung {index}</option>' for index in range(1, 5))
            transport_rows.append(f'<tr><td><b>{html.escape(sample.destination)}</b><small>Linien: {html.escape(line_text)} · {sample.departures} Abfahrt(en)</small></td><td><select class="transport-group" data-destination="{html.escape(sample.destination, quote=True)}">{options}</select></td></tr>')
        direction_fields = []
        for index in range(1, 5):
            current = existing_directions[index-1] if index <= len(existing_directions) else {}
            label = html.escape(str(current.get("label", f"Fahrtrichtung {index}")), quote=True)
            maximum = html.escape(str(current.get("max_items", 3)), quote=True)
            terms = [str(term) for term in current.get("destination_terms", [])]
            hidden_terms = ''.join(f'<input type="hidden" name="transport_direction_terms_{index}" value="{html.escape(term, quote=True)}">' for term in terms)
            direction_fields.append(f'<div class="direction-card"><label>Bezeichnung {index}<input name="transport_direction_label_{index}" value="{label}" placeholder="z. B. Richtung Zentrum"></label><label>Maximale Abfahrten<input type="number" min="1" max="6" name="transport_direction_max_{index}" value="{maximum}"></label><div id="transport-terms-{index}">{hidden_terms}</div></div>')
        transport_assistant_html = '<p class="hint">Ordne jedes erkannte Ziel einer Fahrtrichtung zu. CURNT speichert ausschließlich deine bestätigte Auswahl.</p><input type="hidden" name="transport_direction_count" value="4"><div class="direction-grid">' + ''.join(direction_fields) + '</div><table class="transport-table"><thead><tr><th>Erkanntes Ziel</th><th>Anzeigegruppe</th></tr></thead><tbody>' + ''.join(transport_rows) + '</tbody></table><div class="preview"><b>Vorschau</b><div id="transport-preview"></div></div>'
    else:
        transport_assistant_html = f'<p class="hint">{html.escape(transport_setup.message or "Nach dem Laden der Home-Assistant-Daten erscheinen hier die erkannten Ziele.")}</p>'
    message_html = render_flash_message(message)
    if ha_connected is True:
        ha_state_label = "verbunden"
    elif ha_connected is False:
        ha_state_label = "nicht verbunden"
    else:
        ha_state_label = "nicht geprüft"
    # The start-page health verdict is completed after federation reachability
    # has been calculated below. Keep the banner state separate from health.
    start_health = "Alles läuft."
    start_health_class = "health-ok"
    start_health_details: list[str] = []
    # MeshCore configuration is composed from HTML fragments before the global
    # page translation pass. Translate those fragments explicitly as well.
    _mesh_en = str(_get(data, "local", "language", default="de")) == "en"
    _mesh_terms = {
        "Bitte auswählen": "Please select", "Kein gekoppelter Companion": "No paired companion",
        "Beleuchtung": "Lighting", "Effekt": "Effect", "Pulsieren": "Pulse",
        "Peak – 80 % → aus": "Peak – 80% → off", "Farbe": "Color", "Prio": "Priority",
        "Overview-Leuchtdauer (s)": "Overview lighting duration (s)",
        "CURNT-Mode-Leuchtdauer (s)": "CURNT Mode lighting duration (s)",
        "Die Dauer zählt ab dem Moment, in dem die Nachricht auf dem jeweiligen Display tatsächlich dargestellt wird.": "The duration starts when the message is actually displayed on the respective screen.",
        "Peak startet sofort mit 80 % und fadet innerhalb einer Sekunde vollständig aus. Eine Leuchtdauer ist dafür nicht konfigurierbar.": "Peak starts immediately at 80% and fades out completely within one second. Duration cannot be configured for this effect.",
        "Peak startet sofort mit 80 % und fadet innerhalb einer Sekunde vollständig aus.": "Peak starts immediately at 80% and fades out completely within one second.",
        "Wähle oben deinen Companion aus und lade seine Channels.": "Select your companion above and load its channels.",
        "Datenquelle: MeshCore Bluetooth Companion": "Data source: MeshCore Bluetooth companion",
        "CURNT hält keine dauerhafte Bluetooth-Verbindung. Es verbindet sich nur zum Abruf neuer Nachrichten, synchronisiert Direktnachrichten und Channels und trennt danach wieder.": "CURNT does not maintain a permanent Bluetooth connection. It connects only to retrieve new messages, synchronizes direct messages and channels, then disconnects.",
        "Kopplung erfolgt einmalig unter Gerät → Hardware → Bluetooth-Companions.": "Pair once under Device → Hardware → Bluetooth companions.",
        "Prüfintervall (Sekunden)": "Polling interval (seconds)",
        "Zwischen den Abrufen besteht keine BLE-Verbindung.": "No BLE connection is maintained between polls.",
        "Nachrichten auswählen": "Select messages", "Wie funktioniert die MeshCore-Beleuchtung?": "How does MeshCore lighting work?",
        "Direktnachrichten": "Direct messages", "Nachrichten an diesen MeshCore-Companion anzeigen.": "Show messages addressed to this MeshCore companion.",
        "Nachrichten aus ausgewählten MeshCore-Channels anzeigen.": "Show messages from selected MeshCore channels.",
        "Lade die Channels direkt vom ausgewählten Companion. Ein Neustart ist dafür nicht nötig.": "Load channels directly from the selected companion. No restart is required.",
        "Channels vom Companion laden": "Load channels from companion",
        "CURNT-Standardscreen": "Default CURNT screen", "Nachrichtenkunst": "Message art", "Letzte Nachricht": "Latest message",
        "Channel-Verlauf – bei neuer Nachricht wechseln": "Channel history – switch on new message",
        "Alle ausgewählten Channels gemeinsam": "All selected channels together",
        "Dieser Screen wird verwendet, wenn MeshCoreTastic im CURNT Mode normal gewählt oder als Standardmodul gesetzt ist.": "This screen is used when MeshCoreTastic is selected normally in CURNT Mode or set as the default module.",
        "Nachrichten für Kunst": "Messages for art", "Pool der letzten passenden Nachrichten für die Nachrichtenkunst.": "Pool of recent matching messages for message art.",
        "Neu im Overview (Sekunden)": "New in Overview (seconds)", "Darstellung": "Layout",
        "Kompakt – 5 × 1 Zeile": "Compact – 5 × 1 line", "Ausführlich – 3 × 2 Zeilen + Uhrzeit": "Detailed – 3 × 2 lines + time",
        "Anzeigedauer (Sekunden)": "Display duration (seconds)",
        "Neue Nachrichten erscheinen als Einzelnachricht und danach kehrt CURNT zum normalen Screen zurück.": "New messages appear individually, then CURNT returns to the normal screen.",
        "Vorzeitig bestätigen": "Acknowledge early",
        "Wenn Tasten oder Touchsensoren vorhanden sind, kann die Nachricht damit vor Ablauf der Anzeigedauer geschlossen werden.": "If buttons or touch sensors are available, they can dismiss the message before its display duration ends.",
        "Rot": "Red", "Grün": "Green", "Blau": "Blue", "Gelb": "Yellow", "Weiß": "White", "Lila": "Purple", "Türkis": "Cyan",
    }
    def _mesh_translate(fragment: str) -> str:
        if not _mesh_en:
            return fragment
        for original, translated in sorted(_mesh_terms.items(), key=lambda item: -len(item[0])):
            fragment = fragment.replace(original, translated)
        return fragment
    # MeshCoreTastic uses a paired Bluetooth companion only during short pull sessions.
    _mesh_cfg = dict(dict(data.get("modules", {})).get("meshcoretastic", {}))
    try:
        if core:
            raise RuntimeError("Bluetooth nicht Teil der Core Edition")
        from curnt.integrations.bluetooth import BluetoothManager
        # Rendering HTML must never query BlueZ once per paired companion.
        # The saved companion catalog is sufficient for selector options;
        # live connection status belongs to the explicit hardware/status view.
        _all_paired_companions = [x for x in BluetoothManager(CONFIG_PATH.parent).store.load() if x.paired]
        _mesh_companions = [x for x in _all_paired_companions if x.enabled]
    except Exception:
        _all_paired_companions = []
        _mesh_companions = []
    try:
        import json as _mesh_json
        _mesh_state = _mesh_json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8"))
    except Exception:
        _mesh_state = {}
    from curnt.modules.meshcoretastic.channels import channel_key as _mesh_channel_key
    _channels = []
    for _raw_channel in _mesh_state.get("channels", []):
        if not isinstance(_raw_channel, dict):
            continue
        _ch=dict(_raw_channel)
        _key=str(_ch.get("key") or _mesh_channel_key(_ch.get("name"), _ch.get("secret")))
        if not _key:
            continue
        _ch["key"]=_key; _ch["id"]=_key
        if not any(str(_existing.get("key")) == _key for _existing in _channels):
            _channels.append(_ch)
    _selected_channels = {str(x) for x in _mesh_cfg.get("channel_ids", [])}
    # Compatibility for one save cycle: old configs selected Companion slots.
    for _ch in _channels:
        if str(_ch.get("index")) in _selected_channels:
            _selected_channels.add(str(_ch.get("key")))
    _companion_options = ''.join('<option value="'+html.escape(x.companion_id,quote=True)+'"'+(' selected' if str(_mesh_cfg.get("companion_id", ""))==x.companion_id else '')+'>'+html.escape(x.name)+' · '+html.escape(x.address)+'</option>' for x in _mesh_companions)
    _companion_options = ('<option value="">'+_mesh_translate('Bitte auswählen')+'</option>'+_companion_options) if _companion_options else '<option value="">'+_mesh_translate('Kein gekoppelter Companion')+'</option>'
    _light_rules = {str(r.get("source", "")): dict(r) for r in _mesh_cfg.get("lighting_rules", []) if isinstance(r, dict)}
    # Carry an old slot-based lighting rule into its current stable channel key.
    for _ch in _channels:
        _legacy="channel:"+str(_ch.get("index"))
        _stable="channel:"+str(_ch.get("key"))
        if _stable not in _light_rules and _legacy in _light_rules:
            _light_rules[_stable]={**_light_rules[_legacy], "source":_stable}
    _colors = (("red","Rot"),("green","Grün"),("blue","Blau"),("yellow","Gelb"),("white","Weiß"),("purple","Lila"),("cyan","Türkis"))
    def _light_fields(source_key: str, suffix: str) -> str:
        rule=_light_rules.get(source_key,{})
        enabled=bool(rule.get("enabled",False))
        options=''.join('<option value="'+key+'"'+(' selected' if str(rule.get("color","white"))==key else '')+'>'+label+'</option>' for key,label in _colors)
        effect=str(rule.get("effect","pulse") or "pulse").strip().lower()
        if effect not in {"pulse","peak"}: effect="pulse"
        return _mesh_translate('<div class="meshcore-light-settings" data-meshcore-light>'
                '<label class="meshcore-light-toggle"><input type="checkbox" data-meshcore-light-toggle name="meshcore_light_enabled__'+suffix+'"'+(' checked' if enabled else '')+'> <b>Beleuchtung</b></label>'+
                '<div class="meshcore-light-details" data-meshcore-light-details'+('' if enabled else ' hidden')+'><div class="grid">'
                '<label>Effekt<select data-meshcore-light-effect name="meshcore_light_effect__'+suffix+'"><option value="pulse"'+(' selected' if effect=='pulse' else '')+'>Pulsieren</option><option value="peak"'+(' selected' if effect=='peak' else '')+'>Peak – 80 % → aus</option></select></label>'
                '<label>Farbe<select name="meshcore_light_color__'+suffix+'">'+options+'</select></label>'
                '<label>Prio<input type="number" min="0" max="100" name="meshcore_light_priority__'+suffix+'" value="'+html.escape(str(int(rule.get("priority",0) or 0)))+'"></label>'
                '<label data-meshcore-light-duration'+(' hidden' if effect=='peak' else '')+'>Overview-Leuchtdauer (s)<input type="number" min="1" max="3600" name="meshcore_light_overview_seconds__'+suffix+'" value="'+html.escape(str(int(rule.get("overview_seconds",60) or 60)))+'"></label>'
                '<label data-meshcore-light-duration'+(' hidden' if effect=='peak' else '')+'>CURNT-Mode-Leuchtdauer (s)<input type="number" min="1" max="3600" name="meshcore_light_curnt_seconds__'+suffix+'" value="'+html.escape(str(int(rule.get("curnt_seconds",60) or 60)))+'"></label>'
                '</div><small data-meshcore-pulse-hint'+(' hidden' if effect=='peak' else '')+'>Die Dauer zählt ab dem Moment, in dem die Nachricht auf dem jeweiligen Display tatsächlich dargestellt wird.</small><small data-meshcore-peak-hint>Peak startet sofort mit 80 % und fadet innerhalb einer Sekunde vollständig aus. Eine Leuchtdauer ist dafür nicht konfigurierbar.</small></div></div>')
    def _channel_label(value: object) -> str:
        name = str(value or "").strip()
        return name if name.startswith("#") else "#" + name
    _channel_rows = ''.join('<div class="module-card meshcore-source-card"><div class="meshcore-source-head"><label><input type="checkbox" name="meshcore_channel_id" value="'+html.escape(str(x.get("id")),quote=True)+'"'+(' checked' if str(x.get("id")) in _selected_channels else '')+'> <b>'+html.escape(_channel_label(x.get("name") or ("Channel "+str(x.get("id")))))+'</b></label><small>Slot '+html.escape(str(x.get("index", "?")))+'</small></div>'+_light_fields("channel:"+str(x.get("id")), "channel_"+str(x.get("id")))+'</div>' for x in _channels) or '<p class="hint">'+_mesh_translate('Wähle oben deinen Companion aus und lade seine Channels.')+'</p>'
    _ack = bool(_mesh_cfg.get("message_ack_enabled", str(_mesh_cfg.get("message_visibility_mode","timer")) == "ack"))
    _mesh_layout = str(_mesh_cfg.get("overview_message_layout", "compact")).strip().lower()
    if _mesh_layout not in {"compact", "detailed"}: _mesh_layout = "compact"
    _mesh_outputs = configured_outputs(_mesh_cfg, builtin_output_capabilities(module_definition("meshcoretastic")))
    meshcoretastic_config_html = (
        '<style>.meshcore-source-card{display:block!important;padding:14px 0!important;border-bottom:1px solid var(--line)!important}.meshcore-source-head{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:16px}.meshcore-source-head label{display:flex;align-items:center;gap:8px;margin:0;min-width:0}.meshcore-source-head small{margin:0;white-space:nowrap}.meshcore-source-description{display:block;margin:5px 0 0 28px;color:var(--muted);font-weight:400;line-height:1.4}.meshcore-light-settings{display:block;margin:8px 0 0;padding:0 0 0 28px;border-top:0}.meshcore-light-toggle{display:flex!important;align-items:center;gap:8px;margin:0;font-weight:600}.meshcore-light-details{display:none;margin-top:10px;padding:0;border-top:0}.meshcore-light-details.is-open{display:block}.meshcore-light-settings:has([data-meshcore-light-toggle]:checked)>.meshcore-light-details{display:block}.meshcore-light-details [data-meshcore-peak-hint]{display:none}.meshcore-light-details [data-meshcore-pulse-hint]{display:block}.meshcore-light-details.is-peak [data-meshcore-light-duration]{display:none!important}.meshcore-light-details.is-peak [data-meshcore-peak-hint]{display:block}.meshcore-light-details.is-peak [data-meshcore-pulse-hint]{display:none}.meshcore-light-details .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;max-width:none}@media(max-width:700px){.meshcore-source-head{grid-template-columns:1fr}.meshcore-source-head small{padding-left:28px}.meshcore-light-details .grid{grid-template-columns:1fr}}</style>'
        '<div class="hardware-note"><b>Datenquelle: MeshCore Bluetooth Companion</b><p class="hint">CURNT hält keine dauerhafte Bluetooth-Verbindung. Es verbindet sich nur zum Abruf neuer Nachrichten, synchronisiert Direktnachrichten und Channels und trennt danach wieder.</p></div>'
        '<div class="grid"><label>MeshCore-Companion<select id="meshcore-companion" name="meshcore_companion_id">'+_companion_options+'</select><small>Kopplung erfolgt einmalig unter Gerät → Hardware → Bluetooth-Companions.</small></label>'
        '<label>Prüfintervall (Sekunden)<input type="number" min="30" max="3600" name="meshcore_poll_seconds" value="'+html.escape(str(int(_mesh_cfg.get("poll_seconds",60) or 60)))+'"><small>Zwischen den Abrufen besteht keine BLE-Verbindung.</small></label></div>'
        '<h3>Nachrichten auswählen</h3><p class="hint">'+help_trigger('meshcore-lighting', 'Wie funktioniert die MeshCore-Beleuchtung?')+'</p>'
        '<div class="module-card meshcore-source-card"><div class="meshcore-source-head"><label><input type="checkbox" name="meshcore_receive_direct"'+(' checked' if bool(_mesh_cfg.get("receive_direct",True)) else '')+'> <b>Direktnachrichten</b></label></div><small class="meshcore-source-description">Nachrichten an diesen MeshCore-Companion anzeigen.</small>'+_light_fields("direct","direct")+'</div>'
        '<label class="module-card"><input type="checkbox" name="meshcore_receive_channels"'+(' checked' if bool(_mesh_cfg.get("receive_channels",True)) else '')+'><span><b>Channels</b><small>Nachrichten aus ausgewählten MeshCore-Channels anzeigen.</small></span></label>'
        '<h3>Channels</h3><p class="hint">Lade die Channels direkt vom ausgewählten Companion. Ein Neustart ist dafür nicht nötig.</p><button type="button" class="secondary" id="meshcore-load-channels">Channels vom Companion laden</button><p class="hint" id="meshcore-channel-status"></p><div id="meshcore-channel-list">'+_channel_rows+'</div>'+ 
        '<h3>Anzeige</h3>'
        '<div class="grid"><label>CURNT-Standardscreen<select name="meshcore_curnt_default_screen"><option value="art"'+(' selected' if str(_mesh_cfg.get("curnt_default_screen", _mesh_cfg.get("curnt_display_style","art")))=='art' else '')+'>Nachrichtenkunst</option><option value="latest"'+(' selected' if str(_mesh_cfg.get("curnt_default_screen", _mesh_cfg.get("curnt_display_style","art"))) in {'latest','message'} else '')+'>Letzte Nachricht</option><option value="channel"'+(' selected' if str(_mesh_cfg.get("curnt_default_screen","art"))=='channel' else '')+'>Channel-Verlauf – bei neuer Nachricht wechseln</option><option value="mixed"'+(' selected' if str(_mesh_cfg.get("curnt_default_screen","art"))=='mixed' else '')+'>Alle ausgewählten Channels gemeinsam</option></select><small>Dieser Screen wird verwendet, wenn MeshCoreTastic im CURNT Mode normal gewählt oder als Standardmodul gesetzt ist.</small></label>'
        '<label>Nachrichten für Kunst<input type="number" min="5" max="100" name="meshcore_art_message_count" value="'+html.escape(str(int(_mesh_cfg.get("art_message_count",25) or 25)))+'"><small>Pool der letzten passenden Nachrichten für die Nachrichtenkunst.</small></label></div>'
        '<h3>Bei neuer Nachricht</h3>'
        '<div data-meshcore-output-settings="overview"'+('' if 'overview' in _mesh_outputs else ' hidden')+'><div class="grid"><label>Neu im Overview (Sekunden)<input type="number" min="30" max="3600" name="meshcore_overview_message_seconds" value="'+html.escape(str(int(_mesh_cfg.get("overview_message_seconds",300) or 300)))+'"></label>'
        '<label>Darstellung<select name="meshcore_overview_message_layout"><option value="compact"'+(' selected' if _mesh_layout == 'compact' else '')+'>Kompakt – 5 × 1 Zeile</option><option value="detailed"'+(' selected' if _mesh_layout == 'detailed' else '')+'>Ausführlich – 3 × 2 Zeilen + Uhrzeit</option></select></label></div></div>'
        '<div data-meshcore-output-settings="curnt"'+('' if 'curnt' in _mesh_outputs else ' hidden')+'><div class="grid"><label>Anzeigedauer (Sekunden)<input type="number" min="30" max="3600" name="meshcore_message_seconds" value="'+html.escape(str(int(_mesh_cfg.get("message_seconds",60) or 60)))+'"><small>Neue Nachrichten erscheinen als Einzelnachricht und danach kehrt CURNT zum normalen Screen zurück.</small></label></div>'
        '<label class="module-card"><input type="checkbox" name="meshcore_message_ack_enabled"'+(' checked' if _ack else '')+'><span><b>Vorzeitig bestätigen</b><small>Wenn Tasten oder Touchsensoren vorhanden sind, kann die Nachricht damit vor Ablauf der Anzeigedauer geschlossen werden.</small></span></label></div>'
    )
    meshcoretastic_config_html = _mesh_translate(meshcoretastic_config_html)
    from curnt.features import home_assistant_enabled, HA_MODULE_IDS
    _ha_enabled = home_assistant_enabled(data)
    _visible_modules = [item for item in MODULES if _ha_enabled or item[0] not in HA_MODULE_IDS or item[0] in {"spotify", "printer"}]
    module_cards = "".join(module_card(*item) for item in _visible_modules)
    views_cfg = dict(data.get("views", {}))
    def view_cfg(view_id: str, default_priority: int) -> dict:
        raw = dict(views_cfg.get(view_id, {}))
        return {
            "enabled": bool(raw.get("enabled", True)),
            "priority": int(raw.get("priority", default_priority)),
            "max": max(1, min(6, int(raw.get("max_visible_modules", 3)))),
            "show_time": bool(raw.get("show_time", raw.get("show_datetime", True))),
        }
    morning_view = view_cfg("morning", 30)
    day_view = view_cfg("day", 10)
    evening_view = view_cfg("evening", 30)
    custom_registry = ModuleRegistry(MODULE_REGISTRY_PATH)
    custom_configs = load_module_configs(data)
    # One immutable manifest snapshot per HTML request; avoid repeated directory scans.
    custom_manifests = custom_registry.list()
    initial_module = initial_module if modules_workspace and initial_module in ({item[0] for item in _visible_modules} | {item.id for item in custom_manifests}) else ""
    editor_hidden = " hidden" if initial_module else ""
    def module_hidden(module_id: str) -> str:
        return "" if initial_module == module_id else " hidden"
    custom_rows = []
    for item in custom_manifests:
        current = dict(custom_configs.get(item.id, {}))
        custom_rows.append(
            f'<div class="custom-row"><span><b>{html.escape(item.name)}</b><small>{html.escape(item.description)}</small></span>'
            f'<strong>{"Bereit" if bool(current.get("enabled", False)) else "Deaktiviert"}</strong></div>'
        )
    custom_module_summary = "".join(custom_rows) or '<p class="hint">Noch keine eigenen Module installiert.</p>'
    custom_module_cards: list[str] = []
    custom_module_drawers: list[str] = []
    for item in custom_manifests:
        current = dict(custom_configs.get(item.id, {}))
        enabled_now = bool(current.get("enabled", False))
        def _walk_elements(elements):
            for element in elements:
                yield element
                yield from _walk_elements(getattr(element, "children", ()))
        all_elements = list(_walk_elements(tuple(item.layout) + tuple(item.overview_layout) + tuple(item.curnt_layout)))
        feature_names = []
        if any(getattr(element, "type", "") == "image" for element in all_elements): feature_names.append("Grafiken")
        if item.remote_assets: feature_names.append("Remote Assets")
        if any(getattr(element, "value_map", ()) for element in all_elements): feature_names.append("Lookup")
        if any(getattr(element, "type", "") == "list" for element in all_elements): feature_names.append("Listen")
        if any(getattr(element, "transforms", ()) for element in all_elements): feature_names.append("Transformationen")
        if item.preview_entities or item.preview_config: feature_names.append("Testdaten")
        if item.led_state is not None: feature_names.append("LED-Zustände")
        compatibility_bits = [f"API {item.api_version}"]
        if item.compatibility_min_curnt:
            compatibility_bits.append(f"CURNT ≥ {item.compatibility_min_curnt}")
        compatibility_line = " · ".join(compatibility_bits)
        feature_line = " · ".join(feature_names) if feature_names else "Basislayout"
        custom_module_cards.append(
            f'<div class="module-row" data-module-row="{html.escape(item.id, quote=True)}" data-custom-module-row>'
            f'<button type="button" class="module-open" data-open-module="{html.escape(item.id, quote=True)}"><span class="module-copy"><b>{html.escape(item.name)}</b><small>{html.escape(item.description)} · Eigenes Modul</small></span></button>'
            f'<input type="hidden" name="custom_module_present_{html.escape(item.id, quote=True)}" value="1">'
            f'<label class="module-switch"><input type="checkbox" name="custom_module_enabled_{html.escape(item.id, quote=True)}" data-module-toggle="{html.escape(item.id, quote=True)}" data-custom-module-toggle="{html.escape(item.id, quote=True)}" data-save-scope="module_switch:{html.escape(item.id, quote=True)}"{" checked" if enabled_now else ""}><span class="module-switch-label" data-module-switch-label>{"AN" if enabled_now else "AUS"}</span><span class="module-switch-track"><span class="module-switch-knob"></span></span></label>'
            f'<span class="module-row-actions"><button type="button" class="module-configure-button" data-open-module="{html.escape(item.id, quote=True)}">Konfigurieren&nbsp; ›</button></span></div>'
        )
        field_html: list[str] = []
        for field in item.config_fields:
            current_value = current.get(field.key, field.default if field.default is not None else "")
            description = f'<small>{html.escape(field.description)}</small>' if field.description else ""
            required = " required" if field.required else ""
            field_name = f'field_{item.id}_{field.key}'
            if field.type == "boolean":
                control = f'<input type="checkbox" name="{html.escape(field_name, quote=True)}"{" checked" if bool(current_value) else ""}>'
            elif field.type == "select":
                options = "".join(f'<option value="{html.escape(option, quote=True)}"{" selected" if str(current_value)==option else ""}>{html.escape(option)}</option>' for option in field.options)
                control = f'<select name="{html.escape(field_name, quote=True)}">{options}</select>'
            elif field.type == "number":
                control = f'<input type="number" name="{html.escape(field_name, quote=True)}" value="{html.escape(str(current_value), quote=True)}"{required}>'
            elif field.type == "entity":
                control = (
                    f'<div class="entity-picker" data-entity-picker data-field="" data-domain="{html.escape(field.entity_domain or "", quote=True)}">'
                    f'<input name="{html.escape(field_name, quote=True)}" value="{html.escape(str(current_value), quote=True)}" placeholder="HA-Entity suchen oder direkt eingeben" autocomplete="off" spellcheck="false" data-entity-input{required}>'
                    f'<div class="entity-search-results" data-entity-results hidden></div><span class="entity-validation" data-entity-validation></span></div>'
                    f'<small>Suche in Home Assistant; manuelle Entity-ID bleibt möglich. Erwartete Domain: {html.escape(field.entity_domain or "beliebig")}.</small>'
                )
            else:
                control = f'<input name="{html.escape(field_name, quote=True)}" value="{html.escape(str(current_value), quote=True)}"{required}>'
            field_html.append(f'<label>{html.escape(field.label)}{control}{description}</label>')
        selected_triggers = list(current.get("refresh_triggers", []))[:2]
        entity_fields = [field for field in item.config_fields if field.type == "entity"]
        def _custom_trigger_options(selected: str) -> str:
            return '<option value="">Kein Trigger</option>' + "".join(f'<option value="{html.escape(field.key, quote=True)}"{" selected" if selected == field.key else ""}>{html.escape(field.label)}</option>' for field in entity_fields)
        declared_refresh_minutes = getattr(item, "refresh_every_minutes", None)
        refresh_minutes = int(declared_refresh_minutes or current.get("refresh_minutes", 5) or 5)
        configured_visibility = current.get("visibility", ("morning", "day", "evening"))
        if not isinstance(configured_visibility, (list, tuple)):
            configured_visibility = ("morning", "day", "evening")
        selected_visibility = {str(view) for view in configured_visibility}
        visibility_labels = {"morning": "Morgenreport", "day": "Tagesansicht", "evening": "Abendreport"}
        visibility_controls = "".join(
            f'<label class="view-checkbox"><input type="checkbox" name="custom_{html.escape(item.id, quote=True)}_visibility" value="{view}"{" checked" if view in selected_visibility else ""}> {visibility_labels[view]}</label>'
            for view in ("morning", "day", "evening")
        )
        behavior_fields: list[str] = []
        auto_foreground_now = bool(current.get("auto_foreground", bool(getattr(item, "auto_foreground_default", False))))
        behavior_fields.append(
            f'<input type="hidden" name="custom_{html.escape(item.id, quote=True)}_auto_foreground_present" value="1"><label class="module-card"><input type="checkbox" name="custom_{html.escape(item.id, quote=True)}_auto_foreground"{" checked" if auto_foreground_now else ""}><span><b>Automatisch in den Vordergrund wechseln</b><small>Wenn die Anzeige-Bedingungen erfüllt sind, darf dieses Modul die CURNT-Standardanzeige automatisch verdrängen. Ausgeschaltet bleibt es weiterhin als Standard- oder manuell gewählte Ansicht nutzbar.</small></span></label>'
        )
        if bool(getattr(item, "live_capable", False)):
            behavior_fields.append(
                f'<label class="module-card"><input type="checkbox" name="custom_{html.escape(item.id, quote=True)}_live_enabled"{" checked" if bool(current.get("live_enabled", False)) else ""}><span><b>Live-Modus aktivieren</b><small>Hält Akku-Displays während eines Live-Ereignisses wach, damit Änderungen ohne die normale Deep-Sleep-Verzögerung angezeigt werden können. Dies erhöht während des Live-Zeitraums den Stromverbrauch.</small></span></label>'
            )
        visibility_markup = (
            '<fieldset class="module-view-targets"><legend>Overview-Ansichten</legend>'
            '<small>Wähle, in welchen Overview-Ansichten das Modul berücksichtigt wird.</small>'
            f'<div class="view-checkboxes">{visibility_controls}</div></fieldset>'
        )
        output_caps = custom_output_capabilities(item)
        selected_outputs = set(configured_outputs(current, output_caps))
        output_labels = (("overview", "Overview"), ("curnt", "CURNT Mode"), ("notification", "Benachrichtigungen"))
        output_controls = "".join(
            f'<label class="view-checkbox"{" hidden" if not output_caps.get(channel, False) else ""}><input type="checkbox" name="custom_{html.escape(item.id, quote=True)}_outputs" value="{channel}"'
            f'{" checked" if channel in selected_outputs else ""}{" disabled" if not output_caps.get(channel, False) else ""}> {label}</label>'
            for channel, label in output_labels
        )
        output_help = help_trigger("notifications", "Wie funktionieren Benachrichtigungen?") if output_caps.get("notification", False) else ""
        output_markup = (
            '<fieldset class="module-output-targets"><legend>Ausgabe</legend>'
            '<small>Die angebotenen Ausgabekanäle sind unabhängig kombinierbar.</small>'
            f'<input type="hidden" name="custom_{html.escape(item.id, quote=True)}_outputs_present" value="1">'
            f'<div class="view-checkboxes">{output_controls}</div>{output_help}</fieldset>'
        )
        if "conditions" in current:
            conditions = list(current.get("conditions", []))[:10]
        else:
            from curnt.module_sdk.config_store import default_conditions_for_config
            conditions = list(default_conditions_for_config(item, current))[:10]
        while len(conditions) < 10:
            conditions.append({})
        condition_rows = []
        for index, condition in enumerate(conditions, 1):
            entity_value = str(condition.get("entity_id", ""))
            attribute_value = str(condition.get("attribute", "state"))
            operator = str(condition.get("operator", "eq"))
            value_value = str(condition.get("value", ""))
            op_options = "".join(f'<option value="{key}"{" selected" if operator==key else ""}>{label}</option>' for key,label in (("eq","ist"),("ne","ist nicht"),("gt","größer als"),("gte","größer/gleich"),("lt","kleiner als"),("lte","kleiner/gleich"),("contains","enthält")))
            condition_rows.append(
                f'<div class="grid" data-custom-condition-row{"" if entity_value else " hidden"}><label>Entity {index}<div class="entity-picker" data-entity-picker><input name="custom_{html.escape(item.id, quote=True)}_condition_{index}_entity" value="{html.escape(entity_value, quote=True)}" placeholder="HA-Entity suchen oder direkt eingeben" autocomplete="off" data-entity-input><div class="entity-search-results" data-entity-results hidden></div></div></label>'
                f'<label>Attribut<input name="custom_{html.escape(item.id, quote=True)}_condition_{index}_attribute" value="{html.escape(attribute_value, quote=True)}" placeholder="state oder z. B. session.status"></label><label>Vergleich<select name="custom_{html.escape(item.id, quote=True)}_condition_{index}_operator">{op_options}</select></label><label>Wert<input name="custom_{html.escape(item.id, quote=True)}_condition_{index}_value" value="{html.escape(value_value, quote=True)}"></label><button type="button" class="secondary" data-custom-condition-remove>Entfernen</button></div>'
            )
        condition_logic = str(current.get("condition_logic", getattr(item, "default_condition_logic", "and")))
        enabled_value = "on" if enabled_now else ""
        fields_markup = "".join(field_html)
        asset_markup = ""
        if item.remote_assets:
            asset_state = custom_registry.asset_status(item.id)
            asset_markup = (
                '<details><summary>Externe Assets</summary>'
                f'<p class="hint">{asset_state["valid"]}/{asset_state["total"]} gültig · '
                f'{asset_state["missing"]} fehlend · {asset_state["invalid"]} ungültig. '
                'CURNT versucht Downloads bei Installation/Update maximal dreimal; danach nur noch auf deinen manuellen Aufruf.</p>'
                f'<button type="submit" class="secondary" name="module_id" value="{html.escape(item.id, quote=True)}" formaction="/modules/assets-reload" formnovalidate>Externe Assets neu laden</button></details>'
            )
        conditions_markup = "".join(condition_rows)
        behavior_items = [html.escape(item.description or "Dieses Zusatzmodul verwendet ausschließlich die im Modul deklarierten Daten und Darstellungsregeln.")]
        if item.relevance_when:
            behavior_items.append(f"Zusätzliche Relevanzregel des Moduls: <code>{html.escape(item.relevance_when)}</code>.")
        if getattr(item, "relevance_overview_when", ""):
            behavior_items.append(f"Overview-Relevanz: <code>{html.escape(item.relevance_overview_when)}</code>.")
        if getattr(item, "relevance_curnt_when", ""):
            behavior_items.append(f"CURNT-Mode-Relevanz: <code>{html.escape(item.relevance_curnt_when)}</code>.")
        behavior_items.append("Die von dir konfigurierten Anzeige-Bedingungen entscheiden zusätzlich, ob das Modul angeboten werden darf.")
        custom_behavior_markup = '<div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul>' + ''.join(f'<li>{entry}</li>' for entry in behavior_items) + '</ul></div>'
        logic_and = " selected" if condition_logic != "or" else ""
        logic_or = " selected" if condition_logic == "or" else ""
        trigger_one = _custom_trigger_options(selected_triggers[0] if len(selected_triggers) > 0 else "")
        trigger_two = _custom_trigger_options(selected_triggers[1] if len(selected_triggers) > 1 else "")
        custom_module_drawers.append(
            f'<section class="module-config page-section{page_classes("modules", visible=initial_module == item.id)}" data-page="modules" data-module="{html.escape(item.id, quote=True)}"{module_hidden(item.id)} data-custom-module-drawer>'
            f'<h2>{html.escape(item.name)}</h2><p class="hint">Eigenes Modul · Version {html.escape(item.version)} · {html.escape(compatibility_line)}</p><p class="hint">Verwendete API-2-Bausteine: {html.escape(feature_line)}</p>'
            f'<div class="custom-module-config-form" id="custom-module-config-{html.escape(item.id, quote=True)}">'
            f'<div class="module-flow-step"><h3>Welche Daten soll das Modul verwenden?</h3><p class="hint">Sensoren werden beim ersten Speichern für alle Geräte verfügbar. Änderungen für dieses Gerät bleiben gerätespezifisch.</p><div class="grid">{fields_markup}</div></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3>'
            f'{output_markup}{visibility_markup}</div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3>{"".join(behavior_fields)}'
            f'<details><summary>Modul anzeigen, wenn …</summary><p class="hint">Optional, bis zu zehn Bedingungen. {help_trigger("conditions", "Wie funktionieren Anzeige-Bedingungen?")}</p>{conditions_markup}<button type="button" class="secondary" data-custom-condition-add>+ Bedingung hinzufügen</button><label>Bedingungen erfüllen<select name="custom_{html.escape(item.id, quote=True)}_condition_logic"><option value="and"{logic_and}>Alle</option><option value="or"{logic_or}>Mindestens eine</option></select></label></details>'
            f'<details><summary>Aktualisierung</summary><div class="grid"><label>{"Modulintervall" if declared_refresh_minutes is not None else "Mindestintervall"}<input type="number" min="1" max="60" name="custom_{html.escape(item.id, quote=True)}_refresh_minutes" value="{refresh_minutes}"{" readonly" if declared_refresh_minutes is not None else ""}></label><label>Aktualisieren bei 1<select name="custom_{html.escape(item.id, quote=True)}_refresh_trigger_1">{trigger_one}</select></label><label>Aktualisieren bei 2<select name="custom_{html.escape(item.id, quote=True)}_refresh_trigger_2">{trigger_two}</select></label></div><small>{html.escape(("Dieses Modul fordert selbst alle " + str(declared_refresh_minutes) + " Minuten eine Neuauswertung an. " if declared_refresh_minutes is not None else "") + ("Modulinterne Aktualisierungsquellen: " + ", ".join(getattr(item, "refresh_on_event", ())) + ". " if getattr(item, "refresh_on_event", ()) else "") + "Anzeige-Bedingungen und die sichtbare Option Automatisch in den Vordergrund wechseln bestimmen die Präsentation.")}</small></details>'
            f'</div><details class="module-flow-explanation"><summary>Details zum Modul</summary>{asset_markup}{custom_behavior_markup}</details>'
            f'<div class="custom-module-actions"><button type="submit" class="secondary danger" name="module_id" value="{html.escape(item.id, quote=True)}" formaction="/modules/delete" formnovalidate onclick="return confirm(&quot;Modul wirklich entfernen?&quot;)">Modul entfernen</button></div></div></section>'
        )
    custom_module_cards_html = "".join(custom_module_cards)
    custom_module_drawers_html = "".join(custom_module_drawers)
    overview_view_modules = ("weather", "public_transport", "football", "warnings", "printer", "spotify", "meshcoretastic")
    module_visibility_state = {
        module_id: list(dict(modules.get(module_id, {})).get("visibility", ["morning", "day", "evening"]))
        for module_id in overview_view_modules
    }
    module_output_state = {}
    for module_id in overview_view_modules:
        definition = module_definition(module_id)
        caps = builtin_output_capabilities(definition) if definition is not None else {"overview": True, "curnt": True, "notification": False}
        cfg = dict(modules.get(module_id, {}))
        module_output_state[module_id] = {"capabilities": caps, "selected": list(configured_outputs(cfg, caps))}
    module_condition_state = {
        module_id: {
            "logic": module_condition_logic(data, module_id),
            "conditions": list(module_conditions(data, module_id))[:10],
            "explicit": "conditions" in dict(modules.get(module_id, {})),
        }
        for module_id, _, _ in MODULES
    }
    module_form_language = str(_get(data,"local","language",default="de")).lower()
    def module_outputs_html(module_id):
        return render_module_outputs(module_id, module_output_state[module_id], module_form_language)
    def module_views_html(module_id):
        return render_module_views(module_id, module_visibility_state[module_id], module_output_state[module_id], module_form_language)
    condition_entity_catalog = condition_entities(ha_states)
    condition_catalog_html = render_condition_catalog(condition_entity_catalog)
    def module_conditions_html(module_id):
        return render_module_conditions(module_id, module_condition_state[module_id], condition_entity_catalog)
    priority_allowed = [module_id for module_id, _, _ in _visible_modules if module_id != "warnings"] + [item.id for item in custom_manifests]
    from curnt.modules.layout import overview_slots, curnt_module_order
    overview_slot_ids = overview_slots(data, priority_allowed)
    priority_ids = curnt_module_order(data, priority_allowed)
    label_by_id = {module_id: label for module_id, label, _ in _visible_modules}
    label_by_id.update({item.id: item.name or item.id for item in custom_manifests})
    custom_manifest_by_id = {item.id: item for item in custom_manifests}

    notification_order_labels: list[str] = []
    warnings_cfg = dict(modules.get("warnings", {}))
    warnings_def = module_definition("warnings")
    warnings_caps = builtin_output_capabilities(warnings_def) if warnings_def is not None else {"notification": True}
    if enabled("warnings") and "notification" in configured_outputs(warnings_cfg, warnings_caps):
        notification_order_labels.append("NINA-Warnungen")
    for module_id in priority_ids:
        if module_id in custom_manifest_by_id:
            cfg = dict(custom_configs.get(module_id, {}))
            caps = custom_output_capabilities(custom_manifest_by_id[module_id])
            module_enabled = bool(cfg.get("enabled", False))
        else:
            cfg = dict(modules.get(module_id, {}))
            definition = module_definition(module_id)
            caps = builtin_output_capabilities(definition) if definition is not None else {"notification": False}
            module_enabled = enabled(module_id)
        if module_enabled and caps.get("notification", False) and "notification" in configured_outputs(cfg, caps):
            notification_order_labels.append(label_by_id.get(module_id, module_id))
    help_drawer_html = render_help_drawer(notification_order_labels, language=str(_get(data, "local", "language", default="de")))

    def display_availability_badge(module_id: str, *, mode: str) -> str:
        sources: list[str] = []
        if module_id in custom_manifest_by_id:
            manifest = custom_manifest_by_id[module_id]
            cfg = dict(custom_configs.get(module_id, {}))
            raw_conditions = cfg.get("conditions", ())
            if isinstance(raw_conditions, (list, tuple)) and any(
                isinstance(item, dict) and str(item.get("entity_id", "")).strip()
                for item in raw_conditions
            ):
                sources.append("condition")
            relevance = str(getattr(manifest, "relevance_overview_when" if mode == "overview" else "relevance_curnt_when", "") or "").strip()
            if relevance:
                sources.append("module")
        else:
            sources.extend(conditional_display_sources(data, module_id))
        if not sources:
            return ' <span class="display-availability display-availability-direct" title="Benötigt keine besondere Anzeige-Bedingung, um grundsätzlich berücksichtigt zu werden.">DIREKT VERFÜGBAR</span>'
        if "module" in sources and "condition" in sources:
            explanation = "Bedingt verfügbar · Modulregel und Anzeige-Bedingung"
        elif "condition" in sources:
            explanation = "Bedingt verfügbar · Anzeige-Bedingung"
        else:
            explanation = "Bedingt verfügbar · Modulregel"
        return f' <span class="display-availability display-availability-conditional" title="{html.escape(explanation, quote=True)}">BEDINGT VERFÜGBAR</span>'
    current_default_module = str(_get(data, "curnt_mode", "default_module", default="weather") or "weather")
    if current_default_module not in priority_allowed:
        current_default_module = "meshcoretastic" if "meshcoretastic" in priority_allowed else (priority_allowed[0] if priority_allowed else "")
    default_module_options = "".join(
        f'<option value="{html.escape(module_id, quote=True)}"{" selected" if module_id == current_default_module else ""}>{html.escape(label_by_id.get(module_id, module_id))}</option>'
        for module_id in priority_ids
    )
    # Initial UI order follows the same fallback placement as the interactive list.
    if current_default_module in priority_ids:
        priority_ids = [mid for mid in priority_ids if mid != current_default_module] + [current_default_module]
    priority_rows = []
    for index, module_id in enumerate(priority_ids):
        label = label_by_id.get(module_id, module_id)
        is_default = module_id == current_default_module
        priority_rows.append(
            f'<div class="priority-item{" priority-default" if is_default else ""}" draggable="{"false" if is_default else "true"}" data-priority-module="{html.escape(module_id, quote=True)}">'
            f'<button type="button" class="drag-handle" aria-label="{html.escape(label)} verschieben" title="Ziehen zum Sortieren"{" hidden" if is_default else ""}>⋮⋮</button>'
            f'<span class="priority-rank" aria-hidden="true">{index+2}.</span>'
            f'<span class="priority-name"><b>{html.escape(label)}</b>{display_availability_badge(module_id, mode="curnt")}</span>'
            f'<span class="priority-default-label"{"" if is_default else " hidden"}>Fallback</span>'
            f'<span class="priority-move"{" hidden" if is_default else ""}>'
            f'<button type="button" class="priority-up secondary" aria-label="{html.escape(label)} nach oben"{" disabled" if is_default or index==0 else ""}>↑</button>'
            f'<button type="button" class="priority-down secondary" aria-label="{html.escape(label)} nach unten"{" disabled" if is_default or index==len(priority_ids)-1 else ""}>↓</button>'
            f'</span></div>'
        )
    curnt_priorities = (
        '<input type="hidden" name="curnt_module_order" id="module-priority-order" '
        f'value="{html.escape(",".join(priority_ids), quote=True)}">'
        '<div id="module-priority-list" class="priority-sortable">' + ''.join(priority_rows) + '</div>'
    )

    overview_slot_rows = []
    for slot_index, slot in enumerate(overview_slot_ids):
        module_rows = []
        for module_index, module_id in enumerate(slot):
            label = label_by_id.get(module_id, module_id)
            default_badge = ' <span class="overview-default-badge">STANDARD</span>' if module_id == "weather" else ''
            availability = display_availability_badge(module_id, mode="overview")
            role_copy = ("Alternative to " if module_form_language == "en" else "Alternative zu ") + label_by_id.get(slot[0], slot[0]) if module_index else ""
            module_rows.append(
                f'<div class="overview-slot-module" draggable="true" data-overview-module="{html.escape(module_id, quote=True)}">'
                f'<button type="button" class="overview-drag-handle" aria-label="{html.escape(label)} verschieben" title="Ziehen zum Platzieren">⠿</button>'
                f'<span class="priority-name"><b>{html.escape(label)}</b>{default_badge}{availability}<small class="overview-role-copy" data-overview-role-copy{"" if module_index else " hidden"}>{html.escape(role_copy)}</small></span>'
                f'<details class="overview-move-menu"><summary aria-label="Aktionen für {html.escape(label)}">•••</summary><div>'
                f'<button type="button" class="overview-slot-up secondary"{" disabled" if slot_index==0 else ""}>Position weiter nach oben</button>'
                f'<button type="button" class="overview-slot-down secondary"{" disabled" if slot_index==len(overview_slot_ids)-1 else ""}>Position weiter nach unten</button>'
                f'<button type="button" class="overview-slot-merge secondary"{" hidden" if slot_index==0 else ""}>Als Alternative zur Position davor</button>'
                f'<button type="button" class="overview-member-up secondary"{" disabled" if module_index==0 else ""}>Innerhalb der Position nach oben</button>'
                f'<button type="button" class="overview-member-down secondary"{" disabled" if module_index==len(slot)-1 else ""}>Innerhalb der Position nach unten</button>'
                f'<button type="button" class="overview-member-split secondary"{" hidden" if len(slot)==1 else ""}>Als eigene Position anzeigen</button>'
                f'</div></details></div>'
            )
        overview_slot_rows.append(
            f'<div class="overview-slot" data-overview-slot>'
            f'<div class="overview-slot-head"><span class="overview-position-number"><span data-overview-slot-rank>{slot_index + 1:02d}</span></span></div>'
            + ''.join(module_rows) + '</div>'
        )
    overview_priorities = (
        '<input type="hidden" name="overview_slots" id="overview-slots" '
        f'value="{html.escape(";".join(",".join(slot) for slot in overview_slot_ids), quote=True)}">'
        '<p class="overview-system-note"><b>Wetter ist die Standardanzeige.</b><span>Warnungen werden bei Bedarf immer zuerst angezeigt.</span></p>'
        '<div id="overview-slot-list" class="overview-slot-list">' + ''.join(overview_slot_rows) + '</div>'
    )
    module_priorities = (
        '<div data-mode-only="overview"' + mode_visibility("overview") + '><div class="priority-editor-heading overview-priority-intro"><div><h3>Dein Overview</h3><p>Lege Reihenfolge und Alternativen für die Standardansicht fest.</p></div>'
        f'{help_trigger("module-order", "Wie funktionieren Reihenfolge und Prioritäten?")}</div>'
        + overview_priorities + '</div>'
        '<div data-mode-only="curnt"' + mode_visibility("curnt") + '><div class="priority-editor-heading"><div><h3>CURNT Mode</h3><p>Welches Modul erhält Vorrang?</p></div><span>Ziehen zum Sortieren</span></div>'
        '<p class="hint">Die Standardanzeige bleibt die Grundansicht.</p>'
        + curnt_priorities + '</div>'
    )
    refresh_rows=[]
    for module_id,label,_ in MODULES:
        cfg=dict(modules.get(module_id,{}))
        minutes=module_refresh_minutes(data, module_id, 5)
        selected=list(module_refresh_triggers(data, module_id))[:2]
        options=REFRESH_TRIGGER_LABELS.get(module_id,(("visible_content","Sichtbarer Inhalt"),))
        opts1='<option value="">Keine zusätzliche Änderungsquelle</option>'+''.join(f'<option value="{html.escape(key,quote=True)}"{" selected" if len(selected)>0 and selected[0]==key else ""}>{html.escape(label2)}</option>' for key,label2 in options)
        opts2='<option value="">Keine zweite Änderungsquelle</option>'+''.join(f'<option value="{html.escape(key,quote=True)}"{" selected" if len(selected)>1 and selected[1]==key else ""}>{html.escape(label2)}</option>' for key,label2 in options)
        definition = module_definition(module_id)
        intrinsic_policy = getattr(definition, "refresh_policy", None) if definition is not None else None
        intrinsic_cadence = getattr(intrinsic_policy, "cadence_minutes", None)
        intrinsic_summary = str(getattr(definition, "refresh_summary", "") or "") if definition is not None else ""
        interval_help = intrinsic_summary or "Frühestens nach diesem Zeitraum darf das Modul regulär erneut geprüft werden. Ereignis-Trigger dürfen früher neu bewerten; die physische Hardwaregrenze und der finale Bildvergleich bleiben immer wirksam."
        refresh_explicit = "1" if ("refresh_triggers" in cfg or (intrinsic_cadence is None and "refresh_minutes" in cfg)) else "0"
        module = module_manager_for_config(data).get(module_id)
        visibility_seconds = int(module.settings.visibility_seconds if module is not None else 30)
        visibility_minutes = visibility_seconds / 60.0
        visibility_value = str(int(visibility_minutes)) if visibility_minutes.is_integer() else str(round(visibility_minutes, 2))
        visibility_explicit = "1" if "visibility_seconds" in cfg else "0"
        refresh_rows.append(
            f'<div class="priority-row refresh-row" data-priority-module="{module_id}">'
            f'<input type="hidden" name="module_refresh_explicit_{module_id}" value="{refresh_explicit}" data-refresh-explicit="{module_id}">'
            f'<input type="hidden" name="module_visibility_seconds_explicit_{module_id}" value="{visibility_explicit}" data-visibility-explicit="{module_id}">'
            f'<span class="refresh-module-name"><b>{html.escape(label)}</b></span>'
            f'<div class="refresh-controls"><input type="hidden" name="module_auto_foreground_present_{module_id}" value="1"><div class="refresh-policy-controls">'
            f'<label><span>Aktualisieren bei</span><select name="module_refresh_trigger_{module_id}_1" data-refresh-policy="{module_id}">{opts1}</select></label>'
            f'<label><span>Zweite Änderungsquelle</span><select name="module_refresh_trigger_{module_id}_2" data-refresh-policy="{module_id}">{opts2}</select></label>'
            f'<label class="unit-field refresh-interval"><span>{"Modulintervall" if intrinsic_cadence is not None else "Mindestintervall"}</span><span class="unit-control">'
            f'<input type="number" min="1" max="60" name="module_refresh_minutes_{module_id}" value="{minutes}" data-refresh-policy="{module_id}" aria-label="Mindestintervall Minuten"{" readonly" if intrinsic_cadence is not None else ""}>'
            f'<em>Minuten</em></span></label></div><div class="foreground-control"><label class="module-card"><input type="checkbox" data-auto-foreground="{module_id}" name="module_auto_foreground_{module_id}"{" checked" if auto_foreground_enabled(data, module_id) else ""}><span><b>Automatisch in den Vordergrund wechseln</b><small>Darf bei erfüllten Anzeige-Bedingungen die CURNT-Standardanzeige verdrängen.</small></span></label><label class="unit-field" data-auto-foreground-dependent="{module_id}"><span>Anzeigedauer / Mindestdauer</span><span class="unit-control">'
            f'<input type="number" min="0.5" max="60" step="0.5" name="module_visibility_minutes_{module_id}" value="{visibility_value}" data-visibility-duration="{module_id}" aria-label="Anzeigedauer Minuten">'
            f'<em>Minuten</em></span></label></div></div></div>'
        )
    default_screen_selected=list(curnt_screen_refresh_triggers(data))[:2]
    default_opts1='<option value="">Keine zusätzliche Änderungsquelle</option><option value="visible_content"'+(' selected' if len(default_screen_selected)>0 and default_screen_selected[0]=='visible_content' else '')+'>Sichtbarer Inhalt ändert sich</option>'
    default_opts2='<option value="">Keine zweite Änderungsquelle</option><option value="visible_content"'+(' selected' if len(default_screen_selected)>1 and default_screen_selected[1]=='visible_content' else '')+'>Sichtbarer Inhalt ändert sich</option>'
    default_refresh_explicit = "1" if "default_refresh_triggers" in dict(data.get("curnt_mode", {})) else "0"
    refresh_rows.append(
        '<div class="priority-row refresh-row" data-mode-only="curnt"' + mode_visibility("curnt") + '><input type="hidden" name="curnt_default_refresh_explicit" value="'+default_refresh_explicit+'" id="curnt-default-refresh-explicit"><span><b>CURNT-Standardanzeige</b>'
        '<small>Standardmäßig wird neu bewertet, wenn sich ihr sichtbarer Inhalt ändert.</small></span><div>'
        '<select name="curnt_default_refresh_trigger_1" data-default-refresh-policy>'+default_opts1+'</select>'
        '<select name="curnt_default_refresh_trigger_2" data-default-refresh-policy>'+default_opts2+'</select></div></div>'
    )
    module_refresh_rows=''.join(refresh_rows)
    # Weather integration discovery must remain independent from separately
    # selected indoor/outdoor hardware sensors.  The normal DiscoveryResult is
    # intentionally candidate-limited for compact suggestion UIs; for the
    # integration selector we need the complete HA weather family so a valid
    # DWD instance cannot disappear merely because another temperature sensor
    # scores higher.
    weather_group_fields = tuple(key for key, _, _ in WEATHER_FIELDS if key not in {"indoor_temperature", "outside_temperature"})
    weather_discovery = _ws.analyze_states(ha_states, limit=max(64, len(ha_states))) if ha_states else discovery
    weather_groups = _integration_groups(weather_discovery, weather_group_fields)
    printer_fields_tuple = ("printer", "printer_progress", "printer_material", "printer_finish", "printer_nozzle_temperature", "printer_bed_temperature")
    printer_groups = printer_device_groups(ha_states) or _integration_groups(discovery, printer_fields_tuple)
    weather_group_json = html.escape(json.dumps({str(g["id"]): g["fields"] for g in weather_groups}, ensure_ascii=False), quote=True)
    printer_group_json = html.escape(json.dumps({str(g["id"]): g["fields"] for g in printer_groups}, ensure_ascii=False), quote=True)
    printer_provider_json = html.escape(json.dumps({str(g["id"]): str(g.get("provider", "")) for g in printer_groups}, ensure_ascii=False), quote=True)
    printer_material_map_json = html.escape(json.dumps({str(g["id"]): list(g.get("material_entities", [])) for g in printer_groups}, ensure_ascii=False), quote=True)
    # The selected weather integration is anchored to its forecast sources,
    # never to the independent live indoor/outdoor temperature sensors.
    weather_group_current = _best_matching_group(weather_groups, entities_data, ("temperature", "weather_forecast"))
    if not weather_group_current:
        weather_group_current = _best_matching_group(weather_groups, entities_data, weather_group_fields)
    from curnt.services.prusa_runtime import printers as native_printers
    native_printer_items = native_printers(CONFIG_PATH.parent)
    native_id = str(_get(data,"printer","native_id",default=""))
    native_printer_options = '<option value="">Bitte auswählen</option>' + ''.join('<option value="'+html.escape(k,quote=True)+'"'+(' selected' if k==native_id else '')+'>'+html.escape(v['name'])+'</option>' for k,v in native_printer_items.items())
    printer_provider_current = str(_get(data,"printer","provider",default="prusalink")) if _ha_enabled else "prusalink_direct"
    printer_provider_options = ''.join('<option value="'+k+'"'+(' selected' if k==printer_provider_current else '')+'>'+label+'</option>' for k,label in [('prusalink_direct','PrusaLink direkt (ohne HA)'),('prusalink','PrusaLink über HA'),('bambu_lab','Bambu Lab über HA'),('snapmaker_u1','Snapmaker U1 über HA')] if _ha_enabled or k=='prusalink_direct')
    printer_group_current = _best_matching_group(printer_groups, entities_data, printer_fields_tuple)
    stored_material_entities = _get(data, "printer", "material_entities", default=[])
    printer_material_entities_current = list(stored_material_entities) if isinstance(stored_material_entities, list) else []
    if printer_group_current and not printer_material_entities_current:
        selected_printer_group = next((item for item in printer_groups if str(item.get("id")) == printer_group_current), None)
        if selected_printer_group:
            printer_material_entities_current = [str(item) for item in selected_printer_group.get("material_entities", []) if str(item).strip()]
    for group_id, groups in ((weather_group_current, weather_groups), (printer_group_current, printer_groups)):
        group = next((item for item in groups if str(item.get("id")) == group_id), None)
        if group:
            for field_name, entity_id in dict(group.get("fields", {})).items():
                if not str(entities_data.get(field_name, "")).strip():
                    entities_data[field_name] = entity_id
    # indoor_temperature and outside_temperature are already rendered as the
    # two prominent independent fields above the advanced weather mapping.
    # Rendering them again here created duplicate form names; editing the second
    # copy could therefore be silently discarded because the first value won on
    # POST.  Keep every weather entity role exactly once in the form.
    weather_fields = "".join(entity_field(*item) for item in WEATHER_FIELDS if item[0] not in {"indoor_temperature", "outside_temperature"})
    weather_group_options = '<option value="">Automatische Zuordnung auswählen</option>' + "".join(
        f'<option value="{html.escape(str(g["id"]), quote=True)}"{" selected" if str(g["id"]) == weather_group_current else ""}>{html.escape(str(g["label"]))}</option>' for g in weather_groups)
    printer_group_options = '<option value="">Automatische Zuordnung auswählen</option>' + "".join(
        f'<option value="{html.escape(str(g["id"]), quote=True)}"{" selected" if str(g["id"]) == printer_group_current else ""}>{html.escape(str(g["label"]))}</option>' for g in printer_groups)
    stored_nina = _stored_nina_entities(data)
    def nina_picker_row(selected: str = "") -> str:
        return (
            '<div class="nina-row"><div class="entity-picker" data-entity-picker data-field="nina_entity">'
            f'<input name="nina_entity" value="{html.escape(selected, quote=True)}" placeholder="NINA-Entity suchen oder direkt eingeben" autocomplete="off" spellcheck="false" data-entity-input>'
            '<div class="entity-search-results" data-entity-results hidden></div><span class="entity-validation" data-entity-validation></span></div>'
            '<button type="button" class="secondary nina-remove">Entfernen</button></div>'
        )
    nina_rows = "".join(nina_picker_row(entity_id) for entity_id in stored_nina) or nina_picker_row()
    nina_template_row = nina_picker_row()
    spotify_source_map: dict[str, list[str]] = {}
    for item in ha_states:
        eid = str(item.get("entity_id", ""))
        if not eid.startswith("media_player."):
            continue
        attrs = item.get("attributes") or {}
        raw_sources = attrs.get("source_list") or []
        if isinstance(raw_sources, (list, tuple)):
            spotify_source_map[eid] = [str(value) for value in raw_sources if str(value).strip()]
    from curnt.services.spotify_direct import DIRECT_ENTITY_ID
    from curnt.services.spotify_runtime import read_snapshot as spotify_snapshot
    native_music = spotify_snapshot(CONFIG_PATH.parent)
    native_entity = native_music.get("entity") or {}
    native_sources = dict(native_entity.get("attributes", {})).get("source_list", []) or []
    spotify_source_map[DIRECT_ENTITY_ID] = [str(value) for value in native_sources if str(value).strip()]
    spotify_source_map_json = html.escape(json.dumps(spotify_source_map, ensure_ascii=False), quote=True)
    music_provider_current = str(_get(data, "spotify", "provider", default="spotify")) if _ha_enabled else "spotify_direct"
    spotify_entity_id = DIRECT_ENTITY_ID if music_provider_current == "spotify_direct" else str(entities_data.get("spotify_entity", ""))
    if music_provider_current == "spotify_direct":
        # The internal source is never presented as a Home Assistant sensor.
        entities_data["spotify_entity"] = str(_get(data, "spotify", "ha_entity", default=""))
    native_status_text = {
        "ok": "Mit Spotify verbunden.", "not_authorized": "Spotify ist noch nicht autorisiert.",
        "waiting": "Spotify-Verbindung wird geprüft.", "rate_limited": "Spotify begrenzt momentan die API-Abfragen.",
        "quota_exceeded": "Spotify-API-Kontingent ausgeschöpft.",
        "authorization_failed": "Die Spotify-Autorisierung muss geprüft werden.",
        "connection_failed": "Spotify ist momentan nicht erreichbar.",
    }.get(native_music.get("reason"), "Spotify-Verbindung nicht verfügbar.")
    music_provider_options = ''.join(
        f'<option value="{provider}"{" selected" if provider == music_provider_current else ""}>{label}</option>'
        for provider, label in (("spotify_direct", "Spotify Web API (ohne Home Assistant)"),
                                ("spotify", "Spotify über Home Assistant"),
                                ("music_assistant", "Music Assistant über Home Assistant"))
        if provider == "spotify_direct" or _ha_enabled
    )
    spotify_sources: list[str] = []
    for item in ha_states:
        if str(item.get("entity_id", "")) == spotify_entity_id:
            attrs = item.get("attributes") or {}
            raw_sources = attrs.get("source_list") or []
            if isinstance(raw_sources, (list, tuple)):
                spotify_sources = [str(value) for value in raw_sources if str(value).strip()]
            break
    spotify_source_current = str(_get(data, "spotify", "source", default=""))
    if music_provider_current == "spotify_direct":
        spotify_sources = spotify_source_map[DIRECT_ENTITY_ID]
    spotify_sources = [value for value in dict.fromkeys(spotify_sources) if value != "all"]
    if spotify_source_current not in {"", "all"} and spotify_source_current not in spotify_sources:
        spotify_sources.insert(0, spotify_source_current)
    spotify_source_options = ('<option value="" selected>Bitte auswählen</option>' if music_provider_current == "spotify_direct" and not spotify_source_current else '') + f'<option value="all"{" selected" if spotify_source_current == "all" or (not spotify_source_current and music_provider_current != "spotify_direct") else ""}>Alle Räume</option>' + ''.join(
        f'<option value="{html.escape(value, quote=True)}"{" selected" if value == spotify_source_current else ""}>{html.escape(value)}</option>'
        for value in spotify_sources
    )
    # Generation 2: the selector is a hard device_id scope. Names/rooms are
    # metadata only; no routing alias or registry-derived fallback exists.
    local_base = read_private()
    gen2_store = store_for(CONFIG_PATH)
    identity = gen2_store.node_identity()
    if identity is None:
        device_cfg = dict(local_base.get("device", {}))
        identity, _, _, _ = gen2_store.ensure_node(
            name=str(device_cfg.get("name", "CURNT")),
            room=str(device_cfg.get("room", "")),
        )
    local_name = identity.name
    local_room = identity.room
    local_hardware = gen2_store.node_hardware()
    if local_hardware is None:
        raise RuntimeError("Lokale NodeHardware fehlt.")
    gen2_devices = web_devices(CONFIG_PATH, local_base)
    by_device_id = {item.device_id: item for item in gen2_devices}
    current_device_id = str(current_device_id or identity.device_id)
    if current_device_id not in by_device_id:
        # Handler normally rejects this earlier. Keep the view strict too.
        raise KeyError(f"Unbekanntes CURNT: {current_device_id}")
    selected_device = by_device_id[current_device_id]
    # Resolve the selected device context before any navigation/header rendering.
    # rc33 used `role` in the device context before assigning it later in the
    # function, which made the first authenticated GET / fail for the local node.
    role = gen2_store.local_role()
    # Start/System are master-owned. Remote nodes expose only pages that
    # actually contain node-specific information; an empty Start page is not
    # useful and used to look like a broken UI.
    from curnt.web_developer import allowed as developer_allowed
    show_developer = developer_allowed(role, selected_device.local)
    if active_page == "developer" and not show_developer:
        active_page = "diagnostics"
        auxiliary_body = None
        auxiliary_script = ""
        auxiliary_css = ""
    if not selected_device.local and active_page in {"start", "system", "apps"}:
        active_page = "diagnostics"
    if badgeware_key:
        from curnt import web_badgeware
        if role not in {"active", "standalone"} or badgeware_key not in web_badgeware.items(gen2_store.private_dir / "tufty_music.json"):
            raise KeyError("Unbekanntes Badgeware-Gerät")
        active_page = active_page if active_page in {"device", "applications", "applications_print", "applications_room", "applications_timer"} else "applications"
        render_badgeware_body = {"device": web_badgeware.device_body, "applications": web_badgeware.application_body, "applications_print": web_badgeware.print_body, "applications_room": web_badgeware.room_body, "applications_timer": web_badgeware.timer_body}[active_page]
        badgeware_kwargs = {"ha_states":ha_states} if active_page != "device" else {}
        auxiliary_body = render_badgeware_body(gen2_store.private_dir / "tufty_music.json", badgeware_key, csrf_token, str(_get(data, "local", "language", default="de")), message, **badgeware_kwargs)
        auxiliary_script = web_badgeware.CREDENTIAL_SCRIPT
        auxiliary_css += ".badgeware-tab{display:inline-flex;align-items:center;justify-content:center}"
    if core and not badgeware_key and active_page in {"start", "multi"}:
        from curnt.web_core import render_content
        auxiliary_body, auxiliary_script = render_content(active_page, data, gen2_store.private_dir, csrf_token, message)
    nav_device = urllib.parse.quote(str(current_device_id or ''), safe='')
    def nav_url(page: str) -> str:
        if badgeware_key:
            return web_badgeware.url(badgeware_key, page if page in {"device", "applications", "applications_print", "applications_room", "applications_timer"} else "applications")
        if page == "diagnostics":
            return f"/diagnostics?device={nav_device}" if nav_device else "/diagnostics"
        return f'/?page={urllib.parse.quote(str(page), safe="")}&device={nav_device}' if nav_device else f'/?page={urllib.parse.quote(str(page), safe="")}'
    if selected_device.local:
        physical_lighting = dict(local_hardware.lighting)
        physical_inputs = [dict(item) for item in local_hardware.inputs if isinstance(item, dict)]
        panel = str(local_hardware.panel)
        hat_revision = str(local_hardware.hat_revision)
        refresh_policy = local_hardware.refresh_policy
        full_refresh_driver = local_hardware.full_refresh_driver
        physical_power = dict(local_hardware.power or {})
    else:
        selected_capabilities = NodeCapabilities.from_raw(selected_device.capabilities)
        remote_light_caps = selected_capabilities.lighting.raw
        physical_lighting = remote_light_caps
        input_caps = selected_capabilities.input.raw
        physical_inputs = input_caps.get("inputs", []) if isinstance(input_caps.get("inputs", []), list) else []
        remote_display_caps = selected_capabilities.display.raw
        panel = str(remote_display_caps.get("panel", _get(data, "display", "panel", default="waveshare_7in5_v2")))
        hat_revision = str(remote_display_caps.get("hat_revision", "2.3"))
        refresh_policy = str(remote_display_caps.get("refresh_policy", ""))
        full_refresh_driver = str(remote_display_caps.get("full_refresh_driver", ""))
        physical_power = dict(selected_capabilities.raw.get("power", {})) if isinstance(selected_capabilities.raw.get("power", {}), dict) else {}
    lighting = str(physical_lighting.get("type", "none"))
    selected_pixel_order = str(physical_lighting.get("pixel_order", "GRB" if lighting == "ws2812" else "GRBW")).upper()
    if lighting == "sk6812" and selected_pixel_order == "RGBWW":
        selected_pixel_order = "GRBW"
    lighting_segments = dict(physical_lighting.get("segments", {})) if isinstance(physical_lighting.get("segments", {}), dict) else {}
    def segment_value(side: str, edge: str) -> int:
        item = lighting_segments.get(side, {})
        return int(dict(item).get(edge, 0) or 0) if isinstance(item, dict) else 0
    refresh_seconds = configured_refresh_seconds(dict(data.get("display", {})), panel)
    refresh_minimum = panel_minimum_refresh_seconds(panel)
    refresh_default = panel_default_refresh_seconds(panel)
    refresh_choices = ((30, "30 Sekunden"), (60, "1 Minute"), (120, "2 Minuten"), (180, "3 Minuten"), (300, "5 Minuten"), (600, "10 Minuten"), (900, "15 Minuten"), (1800, "30 Minuten"), (3600, "60 Minuten"))
    refresh_options = "".join(
        f'<option value="{seconds}"{" selected" if refresh_seconds == seconds else ""}{" disabled" if seconds < refresh_minimum else ""}>{html.escape(label)}</option>'
        for seconds, label in refresh_choices
    )
    orientation = str(local_hardware.orientation if selected_device.local else _get(data, "display", "orientation", default="portrait"))
    overview_cfg = dict(data.get("overview", {})) if isinstance(data.get("overview", {}), dict) else {}
    overview_refresh_mode = str(overview_cfg.get("refresh_mode", "time")).strip().lower()
    if overview_refresh_mode not in {"time", "event", "time_and_event"}:
        overview_refresh_mode = "time"
    overview_refresh_event_entity = str(overview_cfg.get("refresh_event_entity", "") or "").strip()
    overview_refresh_event_edge = str(overview_cfg.get("refresh_event_edge", "activation")).strip().lower()
    if overview_refresh_event_edge not in {"activation", "deactivation", "change"}:
        overview_refresh_event_edge = "activation"
    overview_event_light_enabled = bool(overview_cfg.get("event_light_enabled", False))
    overview_event_light_html = ""
    if lighting != "none":
        overview_event_light_html = (
            '<div class="display-config-subblock overview-event-light">'
            '<label class="module-card"><input type="checkbox" name="overview_event_light_enabled"'
            f'{" checked" if overview_event_light_enabled else ""}><span><b>Beleuchtung bei aktivem HA-Ereignis</b>'
            '<small>Schaltet die konfigurierte Displaybeleuchtung ein, solange die gewählte HA-Entity auf „on“ steht. Das Refresh-Cooldown begrenzt nur E-Ink-Aktualisierungen, nicht die Lichtreaktion.</small></span></label>'
            '<p class="hint">Im aktiven Nachtmodus bleibt dieses Ereignislicht immer aus. Helligkeit, LED-Muster und Stromlimit stammen aus der bestehenden Beleuchtungskonfiguration.</p>'
            '</div>'
        )
    overview_refresh_html = (
        '<div class="display-config-block" id="overview-refresh-options" data-mode-only="overview"' + mode_visibility("overview") + '>'
        '<h3>Overview Mode – Aktualisierung</h3>'
        '<p class="hint centered-context-help">Lege fest, wann CURNT den Overview neu berechnet. Das Ereignis beeinflusst nur den Aktualisierungszeitpunkt; Conditions, Modulauswahl und Reihenfolge bleiben unverändert.</p>'
        '<div class="grid">'
        '<label>Aktualisierung<select name="overview_refresh_mode" id="overview-refresh-mode">'
        f'<option value="time"{" selected" if overview_refresh_mode == "time" else ""}>Zeitintervall</option>'
        f'<option value="event"{" selected" if overview_refresh_mode == "event" else ""}>Home-Assistant-Ereignis</option>'
        f'<option value="time_and_event"{" selected" if overview_refresh_mode == "time_and_event" else ""}>Zeitintervall + Home-Assistant-Ereignis</option>'
        '</select><small>„Home-Assistant-Ereignis“ aktualisiert nur bei der unten gewählten Zustandsänderung. Normale Modulereignisse behalten ihre bisherigen Regeln.</small></label>'
        f'<label id="overview-time-fields">Zeitintervall<select name="refresh_interval_seconds" id="refresh-interval">{refresh_options}</select><small>Wird bei „Zeitintervall“ und „Zeitintervall + Home-Assistant-Ereignis“ verwendet. Das physische Mindestintervall des Panels bleibt immer geschützt.</small></label>'
        '<label id="overview-event-entity-field">Home-Assistant-Entity<div class="entity-picker" data-entity-picker data-field="overview_refresh_event_entity">'
        f'<input name="overview_refresh_event_entity" value="{html.escape(overview_refresh_event_entity, quote=True)}" placeholder="z. B. binary_sensor.bewegung_esszimmer" autocomplete="off" spellcheck="false" data-entity-input>'
        '<div class="entity-search-results" data-entity-results hidden></div><span class="entity-validation" data-entity-validation></span></div>'
        '<small>Nur für die ereignisbasierten Modi erforderlich. Der Sensor wird nicht zur Anzeige-Condition.</small></label>'
        '<label id="overview-event-edge-field">Aktualisieren bei<select name="overview_refresh_event_edge">'
        f'<option value="activation"{" selected" if overview_refresh_event_edge == "activation" else ""}>Aktivierung · → on</option>'
        f'<option value="deactivation"{" selected" if overview_refresh_event_edge == "deactivation" else ""}>Deaktivierung · on →</option>'
        f'<option value="change"{" selected" if overview_refresh_event_edge == "change" else ""}>jeder Zustandsänderung</option>'
        '</select><small>Für Bewegungsmelder ist „Aktivierung“ die typische Einstellung: erst wenn jemand den Raum betritt, wird der aktuelle Overview geschrieben.</small></label>'
        '</div>'
        + overview_event_light_html +
        '<p class="hint">Morgen-, Tages-, Abend- und Nachtansicht werden bei ihrem Übergang unabhängig vom gewählten Refreshmodus sofort neu angefordert. CURNT rendert aus dem bereits aktuellen HA-Zustand im RAM; ein pixelidentisches Bild wird weiterhin nicht geschrieben und Node bzw. Panel behalten die Hoheit über das physische Refreshminimum.</p>'
        '</div>'
    )
    if not _ha_enabled:
        overview_refresh_html = (
            '<div class="display-config-block" id="overview-refresh-options" data-mode-only="overview"' + mode_visibility("overview") + '>'
            '<h3>Overview Mode – Aktualisierung</h3><div class="grid">'
            '<input type="hidden" name="overview_refresh_mode" value="time">'
            f'<label>Zeitintervall<select name="refresh_interval_seconds" id="refresh-interval">{refresh_options}</select><small>Das physische Mindestintervall des Panels bleibt immer geschützt.</small></label>'
            '</div></div>'
        )

    # Device context is navigation, not a form filter. Keep it permanently visible
    # as tabs so it is hard to configure the wrong CURNT by accident.
    def device_tab_url(item) -> str:
        # All devices enter the same adaptive landing contract. A GET never counts.
        return f'/?device={urllib.parse.quote(item.device_id, safe="")}&landing=1'

    # Keep the active Master visually at the centre of the CURNT chain.  With an
    # even number of devices it occupies the left-middle slot (2 -> first,
    # 4 -> second, ...).  This is presentation ordering only; device identity
    # and routing remain untouched.
    active_master_id = identity.device_id if role == "active" else ""
    ordered_devices = list(gen2_devices)
    if active_master_id and len(ordered_devices) > 1:
        master_item = next((item for item in ordered_devices if item.device_id == active_master_id), None)
        if master_item is not None:
            ordered_devices = [item for item in ordered_devices if item.device_id != active_master_id]
            master_index = (len(gen2_devices) - 1) // 2
            ordered_devices.insert(master_index, master_item)

    device_tabs_html = "".join(
        f'<a class="device-tab{" master" if item.device_id == active_master_id else ""}{" active" if item.device_id == current_device_id and not badgeware_key else ""}" '
        f'href="{device_tab_url(item)}" title="{html.escape(display_label(item), quote=True)}" '
        f'aria-current="{"page" if item.device_id == current_device_id and not badgeware_key else "false"}">'
        f'{html.escape(item.name or "CURNT")}</a>'
        for item in ordered_devices
    )
    if role in {"active", "standalone"}:
        from curnt.web_badgeware import tabs as badgeware_tabs
        device_tabs_html += badgeware_tabs(gen2_store.private_dir / "tufty_music.json", badgeware_key)
    selected_platform = NodeCapabilities.from_raw(selected_device.capabilities).system.platform
    selected_context_bits = [selected_device.room] if selected_device.room else []
    if selected_device.local:
        selected_context_bits.append("Master" if role == "active" else ("Standby" if role == "standby" else "Satellite"))
    elif selected_platform == "esp32":
        selected_context_bits.append("ESP32")
    else:
        selected_context_bits.append("Raspberry Pi")
    # The selected device is already unambiguously shown in the active device tab.
    selected_context_html = ""
    selected_display_name = selected_device.name
    node_readonly = ' disabled aria-disabled="true"' if not selected_device.local else ''
    def node_field(label: str) -> str:
        device_label = selected_display_name or "CURNT"
        return (
            f'<span class="node-owned-label">{html.escape(label)}'
            f'<span class="node-owned-icon" title="Lokale Einstellung von {html.escape(device_label, quote=True)}" '
            f'aria-label="Am Display konfiguriert">'
            '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="14" rx="2"></rect>'
            '<path d="M8 21h8M12 17v4"></path><circle cx="17" cy="7" r="1"></circle></svg>'
            '</span></span>'
        )
    display_copy_options = '<option value="">Neue Standardkonfiguration</option>' + "".join(
        f'<option value="{html.escape(item.device_id,quote=True)}">{html.escape(item.name)}</option>'
        for item in gen2_devices
    )

    cluster = gen2_store.load_cluster()
    remote_members = []
    if cluster is not None and cluster.active_master_id == identity.device_id:
        remote_members = [
            member for device_id, member in cluster.members.items()
            if device_id != identity.device_id and member.role != "active"
        ]

    # Start-page overview for every node with a valid last-known battery value.
    # A cached value remains useful between deep-sleep wakes; no extra wake is triggered.
    battery_overview_rows = []
    for battery_member in remote_members:
        battery_stats = dict(getattr(battery_member, "battery_stats", {}) or {})
        from curnt.battery_calibration import display_estimate
        battery_pct, _curve_id = display_estimate(battery_stats)
        if battery_pct is None:
            continue
        battery_overview_rows.append(
            f'<div class="system-row battery-overview-row"><span>{html.escape(battery_member.name or "CURNT")}</span>'
            f'<b>{int(round(battery_pct))} %</b></div>'
        )
    battery_system_rows = ''.join(
        row.replace('class="system-row battery-overview-row"><span>', 'class="system-row battery-overview-row"><span>Akku ')
        for row in battery_overview_rows
    )

    multi_cards = []
    for member in remote_members:
        ui_reachability = member_ui_reachability(member)
        state_class = "health-warning" if ui_reachability == "unreachable" else "health-ok" if ui_reachability == "reachable" else ""
        status_label = "Offline" if ui_reachability == "unreachable" else "Online" if ui_reachability == "reachable" else "Unbekannt"
        next_wake_at = float(getattr(member, "next_wake_at", 0.0) or 0.0)
        if str(getattr(member, "power_mode", "")) == "battery_deep_sleep" and next_wake_at > time.time():
            state_class = "health-ok"
            status_label = f"Energiesparmodus · nächstes Aufwachen um {time.strftime('%H:%M', time.localtime(next_wake_at))} Uhr"
        capability_view = NodeCapabilities.from_raw(member.capabilities)
        caps = capability_view.raw
        display_caps = capability_view.display.raw
        details = " · ".join(x for x in (
            str(display_caps.get("panel", "")), str(display_caps.get("orientation", "")), member.version
        ) if x)
        role_label = "Standby-Master" if member.role == "standby" else "Satellite"
        reported_version = str(member.version).strip()
        # A version mismatch means an update is available/pending. Reachability
        # alone must never be presented as an update currently running.
        system_caps = capability_view.system.raw
        platform = capability_view.system.platform
        protocol_version = int(getattr(member, "protocol_version", 0) or 0)
        compatibility = member_compatibility(member)
        if platform == "esp32":
            from curnt.esp_firmware_catalog import target_for as esp_firmware_target_for, firmware_target_key
            _fw_target_key = firmware_target_key(member.capabilities, member.version)
            staged_target = esp_firmware_target_for(gen2_store.private_dir, _fw_target_key) if _fw_target_key else None
            staged_version = str((staged_target or {}).get("version", "")).strip()
            if not compatibility.functionally_compatible:
                update_label = "Firmware-Update erforderlich"
            elif staged_version and reported_version != staged_version:
                update_label = f"OTA ausstehend → {staged_version}"
            else:
                update_label = "Aktuell" if staged_version else "Kompatibel"
            details = " · ".join(x for x in (
                str(display_caps.get("panel", "")), str(display_caps.get("orientation", "")),
                f"ESP-Firmware {reported_version or '?'}", f"Protokoll v{protocol_version or '?'}",
                f"Runtime-Schema ≤{int(getattr(member, 'runtime_schema_max', 0) or 0) or '?'}",
                f"CURNT-Runtime r{int(getattr(member, 'runtime_release', 0) or 0)}"
            ) if x)
        else:
            update_label = "Aktuell" if not compatibility.software_update_required else "Update ausstehend"
        meta_line = " · ".join(x for x in (member.room, role_label) if x)
        system_caps = dict(caps.get("system", {})) if isinstance(caps.get("system", {}), dict) else {}
        standby_action = ""
        handover_action = ""
        standby_recovery_action = ""
        if member.role == "satellite" and not (cluster and cluster.standby_master_id) and bool(system_caps.get("standby_capable", False)):
            standby_action = (
                f'<button type="submit" formaction="/multi/configure-standby" name="target_device_id" '
                f'value="{html.escape(member.device_id,quote=True)}" class="secondary">Als Standby-Master verwenden</button><small class="multi-action-help">Bereitet dieses CURNT für eine spätere Master-Übergabe vor.</small>'
            )
        if (cluster and cluster.standby_master_id and member.role == "satellite"
                and bool(system_caps.get("standby_capable", False))):
            standby_action = (
                f'<button type="submit" formaction="/multi/preflight-standby-replacement" '
                f'name="target_device_id" value="{html.escape(member.device_id,quote=True)}" '
                f'class="secondary">Standby-Wechsel prüfen</button>'
                '<small class="multi-action-help">Vorprüfung ohne Rollenänderung.</small>'
                f'<button type="submit" formaction="/multi/replace-standby" name="target_device_id" '
                f'value="{html.escape(member.device_id,quote=True)}" class="secondary" '
                f'onclick="return confirm(\'Standby-Master wirklich wechseln? Der bisherige Standby wird Satellite.\');">'
                f'Standby durch {html.escape(member.name or "dieses CURNT")} ersetzen</button>'
                '<input type="hidden" name="confirm_replace_standby" value="yes">'
            )
        if cluster and member.device_id == cluster.standby_master_id:
            if member.reachable == "unreachable":
                standby_recovery_action = (
                    f'<button type="submit" formaction="/multi/remove-offline-standby" '
                    f'name="confirm_remove_offline_standby" value="yes" class="danger" '
                    f'onclick="return confirm(\'Diesen offline gebliebenen Standby endgültig aus dem Verbund entfernen?\');">'
                    f'CURNT-Satellite entfernen</button>'
                )
            else:
                backup_ready = int(cluster.standby_confirmed_backup_revision or 0) >= max(1, int(cluster.backup_revision or 0))
                if backup_ready:
                    handover_action = (
                        f'<button type="submit" formaction="/multi/handover" name="confirm_handover" value="yes" class="secondary" '
                        f'onclick="return confirm(\'Masterrolle jetzt kontrolliert an {html.escape(member.name or "dieses CURNT", quote=True)} übergeben?\');">'
                        f'Master an {html.escape(member.name or "Standby")} übergeben</button><small class="multi-action-help">Dieses CURNT übernimmt anschließend die Steuerung des Verbunds.</small>'
                    )
                else:
                    handover_action = '<span class="hint">Master-Übergabe wartet auf ein bestätigtes aktuelles DR-Backup.</span>'
        battery_details = ""
        battery_history_html = ""
        power_caps = dict(caps.get("power", {})) if isinstance(caps.get("power", {}), dict) else {}
        battery_deep = bool(power_caps.get("battery_operation", False) and power_caps.get("deep_sleep_enabled", False))
        if battery_deep:
            stats = dict(getattr(member, "battery_stats", {}) or {})
            if stats:
                battery_parts = []
                from curnt.battery_calibration import (display_estimate, reported_percent, CURVE_ID, NODE_CURVE_ID,
                                                       curve_label_for, history_reference_percent, node_full_voltage)
                percent, active_battery_curve = display_estimate(stats)
                original_percent = reported_percent(stats)
                try:
                    voltage = float(stats.get("battery_voltage_v"))
                except (TypeError, ValueError):
                    voltage = -1.0
                try:
                    remaining = float(stats.get("estimated_remaining_mah"))
                except (TypeError, ValueError):
                    remaining = -1.0
                try:
                    capacity = float(stats.get("cycle_capacity_mah"))
                except (TypeError, ValueError):
                    capacity = -1.0
                if percent is not None:
                    origin = (" (Node-kalibriert)" if active_battery_curve == NODE_CURVE_ID else
                              " (EE04-Referenzkurve V1)" if active_battery_curve else "")
                    battery_parts.append(f"Ladezustand ≈ {int(round(percent))} %" + origin)
                if active_battery_curve == CURVE_ID and original_percent is not None:
                    battery_parts.append(f"Originalmeldung des Nodes {int(round(original_percent))} %")
                if active_battery_curve == NODE_CURVE_ID:
                    battery_parts.append(f"100-%-Referenz des Nodes {node_full_voltage(stats):.3f} V")
                if voltage > 0.0:
                    battery_parts.append(f"Spannung {voltage:.2f} V")
                if remaining >= 0.0:
                    battery_parts.append(f"Restkapazität laut Node-Modell ≈ {int(round(remaining))} mAh" if active_battery_curve else f"Restkapazität ≈ {int(round(remaining))} mAh")
                if capacity > 0.0:
                    battery_parts.append(f"Nennkapazität {int(round(capacity))} mAh")
                source = str(stats.get("estimate_source", "") or "").strip()
                if source:
                    battery_parts.append("Messquelle EE04 ADC" if source == "ee04_voltage_curve" else f"Messquelle {html.escape(source)}")
                age = stats.get("measurement_age_seconds")
                if age is not None:
                    try:
                        battery_parts.append(f"Messwertalter {max(0, int(float(age)))} s")
                    except (TypeError, ValueError):
                        pass
                battery_details = " · ".join(battery_parts)
                # Calibration history: only genuine measured_this_wake samples are stored.
                from curnt.battery_history import load as load_battery_history
                history = load_battery_history(gen2_store.private_dir, member.device_id)
                if history:
                    import datetime as _dt
                    rows = []
                    for point in reversed(history[-10:]):
                        try:
                            stamp = _dt.datetime.fromtimestamp(float(point.get("timestamp", 0))).strftime("%d.%m.%Y %H:%M")
                        except Exception:
                            stamp = "–"
                        try:
                            volts = f'{float(point.get("battery_voltage_v")):.3f} V'
                        except (TypeError, ValueError):
                            volts = "–"
                        try:
                            pct = f'{int(round(float(point.get("estimated_battery_percent"))))} %'
                        except (TypeError, ValueError):
                            pct = "–"
                        if active_battery_curve:
                            projected = history_reference_percent(point.get('battery_voltage_v'), stats)
                            ref_pct = f'{int(round(projected))} %' if projected is not None else '–'
                            rows.append(f'<tr><td>{html.escape(stamp)}</td><td>{html.escape(volts)}</td><td>{html.escape(pct)}</td><td>≈ {html.escape(ref_pct)}</td></tr>')
                        else:
                            rows.append(f'<tr><td>{html.escape(stamp)}</td><td>{html.escape(volts)}</td><td>≈ {html.escape(pct)}</td></tr>')
                    battery_history_html = (
                        '<div class="battery-history"><h4>Akku &amp; Kalibrierung</h4>'
                        + (f'<p>{html.escape(battery_details)}</p>' if battery_details else '')
                        + (('<p class="hint">'+html.escape(f'Nodekalibrierung V2: Live-Anzeige aus ESP-Prozentwert; Master-Vergleich 3,100 V = 0 %, {node_full_voltage(stats):.3f} V = 100 %. Frühere Vergleiche nutzen die aktuelle Referenz, Originaldaten bleiben unverändert.')+'</p>') if active_battery_curve == NODE_CURVE_ID else ('<p class="hint">Bisherige EE04-Referenzkurve V1 (3,00–4,20 V). Wartet auf battery_full_voltage_v vom Node; Originaldaten bleiben unverändert.</p>' if active_battery_curve else '<p class="hint">Nur echte ADC-Messungen. Node-Prozentwerte und Messhistorie bleiben unverändert.</p>'))
                        + (f'<table><thead><tr><th>Zeitpunkt</th><th>Spannung</th><th>Node-Originalwert</th><th>{"Node-Referenz V2" if active_battery_curve == NODE_CURVE_ID else "Referenzwert V1"}</th></tr></thead><tbody>' if active_battery_curve else '<table><thead><tr><th>Zeitpunkt</th><th>Spannung</th><th>Node-Schätzung</th></tr></thead><tbody>')
                        + ''.join(rows) + '</tbody></table>'
                        + f'<p><a href="/battery-history.csv?device={urllib.parse.quote(member.device_id)}">Originaldaten als CSV exportieren</a>'
                        + (f' · <a href="/battery-history.csv?device={urllib.parse.quote(member.device_id)}&amp;curve={active_battery_curve}">CSV mit aktueller Referenz vergleichen</a>' if active_battery_curve else '')
                        + '</p></div>'
                    )
        remove_action = "" if member.role == "standby" else (
            f'<button type="submit" formaction="/multi/remove" name="device_id" value="{html.escape(member.device_id,quote=True)}" class="secondary">Entkoppeln</button>'
        )
        multi_cards.append(
            f'<article class="multi-node-card" data-node-id="{html.escape(member.device_id,quote=True)}">'
            f'<div class="multi-node-main"><div class="multi-node-title" data-node-name>{html.escape(member.name or "CURNT")}</div>'
            f'<div class="multi-node-meta" data-node-meta>{html.escape(meta_line)}</div>'
            f'<div class="multi-node-state"><span class="status-dot {state_class}"></span><strong class="{state_class}" data-node-status>{status_label}</strong>'
            f'<span class="update-state" data-node-update>{html.escape(update_label)}</span></div></div>'
            f'<div class="multi-node-actions">{standby_action}{standby_recovery_action}{handover_action}{remove_action}</div>'
            f'{battery_history_html if battery_history_html else (("<div class=\"battery-history\"><h4>Akku</h4><p>"+html.escape(battery_details)+"</p></div>") if battery_details else "")}'
            f'<details class="multi-node-details"><summary>Diagnose / Erweitert</summary>'
            f'<p>Geräte-ID: {html.escape(member.device_id)}</p>'
            f'<p>{html.escape(details) if details else "Keine weiteren Gerätedetails gemeldet."}</p></details></article>'
        )
    multi_nodes_html = "".join(multi_cards) or '<p class="hint" id="multi-empty">Noch kein CURNT gekoppelt.</p>'

    # Firmware is managed once per ESP hardware/display profile, never per
    # device. Every compatible node consumes the same staged target on HELLO.
    esp_firmware_html = ""
    if role == "active":
        from curnt.esp_firmware_catalog import load as load_esp_firmware_catalog
        catalog = load_esp_firmware_catalog(gen2_store.private_dir)
        profile_nodes = {}
        from curnt.esp_firmware_catalog import firmware_target_key
        for member in remote_members:
            cv = NodeCapabilities.from_raw(member.capabilities)
            if cv.system.platform != "esp32" or str(cv.system.raw.get("update_transport", "curnt")).strip().lower() == "esphome":
                continue
            profile = firmware_target_key(member.capabilities, member.version)
            if profile:
                profile_nodes.setdefault(profile, []).append(member)
        if profile_nodes:
            options = "".join(f'<option value="{html.escape(profile,quote=True)}">{html.escape(profile)} · {len(nodes)} Node(s)</option>' for profile, nodes in sorted(profile_nodes.items()))
            rows = []
            for profile, nodes in sorted(profile_nodes.items()):
                entry = dict(catalog.get("profiles", {}).get(profile, {}) or {})
                target = str(entry.get("version", "")) or "Noch keine Firmware bereitgestellt"
                installed = ", ".join(f"{m.name or m.device_id}: {m.version or '?'}" for m in nodes)
                rows.append(
                    '<div class="firmware-target-row">'
                    f'<div class="firmware-target-name"><b>{html.escape(profile)}</b></div>'
                    f'<div><small>Installiert</small><strong>{html.escape(installed)}</strong></div>'
                    f'<div><small>Bereitgestellt</small><strong>{html.escape(target)}</strong></div>'
                    '</div>'
                )
            esp_firmware_html = (
                '<section class="multi-firmware"><h3>ESP32-Firmware</h3>'
                '<p class="hint">Firmware wird einmal pro Hardware-/MCU-Target bereitgestellt und steht automatisch allen kompatiblen ESP-Nodes zur Verfügung. Schlafende Akku-Nodes werden nicht geweckt; OTA beginnt beim nächsten regulären Kontakt.</p>'
                '<div class="firmware-target-list">'+"".join(rows)+'</div>'
                '<form method="post" action="/multi/esp-firmware-upload" enctype="multipart/form-data">'
                f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><input type="hidden" name="return_page" value="multi">'
                '<div class="grid"><label>Firmwareprofil<select name="firmware_profile" required>'+options+'</select><small>Das Target wird aus den vom Node gemeldeten Hardware-/Firmware-Capabilities bestimmt; Displaytyp allein reicht ausdrücklich nicht.</small></label>'
                '<label>Firmwareversion<input name="firmware_version" required maxlength="120" placeholder="z. B. 0.6.10rc100-esp31-esp32"><small>Die Versionskennung, die der ESP nach dem Start selbst meldet (nicht Dateiname oder frei gewählte Bezeichnung). Eine abweichende Eingabe löst höchstens einen OTA-Versuch aus; CURNT verhindert Wiederholschleifen für dasselbe Artefakt.</small></label>'
                '<label>Firmwaredatei<input type="file" name="firmware_file" accept=".bin,application/octet-stream" required><small>Nur kompilierte .bin-Dateien, maximal 8 MiB.</small></label></div>'
                '<button type="submit">Firmware prüfen und bereitstellen</button></form></section>'
            )

    multi_page_class = "page-section" + page_classes("multi", first=True)
    if role in {"active", "standalone"}:
        from curnt.web_badgeware import render as render_badgeware
        badgeware_form, badgeware_cards = render_badgeware(gen2_store.private_dir / "tufty_music.json", csrf_token, str(_get(data, "local", "language", default="de")))
        multi_section_html = (
            f'<section id="curnt-multi" class="{multi_page_class}" data-page="multi">'
            f'<p>Weitere CURNT-Geräte verwalten. {help_trigger("multi", "Wie funktioniert der CURNT-Verbund?")}</p>'
            '<div class="preview-actions"><button type="button" class="secondary" id="multi-discover" aria-pressed="true">Neue CURNT-Geräte suchen</button>'
            '<button type="button" class="secondary" id="multi-manual-toggle" aria-pressed="false">Hostname / IP manuell</button>'
            '<button type="button" class="secondary" id="multi-badgeware-toggle" aria-pressed="false">' + ("Add Pimoroni Badgeware" if module_form_language == "en" else "Pimoroni Badgeware hinzufügen") + '</button></div>'
            '<div id="multi-discovered-list"></div><div id="multi-manual" hidden><h4>CURNT manuell verbinden</h4>'
            '<p class="hint">Nur als Fallback, wenn automatische Discovery im LAN nicht funktioniert.</p>'
            '<div class="grid"><label>Hostname oder IP<input id="multi-manual-host" placeholder="curnt-display.local"><small>Nur Hostname oder IP eingeben – ohne http:// oder https://, ohne Port und ohne abschließenden Slash. Beispiel: curnt-display.local; eine lokale IPv4-Adresse kann genauso direkt eingetragen werden</small></label>'
            '<label>Port<input id="multi-manual-port" type="number" value="47772" min="1" max="65535"></label>'
            '<label>Pairing-Code<input id="multi-manual-code" autocomplete="one-time-code" placeholder="Code vom CURNT"></label>'
            '<label>Konfiguration übernehmen<select id="multi-manual-copy">' + display_copy_options + '</select></label></div>'
            '<button type="button" id="multi-manual-pair">Verbinden</button></div>' + badgeware_form +
            '<form method="post" action="/multi/retry" class="multi-admin-form">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="current_device_id" value="{html.escape(current_device_id, quote=True)}">'
            '<input type="hidden" name="return_page" value="multi">'
            '<div class="multi-node-list" id="multi-node-list">' + multi_nodes_html + '</div></form>' + badgeware_cards + esp_firmware_html +
            '<p class="hint"><b>Master wechseln:</b> Wähle das gewünschte CURNT zuerst als Standby-Master. Sobald es online und vorbereitet ist, kannst du den Master anschließend an dieses Gerät übergeben.</p></section>'
        )
    else:
        multi_section_html = (
            f'<section id="curnt-multi" class="{multi_page_class}" data-page="multi">'
            '<p class="hint">Dieses CURNT wird vom aktiven Master verwaltet. Weitere Geräte werden ausschließlich dort gekoppelt.</p></section>'
        )
    curnt_wind_threshold = str(_get(data, "curnt_mode", "wind_threshold_kmh", default=50))
    curnt_left_action = str(_get(data, "curnt_mode", "left_action", default=""))
    curnt_right_action = str(_get(data, "curnt_mode", "right_action", default=""))
    curnt_temporary_screen_lighting = bool(_get(data, "curnt_mode", "temporary_screen_lighting", default=False))
    touch_sensors = [dict(item) for item in physical_inputs if isinstance(item, dict)]
    semantic_input = dict(data.get("input", {})) if isinstance(data.get("input", {}), dict) else {}
    semantic_actions = dict(semantic_input.get("actions", {})) if isinstance(semantic_input.get("actions", {}), dict) else {}
    for sensor in touch_sensors:
        sensor_id = str(sensor.get("id", "")).strip()
        if sensor_id and isinstance(semantic_actions.get(sensor_id), dict):
            sensor["actions"] = dict(semantic_actions[sensor_id])
    sensor_by_side = {str(x.get("id", "")).lower().replace("_touch", ""): x for x in touch_sensors}
    left_sensor = sensor_by_side.get("left", touch_sensors[0] if touch_sensors else {})
    right_sensor = sensor_by_side.get("right", touch_sensors[1] if len(touch_sensors) > 1 else {})
    if selected_device.local:
        touch_count = len(touch_sensors)
    else:
        touch_count = max(int(input_caps.get("count", 0) or 0), len(physical_inputs))
    touch_side = "right" if touch_count == 1 and physical_inputs and str(physical_inputs[0].get("id", "")).lower().startswith("right") else "left"
    module_action_options = [("", "Keine Aktion"), ("public_transport", "Abfahrten"), ("spotify", "Musik"), ("weather", "Wetter"), ("printer", "Drucker"), ("football", "Fußball")]
    def _action_options(current: str, *, extras: list[tuple[str,str]] | None=None) -> str:
        opts = list(module_action_options)
        if extras: opts += extras
        return "".join(f'<option value="{html.escape(v,quote=True)}"{" selected" if current==v else ""}>{html.escape(label)}</option>' for v,label in opts)
    button_cards=[]
    for index, button in enumerate(touch_sensors):
        bid=str(button.get("id", f"button_{index+1}")).strip() or f"button_{index+1}"
        label=str(button.get("label", bid)).strip() or bid
        btype=str(button.get("type", "button")).strip()
        actions=dict(semantic_actions.get(bid, {})) if isinstance(semantic_actions.get(bid), dict) else dict(button.get("actions", {})) if isinstance(button.get("actions"),dict) else {}
        single=str(actions.get("single_tap", ""))
        double=str(actions.get("double_tap", "show_wifi_qr" if btype in {"ttp223","capacitive_touch"} else "none"))
        hold=str(actions.get("hold", "none"))
        meta = "Physische Taste" if btype in {"physical_button","button"} else "Kapazitiver Taste" if btype in {"ttp223","capacitive_touch"} else "Eingabe"
        gpio=button.get("gpio")
        if gpio is not None: meta += f" · GPIO {gpio}"
        button_cards.append(
            f'<div class="touch-config button-config"><input type="hidden" name="input_button_id" value="{html.escape(bid,quote=True)}">'
            f'<h3>{html.escape(label)}</h3><p class="hint">{html.escape(meta)}</p><div class="touch-section"><h4>Aktionen</h4><div class="grid">'
            f'<label>Kurzer Druck<select name="input_{html.escape(bid,quote=True)}_single_tap">{_action_options(single)}</select><small>Öffnet die gewählte Ansicht für 60 Sekunden.</small></label>'
            f'<label>Doppeldruck<select name="input_{html.escape(bid,quote=True)}_double_tap">{_action_options(double,extras=[("show_wifi_qr","WLAN-QR-Code anzeigen")])}</select></label>'
            f'<label>Gedrückthalten<select name="input_{html.escape(bid,quote=True)}_hold">{_action_options(hold,extras=[("show_wifi_qr","WLAN-QR-Code anzeigen"),("temporary_light","Beleuchtung 60 Sek. – weiß, 60 %")])}</select></label>'
            '</div></div></div>'
        )
    generic_buttons_html="".join(button_cards) or '<p class="hint">Dieses Gerät meldet keine konfigurierbaren Tasten.</p>'
    # Bedienung gehört zum aktuell ausgewählten Display. Ein anderes Display im
    # Verbund darf keinen leeren Bedienungs-Menüpunkt für dieses Display erzeugen.
    show_controls_nav = touch_count > 0
    if active_page == "buttons" and not show_controls_nav:
        active_page = "hardware"
    # Anzeige ist eine Eigenschaft des ausgewählten Geräts, nicht seiner Rolle.
    # Ein lokaler Headless-Master kann weiterhin Remote-Displays verwalten, hat
    # aber selbst keine Anzeige-Seite. Remote-Geräte richten sich nach ihren
    # gemeldeten Display-Capabilities und ihrer DisplayConfig.
    selected_caps = NodeCapabilities.from_raw(selected_device.capabilities)
    visible_full_width = max(1, int(selected_caps.display.width or 480))
    visible_full_height = max(1, int(selected_caps.display.height or 800))
    visible_width_stored = int(_get(data, "display", "visible_width_pixels", default=0) or 0)
    visible_width_value = visible_full_width if visible_width_stored <= 0 else max(1, min(visible_full_width, visible_width_stored))
    visible_height_value = max(1, int(round(visible_full_height * (visible_width_value / visible_full_width))))
    configured_display_present = bool(_get(data, "display", "enabled", default=True))
    capability_display_present = bool(
        selected_caps.display.panel or
        (selected_caps.display.width > 0 and selected_caps.display.height > 0)
    )
    # Local display enablement is a local hardware/setup choice. For remote nodes,
    # advertised capabilities are the physical truth and must not be masked by a
    # copied source profile flag.
    show_display_nav = configured_display_present if selected_device.local else capability_display_present
    if active_page == "display" and not show_display_nav and not modules_workspace:
        active_page = "start" if selected_device.local else "diagnostics"
    display_nav_html = (
        f'<a class="{"active" if active_page == "display" and not modules_workspace else ""}" href="{nav_url("display")}"><span>Anzeige</span></a>'
        if show_display_nav else ""
    )
    active_module_count = sum(1 for module_id, _, _ in MODULES if enabled(module_id, "prusa" if module_id == "printer" else module_id))
    panel_labels = {"waveshare_7in5_v2": "Waveshare 7,5 V2", "waveshare_7in5b_v1": "Waveshare 7,5 B V1 (S/W/Rot · 640×384)", "waveshare_7in5b_v2": "Waveshare 7,5 B V2 (S/W/Rot)", "gooddisplay_gdey075t7": "GDEY075T7"}
    light_labels = {"none": "Keine", "cob": "COB", "ws2812": "WS2812", "sk6812": "SK6812"}
    local_display_cfg = gen2_store.display_config(identity.device_id)
    local_display_enabled = bool(dict(local_display_cfg.get("display", {})).get("enabled", True))
    if role == "satellite":
        operation_mode = "Satellite"
    elif role == "standby":
        operation_mode = "Standby-Master"
    elif role == "active":
        operation_mode = "Master" if local_display_enabled else "Headless"
    else:
        operation_mode = "Eigenständig" if local_display_enabled else "Headless"

    federation_total = (1 if local_display_enabled else 0) + len(remote_members)
    ui_remote_states = [member_ui_reachability(member) for member in remote_members]
    online_remote = sum(1 for state in ui_remote_states if state == "reachable")
    unknown_remote = sum(1 for state in ui_remote_states if state == "unknown")
    offline_remote = sum(1 for state in ui_remote_states if state == "unreachable")
    if role in {"satellite", "standby"}:
        federation_status = "Mit Master verbunden" if cluster is not None else "Noch keinem Verbund zugeordnet"
    elif federation_total == 0:
        federation_status = "0 Anzeigen"
    elif offline_remote:
        federation_status = f"{federation_total} Anzeige{'n' if federation_total != 1 else ''} · {offline_remote} offline"
    elif unknown_remote:
        federation_status = f"{federation_total} Anzeige{'n' if federation_total != 1 else ''} · {unknown_remote} Status unbekannt"
    else:
        federation_status = f"{federation_total} Anzeige{'n' if federation_total != 1 else ''} · alle online"

    # Start-page health is deliberately conservative and derives only from
    # current, already available runtime state. Historical diagnostic events do
    # not affect this verdict. Version data comes from authenticated node HELLOs.
    # A plain release mismatch is a visible degradation ("Zickt."); a protocol
    # mismatch can prevent normal node operation and therefore escalates to
    # "Kaputt.". This does not change update or pairing behaviour.
    start_health_warnings: list[str] = []
    start_health_errors: list[str] = []
    if selected_device.local and lighting in {"ws2812", "sk6812"}:
        led_count = max(0, int(physical_lighting.get("led_count", 0) or 0))
        assigned: set[int] = set()
        for side in ("right", "top", "left", "bottom"):
            segment = lighting_segments.get(side, {})
            segment = dict(segment) if isinstance(segment, dict) else {}
            start = int(segment.get("start", 0) or 0)
            end = int(segment.get("end", 0) or 0)
            if start and end:
                step = 1 if end >= start else -1
                assigned.update(range(start, end + step, step))
        missing_count = len(set(range(1, led_count + 1)) - assigned) if led_count else 0
        if led_count <= 0 or missing_count:
            detail = "LED-Anzahl fehlt." if led_count <= 0 else f"{missing_count} von {led_count} LEDs sind noch keiner Rahmenseite zugeordnet."
            start_health_warnings.append(f"LED-Einrichtung ausstehend: {detail} Bitte unter Gerät → Hardware vervollständigen.")
    if role in {"active", "standalone"} and ha_connected is False:
        start_health_errors.append("Home Assistant ist aktuell nicht erreichbar.")
    if role in {"satellite", "standby"} and cluster is None:
        start_health_warnings.append("Die Verbindung zum aktiven Master fehlt.")
    if role in {"active", "standalone"}:
        if offline_remote:
            start_health_warnings.append(
                f"{offline_remote} Display{'s sind' if offline_remote != 1 else ' ist'} offline."
            )
        if unknown_remote:
            start_health_warnings.append(
                f"Bei {unknown_remote} Display{'s ist' if unknown_remote != 1 else ' ist'} der Status unbekannt."
            )
        for member in remote_members:
            node_name = str(member.name or member.device_id or "CURNT-Node").strip()
            reported_version = str(member.version or "").strip()
            compatibility = member_compatibility(member)
            protocol_version = compatibility.protocol_version
            platform = compatibility.platform
            node_kind = "ESP-Node" if platform == "esp32" else "Node"
            if not compatibility.protocol_compatible:
                start_health_errors.append(
                    f"{node_kind} {node_name} verwendet Protokoll v{protocol_version}; erwartet wird v{NODE_PROTOCOL_VERSION}."
                )
            if not compatibility.runtime_schema_compatible:
                start_health_errors.append(
                    f"{node_kind} {node_name} unterstützt das benötigte Runtime-Schema v{NODE_RUNTIME_SCHEMA_VERSION} nicht."
                )
            if platform != "esp32":
                if not reported_version:
                    start_health_warnings.append(f"{node_kind} {node_name} meldet keine Versionsinformation.")
                elif compatibility.software_update_required:
                    start_health_warnings.append(
                        f"{node_kind} {node_name} meldet Version {reported_version}; der Master läuft mit {VERSION}."
                    )
    if start_health_errors:
        start_health = "Kaputt."
        start_health_class = "health-error"
        start_health_details = start_health_errors + start_health_warnings
    elif start_health_warnings:
        start_health = "Zickt."
        start_health_class = "health-warning"
        start_health_details = start_health_warnings
    else:
        start_health = "Alles läuft."
        start_health_class = "health-ok"
        start_health_details = []
    start_health_details_html = "".join(
        f'<p class="health-detail">{html.escape(detail)}</p>' for detail in start_health_details
    )

    if ha_cache_updated_at:
        try:
            cache_time = time.strftime("%d.%m. %H:%M", time.localtime(ha_cache_updated_at))
        except Exception:
            cache_time = "unbekannt"
    else:
        cache_time = "noch nicht eingelesen"
    try:
        uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
        uptime_minutes = max(0, int(uptime_seconds // 60))
        uptime_text = f"{uptime_minutes // 60} Std. {uptime_minutes % 60:02d} Min."
    except Exception:
        uptime_text = "–"
    local_caps = NodeCapabilities.from_raw(local_hardware.capabilities())
    local_panel = local_caps.display.panel or "waveshare_7in5_v2"
    local_lighting = local_caps.lighting.type or "none"
    local_touch_count = int(local_caps.input.raw.get("count", 0) or 0)
    own_display_cfg = gen2_store.display_config(identity.device_id)
    local_active_module_count = sum(
        1 for module_id, _, _ in MODULES
        if bool(dict(dict(own_display_cfg.get("modules", {})).get(module_id, {})).get("enabled", False))
    )
    system_rows = (
        f'<div class="system-row"><span>CURNT</span><b>{html.escape(local_name)}</b></div>'
        f'<div class="system-row"><span>Raum</span><b>{html.escape(local_room or "Nicht festgelegt")}</b></div>'
        f'<div class="system-row"><span>Betriebsmodus</span><b>{html.escape(operation_mode)}</b></div>'
        f'<div class="system-row"><span>Verbund</span><span class="federation-value"><b id="federation-status">{html.escape(federation_status)}</b>{("<button type=\"button\" class=\"link-button federation-retry\" id=\"federation-retry\">Erneut prüfen</button>" if role in {"active", "standalone"} else "")}</span></div>'
        f'<div class="system-row"><span>Version</span><b>{html.escape(VERSION)}</b></div>'
        f'<div class="system-row"><span>Display</span><b>{html.escape(panel_labels.get(local_panel, local_panel)) if local_display_enabled else "Kein lokales Display"}</b></div>'
        f'<div class="system-row"><span>Module</span><b>{local_active_module_count} aktiv</b></div>'
        f'<div class="system-row"><span>Beleuchtung</span><b>{html.escape(light_labels.get(local_lighting, local_lighting))}</b></div>'
        f'<div class="system-row"><span>Buttons</span><b>{local_touch_count}</b></div>'
        f'<div class="system-row"><span>Uptime</span><b>{html.escape(uptime_text)}</b></div>'
        f'{battery_system_rows}'
    )
    # Master Apps are intentionally separate from display output channels.
    # They are visible only when an app is actually configured and usable.
    # The MeshCore app belongs to the active master/Companion, not to any
    # display node's MeshCoreTastic module switch. A display module may be off
    # on MoD while another satellite still uses it.
    _paired_meshcore_companions = [x for x in _all_paired_companions if str(getattr(x, "protocol", "")).lower() == "meshcore"]
    mesh_app_available = bool(
        selected_device.local and role in {"active", "standalone"} and _paired_meshcore_companions
    )
    # Modules are a device-scoped application entry, even without MeshCore.
    # Separate page ownership; one native display transaction preserves fields
    # from the other workspace without copying or moving browser controls.
    apps_nav_html = (
        f'<a class="{"active" if modules_workspace else ""}" href="{nav_url("modules")}"><span>Module</span></a>'
        + (f'<a class="{"active" if active_page == "apps" else ""}" href="{nav_url("apps")}"><svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg><span>MeshCore</span></a>' if mesh_app_available else "")
    )
    # Device-scoped, single-level tabs: never repeat the same destinations as
    # large entry cards inside the content frame.
    if active_page == "apps" and not mesh_app_available:
        active_page = "start" if selected_device.local else "diagnostics"
    frame_tabs_html = ""
    if badgeware_key:
        if active_page in {"applications", "applications_print", "applications_room", "applications_timer"}:
            # Both desktop tabs and mobile picker use the same destinations.
            # A fifth (or tenth) app will not stretch the mobile page.
            app_destinations = (("applications", "Music Remote"), ("applications_print", "Print Monitor"),
                                ("applications_room", "Room Control"), ("applications_timer", "Timer"))
            frame_tabs_html = (
                '<nav class="frame-tabs" aria-label="Inhalt">'
                + ''.join(f'<a class="{"active" if active_page == page else ""}" aria-current="{"page" if active_page == page else "false"}" href="{html.escape(nav_url(page), quote=True)}">{title}</a>' for page, title in app_destinations)
                + '</nav><div class="frame-app-picker">'
                + f'<select aria-label="{"Choose application" if module_form_language == "en" else "Anwendung wählen"}" onchange="window.location.assign(this.value)">'
                + ''.join(f'<option value="{html.escape(nav_url(page), quote=True)}"{" selected" if active_page == page else ""}>{title}</option>' for page, title in app_destinations)
                + '</select></div>'
            )
    elif active_page in {"device", "hardware", "multi", "buttons"}:
        frame_tabs_html = (
            '<nav class="frame-tabs" aria-label="Gerätekonfiguration">'
            + f'<a class="{"active" if active_page in {"device", "hardware"} else ""}" href="{nav_url("hardware")}" aria-current="{'page' if active_page in {'device','hardware'} else 'false'}">Hardware</a>'
            + (f'<a class="{"active" if active_page == "buttons" else ""}" href="{nav_url("buttons")}" aria-current="{"page" if active_page == "buttons" else "false"}">Bedienung</a>' if show_controls_nav else "")
            + f'<a class="{"active" if active_page == "multi" else ""}" href="{nav_url("multi")}" aria-current="{'page' if active_page == 'multi' else 'false'}">CURNT-Verbund</a>'
            + '</nav>'
        )
    elif modules_workspace or active_page == "apps":
        frame_tabs_html = '<nav class="frame-tabs" aria-label="Inhalt">' + apps_nav_html + '</nav>'
    configurable_pages = {"display", "modules", "device", "hardware", "buttons", "system"}
    form_save_scope = "display" if modules_workspace else "hardware" if active_page == "device" else active_page
    restart_required = CONFIG_PATH.with_name("restart_required").exists()
    action_bar_html = render_action_bar(
        csrf_token=csrf_token, return_page=active_page, save_form_id="display-config-form",
        restart_required=restart_required, current_device_id=current_device_id,
    ) if active_page in configurable_pages or restart_required else ""
    mesh_app_html = ""
    if mesh_app_available and active_page == "apps":
        try:
            from curnt.modules.meshcoretastic.store import MeshMessageStore as _AppMessageStore
            _app_store = _AppMessageStore(CONFIG_PATH.parent)
            _app_messages = _app_store.load()
        except Exception:
            _app_store = None
            _app_messages = []
        _app_messages = sorted(_app_messages, key=lambda m: (m.received_at or m.timestamp), reverse=False)
        _last_pull_text = "Noch nicht erfolgreich abgerufen"
        try:
            _last_pull_raw = str(dict(_mesh_state.get("connection", {})).get("last_success", "") or "").strip()
            if _last_pull_raw:
                _last_pull_dt = datetime.fromisoformat(_last_pull_raw.replace("Z", "+00:00")).astimezone(ZoneInfo(timezone))
                _last_pull_text = _last_pull_dt.strftime("%d.%m.%Y · %H:%M")
        except Exception:
            pass
        _channel_meta = {str(x.get("id")): str(x.get("name") or ("Channel " + str(x.get("id")))) for x in _channels}
        _pending_channels = {}
        _pending_channel_deletes = set()
        try:
            _pending_ops = json.loads((CONFIG_PATH.parent / "meshcoretastic_management.json").read_text(encoding="utf-8"))
            if not isinstance(_pending_ops, list): _pending_ops = []
        except Exception:
            _pending_ops = []
        for _op in _pending_ops:
            if not isinstance(_op, dict) or int(_op.get("schema_version", 0) or 0) != 2:
                continue
            if str(_op.get("op", "")) == "set_channel":
                _pending_channels[str(_op.get("index", ""))] = str(_op.get("name") or "Channel")
            elif str(_op.get("op", "")) == "delete_channel":
                _pending_channel_deletes.add(str(_op.get("index", "")))
        def _app_time(m):
            try:
                # Show the sender timestamp. received_at remains CURNT's local
                # ingestion/cursor time and must not rewrite message history.
                dt = m.timestamp.astimezone(ZoneInfo(timezone))
                return dt.strftime("%d.%m.%Y · %H:%M")
            except Exception:
                return ""
        _mesh_device = dict(_mesh_state.get("device", {})) if isinstance(_mesh_state.get("device", {}), dict) else {}
        _own_mesh_name = str(_mesh_device.get("adv_name") or _mesh_device.get("name") or "").strip()
        _own_mention_re = re.compile(
            r"@\[" + re.escape(_own_mesh_name) + r"\]|@" + re.escape(_own_mesh_name) + r"(?![A-Za-z0-9_.-])"
        ) if _own_mesh_name else None
        def _message_html(text):
            value=str(text or "")
            if _own_mention_re is None:
                return html.escape(value)
            out=[]; pos=0
            for match in _own_mention_re.finditer(value):
                out.append(html.escape(value[pos:match.start()]))
                out.append('<strong class="mesh-own-mention">'+html.escape(match.group(0))+'</strong>')
                pos=match.end()
            out.append(html.escape(value[pos:]))
            return ''.join(out)
        def _bubble(m):
            pdata=dict(m.protocol_data or {})
            outgoing = bool(pdata.get("outgoing", False))
            who = "Ich" if outgoing else str(m.sender or "MeshCore")
            if not outgoing and m.type == "direct":
                _prefix=str(pdata.get("contact_prefix") or pdata.get("pubkey_prefix") or "").strip().lower()
                if _prefix:
                    try:
                        _resolved=_resolve_contact(_prefix)
                        if _resolved.get("public_key"): who=str(_resolved.get("name") or who)
                    except NameError:
                        pass
            stamp=(m.received_at or m.timestamp).isoformat()
            status_html=""
            detail_html=""
            if outgoing:
                from curnt.modules.meshcoretastic.delivery import delivery_view
                delivery=delivery_view(pdata)
                status_html='<span class="mesh-delivery" title="'+html.escape(str(delivery["error"]),quote=True)+'">'+html.escape(str(delivery["label"]))+'</span>'
            else:
                details=[]
                try:
                    _path_len=pdata.get("path_len")
                    if _path_len is not None:
                        _hops=int(_path_len)
                        if _hops == 255:
                            details.append("Direkt")
                        elif _hops >= 0:
                            details.append(str(_hops)+(" Hop" if _hops == 1 else " Hops"))
                            _hash_size=pdata.get("path_hash_size")
                            if _hash_size is not None and int(_hash_size) in {1,2,3,4}:
                                details.append(str(int(_hash_size))+" Byte")
                except (TypeError,ValueError): pass
                if m.snr is not None:
                    try: details.append("SNR "+("+" if float(m.snr)>=0 else "")+("%.1f" % float(m.snr)).replace(".",",")+" dB")
                    except (TypeError,ValueError): pass
                if details: detail_html='<span class="mesh-radio-meta">'+html.escape(" · ".join(details))+'</span>'
            display_text=str(m.text)
            reply_attrs=""
            if not outgoing and m.type == "channel":
                prefix=who+":"
                if display_text.startswith(prefix):
                    display_text=display_text[len(prefix):].lstrip()
                reply_attrs=' data-reply-sender="'+html.escape(who,quote=True)+'"'
            return '<article data-id="'+html.escape(str(m.message_id),quote=True)+'" data-time="'+html.escape(stamp,quote=True)+'"'+reply_attrs+' class="mesh-msg'+(' outgoing' if outgoing else '')+'"><header><b>'+html.escape(who)+'</b><span class="mesh-msg-meta">'+status_html+detail_html+'<time>'+html.escape(_app_time(m))+'</time></span></header><p>'+_message_html(display_text)+'</p></article>'
        def _channel_label(name):
            clean=str(name or "").lstrip("#").strip()
            return "#" + (clean or "Channel")
        _global_send = _app_store.global_send_defaults() if _app_store else {"scope":"", "path_hash_size":1}
        def _size_options(selected):
            return ''.join('<option value="'+str(n)+'"'+(' selected' if int(selected)==n else '')+'>'+str(n)+' Byte</option>' for n in (1,2,3))
        def _send_options(kind, target, *, removable=False):
            current=_app_store.conversation_send_settings(kind,target) if _app_store else {**_global_send,"inherit":True}
            checked=' checked' if current.get("inherit",True) else ''
            disabled=' disabled' if current.get("inherit",True) else ''
            chat_delete='<form method="post" action="/meshcore/chat/delete" class="mesh-danger-form" onsubmit="return confirm(\'Diesen Chatverlauf wirklich löschen?\')"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="kind" value="'+html.escape(kind,quote=True)+'"><input type="hidden" name="target" value="'+html.escape(str(target),quote=True)+'"><button type="submit" class="secondary danger">Chatverlauf löschen</button></form>'
            remove=''
            if removable:
                remove='<form method="post" action="/meshcore/channel/remove" class="mesh-danger-form" onsubmit="return confirm(\'Diesen Channel wirklich vom Companion entfernen?\')"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="channel_id" value="'+html.escape(str(target),quote=True)+'"><button type="submit" class="secondary danger">Channel entfernen</button></form>'
            return '<details class="mesh-send-menu"><summary aria-label="Chat-Optionen">⋯</summary><div class="mesh-send-menu-panel"><form method="post" action="/meshcore/send-options"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="kind" value="'+html.escape(kind,quote=True)+'"><input type="hidden" name="target" value="'+html.escape(str(target),quote=True)+'"><label class="mesh-inherit"><input type="checkbox" name="inherit" data-mesh-inherit'+checked+'> Globale Sendeeinstellung verwenden</label><small class="mesh-inherited-summary" data-mesh-inherited-summary>'+html.escape(str(_global_send.get("scope","") or "Kein Scope"))+' · '+html.escape(str(_global_send.get("path_hash_size",1)))+' Byte</small><div class="mesh-send-fields" data-mesh-send-fields><label>Region / Scope<input name="send_scope" value="'+html.escape(str(current.get("scope","") or ""),quote=True)+'" placeholder="z. B. de-nw"'+disabled+'></label><label>Path Hash Size<select name="path_hash_size"'+disabled+'>'+_size_options(current.get("path_hash_size",1))+'</select></label></div><button type="submit" class="mesh-send-apply">Übernehmen</button></form>'+chat_delete+remove+'</div></details>'

        _channel_panels=[]
        for cid, cname in sorted(_channel_meta.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 999):
            msgs=[m for m in _app_messages if m.type=="channel" and str(m.channel_id)==cid][-50:]
            label=_channel_label(cname)
            send_menu=_send_options("channel",cid,removable=(cid != "hashtag:public"))
            _channel_panels.append('<div class="mesh-thread" data-mesh-thread="channel:'+html.escape(cid,quote=True)+'" data-mesh-kind="channel" data-mesh-target="'+html.escape(cid,quote=True)+'" hidden><div class="mesh-history-scroll" data-mesh-history><div class="mesh-history-sentinel"></div>'+(''.join(_bubble(m) for m in msgs) or '<p class="hint">Noch keine Nachrichten in diesem Channel.</p>')+'</div><div class="mesh-composer"><div class="mesh-reply-state" data-mesh-reply-state hidden><span>Antwort an <b data-mesh-reply-name></b></span><button type="button" class="secondary" data-mesh-reply-apply>Antworten</button><button type="button" class="secondary" data-mesh-reply-cancel aria-label="Antwort abbrechen">×</button></div><div class="mesh-composer-controls"><form class="mesh-compose" method="post" action="/meshcore/send"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="kind" value="channel"><input type="hidden" name="target" value="'+html.escape(cid,quote=True)+'"><span class="mesh-message-field"><input name="message" data-mesh-byte-limit="'+str(max(0,160-len(_own_mesh_name.encode("utf-8"))-2))+'" required placeholder="Nachricht an '+html.escape(label,quote=True)+' …" autocomplete="off"><span class="mesh-byte-count" data-mesh-byte-count></span></span><div class="mesh-emoji"><button type="button" class="secondary mesh-emoji-toggle" aria-label="Emoji einfügen" title="Emoji einfügen">☺</button><div class="mesh-emoji-panel" hidden><button type="button">😀</button><button type="button">😂</button><button type="button">😊</button><button type="button">😉</button><button type="button">😍</button><button type="button">🥳</button><button type="button">😎</button><button type="button">🤔</button><button type="button">👍</button><button type="button">👎</button><button type="button">👏</button><button type="button">👋</button><button type="button">🙏</button><button type="button">❤️</button><button type="button">🔥</button><button type="button">🎉</button><button type="button">☕</button><button type="button">🍻</button><button type="button">🚲</button><button type="button">🌧️</button><button type="button">☀️</button><button type="button">⚡</button><button type="button">📡</button><button type="button">📍</button></div></div><button type="submit">Senden</button></form>'+send_menu+'</div></div></div>')
        _directs={}
        for m in _app_messages:
            if m.type != "direct": continue
            pdata=dict(m.protocol_data or {})
            outgoing=bool(pdata.get("outgoing",False))
            prefix=str(pdata.get("contact_prefix") or ("" if outgoing else pdata.get("pubkey_prefix", ""))).strip().lower()
            if not prefix: continue
            name=str(pdata.get("recipient") if outgoing else (pdata.get("contact_name") or m.sender) or prefix)
            entry=_directs.setdefault(prefix,{"name":name,"messages":[]})
            if name and (entry["name"]==prefix or not entry["name"]): entry["name"]=name
            entry["messages"].append(m)
        # One contact resolver owns human-readable DM names; transport still uses keys.
        from curnt.modules.meshcoretastic.contacts import contact_cache as _contact_cache, resolve_contact as _resolve_cached_contact
        _contacts=[c for c in _contact_cache(_mesh_state.get("contacts", [])) if len(c.get("public_key", "")) >= 12]
        def _resolve_contact(_prefix):
            return _resolve_cached_contact(_contacts, _prefix)
        # Contacts live in the + picker. A DM tab represents an actual local
        # conversation, not every contact known by the Companion. This also means
        # deleting a DM history removes its tab without deleting the contact.
        for _prefix,_entry in list(_directs.items()):
            _resolved=_resolve_contact(_prefix)
            if _resolved.get("public_key"):
                _entry["public_key"]=_resolved["public_key"]
                _entry["name"]=_resolved["name"]
                # One resolved name is also used by every existing bubble in this
                # thread; stale historical prefix labels are presentation only.
        _direct_selector=''.join('<button type="button" class="mesh-dm-contact" data-mesh-dm="'+html.escape(prefix,quote=True)+'">'+html.escape(str(v["name"]))+'</button>' for prefix,v in sorted(_directs.items(), key=lambda x: str(x[1].get("name","")).lower())) + '<button type="button" class="mesh-dm-contact mesh-add-button" data-mesh-open-dm aria-label="Neue Direktnachricht">＋</button>'
        _direct_panels=[]
        for prefix,v in _directs.items():
            send_menu=_send_options("direct",prefix)
            _direct_panels.append('<div class="mesh-dm-thread" data-mesh-dm-thread="'+html.escape(prefix,quote=True)+'" data-mesh-kind="direct" data-mesh-target="'+html.escape(prefix,quote=True)+'" hidden><div class="mesh-history-scroll" data-mesh-history><div class="mesh-history-sentinel"></div>'+''.join(_bubble(m) for m in v["messages"][-50:])+'</div><div class="mesh-composer"><div class="mesh-composer-controls"><form class="mesh-compose" method="post" action="/meshcore/send"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="kind" value="direct"><input type="hidden" name="target" value="'+html.escape(prefix,quote=True)+'"><span class="mesh-message-field"><input name="message" data-mesh-byte-limit="160" required placeholder="Direktnachricht an '+html.escape(str(v["name"]),quote=True)+' …" autocomplete="off"><span class="mesh-byte-count" data-mesh-byte-count></span></span><div class="mesh-emoji"><button type="button" class="secondary mesh-emoji-toggle" aria-label="Emoji einfügen" title="Emoji einfügen">☺</button><div class="mesh-emoji-panel" hidden><button type="button">😀</button><button type="button">😂</button><button type="button">😊</button><button type="button">😉</button><button type="button">😍</button><button type="button">🥳</button><button type="button">😎</button><button type="button">🤔</button><button type="button">👍</button><button type="button">👎</button><button type="button">👏</button><button type="button">👋</button><button type="button">🙏</button><button type="button">❤️</button><button type="button">🔥</button><button type="button">🎉</button><button type="button">☕</button><button type="button">🍻</button><button type="button">🚲</button><button type="button">🌧️</button><button type="button">☀️</button><button type="button">⚡</button><button type="button">📡</button><button type="button">📍</button></div></div><button type="submit">Senden</button></form>'+send_menu+'</div></div></div>')
        _direct_panels=''.join(_direct_panels)
        _tabs='<button type="button" class="mesh-app-tab active" data-mesh-tab="direct">Direkt</button>'+''.join('<button type="button" class="mesh-app-tab" data-mesh-tab="channel:'+html.escape(cid,quote=True)+'" data-mesh-channel-tab="'+html.escape(cid,quote=True)+'">'+html.escape(_channel_label(cname))+'<span class="mesh-unread-dot" aria-label="Neue Nachricht" hidden></span></button>' for cid,cname in sorted(_channel_meta.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 999))+''.join('<span class="mesh-app-tab mesh-pending-channel">'+html.escape(_channel_label(name))+' · wird übertragen …</span>' for cid,name in sorted(_pending_channels.items()) if cid not in _channel_meta)+'<button type="button" class="mesh-app-tab mesh-add-button" data-mesh-open-channel aria-label="Channel hinzufügen">＋</button>'
        _contact_picker = ''.join('<button type="button" class="mesh-dm-contact" data-mesh-start-dm="'+html.escape(c["public_key"][:12],quote=True)+'">'+html.escape(c["name"])+'</button>' for c in sorted(_contacts,key=lambda x:x["name"].lower())) or '<span class="hint">Keine Kontakte vom Companion bekannt.</span>'
        _channel_add = '<div class="mesh-quick-add" data-mesh-channel-add hidden><form class="mesh-channel-add" method="post" action="/meshcore/channel/add"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><label>Channel<input name="channel_name" maxlength="32" required placeholder="Name oder #Name"></label><label>Typ<select name="channel_type" data-mesh-channel-type><option value="hashtag" selected>Hashtag-Channel</option><option value="private">Privater Channel</option></select></label><label data-mesh-channel-secret hidden>Secret<input name="channel_secret" minlength="32" maxlength="32" placeholder="32 Hex-Zeichen"></label><button type="submit">Hinzufügen</button><button type="button" class="secondary" data-mesh-add-close>Abbrechen</button></form><small>Hashtag-Channels benötigen kein Secret. Private Channels verwenden ein 16-Byte-Secret.</small></div>'
        _dm_add = '<div class="mesh-quick-add" data-mesh-dm-add hidden><b>Neue Direktnachricht</b><div class="mesh-contact-picker">'+_contact_picker+'</div><button type="button" class="secondary" data-mesh-add-close>Abbrechen</button></div>'
        _global_options = '<div class="mesh-options" data-mesh-global-panel hidden><form method="post" action="/meshcore/options"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><h3>Globale MeshCore-Einstellungen</h3><div class="mesh-options-grid"><label>Nachrichten aufbewahren<select name="channel_retention">'+''.join('<option value="'+k+'"'+(' selected' if k==(_app_store.retention() if _app_store else "3months") else '')+'>'+v+'</option>' for k,v in {"week":"1 Woche","month":"1 Monat","3months":"3 Monate","6months":"6 Monate","year":"1 Jahr"}.items())+'</select></label><label>Region / Scope<input name="send_scope" value="'+html.escape(str(_global_send.get("scope","") or ""),quote=True)+'" placeholder="leer = kein Scope"></label><label>Path Hash Size<select name="path_hash_size">'+_size_options(_global_send.get("path_hash_size",1))+'</select></label></div><div class="mesh-options-actions"><button type="submit">Speichern</button><button type="button" class="secondary" data-mesh-global-close>Schließen</button></div></form><form method="post" action="/meshcore/contacts/refresh" class="mesh-contact-refresh"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><input type="hidden" name="companion_id" value="'+html.escape(str(_mesh_cfg.get("companion_id","") or ""),quote=True)+'"><button type="submit" class="secondary">Kontakte aktualisieren</button><small>Lädt die Kontaktliste einmalig neu vom Companion.</small></form></div>'
        mesh_app_html = f'<section class="page-section mesh-app{page_classes("apps", first=True)}" data-page="apps"><div class="mesh-app-title"><h2>MeshCore</h2><div class="mesh-app-title-actions"><span class="mesh-last-pull">Zuletzt abgerufen: '+html.escape(_last_pull_text)+'</span><button type="button" class="secondary mesh-options-toggle" data-mesh-global-options>Optionen</button></div></div>'+_global_options+_channel_add+_dm_add+'<div class="mesh-chat" data-mesh-chat data-mesh-own-name="'+html.escape(_own_mesh_name,quote=True)+'"><div class="mesh-app-tabs">'+_tabs+'</div><div class="mesh-thread" data-mesh-thread="direct"><div class="mesh-dm-contacts">'+_direct_selector+'</div>'+_direct_panels+'</div>'+''.join(_channel_panels)+'</div></section>'

    patchnotes = (
        "<li><b>0.6.15rc18:</b> Bluetooth-Discovery folgt jetzt dem auf MoD verifizierten normalen BlueZ-Scanpfad; schwache Geräte werden vor Detailabfragen verworfen und MeshCore wird ausschließlich über den Companion-Service erkannt.</li><li><b>0.6.15rc17:</b> Bluetooth-Discovery setzt den −80-dBm-Filter direkt in BlueZ und aktiviert DuplicateData, damit auch bereits bekannte Geräte bei einem neuen manuellen Scan wieder gemeldet werden.</li><li><b>0.6.15rc16:</b> Bluetooth-Scan filtert schwache Geräte vor der Detailauflösung.</li><li><b>0.6.15rc15:</b> Bluetooth-rfkill wird beim Boot systemseitig vorbereitet; der rc14-sudo-Helper wurde vollständig entfernt.</li>"
        "<li><b>0.6.15rc13:</b> MeshCoreTastic als effizienter Bluetooth-Pull: kurz verbinden, Nachrichten/Channels abrufen, wieder trennen; Bluetooth-Suche nur auf Knopfdruck.</li>"
        "<li><b>0.6.15rc10:</b> Recovery-/Effizienz-Hardening: sichererer Verbund-Setup-Default, geschützter Identity-Restore, weniger SD-Schreibverstärkung, Reboot-Loop-Schutz und kompakterer Abfahrts-Overview.</li>"
        "<li><b>0.6.15rc9:</b> Meshtastic-Transport über den erkannten Bluetooth-Companion mit Channel-Synchronisierung.</li>"
        "<li><b>0.6.15rc3:</b> Bluetooth-Companions können beim ersten Koppeln eine PIN verwenden; MeshCore 123456 ist vorbelegt und wird nicht gespeichert.</li>"
        "<li><b>0.6.15rc2:</b> Akku-Kalibrierhistorie ignoriert isolierte A→B→A-Prozent-Ausreißer für die Wechsel-/Aktivitätsbasis; Rohmessungen bleiben unverändert erhalten.</li>"
        "<li><b>0.6.15rc1:</b> Verbundene Gerätezeile mit mittig einsortiertem Master, zentrierte Einzel-Vorschauauswahl und schärfere Akku-Prozenttypografie auf Pink.</li>"
        "<li><b>0.6.14:</b> Generische Tasten-Unterstützung verbindet TTP223- und physische Node-Tasten mit demselben CURNT-Eingabevertrag; EE04/Pink kann seine drei Board-Tasten als Capabilities melden.</li>"
        "<li>Akku-/Deep-Sleep-Diagnose und Akkuhistorie wurden erweitert. Die CURNT-Mode-Akkuanzeige ist eine ruhige Kontur und erscheint nun auch sofort in der initialen Pink-Browser-Vorschau.</li>"
        "<li>Die Webnavigation folgt den tatsächlichen Gerätefähigkeiten: Headless-Geräte zeigen keine Anzeige-Seite, Geräte ohne Eingabehardware keine Bedienungsseite.</li>"
        "<li>Raspberry-Satellites zeigen ihre gemeldete lokale Hardware wieder vollständig in der Diagnose.</li>"
        "<li><b>0.6.13:</b> Stable-Updater, Wartungsmodus und persistente Sleep-Telemetrie für Akku-/Deep-Sleep-Nodes.</li>"
    )
    # The active top-navigation item already names the page. Repeating the same
    # label as a large H1 wastes vertical space and makes page transitions jump.
    page_heading_html = ""
    selected_light = NodeCapabilities.from_raw(selected_device.capabilities).lighting
    light_state = HALightStateStore(CONFIG_PATH.parent / "ha_light_state.json")
    stored_light = light_state.get(selected_device.device_id)
    stored_last_on = light_state.last_on(selected_device.device_id)
    configured_light = float(_get(data, "backlight", "logical_brightness", default=_get(data, "backlight", "report_brightness", default=40)) or 40)
    light_level = max(1, min(100, int(round(stored_last_on or configured_light))))
    light_on = bool(stored_light is not None and stored_light > 0)
    baseline_led_pattern_html = ""
    if selected_light.addressable:
        desired_backlight = dict(data.get("backlight", {})) if isinstance(data.get("backlight", {}), dict) else {}
        baseline_pattern = normalize_baseline_led_pattern(desired_backlight.get("baseline_led_pattern"))
        baseline_led_pattern_html = (
            '<label>LEDs für Grundlicht'
            '<select name="baseline_led_pattern" form="display-config-form"'
            ">"
            f'<option value="all"{" selected" if baseline_pattern == "all" else ""}>Alle LEDs</option>'
            f'<option value="alternate"{" selected" if baseline_pattern == "alternate" else ""}>Jede zweite LED</option>'
            f'<option value="corners"{" selected" if baseline_pattern == "corners" else ""}>Eck-LEDs</option>'
            f'<option value="middle"{" selected" if baseline_pattern == "middle" else ""}>Mittlere LED jeder Seite</option>'
            '</select>'
            '<small>Gilt nur für die weiße Lese-/Grundbeleuchtung. „Eck-LEDs“ verwendet automatisch Start und Ende jeder definierten Seite; „Mittlere LED jeder Seite“ wird ebenfalls automatisch aus deren Start und Ende berechnet. Spotify, Notifications, Feedback, Tests und andere Effekte verwenden weiterhin den vollständigen Strip.</small>'
            '</label>'
        )
    light_control_html = ""
    if selected_light.present:
        light_control_html = (
            f'<section class="page-section web-light-control{page_classes("hardware")}" data-page="hardware"><h2>Grundlicht steuern</h2>'
            '<p class="hint">Manuelle Steuerung der weißen Lese-/Grundbeleuchtung. Spotify, Notifications, Feedback und andere Effekte bleiben davon unabhängig.</p>'
            f'<form id="web-light-form" method="post" action="/lighting/control">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}">'
            f'<input type="hidden" name="light_on" id="web-light-on" value="{"1" if light_on else "0"}">'
            f'<button type="button" id="web-light-toggle" class="secondary" aria-pressed="{str(light_on).lower()}">Licht {"ausschalten" if light_on else "einschalten"}</button>'
            f'<label>Helligkeit <output id="web-light-value">{light_level} %</output>'
            f'<input type="range" id="web-light-range" name="brightness" min="1" max="100" value="{light_level}"></label>'
            f'{baseline_led_pattern_html}'
            '<p class="hint" id="web-light-status" aria-live="polite"></p></form></section>'
        )
    bluetooth_companion_html = ""
    if active_page == "hardware" and selected_device.local and selected_device.device_id == identity.device_id and role in {"active", "standalone"}:
        try:
            from curnt.integrations.bluetooth import BluetoothManager
            bluetooth_manager = BluetoothManager(CONFIG_PATH.parent)
            bluetooth_adapter = bluetooth_manager.adapter_state()
            bluetooth_companions = bluetooth_manager.status()
        except Exception as exc:
            bluetooth_adapter = {"available": False, "powered": False, "blocked": False, "error": str(exc)}
            bluetooth_companions = []
        try:
            import json as _bt_json
            _protocol_state = _bt_json.loads((CONFIG_PATH.parent / "meshcoretastic_state.json").read_text(encoding="utf-8")).get("connection", {})
        except Exception:
            _protocol_state = {}
        def _bluetooth_row(item):
            selected = str(_protocol_state.get("companion_id", "")) == item.companion_id
            pstate = str(_protocol_state.get("state", "")) if selected else ""
            protocol = str(_protocol_state.get("protocol", "")).strip().lower() if selected else ""
            protocol_name = {"meshcore":"MeshCore", "meshtastic":"Meshtastic"}.get(protocol, "Mesh")
            protocol_connected = False
            if not item.enabled: state = "Pausiert"
            elif selected and pstate == "boot_wait": state = "Warte auf Systemstart …"
            elif selected and pstate == "waiting_bluetooth": state = "Warte auf Bluetooth …"
            elif selected and pstate == "detecting": state = "Protokoll wird erkannt …"
            elif selected and pstate == "connecting": state = protocol_name+" wird abgefragt …"
            elif selected and pstate == "sleeping": state = protocol_name+" bereit · BLE getrennt"
            elif selected and pstate == "recognized": state = protocol_name+" erkannt"
            elif selected and pstate == "unsupported": state = "Unbekanntes BLE-Protokoll"
            else: state = "Nicht verbunden"
            action = ('<button type="button" class="secondary" data-bluetooth-disconnect>Pausieren</button>' if item.enabled else '<button type="button" class="secondary" data-bluetooth-reconnect>Aktivieren</button>')
            return '<div class="companion-row" data-companion-id="'+html.escape(item.companion_id, quote=True)+'"><span><b>'+html.escape(item.name)+'</b><small>'+html.escape(item.address)+' · '+state+'</small></span><span>'+action+' <button type="button" class="secondary" data-bluetooth-remove>Entfernen</button></span></div>'
        companion_rows = "".join(_bluetooth_row(item) for item in bluetooth_companions) or '<p class="hint" id="bluetooth-empty">Noch kein Bluetooth-Companion gekoppelt.</p>'
        if not bluetooth_adapter.get("available"):
            adapter_text = "Kein Bluetooth-Adapter verfügbar"
        elif bluetooth_adapter.get("powered"):
            adapter_text = "Bluetooth eingeschaltet"
        elif bluetooth_adapter.get("blocked"):
            adapter_text = "Bluetooth deaktiviert / softwareseitig blockiert"
        else:
            adapter_text = "Bluetooth deaktiviert"
        enable_button = '' if bluetooth_adapter.get("powered") or not bluetooth_adapter.get("available") else '<button type="button" class="secondary" id="bluetooth-enable">Bluetooth aktivieren</button> '
        scan_disabled = '' if bluetooth_adapter.get("powered") else ' disabled'
        bluetooth_companion_html = (
            '<div class="hardware-group" id="bluetooth-companions"><h2>Bluetooth-Companions</h2>'
            '<p class="hint">Bluetooth-Datenquellen dieses Masters. Die Suche startet ausschließlich per Knopfdruck; gekoppelte Geräte bleiben gespeichert und werden von Modulen nur bei Bedarf kurz verbunden.</p>'
            '<p class="hint"><b>Status:</b> '+html.escape(adapter_text)+'</p>'
            '<p class="hint">Beim ersten Verbinden kann der Companion eine Bluetooth-PIN verlangen. Für MeshCore ist <code>123456</code> der übliche Standardwert; CURNT verwendet die PIN nur für diesen Kopplungsversuch und speichert sie nicht.</p>'
            '<div id="bluetooth-companion-list">'+companion_rows+'</div>'
            +enable_button+'<button type="button" class="secondary" id="bluetooth-scan"'+scan_disabled+'>Bluetooth-Geräte suchen</button>'
            '<p class="hint" id="bluetooth-status" aria-live="polite"></p><div id="bluetooth-scan-results" class="companion-results"></div></div>'
        )

    # The device landing page uses the same inline hardware register as the
    # Hardware tab. The former duplicate link cards are deliberately removed.
    # Keep device_start_web's adaptive-start settings below the content.
    # Rendering two full e-paper previews while generating HTML blocks the
    # entire response. On real hardware this can take many seconds before the
    # browser receives its first byte. The existing /preview/render endpoint
    # renders on explicit request instead, with the same saved form values and
    # node-owned battery information. Never do expensive rendering in GET.
    overview_preview_uri = ""
    curnt_preview_uri = ""
    mesh_app_css = r""".mesh-app{max-width:none!important;height:100%;min-height:0;overflow:hidden;}.mesh-app.page-active{display:flex;flex-direction:column;padding:0;margin:0!important}.mesh-app-title{display:flex;align-items:center;justify-content:space-between;gap:16px;padding-top:4px}.mesh-app-title h2{text-align:left;margin:0}.mesh-app-title-actions{display:flex;align-items:center;justify-content:flex-end;gap:14px;min-width:0}.mesh-last-pull{font-size:.76rem;color:var(--muted);white-space:nowrap}.mesh-options{border:1px solid var(--line);padding:12px 14px;margin:10px 0 0}.mesh-options-retention{display:grid;grid-template-columns:minmax(220px,1fr) minmax(0,1fr) auto;gap:12px;align-items:end}.mesh-options select{margin:5px 0 0}.mesh-options small{align-self:center}.mesh-options-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.mesh-options-actions{display:flex;gap:8px;margin-top:12px}.mesh-contact-refresh{display:flex;gap:10px;align-items:center;margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}.mesh-contact-refresh button{margin:0}.mesh-contact-refresh small{color:var(--muted)}.mesh-options h3{margin:0 0 10px}.mesh-inherited-summary{display:block;margin:0;color:var(--muted);font-size:.82rem}.mesh-send-fields[hidden],.mesh-inherited-summary[hidden]{display:none!important}.mesh-channel-add{display:grid;grid-template-columns:minmax(180px,.8fr) minmax(180px,.7fr) minmax(260px,1.3fr) auto;gap:12px;align-items:end;margin:10px 0 0;padding:10px 0;border-top:1px solid var(--line)}.mesh-channel-add label{margin:0}.mesh-channel-help{display:block;margin-top:6px}.mesh-chat{flex:1 1 auto;min-height:0;overflow:hidden;display:grid;grid-template-rows:auto minmax(0,1fr)}.mesh-app-tabs{display:flex;gap:7px;overflow-x:auto;overflow-y:hidden;padding:12px 0 10px;border-bottom:1px solid var(--line);scrollbar-width:thin}.mesh-app-tab,.mesh-dm-contact{border:1px solid var(--line);background:transparent;color:var(--ink);padding:8px 11px;font:inherit;font-size:.82rem;white-space:nowrap;flex:0 0 auto}.mesh-app-tab.active,.mesh-dm-contact.active{background:var(--ink);color:var(--paper);border-color:var(--ink)}.mesh-thread[data-mesh-thread]{min-height:0;overflow:hidden;padding-top:10px}.mesh-thread[data-mesh-kind]{display:grid;grid-template-rows:minmax(0,1fr) auto;row-gap:12px;min-width:0;max-width:100%}.mesh-thread[data-mesh-thread=direct]{display:grid;grid-template-rows:auto minmax(0,1fr)}.mesh-dm-contacts{display:flex;gap:7px;overflow-x:auto;overflow-y:hidden;margin:0 0 10px;padding-bottom:2px;scrollbar-width:thin}.mesh-dm-thread[data-mesh-kind]{min-height:0;min-width:0;max-width:100%;overflow:hidden;display:grid;grid-template-rows:minmax(0,1fr) auto;row-gap:12px}.mesh-history-scroll{min-height:0;min-width:0;max-width:100%;overflow-y:auto;overflow-x:hidden;scrollbar-gutter:stable;padding:2px 6px 4px 0;overscroll-behavior:contain}.mesh-history-sentinel{height:1px}.mesh-msg{width:100%;max-width:none;margin:0 0 10px;padding:10px 12px;border:1px solid var(--line);background:var(--paper)}.mesh-msg.outgoing{border-color:var(--ink)}.mesh-msg header{display:flex;justify-content:space-between;gap:14px;font-size:.76rem}.mesh-msg-meta{display:flex;gap:8px;align-items:center}.mesh-delivery{color:var(--muted);white-space:nowrap}.mesh-msg time{color:var(--muted);white-space:nowrap}.mesh-msg p{margin:5px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}.mesh-app-main{overflow:hidden!important;padding-top:18px!important;padding-bottom:18px!important}.mesh-app-main>.mesh-app{height:100%;min-height:0}.mesh-quick-add{border:1px solid var(--line);padding:12px 14px;margin-top:10px}.mesh-contact-picker{display:flex;gap:7px;overflow-x:auto;padding:10px 0}.mesh-add-button{font-weight:800}.mesh-pending-channel{color:var(--muted);border-style:dashed}.mesh-channel-add{grid-template-columns:minmax(150px,1fr) minmax(130px,.6fr) minmax(180px,1fr) auto auto}@media(max-width:700px){.mesh-app-main{padding:12px 12px 10px!important}.mesh-app-title{align-items:flex-start;gap:8px}.mesh-app-title h2{font-size:1.2rem}.mesh-app-title-actions{gap:8px}.mesh-last-pull{font-size:.68rem;max-width:45vw;overflow:hidden;text-overflow:ellipsis}.mesh-options-toggle{padding:7px 9px!important;font-size:.78rem!important}.mesh-options{max-height:42dvh;overflow-y:auto}.mesh-options-retention{grid-template-columns:1fr}.mesh-app-tab,.mesh-dm-contact{padding:7px 9px;font-size:.78rem}.mesh-thread[data-mesh-thread]{padding-top:8px}.mesh-dm-contacts{margin-bottom:8px}.mesh-history-scroll{padding-right:2px}.mesh-msg{padding:9px 10px;margin-bottom:8px}.mesh-msg header{gap:8px;align-items:flex-start}.mesh-msg-meta{gap:5px;flex-wrap:wrap;justify-content:flex-end}.mesh-msg p{font-size:.9rem}}@media(max-width:430px){.mesh-msg header{display:block}.mesh-msg-meta{justify-content:space-between;margin-top:3px}.mesh-app-tab,.mesh-dm-contact{font-size:.74rem}}.mesh-composer{position:relative;z-index:20;min-width:0;border-top:1px solid var(--line);padding-top:10px;background:var(--bg);overflow:visible}.mesh-composer-controls{display:grid;grid-template-columns:minmax(0,1fr) 48px max-content 48px;gap:8px;align-items:stretch;min-width:0;width:100%;height:48px;overflow:visible}.mesh-compose{display:contents}.mesh-compose input[type="hidden"]{display:none}.mesh-message-field{grid-column:1;position:relative;display:block;min-width:0;width:100%;height:48px;margin:0}.mesh-compose input[name="message"]{min-width:0;width:100%;height:48px;margin:0;box-sizing:border-box;padding-right:62px}.mesh-compose input[name="message"]{padding-right:58px}.mesh-byte-count{position:absolute;right:9px;bottom:7px;z-index:2;margin:0;font-size:.68rem;color:var(--muted);pointer-events:none;line-height:1}.mesh-byte-count.near-limit{font-weight:800;color:var(--ink)}.mesh-compose input[name="message"]:focus{outline:none;box-shadow:inset 0 0 0 2px var(--ink)}.mesh-emoji{grid-column:2;position:relative;min-width:0;height:48px;margin:0;overflow:visible}.mesh-emoji-toggle{width:48px!important;height:48px!important;min-height:48px!important;margin:0!important;padding:0!important;box-sizing:border-box!important;display:flex;align-items:center;justify-content:center}.mesh-compose button[type="submit"]{grid-column:3;height:48px!important;min-height:48px!important;margin:0!important;padding:0 18px!important;box-sizing:border-box!important}.mesh-emoji-panel{position:absolute;right:0;bottom:calc(100% + 8px);z-index:200;width:224px;display:grid;grid-template-columns:repeat(6,1fr);gap:4px;padding:8px;background:var(--paper);border:1px solid var(--line);box-shadow:0 8px 30px rgba(0,0,0,.18)}.mesh-emoji-panel[hidden]{display:none!important}.mesh-emoji-panel button{width:30px!important;height:30px!important;min-height:30px!important;padding:0!important;margin:0!important;background:var(--paper);color:var(--ink);border:1px solid var(--line);font-size:1rem}.mesh-reply-state{height:36px;margin:0 0 8px;padding:4px 6px 4px 10px;border:1px solid var(--line);display:flex;align-items:center;gap:8px;font-size:.78rem;background:var(--paper)}.mesh-reply-state[hidden]{display:none!important}.mesh-reply-state span{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.mesh-reply-state button{height:26px!important;min-height:26px!important;margin:0!important;padding:2px 8px!important;font-size:.72rem!important}.mesh-msg[data-reply-sender]{cursor:pointer}.mesh-msg[data-reply-sender].reply-selected{box-shadow:inset 0 0 0 2px var(--ink)}.mesh-send-menu{grid-column:4;position:relative;display:block;width:48px;height:48px;margin:0;padding:0;border:0;box-sizing:border-box;overflow:visible}.mesh-send-menu>summary{list-style:none;cursor:pointer;border:1px solid var(--line);width:48px;height:48px;margin:0;padding:0;box-sizing:border-box;display:flex;align-items:center;justify-content:center;line-height:1}.mesh-send-menu>summary::-webkit-details-marker{display:none}.mesh-send-menu-panel{position:absolute;right:0;bottom:calc(100% + 8px);z-index:30;width:min(320px,calc(100vw - 32px));max-width:calc(100vw - 32px);max-height:52dvh;overflow:auto;background:var(--bg);border:1px solid var(--line);padding:14px;box-shadow:0 8px 30px rgba(0,0,0,.15)}.mesh-send-menu-panel form{display:grid;gap:10px}.mesh-send-menu-panel label{margin:0}.mesh-send-menu-panel input,.mesh-send-menu-panel select{box-sizing:border-box;max-width:100%}.mesh-send-apply{justify-self:start;width:auto!important;padding-left:14px!important;padding-right:14px!important}.mesh-send-menu-panel hr{border:0;border-top:1px solid var(--line);margin:12px 0}.mesh-send-fields{display:grid;grid-template-columns:minmax(0,1fr) minmax(110px,.7fr);gap:8px;align-items:end}.mesh-danger-form{margin-top:12px}.mesh-inherit{display:flex!important;gap:8px;align-items:center}.mesh-inherit input{width:auto!important;margin:0!important}.mesh-unread-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:currentColor;margin-left:7px;vertical-align:middle}.mesh-unread-dot[hidden],.mesh-app-tab.active .mesh-unread-dot{display:none!important}.mesh-own-mention{font-weight:800}@media(max-width:700px){.mesh-options-grid{grid-template-columns:1fr}}@media(max-width:520px){.mesh-send-menu-panel{position:fixed;left:12px;right:12px;bottom:12px;width:auto}.mesh-send-fields{grid-template-columns:1fr}.mesh-composer-controls{grid-template-columns:minmax(0,1fr) 44px max-content 44px;gap:6px;height:44px}.mesh-message-field,.mesh-compose input[name="message"],.mesh-emoji,.mesh-emoji-toggle,.mesh-compose button[type="submit"],.mesh-send-menu,.mesh-send-menu>summary{height:44px!important;min-height:44px!important}.mesh-emoji-toggle,.mesh-send-menu,.mesh-send-menu>summary{width:44px!important}.mesh-compose button[type="submit"]{padding:0 12px!important}}"""
    mesh_app_js = r"""(()=>{
const tabs=[...document.querySelectorAll('[data-mesh-tab]')];if(!tabs.length)return;
const globalOptions=document.querySelector('[data-mesh-global-panel]'),globalOpen=document.querySelector('[data-mesh-global-options]'),globalClose=document.querySelector('[data-mesh-global-close]');if(globalOpen&&globalOptions)globalOpen.addEventListener('click',()=>{globalOptions.hidden=!globalOptions.hidden});if(globalClose&&globalOptions)globalClose.addEventListener('click',()=>{globalOptions.hidden=true});
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ownMeshName=document.querySelector('[data-mesh-chat]')?.dataset.meshOwnName||'';const reEscape=value=>String(value).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');const messageHtml=value=>{const text=String(value??'');if(!ownMeshName)return esc(text);const pattern=new RegExp('@\\['+reEscape(ownMeshName)+'\\]|@'+reEscape(ownMeshName)+'(?![A-Za-z0-9_.-])','g');let out='',last=0;for(const match of text.matchAll(pattern)){out+=esc(text.slice(last,match.index))+'<strong class="mesh-own-mention">'+esc(match[0])+'</strong>';last=match.index+match[0].length}return out+esc(text.slice(last))};
const radioMeta=m=>{if(m.outgoing)return'';const a=[];if(m.hops!==null&&m.hops!==undefined){const h=Number(m.hops);if(h===255)a.push(uiText('Direkt','Direct'));else{a.push(h+' '+(h===1?'Hop':'Hops'));const z=Number(m.path_hash_size);if([1,2,3,4].includes(z))a.push(z+' Byte')}}if(m.snr!==null&&m.snr!==undefined&&!Number.isNaN(Number(m.snr))){const n=Number(m.snr);a.push('SNR '+(n>=0?'+':'')+n.toFixed(1).replace('.',',')+' dB')}return a.length?'<span class="mesh-radio-meta">'+esc(a.join(' · '))+'</span>':''};
const bubble=m=>{const sender=m.outgoing?uiText('Ich','Me'):(m.sender||'MeshCore');let txt=String(m.text||'');const replyable=!m.outgoing&&m.kind==='channel';if(replyable&&txt.startsWith(sender+':'))txt=txt.slice((sender+':').length).trimStart();return '<article data-id="'+esc(m.id)+'" data-time="'+esc(m.time)+'"'+(replyable?' data-reply-sender="'+esc(sender)+'"':'')+' class="mesh-msg'+(m.outgoing?' outgoing':'')+'"><header><b>'+esc(sender)+'</b><span class="mesh-msg-meta">'+(m.outgoing?'<span class="mesh-delivery" title="'+esc(m.delivery_error||'')+'">'+esc(m.delivery_status_label||uiText('Ausstehend','Pending'))+'</span>':radioMeta(m))+'<time>'+esc(m.display_time||'')+'</time></span></header><p>'+messageHtml(txt)+'</p>'+'</article>'};
const historyOf=p=>p&&p.querySelector('[data-mesh-history]');
const visiblePanel=()=>[...document.querySelectorAll('.mesh-thread[data-mesh-kind],.mesh-dm-thread[data-mesh-kind]')].find(p=>!p.hidden&&p.offsetParent!==null)||null;
const newest=p=>{const h=historyOf(p);if(h)requestAnimationFrame(()=>h.scrollTop=h.scrollHeight)};
const loadOlder=panel=>{if(!panel||panel.dataset.loading==='1'||panel.dataset.done==='1')return;const first=panel.querySelector('.mesh-msg');if(!first){panel.dataset.done='1';return}const history=historyOf(panel);if(!history)return;panel.dataset.loading='1';const oldHeight=history.scrollHeight,oldTop=history.scrollTop;const q=new URLSearchParams({kind:panel.dataset.meshKind,target:panel.dataset.meshTarget,before:first.dataset.time||'',limit:'50'});fetch('/api/meshcore/messages?'+q).then(r=>r.json()).then(x=>{if(!x.messages||!x.messages.length){panel.dataset.done='1';return}const sentinel=panel.querySelector('.mesh-history-sentinel');sentinel.insertAdjacentHTML('afterend',x.messages.map(bubble).join(''));history.scrollTop=oldTop+(history.scrollHeight-oldHeight);if(x.messages.length<50)panel.dataset.done='1'}).finally(()=>panel.dataset.loading='0')};
const wireHistory=panel=>{if(!panel||panel.dataset.scrollReady==='1')return;const h=historyOf(panel);if(!h)return;panel.dataset.scrollReady='1';h.addEventListener('scroll',()=>{if(h.scrollTop<120)loadOlder(panel)},{passive:true})};
document.querySelectorAll('.mesh-thread[data-mesh-kind],.mesh-dm-thread[data-mesh-kind]').forEach(wireHistory);
const unreadKey='curnt.meshcore.channelSeen.v1';const readSeen=()=>{try{return JSON.parse(localStorage.getItem(unreadKey)||'{}')||{}}catch(_){return{}}};const writeSeen=v=>{try{localStorage.setItem(unreadKey,JSON.stringify(v))}catch(_){}};let channelHeads={};const markChannelSeen=id=>{if(!id.startsWith('channel:'))return;const cid=id.slice(8),head=channelHeads[cid];if(!head)return;const seen=readSeen();seen[cid]=String(head.id||'');writeSeen(seen);const dot=document.querySelector('[data-mesh-channel-tab="'+CSS.escape(cid)+'"] .mesh-unread-dot');if(dot)dot.hidden=true};const show=id=>{closeAdds();tabs.forEach(b=>b.classList.toggle('active',b.dataset.meshTab===id));document.querySelectorAll('[data-mesh-thread]').forEach(p=>p.hidden=p.dataset.meshThread!==id);if(id==='direct'){const first=document.querySelector('[data-mesh-dm]');if(first&&!document.querySelector('[data-mesh-dm].active'))first.click()}const p=document.querySelector('[data-mesh-thread="'+CSS.escape(id)+'"]');if(p&&p.dataset.meshKind){wireHistory(p);newest(p)}markChannelSeen(id)};
tabs.forEach(b=>b.addEventListener('click',()=>show(b.dataset.meshTab)));
document.querySelectorAll('[data-mesh-dm]').forEach(b=>b.addEventListener('click',()=>{closeAdds();document.querySelectorAll('[data-mesh-dm]').forEach(x=>x.classList.toggle('active',x===b));document.querySelectorAll('[data-mesh-dm-thread]').forEach(p=>p.hidden=p.dataset.meshDmThread!==b.dataset.meshDm);const p=document.querySelector('[data-mesh-dm-thread="'+CSS.escape(b.dataset.meshDm)+'"]');if(p){wireHistory(p);newest(p)}}));
const channelAdd=document.querySelector('[data-mesh-channel-add]'),dmAdd=document.querySelector('[data-mesh-dm-add]');const closeAdds=()=>{if(channelAdd)channelAdd.hidden=true;if(dmAdd)dmAdd.hidden=true};document.querySelector('[data-mesh-open-channel]')?.addEventListener('click',()=>{closeAdds();channelAdd.hidden=false;channelAdd.querySelector('input[name=channel_name]')?.focus()});document.querySelector('[data-mesh-open-dm]')?.addEventListener('click',()=>{closeAdds();dmAdd.hidden=false});document.querySelectorAll('[data-mesh-add-close]').forEach(b=>b.addEventListener('click',closeAdds));document.querySelectorAll('[data-mesh-start-dm]').forEach(b=>b.addEventListener('click',()=>{closeAdds();show('direct');const target=document.querySelector('[data-mesh-dm="'+CSS.escape(b.dataset.meshStartDm)+'"]');if(target)target.click()}));
document.querySelectorAll('[data-mesh-inherit]').forEach(box=>{const sync=()=>{const form=box.closest('form'),fields=form?.querySelector('[data-mesh-send-fields]'),summary=form?.querySelector('[data-mesh-inherited-summary]');if(fields)fields.hidden=box.checked;if(summary)summary.hidden=!box.checked;form?.querySelectorAll('.mesh-send-fields input,.mesh-send-fields select').forEach(el=>el.disabled=box.checked);};box.addEventListener('change',sync);sync();});
const channelType=document.querySelector('[data-mesh-channel-type]'),channelSecret=document.querySelector('[data-mesh-channel-secret]');if(channelType&&channelSecret){const syncChannelType=()=>{const priv=channelType.value==='private';channelSecret.hidden=!priv;const input=channelSecret.querySelector('input[name="channel_secret"]');if(input)input.required=priv;};channelType.addEventListener('change',syncChannelType);syncChannelType();}
const fmtPull=raw=>{if(!raw)return uiText('Noch nicht erfolgreich abgerufen','Not retrieved successfully yet');const d=new Date(raw);if(Number.isNaN(d.getTime()))return uiText('Noch nicht erfolgreich abgerufen','Not retrieved successfully yet');return new Intl.DateTimeFormat(uiText('de-DE','en-GB'),{day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(d).replace(',', ' ·')};
let liveActive=true,liveTimer=0,liveBusy=false,liveAbort=null;
const liveFetch=(url)=>{if(!liveActive||document.hidden)return Promise.resolve(null);if(!liveAbort)liveAbort=new AbortController();return fetch(url,{cache:'no-store',signal:liveAbort.signal}).then(r=>r.json()).catch(e=>{if(e?.name!=='AbortError')throw e;return null})};
const refreshChannelHeads=()=>{if(!liveActive||document.hidden)return Promise.resolve();return liveFetch('/api/meshcore/channel-heads').then(x=>{if(!x||!liveActive)return;channelHeads=x.channels||{};const seen=readSeen();document.querySelectorAll('[data-mesh-channel-tab]').forEach(tab=>{const cid=tab.dataset.meshChannelTab,head=channelHeads[cid],dot=tab.querySelector('.mesh-unread-dot'),active=tab.classList.contains('active');if(!dot)return;if(active&&head){seen[cid]=String(head.id||'');dot.hidden=true}else dot.hidden=!head||String(seen[cid]||'')===String(head.id||'')});writeSeen(seen)}).catch(()=>{})};
const refreshCurrent=()=>{if(!liveActive||document.hidden)return Promise.resolve();const p=visiblePanel();if(!p)return Promise.resolve();const h=historyOf(p);if(!h)return Promise.resolve();const last=[...p.querySelectorAll('.mesh-msg')].pop();const after=last?.dataset.time||'';const wasBottom=(h.scrollHeight-h.scrollTop-h.clientHeight)<80;const q=new URLSearchParams({kind:p.dataset.meshKind,target:p.dataset.meshTarget,after,after_id:last?.dataset.id||''});return liveFetch('/api/meshcore/updates?'+q).then(x=>{if(!x||!liveActive)return;(x.messages||[]).forEach(m=>{if(!p.querySelector('.mesh-msg[data-id="'+CSS.escape(String(m.id))+'"]'))h.insertAdjacentHTML('beforeend',bubble(m))});Object.entries(x.statuses||{}).forEach(([id,status])=>{const el=p.querySelector('.mesh-msg[data-id="'+CSS.escape(id)+'"] .mesh-delivery');if(el){el.textContent=status.label||uiText('Ausstehend','Pending');el.title=status.error||''}});const lp=document.querySelector('.mesh-last-pull');if(lp)lp.textContent=uiText('Zuletzt abgerufen: ','Last retrieved: ')+fmtPull(x.last_success||'');if(wasBottom&&(x.messages||[]).length)newest(p)}).catch(()=>{})};
const clearReply=panel=>{if(!panel)return;panel.querySelectorAll('.mesh-msg.reply-selected').forEach(x=>x.classList.remove('reply-selected'));const state=panel.querySelector('[data-mesh-reply-state]');if(state){state.hidden=true;delete state.dataset.sender}};document.addEventListener('click',e=>{const apply=e.target.closest('[data-mesh-reply-apply]');if(apply){const panel=apply.closest('[data-mesh-kind="channel"]'),state=panel?.querySelector('[data-mesh-reply-state]'),input=panel?.querySelector('input[name="message"]'),sender=state?.dataset.sender;if(input&&sender){input.value='@['+sender+'] ';input.focus();input.setSelectionRange(input.value.length,input.value.length)}clearReply(panel);return}const cancel=e.target.closest('[data-mesh-reply-cancel]');if(cancel){clearReply(cancel.closest('[data-mesh-kind="channel"]'));return}const msg=e.target.closest('.mesh-msg[data-reply-sender]');if(msg){const panel=msg.closest('[data-mesh-kind="channel"]'),state=panel?.querySelector('[data-mesh-reply-state]'),name=state?.querySelector('[data-mesh-reply-name]');panel?.querySelectorAll('.mesh-msg.reply-selected').forEach(x=>x.classList.remove('reply-selected'));msg.classList.add('reply-selected');if(state&&name){state.dataset.sender=msg.dataset.replySender||'';name.textContent=msg.dataset.replySender||'';state.hidden=false}}});
const meshEncoder=new TextEncoder();const meshBytes=value=>meshEncoder.encode(String(value??'')).length;const fitMeshBytes=(value,limit)=>{let out='';for(const ch of String(value??'')){if(meshBytes(out+ch)>limit)break;out+=ch}return out};const updateMeshByteCount=input=>{const limit=Number(input.dataset.meshByteLimit||0);if(!limit)return;const fitted=fitMeshBytes(input.value,limit);if(fitted!==input.value)input.value=fitted;const used=meshBytes(input.value);const count=input.parentElement?.querySelector('[data-mesh-byte-count]');if(count){count.textContent=used+' / '+limit;count.classList.toggle('near-limit',used>=Math.max(0,limit-20))}};document.querySelectorAll('.mesh-compose input[name="message"]').forEach(input=>{updateMeshByteCount(input);input.addEventListener('input',()=>updateMeshByteCount(input))});
document.querySelectorAll('.mesh-emoji-toggle').forEach(btn=>btn.addEventListener('click',()=>{const panel=btn.parentElement.querySelector('.mesh-emoji-panel');document.querySelectorAll('.mesh-emoji-panel').forEach(p=>{if(p!==panel)p.hidden=true});panel.hidden=!panel.hidden}));
document.querySelectorAll('.mesh-emoji-panel button').forEach(btn=>btn.addEventListener('click',()=>{const form=btn.closest('.mesh-compose');const input=form&&form.querySelector('input[name="message"]');if(!input)return;const emoji=btn.textContent||'';const start=input.selectionStart??input.value.length,end=input.selectionEnd??start;input.value=input.value.slice(0,start)+emoji+input.value.slice(end);const pos=start+emoji.length;updateMeshByteCount(input);input.focus();const safePos=Math.min(pos,input.value.length);input.setSelectionRange(safePos,safePos);btn.closest('.mesh-emoji-panel').hidden=true}));
document.querySelectorAll('.mesh-compose').forEach(form=>form.addEventListener('submit',ev=>{ev.preventDefault();const button=form.querySelector('button[type="submit"]');const input=form.querySelector('input[name="message"]');const payload=new URLSearchParams(new FormData(form));const submitted=input?input.value:'';if(input){input.value='';updateMeshByteCount(input)}if(button)button.disabled=true;fetch(form.action,{method:'POST',body:payload,headers:{'X-CURNT-MeshCore':'1'}}).then(async r=>{if(!r.ok)throw new Error((await r.text())||uiText('Senden fehlgeschlagen','Sending failed'));return r.json()}).then(()=>refreshCurrent()).catch(err=>{if(input&&!input.value){input.value=submitted;updateMeshByteCount(input);input.focus()}alert(err.message||uiText('Senden fehlgeschlagen','Sending failed'))}).finally(()=>{if(button)button.disabled=false})}));
const requestedThread=new URLSearchParams(location.search).get('mesh_thread')||'direct';show(document.querySelector('[data-mesh-tab="'+CSS.escape(requestedThread)+'"]')?requestedThread:'direct');
const stopLive=()=>{if(!liveActive)return;liveActive=false;if(liveTimer){clearTimeout(liveTimer);liveTimer=0;}if(liveAbort){liveAbort.abort();liveAbort=null;}};
const runLive=()=>{if(!liveActive||liveBusy||document.hidden)return;liveBusy=true;liveAbort=new AbortController();Promise.allSettled([refreshChannelHeads(),refreshCurrent()]).finally(()=>{liveAbort=null;liveBusy=false;if(liveActive)liveTimer=setTimeout(runLive,3000)});};
runLive();window.addEventListener('pagehide',stopLive,{once:true});window.addEventListener('curnt:navigation-start',stopLive,{once:true});document.addEventListener('visibilitychange',()=>{if(!document.hidden&&liveActive&&!liveBusy){if(liveTimer){clearTimeout(liveTimer);liveTimer=0;}runLive()}});
})();"""
    preview_initial_uri = curnt_preview_uri if display_design == "curnt" else overview_preview_uri
    preview_empty = 'Select “Refresh preview” to render the display.' if module_form_language == "en" else 'Vorschau mit „Vorschau aktualisieren“ laden.'
    preview_initial_html = (f'<img src="{html.escape(preview_initial_uri, quote=True)}" alt="{"Display preview" if module_form_language == "en" else "Display-Vorschau"}">' if preview_initial_uri else f'<span>{html.escape(preview_empty)}</span>')
    developer_nav = (f'<a class="{"active" if active_page == "developer" else ""}" href="{nav_url("developer")}"><span>Entwickler</span></a>' if show_developer else "")
    primary_nav_html = f'''<nav class="primary-nav" aria-label="Gerätebereiche">{f'<a class="{"active" if active_page == "start" else ""}" href="{nav_url("start")}"><span>Overview</span></a>' if selected_device.local else ""}{display_nav_html}<a class="{'active' if active_page == 'apps' or modules_workspace else ''}" href="{nav_url('modules')}"><span>Inhalt</span></a><a class="{'active' if active_page in {'device','hardware','multi','buttons'} else ''}" href="{nav_url('device')}"><span>Geräte</span></a><a class="{'active' if active_page in {'system','diagnostics'} else ''}" href="{nav_url('system' if selected_device.local else 'diagnostics')}"><span>System</span></a>{developer_nav}</nav>'''
    if badgeware_key:
        links = [("applications", "Content" if module_form_language == "en" else "Inhalt"), ("device", "Device" if module_form_language == "en" else "Gerät")]
        primary_nav_html = '<nav class="primary-nav" aria-label="Gerätebereiche">' + ''.join(f'<a class="{"active" if active_page == page or (page == "applications" and active_page in {"applications_print", "applications_room", "applications_timer"}) else ""}" aria-current="{"page" if active_page == page or (page == "applications" and active_page in {"applications_print", "applications_room", "applications_timer"}) else "false"}" href="{html.escape(nav_url(page), quote=True)}"><span>{label}</span></a>' for page, label in links) + '</nav>' 
    if core and not badgeware_key:
        links = [("start","Overview" if module_form_language == "en" else "Übersicht"),("multi","Geräte"),("system","System")]
        primary_nav_html = '<nav class="primary-nav" aria-label="Gerätebereiche">' + ''.join(f'<a class="{"active" if active_page == page else ""}" href="{nav_url(page)}"><span>{label}</span></a>' for page,label in links) + '</nav>'
        frame_tabs_html = ('<nav class="frame-tabs" aria-label="Gerätekonfiguration"><a class="active" href="'+nav_url('multi')+'">CURNT-Verbund</a></nav>' if active_page == 'multi' else '')
    device_preferences_html = ""
    if not badgeware_key and active_page in {'device', 'hardware'}:
        from curnt.device_start_web import available_from_html, preference_path, settings_html
        device_preferences_html = settings_html(preference_path(CONFIG_PATH), current_device_id,
                                                available_from_html(primary_nav_html), csrf_token)
    document = f'''<!doctype html><html lang="de" class="curnt-flow-ui"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT</title><link rel="icon" href="/favicon.png" type="image/png"><style>
{SORA_CSS}:root{{--bg:#f7f7f3;--paper:#fff;--ink:#0c0c0b;--muted:#66665f;--line:#cfcfc6;--content-column:900px}}[hidden]{{display:none!important}}*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:Sora,system-ui,sans-serif;overflow:hidden}}.brand{{font-size:28px;font-weight:800;letter-spacing:.035em;margin:0;white-space:nowrap;color:var(--ink);text-decoration:none;flex:0 0 auto}}.device-context{{display:flex;align-items:baseline;justify-content:center;gap:9px;margin:0 auto 14px;text-align:center;font-size:.8rem}}.device-context small{{color:var(--muted)}}.top-actions{{flex:0 0 auto}}.top-actions form{{margin:0}}.top-actions button{{margin:0;padding:7px 12px;border:1px solid var(--ink);background:var(--ink);color:var(--paper);font:inherit;font-size:.82rem;font-weight:700;line-height:1.15;white-space:nowrap}}.primary-nav a:link,.primary-nav a:visited{{color:var(--ink);text-decoration:none}}.primary-nav a.active{{font-weight:700;border-bottom-color:transparent;background:var(--ink);color:var(--paper)!important}}.primary-nav a:hover:not(.active){{border-bottom-color:transparent;background:transparent}}.primary-nav a.active:hover{{background:var(--ink);color:var(--paper)!important}}.primary-nav a:focus-visible{{outline:2px solid var(--ink);outline-offset:2px}}.nav-icon{{width:17px;height:17px;flex:0 0 17px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}}h1{{font-size:2.3rem;line-height:1.08;margin:0 0 14px;text-align:center}}h2{{font-size:1.38rem;margin:0 0 18px;text-align:center}}h3{{font-size:1.08rem}}p{{line-height:1.45}}.intro,.hint,small{{color:var(--muted)}}section{{background:transparent;border:0;border-top:1px solid var(--ink);border-radius:0;padding:20px 0 8px;margin:18px 0;scroll-margin-top:16px}}section:first-of-type{{border-top:0}}.page-section.page-first{{border-top:0;padding-top:0;margin-top:0}}.controls-intro>p.hint{{text-align:center;margin-bottom:7px}}.controls-intro>.context-help-row{{text-align:center;margin:0 0 22px}}.display-design-section{{border-top:0;padding-top:6px;margin-top:6px;text-align:center}}#custom-module>details{{border-top:0;margin-top:0;padding-top:0}}.message{{border:1px solid var(--ink);padding:10px 12px;margin:0 0 18px;background:var(--paper)}}.module-list{{display:grid;gap:0}}.module-group-heading{{display:flex;align-items:center;gap:16px;margin:28px 0 6px;font-size:1rem;font-weight:800;text-align:center}}.module-group-heading::before,.module-group-heading::after{{content:"";height:1px;background:var(--line);flex:1}}.module-group-heading span{{white-space:nowrap}}.module-row{{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:18px;border-bottom:1px solid var(--line);min-height:76px}}.module-list>.module-row:last-child{{border-bottom:0}}.module-open{{width:100%;min-width:0;display:block;text-align:left;background:transparent;color:var(--ink);border:0;padding:13px 0;font-weight:500}}.module-open .module-copy{{display:block;min-width:0}}.module-open b{{font-size:1rem}}.module-open small{{display:block;color:var(--muted);font-weight:400;margin-top:3px}}.module-switch{{position:relative;display:flex;align-items:center;gap:9px;margin:0;padding:8px 0;cursor:pointer;white-space:nowrap}}.module-switch input{{position:absolute;inset:0;opacity:0;width:100%;height:100%;margin:0;padding:0;cursor:pointer}}.module-switch-label{{min-width:28px;text-align:right;font-size:.76rem;font-weight:700;color:var(--muted)}}.module-switch-track{{position:relative;width:42px;height:24px;border:1px solid #a8a8a0;background:#e1e1dc;border-radius:999px;transition:background .16s,border-color .16s}}.module-switch-knob{{position:absolute;top:3px;left:3px;width:16px;height:16px;background:var(--paper);border:1px solid #9a9a93;border-radius:50%;transition:transform .16s,border-color .16s}}.module-switch input:checked~.module-switch-label{{color:var(--ink)}}.module-switch input:checked~.module-switch-track{{background:var(--ink);border-color:var(--ink)}}.module-switch input:checked~.module-switch-track .module-switch-knob{{transform:translateX(18px);border-color:var(--paper)}}.module-switch input:focus-visible~.module-switch-track{{outline:2px solid var(--ink);outline-offset:3px}}.module-row-actions{{display:flex;align-items:center;gap:10px}}.module-preview-link{{border:0;padding:6px 0;background:transparent;color:var(--muted);font-size:.78rem;text-decoration:underline}}.module-configure-button{{background:transparent;color:var(--ink);border:0;padding:12px 0;font-size:.82rem;font-weight:700;white-space:nowrap;text-decoration:none}}.module-configure-button:hover,.module-configure-button:focus-visible{{text-decoration:underline;text-underline-offset:3px}}.hardware-note{{padding:0 0 16px;margin:0 0 8px}}.hardware-note b{{display:block;margin-bottom:5px}}.hardware-note .hint{{margin:0}}.hardware-group{{padding:18px 0 20px;border-top:1px solid var(--line)}}.hardware-group:first-of-type{{border-top:0;padding-top:0}}.hardware-group>h2{{text-align:left;font-size:1.18rem;margin:0 0 6px}}.hardware-group>.hint{{margin:0 0 12px}}.companion-row{{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 0;border-bottom:1px solid var(--line)}}.companion-row span{{min-width:0}}.companion-row small{{display:block;margin-top:3px}}.companion-results{{margin-top:10px}}.node-owned-label{{display:inline-flex;align-items:center;gap:6px}}.node-owned-icon{{display:inline-flex;width:17px;height:17px;color:var(--muted);vertical-align:middle;cursor:help}}.node-owned-icon svg{{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}}.node-owned-legend{{display:inline-flex;align-items:center;gap:7px;color:var(--muted);font-size:.78rem;margin:4px 0 16px;padding:5px 8px;border:1px solid var(--line);background:var(--paper)}}.node-owned-readonly input:disabled,.node-owned-readonly select:disabled{{opacity:1;color:var(--ink);background:#eeeeea;cursor:not-allowed}}.touch-config{{padding:18px 20px 20px;border:1px solid var(--line);margin:16px 0 26px;background:var(--paper)}}.touch-config:first-of-type{{margin-top:14px}}.touch-config>h3{{font-size:1.18rem;margin:0 0 20px;padding-bottom:11px;border-bottom:1px solid var(--ink)}}.touch-section{{padding:0;margin:0 0 22px;border:0}}.touch-section:last-of-type{{margin-bottom:8px}}.touch-section h4{{font-size:.76rem;color:var(--muted);margin:0 0 10px;text-transform:uppercase;letter-spacing:.09em;font-weight:750}}.touch-section .module-card{{border-bottom:0;padding:8px 0}}.touch-technical{{margin-top:8px;border-top:0;padding:0;background:#f1f1ec}}.touch-technical summary{{padding:11px 12px;font-size:.86rem}}.touch-technical[open] summary{{border-bottom:1px solid var(--line)}}.touch-technical>p,.touch-technical>.grid{{margin-left:12px;margin-right:12px}}.touch-technical>.grid{{padding-bottom:12px}}.design-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.module-card{{display:flex;align-items:flex-start;gap:10px;padding:12px 0;border:0;border-bottom:1px solid var(--line);border-radius:0;background:transparent;cursor:pointer}}.design-card{{display:flex;gap:12px;padding:16px;border:1px solid var(--ink);background:var(--paper);cursor:pointer}}.design-card:has(input:checked){{background:var(--ink);color:white}}.design-card:has(input:checked) small{{color:#d8d8d2}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px}}.grid>.grid-full-option{{grid-column:1/-1;justify-self:center;width:max-content;text-align:center}}.grid>*{{min-width:0}}.entity-picker{{position:relative}}.entity-search-results{{position:absolute;z-index:30;left:0;right:0;top:100%;max-height:330px;overflow:auto;background:var(--paper);border:1px solid var(--ink);box-shadow:0 10px 24px rgba(0,0,0,.14)}}.entity-search-item{{display:grid;grid-template-columns:minmax(0,1fr) auto auto;width:100%;text-align:left;background:var(--paper);color:var(--ink);border:0;border-bottom:1px solid var(--line);padding:10px 11px;font-weight:500}}.entity-search-item:hover,.entity-search-item:focus{{background:#efefe9}}.entity-search-item b,.entity-search-item small{{grid-column:1}}.entity-search-item small{{margin:3px 0 0;font-size:.72rem}}.entity-search-item em{{grid-column:2;grid-row:1/3;align-self:center;font-style:normal;color:var(--muted);font-size:.78rem}}.entity-search-empty{{padding:12px;color:var(--muted);font-size:.8rem}}.entity-validation{{display:block;min-height:1em;margin-top:4px;font-size:.7rem;color:var(--muted)}}.entity-validation.entity-invalid{{color:var(--ink);font-weight:700;text-decoration:underline}}.entity-suggestions{{margin:5px 0 3px;border:0}}.entity-suggestions>summary,.entity-suggestions-more>summary{{cursor:pointer;color:var(--muted);font-size:.72rem;font-weight:600;padding:3px 0}}.entity-suggestions-list{{display:grid;gap:5px;margin-top:5px}}.entity-suggestions-more{{border:0;margin:0}}.entity-suggestions-more .entity-suggestion{{margin-top:5px}}.entity-suggestion{{background:transparent;color:var(--ink);border:1px solid var(--line);padding:6px 8px;text-align:left;font-weight:500;width:100%;max-width:100%;min-width:0;overflow:hidden}}.entity-suggestion b{{display:block;font-size:.76rem;overflow-wrap:anywhere;word-break:break-word}}.entity-suggestion small{{display:block;max-width:100%;font-size:.66rem;margin:2px 0 0;overflow-wrap:anywhere;word-break:break-word;white-space:normal}}.display-config-details{{margin-top:18px;border:0!important;border-top:0!important;padding:0}}.display-config-details>summary{{cursor:pointer;font-weight:800;padding:15px 0}}.display-config-summary{{display:block;color:var(--muted);font-size:.76rem;font-weight:400;margin-top:4px}}.display-config-body{{padding:2px 0 12px}}.display-config-block{{padding:16px 0;border-top:1px solid var(--line)}}.display-config-block:first-child{{border-top:0}}.display-config-block>h3{{margin:0 0 8px}}.module-behavior{{margin-top:22px;padding-top:16px;border-top:1px solid var(--ink)}}.module-behavior h3{{margin:0 0 9px}}.module-behavior ul{{margin:0;padding-left:20px}}.module-behavior li{{margin:5px 0;line-height:1.4}}label{{display:block;font-weight:600;margin:8px 0}}label small,.module-card small{{display:block;font-weight:400;margin-top:4px;line-height:1.35}}input,select,textarea{{width:100%;margin-top:6px;padding:10px 11px;background:var(--paper);color:var(--ink);border:1px solid #9e9e96;border-radius:0;font:inherit}}input:focus,select:focus,textarea:focus{{outline:2px solid var(--ink);outline-offset:1px}}input[type=checkbox],input[type=radio]{{width:auto;accent-color:#000}}button,.button{{border:1px solid var(--ink);border-radius:0;background:var(--ink);color:white;padding:10px 15px;font:inherit;font-weight:700;cursor:pointer}}button.secondary{{background:transparent;color:var(--ink)}}button.secondary[aria-pressed="true"]{{background:var(--ink);color:white}}details{{border-top:1px solid var(--line);margin-top:14px;padding-top:10px}}summary{{font-weight:650;cursor:pointer}}.notice,.preview{{padding:12px 0;margin:12px 0;border:0;border-top:1px solid var(--line);border-radius:0;background:transparent}}.direction-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 18px}}.direction-card{{border:0;border-bottom:1px solid var(--line);padding:8px 0}}table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:9px 6px;border-bottom:1px solid var(--line)}}.refresh-row>span>small{{display:block;margin-top:6px}}.priority-row{{display:grid;grid-template-columns:minmax(0,1fr) 320px;align-items:center;gap:14px;padding:9px 0;border-bottom:1px solid var(--line)}}.priority-row select{{margin:6px 0}}.priority-fixed{{border-bottom:1px solid var(--ink);cursor:default}}.priority-lock{{text-align:center;color:var(--muted)}}.priority-fixed-label{{font-size:.82rem;color:var(--muted);font-weight:650;padding-right:9px}}.priority-sortable{{margin-top:4px}}.overview-slot-list{{display:grid;gap:10px;margin-top:10px}}.overview-slot{{border:1px solid var(--line);background:var(--paper);padding:10px 12px}}.overview-slot-head{{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:2px 0 8px;border-bottom:1px solid var(--line)}}.overview-slot-module{{display:grid;grid-template-columns:28px minmax(0,1fr) auto;align-items:center;gap:8px;padding:9px 0 9px 12px;border-bottom:1px solid #e4e4dd}}.overview-slot-module:last-child{{border-bottom:0}}.overview-indent{{color:var(--muted);font-size:1rem}}.priority-item{{display:grid;grid-template-columns:40px 34px minmax(0,1fr) auto auto;align-items:center;gap:8px;padding:10px 0;border-bottom:1px solid var(--line);background:var(--bg)}}.priority-item>.drag-handle,.priority-item>.priority-lock{{grid-column:1}}.priority-item>.priority-rank{{grid-column:2}}.priority-item>.priority-name{{grid-column:3}}.priority-item>.priority-default-label,.priority-item>.priority-fixed-label{{grid-column:4;color:var(--muted);font-size:.78rem;font-weight:700;white-space:nowrap}}.priority-item>.priority-move{{grid-column:5}}.priority-item.dragging{{opacity:.45}}.priority-item.drag-over{{border-top:2px solid var(--ink)}}.drag-handle{{background:transparent;color:var(--ink);border:0;padding:4px 8px;font-size:1.2rem;cursor:grab;touch-action:none}}.drag-handle:active{{cursor:grabbing}}.priority-rank{{font-variant-numeric:tabular-nums;color:var(--muted);font-size:.9rem}}.priority-move{{display:flex;gap:5px}}.priority-move button{{padding:5px 9px;min-width:34px}}.unit-field{{margin:0}}.unit-field>span:first-child{{font-size:.82rem;color:var(--muted)}}.unit-control{{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:8px}}.unit-control input{{margin:5px 0}}.unit-control em{{font-style:normal;color:var(--muted);min-width:58px}}.module-view-targets{{margin-top:22px;padding-top:14px;border:0;border-top:1px solid var(--line)}}.module-view-targets legend{{font-weight:750;font-size:1.28rem;text-align:center;width:100%;padding:0;margin-bottom:10px}}.view-checkboxes{{display:flex;gap:20px;flex-wrap:wrap;margin-top:10px}}.view-checkbox{{display:flex;align-items:center;gap:5px;margin:0}}.page-section{{display:none}}.page-section.page-active{{display:block}}.statusbar{{display:flex;gap:18px;flex-wrap:wrap;padding:9px 0 12px;border-bottom:1px solid var(--line);font-size:.88rem}}.system-list{{max-width:560px}}.system-row{{display:grid;grid-template-columns:150px 1fr;gap:20px;padding:7px 0;border-bottom:1px solid var(--line)}}.system-row:last-child{{border-bottom:0}}.federation-value{{display:flex;align-items:center;gap:12px;flex-wrap:wrap}}.federation-retry{{font-size:.78rem;white-space:nowrap}}.federation-broken{{text-decoration:underline;text-underline-offset:3px;cursor:pointer}}.patchnotes{{padding-left:20px;line-height:1.55;max-width:760px}}.entity-picker-addon{{margin-top:-1px;border:1px solid var(--line);background:var(--paper)}}.entity-picker-addon>summary{{padding:10px 12px;cursor:pointer;color:var(--muted);font-size:.82rem;font-weight:650}}.entity-picker-addon[open]>summary{{border-bottom:1px solid var(--line)}}.entity-picker-addon .entity-suggestions-list{{padding:8px 10px 10px}}.module-config>details:not(.entity-suggestions):not(.entity-suggestions-more){{border-top:1px solid var(--line);border-bottom:1px solid var(--line);margin:18px 0 0;padding:0}}.module-config>details:not(.entity-suggestions):not(.entity-suggestions-more)>summary{{padding:12px 0;font-weight:750;cursor:pointer}}.preview-content{{max-width:760px;margin:0 auto;text-align:center}}.preview-intro{{margin:-6px auto 18px;max-width:700px}}.preview-toolbar{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px;max-width:620px;margin:0 auto;text-align:left}}.preview-stage{{display:flex;justify-content:center;width:100%;margin:20px auto}}.preview-device-frame{{position:relative;width:min(366px,100%);padding:30px 26px;background:transparent}}.preview-device-sketch{{position:absolute;inset:0;width:100%;height:100%;z-index:0;overflow:visible;pointer-events:none}}.preview-device-sketch path{{fill:none;stroke:#85857d;stroke-width:1.15;stroke-linecap:round;stroke-linejoin:round;vector-effect:non-scaling-stroke}}.preview-device-sketch .pencil-light{{stroke:#aaa9a1;stroke-width:.8;opacity:.58}}.preview-device-sketch .pencil-faint{{stroke:#c3c2ba;stroke-width:.7;opacity:.45}}.screen-preview{{position:relative;z-index:1;width:100%;aspect-ratio:3/5;border:1px solid #77776f;background:white;overflow:hidden}}.screen-preview img{{display:block;width:100%;height:100%;object-fit:contain;image-rendering:auto}}.preview-actions{{display:flex;justify-content:center;gap:8px;flex-wrap:wrap}}.preview-status{{text-align:center;margin-left:auto;margin-right:auto}}.link-button{{background:transparent;color:var(--ink);border:0;padding:0;text-decoration:underline}}.health-ok,.health-warning,.health-error{{font-size:1.35rem;font-weight:700;margin:12px 0 6px}}.health-warning,.health-error{{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:5px}}.health-detail{{margin:4px auto;color:var(--muted);max-width:760px}}section[data-page="start"]{{max-width:820px;margin-left:auto;margin-right:auto;text-align:left}}section[data-page="start"] h2{{text-align:center}}section[data-page="start"] .system-list{{width:100%;max-width:760px;margin-left:auto;margin-right:auto}}section.start-health-section{{text-align:center;border-top:0!important;padding-top:0;margin-top:0}}.start-health-section h2{{font-size:2.15rem;line-height:1.05;margin-bottom:8px}}section[data-page="device"],section[data-page="system"]{{width:100%;max-width:var(--content-column);margin-left:auto;margin-right:auto}}.device-overview-section>.hint{{text-align:center}}.device-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.device-card{{border:1px solid var(--ink);padding:16px;text-decoration:none;color:var(--ink);display:flex;justify-content:space-between;gap:12px;align-items:center}}.device-card small{{display:block;margin-top:4px}}.sidebar-display{{width:100%;min-width:0;margin:0 0 18px;padding:0 0 14px;border-bottom:1px solid var(--line)}}.sidebar-display label{{display:block;width:100%;min-width:0;font-size:.72rem;margin:0;color:var(--muted)}}.sidebar-display select{{display:block;width:100%;max-width:100%;min-width:0;font-size:.76rem;padding:7px 5px;margin-top:5px}}.multi-node-list{{display:grid;gap:14px;margin:18px 0}}.multi-node-card{{border:1px solid var(--line);background:var(--paper);padding:18px;display:grid;grid-template-columns:minmax(0,1fr);gap:12px}}.multi-node-main{{grid-column:1/-1;min-width:0}}.multi-node-title{{font-size:1.18rem;font-weight:800;line-height:1.2}}.multi-node-meta{{font-size:.84rem;color:var(--muted);margin-top:4px}}.multi-node-state{{display:flex;align-items:baseline;flex-wrap:wrap;gap:7px;font-size:.82rem;color:var(--muted);margin-top:12px}}.multi-node-card .health-ok,.multi-node-card .health-warning{{font-size:.82rem;margin:0;text-decoration:none;color:var(--ink)}}.status-dot{{width:8px;height:8px;border-radius:50%;background:var(--ink);display:inline-block}}.status-dot.health-warning{{background:transparent;border:1px solid var(--ink)}}.multi-node-actions{{grid-column:1/-1;min-width:0;display:flex;gap:8px 12px;align-items:flex-start;justify-content:flex-start;flex-wrap:wrap}}.multi-node-actions button{{max-width:100%}}.multi-action-help{{display:block;flex-basis:auto;max-width:none;line-height:1.35;text-align:left}}.multi-node-details{{grid-column:1/-1;min-width:0;margin-top:2px}}.inline-form{{display:inline}}.multi-discovered{{border:1px dashed var(--ink);padding:12px;margin:8px 0}}.multi-discovered>b{{display:block;margin-bottom:4px}}.multi-discovered>small{{display:block;margin-bottom:10px;color:var(--muted);line-height:1.4}}.custom-row{{display:flex;justify-content:space-between;gap:20px;padding:10px 0;border-bottom:1px solid var(--line)}}.drawer-backdrop{{position:fixed;inset:0;background:rgba(0,0,0,.34);z-index:300}}@media(max-width:780px){{.sidebar-nav{{display:flex;flex-wrap:nowrap;gap:16px;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:none;padding:2px 0 6px;-webkit-overflow-scrolling:touch}}.sidebar-nav::-webkit-scrollbar{{display:none}}.sidebar-nav a{{display:inline-flex!important;flex:0 0 auto;margin:0!important;padding:6px 0;font-size:.84rem;white-space:nowrap}}.module-row{{grid-template-columns:minmax(0,1fr) auto;gap:10px 14px;padding:4px 0}}.module-open{{grid-column:1/2;grid-row:1/3}}.module-switch{{grid-column:2;grid-row:1}}.module-configure-button{{grid-column:2;grid-row:2;padding:4px 0 10px}}body{{overflow:hidden}}aside{{height:auto;border-right:0;border-bottom:2px solid var(--ink);padding:10px 0 14px;display:block}}aside .brand{{margin-bottom:8px}}aside a{{display:inline-flex;align-items:center;gap:9px;margin-right:14px}}aside .minor{{margin:0;border:0;padding:0;display:inline}}.design-grid,.grid,.direction-grid,.device-grid{{grid-template-columns:1fr}}.multi-node-card{{padding:14px}}.multi-node-actions{{flex-direction:column}}.multi-node-actions button{{width:100%;white-space:normal;text-align:center}}.multi-node-details p{{overflow-wrap:anywhere;word-break:break-word}}.overview-slot-head{{align-items:flex-start;flex-direction:column}}.overview-slot-module{{grid-template-columns:24px minmax(0,1fr);padding-left:4px}}.overview-slot-module>.priority-move{{grid-column:2;flex-wrap:wrap}}.priority-row.refresh-row{{grid-template-columns:1fr;align-items:start;gap:10px;padding:16px 0}}.priority-row.refresh-row>span{{display:block;min-width:0}}.priority-row.refresh-row>span>small{{margin-top:5px;max-width:42rem}}.priority-row.refresh-row>div{{width:100%;min-width:0;display:grid;grid-template-columns:1fr;gap:10px}}.priority-row.refresh-row .unit-field{{width:100%;min-width:0}}.priority-row.refresh-row .unit-control{{grid-template-columns:minmax(0,1fr) auto auto;width:100%}}.priority-row.refresh-row select{{width:100%;min-width:0;margin:0}}}}.priority-editor-heading{{display:flex;align-items:end;justify-content:space-between;gap:20px;margin:8px 0 6px}}.priority-editor-heading h3{{font-size:1.35rem;margin:0}}.priority-editor-heading p{{margin:4px 0 0;color:var(--muted)}}.overview-editor-help{{margin:8px 0 18px;max-width:760px;color:var(--muted);line-height:1.5}}.overview-editor-help b{{color:var(--ink)}}.overview-system-note{{display:flex;gap:12px;align-items:baseline;margin:0;padding:9px 0 11px;border-bottom:1px solid var(--ink);font-size:.78rem}}.overview-system-note span{{color:var(--muted)}}.overview-slot-list{{display:grid;gap:0}}.overview-slot{{position:relative;display:grid;grid-template-columns:44px minmax(0,1fr);border-bottom:1px solid var(--line);padding:7px 0}}.overview-slot-head{{grid-column:1;grid-row:1/span 20;display:flex;align-items:flex-start;justify-content:center;padding-top:12px;border:0}}.overview-position-number{{display:flex;align-items:center;justify-content:center;width:26px;height:26px;border:1px solid var(--line);border-radius:50%;font-size:.72rem;font-weight:800;color:var(--muted)}}.overview-slot-module{{grid-column:2;display:grid;grid-template-columns:24px minmax(0,1fr) 28px;align-items:center;gap:8px;min-height:48px;padding:2px 0;border:0;cursor:grab}}.overview-slot-module+.overview-slot-module{{min-height:42px;border-top:1px dashed var(--line)}}.overview-slot-module+.overview-slot-module .priority-name:before{{content:"↳";color:var(--muted);margin-right:7px}}.overview-drag-handle{{border:0;background:transparent;color:#9a9a93;font-size:1rem;padding:5px 0;cursor:grab}}.overview-role-copy{{display:block;font-size:.64rem;font-weight:400;color:var(--muted);margin-top:2px}}.overview-default-badge{{display:inline-flex;align-items:center;margin-left:8px;padding:2px 5px;border:1px solid var(--line);border-radius:999px;font-size:.56rem;letter-spacing:.08em;color:var(--muted);vertical-align:1px}}.display-availability{{display:inline-flex;align-items:center;margin-left:8px;white-space:nowrap;vertical-align:1px}}.display-availability-direct,.display-availability-conditional{{padding:2px 6px;border:1px solid #a7a79f;border-radius:999px;font-size:.54rem;letter-spacing:.045em;font-weight:750;color:var(--muted)}}.overview-move-menu{{position:relative;justify-self:end;border:0!important;margin:0!important;padding:0!important}}.overview-move-menu summary{{list-style:none;cursor:pointer;color:var(--muted);padding:5px 1px;font-weight:800;letter-spacing:.08em;border:0!important}}.overview-move-menu summary::-webkit-details-marker{{display:none}}.overview-move-menu>div{{position:absolute;right:32px;top:0;z-index:20;min-width:245px;padding:5px;background:var(--paper);border:1px solid var(--ink);box-shadow:0 8px 18px rgba(0,0,0,.12)}}.overview-move-menu button{{display:block;width:100%;text-align:left;border:0;padding:9px;background:transparent;color:var(--ink);font-size:.76rem}}.overview-move-menu button:hover{{background:#efefe9}}.overview-slot-module+.overview-slot-module .overview-slot-up,.overview-slot-module+.overview-slot-module .overview-slot-down,.overview-slot-module+.overview-slot-module .overview-slot-merge{{display:none}}.overview-slot-head+.overview-slot-module .overview-member-up,.overview-slot-head+.overview-slot-module .overview-member-down,.overview-slot-head+.overview-slot-module .overview-member-split{{display:none}}.overview-slot.drag-over{{box-shadow:inset 0 -3px 0 var(--ink)}}.overview-slot-module.drag-over{{outline:1px dashed var(--ink);outline-offset:-3px;background:#f1f1ec}}.priority-sortable{{border-top:1px solid var(--ink)}}.priority-item{{min-height:54px;border-bottom:1px solid var(--line)}}.curnt-modal-backdrop{{position:fixed;z-index:120;inset:0;background:rgba(0,0,0,.38);display:flex;align-items:center;justify-content:center;padding:20px}}.curnt-modal-backdrop[hidden]{{display:none!important}}.curnt-modal{{width:min(100%,560px);background:var(--paper);border:1px solid var(--ink);padding:22px;box-shadow:0 18px 44px rgba(0,0,0,.24)}}.curnt-modal h3{{margin:0 0 10px;font-size:1.2rem}}.curnt-modal p{{margin:0 0 18px;color:var(--muted)}}.curnt-modal-actions{{display:flex;justify-content:flex-end;gap:8px}}.context-help-row{{display:block;width:100%;margin-top:2px;text-align:inherit}}.centered-context-help{{text-align:center}}.context-help-link{{display:inline-flex;max-width:100%;align-items:center;gap:4px;border:0;background:transparent;color:var(--ink);padding:2px 0;font:inherit;font-size:.78rem;font-weight:650;text-decoration:underline;text-underline-offset:3px;cursor:pointer}}.device-overview-intro,.display-design-intro,.preview-intro{{text-align:center}}.overview-priority-intro{{text-align:center}}.overview-priority-intro>h3,.overview-priority-intro>p{{width:100%;text-align:center}}.modules-intro{{display:flex;justify-content:center;text-align:center}}.modules-intro>div{{width:100%;text-align:center}}.modules-intro h2,.modules-intro .hint{{text-align:center}}.technical-refresh-heading{{text-align:center;margin:0 0 18px}}.technical-refresh-heading h3{{margin-bottom:2px}}.context-help-link:hover,.context-help-link:focus-visible{{text-decoration-thickness:2px}}.help-backdrop{{position:fixed;z-index:170;inset:0;background:rgba(0,0,0,.22)}}.help-drawer{{position:fixed;z-index:180;top:0;right:0;width:min(460px,92vw);height:100dvh;background:var(--paper);border-left:1px solid var(--ink);box-shadow:-16px 0 36px rgba(0,0,0,.16);display:flex;flex-direction:column}}.help-drawer[hidden],.help-backdrop[hidden]{{display:none!important}}.help-drawer-head{{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:22px 24px 16px;border-bottom:1px solid var(--ink)}}.help-drawer-head h2{{margin:2px 0 0;text-align:left;font-size:1.5rem}}.help-kicker{{display:block;color:var(--muted);font-size:.7rem;font-weight:750;letter-spacing:.09em;text-transform:uppercase}}.help-close{{border:0;background:transparent;color:var(--ink);font-size:2rem;line-height:1;padding:0 2px;cursor:pointer}}.help-drawer-body{{overflow-y:auto;padding:8px 24px 36px}}.help-topic{{border:0!important;margin:0!important;padding:18px 0!important}}.help-topic h3{{margin:0 0 12px;font-size:1.25rem}}.help-topic h4{{margin:22px 0 8px;font-size:.92rem}}.help-topic p,.help-topic li{{font-size:.88rem;line-height:1.55}}.help-topic p{{margin:0 0 14px}}.help-order{{margin:8px 0 18px;padding-left:24px}}body.help-drawer-open{{overflow:hidden}}@media(max-width:700px){{.help-drawer{{top:auto;bottom:0;width:100%;height:min(78dvh,720px);border-left:0;border-top:1px solid var(--ink);box-shadow:0 -16px 36px rgba(0,0,0,.18)}}.help-drawer-head{{padding:16px 18px 12px}}.help-drawer-body{{padding:6px 18px 28px}}}}.overview-priority-intro{{display:flex;text-align:left;align-items:flex-end}}.overview-priority-intro>div{{min-width:0}}.overview-priority-intro>div>h3,.overview-priority-intro>div>p{{text-align:left;width:auto}}.overview-priority-intro .context-help-row{{width:auto;margin:0 0 2px auto;text-align:right}}.technical-refresh-heading{{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;text-align:left;margin:28px 0 10px}}.technical-refresh-heading>div{{min-width:0}}.technical-refresh-heading h3{{margin:0 0 4px}}.technical-refresh-heading p{{margin:0;max-width:700px}}.technical-refresh-heading .context-help-row{{width:auto;margin:0 0 2px;text-align:right;white-space:nowrap}}.refresh-list{{border-top:1px solid var(--ink)}}.priority-row.refresh-row{{grid-template-columns:150px minmax(0,1fr);align-items:start;gap:24px;padding:18px 0}}.refresh-module-name{{padding-top:9px}}.refresh-controls{{display:grid;grid-template-columns:minmax(240px,.9fr) minmax(300px,1.1fr);gap:22px;align-items:start}}.foreground-control{{min-width:0}}.foreground-control .module-card{{margin:0;padding:6px 0 10px}}.refresh-policy-controls{{display:grid;grid-template-columns:minmax(150px,.7fr) minmax(220px,1.3fr);gap:8px 14px;align-items:end}}.refresh-policy-controls .unit-field{{grid-row:1/span 2}}.refresh-policy-controls label{{margin:0}}.refresh-policy-controls select{{margin:4px 0 0}}.module-conditions{{border:0;border-top:1px solid var(--line);padding:18px 0 0;margin:22px 0 0}}.module-conditions legend{{padding:0 10px 0 0;font-size:1.05rem;font-weight:750}}.module-conditions>small{{display:block;margin:0 0 12px}}.module-conditions>label{{max-width:420px}}.condition-room-hint{{display:block;margin-top:8px}}.preview-toolbar{{grid-template-columns:minmax(0,420px);justify-content:center;max-width:520px;text-align:left}}.preview-toolbar label{{width:100%}}.preview-toolbar select{{width:100%}}@media(max-width:900px){{.refresh-controls{{grid-template-columns:1fr}}.refresh-policy-controls{{grid-template-columns:minmax(140px,.7fr) minmax(200px,1.3fr)}}}}@media(max-width:700px){{.overview-priority-intro,.technical-refresh-heading{{display:block}}.overview-priority-intro .context-help-row,.technical-refresh-heading .context-help-row{{width:100%;margin-top:8px;text-align:left}}.priority-row.refresh-row{{grid-template-columns:1fr;gap:6px}}.refresh-module-name{{padding-top:0}}.refresh-policy-controls{{grid-template-columns:1fr}}.refresh-policy-controls .unit-field{{grid-row:auto}}.preview-toolbar{{grid-template-columns:1fr}}}}.refresh-controls{{display:block}}.refresh-policy-controls{{display:grid;grid-template-columns:minmax(220px,1fr) minmax(220px,1fr);gap:10px 14px;align-items:end}}.refresh-policy-controls .refresh-interval{{grid-column:1/-1;max-width:290px}}.foreground-control{{display:grid;grid-template-columns:minmax(260px,1fr) minmax(180px,.55fr);gap:18px;align-items:end;margin-top:14px;padding-top:12px;border-top:1px solid var(--line)}}.foreground-control .module-card{{padding:0;margin:0}}.preview-heading{{display:flex;align-items:baseline;justify-content:center;gap:18px;margin-bottom:12px}}.preview-heading h2{{margin:0}}.preview-heading .context-help-row{{width:auto;margin:0}}.preview-content{{padding-top:0}}.preview-config-links{{margin:0 0 8px;text-align:center}}.preview-toolbar{{display:grid;grid-template-columns:minmax(0,360px) minmax(0,360px);max-width:760px;gap:14px;justify-content:center;margin:0 auto 14px;text-align:left}}.preview-toolbar.single-control{{grid-template-columns:minmax(0,420px);max-width:520px}}.preview-toolbar label,.preview-toolbar select{{width:100%}}.preview-status-block{{margin-top:10px;text-align:center}}.preview-status-block .hint{{margin:3px 0}}@media(max-width:900px){{.refresh-policy-controls{{grid-template-columns:1fr}}.refresh-policy-controls .refresh-interval{{grid-column:auto}}.foreground-control{{grid-template-columns:1fr}}.preview-toolbar{{grid-template-columns:1fr;max-width:420px}}}}.refresh-list{{border-top:0}}.priority-row.refresh-row{{border-bottom:0;padding:22px 0}}.priority-row.refresh-row+.priority-row.refresh-row{{border-top:0}}.refresh-policy-controls{{grid-template-columns:minmax(220px,1fr) minmax(220px,1fr);gap:12px 14px;align-items:end}}.refresh-policy-controls .refresh-interval{{grid-column:1/-1;grid-row:auto;max-width:290px;margin-top:4px}}.refresh-policy-controls>label>span:first-child{{font-weight:400}}.refresh-policy-controls .refresh-interval>span:first-child{{font-weight:600}}.foreground-control{{display:block;margin-top:16px;padding-top:0;border-top:0}}.foreground-control .module-card{{border-bottom:0;padding:0;margin:0;max-width:720px}}.foreground-control>[data-auto-foreground-dependent]{{max-width:290px;margin:10px 0 0 34px}}.preview-heading{{margin-bottom:26px}}.preview-toolbar{{margin-bottom:22px}}@media(max-width:900px){{.refresh-policy-controls{{grid-template-columns:1fr}}.refresh-policy-controls .refresh-interval{{grid-column:auto}}.foreground-control>[data-auto-foreground-dependent]{{margin-left:0}}.preview-heading{{margin-bottom:20px}}}}.technical-refresh-heading{{display:block;text-align:center;margin:28px 0 14px}}.technical-refresh-heading>div{{width:100%}}.technical-refresh-heading h3{{margin:0 0 5px;text-align:center}}.technical-refresh-heading p{{margin:0 auto;max-width:820px;text-align:center}}.technical-refresh-heading .context-help-row{{width:100%;margin:8px 0 0;text-align:center;white-space:normal}}.refresh-list{{border-top:1px solid var(--ink)}}.priority-row.refresh-row{{border-bottom:0;padding:22px 0}}.priority-row.refresh-row+.priority-row.refresh-row{{border-top:1px solid var(--line)}}.preview-heading{{display:block;text-align:center;margin-bottom:26px}}.preview-heading h2{{margin:0 0 8px;text-align:center}}.preview-heading .context-help-row{{display:block;width:100%;margin:0;text-align:center}}.firmware-target-list{{border-top:1px solid var(--line);margin:12px 0 20px}}.firmware-target-row{{display:grid;grid-template-columns:minmax(170px,.75fr) minmax(260px,1.25fr) minmax(260px,1.25fr);gap:16px;padding:14px 0;border-bottom:1px solid var(--line);align-items:start}}.firmware-target-row>div{{min-width:0}}.firmware-target-row small{{display:block;margin-bottom:4px}}.firmware-target-row strong{{display:block;overflow-wrap:anywhere;word-break:break-word;font-size:.86rem}}.firmware-target-name b{{overflow-wrap:anywhere}}.battery-history{{margin:14px 0;padding:14px 16px;border:1px solid var(--line);background:var(--paper)}}.battery-history h4{{margin:0 0 8px}}.battery-history table{{width:100%;border-collapse:collapse;margin-top:10px}}.battery-history th,.battery-history td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);font-size:.82rem}}.battery-overview-row b{{font-variant-numeric:tabular-nums}}@media(max-width:850px){{.firmware-target-row{{grid-template-columns:1fr}}.firmware-target-row>div{{padding:2px 0}}}}@media(max-width:1100px){{.top-actions{{grid-column:3;grid-row:1}}.brand{{grid-column:1;grid-row:1}}}}@media(max-width:780px){{.mesh-channel-add{{grid-template-columns:1fr}}.mesh-channel-add button{{width:100%}}body{{overflow:hidden}}.brand{{font-size:24px}}.top-actions{{grid-column:2}}main>*{{max-width:100%}}}}.module-flow-map{{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:18px 22px;margin:20px 0 26px;align-items:stretch}}.module-flow-map>.module-group-heading{{grid-column:1/-1;margin:18px 0 0}}.module-flow-map>.module-row{{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:1fr auto;gap:8px 12px;align-items:center;min-height:142px;border:1px solid var(--line);padding:16px;background:var(--paper)}}.module-flow-map>.module-row .module-open{{grid-column:1/-1;align-self:start;padding:0}}.module-flow-map>.module-row .module-switch{{grid-column:1;grid-row:2;justify-self:start}}.module-flow-map>.module-row .module-row-actions{{grid-column:2;grid-row:2}}.module-flow-map>.module-row .module-configure-button{{padding:6px 0}}@media(max-width:650px){{.module-flow-map{{grid-template-columns:1fr}}}}.module-goal-steps{{list-style:none;counter-reset:flow-step;display:grid;gap:0;margin:14px 0 18px;padding:0 0 0 6px}}.module-goal-steps li{{counter-increment:flow-step;position:relative;padding:11px 12px 13px 43px;margin:0 0 0 9px;border-left:2px solid var(--line);min-height:46px}}.module-goal-steps li:last-child{{border-left-color:transparent}}.module-goal-steps li::before{{content:counter(flow-step);position:absolute;left:-17px;top:8px;width:30px;height:30px;display:grid;place-items:center;border:2px solid var(--line);border-radius:50%;background:var(--paper);color:var(--muted);font-weight:700;font-size:.8rem}}.module-goal-steps li[data-flow-state="complete"]::before{{content:"✓";background:var(--ink);border-color:var(--ink);color:var(--paper)}}.module-goal-steps li[data-flow-state="pending"]{{font-weight:650}}.module-goal-guide button[data-flow-output]{{display:inline-block;margin:4px 6px 4px 0}}.module-config .module-goal-guide{{margin-top:10px}}.brand{{display:inline-flex;flex-direction:column;align-items:center;justify-content:flex-start;justify-self:start;width:max-content;line-height:1}}.brand-word{{display:block;line-height:1}}.brand-edition{{display:block;align-self:center;margin:0;padding:0;font-size:10px;font-weight:700;letter-spacing:0;line-height:1;text-align:center}}{mesh_app_css}{PAGE_LOADER_CSS}{auxiliary_css}</style><style id="curnt-workspace-layout-contract">{FLOW_LAYOUT_CSS}{REFRESH_POLICY_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body data-flow-workspace="{active_page}"{' class="module-editor-open"' if initial_module else ''}><div class="shell"><header class="topbar"><div class="topbar-row"><a class="brand" href="{nav_url('start' if selected_device.local else 'device')}"><span class="brand-word">CURNT.</span>{'<small class="brand-edition">CORE EDITION</small>' if core else ''}</a><div class="device-tabs" role="navigation" aria-label="CURNT auswählen">{device_tabs_html}</div><div class="top-actions"><form method="post" action="/logout"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><button type="submit">Abmelden</button></form></div></div>{primary_nav_html}</header><div class="curnt-workspace"><main class="{'mesh-app-main' if active_page == 'apps' else ''}{' has-frame-tabs' if frame_tabs_html else ''}">{PAGE_LOADER_HTML}<div class="curnt-frame-top">{frame_tabs_html}</div><div class="flow-register-frame">'''
    if auxiliary_body is not None:
        document += '<div class="page-content-column">' + auxiliary_body + '</div></div></main></div></div>' + PAGE_LOADER_SCRIPT + auxiliary_script
        if 'data-help-topic=' in auxiliary_body:
            from curnt.web_help import auxiliary_help_script
            document += help_drawer_html + auxiliary_help_script()
    else:
        document += f'''{selected_context_html}{page_heading_html}{message_html}\n{mesh_app_html}\n<section class="page-section start-health-section{page_classes('start', first=True)}" data-page="start"><p class="{start_health_class}">{html.escape(start_health)}</p>{start_health_details_html}</section><section class="page-section{page_classes('start')} start-system-section" data-page="start"><h2>SYSTEM</h2><div class="system-list">{system_rows}</div></section><section class="page-section{page_classes('start')}" data-page="start"><h2>CURNT {html.escape(VERSION)}</h2><p class="hint">Was ist neu?</p><ul class="patchnotes">{patchnotes}</ul></section>
{multi_section_html}<form method="post" action="/save?device={urllib.parse.quote(current_device_id, safe="")}" novalidate id="display-config-form" data-curnt-save-form="1" data-curnt-default-scope="{html.escape(form_save_scope, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(current_device_id,quote=True)}"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="return_page" value="{html.escape(active_page, quote=True)}"><input type="hidden" name="custom_switch_protocol" value="1"><input type="hidden" name="editing_module_id" value="{html.escape(initial_module, quote=True)}"><input type="hidden" name="save_scope" id="save-scope" value="{html.escape(form_save_scope, quote=True)}"><section id="hardware" class="page-section{page_classes('hardware', first=True)}" data-page="hardware"><p class="hint">Physische Eigenschaften dieses Geräts. {help_trigger('hardware-local', 'Warum ist Hardware lokal?')}</p>{('<div class="hardware-note"><b>Hardware wird an diesem CURNT eingerichtet.</b><p class="hint">Panel, Orientierung, GPIOs, Tasten und LED-Typ sind Node-Eigentum und hier nur lesbar. Das reguläre Prüfintervall bleibt Master-Konfiguration.</p></div>' if not selected_device.local else '')}<div class="node-owned-legend">{node_field("Am Display konfiguriert")}<span>Diese Werte gehören zur lokalen Hardware des ausgewählten CURNT.</span></div><div class="hardware-group"><h2>Display</h2><div class="grid">{('<label class="module-card"><input type="hidden" name="local_display_enabled_present" value="1"><input type="checkbox" name="local_display_enabled" data-save-scope="display_enabled"'+(' checked' if bool(_get(data,'display','enabled',default=True)) else '')+'><span><b>Lokales Display verwenden</b><small>Deaktivieren, wenn dieses CURNT als headless Master ohne eigenes E-Paper arbeitet. Remote-Displays bleiben davon unberührt.</small></span></label>' if selected_device.local else '')}<label>{node_field("E-Ink-Panel")}<select name="display_panel" id="display-panel"{" disabled" if not selected_device.local else ""}><option value="waveshare_7in5_v2"{" selected" if panel=='waveshare_7in5_v2' else ''}>Waveshare 7,5 Zoll V2</option><option value="waveshare_7in5b_v1"{" selected" if panel=='waveshare_7in5b_v1' else ''}>Waveshare 7,5 Zoll B V1 · 640×384 · Schwarz/Weiß/Rot</option><option value="waveshare_7in5b_v2"{" selected" if panel=='waveshare_7in5b_v2' else ''}>Waveshare 7,5 Zoll B V2 · Schwarz/Weiß/Rot</option><option value="gooddisplay_gdey075t7"{" selected" if panel=='gooddisplay_gdey075t7' else ''}>Good Display GDEY075T7</option></select><small>Das Panel ist eine Hardwareeigenschaft dieses Displays; „kein lokales Display“ ist kein eigener Paneltyp mehr.</small></label>{render_refresh_policy(refresh_policy, local=selected_device.local, label=node_field("Refresh-Modus")) if selected_device.local or (panel == "gooddisplay_gdey075t7" and refresh_policy in {"mixed", "full_only"}) else ""}{render_full_refresh_driver(full_refresh_driver, local=selected_device.local, label=node_field("Full-Refresh-Treiber")) if selected_device.local or (panel == "gooddisplay_gdey075t7" and full_refresh_driver in {"waveshare", "gooddisplay", "gxepd2"}) else ""}<label>{node_field("HAT-Revision")}<select name="display_hat_revision"{" disabled" if not selected_device.local else ""}><option value="2.3"{" selected" if hat_revision=='2.3' else ''}>Rev2.3 (separater PWR-Pin)</option><option value="2.2"{" selected" if hat_revision=='2.2' else ''}>Rev2.2 / älter</option></select><small>Rev2.3 verwendet BCM18 als separaten PWR-Pin.</small></label><label>{node_field("Ausrichtung")}<select disabled aria-disabled="true"><option value="portrait" selected>Hochformat</option><option value="landscape">Querformat</option></select><input type="hidden" name="display_orientation" value="portrait"><small>Querformat ist vorgesehen, aber noch nicht verfügbar.</small></label><label>Sichtbare Bildbreite<input type="number" name="visible_width_pixels" data-save-scope="display_geometry" min="1" max="{visible_full_width}" step="1" value="{visible_width_value}"><small>Verkleinert das fertige CURNT-Bild proportional und zentriert es auf weißem Hintergrund. Für Rahmen oder Passepartouts. Volle Größe: {visible_full_width} × {visible_full_height} px; aktuell etwa {visible_width_value} × {visible_height_value} px.</small></label></div></div>{bluetooth_companion_html}<div class="hardware-group"><h2>Tasten</h2><p class="hint">Physische Eingaben, elektrische Parameter, Gestenerkennung und unmittelbares Bedienfeedback gehören zur lokalen Node-Hardware.</p><div class="grid"><label>{node_field("Tasten")}<select name="touch_count"{" disabled" if not selected_device.local else ""} id="touch-count"><option value="0"{" selected" if touch_count==0 else ""}>Keine</option><option value="1"{" selected" if touch_count==1 else ""}>1 Taste</option><option value="2"{" selected" if touch_count==2 else ""}>2 Tasten</option>{(f'<option value="{touch_count}" selected>{touch_count} Tasten</option>' if not selected_device.local and touch_count > 2 else "")}</select><small>TTP223 gehören zur Hardware. Weitere Optionen erscheinen nur, wenn Sensoren vorhanden sind.</small></label><label id="touch-side-choice">{node_field("Position bei einem Sensor")}<select name="touch_side"{" disabled" if not selected_device.local else ""}><option value="left"{" selected" if touch_side=="left" else ""}>Links</option><option value="right"{" selected" if touch_side=="right" else ""}>Rechts</option></select></label></div>
<div class="touch-config" data-touch-config="left"><h3>Linker Taste</h3><div class="grid"><label>{node_field("GPIO")}<input type="number" name="touch_left_gpio"{" disabled" if not selected_device.local else ""} value="{html.escape(str(left_sensor.get('gpio',22)))}"></label><label>{node_field("Signalart")}<select name="touch_left_active_state"{" disabled" if not selected_device.local else ""}><option value="high"{" selected" if str(left_sensor.get("active_state","high"))=="high" else ""}>Aktiv bei HIGH</option><option value="low"{" selected" if str(left_sensor.get("active_state","high"))=="low" else ""}>Aktiv bei LOW</option></select></label><label>{node_field("Entprellzeit (Millisekunden)")}<input type="number" name="touch_left_debounce_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(left_sensor.get('debounce_ms',80)))}"></label><label>{node_field("Doppeltipp-Zeitfenster (Millisekunden)")}<input type="number" name="touch_left_double_tap_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(left_sensor.get('double_tap_ms',450)))}"></label><label>{node_field("Haltezeit (Millisekunden)")}<input type="number" name="touch_left_hold_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(left_sensor.get('hold_ms',1500)))}"></label><label>{node_field("Zwischenfeedback nach (Millisekunden)")}<input type="number" name="touch_left_hold_feedback_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(left_sensor.get('hold_feedback_ms',1000)))}"></label><label class="module-card"><input type="checkbox" name="touch_left_hold_enabled"{" disabled" if not selected_device.local else ""}{" checked" if bool(left_sensor.get("hold_enabled",True)) else ""}><span><b>{node_field("Gedrückthalten erkennen")}</b></span></label><label class="module-card"><input type="checkbox" name="touch_left_feedback"{" disabled" if not selected_device.local else ""}{" checked" if bool(dict(left_sensor.get('feedback',{})).get('enabled',True)) else ""}><span><b>{node_field("Lichtfeedback bei Berührung")}</b></span></label><label>{node_field("Dauer des Lichtfeedbacks (Millisekunden)")}<input type="number" min="50" name="touch_left_feedback_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(dict(left_sensor.get('feedback',{})).get('duration_ms',300)))}"></label></div></div>
<div class="touch-config" data-touch-config="right"><h3>Rechter Taste</h3><div class="grid"><label>{node_field("GPIO")}<input type="number" name="touch_right_gpio"{" disabled" if not selected_device.local else ""} value="{html.escape(str(right_sensor.get('gpio',23)))}"></label><label>{node_field("Signalart")}<select name="touch_right_active_state"{" disabled" if not selected_device.local else ""}><option value="high"{" selected" if str(right_sensor.get("active_state","high"))=="high" else ""}>Aktiv bei HIGH</option><option value="low"{" selected" if str(right_sensor.get("active_state","high"))=="low" else ""}>Aktiv bei LOW</option></select></label><label>{node_field("Entprellzeit (Millisekunden)")}<input type="number" name="touch_right_debounce_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(right_sensor.get('debounce_ms',80)))}"></label><label>{node_field("Doppeltipp-Zeitfenster (Millisekunden)")}<input type="number" name="touch_right_double_tap_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(right_sensor.get('double_tap_ms',450)))}"></label><label>{node_field("Haltezeit (Millisekunden)")}<input type="number" name="touch_right_hold_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(right_sensor.get('hold_ms',1500)))}"></label><label>{node_field("Zwischenfeedback nach (Millisekunden)")}<input type="number" name="touch_right_hold_feedback_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(right_sensor.get('hold_feedback_ms',1000)))}"></label><label class="module-card"><input type="checkbox" name="touch_right_hold_enabled"{" disabled" if not selected_device.local else ""}{" checked" if bool(right_sensor.get("hold_enabled",True)) else ""}><span><b>{node_field("Gedrückthalten erkennen")}</b></span></label><label class="module-card"><input type="checkbox" name="touch_right_feedback"{" disabled" if not selected_device.local else ""}{" checked" if bool(dict(right_sensor.get('feedback',{})).get('enabled',True)) else ""}><span><b>{node_field("Lichtfeedback bei Berührung")}</b></span></label><label>{node_field("Dauer des Lichtfeedbacks (Millisekunden)")}<input type="number" min="50" name="touch_right_feedback_ms"{" disabled" if not selected_device.local else ""} value="{html.escape(str(dict(right_sensor.get('feedback',{})).get('duration_ms',300)))}"></label></div></div></div><div class="hardware-group"><h2>Beleuchtung</h2><p id="lighting-flow-state" class="hint" aria-live="polite"></p><p class="hint">Nur Einstellungen für die tatsächlich angeschlossene Front- oder Effektbeleuchtung.</p><label>{node_field("Beleuchtung")}<select name="lighting_type"{" disabled" if not selected_device.local else ""} id="lighting-type"><option value="none"{" selected" if lighting=='none' else ''}>Keine LEDs</option><option value="cob"{" selected" if lighting=='cob' else ''}>COB-LEDs – statisch dimmbar</option><option value="ws2812"{" selected" if lighting=='ws2812' else ''}>WS2812 – RGB und Effekte</option><option value="sk6812"{" selected" if lighting=='sk6812' else ''}>SK6812 – RGBW/RGBWW und Effekte</option></select></label><div class="conditional grid" data-lighting="cob"><label>{node_field("GPIO für COB")}<input type="number" name="cob_gpio"{" disabled" if not selected_device.local else ""} value="{html.escape(str(physical_lighting.get('gpio',13)))}"><small>Der Assistent prüft auf Konflikte.</small></label><label>Reporthelligkeit<input type="number" min="0" max="100" name="report_brightness" value="{html.escape(str(_get(data,'backlight','report_brightness',default=40)))}"></label></div><div class="conditional grid" data-lighting="ws2812 sk6812"><label>{node_field("GPIO für adressierbare LEDs")}<input type="number" name="addressable_gpio"{" disabled" if not selected_device.local else ""} value="{html.escape(str(physical_lighting.get('gpio',12)))}"></label><label>{node_field("Anzahl LEDs")}<input type="number" min="1" name="led_count"{" disabled" if not selected_device.local else ""} value="{html.escape(str(physical_lighting.get('led_count',60)))}"></label><label>{node_field("Pixelreihenfolge")}<select name="pixel_order"{" disabled" if not selected_device.local else ""}>{''.join(f'<option value="{v}"{" selected" if selected_pixel_order==v else ""}>{v}</option>' for v in (("GRB","RGB") if lighting=="ws2812" else ("GRBW","RGBW")))}</select></label><label>{node_field("Rechte Seite – Start")}<input type="number" min="0" name="segment_right_start"{" disabled" if not selected_device.local else ""} value="{segment_value('right','start')}"><small>Physische LED-Nummer; 0/0 = keine LEDs auf dieser Seite.</small></label><label>{node_field("Rechte Seite – Ende")}<input type="number" min="0" name="segment_right_end"{" disabled" if not selected_device.local else ""} value="{segment_value('right','end')}"></label><label>{node_field("Oben – Start")}<input type="number" min="0" name="segment_top_start"{" disabled" if not selected_device.local else ""} value="{segment_value('top','start')}"></label><label>{node_field("Oben – Ende")}<input type="number" min="0" name="segment_top_end"{" disabled" if not selected_device.local else ""} value="{segment_value('top','end')}"></label><label>{node_field("Linke Seite – Start")}<input type="number" min="0" name="segment_left_start"{" disabled" if not selected_device.local else ""} value="{segment_value('left','start')}"></label><label>{node_field("Linke Seite – Ende")}<input type="number" min="0" name="segment_left_end"{" disabled" if not selected_device.local else ""} value="{segment_value('left','end')}"></label><label>{node_field("Unten – Start")}<input type="number" min="0" name="segment_bottom_start"{" disabled" if not selected_device.local else ""} value="{segment_value('bottom','start')}"><small>Start &gt; Ende ist erlaubt und beschreibt die entgegengesetzte Verkabelungsrichtung.</small></label><label>{node_field("Unten – Ende")}<input type="number" min="0" name="segment_bottom_end"{" disabled" if not selected_device.local else ""} value="{segment_value('bottom','end')}"></label></div><div class="conditional" data-lighting="ws2812 sk6812" style="margin-top:16px;border:2px solid #b42318;background:#fff2f0;padding:14px 16px;border-radius:10px"><b style="color:#b42318">Stromschutz für adressierbare LEDs</b><p class="hint" style="margin:7px 0 10px">Bei Versorgung über den 5-V-Pin dieses Raspberry Pi begrenzt CURNT die LED-Ausgabe lokal auf 500 mA. Die Begrenzung passt sich an die tatsächlich ausgegebenen RGB/RGBW-Werte an.</p><label style="font-weight:700;color:#b42318"><input type="checkbox" name="external_power"{" disabled" if not selected_device.local else ""}{" checked" if bool(physical_lighting.get("external_power",False)) else ""} style="width:auto;margin-right:8px">{node_field("Limiter deaktivieren – nur bei externer 5-V-Stromversorgung")}</label><p class="hint" style="margin:8px 0 0">Nur aktivieren, wenn die LED-Leistung nicht über den 5-V-Pin des Raspberry Pi bezogen wird.</p></div><div class="conditional" data-lighting="cob ws2812 sk6812" data-requires-ha="1" data-ha-configured="{'1' if _ha_enabled else '0'}" style="margin-top:16px"><label class="module-card"><input type="checkbox" name="backlight_expose_to_ha"{' checked' if bool(_get(data,'backlight','expose_to_home_assistant',default=False)) else ''}><span><b>Lichtsteuerung an Home Assistant übermitteln</b><small>Stellt dieses CURNT-Licht in Home Assistant als dimmbares weißes Licht bereit. Home Assistant steuert nur das Grundlicht; CURNT-Funktionen wie Musikbeleuchtung und temporäres Feedback haben Vorrang. Benötigt eine eingerichtete MQTT-Integration in Home Assistant.</small></span></label></div></div></section>
<section id="modules" class="page-section{page_classes('modules', first=True)}" data-page="modules"><div class="module-list module-flow-map"{editor_hidden}>{module_cards}</div>{('<div class="module-group-heading"'+editor_hidden+'><span>Eigene Module</span></div><div class="module-list module-flow-map"'+editor_hidden+'>'+custom_module_cards_html+'</div>' if custom_module_cards_html else '')}<div id="module-inline-slot"{'' if initial_module else ' hidden'}><section class="module-config page-section{page_classes('modules', visible=initial_module == 'weather')}" data-page="modules" data-module="weather"{module_hidden('weather')}><h2>Wetter</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3><p class="hint"><b>Benötigt:</b> <a href="https://github.com/FL550/dwd_weather" target="_blank" rel="noopener">DWD Integration in Home Assistant (HACS)</a></p><p>Wähle bevorzugt deine vorhandene DWD-/Wetter-Instanz. CURNT nutzt deren stündliche Temperatur-Zeitreihe für Min/Max und Prognosen. Die aktuelle Außentemperatur kann unabhängig davon von einem genaueren lokalen Außensensor kommen.</p><label>DWD-/Wetter-Instanz<select id="weather-integration" data-map="{weather_group_json}">{weather_group_options}</select><small>CURNT erkennt zusammengehörige Wetterentitäten aus Home Assistant und füllt die Prognosefelder automatisch.</small></label>{entity_field('indoor_temperature','Innentemperatur','Separater Sensor im Innenraum.')}{entity_field('outside_temperature','Aktuelle Außentemperatur','Optionaler lokaler Außensensor. Ohne Auswahl verwendet CURNT aus Kompatibilitätsgründen die aktuelle Temperatur der Wetter-Entity. Min/Max bleiben immer an der Prognose-Zeitreihe.') }<details><summary>Erkannte Wetterentitäten prüfen oder anpassen</summary><div class="grid">{weather_fields}</div></details><details data-mode-only="curnt"{mode_visibility('curnt')}><summary>CURNT Mode – Wetterdarstellung</summary><p class="hint">Diese Einstellungen beeinflussen nur das Wettermodul im CURNT Mode.</p><div class="grid"><label>Wind erst anzeigen ab<input type="number" min="0" max="200" step="1" name="curnt_wind_threshold_kmh" value="{html.escape(curnt_wind_threshold, quote=True)}"><small>km/h. Unterhalb des Werts bleibt die Ansicht ruhig.</small></label><label class="module-card"><input type="checkbox" name="curnt_relevance_rain"{' checked' if bool(_get(data,'curnt_mode','relevance_rain',default=True)) else ''}><span><b>Regen hervorheben</b><small>Nur wenn die Prognose relevant ist.</small></span></label><label class="module-card"><input type="checkbox" name="curnt_relevance_wind"{' checked' if bool(_get(data,'curnt_mode','relevance_wind',default=True)) else ''}><span><b>Wind hervorheben</b><small>Nur oberhalb der gewählten Schwelle.</small></span></label></div></details><details><summary>Lüftung</summary><label class="check"><input type="checkbox" name="ventilation_enabled" {"checked" if bool(_get(data,'ventilation','enabled',default=True)) else ""}> Lüftungshinweis anzeigen</label><p class="hint">Lüften ist Teil des Wettermoduls und hat keine eigene Priorität.</p><div class="grid"><label>Mindestens kälter draußen<input type="number" step="0.5" name="minimum_temperature_difference" value="{html.escape(str(_get(data,'ventilation','minimum_temperature_difference',default=1.0)))}"><small>Temperaturunterschied in °C.</small></label><label>Maximaler Wind<input type="number" step="1" name="maximum_wind_speed" value="{html.escape(str(_get(data,'ventilation','maximum_wind_speed',default=50)))}"><small>Windgeschwindigkeit in km/h.</small></label><label class="check"><input type="checkbox" name="ventilation_consider_rain" {"checked" if bool(_get(data,'ventilation','consider_rain',default=False)) else ""}> Regen bei der Lüftung berücksichtigen<small>Optional. Ausgeschaltet beeinflusst Regen die Lüftungsempfehlung nicht.</small></label><label id="ventilation-rain-limit"{"" if bool(_get(data,'ventilation','consider_rain',default=False)) else " hidden"}>Maximale Regenwahrscheinlichkeit<input type="number" min="0" max="100" name="maximum_rain_probability" value="{html.escape(str(_get(data,'ventilation','maximum_rain_probability',default=70)))}"><small>Wert in Prozent.</small></label><label>Prognosezeitraum<input type="number" min="1" max="168" name="forecast_hours" value="{html.escape(str(_get(data,'ventilation','forecast_hours',default=36)))}"><small>Wie viele Stunden voraus geprüft werden.</small></label></div></details></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('weather')}</div><div data-module-views-slot>{module_views_html('weather')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('weather')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>Regenfenster starten ab 60 % Niederschlagswahrscheinlichkeit. 50–59 % halten ein laufendes Fenster offen; unter 50 % endet es.</li><li>Enthält ein bestehendes Regenfenster den stündlichen DWD-Wetterzustand <code>lightning-rainy</code>, wird dieser Abschnitt als eigenes Gewitterfenster dargestellt; Gewitter erzeugt niemals selbst ein Regenfenster.</li><li><b>Gewittererkennung:</b> CURNT liest den stündlichen Forecast der zugehörigen Home-Assistant-Weather-Entity über <code>weather.get_forecasts</code>. Ein zusätzlicher Wetterzustand-Sensor muss nicht aktiviert werden. Ist der stündliche Forecast nicht verfügbar, bleibt das normale Regenfenster vollständig erhalten; lediglich die zusätzliche Aufteilung in Gewitterabschnitte entfällt.</li><li>Fehlt eine Wahrscheinlichkeits-Zeitreihe, verwendet CURNT als Fallback Stunden mit einer Niederschlagsmenge über 0.</li><li>Tages-Min/Max beziehen sich grundsätzlich auf 06:00–22:00 Uhr; zwischen 20:00 und 06:00 wird stattdessen die bevorstehende Nacht bis 06:00 betrachtet.</li><li>Die aktuelle Außentemperatur darf von einem separaten lokalen Sensor kommen; Prognose und Min/Max bleiben an den Wetter-Prognosedaten.</li><li>Lüftung wird nur empfohlen, wenn die hier konfigurierten Temperatur-, Wind- und optionalen Regenkriterien erfüllt sind.</li></ul></div></details></section>
<section class="module-config page-section{page_classes('modules', visible=initial_module == 'public_transport')}" data-page="modules" data-module="public_transport"{module_hidden('public_transport')}><h2>Abfahrten</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3><p class="hint"><b>Benötigt:</b> <a href="https://www.openpublictransport.net/" target="_blank" rel="noopener">OpenPublicTransport Integration in Home Assistant (HACS)</a></p><p>Wähle zuerst den Sensor deiner Haltestelle. CURNT liest anschließend die aktuell vorhandenen Ziele aus und hilft dir beim Einrichten der Fahrtrichtungen.</p>{entity_field('public_transport','Abfahrtsentität','Wähle den Sensor deiner Haltestelle. Speichere die Auswahl und lade danach die Erkennung erneut.')}<div class="assistant-box"><h3>Fahrtrichtungen einrichten</h3>{transport_assistant_html}</div></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('public_transport')}</div><div data-module-views-slot>{module_views_html('public_transport')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('public_transport')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>CURNT zeigt nur Abfahrten der gewählten Home-Assistant-Entität und der von dir bestätigten Fahrtrichtungen.</li><li>Für die Overview-Relevanz zählen nur echte Abfahrten innerhalb der nächsten 30 Minuten; reine „keine Daten“-Hinweise belegen keinen Modulplatz.</li><li>Wie viele Fahrten pro Richtung erscheinen, legst du bei der jeweiligen Fahrtrichtung fest.</li></ul></div></details></section>
<section class="module-config page-section{page_classes('modules', visible=initial_module == 'football')}" data-page="modules" data-module="football"{module_hidden('football')}><h2>Fußball</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3><label class="module-card"><input type="checkbox" name="module_live_enabled_football"{' checked' if bool(dict(modules.get('football',{})).get('live_enabled',False)) else ''}><span><b>Live-Modus aktivieren</b><small>Hält Akku-Displays während eines Live-Ereignisses wach, damit Änderungen ohne die normale Deep-Sleep-Verzögerung angezeigt werden können. Dies erhöht während des Live-Zeitraums den Stromverbrauch.</small></span></label><p class="hint"><b>Benötigt:</b> <a href="https://github.com/vasqued2/ha-teamtracker" target="_blank" rel="noopener">Team Tracker Integration in Home Assistant (HACS)</a></p><p>Benötigt Team Tracker in Home Assistant.</p><div class="grid">{entity_field('football_primary','Erstes Team')}{entity_field('football_secondary','Zweites Team (optional)', empty_label='Kein zweiter Verein', auto_select=False)}</div></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('football')}</div><div data-module-views-slot>{module_views_html('football')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('football')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>Im Overview wird Fußball automatisch ausgeblendet, wenn in den nächsten 14 Tagen kein Spiel ansteht. Dadurch verschwindet das Modul in längeren Sommer- und Winterpausen.</li><li>Ein laufendes Spiel wird immer als relevant behandelt.</li><li>Der automatische CURNT-Fußball-Screen ist nur während eines laufenden Spiels aktiv. Nach Spielende kehrt CURNT sofort zum konfigurierten Default-Modul zurück; das Endergebnis bleibt im Overview sichtbar, solange Team Tracker POST meldet.</li><li>Sind beide gewählten Teams im selben Spiel beteiligt, wird die Begegnung nur einmal dargestellt.</li></ul></div></details></section>
<section class="module-config page-section{page_classes('modules', visible=initial_module == 'warnings')}" data-page="modules" data-module="warnings"{module_hidden('warnings')}><h2>Warnungen</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3><p class="hint">{help_trigger('module-nina', 'Welche Voraussetzungen gelten?')}</p><div id="nina-list">{nina_rows}</div><button type="button" id="nina-add" class="secondary">+ Warnentität hinzufügen</button><template id="nina-template">{nina_template_row}</template></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('warnings')}</div><div data-module-views-slot>{module_views_html('warnings')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('warnings')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>NINA verwendet den gemeinsamen Benachrichtigungskanal von CURNT; es gibt keinen separaten Warnungs-Ausgabepfad.</li><li>Nur aktuell aktive NINA-Warnungen erzeugen eine Benachrichtigung. Im Overview erscheint sie im Warnbereich, im CURNT Mode als Fähnchen über dem aktuellen Modul.</li><li>Im Overview erscheint die Warnung oberhalb der normalen Inhaltsmodule und verbraucht keinen der konfigurierten Modulplätze.</li><li>Der kleine Benachrichtigungsbereich bleibt sichtbar, solange die Warnung aktiv ist. Die 5-Minuten-Grenze gilt nur für transiente Vollbild-Benachrichtigungen; eine unveränderte Warnung erzeugt keinen minütlichen Refresh nur wegen der laufenden Uhrzeit.</li></ul></div></details></section>
<section class="module-config page-section{page_classes('modules', visible=initial_module == 'printer')}" data-page="modules" data-module="printer"{module_hidden('printer')}><h2>3D-Drucker</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3>
<label>Drucker-Integration<select name="printer_provider" id="printer-provider">{printer_provider_options}</select></label>
<div data-printer-help="prusalink_direct"><p>Drucker einmal am Master einrichten. <a href="/?page=system#prusalink-system">PrusaLink konfigurieren</a></p><label>Drucker<select name="printer_native_id">{native_printer_options}</select></label></div>
<div class="provider-help" data-printer-help="prusalink"><small><b>Benötigt:</b> <a href="https://www.home-assistant.io/integrations/prusalink/" target="_blank" rel="noopener">PrusaLink Integration in Home Assistant</a></small></div>
<div class="provider-help" data-printer-help="bambu_lab"><small><b>Benötigt:</b> <a href="https://github.com/greghesp/ha-bambulab" target="_blank" rel="noopener">Bambu Lab Integration für Home Assistant (HACS)</a></small></div>
<div class="provider-help" data-printer-help="snapmaker_u1"><small><b>Benötigt:</b> <a href="https://github.com/kbaker827/ha-snapmaker-u1" target="_blank" rel="noopener">Snapmaker U1 Integration für Home Assistant (HACS)</a></small></div>
<label>Anzeigename<input name="printer_display_name" value="{html.escape(str(_get(data,'printer','display_name',default='3D-Drucker')),quote=True)}"></label><div id="printer-ha-fields"{' hidden' if printer_provider_current == "prusalink_direct" else ''}><label>Erkannter Drucker<select id="printer-integration" data-map="{printer_group_json}" data-provider-map="{printer_provider_json}" data-material-map="{printer_material_map_json}">{printer_group_options}</select><small>Wähle den passenden erkannten Drucker; die zugehörigen Entitäten werden automatisch zugeordnet.</small></label><input type="hidden" name="printer_material_entities" id="printer-material-entities" value="{html.escape(json.dumps(printer_material_entities_current, ensure_ascii=False), quote=True)}"><details><summary>Erkannte Druckerentitäten prüfen oder anpassen</summary><div class="grid">{entity_field('printer','Druckerstatus', preferred_device=printer_group_current)}{entity_field('printer_progress','Fortschritt', preferred_device=printer_group_current)}{entity_field('printer_material','Material', preferred_device=printer_group_current)}{entity_field('printer_finish','Voraussichtliches Ende', preferred_device=printer_group_current)}{entity_field('printer_nozzle_temperature','Düsentemperatur', preferred_device=printer_group_current)}{entity_field('printer_bed_temperature','Heizbetttemperatur', preferred_device=printer_group_current)}</div></details></div></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('printer')}</div><div data-module-views-slot>{module_views_html('printer')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('printer')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>Das Modul belegt nur dann einen Anzeigeplatz, wenn CURNT aus den zugeordneten Entitäten einen verwertbaren Druckerstatus bilden kann.</li><li>Prusa/PrusaLink, Bambu Lab und Snapmaker U1 werden auf dasselbe CURNT-Datenmodell abgebildet.</li><li>Der Drucker besitzt als bewusstes Sonderverhalten einen zeitgesteuerten Aktualisierungstrigger alle 5 Minuten.</li></ul></div></details></section>
<section class="module-config page-section{page_classes('modules', visible=initial_module == 'spotify')}" data-page="modules" data-module="spotify"{module_hidden('spotify')}><h2>Musik</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3><label>Quelle<select name="music_provider" id="music-provider">{music_provider_options}</select></label>
<div class="provider-help" data-music-help="spotify_direct"><p><b>{html.escape(native_status_text)}</b></p><a href="/?page=system#spotify-system">Spotify-Zugang am Master einrichten</a></div><div class="provider-help" data-music-help="spotify"><small><b>Benötigt:</b> <a href="https://www.home-assistant.io/integrations/spotify/" target="_blank" rel="noopener">Spotify Integration in Home Assistant</a></small></div><div class="provider-help" data-music-help="music_assistant"><small><b>Benötigt:</b> <a href="https://www.home-assistant.io/integrations/music_assistant/" target="_blank" rel="noopener">Music Assistant Integration in Home Assistant</a></small></div>
<div id="spotify-ha-fields"{' hidden' if music_provider_current == 'spotify_direct' else ''}>{entity_field('spotify_entity','Musik-Mediaplayer','CURNT erkennt passende Spotify- und Music-Assistant-media_player automatisch. Bei mehreren Treffern wählst du den gewünschten Player.')}</div><div id="spotify-source-wrap"><label>Wiedergabequelle für diesen CURNT<select name="spotify_source" id="spotify-source" data-map="{spotify_source_map_json}" data-current="{html.escape(spotify_source_current, quote=True)}">{spotify_source_options}</select><small>Wähle das Spotify-Wiedergabegerät für dieses CURNT oder ausdrücklich alle Räume. Music Assistant verwendet den gewählten Player selbst als Ziel.</small></label></div></div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('spotify')}</div><div data-module-views-slot>{module_views_html('spotify')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('spotify')}</div></div><details class="module-flow-explanation"><summary>Details zum Modul</summary><div class="module-behavior"><h3>So funktioniert dieses Modul</h3><ul><li>Musik wird nur angeboten, wenn der gewählte media_player tatsächlich den Zustand „playing“ meldet.</li><li>Bei Spotify muss zusätzlich die für dieses Display gewählte Wiedergabequelle passen; „Alle Räume“ hebt diese Einschränkung bewusst auf.</li><li>Ein Trackwechsel ist der bewusst eingebaute alternative Aktualisierungstrigger für dieses Modul.</li><li>Adressierbare Musikbeleuchtung folgt Cover-Palette und Fortschritt; CURNT-System- und temporäre Effekte können sie mit höherer Priorität überlagern.</li></ul></div></details></section>


<section class="module-config page-section{page_classes('modules', visible=initial_module == 'meshcoretastic')}" data-page="modules" data-module="meshcoretastic"{module_hidden('meshcoretastic')}><h2>MeshCoreTastic</h2><div class="module-flow-step"><h3>Welche Daten und Einstellungen benötigt das Modul?</h3>{meshcoretastic_config_html}</div><div class="module-flow-step"><h3>Wo soll das Modul erscheinen?</h3><div data-module-output-slot>{module_outputs_html('meshcoretastic')}</div><div data-module-views-slot>{module_views_html('meshcoretastic')}</div></div><div class="module-flow-step"><h3>Wann soll das Modul erscheinen?</h3><div data-module-conditions-slot>{module_conditions_html('meshcoretastic')}</div></div></section>


{custom_module_drawers_html}<div class="module-flow-finish"><button type="button" data-inline-module-close="1">Konfiguration schließen</button></div></div></section>

<section class="page-section{page_classes('modules')}" data-page="modules" id="custom-module"><details><summary>+ Eigenes Modul hinzufügen</summary><div class="custom-help"><h3>Eigene Module hinzufügen</h3><p>Ein CURNT-Modul beschreibt selbst, welche Home-Assistant-Werte es benötigt und welche Einstellungen angeboten werden. Importiere ein vorbereitetes CURNT-Bundle oder ZIP; CURNT prüft es vor der Installation.</p><ol><li>Bundle oder ZIP auswählen.</li><li>CURNT prüft Struktur und erlaubte Funktionen.</li><li>Modul aktivieren und benötigte Sensoren zuordnen.</li><li>Optional bis zu zehn Anzeige-Bedingungen wählen.</li><li>Das Modul über die zentrale Vorschau oben prüfen und bei Bedarf auf das E-Paper senden.</li></ol><div class="custom-actions"><a class="button secondary" href="/modules">Modulbaukasten öffnen / Modul hinzufügen</a></div></div></details></section>
<section id="display-design" class="page-section display-design-section{page_classes('display', first=True)}" data-page="display"><h2>Darstellung</h2><p class="display-design-intro">Wähle die Darstellungsart.{help_trigger('display-design', 'Was unterscheidet Overview und CURNT Mode?')}</p><div class="design-grid"><label class="design-card"><input type="radio" name="display_design" value="overview"{' checked' if display_design!='curnt' else ''}><span><b>Overview Mode</b><small>Standard: informationsreicher Aufbau mit mehreren relevanten Informationen.</small></span></label><label class="design-card"><input type="radio" name="display_design" value="curnt"{' checked' if display_design=='curnt' else ''}><span><b>CURNT Mode</b><small>Single Focus: große Sora-Typografie, starke Reduktion, keine Karten, Icons oder Rahmen.</small></span></label></div><details class="display-config-details"><summary>Konfiguration<span class="display-config-summary">Nachtmodus, Ansichten, Standardanzeige und weitere selten geänderte Optionen</span></summary><div class="display-config-body">{overview_refresh_html}<div class="display-config-block" id="curnt-default-display" data-mode-only="curnt"{mode_visibility('curnt')}><h3>CURNT Mode – Standardanzeige</h3><p class="hint">Grundansicht des CURNT Mode. {help_trigger('curnt-default', 'Wie funktioniert die Standardanzeige?')}</p><label>Standardanzeige<select name="curnt_default_module" id="curnt-default-module">{default_module_options}</select></label></div><div class="display-config-block" id="night-mode-options"><h3>Nachtmodus</h3><p class="hint centered-context-help">Pausiert die normale Modulauswahl im gewählten Zeitfenster. {help_trigger('night-mode', 'Wie funktioniert der Nachtmodus?')}</p><div class="night-standard-label">Standard (So.–Do.-Nacht)</div><div class="grid"><label>Von<input type="time" name="night_start" value="{html.escape(str(_get(data,'display','night_start',default='00:00')),quote=True)}"></label><label>Bis<input type="time" name="night_end" value="{html.escape(str(_get(data,'display','night_end',default=DEFAULT_NIGHT_END)),quote=True)}"></label></div><div class="night-weekend-row"><span class="night-weekend-label">Fr.- und Sa.-Nacht (optional)</span><label>Von<input type="time" name="night_weekend_start" value="{html.escape(str(_get(data,'display','night_weekend_start',default='')),quote=True)}"></label><label>Bis<input type="time" name="night_weekend_end" value="{html.escape(str(_get(data,'display','night_weekend_end',default='')),quote=True)}"></label></div><small>Beide Wochenendfelder leer: Standard für alle Nächte. Freitag- und Samstagnacht umfassen auch den folgenden Morgen.</small><label>Anzeigetext<textarea name="night_text" rows="2" placeholder="Ich schlafe.">{html.escape(str(_get(data,'display','night_text',default='Ich schlafe.')))}</textarea></label><label class="module-card" data-requires-lighting="1"><input type="checkbox" name="leds_disabled_in_night_mode"{" checked" if bool(_get(data,'display','leds_disabled_in_night_mode',default=False)) else ""}><span><b>LEDs während Nachtmodus deaktivieren</b><small>Schaltet die normale CURNT-Beleuchtung im Nachtmodus vollständig aus. Grundlicht, Spotify-/Modullicht und temporäres Touch-Licht bleiben bis zum Ende des Nachtmodus aus; Hardwaretests bleiben möglich.</small></span></label></div><div class="display-config-block"><h3>Ansichten</h3><p class="hint centered-context-help">Zeitliche Overview-Bereiche. {help_trigger('views', 'Wie funktionieren die Overview-Ansichten?')}</p><div class="view-container-list">
<fieldset class="view-container-card"><legend>Morgenreport</legend><input type="hidden" name="view_morning_present" value="1"><label class="check"><input type="checkbox" name="view_morning_enabled" data-view-toggle="morning"{" checked" if morning_view["enabled"] else ""}> Morgenreport verwenden</label><div class="grid" data-view-config="morning"{"" if morning_view["enabled"] else " hidden"}><label>Werktags von<input type="time" name="weekday_morning_start" value="{html.escape(str(report_schedule['weekday_morning_start']))}"></label><label>Werktags bis<input type="time" name="weekday_morning_end" value="{html.escape(str(report_schedule['weekday_morning_end']))}"></label><label>Wochenende von<input type="time" name="weekend_morning_start" value="{html.escape(str(report_schedule['weekend_morning_start']))}"></label><label>Wochenende bis<input type="time" name="weekend_morning_end" value="{html.escape(str(report_schedule['weekend_morning_end']))}"></label><label>Priorität<input type="number" min="1" max="100" name="view_morning_priority" value="{morning_view['priority']}"></label><label>Maximal sichtbare Module<input type="number" min="1" max="6" name="view_morning_max" value="{morning_view['max']}"></label></div></fieldset>
<fieldset class="view-container-card"><legend>Tagesansicht</legend><input type="hidden" name="view_day_present" value="1"><label class="check"><input type="checkbox" name="view_day_enabled" data-view-toggle="day"{" checked" if day_view["enabled"] else ""}> Tagesansicht verwenden</label><div class="grid" data-view-config="day"{"" if day_view["enabled"] else " hidden"}><label>Priorität<input type="number" min="1" max="100" name="view_day_priority" value="{day_view['priority']}"></label><label>Maximal sichtbare Module<input type="number" min="1" max="6" name="view_day_max" value="{day_view['max']}"></label><label class="check grid-full-option"><input type="checkbox" name="view_day_show_time"{" checked" if day_view["show_time"] else ""}> Uhrzeit anzeigen</label></div><small>Die Tagesansicht hat kein eigenes Zeitfenster und füllt die Zeit außerhalb von Morgen- und Abendreport. Das Datum bleibt immer sichtbar. Benachrichtigungen bleiben davon unabhängig.</small></fieldset>
<fieldset class="view-container-card"><legend>Abendreport</legend><input type="hidden" name="view_evening_present" value="1"><label class="check"><input type="checkbox" name="view_evening_enabled" data-view-toggle="evening"{" checked" if evening_view["enabled"] else ""}> Abendreport verwenden</label><div class="grid" data-view-config="evening"{"" if evening_view["enabled"] else " hidden"}><label>Von<input type="time" name="evening_start" value="{html.escape(str(report_schedule['evening_start']))}"></label><label>Bis<input type="time" name="evening_end" value="{html.escape(str(report_schedule['evening_end']))}"></label><label>Priorität<input type="number" min="1" max="100" name="view_evening_priority" value="{evening_view['priority']}"></label><label>Maximal sichtbare Module<input type="number" min="1" max="6" name="view_evening_max" value="{evening_view['max']}"></label></div></fieldset>
</div><p class="hint">CURNT Mode verwendet intern einen immer verfügbaren Single-Focus-Container und benötigt keine dieser Ansichten.</p></div></div></details></section><section class="page-section{page_classes('display')}" data-page="display" id="display-preview"><div class="preview-heading"><h2>Vorschau</h2>{help_trigger('display-preview', 'Wie funktioniert die Vorschau?')}</div><div class="preview-content">
<p class="hint preview-config-links" data-mode-only="curnt"{mode_visibility('curnt')}><button type="button" class="link-button" data-open-config-target="curnt-default-display">Standardanzeige ändern</button></p>
<div class="preview-toolbar{" single-control" if display_design=="curnt" else ""}"><label id="preview-view-field"{mode_visibility("overview")}>Ansicht<select id="preview-view" name="preview_view" data-preview-only><option value="morning">Morgenreport</option><option value="day" selected>Tagesansicht</option><option value="evening">Abendreport</option></select></label><label>Vorschau für<select id="preview-module" name="preview_module" data-preview-only><option value="">Aktuelle Anzeige</option>{''.join(f'<option value="{html.escape(mid,quote=True)}">{html.escape(label)}</option>' for mid,label,_ in MODULES)}{''.join(f'<option value="custom_module:{html.escape(item.id,quote=True)}">{html.escape(item.name)}</option>' for item in custom_manifests)}</select></label></div>
<div class="preview-stage"><div class="preview-device-frame" aria-label="CURNT Displayrahmen"><svg class="preview-device-sketch" viewBox="0 0 366 574" preserveAspectRatio="none" aria-hidden="true"><path d="M3 5 L361 3 L363 570 L4 572 Z"/><path class="pencil-light" d="M5 3 L363 6 L360 572 L2 569 Z"/><path class="pencil-faint" d="M9 8 L357 7 M359 10 L358 566 M355 568 L8 567 M7 564 L8 11"/><path d="M24 27 L341 25 L342 549 L25 551 Z"/><path class="pencil-light" d="M27 24 L339 28 L340 547 L23 548 Z"/><path class="pencil-faint" d="M30 30 L336 29 M337 31 L338 544 M334 546 L29 546"/></svg><div class="screen-preview" id="screen-preview" data-overview-src="{html.escape(overview_preview_uri, quote=True)}" data-curnt-src="{html.escape(curnt_preview_uri, quote=True)}" data-mode="{display_design}">{preview_initial_html}</div></div></div>
<div class="preview-actions"><button type="button" id="preview-refresh">Vorschau aktualisieren</button><button type="button" id="preview-epaper-open">Auf E-Paper anzeigen</button><button type="submit" form="display-config-form" formmethod="post" formaction="/test" name="test_action" value="preview_current" id="preview-epaper-submit" hidden>Auf E-Paper anzeigen</button><button type="submit" form="display-config-form" formmethod="post" formaction="/test" name="test_action" value="normal_display" class="secondary">Aktuelle Anzeige wiederherstellen</button></div><div class="curnt-modal-backdrop" id="preview-epaper-modal" hidden><div class="curnt-modal" role="dialog" aria-modal="true" aria-labelledby="preview-epaper-title"><h3 id="preview-epaper-title">Vorschau wirklich an E-Ink senden?</h3><p>Die manuelle Vorschau wird sofort an das gewählte E-Ink-Display gesendet und übersteuert dafür temporär die normale Refresh-Schutzlogik. Sie ist zum gezielten Testen gedacht; häufige manuelle Aktualisierungen können zusätzliche Refreshes und Ghosting verursachen.</p><div class="curnt-modal-actions"><button type="button" class="secondary" id="preview-epaper-cancel">Abbrechen</button><button type="button" id="preview-epaper-confirm">Trotzdem senden</button></div></div></div>
<div class="preview-status-block"><p class="hint" id="preview-load-hint"></p>{(f'<p class="hint preview-status">Datenstand der Modulerkennung: {html.escape(cache_time)} · <button type="submit" form="display-config-form" formmethod="post" formaction="/reload" class="link-button">Home-Assistant-Daten neu einlesen</button></p>' if _ha_enabled else '')}</div></div></section><section id="display-presentation" class="page-section{page_classes('display')}" data-page="display"><div id="module-priority-details"><h2>Verhalten und Prioritäten</h2><p class="hint">Steuert Reihenfolge, automatische Anzeige und Aktualisierung. Die Inhalte der Module stellst du direkt im jeweiligen Modul ein.</p><div class="priority-list">{module_priorities}</div><div class="technical-refresh-heading"><div><h3>Aktualisierung</h3><p class="hint">Legt fest, wann Module regulär neu geprüft werden. Ereignisse dürfen früher neu bewerten; Displaygrenzen und Bildvergleich bleiben wirksam.</p></div>{help_trigger('refresh', 'Wie funktioniert die technische Aktualisierung?')}</div><div class="priority-list refresh-list">{module_refresh_rows}</div></div></section><section id="controls" class="page-section controls-intro{page_classes('buttons', first=True)}" data-page="buttons"><p class="hint">Hier legst du fest, was die von diesem CURNT gemeldeten Tasten auslösen.</p><div class="context-help-row">{help_trigger('buttons', 'Wie funktionieren Tastenaktionen?')}</div><h2>Tasten</h2><p id="touch-flow-state" class="hint" aria-live="polite"></p><p id="touch-flow-empty" class="hint"{"" if touch_count==0 else " hidden"}>Dieses CURNT meldet keine Tasten. Sobald Tasten für dieses Gerät eingerichtet und gemeldet sind, erscheinen hier ihre Aktionen. Es werden keine Tasten anderer Geräte übernommen.</p><div id="curnt-mode-options" data-touch-count="{touch_count}"{" hidden" if touch_count==0 or display_design!="curnt" else ""}><label class="module-card temporary-touch-lighting"><input type="checkbox" name="curnt_temporary_screen_lighting"{" checked" if curnt_temporary_screen_lighting else ""}><span><b>Beleuchtung bei temporären Tastenansichten</b><small>Schaltet während einer per Taste geöffneten 60-Sekunden-Ansicht weißes Licht mit 60 % Sollhelligkeit ein. Der lokale Stromlimiter bleibt aktiv.</small></span></label></div><div id="touch-options"><p class="hint">Die Tasten werden vom ausgewählten CURNT selbst gemeldet. CURNT konfiguriert nur ihre Aktionen; GPIO und elektrische Eigenschaften bleiben Node-Wahrheit.</p>{generic_buttons_html}</div></section>
<section id="wifi" class="page-section{page_classes('buttons')}" data-page="buttons"><h2>WLAN-QR-Code</h2><p>Lokaler WLAN-QR-Code für temporäre Anzeige. {help_trigger('wifi-qr', 'Wie funktioniert der WLAN-QR-Code?')}</p><label class="module-card"><input type="checkbox" name="wifi_qr_enabled" data-module-toggle="wifi_qr"{' checked' if bool(wifi_data.get('enabled',False)) else ''}><span><b>WLAN-QR-Code verwenden</b><small>SSID und Passwort bleiben in der privaten Konfiguration.</small></span></label><div class="module-config" id="wifi-qr-config"{"" if bool(wifi_data.get("enabled",False)) else " hidden"}><div class="grid"><label>WLAN-Name (SSID)<input name="wifi_ssid" value="{html.escape(str(wifi_data.get('ssid','')),quote=True)}" autocomplete="off"><small>Der sichtbare Name deines WLANs.</small></label><label>Verschlüsselung<select name="wifi_security"><option value="WPA"{" selected" if str(wifi_data.get("security","WPA"))=="WPA" else ""}>WPA/WPA2/WPA3</option><option value="WEP"{" selected" if str(wifi_data.get("security","WPA"))=="WEP" else ""}>WEP</option><option value="OPEN"{" selected" if str(wifi_data.get("security","WPA"))=="OPEN" else ""}>Offenes WLAN</option></select></label><label id="wifi-password-field"{" hidden" if str(wifi_data.get("security","WPA"))=="OPEN" else ""}>WLAN-Passwort<input type="password" name="wifi_password" value="" autocomplete="new-password" placeholder="Leer lassen, um das gespeicherte Passwort zu behalten"><small>Das gespeicherte Passwort wird niemals im Browser angezeigt.</small></label><label>Anzeigedauer<select name="wifi_visibility_seconds"><option value="180"{" selected" if int(wifi_data.get("visibility_seconds",180))==180 else ""}>3 Minuten</option><option value="300"{" selected" if int(wifi_data.get("visibility_seconds",180))==300 else ""}>5 Minuten</option></select><small>Danach kehrt CURNT beim nächsten regulären Aktualisierungslauf automatisch zur normalen Ansicht zurück.</small></label></div><label class="module-card"><input type="checkbox" name="wifi_hidden"{' checked' if bool(wifi_data.get('hidden',False)) else ''}><span><b>Verstecktes WLAN</b><small>Nur aktivieren, wenn die SSID nicht ausgestrahlt wird.</small></span></label><button formaction="/test" name="test_action" value="wifi_qr">QR-Code auf dem Display testen</button></div></section></form>{action_bar_html}{device_preferences_html}
</div></main></div></div>{help_drawer_html}{condition_catalog_html}{PAGE_LOADER_SCRIPT}<script>{render_client_script(str(_get(data,"local","language",default="de")))}</script><script>
(()=>{{const form=document.getElementById('web-light-form');if(!form)return;const toggle=document.getElementById('web-light-toggle'),on=document.getElementById('web-light-on'),range=document.getElementById('web-light-range'),value=document.getElementById('web-light-value'),status=document.getElementById('web-light-status');let timer=null,busy=0;const labels=()=>{{const active=on.value==='1';toggle.textContent=active?uiText('Licht ausschalten','Turn off light'):uiText('Licht einschalten','Turn on light');toggle.setAttribute('aria-pressed',String(active));value.textContent=range.value+' %';}};const send=()=>{{const request=++busy;status.textContent=uiText('Wird übernommen …','Applying …');fetch('/lighting/control',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body:new URLSearchParams(new FormData(form))}}).then(r=>r.json().then(x=>{{if(!r.ok||!x.ok)throw new Error(x.error||uiText('Steuerung fehlgeschlagen','Control failed'));if(request===busy)status.textContent=uiText('Übernommen.','Applied.');}})).catch(e=>{{if(request===busy)status.textContent=e.message;}});}};toggle.addEventListener('click',()=>{{on.value=on.value==='1'?'0':'1';labels();send();}});range.addEventListener('input',()=>{{on.value='1';labels();clearTimeout(timer);timer=setTimeout(send,180);}});labels();}})();
(()=>{{const select=document.getElementById('meshcore-companion'),btn=document.getElementById('meshcore-load-channels'),list=document.getElementById('meshcore-channel-list'),status=document.getElementById('meshcore-channel-status'),csrf='{csrf_token}';const syncLight=root=>{{const scope=root||document,boxes=[];if(scope.matches&&scope.matches('[data-meshcore-light]'))boxes.push(scope);scope.querySelectorAll('[data-meshcore-light]').forEach(box=>boxes.push(box));boxes.forEach(box=>{{const details=box.querySelector('[data-meshcore-light-details]'),effect=box.querySelector('[data-meshcore-light-effect]'),toggle=box.querySelector('[data-meshcore-light-toggle]'),enabled=!!toggle?.checked,peak=(effect?.value||'pulse')==='peak';if(details){{details.classList.toggle('is-open',enabled);details.hidden=!enabled;details.classList.toggle('is-peak',peak);details.querySelectorAll('[data-meshcore-light-duration]').forEach(el=>el.hidden=peak);const ph=details.querySelector('[data-meshcore-peak-hint]'),uh=details.querySelector('[data-meshcore-pulse-hint]');if(ph)ph.hidden=!peak;if(uh)uh.hidden=peak;}}}});}};document.addEventListener('change',e=>{{if(e.target.matches('[data-meshcore-light-toggle],[data-meshcore-light-effect]'))syncLight(e.target.closest('[data-meshcore-light]'));}});syncLight(document);if(!select||!btn||!list)return;btn.addEventListener('click',()=>{{if(!select.value){{status.textContent=uiText('Bitte zuerst einen Companion auswählen.','Select a companion first.');return;}}btn.disabled=true;status.textContent=uiText('Channels werden geladen …','Loading channels …');fetch('/meshcore/channels',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body:new URLSearchParams({{csrf_token:csrf,companion_id:select.value}})}}).then(r=>r.json().then(x=>{{if(!r.ok||!x.ok)throw new Error(x.error||uiText('Channels konnten nicht geladen werden.','Could not load channels.'));return x;}})).then(x=>{{const selected=new Set(Array.from(list.querySelectorAll('input[name="meshcore_channel_id"]:checked')).map(i=>i.value));list.innerHTML='';if(!x.channels.length)list.innerHTML='<p class="hint">'+uiText('Auf diesem Companion wurden keine Channels gefunden.','No channels found on this companion.')+'</p>';x.channels.forEach(c=>{{const id=String(c.id),suffix='channel_'+id;const card=document.createElement('div');card.className='module-card meshcore-source-card';card.innerHTML='<div class="meshcore-source-head"><label><input type="checkbox" name="meshcore_channel_id" value="'+id+'"'+(selected.has(id)?' checked':'')+'> <b></b></label><small>Slot '+String(c.index??'?')+'</small></div><div class="meshcore-light-settings" data-meshcore-light><label class="meshcore-light-toggle"><input type="checkbox" data-meshcore-light-toggle name="meshcore_light_enabled__'+suffix+'"> <b>'+uiText('Beleuchtung','Lighting')+'</b></label><div class="meshcore-light-details" data-meshcore-light-details><div class="grid"><label>'+uiText('Effekt','Effect')+'<select data-meshcore-light-effect name="meshcore_light_effect__'+suffix+'"><option value="pulse" selected>'+uiText('Pulsieren','Pulse')+'</option><option value="peak">'+uiText('Peak – 80 % → aus','Peak – 80% → off')+'</option></select></label><label>'+uiText('Farbe','Color')+'<select name="meshcore_light_color__'+suffix+'"><option value="red">'+uiText('Rot','Red')+'</option><option value="green">'+uiText('Grün','Green')+'</option><option value="blue">'+uiText('Blau','Blue')+'</option><option value="yellow">'+uiText('Gelb','Yellow')+'</option><option value="white" selected>'+uiText('Weiß','White')+'</option><option value="purple">'+uiText('Lila','Purple')+'</option><option value="cyan">'+uiText('Türkis','Cyan')+'</option></select></label><label>'+uiText('Prio','Priority')+'<input type="number" min="0" max="100" name="meshcore_light_priority__'+suffix+'" value="0"></label><label data-meshcore-light-duration>'+uiText('Overview-Leuchtdauer (s)','Overview lighting duration (s)')+'<input type="number" min="1" max="3600" name="meshcore_light_overview_seconds__'+suffix+'" value="60"></label><label data-meshcore-light-duration>'+uiText('CURNT-Mode-Leuchtdauer (s)','CURNT Mode lighting duration (s)')+'<input type="number" min="1" max="3600" name="meshcore_light_curnt_seconds__'+suffix+'" value="60"></label></div><small data-meshcore-peak-hint>'+uiText('Peak startet sofort mit 80 % und fadet innerhalb einer Sekunde vollständig aus.','Peak starts immediately at 80% and fades out completely within one second.')+'</small></div></div>';{{const n=String(c.name||('Channel '+id));card.querySelector('b').textContent=n.startsWith('#')?n:'#'+n;}}list.append(card);}});syncLight(list);status.textContent=x.channels.length?x.channels.length+uiText(' Channel(s) geladen. Jetzt auswählen und einmal speichern.',' channel(s) loaded. Select channels and save once.'):uiText('Keine Channels gefunden.','No channels found.');}}).catch(e=>status.textContent=e.message||uiText('Channels konnten nicht geladen werden. Prüfe, ob der Companion eingeschaltet und in Bluetooth-Reichweite ist.','Could not load channels. Check that the companion is powered on and within Bluetooth range.')).finally(()=>btn.disabled=false);}});}})();
(()=>{{const scan=document.getElementById('bluetooth-scan');if(!scan)return;const enable=document.getElementById('bluetooth-enable'),status=document.getElementById('bluetooth-status'),results=document.getElementById('bluetooth-scan-results'),csrf='{csrf_token}';const post=(url,data)=>fetch(url,{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body:new URLSearchParams(Object.assign({{csrf_token:csrf}},data))}}).then(r=>r.json().then(x=>{{if(!r.ok||!x.ok)throw new Error(x.error||uiText('Bluetooth-Aktion fehlgeschlagen','Bluetooth action failed'));return x;}}));if(enable)enable.addEventListener('click',()=>{{enable.disabled=true;status.textContent=uiText('Bluetooth wird aktiviert …','Enabling Bluetooth …');post('/bluetooth/enable',{{}}).then(()=>location.reload()).catch(e=>{{status.textContent=e.message;enable.disabled=false;}});}});scan.addEventListener('click',()=>{{scan.disabled=true;status.textContent=uiText('Bluetooth-Geräte in der Nähe werden gesucht …','Searching for nearby Bluetooth devices …');results.innerHTML='';post('/bluetooth/scan',{{}}).then(x=>{{status.textContent=x.devices.length?x.devices.length+uiText(' Gerät(e) gefunden.',' device(s) found.'):uiText('Scan abgeschlossen: keine Geräte gefunden.','Scan complete: no devices found.');x.devices.forEach(d=>{{const row=document.createElement('div');row.className='companion-row';const copy=document.createElement('span'),b=document.createElement('b'),small=document.createElement('small'),actions=document.createElement('span'),pin=document.createElement('input'),btn=document.createElement('button');b.textContent=d.name||uiText('Unbekanntes Bluetooth-Gerät','Unknown Bluetooth device');small.textContent=d.address+(d.protocol==='meshcore'?' · MeshCore':'')+(Number.isInteger(d.rssi)?' · '+d.rssi+' dBm':'')+(d.paired?uiText(' · gekoppelt',' · paired'):'');copy.append(b,small);pin.type='password';pin.inputMode='numeric';pin.autocomplete='off';pin.placeholder='Bluetooth-PIN';pin.value=d.paired?'':'123456';pin.maxLength=16;pin.setAttribute('aria-label',uiText('Bluetooth-PIN für ','Bluetooth PIN for ')+(d.name||d.address));pin.style.width='9rem';if(d.paired)pin.hidden=true;btn.type='button';btn.className='secondary';btn.textContent=d.paired?uiText('Neu verbinden','Reconnect'):uiText('Koppeln','Pair');btn.onclick=()=>{{btn.disabled=true;pin.disabled=true;status.textContent=d.paired?uiText('Verbindung wird hergestellt …','Connecting …'):uiText('Bluetooth-Companion wird gekoppelt …','Pairing Bluetooth companion …');post('/bluetooth/connect',{{address:d.address,name:d.name||'',pin:d.paired?'':pin.value}}).then(()=>location.reload()).catch(e=>{{status.textContent=e.message;btn.disabled=false;pin.disabled=false;}})}};actions.append(pin,btn);row.append(copy,actions);results.append(row);}})}}).catch(e=>status.textContent=e.message).finally(()=>scan.disabled=false);}});document.querySelectorAll('[data-bluetooth-disconnect]').forEach(btn=>btn.addEventListener('click',()=>{{const row=btn.closest('[data-companion-id]');btn.disabled=true;post('/bluetooth/disconnect',{{companion_id:row.dataset.companionId}}).then(()=>location.reload()).catch(e=>{{status.textContent=e.message;btn.disabled=false;}});}}));document.querySelectorAll('[data-bluetooth-reconnect]').forEach(btn=>btn.addEventListener('click',()=>{{const row=btn.closest('[data-companion-id]');btn.disabled=true;post('/bluetooth/reconnect',{{companion_id:row.dataset.companionId}}).then(()=>location.reload()).catch(e=>{{status.textContent=e.message;btn.disabled=false;}});}}));document.querySelectorAll('[data-bluetooth-remove]').forEach(btn=>btn.addEventListener('click',()=>{{const row=btn.closest('[data-companion-id]');btn.disabled=true;post('/bluetooth/remove',{{companion_id:row.dataset.companionId}}).then(()=>location.reload()).catch(e=>{{status.textContent=e.message;btn.disabled=false;}});}}));}})();

{mesh_app_js if active_page == "apps" else ""}\n</script>'''

    # CURNT Flow: changing the selected device must not silently discard edits.
    # Keep the existing connected device nodes; do not add a second selector.
    # Only user edits to editable configuration fields arm this guard.  Dynamic
    # visibility updates never count as edits and hidden values are untouched.
    device_switch_guard = r"""<script>
(()=>{
  const nodes=document.querySelectorAll('.device-tabs a.device-tab');
  if(!nodes.length)return;
  const originals=new WeakMap();
  const read=el=>el.type==='checkbox'||el.type==='radio'?el.checked:
    el.tagName==='SELECT'&&el.multiple?Array.from(el.selectedOptions,x=>x.value).join('\u0000'):el.value;
  const eligible=el=>el.matches('input,select,textarea')&&!el.disabled&&
    !['hidden','submit','button','reset','file'].includes(el.type)&&
    !['csrf_token','save_scope'].includes(el.name);
  document.querySelectorAll('form input,form select,form textarea').forEach(el=>{
    if(eligible(el))originals.set(el,read(el));
  });
  const changed=()=>Array.from(document.querySelectorAll('form input,form select,form textarea'))
    .some(el=>eligible(el)&&originals.has(el)&&read(el)!==originals.get(el));
  let submitting=false;
  document.addEventListener('submit',event=>{const target=(event.submitter?.getAttribute('formtarget')||event.target.getAttribute('target')||'_self').toLowerCase();if(['_self','_parent','_top'].includes(target))submitting=true;},true);
  nodes.forEach(node=>node.addEventListener('click',event=>{
    if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    if(!submitting&&changed()&&!window.confirm('Ungespeicherte Änderungen verwerfen und CURNT wechseln?')){
      event.preventDefault();
    }
  }));
})();
</script>"""
    explicit_navigation = r"""<script>
(()=>{
  const nav=document.querySelector('.primary-nav');
  if(!nav)return;
  nav.addEventListener('click',event=>{
    const anchor=event.target.closest('a[href]');
    if(!anchor||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    const target=new URL(anchor.href,location.href);
    if(target.origin!==location.origin||!['/','/diagnostics'].includes(target.pathname))return;
    const page=target.pathname==='/diagnostics'?'diagnostics':target.searchParams.get('page');
    // Badgeware pages are direct links, not Gen2 node-start preferences.
    if((target.searchParams.get('device')||'').startsWith('badgeware-'))return;
    // Record only explicit primary navigation clicks.
    if(!page||!['start','display','modules','buttons','apps','device','system','diagnostics'].includes(page))return;
    event.preventDefault();
    const form=document.createElement('form');form.method='POST';form.action='/device-nav/select';form.hidden=true;
    const fields={csrf_token:document.querySelector('input[name="csrf_token"]')?.value||'',
      device:target.searchParams.get('device')||'',page};
    Object.entries(fields).forEach(([key,value])=>{
      const input=document.createElement('input');input.type='hidden';input.name=key;input.value=value;form.append(input);
    });
    document.body.append(form);form.submit();
  });
})();
</script>"""
    # CSS-only anchor geometry; no JavaScript renderer or SVG.
    bridge_markup = ('<div class="curnt-css-bridge' + (' has-tabs' if frame_tabs_html else '') + '" aria-hidden="true">'
        '<div class="flow-elbow device-to-page"><i class="from"></i><i class="across"></i><i class="to"></i></div>'
        '<div class="flow-elbow page-to-tab"><i class="from"></i><i class="across"></i><i class="to"></i></div>'
        '<i class="page-to-frame"></i></div>')
    return document + bridge_markup + device_switch_guard + explicit_navigation + '</body></html>'
