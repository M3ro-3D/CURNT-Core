from __future__ import annotations
import re
from curnt.web_help import help_trigger
from curnt import web_setup as _ws
from curnt.web_node_hardware import render_refresh_policy, render_full_refresh_driver, REFRESH_POLICY_CSS
from curnt.features import home_assistant_enabled
from curnt.web_loading import PAGE_LOADER_BOOT_SCRIPT, PAGE_LOADER_CSS, PAGE_LOADER_HTML, PAGE_LOADER_SCRIPT, render_action_bar, render_flash_message
CONFIG_PATH, DiscoveryResult, MODULES = _ws.CONFIG_PATH, _ws.DiscoveryResult, _ws.MODULES
MODULE_REGISTRY_PATH = _ws.MODULE_REGISTRY_PATH
ModuleRegistry, Path = _ws.ModuleRegistry, _ws.Path
from curnt.web_context import device_context, devices as web_devices, display_label, store_for
from curnt.gen2.liveness import OFFLINE_AFTER_SECONDS
from curnt.gen2.capabilities import NodeCapabilities
from curnt.web_multi import active_pairing_window
from curnt.module_policy import module_conditions, refresh_minutes as module_refresh_minutes, refresh_triggers as module_refresh_triggers
from curnt.presentation_runtime import module_manager_for_config
from curnt.module_sdk.renderer import custom_module_visibility
from curnt.hardware.platform import supports_local_pi_hardware
REFRESH_TRIGGER_LABELS, SETUP_STEPS, SORA_CSS = _ws.REFRESH_TRIGGER_LABELS, _ws.SETUP_STEPS, _ws.SORA_CSS
SystemProbe, time, TransportSetupAnalysis = _ws.SystemProbe, _ws.time, _ws.TransportSetupAnalysis
VERSION, WEATHER_FIELDS = _ws.VERSION, _ws.WEATHER_FIELDS
_best_matching_group, _browser_display_preview, _get = _ws._best_matching_group, _ws._browser_display_preview, _ws._get
_integration_groups, _stored_nina_entities = _ws._integration_groups, _ws._stored_nina_entities
available_timezones, html, json = _ws.available_timezones, _ws.html, _ws.json
load_module_configs, load_setup_state = _ws.load_module_configs, _ws.load_setup_state
read_private, urllib = _ws.read_private, _ws.urllib
TIMEZONES = tuple(sorted(available_timezones()))
TIMEZONE_SET = frozenset(TIMEZONES)

def _render_master_shell(*, active_page: str, body_html: str, data: dict, username: str, csrf_token: str,
                         current_device_id: str, extra_css: str = "", extra_script: str = "") -> str:
    """Render auxiliary master content inside the one canonical application shell."""
    from curnt.web_setup_view_impl import render_page as render_main_page
    return render_main_page(message="", entities=[], data=data, csrf_token=csrf_token,
                            username=username, active_page=active_page,
                            current_device_id=current_device_id, auxiliary_body=body_html,
                            auxiliary_css=extra_css, auxiliary_script=extra_script)



def render_restarting(return_page: str = "start", current_device_id: str = "") -> str:
    safe_page = return_page if return_page in {"start", "display", "hardware", "buttons", "system", "device", "multi", "diagnostics", "modules", "module_builder", "apps", "integrations"} else "start"
    device_query = ("?device=" + urllib.parse.quote(current_device_id, safe="")) if current_device_id else ""
    if safe_page == "diagnostics":
        target = "/diagnostics" + device_query
    elif safe_page == "module_builder":
        target = "/modules" + device_query
    else:
        query = "page=" + urllib.parse.quote(safe_page)
        if current_device_id:
            query += "&device=" + urllib.parse.quote(current_device_id, safe="")
        target = "/?" + query
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT</title><link rel="icon" href="/favicon.png" type="image/png"><style>{SORA_CSS}body{{margin:0;background:#f7f7f3;color:#0c0c0b;font-family:Sora,system-ui,sans-serif;min-height:100vh;display:grid;place-items:center}}main{{text-align:center}}h1{{font-size:72px;margin:0}}p{{font-size:30px;font-weight:600}}</style></head><body><main><h1>CURNT.</h1><p>STARTET NEU …</p></main><script>const target={json.dumps(target)};async function ping(){{try{{const r=await fetch('/api/apply-status?ts='+Date.now(),{{cache:'no-store'}});if(r.ok){{const s=await r.json();if(!s.pending){{location.replace(target);return;}}}}else if(r.status===404){{const h=await fetch('/health?restart='+Date.now(),{{cache:'no-store'}});if(h.ok){{location.replace(target);return;}}}}}}catch(e){{}}setTimeout(ping,1000)}}setTimeout(ping,600)</script></body></html>"""
def _module_rules_html(data: dict) -> str:
    """Render all installed/configured module rules from effective configuration."""
    modules = dict(data.get("modules", {}) or {})
    label_map = {module_id: label for module_id, label, _ in MODULES}
    rows: list[tuple[str, str, str, str, str, str]] = []

    def add(module: str, rule: str, value: object, effect: str, source: str = "Konfiguration", exceptions: str = "keine") -> None:
        rows.append((module, rule, str(value), effect, source, exceptions))

    # Every built-in module reports the common scheduler/runtime rules. The
    # Generation-2 playlist is the priority truth; diagnostics show its visible
    # rank instead of resurrecting obsolete numeric priority fields.
    custom_manifests = ModuleRegistry(MODULE_REGISTRY_PATH).list()
    priority_allowed = [module_id for module_id, _, _ in MODULES if module_id != "warnings"] + [item.id for item in custom_manifests]
    from curnt.modules.layout import curnt_module_order
    priority_order = curnt_module_order(data, priority_allowed)
    manager = module_manager_for_config(data)
    for module_id, label, _ in MODULES:
        cfg = dict(modules.get(module_id, {}) or {})
        registered = manager.get(module_id)
        active = bool(registered.settings.enabled) if registered is not None else bool(cfg.get("enabled", False))
        add(label, "Aktiviert", "Ja" if active else "Nein",
            "Modul nimmt an Auswahl und Rendering teil" if active else "Modul wird nicht angezeigt")
        if module_id == "warnings":
            add(label, "Reihenfolge", "1 (fest)", "Warnungen besitzen feste Systempriorität")
        elif module_id in priority_order:
            add(label, "Reihenfolge", priority_order.index(module_id) + 2, "Position in der sichtbaren Modul-Playlist")
        visibility = cfg.get("visibility", ["morning", "day", "evening"])
        add(label, "Sichtbar in", ", ".join(str(x) for x in visibility) if visibility else "keiner Ansicht", "Begrenzt die Overview-Zeitfenster")
        visibility_seconds = int(registered.settings.visibility_seconds) if registered is not None else int(cfg.get("visibility_seconds", 30) or 30)
        visibility_source = "Konfiguration" if "visibility_seconds" in cfg else "CURNT-Standard"
        add(label, "Sichtbarkeitsdauer", f"{visibility_seconds} s", "Mindestdauer einer gewählten Anzeige", visibility_source)
        interval_source = "Konfiguration" if "refresh_minutes" in cfg else ("CURNT-Standard" if module_id == "printer" else "Konfiguration")
        add(label, "Prüfintervall", f"{module_refresh_minutes(data, module_id, 5)} Min.", "Reguläres Daten-/Auswahlintervall", interval_source, "E-Paper schreibt nur bei sichtbarer Änderung")
        triggers = list(module_refresh_triggers(data, module_id))
        trigger_source = "Konfiguration" if "refresh_triggers" in cfg else ("CURNT-Standard" if triggers else "Konfiguration")
        add(label, "Refresh-Trigger", ", ".join(triggers) if triggers else "keine", "Kann eine vorgezogene Modulprüfung auslösen", trigger_source)
        conditions = list(module_conditions(data, module_id))
        add(label, "Bedingungen", len(conditions), "Zusätzliche Home-Assistant-Bedingungen vor der Anzeige", "Konfiguration", str(cfg.get("condition_logic", "and")).upper() if conditions else "keine")

    # Installed declarative/community modules live outside [modules]. They still
    # belong in diagnostics, even when disabled or not configured yet.
    try:
        custom_cfg = load_module_configs(data)
        for manifest in custom_manifests:
            cfg = dict(custom_cfg.get(manifest.id, {}) or {})
            label = manifest.name or manifest.id
            add(label, "Installiert", manifest.version, "Zusatzmodul ist im lokalen Modul-Registry vorhanden", "Modulmanifest")
            add(label, "Aktiviert", "Ja" if bool(cfg.get("enabled", False)) else "Nein", "Steuert Teilnahme an Auswahl und Rendering")
            add(label, "Reihenfolge", priority_order.index(manifest.id) + 2 if manifest.id in priority_order else "–", "Position in der sichtbaren Modul-Playlist")
            effective_visibility = custom_module_visibility(manifest, cfg)
            add(label, "Sichtbarkeit", ", ".join(effective_visibility) if effective_visibility else "keiner Ansicht", "Konfigurierte Overview-Ansichten", "Konfiguration" if "visibility" in cfg else "CURNT-Standard")
            add(label, "Prüfintervall", f"{int(cfg.get('refresh_minutes', 5) or 5)} Min.", "Reguläres Prüfintervall")
            triggers = [str(x) for x in cfg.get("refresh_triggers", []) if str(x).strip()]
            add(label, "Refresh-Trigger", ", ".join(triggers) if triggers else "keine", "Zusätzliche Status-Trigger")
    except Exception as error:
        add("Zusatzmodule", "Diagnose", "nicht lesbar", "Registry konnte nicht vollständig ausgewertet werden", "Runtime", str(error)[:160])

    ventilation = dict(data.get("ventilation", {}) or {})
    curnt_mode = dict(data.get("curnt_mode", {}) or {})
    add("Wetter", "Regenfenster Start", "≥ 60 %", "Startet ein neues Regenfenster", "CURNT-Standard", "50–59 % startet kein neues Fenster")
    add("Wetter", "Regenfenster Ende", "< 50 %", "Beendet ein laufendes Regenfenster", "CURNT-Standard", "50–59 % hält ein laufendes Fenster offen")
    add("Lüften", "Mindest-Temperaturdifferenz", f"{float(ventilation.get('minimum_temperature_difference', 1.0)):g} °C", "Draußen muss mindestens so viel kälter sein")
    add("Lüften", "Maximaler Wind", f"{float(ventilation.get('maximum_wind_speed', 50.0)):g} km/h", "Darüber keine Lüftungsempfehlung")
    consider_rain = bool(ventilation.get("consider_rain", False))
    add("Lüften", "Regen berücksichtigen", "Ja" if consider_rain else "Nein", "Regen kann die Lüftungsempfehlung sperren" if consider_rain else "Regen hat keinen Einfluss auf die Lüftungsempfehlung", "Konfiguration", f"Grenzwert {float(ventilation.get('maximum_rain_probability', 70.0)):g} %" if consider_rain else "deaktiviert")
    add("Lüften", "Prognosezeitraum", f"{int(ventilation.get('forecast_hours', 36))} Std.", "Zeitraum für bis/ab-Empfehlungen", "Konfiguration", "Am Horizont wird kein künstliches Ende erfunden")
    add("Lüften", "Durchgehend kühler Forecast", "< 19 °C", "Keine Lüftungsempfehlung", "CURNT-Standard", "Nur wenn der vollständige Prognosezeitraum unter 19 °C bleibt")
    add("CURNT Mode", "Regen hervorheben", "Ja" if bool(curnt_mode.get("relevance_rain", True)) else "Nein", "Steuert die hervorgehobene Regenaussage")
    add("CURNT Mode", "Wind hervorheben ab", f"{float(curnt_mode.get('wind_threshold_kmh', 50.0)):g} km/h", "Wind wird erst ab dieser Schwelle hervorgehoben")

    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in row) + "</tr>" for row in rows)
    return ('<section><h2>Modul-Regeln</h2>'
            '<p class="hint">Alle installierten Module mit den tatsächlich wirksamen gemeinsamen und modulspezifischen Regeln. Im Overview stehen Warnungen und das Defaultmodul Wetter fest vor den Zusatzmodulen; deren Reihenfolge folgt der sichtbaren Playlist. Im CURNT Mode bleibt die Playlist die Prioritätswahrheit.</p>'
            '<div class="rules-wrap"><table class="rules-table"><thead><tr>'
            '<th>Modul</th><th>Regel</th><th>Aktueller Wert</th><th>Wirkung</th><th>Quelle</th><th>Ausnahmen</th>'
            '</tr></thead><tbody>' + body + '</tbody></table></div></section>')


def _satellite_master_info() -> dict:
    store = store_for(CONFIG_PATH)
    raw = store.load_node()
    trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
    state = dict(raw.get("state", {})) if isinstance(raw.get("state", {}), dict) else {}
    paired = bool(str(trust.get("cluster_id", "")).strip() and str(trust.get("secret", "")).strip())
    current_boot = str(state.get("boot_id", "")).strip()
    contact_boot = str(state.get("master_contact_boot_id", "")).strip()
    last_success = float(state.get("last_master_success", 0) or 0)
    connected = bool(
        paired
        and current_boot
        and contact_boot == current_boot
        and last_success > 0
        and time.time() - last_success <= OFFLINE_AFTER_SECONDS
    )
    master = {
        "device_id": str(trust.get("active_master_id", "")),
        "callback": str(trust.get("master_callback_url", "")),
        "epoch": int(trust.get("master_epoch", 0) or 0),
        "name": str(state.get("authenticated_master_name", "")).strip(),
        "version": str(state.get("authenticated_master_version", "")).strip(),
    }
    return {"paired": paired, "connected": connected, "master": master}


def _satellite_shell(title: str, body: str, username: str, csrf_token: str, *, diagnostics: bool = False) -> str:
    nav = (
        '<a href="/?page=system"><svg class="nav-icon" viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="11" cy="18" r="2"/></svg>' + ('<b>System</b>' if not diagnostics else '<span>System</span>') + '</a>'
        '<a href="/diagnostics"><svg class="nav-icon" viewBox="0 0 24 24"><path d="M2 13h4l2-7 4 13 3-9 2 3h5"/></svg>' + ('<b>Diagnose</b>' if diagnostics else '<span>Diagnose</span>') + '</a>'
    )
    return f'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT – {html.escape(title)}</title><link rel="icon" href="/favicon.png" type="image/png"><style>
{REFRESH_POLICY_CSS}{SORA_CSS}:root{{--bg:#f7f7f3;--paper:#fff;--ink:#0c0c0b;--muted:#66665f;--line:#cfcfc6}}[hidden]{{display:none!important}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:Sora,system-ui,sans-serif;overflow:hidden}}.shell{{width:100%;max-width:none;height:100dvh;margin:0;display:grid;grid-template-columns:180px minmax(0,1fr);gap:28px;padding:22px 28px}}aside{{height:100%;border-right:1px solid var(--ink);padding:22px 24px 18px 6px;display:flex;flex-direction:column}}.brand{{display:block;color:var(--ink);text-decoration:none;font-size:28px;font-weight:800;letter-spacing:.035em;margin-bottom:30px;white-space:nowrap}}nav a{{display:flex;align-items:center;gap:9px;color:var(--ink);text-decoration:none;padding:7px 0;font-size:.88rem}}.top-logout{{margin:0;flex:0 0 auto}}.top-logout button{{margin:0;padding:8px 14px;border:1px solid var(--ink);background:var(--ink);color:var(--paper);font:inherit;font-weight:700;white-space:nowrap}}.nav-icon{{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}}.minor{{margin-top:auto;border-top:1px solid var(--line);padding-top:12px}}main{{min-width:0;width:100%;max-width:1080px;margin:0 auto;height:100%;overflow-y:auto;padding:16px 24px 80px}}h1{{font-size:2.15rem;margin:0 0 24px;text-align:center}}h2{{font-size:1.18rem}}h3{{font-size:1rem;margin-top:22px}}section{{border-top:1px solid var(--ink);padding:20px 0;margin:18px 0}}p,.hint,small{{color:var(--muted);line-height:1.45}}.message{{border:1px solid var(--ink);padding:10px 12px;background:white;margin-bottom:18px}}.system-list{{max-width:620px}}.system-row{{display:grid;grid-template-columns:165px 1fr;gap:20px;padding:9px 0;border-bottom:1px solid var(--line)}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px;max-width:760px}}.hardware-group{{padding:16px 0 18px;border-top:1px solid var(--line)}}.hardware-group:first-of-type{{border-top:0;padding-top:0}}.hardware-group h3{{margin:0 0 6px}}.hardware-group>.hint{{margin:0 0 12px}}label{{display:block;font-weight:600;margin:8px 0}}input,select{{width:100%;margin-top:6px;padding:10px 11px;background:white;border:1px solid #9e9e96;font:inherit}}button,.button{{border:1px solid var(--ink);background:var(--ink);color:white;padding:10px 15px;font:inherit;font-weight:700;cursor:pointer;text-decoration:none}}button.secondary{{background:transparent;color:var(--ink)}}details{{border-top:1px solid var(--line);margin-top:14px;padding-top:10px}}summary{{font-weight:650;cursor:pointer}}.health-row{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 20px;padding:12px 0;border-bottom:1px solid var(--line)}}.health-row details{{grid-column:1/-1}}.test-grid{{display:flex;gap:8px;flex-wrap:wrap}}.pairing-code-panel{{display:flex;align-items:center;justify-content:space-between;gap:24px;margin:22px 0;padding:22px;border:2px solid var(--ink);background:var(--paper)}}.pairing-code-kicker,.pairing-code-countdown{{display:block;color:var(--muted);font-size:.78rem}}.pairing-code-value{{display:block;margin:8px 0;font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:clamp(2rem,7vw,4rem);line-height:1;letter-spacing:.12em;overflow-wrap:anywhere}}.pairing-code-actions{{display:flex;flex-direction:column;gap:8px;min-width:150px}}pre{{white-space:pre-wrap;word-break:break-word;background:white;border:1px solid var(--line);padding:12px}}@media(max-width:780px){{.node-diag-summary,.node-event-grid{{grid-template-columns:1fr}}.node-diag-row{{grid-template-columns:120px minmax(0,1fr)}}body{{overflow:auto}}.shell{{grid-template-columns:1fr;height:auto;padding:16px}}aside{{height:auto;border-right:0;border-bottom:1px solid var(--ink)}}nav a{{display:inline-flex;align-items:center;gap:9px;margin-right:14px}}.minor{{display:inline-block;margin:0;border:0;padding:0}}main{{height:auto;padding:8px 0 60px}}.grid{{grid-template-columns:1fr}}.pairing-code-panel{{align-items:stretch;flex-direction:column}}.pairing-code-actions{{flex-direction:row}}}}{PAGE_LOADER_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body><div class="shell"><aside><a class="brand" href="/?page=system">CURNT.</a><nav>{nav}</nav><div class="minor"><form method="post" action="/logout"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><button type="submit" class="secondary">Abmelden</button></form></div></aside><main>{PAGE_LOADER_HTML}<h1>{html.escape(title)}</h1>{body}{PAGE_LOADER_SCRIPT}</main></div></body></html>'''


def render_satellite_page(data: dict, username: str, csrf_token: str, message: str = "") -> str:
    data = (data or read_private())
    store = store_for(CONFIG_PATH)
    info = _satellite_master_info()
    master = dict(info.get("master", {}))
    identity = store.node_identity()
    hardware = store.node_hardware()
    raw_node = store.load_node()
    trust = dict(raw_node.get("trust", {})) if isinstance(raw_node.get("trust", {}), dict) else {}
    state = dict(raw_node.get("state", {})) if isinstance(raw_node.get("state", {}), dict) else {}
    role = store.local_role()
    is_standby = role == "standby"
    name = identity.name if identity is not None else "CURNT"
    room = identity.room if identity is not None else ""
    language = str(_get(data, "local", "language", default="de"))
    timezone = str(_get(data, "local", "timezone", default=system_timezone() or "Europe/Berlin"))
    master_name = str(master.get("name", "")).strip() or str(master.get("device_id", "")).strip() or "Wird synchronisiert …"
    master_version = f"Epoch {int(master.get('epoch', 0) or 0)}" if int(master.get("epoch", 0) or 0) else "Wird synchronisiert …"
    connection = ("Verbunden" if bool(info.get("connected")) else ("Gekoppelt – Master nicht erreichbar" if bool(info.get("paired")) else "Nicht gekoppelt"))
    note = render_flash_message(message)

    panel = hardware.panel if hardware is not None else "waveshare_7in5_v2"
    orientation = hardware.orientation if hardware is not None else "portrait"
    hat_revision = hardware.hat_revision if hardware is not None else "2.3"
    refresh_policy = hardware.refresh_policy if hardware is not None else "mixed"
    full_refresh_driver = hardware.full_refresh_driver if hardware is not None else "waveshare"
    lighting = dict(hardware.lighting) if hardware is not None else {}
    lighting_type = str(lighting.get("type", "none")) or "none"
    lighting_gpio_value = int(lighting.get("gpio", 12) or 12) if lighting_type != "none" else 12
    lighting_segments = dict(lighting.get("segments", {})) if isinstance(lighting.get("segments", {}), dict) else {}
    external_power = bool(lighting.get("external_power", False))
    battery_operation = bool(dict(hardware.power or {}).get("battery_operation", False)) if hardware is not None else False
    def segment_value(side: str, edge: str) -> int:
        item = lighting_segments.get(side, {})
        return int(dict(item).get(edge, 0) or 0) if isinstance(item, dict) else 0
    inputs = list(hardware.inputs) if hardware is not None else []
    input_by_id = {str(item.get("id", "")): dict(item) for item in inputs if isinstance(item, dict)}
    left = input_by_id.get("left", inputs[0] if inputs else {})
    right = input_by_id.get("right", inputs[1] if len(inputs) > 1 else {})
    touch_count = min(2, len(inputs))

    standby_revision = max(0, int(state.get("standby_received_revision", 0) or 0)) if is_standby else 0
    takeover_html = ""
    if is_standby:
        if standby_revision:
            takeover_html = f'''<section><h2>Ausfallsicherung</h2><div class="system-list"><div class="system-row"><span>DR-Backup</span><b>Revision {standby_revision} bestätigt</b></div><div class="system-row"><span>Master-Epoch</span><b>{html.escape(str(trust.get("master_epoch", 0)))}</b></div></div><form method="post" action="/multi/takeover" class="message"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><b>Notfallübernahme</b><p>Nur verwenden, wenn der bisherige Master ausgeschaltet oder dauerhaft nicht erreichbar ist. Durch die Übernahme wird dieses CURNT neuer Master des Verbunds.</p><label style="font-weight:600"><input type="checkbox" name="confirm_takeover" value="yes" required style="width:auto;margin-right:8px">Ich bestätige, dass der bisherige Master nicht mehr aktiv sein soll.</label><button type="submit" class="danger" style="margin-top:12px">MASTER IM NOTFALL ÜBERNEHMEN</button></form></section>'''
        else:
            takeover_html = '<section><h2>Ausfallsicherung</h2><p class="hint">Dieses CURNT ist als Standby autorisiert. Die Notfallübernahme wird erst angeboten, wenn ein gültiges Disaster-Recovery-Backup bestätigt gespeichert wurde.</p></section>'

    pair_html = ""
    pairing_window = active_pairing_window(CONFIG_PATH.parent)
    pairing_window_html = ""
    if pairing_window is not None:
        pairing_code = str(pairing_window["code"])
        pairing_window_html = (
            f'<div class="pairing-code-panel" id="pairing-code-panel" data-expires="{int(pairing_window["expires_unix"])}">'
            '<div><span class="pairing-code-kicker">Aktiver Pairing-Code</span>'
            f'<strong class="pairing-code-value" id="pairing-code-value">{html.escape(pairing_code)}</strong>'
            '<span class="pairing-code-countdown" id="pairing-code-countdown">Gültigkeit wird berechnet …</span></div>'
            '<div class="pairing-code-actions">'
            f'<button type="button" class="secondary" id="pairing-code-copy" data-code="{html.escape(pairing_code, quote=True)}">Code kopieren</button>'
            '<button type="button" class="secondary" id="pairing-code-hide">Ausblenden</button></div></div>'
        )
    if not is_standby:
        if bool(info.get("paired")):
            pair_html = ('<form method="post" action="/multi/pairing-window" class="pairing-action"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><details><summary>Verbindung reparieren</summary>'
                         '<p class="hint">Nur verwenden, wenn dieser Satellite seinen Master noch kennt, der Master ihn aber nicht mehr anzeigt. '
                         'Es wird nur die gesicherte Vertrauensbeziehung erneuert; die Display-Konfiguration bleibt erhalten.</p>'
                         '<div class="pairing-button-row"><button type="submit" class="secondary">Reparatur-Code erzeugen</button></div>'
                         '</details></form>')
        else:
            pair_html = ('<form method="post" action="/multi/pairing-window" class="pairing-action" style="margin-top:22px;padding-top:20px;border-top:1px solid #cfcfc6"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"><h3 style="margin:0 0 10px">Pairing-Code für diesen Satellite</h3>'
                         '<p class="hint">Erzeuge den einmaligen Code hier und gib ihn anschließend am aktiven Master ein.</p>'
                         '<div class="pairing-button-row" style="margin:18px 0 14px"><button type="submit" class="secondary">Verbindungs-Code erzeugen</button></div>'
                         '<p class="pairing-note hint" style="margin:0;max-width:720px">CURNT-Geräte können sich nur während eines geöffneten Pairing-Fensters koppeln.</p></form>')

    body = f'''{note}<form method="post" action="/satellite/system-save"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><input type="hidden" name="save_part" value="device_hardware"><section><h2>Dieses CURNT</h2><p class="hint">Name, Raum und physische Hardware gehören zu diesem Gerät und werden lokal verwaltet. Anzeige, Module, Regeln und Inhalte bleiben Master-Wahrheit.</p><div class="grid"><label>Name dieses CURNT<input name="device_name" data-save-scope="device" maxlength="60" value="{html.escape(name,quote=True)}" required></label><label>Raum<input name="device_room" data-save-scope="device" maxlength="60" value="{html.escape(room,quote=True)}" placeholder="Optional"></label><label>Betriebsmodus<select name="multi_role" disabled><option value="{html.escape(role)}" selected>{'Standby-Master' if is_standby else 'Satellite'}</option></select><small>{'Ein Standby wird nur über die ausdrücklich bestätigte Notfallübernahme zum Master.' if is_standby else 'Ein normaler Satellite kann sich nicht selbst zum Master machen.'}</small></label><input type="hidden" name="multi_role" value="{html.escape(role)}"></div><div class="system-list"><div class="system-row"><span>Version</span><b>{html.escape(VERSION)}</b></div></div></section>
<section><h2>Lokale Hardware</h2><p class="hint">Diese Angaben beschreiben ausschließlich die tatsächlich an diesem CURNT angeschlossene Hardware. Der Master kann sie nicht überschreiben; nach einer Änderung meldet der Node eine neue Capability-Revision.</p><div class="hardware-group"><h3>Display</h3><div class="grid"><label>E-Ink-Panel<select name="node_display_panel"><option value="waveshare_7in5_v2"{' selected' if panel=='waveshare_7in5_v2' else ''}>Waveshare 7,5 Zoll V2</option><option value="waveshare_7in5b_v1"{' selected' if panel=='waveshare_7in5b_v1' else ''}>Waveshare 7,5 Zoll B V1 · 640×384 · Schwarz/Weiß/Rot</option><option value="waveshare_7in5b_v2"{' selected' if panel=='waveshare_7in5b_v2' else ''}>Waveshare 7,5 Zoll B V2 · Schwarz/Weiß/Rot</option><option value="gooddisplay_gdey075t7"{' selected' if panel=='gooddisplay_gdey075t7' else ''}>Good Display GDEY075T7</option></select></label>{render_refresh_policy(refresh_policy, local=True, prefix="node")}{render_full_refresh_driver(full_refresh_driver, local=True, prefix="node")}<label>HAT-Revision<select name="node_display_hat_revision"><option value="2.3"{' selected' if hat_revision=='2.3' else ''}>Rev2.3 (separater PWR-Pin)</option><option value="2.2"{' selected' if hat_revision=='2.2' else ''}>Rev2.2 / älter</option></select><small>Rev2.3 verwendet BCM18 als separaten PWR-Pin.</small></label><input type="hidden" name="node_display_orientation" value="portrait"></div></div><div class="hardware-group"><h3>Stromversorgung</h3><p class="hint">Akkubetrieb ist eine lokale Hardwareeigenschaft und nicht auf ESP-Nodes beschränkt.</p><input type="hidden" name="power_settings_present" value="1"><label class="module-card"><input type="checkbox" name="node_battery_operation" style="width:auto;margin-right:8px"{' checked' if battery_operation else ''}><span><b>Akkubetrieb</b><small>Kennzeichnet dieses CURNT als akkubetrieben. Deep Sleep oder andere Energiesparfunktionen werden nur separat angeboten, wenn die Plattform sie unterstützt. Akkustand: nicht messbar.</small></span></label></div><div class="hardware-group"><h3>Beleuchtung</h3><p class="hint">Optionale Front- oder Effektbeleuchtung dieses Geräts.</p><div class="grid"><label>Beleuchtung<select name="node_lighting_type" id="node-lighting-type"><option value="none"{' selected' if lighting_type=='none' else ''}>Keine</option><option value="cob"{' selected' if lighting_type=='cob' else ''}>COB</option><option value="ws2812"{' selected' if lighting_type=='ws2812' else ''}>WS2812</option><option value="sk6812"{' selected' if lighting_type=='sk6812' else ''}>SK6812</option></select></label><label data-node-lighting="cob ws2812 sk6812"><span>LED-GPIO</span><input type="number" name="node_lighting_gpio" value="{html.escape(str(lighting_gpio_value))}"></label><label data-node-lighting="ws2812 sk6812"><span>LED-Anzahl</span><input type="number" min="0" name="node_led_count" value="{html.escape(str(lighting.get('led_count',0)))}"></label><label data-node-lighting="ws2812 sk6812"><span>Pixelreihenfolge</span><input name="node_pixel_order" value="{html.escape(str(lighting.get('pixel_order','GRBW')),quote=True)}"></label><label data-node-lighting="ws2812 sk6812"><span>Rechte Seite – Start</span><input type="number" min="0" name="node_segment_right_start" value="{segment_value('right','start')}"><small>0/0 = keine LEDs auf dieser Seite.</small></label><label data-node-lighting="ws2812 sk6812"><span>Rechte Seite – Ende</span><input type="number" min="0" name="node_segment_right_end" value="{segment_value('right','end')}"></label><label data-node-lighting="ws2812 sk6812"><span>Oben – Start</span><input type="number" min="0" name="node_segment_top_start" value="{segment_value('top','start')}"></label><label data-node-lighting="ws2812 sk6812"><span>Oben – Ende</span><input type="number" min="0" name="node_segment_top_end" value="{segment_value('top','end')}"></label><label data-node-lighting="ws2812 sk6812"><span>Linke Seite – Start</span><input type="number" min="0" name="node_segment_left_start" value="{segment_value('left','start')}"></label><label data-node-lighting="ws2812 sk6812"><span>Linke Seite – Ende</span><input type="number" min="0" name="node_segment_left_end" value="{segment_value('left','end')}"></label><label data-node-lighting="ws2812 sk6812"><span>Unten – Start</span><input type="number" min="0" name="node_segment_bottom_start" value="{segment_value('bottom','start')}"><small>Start &gt; Ende kehrt die physische Richtung dieser Seite um.</small></label><label data-node-lighting="ws2812 sk6812"><span>Unten – Ende</span><input type="number" min="0" name="node_segment_bottom_end" value="{segment_value('bottom','end')}"></label></div><div data-node-lighting="ws2812 sk6812" style="margin-top:16px;border:2px solid #b42318;background:#fff2f0;padding:14px 16px;border-radius:10px"><b style="color:#b42318">Stromschutz für adressierbare LEDs</b><p class="hint" style="margin:7px 0 10px">Bei Versorgung über den 5-V-Pin dieses Raspberry Pi begrenzt CURNT die LED-Ausgabe lokal auf 500 mA. Die Begrenzung passt sich automatisch an die tatsächlich ausgegebenen RGB/RGBW-Werte an.</p><label style="font-weight:700;color:#b42318"><input type="checkbox" name="node_external_power" style="width:auto;margin-right:8px"{' checked' if external_power else ''}>Limiter deaktivieren – nur bei externer 5-V-Stromversorgung</label><p class="hint" style="margin:8px 0 0">Nur aktivieren, wenn die LED-Leistung nicht über den 5-V-Pin des Raspberry Pi bezogen wird.</p></div></div><div class="hardware-group"><h3>Tasten</h3><p class="hint">Lokal angeschlossene TTP223-Sensoren, Gestenerkennung und unmittelbares Bedienfeedback. Die zugeordneten Aktionen werden weiterhin am Master konfiguriert.</p><div class="grid"><label>Tasten<select name="node_touch_count" id="node-touch-count"><option value="0"{' selected' if touch_count==0 else ''}>Keine</option><option value="1"{' selected' if touch_count==1 else ''}>1</option><option value="2"{' selected' if touch_count==2 else ''}>2</option></select></label></div>
<div data-node-touch-min="1"><h4>Linker Taste</h4><div class="grid"><label>GPIO<input type="number" name="node_touch_left_gpio" value="{html.escape(str(left.get('gpio',22)))}"></label><label>Signalart<select name="touch_left_active_state"><option value="high"{' selected' if str(left.get('active_state','high'))=='high' else ''}>Aktiv bei HIGH</option><option value="low"{' selected' if str(left.get('active_state','high'))=='low' else ''}>Aktiv bei LOW</option></select></label><label>Entprellzeit (Millisekunden)<input type="number" name="touch_left_debounce_ms" value="{html.escape(str(left.get('debounce_ms',80)))}"></label><label>Doppeltipp-Zeitfenster (Millisekunden)<input type="number" name="touch_left_double_tap_ms" value="{html.escape(str(left.get('double_tap_ms',450)))}"></label><label>Haltezeit (Millisekunden)<input type="number" name="touch_left_hold_ms" value="{html.escape(str(left.get('hold_ms',1500)))}"></label><label data-touch-dependent="left-hold">Zwischenfeedback nach (Millisekunden)<input type="number" name="touch_left_hold_feedback_ms" value="{html.escape(str(left.get('hold_feedback_ms',1000)))}"></label><label class="module-card"><input type="checkbox" name="touch_left_hold_enabled" id="touch-left-hold-enabled"{' checked' if bool(left.get('hold_enabled',True)) else ''}><span><b>Gedrückthalten erkennen</b></span></label><label class="module-card"><input type="checkbox" name="touch_left_feedback" id="touch-left-feedback-enabled"{' checked' if bool(dict(left.get('feedback',{})).get('enabled',True)) else ''}><span><b>Lichtfeedback bei Berührung</b></span></label><label data-touch-dependent="left-feedback">Dauer des Lichtfeedbacks (Millisekunden)<input type="number" min="50" name="touch_left_feedback_ms" value="{html.escape(str(dict(left.get('feedback',{})).get('duration_ms',300)))}"></label></div></div>
<div data-node-touch-min="2"><h4>Rechter Taste</h4><div class="grid"><label>GPIO<input type="number" name="node_touch_right_gpio" value="{html.escape(str(right.get('gpio',23)))}"></label><label>Signalart<select name="touch_right_active_state"><option value="high"{' selected' if str(right.get('active_state','high'))=='high' else ''}>Aktiv bei HIGH</option><option value="low"{' selected' if str(right.get('active_state','high'))=='low' else ''}>Aktiv bei LOW</option></select></label><label>Entprellzeit (Millisekunden)<input type="number" name="touch_right_debounce_ms" value="{html.escape(str(right.get('debounce_ms',80)))}"></label><label>Doppeltipp-Zeitfenster (Millisekunden)<input type="number" name="touch_right_double_tap_ms" value="{html.escape(str(right.get('double_tap_ms',450)))}"></label><label>Haltezeit (Millisekunden)<input type="number" name="touch_right_hold_ms" value="{html.escape(str(right.get('hold_ms',1500)))}"></label><label data-touch-dependent="right-hold">Zwischenfeedback nach (Millisekunden)<input type="number" name="touch_right_hold_feedback_ms" value="{html.escape(str(right.get('hold_feedback_ms',1000)))}"></label><label class="module-card"><input type="checkbox" name="touch_right_hold_enabled" id="touch-right-hold-enabled"{' checked' if bool(right.get('hold_enabled',True)) else ''}><span><b>Gedrückthalten erkennen</b></span></label><label class="module-card"><input type="checkbox" name="touch_right_feedback" id="touch-right-feedback-enabled"{' checked' if bool(dict(right.get('feedback',{})).get('enabled',True)) else ''}><span><b>Lichtfeedback bei Berührung</b></span></label><label data-touch-dependent="right-feedback">Dauer des Lichtfeedbacks (Millisekunden)<input type="number" min="50" name="touch_right_feedback_ms" value="{html.escape(str(dict(right.get('feedback',{})).get('duration_ms',300)))}"></label></div></div></div><button type="submit">Änderungen speichern</button></section></form>
<section><h2>CURNT-Verbund</h2><div class="system-list"><div class="system-row"><span>Status</span><b>{connection}</b></div><div class="system-row"><span>Master</span><b>{html.escape(master_name)}</b></div><div class="system-row"><span>Master-Epoch</span><b>{html.escape(master_version)}</b></div></div><p class="hint">Home Assistant, DisplayConfig, Module, Prioritäten, Zeit-/Triggerlogik und Rendering werden zentral vom aktiven Master geführt. Die physische Hardware dieses Geräts bleibt lokal.</p>{pairing_window_html}{pair_html}</section>
<section><h2>Vom Master verwaltet</h2><div class="system-list"><div class="system-row"><span>Sprache</span><b>{html.escape("Deutsch" if language == "de" else "English")}</b></div><div class="system-row"><span>Zeitzone</span><b>{html.escape(timezone)}</b></div></div></section>{takeover_html}
<form method="post" action="/satellite/system-save"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><input type="hidden" name="save_part" value="web_access"><section><h2>Lokaler Webzugang</h2><details><summary>Webzugang ändern</summary><div class="grid"><label>Aktuelles Passwort<input type="password" name="current_web_password" autocomplete="current-password"></label><label>Neuer Benutzername<input name="new_web_username" autocomplete="username" placeholder="Unverändert lassen"></label><label>Neues Passwort<input type="password" name="new_web_password" autocomplete="new-password" placeholder="Mindestens 10 Zeichen"></label><label>Neues Passwort wiederholen<input type="password" name="new_web_password_repeat" autocomplete="new-password"></label></div></details><button type="submit">Webzugang speichern</button></section></form><script>(function(){{function updateHardware(){{var lighting=document.getElementById('node-lighting-type');var light=(lighting&&lighting.value)||'none';document.querySelectorAll('[data-node-lighting]').forEach(function(el){{el.hidden=!el.dataset.nodeLighting.split(/\\s+/).includes(light);}});var touch=document.getElementById('node-touch-count');var count=Number((touch&&touch.value)||0);document.querySelectorAll('[data-node-touch-min]').forEach(function(el){{el.hidden=count<Number(el.dataset.nodeTouchMin||0);}});[['left-hold','touch-left-hold-enabled'],['left-feedback','touch-left-feedback-enabled'],['right-hold','touch-right-hold-enabled'],['right-feedback','touch-right-feedback-enabled']].forEach(function(pair){{var control=document.getElementById(pair[1]);document.querySelectorAll('[data-touch-dependent=\"'+pair[0]+'\"]').forEach(function(el){{el.hidden=!(control&&control.checked);}});}});}}document.getElementById('node-lighting-type')?.addEventListener('change',updateHardware);document.getElementById('node-touch-count')?.addEventListener('change',updateHardware);['touch-left-hold-enabled','touch-left-feedback-enabled','touch-right-hold-enabled','touch-right-feedback-enabled'].forEach(function(id){{document.getElementById(id)?.addEventListener('change',updateHardware);}});updateHardware();var panel=document.getElementById('pairing-code-panel');var countdown=document.getElementById('pairing-code-countdown');function tickPairing(){{if(!panel||!countdown)return;var seconds=Math.max(0,Number(panel.dataset.expires||0)-Math.floor(Date.now()/1000));if(seconds<=0){{countdown.textContent='Abgelaufen – bitte einen neuen Code erzeugen.';document.getElementById('pairing-code-copy')?.setAttribute('disabled','disabled');return;}}countdown.textContent='Noch '+Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')+' Minuten gültig';setTimeout(tickPairing,1000);}}document.getElementById('pairing-code-copy')?.addEventListener('click',async function(){{var code=this.dataset.code||'';try{{await navigator.clipboard.writeText(code);this.textContent='Kopiert';}}catch(error){{var range=document.createRange();range.selectNodeContents(document.getElementById('pairing-code-value'));var selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);this.textContent='Code markiert';}}}});document.getElementById('pairing-code-hide')?.addEventListener('click',function(){{panel.hidden=true;}});tickPairing();}})();</script>'''
    return _satellite_shell("System", body, username, csrf_token)



def _diagnostic_events_html(csrf_token: str, current_device_id: str = "") -> str:
    from curnt.diagnostic_events import list_events
    events = list_events()

    # Repeated transport retries describe one current update problem, not dozens
    # of independent incidents. Keep the newest row and show its occurrence
    # count so Diagnostics stays useful instead of filling the 100-event window.
    visible_events = []
    node_update_counts: dict[str, int] = {}
    seen_node_updates: set[str] = set()
    for event in events:
        if str(event.get("component", "")) == "node_update":
            key = str(event.get("device_id", "")) or str(event.get("dedupe_key", "")) or "node_update"
            node_update_counts[key] = node_update_counts.get(key, 0) + 1
            if key in seen_node_updates:
                continue
            seen_node_updates.add(key)
        visible_events.append(event)

    rows = []
    for event in visible_events:
        severity = str(event.get("severity", "info"))
        label = {"info": "Info", "warning": "Warnung", "error": "Fehler"}.get(severity, "Info")
        target = str(event.get("module_id") or event.get("device_id") or "")
        meta = " · ".join(part for part in (str(event.get("time", "")), label, str(event.get("component", "")), target) if part)
        details = str(event.get("details", ""))
        count_html = ""
        if str(event.get("component", "")) == "node_update":
            key = str(event.get("device_id", "")) or str(event.get("dedupe_key", "")) or "node_update"
            count = node_update_counts.get(key, 1)
            if count > 1:
                count_html = f'<small class="hint" style="display:block">{count} gleichartige Update-Versuche zusammengefasst</small>'
        details_html = f'<details><summary>Technische Details</summary><pre>{html.escape(details)}</pre></details>' if details else ""
        rows.append(
            f'<div class="health-row"><div><b>{html.escape(str(event.get("message", "")))}</b>'
            f'<small style="display:block">{html.escape(meta)}</small>{count_html}{details_html}</div></div>'
        )
    error_count = sum(1 for event in events if str(event.get("severity", "info")) == "error")
    summary = f"{len(events)} Einträge" + (f" · {error_count} Fehler" if error_count else "")
    if len(visible_events) != len(events):
        summary += f" · {len(visible_events)} angezeigt"
    selected = html.escape(str(current_device_id or ""), quote=True)
    return (
        '<div class="health-row diagnostic-event-row"><span><b>Fehler &amp; Ereignisse</b></span>'
        f'<strong>{html.escape(summary)}</strong><details class="status-event-details"><summary>Einträge anzeigen</summary>'
        '<p class="hint">Die letzten 100 strukturierten CURNT-Ereignisse. Normale erfolgreiche Refreshes werden nicht protokolliert. Wiederholte Node-Update-Versuche werden zusammengefasst.</p>'
        + (''.join(rows) if rows else '<p class="hint">Keine Diagnose-Ereignisse gespeichert.</p>')
        + f'<form method="post" action="/diagnostics/events-clear"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{selected}"><button type="submit" class="secondary">Einträge löschen</button></form></details></div>'
    )

def render_satellite_diagnostics(data: dict, username: str, csrf_token: str, message: str = "") -> str:
    data = (data or read_private())
    _, local_diagnostic_data = device_context(CONFIG_PATH, read_private(), "")
    status = SystemProbe().inspect(local_diagnostic_data)
    visible_checks = [item for item in status.checks if item.id not in {"sora", "dejavu"}]
    labels = {"ok": "Bereit", "warning": "Hinweis", "error": "Fehler"}
    cards = "".join(
        f'<div class="health-row"><span><b>{html.escape(item.label)}</b></span><strong>{html.escape(labels.get(item.state,item.state))}</strong><details><summary>Details anzeigen</summary><p>{html.escape(item.detail)}</p></details></div>'
        for item in visible_checks
    )
    info = _satellite_master_info()
    master = dict(info.get("master", {}))
    connection = ("Verbunden" if bool(info.get("connected")) else ("Gekoppelt – Master nicht erreichbar" if bool(info.get("paired")) else "Nicht gekoppelt"))
    note = render_flash_message(message)
    local_role = store_for(CONFIG_PATH).local_role()
    diagnostic_master_name = str(master.get("name", "")).strip() or str(master.get("device_id", "")).strip() or "–"
    diagnostic_master_version = str(master.get("version", "")).strip() or "Nicht gemeldet"
    technical = html.escape(json.dumps({"version": VERSION, "role": local_role, "master": master, "checks": [item.__dict__ for item in visible_checks]}, ensure_ascii=False, indent=2))
    body = f'''{note}<section><h2>{"Standby-Verbindung" if local_role == "standby" else "Satellite-Verbindung"}</h2><div class="system-list"><div class="system-row"><span>Status</span><b>{connection}</b></div><div class="system-row"><span>Master</span><b>{html.escape(diagnostic_master_name)}</b></div><div class="system-row"><span>Master-Version</span><b>{html.escape(diagnostic_master_version)}</b></div></div></section><section><h2>Lokaler Systemstatus</h2>{cards}{_diagnostic_events_html(csrf_token)}</section><section><h2>Hardwaretests</h2><p class="hint">Diese Tests betreffen ausschließlich die lokal angeschlossene Hardware dieses Satellites.</p><form method="post" action="/test"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token,quote=True)}"><div class="test-grid"><button type="submit" name="test_action" value="backlight">Frontlicht</button><button type="submit" name="test_action" value="touch">Buttons</button></div></form></section><details><summary>Technische Details</summary><p class="hint">Nur für Fehlersuche oder Support.</p><pre>{technical}</pre></details>'''
    return _satellite_shell("Diagnose", body, username, csrf_token, diagnostics=True)

def render_diagnostics(data: dict, username: str, csrf_token: str, message: str = "", current_device_id: str = "") -> str:
    if store_for(CONFIG_PATH).local_role() in {"satellite", "standby"}:
        return render_satellite_diagnostics(data, username, csrf_token, message)
    # System checks always describe the physical master running this web UI.
    # Module rules below describe the explicitly selected DisplayContext.
    local_base = read_private()
    _, local_diagnostic_data = device_context(CONFIG_PATH, local_base, "")
    status = SystemProbe().inspect(local_diagnostic_data)
    visible_checks = [item for item in status.checks if item.id not in {"sora", "dejavu"}]
    labels = {"ok": "Bereit", "warning": "Hinweis", "error": "Fehler"}
    cards = []
    for item in visible_checks:
        cards.append(
            f'<div class="health-row {html.escape(item.state, quote=True)}>'
            f'<span><b>{html.escape(item.label)}</b></span>'
            f'<strong>{html.escape(labels.get(item.state, item.state))}</strong>'
            f'<details><summary>Details anzeigen</summary><p>{html.escape(item.detail)}</p></details>'
            f'</div>'
        )
    note = render_flash_message(message)
    technical = html.escape(json.dumps(
        {"version": VERSION, "checks": [item.__dict__ for item in visible_checks]},
        ensure_ascii=False, indent=2,
    ))
    base = read_private()
    diagnostic_devices = web_devices(CONFIG_PATH, base)
    selected_id = str(current_device_id or "").strip()
    if not selected_id and diagnostic_devices:
        selected_id = diagnostic_devices[0].device_id
    module_rules_html = _module_rules_html(data)
    cards.append(_diagnostic_events_html(csrf_token, selected_id))
    cards_html = "".join(cards)
    diagnostic_action_bar = render_action_bar(
        csrf_token=csrf_token, return_page="diagnostics", save_form_id="",
        restart_required=CONFIG_PATH.with_name("restart_required").exists(), current_device_id=selected_id,
    )
    transfer_diagnostic_html = ""
    cluster = store_for(CONFIG_PATH).load_cluster()
    node_diagnostic_html = ""
    maintenance_ui_html = ""
    selected_member = cluster.members.get(selected_id) if cluster is not None and selected_id in cluster.members else None
    selected_is_local_master = bool(cluster is None or not selected_id or (cluster is not None and selected_id == cluster.active_master_id))
    # Never label local MoD probes as diagnostics of a selected remote node.
    if selected_member is not None and not selected_is_local_master:
        caps = dict(selected_member.capabilities or {}) if isinstance(selected_member.capabilities, dict) else {}
        sys_caps = dict(caps.get("system", {}) or {}) if isinstance(caps.get("system", {}), dict) else {}
        platform = str(sys_caps.get("platform", "") or "").strip() or "Nicht gemeldet"
        architecture = str(sys_caps.get("architecture", "") or sys_caps.get("arch", "") or "").strip() or "Nicht gemeldet"
        reachable = "Online" if selected_member.reachable != "unreachable" else "Offline"
        remote_rows = [("Gerät", selected_member.name or selected_member.device_id), ("Status", reachable), ("Plattform", platform), ("Architektur", architecture), ("Version", selected_member.version or "Nicht gemeldet")]
        # Raspberry satellites publish their physical hardware as capabilities.
        # Keep the diagnostics page useful without probing the master's local
        # hardware or duplicating ESP-only telemetry.  The capability payload
        # is the node-owned truth and therefore also survives UI refactors.
        if platform.strip().lower() == "raspberry_pi":
            display_caps = dict(caps.get("display", {}) or {}) if isinstance(caps.get("display", {}), dict) else {}
            lighting_caps = dict(caps.get("lighting", {}) or {}) if isinstance(caps.get("lighting", {}), dict) else {}
            input_caps = dict(caps.get("input", {}) or {}) if isinstance(caps.get("input", {}), dict) else {}
            power_caps = dict(caps.get("power", {}) or {}) if isinstance(caps.get("power", {}), dict) else {}

            def cap_text(value, default="Nicht gemeldet"):
                return value if value not in (None, "") else default

            panel = cap_text(display_caps.get("panel"))
            width = int(display_caps.get("width", 0) or 0)
            height = int(display_caps.get("height", 0) or 0)
            resolution = f"{width} × {height}" if width > 0 and height > 0 else "Nicht gemeldet"
            minimum_refresh = int(display_caps.get("minimum_refresh_seconds", 0) or 0)
            refresh_text = f"{minimum_refresh} s" if minimum_refresh > 0 else "Nicht gemeldet"
            light_type = str(lighting_caps.get("type", "") or "").strip().upper()
            if not bool(lighting_caps.get("present", bool(light_type and light_type != "NONE"))):
                light_text = "Keine"
            else:
                light_text = light_type or "Vorhanden"
                led_count = int(lighting_caps.get("led_count", 0) or 0)
                if led_count > 0:
                    light_text += f" · {led_count} LEDs"
            button_count = int(input_caps.get("count", input_caps.get("buttons", 0)) or 0)
            remote_rows.extend([
                ("Display", panel),
                ("Auflösung", resolution),
                ("Ausrichtung", cap_text(display_caps.get("orientation"))),
                ("HAT-Revision", cap_text(display_caps.get("hat_revision"))),
                ("Min. Refresh", refresh_text),
                ("Beleuchtung", light_text),
                ("Buttons", button_count),
                ("Akkubetrieb", "Ja" if bool(power_caps.get("battery_operation", False)) else "Nein"),
            ])
        cards_html = '<div class="node-diag-summary">' + ''.join(f'<div class="node-diag-row"><span>{html.escape(label)}</span><strong>{html.escape(str(value))}</strong></div>' for label, value in remote_rows) + '</div>'
    selected_platform = ""
    if selected_member is not None:
        selected_system_caps = dict(selected_member.capabilities.get("system", {}) or {}) if isinstance(selected_member.capabilities, dict) else {}
        selected_platform = str(selected_system_caps.get("platform", "") or "").strip().lower()
    if selected_member is not None and selected_platform == "esp32":
        from curnt.node_diagnostics import load as load_node_diagnostics, support_text as node_support_text
        diag_store = store_for(CONFIG_PATH)
        node_diag = load_node_diagnostics(diag_store.private_dir, selected_id)
        system_caps = dict(selected_member.capabilities.get("system", {}) or {})
        def ndv(value):
            return html.escape(str(value if value not in (None, "") else "–"))

        def nd_time(value):
            try:
                stamp = float(value or 0)
            except (TypeError, ValueError):
                return "–"
            if stamp <= 0:
                return "–"
            return html.escape(time.strftime("%d.%m.%Y · %H:%M:%S", time.localtime(stamp)))

        def nd_hash(value):
            text = str(value or "").strip()
            if not text:
                return "–"
            return html.escape(text if len(text) <= 22 else f"{text[:10]}…{text[-8:]}")

        def nd_bool(value):
            if value is True:
                return "Ja"
            if value is False:
                return "Nein"
            return ndv(value)

        pull = dict(node_diag.get("pull", {}) or {})
        boot = dict(node_diag.get("boot", {}) or {})
        network = dict(node_diag.get("network", {}) or {})
        hello = dict(node_diag.get("hello", {}) or {})
        power = dict(node_diag.get("power", {}) or {})
        ota = dict(node_diag.get("ota", {}) or {})
        battery = dict(node_diag.get("battery", {}) or {})
        if not battery:
            battery = dict(getattr(selected_member, "battery_stats", {}) or {})
        from curnt.gen2.power_control import load as load_power_control, LIVE_LEASE_SECONDS
        master_power = dict(load_power_control(diag_store.private_dir).get(selected_id, {}) or {})
        maintenance_requested = bool(master_power.get("maintenance_requested", False))
        maintenance_active = bool(getattr(selected_member, "maintenance_active", False))
        if maintenance_requested and maintenance_active:
            maintenance_status = "Aktiv"
        elif maintenance_requested:
            maintenance_status = "Aktivieren ausstehend"
        elif maintenance_active:
            maintenance_status = "Beenden ausstehend"
        else:
            maintenance_status = "Inaktiv"
        # This is a device-local operation; expose it in the selected ESP's
        # System view, never in the cluster's membership/role controls.
        power_caps = dict(selected_member.capabilities.get("power", {}) or {}) if isinstance(selected_member.capabilities, dict) else {}
        if bool(power_caps.get("battery_operation", False) and power_caps.get("deep_sleep_enabled", False)):
            maintenance_on = maintenance_requested or maintenance_active
            maintenance_label = "Wartungsmodus beenden" if maintenance_on else "Wartungsmodus aktivieren"
            maintenance_action = "disable" if maintenance_on else "enable"
            maintenance_ui_html = (
                '<section id="esp-maintenance"><h2>Wartungsmodus</h2>'
                '<p class="hint">Hält diesen ESP für Diagnose, Kalibrierung und Firmware-Updates wach. '
                'Die Änderung wird beim nächsten regulären Kontakt übernommen; der Master weckt den Akku-Node nicht zusätzlich.</p>'
                f'<p><b>Status:</b> {html.escape(maintenance_status)}</p>'
                '<form method="post" action="/device/maintenance">'
                f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
                f'<input type="hidden" name="current_device_id" value="{html.escape(selected_id, quote=True)}">'
                f'<button type="submit" name="maintenance_action" value="{html.escape(selected_id, quote=True)}:{maintenance_action}" class="secondary">{maintenance_label}</button>'
                '</form></section>'
            )
        live_active = bool(master_power.get("live_active", False))
        live_module = str(master_power.get("live_module", "") or "")
        live_updated = float(master_power.get("updated_at", 0) or 0)
        live_until = live_updated + LIVE_LEASE_SECONDS if live_active and live_updated > 0 else 0
        events = list(node_diag.get("events", []) or [])[-20:]
        rows = [
            ("Firmware", ndv(selected_member.version or boot.get("firmware_version"))),
            ("OTA-Transport", ndv(system_caps.get("ota_transport"))),
            ("Resetgrund", ndv(boot.get("reset_reason"))),
            ("Wake-Ursache", ndv(boot.get("wake_cause"))),
            ("WLAN / RSSI", ndv(network.get("rssi"))),
            # received_at is updated when HELLO diagnostics are ingested and is
            # therefore the durable last-contact timestamp even for older ESP
            # firmware that does not populate a separate hello object.
            ("Letzter HELLO", nd_time(hello.get("timestamp") or node_diag.get("received_at"))),
            ("Letzter Pull", ndv(pull.get("last_pull_result") or pull.get("result"))),
            ("Current Frame", nd_hash(pull.get("last_successful_frame_id") or pull.get("last_current_frame_id") or pull.get("current_frame_id"))),
            ("Desired Frame", nd_hash(pull.get("last_desired_frame_id") or pull.get("desired_frame_id"))),
            ("Erfolgreicher Frame", nd_hash(pull.get("last_successful_frame_id") or pull.get("successful_frame_id"))),
            ("Refresh", ndv(pull.get("last_refresh_result") or pull.get("refresh_result"))),
            ("HTTP / Ready", f'{ndv(pull.get("last_pull_http_status"))} · {nd_bool(pull.get("last_ready"))}'),
            ("Fehler", ndv(pull.get("last_error_code") or pull.get("error_code"))),
            ("Fehlerstufe", ndv(pull.get("last_error_stage") or pull.get("error_stage"))),
            ("Letztes OTA", ndv(ota.get("last_result") or ota.get("result"))),
            ("Live-Modus", ndv(("Aktiv · " + live_module) if live_active and live_module else ("Aktiv" if live_active else "Inaktiv"))),
            ("Live-Lease", nd_time(live_until) if live_active else "–"),
            ("Sleep-Grund", ndv(selected_member.sleep_reason)),
            ("Nächster Wake", nd_time(selected_member.next_wake_at)),
        ]
        row_html = "".join(
            f'<div class="node-diag-row"><span>{html.escape(label)}</span><strong>{value}</strong></div>'
            for label, value in rows
        )

        def event_detail(item):
            ignored = {"timestamp", "category", "stage", "result"}
            labels = {
                "http_status": "HTTP", "ready": "Ready", "changed": "Geändert",
                "payload_bytes": "Payload", "sealed_bytes": "Versiegelt",
                "current_frame_id": "Current Frame", "desired_frame_id": "Desired Frame",
                "error_code": "Fehler", "error_stage": "Fehlerstufe",
            }
            parts = []
            for key, value in item.items():
                if key in ignored or value in (None, ""):
                    continue
                label = labels.get(key, key.replace("_", " ").capitalize())
                if key.endswith("frame_id"):
                    shown = nd_hash(value)
                elif isinstance(value, bool):
                    shown = nd_bool(value)
                elif key.endswith("_bytes"):
                    shown = html.escape(f"{value} B")
                else:
                    shown = ndv(value)
                parts.append(f'<div class="node-event-field"><span>{html.escape(label)}</span><b>{shown}</b></div>')
            return "".join(parts)

        def battery_number(key, suffix="", digits=0):
            try:
                value = float(battery.get(key))
            except (TypeError, ValueError):
                return "–"
            shown = f"{value:.{digits}f}" if digits else str(int(round(value)))
            return html.escape(shown + suffix)

        battery_html = ""
        if battery:
            measured = battery.get("measured_this_wake")
            measured_text = "Ja" if measured is True else ("Nein (Cache)" if measured is False else "–")
            from curnt.battery_calibration import (display_estimate, reported_percent, NODE_CURVE_ID,
                                                   node_full_voltage, history_reference_percent, curve_label_for)
            display_pct, active_battery_curve = display_estimate(battery)
            if active_battery_curve == NODE_CURVE_ID:
                battery_rows = [("Akkustand · Node-kalibriert", html.escape(f"≈ {int(round(display_pct))} %"))]
            elif active_battery_curve:
                battery_rows = [("Akku · Referenzkurve V1", html.escape(f"≈ {int(round(display_pct))} %")),
                                ("Node-Originalwert", battery_number("estimated_battery_percent", " %"))]
            else:
                battery_rows = [("Akkustand", battery_number("estimated_battery_percent", " %"))]
            if active_battery_curve == NODE_CURVE_ID:
                battery_rows.append(("100-%-Referenz vom Node", html.escape(f"{node_full_voltage(battery):.3f} V")))
            battery_rows += [("Spannung", battery_number("battery_voltage_v", " V", 3)), ("Restkapazität · Node-Modell" if active_battery_curve else "Restkapazität", battery_number("estimated_remaining_mah", " mAh")), ("Zykluskapazität", battery_number("cycle_capacity_mah", " mAh")), ("Messquelle", ndv(battery.get("estimate_source"))), ("Messintervall", battery_number("measurement_interval_seconds", " s")), ("Messwertalter", battery_number("measurement_age_seconds", " s")), ("Dieser Wake gemessen", html.escape(measured_text)), ("Wake-Zyklen", battery_number("wake_count")), ("Refreshes", battery_number("refresh_count")), ("Wachzeit gesamt", battery_number("awake_seconds", " s"))]
            battery_row_html = ''.join(f'<div class="node-diag-row"><span>{html.escape(label)}</span><strong>{value}</strong></div>' for label, value in battery_rows)
            from curnt.battery_history import load as load_battery_history, transition_activity
            calibration = load_battery_history(diag_store.private_dir, selected_id)
            activity = transition_activity(calibration)
            calibration_rows = []
            def calibration_duration(seconds):
                try: total = max(0, int(seconds))
                except (TypeError, ValueError): return "–"
                hours, rem = divmod(total, 3600); minutes, secs = divmod(rem, 60)
                if hours: return f"{hours} h {minutes:02d} min"
                if minutes: return f"{minutes} min {secs:02d} s"
                return f"{secs} s"
            start = max(0, len(calibration) - 10)
            for idx in range(len(calibration) - 1, start - 1, -1):
                point = calibration[idx]
                delta = activity[idx] if idx < len(activity) else None
                try: stamp = time.strftime("%d.%m.%Y · %H:%M", time.localtime(float(point.get("timestamp", 0))))
                except (TypeError, ValueError, OSError): stamp = "–"
                try: volts = f'{float(point.get("battery_voltage_v")):.3f} V'
                except (TypeError, ValueError): volts = "–"
                try: pct = f'{int(round(float(point.get("estimated_battery_percent"))))} %'
                except (TypeError, ValueError): pct = "–"
                if delta:
                    awake = calibration_duration(delta.get("awake_seconds")) if "awake_seconds" in delta else "–"
                    wakes = str(delta.get("wake_count", "–"))
                    refreshes = str(delta.get("refresh_count", "–"))
                    elapsed = calibration_duration(delta.get("elapsed_seconds")) if "elapsed_seconds" in delta else "–"
                    activity_text = f'{elapsed} vergangen · {awake} wach · {wakes} Wakes · {refreshes} Refreshes' + (' · ab Messbasis' if delta.get('partial_interval') else '')
                else:
                    activity_text = "–"
                if active_battery_curve:
                    derived_pct = history_reference_percent(point.get('battery_voltage_v'), battery)
                    reference_text = f'{int(round(derived_pct))} %' if derived_pct is not None else '–'
                    calibration_rows.append(f'<tr><td>{html.escape(stamp)}</td><td>{html.escape(volts)}</td><td>{html.escape(pct)}</td><td>{html.escape(reference_text)}</td><td>{html.escape(activity_text)}</td></tr>')
                else:
                    calibration_rows.append(f'<tr><td>{html.escape(stamp)}</td><td>{html.escape(volts)}</td><td>{html.escape(pct)}</td><td>{html.escape(activity_text)}</td></tr>')
            column_label = 'Node-Referenz V2' if active_battery_curve == NODE_CURVE_ID else 'Referenz V1'
            headings = f'<th>Zeitpunkt</th><th>Spannung</th><th>Node-Originalwert</th><th>{column_label}</th><th>seit %-Wechsel (Node)</th>' if active_battery_curve else '<th>Zeitpunkt</th><th>Spannung</th><th>Node-Schätzung</th><th>seit %-Wechsel</th>'
            calibration_html = '<p class="hint">Noch keine echte ADC-Messung für die Kalibrierhistorie gespeichert.</p>' if not calibration_rows else '<div class="rules-wrap"><table class="rules-table"><thead><tr>' + headings + '</tr></thead><tbody>' + ''.join(calibration_rows) + '</tbody></table></div>'
            if active_battery_curve == NODE_CURVE_ID:
                battery_note = (f'Live-Anzeige: Node-kalibrierte Prozentmeldung; 100-%-Referenz {node_full_voltage(battery):.3f} V. '
                                'Master-Vergleich: 3,100 V = 0 %, obere Grenze vom Node. Historische Vergleiche verwenden die aktuelle '
                                'Referenz, die gespeicherten Originalwerte bleiben unverändert.')
            elif active_battery_curve:
                battery_note = ('Master-Anzeige: bisherige EE04-Referenzkurve V1 (3,00–4,20 V). '
                                'Warte auf battery_full_voltage_v vom ESP für die Nodekalibrierung V2 (3,100 V = 0 %). Originalwerte bleiben erhalten.')
            else:
                battery_note = 'Nur echte ADC-Messungen. Die vom Node gemeldete Prozentkurve wird nicht automatisch geändert.'
            csv_links = f'<a href="/battery-history.csv?device={urllib.parse.quote(selected_id)}">Originaldaten als CSV exportieren</a>'
            if active_battery_curve:
                csv_links += (f' · <a href="/battery-history.csv?device={urllib.parse.quote(selected_id)}&amp;curve={active_battery_curve}">CSV mit aktueller Referenz vergleichen</a>')
            battery_html = '<section><h2>Akku &amp; Kalibrierung</h2><div class="node-diag-summary">' + battery_row_html + '</div><p class="hint">' + html.escape(battery_note) + '</p>' + calibration_html + '<p>' + csv_links + '</p></section>'

        # esp60+ wake timing: persisted in the canonical node diagnostics file.
        # Values are measurement-only and never feed scheduling/control logic.
        wake_rows = [dict(x) for x in node_diag.get("wake_timings", []) if isinstance(x, dict)]
        wake_timing_html = ""
        if wake_rows:
            last_wake = wake_rows[-1]
            def wt_ms(row, key):
                try: return f'{max(0, int(row.get(key, 0) or 0))} ms'
                except (TypeError, ValueError): return "–"
            def wt_count(row, key):
                try: return str(max(0, int(row.get(key, 0) or 0)))
                except (TypeError, ValueError): return "–"
            last_rows = [
                ("Wake gesamt", wt_ms(last_wake, "wake_total_ms")),
                ("WiFi verbunden bei", wt_ms(last_wake, "wifi_connected_ms") + " nach Boot"),
                ("HELLO gesamt / Aufrufe", wt_ms(last_wake, "hello_total_ms") + " · " + wt_count(last_wake, "hello_calls")),
                ("Frame-Pulls gesamt / Aufrufe", wt_ms(last_wake, "pull_total_ms") + " · " + wt_count(last_wake, "pull_calls")),
                ("Render-Barrier", wt_ms(last_wake, "render_wait_ms")),
                ("Display-Refresh", wt_ms(last_wake, "refresh_ms") + " · " + wt_count(last_wake, "refreshes") + " Refresh(es)"),
                ("Grund", ndv(last_wake.get("reason"))),
                ("Sleep", ndv(last_wake.get("sleep_seconds")) + " s"),
                ("Frame", nd_hash(last_wake.get("frame_id"))),
                ("Zeitpunkt", nd_time(last_wake.get("timestamp"))),
            ]
            last_html = ''.join(f'<div class="node-diag-row"><span>{html.escape(label)}</span><strong>{value}</strong></div>' for label, value in last_rows)
            def avg_group(rows):
                keys=("wake_total_ms","hello_total_ms","pull_total_ms","render_wait_ms","refresh_ms")
                out={}
                for key in keys:
                    vals=[]
                    for row in rows:
                        try: vals.append(max(0, int(row.get(key,0) or 0)))
                        except (TypeError,ValueError): pass
                    out[key]=int(round(sum(vals)/len(vals))) if vals else 0
                return out
            aggregate_rows=[]
            for limit in (10,50):
                sample=wake_rows[-limit:]
                if not sample: continue
                groups=[("Alle", sample), ("mit Refresh", [r for r in sample if int(r.get("refreshes",0) or 0)>0]), ("ohne Refresh", [r for r in sample if int(r.get("refreshes",0) or 0)==0])]
                reasons={str(r.get("reason","") or "unbekannt") for r in sample}
                groups.extend((f'Grund: {reason}', [r for r in sample if str(r.get("reason","") or "unbekannt")==reason]) for reason in sorted(reasons))
                for label, rows in groups:
                    if not rows: continue
                    avg=avg_group(rows)
                    aggregate_rows.append('<tr><td>'+str(limit)+'</td><td>'+html.escape(label)+'</td><td>'+str(len(rows))+'</td><td>'+str(avg["wake_total_ms"])+' ms</td><td>'+str(avg["render_wait_ms"])+' ms</td><td>'+str(avg["pull_total_ms"])+' ms</td><td>'+str(avg["refresh_ms"])+' ms</td></tr>')
            aggregate_html='<div class="rules-wrap"><table class="rules-table"><thead><tr><th>Fenster</th><th>Gruppe</th><th>Wakes</th><th>Ø gesamt</th><th>Ø Barrier</th><th>Ø Pull</th><th>Ø Refresh</th></tr></thead><tbody>'+''.join(aggregate_rows)+'</tbody></table></div>'
            wake_timing_html='<section><h2>Wake-Timing</h2><p class="hint">Messdaten des ESP. „WiFi verbunden bei“ ist der Zeitpunkt relativ zum Boot, nicht die WLAN-Verbindungsdauer.</p><h3>Letzter Wake</h3><div class="node-diag-summary">'+last_html+'</div><h3>Durchschnitt</h3>'+aggregate_html+f'<p><a href="/wake-timing.csv?device={urllib.parse.quote(selected_id)}">Wake-Timing als CSV exportieren</a></p></section>'

        history_cards = []
        for item in reversed(events):
            if not isinstance(item, dict):
                continue
            category = str(item.get("category", "Ereignis") or "Ereignis").upper()
            result = str(item.get("result", "") or "")
            stage = str(item.get("stage", "") or "")
            meta = " · ".join(part for part in (stage, result) if part)
            history_cards.append(
                '<article class="node-event">'
                f'<div class="node-event-head"><time>{nd_time(item.get("timestamp"))}</time><b>{html.escape(category)}</b></div>'
                f'{f"<div class=\"node-event-result\">{html.escape(meta)}</div>" if meta else ""}'
                f'<div class="node-event-grid">{event_detail(item)}</div></article>'
            )
        history_html = "".join(history_cards) if history_cards else '<p class="hint">Keine Diagnosehistorie empfangen.</p>'
        raw_history = html.escape(json.dumps(events, ensure_ascii=False, indent=2)) if events else "Keine Diagnosehistorie empfangen."
        support = html.escape(node_support_text(diag_store.private_dir, selected_id))
        node_diagnostic_html = battery_html + wake_timing_html + (
            '<section><h2>ESP / Power-Diagnose</h2><p class="hint">Persistente Diagnose dieses ESP-/Deep-Sleep-Nodes. Keine Secrets oder Frameinhalte.</p>'
            f'<div class="node-diag-summary">{row_html}</div>'
            '<details class="node-history" open><summary>Diagnosehistorie</summary>'
            f'<div class="node-event-list">{history_html}</div>'
            f'<details class="node-raw"><summary>Rohdaten anzeigen</summary><pre>{raw_history}</pre></details></details>'
            f'<details><summary>Diagnose als Text kopieren</summary><pre id="node-diagnostic-copy">{support}</pre>'
            '<button type="button" id="node-diagnostic-copy-button">In Zwischenablage kopieren</button>'
            '<script>(function(){var b=document.getElementById("node-diagnostic-copy-button"),e=document.getElementById("node-diagnostic-copy");if(!b||!e)return;b.addEventListener("click",async function(){var t=e.innerText||e.textContent||"";try{if(!navigator.clipboard||!navigator.clipboard.writeText)throw new Error("clipboard unavailable");await navigator.clipboard.writeText(t);b.textContent="Kopiert ✓";}catch(x){var a=document.createElement("textarea");a.value=t;a.setAttribute("readonly","");a.style.position="fixed";a.style.opacity="0";document.body.appendChild(a);a.select();var ok=false;try{ok=document.execCommand("copy");}catch(y){}document.body.removeChild(a);b.textContent=ok?"Kopiert ✓":"Kopieren fehlgeschlagen";}setTimeout(function(){b.textContent="In Zwischenablage kopieren";},1800);});})();</script></details></section>'
        )
    if cluster is not None and cluster.standby_master_id:
        transfer_diagnostic_html = (
            '<section><h2>Standby / Notfallübernahme</h2>'
            f'<p>Aktiver Master: <code>{html.escape(cluster.active_master_id)}</code></p>'
            f'<p>Standby: <code>{html.escape(cluster.standby_master_id)}</code> · Authority-Epoch {cluster.master_epoch}</p>'
            '<p class="hint">Die Authority-Epoch ändert sich nur bei einer bestätigten Master-Übergabe oder Notfallübernahme, nicht täglich.</p></section>'
        )
    diagnostic_body = f'''{note}
<section><h2>Status</h2><div>{cards_html}</div></section>
{(f'<section><h2>Hardwaretests</h2><p class="hint">Modul- und Anzeigevorschauen findest du unter „Anzeige“. Hier bleiben nur technische Funktionstests des Masters.</p><form method="post" action="/test"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_id, quote=True)}"><div class="test-grid"><button type="submit" name="test_action" value="backlight">Frontlicht</button><button type="submit" name="test_action" value="touch">Buttons</button></div></form></section>' + (f'<section><h2>Home Assistant</h2><p class="hint">Verbindung und Entitätenerkennung nur hier bewusst erneut prüfen.</p><form method="post" action="/diagnostics/reload"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_id, quote=True)}"><button type="submit">Verbindung prüfen und Entitäten erkennen</button></form></section>' if home_assistant_enabled(data) else '') if selected_is_local_master else '')}
{maintenance_ui_html}
{node_diagnostic_html}
{(module_rules_html if selected_is_local_master else "")}
{(transfer_diagnostic_html + f'<details class="technical-details"><summary>Technische Details</summary><p class="hint">Diese Angaben sind nur für Fehlersuche oder Support gedacht.</p><pre>{technical}</pre></details>' if selected_is_local_master else '')}
</div>{diagnostic_action_bar}'''
    return _render_master_shell(
        active_page="diagnostics", body_html=diagnostic_body, data=data,
        username=username, csrf_token=csrf_token, current_device_id=selected_id,
        extra_css='.health-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:8px 20px;padding:12px 0;border-bottom:1px solid var(--line)}.health-row details{grid-column:1/-1}.test-grid{display:flex;flex-wrap:wrap;gap:8px}.restore-form{margin-top:18px;display:grid;gap:10px;justify-items:start;max-width:760px}.restore-form label{display:grid;gap:8px;width:100%;margin:0}.restore-form input[type=file]{display:block;width:100%;max-width:100%;margin:0}.rules-wrap{overflow-x:auto}.rules-table{width:100%;border-collapse:collapse;background:white;font-size:.82rem}.rules-table th,.rules-table td{text-align:left;vertical-align:top;padding:9px 8px;border-bottom:1px solid var(--line)}.rules-table th{font-weight:750}.node-diag-summary{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 28px;margin:14px 0 24px}.node-diag-row{display:grid;grid-template-columns:minmax(130px,.85fr) minmax(0,1.15fr);gap:14px;padding:9px 0;border-bottom:1px solid var(--line);align-items:baseline}.node-diag-row span{color:var(--muted);font-size:.82rem}.node-diag-row strong{font-size:.82rem;overflow-wrap:anywhere}.node-event-list{display:grid;gap:10px}.node-event{background:white;border:1px solid var(--line);padding:12px 14px}.node-event-head{display:flex;justify-content:space-between;gap:16px;align-items:baseline}.node-event-head time{font-size:.78rem;color:var(--muted)}.node-event-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px 22px}.node-event-field{display:grid;grid-template-columns:minmax(105px,.8fr) minmax(0,1.2fr);gap:10px;font-size:.76rem}pre{white-space:pre-wrap;word-break:break-word;background:white;border:1px solid var(--line);padding:12px}@media(max-width:780px){.node-diag-summary,.node-event-grid{grid-template-columns:1fr}}', extra_script="<script>const rf=document.getElementById('diagnostics-restore-form'),rfile=document.getElementById('diagnostics-backup-file'),rdata=document.getElementById('diagnostics-backup-data');rf?.addEventListener('submit',async event=>{event.preventDefault();if(!rfile.files?.length)return;const bytes=new Uint8Array(await rfile.files[0].arrayBuffer());let binary='';const chunk=0x8000;for(let i=0;i<bytes.length;i+=chunk)binary+=String.fromCharCode(...bytes.subarray(i,i+chunk));rdata.value=btoa(binary);window.CURNTPageContext?.capture();window.CURNTPageLoader?.show();rf.submit();});</script>",
    )

def system_timezone() -> str:
    """Return the configured OS timezone without guessing."""
    timezone_file = Path("/etc/timezone")
    if timezone_file.exists():
        value = timezone_file.read_text(encoding="utf-8", errors="ignore").strip()
        if value in TIMEZONE_SET:
            return value
    try:
        target = Path("/etc/localtime").resolve()
        marker = "/usr/share/zoneinfo/"
        if marker in str(target):
            value = str(target).split(marker, 1)[1]
            if value in TIMEZONE_SET:
                return value
    except OSError:
        pass
    return ""
def render_setup_wizard(step: int = 0, message: str = "", discovered_nodes: list | None = None) -> str:
    from curnt.edition import is_core
    core = is_core()
    step = max(0, min(5, int(step)))
    if core:
        step = {2: 3, 4: 5}.get(step, step)
    state = load_setup_state()
    hardware = dict(state.get("hardware", {}))
    access = dict(state.get("access", {}))
    selected = set(state.get("modules", []))
    display = dict(state.get("display", {}))
    progress = "" if step == 0 else "".join(
        f'<div class="step {"active" if number == step else "done" if number < step else ""}"><b>{(number+1)//2 if core else number}</b><span>{html.escape(label)}</span></div>'
        for number, label in ([(1,"Dieses CURNT"),(3,"Verbindung"),(5,"Fertig")] if core else enumerate(SETUP_STEPS, 1))
    )
    msg = f'<div class="msg">{html.escape(message)}</div>' if message else ""
    discovered_nodes = list(discovered_nodes or [])
    if step == 0:
        body = """<h1>CURNT einrichten</h1><p>Ist dies eine neue Installation oder möchtest du eine vorhandene CURNT-Konfiguration wiederherstellen?</p>
        <div class="setup-choice"><a class="button-choice" href="/?step=1"><b>Neue Installation</b><small>CURNT Schritt für Schritt neu einrichten.</small></a>
        <form method="post" action="/setup-restore" id="setup-restore-form"><label class="button-choice"><b>Backup wiederherstellen</b><small>CURNT-Backup-ZIP auswählen. Bei vollständigem Backup wird der restliche Assistent übersprungen.</small><input type="file" id="setup-backup-file" accept=".zip,application/zip" required></label><input type="hidden" name="backup_data" id="setup-backup-data"><button type="submit">Backup laden</button></form></div>"""
    elif step == 1:
        language = str(state.get("language", "de"))
        masters = [node for node in discovered_nodes if str(getattr(node, "role", "")).strip().lower() == "active"]
        if masters:
            cards = "".join(
                f'<div class="info"><b>Vorhandener CURNT-Verbund gefunden</b><br>{html.escape(getattr(node, "name", "CURNT Master"))}'
                + ((" · " + html.escape(getattr(node, "room", ""))) if getattr(node, "room", "") else "")
                + f'<br><small>{html.escape(getattr(node, "host", ""))} · {html.escape(getattr(node, "firmware", ""))}</small></div>'
                for node in masters
            )
            cluster_hint = cards + '<p class="hint">Wenn dieses Gerät dem vorhandenen Verbund beitreten soll, wählst du im nächsten Schritt „Weiteres CURNT-Display“. Globale Einstellungen werden künftig über den Master geführt; der Pairing-Code wird nur einmal am Satellite erzeugt und am Master eingegeben.</p>'
        else:
            cluster_hint = '<div class="info"><b>Kein bestehender CURNT-Master gefunden.</b><br><small>Du kannst normal fortfahren. Falls Discovery im Netzwerk blockiert ist, bleibt die manuelle Verbindung später möglich.</small></div>'
        explicit_role = str(state.get("multi_role", "")).strip().lower()
        default_role = explicit_role or ("satellite" if masters and supports_local_pi_hardware() else "master")
        satellite_option = ('<option value="satellite"' + (' selected' if default_role == "satellite" else '') + '>Diesem Verbund beitreten / weiteres CURNT</option>') if supports_local_pi_hardware() else ''
        master_label = "Eigenständigen neuen CURNT-Verbund erstellen" if masters else "Zentrales CURNT / Master"
        profile = str(state.get("installation_profile", "home_assistant"))
        body = f"""<h1>Dieses CURNT</h1><p>Name, Standort und Aufgabe dieses Geräts. Die Sprache gilt für Webinterface und E-Paper.</p>{cluster_hint}<label>Sprache / Language<select name="language"><option value="de"{' selected' if language=='de' else ''}>Deutsch</option><option value="en"{' selected' if language=='en' else ''}>English</option></select></label><div class="grid"><label>Name dieses CURNT<input name="device_name" data-save-scope="device" maxlength="60" value="{html.escape(str(state.get('device_name','CURNT')),quote=True)}" required><small>Erscheint auch auf dem Splashscreen.</small></label><label>Raum<input name="device_room" data-save-scope="device" maxlength="60" value="{html.escape(str(state.get('device_room','')),quote=True)}" placeholder="Optional"><small>Raum oder Standort dieses CURNT.</small></label></div><label>Wie soll dieses CURNT verwendet werden?<select name="multi_role"><option value="master"{' selected' if default_role=='master' else ''}>{html.escape(master_label)}</option>{satellite_option}</select><small>{'Ein vorhandener Verbund wurde erkannt. Beitreten ist der sichere Standard; ein neuer Master erzeugt einen getrennten Verbund.' if masters else 'Das zentrale CURNT verwaltet Daten, Module und verbundene Displays.'}</small></label><label>Startprofil<select name="installation_profile"><option value="home_assistant"{' selected' if profile!='meshcore' else ''}>Home Assistant</option></select><small>Home Assistant ist der bisherige Standard und kann zusätzlich MeshCore verwenden. MeshCore startet ohne Home-Assistant-Abhängigkeit; Home Assistant kann später ergänzt werden.</small></label>"""
    elif step == 2:
        panel = str(hardware.get("panel", ""))
        body = f"""<h1>Hardware</h1><p>Beschreibe nur die Hardware, die tatsächlich an diesem CURNT angeschlossen ist. Technische Feineinstellungen können später unter Gerät geändert werden.</p>
{("<label class=\"module\"><input id=\"setup-local-display\" type=\"checkbox\" name=\"local_display_enabled\"" + (" checked" if bool(hardware.get("local_display_enabled",True)) else "") + "><span><b>Lokales E-Paper verwenden</b><small>Beim Master optional. Ohne Haken arbeitet CURNT headless und steuert nur Remote-Displays.</small></span></label><div id=\"setup-local-hardware\" style=\"margin-top:16px\">") if supports_local_pi_hardware() else "<input type=\"hidden\" name=\"local_display_enabled\" value=\"\"><div id=\"setup-local-hardware\" hidden>"}<label>E-Ink-Panel<select id="setup-panel" name="panel"><option value="" disabled{" selected" if not panel else ""}>Bitte auswählen</option><option value="waveshare_7in5_v2"{" selected" if panel=="waveshare_7in5_v2" else ""}>Waveshare 7,5 Zoll V2</option><option value="waveshare_7in5b_v1"{" selected" if panel=="waveshare_7in5b_v1" else ""}>Waveshare 7,5 Zoll B V1 · 640×384 · Schwarz/Weiß/Rot</option><option value="waveshare_7in5b_v2"{" selected" if panel=="waveshare_7in5b_v2" else ""}>Waveshare 7,5 Zoll B V2 · Schwarz/Weiß/Rot</option><option value="gooddisplay_gdey075t7"{" selected" if panel=="gooddisplay_gdey075t7" else ""}>Good Display GDEY075T7</option></select><small>Nur relevant, wenn an diesem Pi tatsächlich ein lokales E-Paper hängt.</small></label>
        <div class="grid"><label>HAT-Revision<select name="hat_revision"><option value="2.3">Rev2.3</option><option value="2.2">Rev2.2 / älter</option></select></label><label>Beleuchtung<select name="lighting"><option value="none">Keine</option><option value="cob">COB</option><option value="sk6812">SK6812</option></select></label><label>Tasten<select name="touch_count"><option value="0">Keine</option><option value="1">1 Sensor</option><option value="2">2 Sensoren</option></select></label></div></div>"""
    elif step == 3:
        tz = _ws.system_timezone() or str(dict(state.get("access", {})).get("timezone", "Europe/Berlin"))
        tz_options = "".join(f'<option value="{html.escape(z, quote=True)}"{" selected" if z == tz else ""}>{html.escape(z)}</option>' for z in TIMEZONES)
        tz_html = f'<div class="info">Systemzeitzone automatisch erkannt: <b>{html.escape(tz)}</b> · kann hier korrigiert werden.</div><label>Systemzeitzone<select name="timezone" required>{tz_options}</select><small>CURNT ändert damit die Zeitzone des Betriebssystems. Die Uhrzeit selbst bleibt über die System-Zeitsynchronisation synchronisiert.</small></label>'
        satellite_setup = str(state.get("multi_role", "master")) == "satellite"
        mesh_profile = str(state.get("installation_profile", "home_assistant")) in {"meshcore", "spotify_only"}
        ha_part = (
            '<div class="info"><b>Datenquellen werden vom Master bereitgestellt.</b><br><small>Auf diesem Satellite werden Datenquellen nicht doppelt eingerichtet.</small></div>'
            if satellite_setup else
            (('<div class="info"><b>Spotify ohne Home Assistant.</b><br><small>Home Assistant kann später unter System hinzugefügt werden.</small></div>' if core else '<div class="info"><b>MeshCore ohne Home Assistant.</b><br><small>Home Assistant kann später unter System hinzugefügt werden, ohne den CURNT-Verbund neu einzurichten.</small></div>') if mesh_profile else
            f'<h2>Home Assistant</h2><label>Long-Lived Access Token<input type="password" name="ha_token" value="{html.escape(str(access.get("token","")),quote=True)}" required><small>In Home Assistant unter Benutzerprofil → Sicherheit → Long-Lived Access Tokens → Token erstellen. <a href="https://www.home-assistant.io/docs/authentication/" target="_blank" rel="noopener noreferrer">Home-Assistant-Hilfe öffnen ↗</a></small></label><details><summary>Home-Assistant-Adresse ändern</summary><label>Adresse<input name="ha_url" value="{html.escape(str(access.get("url","http://homeassistant.local:8123")),quote=True)}" required><small>Standard: homeassistant.local:8123.</small></label></details>')
        )
        body = f"""<h1>Verbindung</h1>{tz_html}
        <h2>CURNT-Zugang</h2><div class="grid"><label>Benutzername<input name="username" required autocomplete="username"></label><label>Passwort<input type="password" name="password" minlength="10" required autocomplete="new-password"></label><label>Passwort wiederholen<input type="password" name="password_repeat" minlength="10" required autocomplete="new-password"></label></div>{ha_part}"""
    elif step == 4:
        mesh_profile = str(state.get("installation_profile", "home_assistant")) == "meshcore" and str(state.get("multi_role", "master")) != "satellite"
        if mesh_profile:
            paired = str(state.get("mesh_companion_id", "")).strip()
            rows = []
            for item in state.get("mesh_scan", []):
                if not isinstance(item, dict) or str(item.get("protocol", "")) != "meshcore":
                    continue
                address = html.escape(str(item.get("address", "")), quote=True)
                name = html.escape(str(item.get("name", "MeshCore Companion")), quote=True)
                rows.append('<label class="module"><span><b>'+name+'</b><small>'+address+'</small></span><button type="submit" name="setup_mesh_pair_address" value="'+address+'">Koppeln</button></label>')
            found = "".join(rows) or '<p class="hint">Noch kein MeshCore-Companion aus diesem Scan ausgewählt.</p>'
            paired_text = ('Companion gekoppelt: ' + html.escape(paired)) if paired else 'Noch kein Companion gekoppelt'
            body = '<h1>MeshCore</h1><p>Suche den Bluetooth-Companion, der diesem CURNT-Master die MeshCore-Nachrichten liefert.</p><div class="info"><b>'+paired_text+'</b></div><button type="submit" name="setup_mesh_action" value="scan">Bluetooth durchsuchen</button><div class="modules" style="margin-top:16px">'+found+'</div><p class="hint">Du kannst auch ohne Companion fortfahren und ihn später unter Gerät → Hardware koppeln.</p>'
        else:
            cards = "".join(f'<label class="module"><input type="checkbox" name="module" value="{mid}"{" checked" if mid in selected else ""}><span><b>{html.escape(label)}</b><small>{html.escape(desc)}</small></span></label>' for mid,label,desc in MODULES)
            ha_status = str(state.get("ha_status", "nicht geprüft"))
            body = f"""<h1>Module</h1><p>Wähle nur, was du verwenden möchtest. CURNT ordnet bekannte Home-Assistant-Integrationen und Entitäten später automatisch zu; keine Entity-IDs im Erstsetup.</p><div class="info">Home Assistant: <b>{html.escape(ha_status)}</b></div><div class="modules">{cards}</div>"""
    else:
        panel_labels={"waveshare_7in5_v2":"Waveshare 7,5 Zoll V2","waveshare_7in5b_v1":"Waveshare 7,5 Zoll B V1 · 640×384 · Schwarz/Weiß/Rot","waveshare_7in5b_v2":"Waveshare 7,5 Zoll B V2 · Schwarz/Weiß/Rot","gooddisplay_gdey075t7":"Good Display GDEY075T7"}
        names={mid:label for mid,label,_ in MODULES}
        module_text=", ".join(names.get(mid,mid) for mid in state.get("modules",[])) or "Keine"
        satellite_setup = str(state.get("multi_role", "master")) == "satellite"
        if satellite_setup:
            body=f"""<h1>Prüfen & fertig</h1><p>Dieser Raspberry Pi wird als Satellite eingerichtet. Globale Datenquellen, Home Assistant, Module, Anzeige-Design und Refreshregeln kommen nach der Kopplung ausschließlich vom Master.</p><div class="summary"><div><span>CURNT</span><b>{html.escape(str(state.get('device_name','CURNT')))}</b></div><div><span>Raum</span><b>{html.escape(str(state.get('device_room','')) or '–')}</b></div><div><span>Rolle</span><b>Satellite</b></div><div><span>Lokales Display</span><b>{html.escape(panel_labels.get(str(hardware.get('panel','')),'–'))}</b></div></div><div class="info"><b>Nach Abschluss nur noch mit dem Master koppeln.</b><br>Danach übernimmt der Master Displayinhalt, Module, Presentation und Refreshlogik. Die physische Hardware dieses CURNT bleibt weiterhin lokal konfiguriert.</div>"""
        else:
            profile_summary = ('<div><span>Profil</span><b>MeshCore</b></div>' if str(state.get("installation_profile","home_assistant"))=="meshcore" else '<div><span>Home Assistant</span><b>'+html.escape(str(state.get("ha_status","nicht geprüft")))+'</b></div>')
            body=f"""<h1>Prüfen & fertig</h1><p>CURNT hat alles automatisch übernommen, was zuverlässig aus dem System ermittelt werden konnte.</p><div class="summary"><div><span>Display</span><b>{html.escape(panel_labels.get(str(hardware.get("panel","")),"–") if bool(hardware.get("local_display_enabled",True)) else "Kein lokales Display (headless)")}</b></div><div><span>Zeitzone</span><b>{html.escape(str(access.get("timezone") or _ws.system_timezone() or "nicht erkannt"))}</b></div>{profile_summary}<div><span>Module</span><b>{html.escape(module_text)}</b></div><div><span>Modus</span><b>{html.escape("CURNT Mode" if display.get("mode")=="curnt" else "Overview Mode")}</b></div></div><div class="info"><b>Danach zuerst die Module konfigurieren.</b><br>Bis mindestens ein Modul vollständig eingerichtet ist, zeigt das Display einen entsprechenden CURNT-Hinweis.</div>"""
    if core:
        if step == 1:
            language = str(state.get("language", "en"))
            profile = str(state.get("installation_profile", "home_assistant"))
            body = f"""<h1>Dieses CURNT</h1><p>CURNT Core Edition · zentraler Master für Badgeware.</p><label>Sprache / Language<select name="language"><option value="de"{' selected' if language=='de' else ''}>Deutsch</option><option value="en"{' selected' if language=='en' else ''}>English</option></select></label><label>Name dieses CURNT<input name="device_name" maxlength="60" value="{html.escape(str(state.get('device_name','CURNT')),quote=True)}" required></label><label>Raum<input name="device_room" maxlength="60" value="{html.escape(str(state.get('device_room','')),quote=True)}"></label><input type="hidden" name="multi_role" value="master"><label>Datenquellen<select name="installation_profile"><option value="home_assistant"{' selected' if profile=='home_assistant' else ''}>Home Assistant + Spotify</option><option value="spotify_only"{' selected' if profile=='spotify_only' else ''}>Spotify ohne Home Assistant</option></select></label>"""
        elif step == 5:
            body = f"""<h1>Prüfen &amp; fertig</h1><div class="summary"><div><span>CURNT</span><b>{html.escape(str(state.get('device_name','CURNT')))}</b></div><div><span>Home Assistant</span><b>{html.escape(str(state.get('ha_status','–')))}</b></div><div><span>Zeitzone</span><b>{html.escape(str(access.get('timezone','–')))}</b></div></div><p>Danach unter System Spotify autorisieren und im CURNT-Verbund Badgeware hinzufügen.</p>"""
    if step == 0:
        return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT Setup</title><link rel="icon" href="/favicon.png" type="image/png"><style>{SORA_CSS}
        :root{{--bg:#f7f7f3;--paper:#fff;--ink:#0c0c0b;--muted:#66665f;--line:#d7d7ce}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:Sora,system-ui,sans-serif}}main{{max-width:760px;margin:0 auto;padding:52px 28px}}.logo{{font-size:34px;font-weight:800;margin-bottom:42px}}h1{{font-size:36px;margin:0 0 10px}}p,small{{color:var(--muted);line-height:1.5}}.msg{{border:1px solid var(--ink);padding:12px;margin:18px 0}}.setup-choice{{display:grid;gap:14px;margin-top:30px}}.button-choice{{display:grid;gap:5px;border:1px solid var(--ink);padding:20px;background:#fff;color:var(--ink);text-decoration:none;cursor:pointer}}.button-choice b{{font-size:1.15rem}}input[type=file]{{margin-top:10px}}button{{margin-top:10px;border:1px solid var(--ink);background:var(--ink);color:#fff;padding:12px 18px;font:inherit;font-weight:700;cursor:pointer}}{PAGE_LOADER_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body><main>{PAGE_LOADER_HTML}<div class="logo">{"CURNT. Core Edition" if core else "CURNT."}</div>{msg}{body}</main>{PAGE_LOADER_SCRIPT}<script>
        const form=document.getElementById('setup-restore-form');const file=document.getElementById('setup-backup-file');const hidden=document.getElementById('setup-backup-data');
        form?.addEventListener('submit',async event=>{{event.preventDefault();if(!file.files?.length)return;const bytes=new Uint8Array(await file.files[0].arrayBuffer());let binary='';const chunk=0x8000;for(let i=0;i<bytes.length;i+=chunk)binary+=String.fromCharCode(...bytes.subarray(i,i+chunk));hidden.value=btoa(binary);window.CURNTPageLoader?.show();form.submit();}});
        </script></body></html>"""
    back = '<button class="secondary" type="submit" name="direction" value="back">Zurück</button>' if step > 1 else ""
    next_label = "Grundinstallation abschließen" if step == 5 else "Weiter"
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT Setup</title><link rel="icon" href="/favicon.png" type="image/png"><style>{SORA_CSS}
    :root{{--bg:#f7f7f3;--paper:#fff;--ink:#0c0c0b;--muted:#66665f;--line:#d7d7ce}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:Sora,system-ui,sans-serif}}main{{max-width:900px;margin:0 auto;padding:42px 28px 70px}}.logo{{font-size:32px;font-weight:800;margin-bottom:36px}}.progress{{display:grid;grid-template-columns:repeat({3 if core else 5},1fr);gap:8px;margin-bottom:44px}}.step{{border-top:2px solid var(--line);padding-top:10px;color:var(--muted);display:flex;gap:8px;align-items:baseline}}.step.active,.step.done{{border-color:var(--ink);color:var(--ink)}}.step span{{font-size:12px}}h1{{font-size:34px;margin:0 0 8px}}p{{color:var(--muted);line-height:1.55;margin:0 0 26px}}form{{background:var(--paper);border:1px solid var(--line);padding:28px}}label{{display:grid;gap:7px;font-weight:600;margin:0 0 18px}}input,select{{font:inherit;padding:12px;border:1px solid var(--line);background:#fff}}small{{font-weight:400;color:var(--muted)}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}.modules{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}}.module{{display:flex;align-items:flex-start;gap:10px;border:1px solid var(--line);padding:14px;margin:0}}.module span{{display:grid;gap:3px}}.info,.msg{{padding:13px 15px;border:1px solid var(--line);margin:0 0 20px}}.msg{{border-color:var(--ink)}}.actions{{display:flex;justify-content:space-between;gap:12px;margin-top:28px}}button{{font:inherit;font-weight:700;border:1px solid var(--ink);background:var(--ink);color:#fff;padding:12px 18px;cursor:pointer}}button.secondary{{background:#fff;color:var(--ink)}}.summary{{display:grid;gap:0;border-top:1px solid var(--line)}}.summary div{{display:grid;grid-template-columns:180px 1fr;padding:10px 0;border-bottom:1px solid var(--line)}}.summary span{{color:var(--muted)}}@media(max-width:700px){{.grid,.modules{{grid-template-columns:1fr}}.step span{{display:none}}}}{PAGE_LOADER_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body><main>{PAGE_LOADER_HTML}<div class="logo">{"CURNT. Core Edition" if core else "CURNT."}</div><div class="progress">{progress}</div>{msg}<form method="post" action="/setup"><input type="hidden" name="step" value="{step}">{body}<div class="actions">{back}<button type="submit" name="direction" value="next">{next_label}</button></div></form><script>const localDisplay=document.getElementById('setup-local-display');const localHardware=document.getElementById('setup-local-hardware');const setupPanel=document.getElementById('setup-panel');function syncLocalHardware(){{if(!localDisplay||!localHardware)return;localHardware.hidden=!localDisplay.checked;if(setupPanel)setupPanel.required=localDisplay.checked;}}localDisplay?.addEventListener('change',syncLocalHardware);syncLocalHardware();</script>{PAGE_LOADER_SCRIPT}</main></body></html>"""
def render_login(message: str = "") -> str:
    note = render_flash_message(message)
    from curnt.edition import is_core
    import base64
    logo = base64.b64encode((Path(__file__).resolve().parents[1]/'assets/m3ro-gray.png').read_bytes()).decode('ascii')
    edition = ' Core' if is_core() else ''
    return f'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT – Anmeldung</title><link rel="icon" href="/favicon.png" type="image/png"><style>{SORA_CSS}body{{font-family:Sora,system-ui,sans-serif;background:#f7f7f3;color:#0c0c0b;margin:0}}main{{max-width:420px;margin:12vh auto;padding:24px}}section{{background:transparent;border:0;padding:22px 0}}label{{display:block;font-weight:600;margin:14px 0}}input{{width:100%;box-sizing:border-box;padding:11px;margin-top:6px;border:1px solid #8e8e87;border-radius:0;background:white;font:inherit}}button{{padding:11px 18px;background:#0c0c0b;color:white;border:1px solid #0c0c0b;border-radius:0;font-weight:700;font:inherit}}.message{{border:1px solid #0c0c0b;padding:10px;background:white}}.login-logo{{font-size:54px;font-weight:800;letter-spacing:.035em;margin:0 0 28px}}body{{min-height:100vh;min-height:100dvh;display:flex;flex-direction:column}}main{{width:min(100%,468px);box-sizing:border-box;margin:12vh auto 0}}.m3ro-signature{{margin:auto auto 0;padding:24px 0 24px;display:flex;flex-direction:column;align-items:center;gap:2px}}.m3ro-signature img{{width:64px;height:auto;display:block}}.m3ro-version{{font-size:12px;color:#888}}@media(max-width:480px){{main{{margin:clamp(18px,7vh,64px) auto 0}}}}{PAGE_LOADER_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body><main>{PAGE_LOADER_HTML}<section><h1 class="login-logo">CURNT.</h1>{note}<form method="post" action="/login"><label>Benutzername<input name="username" autocomplete="username" required></label><label>Passwort<input type="password" name="password" autocomplete="current-password" required></label><button type="submit">Anmelden</button></form></section>{PAGE_LOADER_SCRIPT}</main><footer class="m3ro-signature"><img src="data:image/png;base64,{logo}" alt="M3ro"><span class="m3ro-version">Version {VERSION}{edition}</span></footer></body></html>'''
# Setup layout contract: id="setup-local-hardware" style="margin-top:16px"


def render_master_system_page(data: dict, username: str, csrf_token: str, message: str = "", current_device_id: str = "", session_id: str | None = None, *, integrations: bool = False) -> str:
    """Render the master System page as a standalone server-side document.

    Unlike the main assistant document this view has no page-section/data-page
    routing and does not depend on activatePage() JavaScript.
    """
    data = (data or read_private())
    base_data = read_private()
    store = store_for(CONFIG_PATH)
    identity = store.node_identity()
    if identity is None:
        device_cfg = dict(base_data.get("device", {}))
        identity, _, _, _ = store.ensure_node(
            name=str(device_cfg.get("name", "CURNT")),
            room=str(device_cfg.get("room", "")),
        )
    requested = str(current_device_id or identity.device_id)
    selected_device, selected_data = device_context(CONFIG_PATH, base_data, requested)

    role = store.local_role()
    local_display_cfg = store.display_config(identity.device_id)
    local_display_enabled = bool(dict(local_display_cfg.get("display", {})).get("enabled", True))
    if role == "satellite":
        operation_mode = "Satellite"
    elif role == "standby":
        operation_mode = "Standby-Master"
    elif role == "active":
        operation_mode = "Master" if local_display_enabled else "Headless"
    else:
        operation_mode = "Eigenständig" if local_display_enabled else "Headless"

    timezone = str(_get(selected_data, "local", "timezone", default=system_timezone() or "Europe/Berlin"))
    if timezone not in TIMEZONE_SET:
        timezone = system_timezone() or "Europe/Berlin"
    timezone_options = "".join(
        f'<option value="{html.escape(zone, quote=True)}"{" selected" if zone == timezone else ""}>{html.escape(zone)}</option>'
        for zone in TIMEZONES
    )
    language = str(_get(selected_data, "local", "language", default="de"))
    daily_reboot_enabled = bool(_get(selected_data, "system", "daily_reboot_enabled", default=True))
    ha_url = str(_get(selected_data, "home_assistant", "url", default=""))
    ha_enabled = home_assistant_enabled(selected_data)
    note = render_flash_message(message)
    device_query = "?device=" + urllib.parse.quote(selected_device.device_id)

    update_cache = CONFIG_PATH.with_name("update_available.json")
    update_release = None
    try:
        if update_cache.is_file():
            candidate = json.loads(update_cache.read_text(encoding="utf-8"))
            from curnt.update_release import repository, _version
            if (isinstance(candidate, dict) and candidate.get("repository") == repository()
                    and _version(str(candidate.get("version", ""))) > _version(VERSION)):
                update_release = candidate
    except Exception:
        update_release = None
    update_result = ""
    result_path = CONFIG_PATH.with_name("update_result")
    try:
        if result_path.is_file():
            result_lines = result_path.read_text(encoding="utf-8").splitlines()
            if len(result_lines) > 1:
                update_result = " ".join(result_lines[1:]).strip()
    except Exception:
        update_result = ""
    can_master_update = role in {"active", "standalone"}
    if can_master_update:
        available = bool(update_release and update_release.get("newer"))
        available_version = html.escape(str(update_release.get("version", ""))) if update_release else ""
        update_status = (f"Stable {available_version} ist verfügbar." if available else f"Installiert: CURNT {html.escape(VERSION)}.")
        if update_result:
            update_status += " " + html.escape(update_result)
        install_button = (f'<form method="post" action="/system/update-install"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}"><button type="submit" onclick="return confirm(\'CURNT Stable {available_version} jetzt installieren?\')">Update installieren</button></form>' if available else "")
        from curnt.update_release import load_token, repository, CORE_REPOSITORY
        github_token_set = repository() != CORE_REPOSITORY and bool(load_token(CONFIG_PATH))
        github_status = "GitHub-Zugang eingerichtet" if github_token_set else "GitHub-Zugang nicht eingerichtet"
        remove_button = ('<button type="submit" name="remove_token" value="1" class="secondary" onclick="return confirm(\'Gespeicherten GitHub-Token wirklich entfernen?\')">Token entfernen</button>' if github_token_set else '')
        update_html = f'<section id="update"><h2>CURNT aktualisieren</h2><p class="hint">Prüft ausschließlich den neuesten Stable-Release im privaten offiziellen CURNT-GitHub-Repository. Ein Update wird erst nach deiner Bestätigung installiert; anschließend verteilt der Master es wie gewohnt an seine CURNT-Nodes.</p><h3>GitHub-Zugang</h3><p><b>{html.escape(github_status)}</b></p><form method="post" action="/system/update-token"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}"><div class="grid"><label>Repository<input value="M3ro-3D/CURNT" disabled><small>Feste offizielle Updatequelle.</small></label><label>Neuer GitHub-Token<input type="password" name="github_update_token" value="" autocomplete="new-password" placeholder="Leer – gespeicherter Token wird nie angezeigt"><small>Fine-grained Personal Access Token mit ausschließlich Lesezugriff auf dieses Repository. Der Token bleibt lokal auf dem Master und wird weder an Nodes verteilt noch im Browser zurückgegeben.</small></label></div><div class="test-grid"><button type="submit">GitHub-Zugang speichern</button>{remove_button}</div></form><h3>Stable-Update</h3><p><b>{update_status}</b></p><div class="test-grid"><form method="post" action="/system/update-check"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}"><button type="submit">Nach Updates suchen</button></form>{install_button}</div></section>'
        if repository() == CORE_REPOSITORY:
            # Public Core has no token setup or stored-token status in the UI.
            start = update_html.index('<h3>GitHub-Zugang</h3>')
            end = update_html.index('<h3>Stable-Update</h3>', start)
            update_html = (update_html[:start]
                           + '<label>Repository<input value="M3ro-3D/CURNT-Core" disabled><small>Feste offizielle Updatequelle.</small></label>'
                           + update_html[end:])
    else:
        update_html = ""
    action_bar_html = render_action_bar(
        csrf_token=csrf_token, return_page="integrations" if integrations else "system", save_form_id="system-config-form",
        restart_required=CONFIG_PATH.with_name("restart_required").exists(), current_device_id=selected_device.device_id,
    )
    from curnt.services.spotify_direct import credentials as spotify_credentials, LOOPBACK_REDIRECT
    from curnt.services.spotify_runtime import read_snapshot as spotify_snapshot
    spotify_auth = spotify_credentials(CONFIG_PATH.parent / "spotify_direct_tokens.json")
    spotify_status = spotify_snapshot(CONFIG_PATH.parent)
    from curnt.services.spotify_oauth_setup import pending_settings
    spotify_pending = pending_settings(session_id)
    spotify_connected = bool(spotify_auth.get('refresh_token'))
    from curnt.services.spotify_extra_playlists import load as extra_playlists
    extra_rows = extra_playlists(CONFIG_PATH.parent / 'spotify_direct_tokens.json')
    extra_csrf = html.escape(csrf_token, quote=True)
    extra_heading = 'Additional playlists' if language=='en' else 'Zusätzliche Playlists'
    extra_help = 'Add saved Spotify mixes and radios by their share link.' if language=='en' else 'Spotify-Mixe und Radios über ihren Teilen-Link hinzufügen.'
    extra_html = '<details class="access-details"><summary>'+extra_heading+'</summary><p class="hint">'+extra_help+'</p>'
    for row in extra_rows:
        extra_html += ('<form method="post" action="/system/spotify/extra-playlist"><input type="hidden" name="csrf_token" value="'+extra_csrf+'"><input type="hidden" name="link" value="'+html.escape(row['id'],quote=True)+'"><label>Name<input name="name" maxlength="120" required value="'+html.escape(row['name'],quote=True)+'"></label><button name="operation" value="save">'+('Save' if language=='en' else 'Speichern')+'</button> <button name="operation" value="remove" formnovalidate>'+('Remove' if language=='en' else 'Entfernen')+'</button></form>')
    extra_html += ('<form method="post" action="/system/spotify/extra-playlist"><input type="hidden" name="csrf_token" value="'+extra_csrf+'"><div class="grid"><label>Name<input name="name" maxlength="120" required></label><label>Spotify-Link<input name="link" required placeholder="https://open.spotify.com/playlist/…"></label></div><button name="operation" value="save">'+('Add' if language=='en' else 'Hinzufügen')+'</button></form></details>') if spotify_connected else '</details>' 
    spotify_client = html.escape(str(spotify_pending.get('client_id') or spotify_auth.get('client_id') or ''), quote=True)
    spotify_redirect = html.escape(str(spotify_pending.get('redirect_uri') or spotify_auth.get('redirect_uri') or LOOPBACK_REDIRECT), quote=True)
    pending_hint = '<p class="hint">Spotify-Autorisierung läuft. Füge die Rücksprungadresse aus dem geöffneten Spotify-Tab ein.</p>' if spotify_pending else ''
    spotify_status_label = {
        "ok": "Mit Spotify verbunden.", "not_authorized": "Spotify ist noch nicht autorisiert.",
        "waiting": "Spotify-Verbindung wird geprüft.", "rate_limited": "Spotify begrenzt momentan die API-Abfragen.",
        "quota_exceeded": "Spotify-API-Kontingent ausgeschöpft.",
        "authorization_failed": "Die Spotify-Autorisierung muss geprüft werden.",
        "connection_failed": "Spotify ist momentan nicht erreichbar.",
    }.get(spotify_status.get("reason"), "Spotify-Verbindung nicht verfügbar.")
    body = f'''{note}<form method="post" action="/save" id="system-config-form" data-curnt-save-form="1" data-curnt-default-scope="system">
<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">
<input type="hidden" name="save_scope" value="system"><input type="hidden" name="return_page" value="system">
<input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}">
<section id="access"><h2>Zugangsdaten</h2><h3>CURNT-Zugangsdaten</h3><p class="hint">Angemeldet als <b>{html.escape(username)}</b>.</p>
<details class="access-details"><summary>Benutzername oder Passwort ändern</summary><div class="grid"><label>Aktuelles Passwort<input type="password" name="current_web_password" autocomplete="current-password"></label><label>Neuer Benutzername<input name="new_web_username" autocomplete="username" placeholder="Unverändert lassen"></label><label>Neues Passwort<input type="password" name="new_web_password" autocomplete="new-password" placeholder="Mindestens 10 Zeichen"></label><label>Neues Passwort wiederholen<input type="password" name="new_web_password_repeat" autocomplete="new-password"></label></div></details>
<div class="access-separator"></div>{('<h3>Home Assistant</h3>' if ha_enabled else '<h3>Home Assistant hinzufügen</h3><p class="hint">Optional. Das Hinzufügen ändert weder CURNT-Verbund noch MeshCore-Konfiguration.</p>')}<input type="hidden" name="home_assistant_feature_present" value="1"><label class="module-card"><input type="checkbox" name="home_assistant_enabled"{' checked' if ha_enabled else ''}><span><b>Home Assistant verwenden</b></span></label><div class="grid"><label>Home-Assistant-Adresse<input name="home_assistant_url" value="{html.escape(ha_url, quote=True)}" placeholder="http://homeassistant.local:8123"><small>Lokale Adresse deiner Home-Assistant-Installation.</small></label><label>{'Neuer Home-Assistant-Token' if ha_enabled else 'Home-Assistant-Token'}<input type="password" name="home_assistant_token" value="" autocomplete="new-password" placeholder="{'Leer lassen, um den vorhandenen Token zu behalten' if ha_enabled else 'Long-Lived Access Token'}"></label></div><div class="test-grid"><button type="submit" form="ha-master-check" class="secondary">Verbindung prüfen und Entitäten erkennen</button></div></section>
<section id="general"><h2>Allgemeine Einstellungen</h2><input type="hidden" name="system_identity_present" value="1"><div class="grid"><label>Name dieses CURNT<input name="device_name" data-save-scope="device" maxlength="60" value="{html.escape(identity.name, quote=True)}"><small>Name dieser CURNT-Instanz; erscheint auch auf dem Splashscreen.</small></label><label>Raum<input name="device_room" data-save-scope="device" maxlength="60" value="{html.escape(identity.room, quote=True)}"><small>Optionaler Raum oder Standort.</small></label></div>
<div class="grid system-locale-grid"><label>Sprache / Language<select name="language" id="ui-language"><option value="de"{" selected" if language == "de" else ""}>Deutsch</option><option value="en"{" selected" if language == "en" else ""}>English</option></select><small>Das E-Paper übernimmt die Sprache beim nächsten regulären Update.</small></label>
<label>Systemzeitzone<select name="timezone">{timezone_options}</select><small>Ändert bei diesem Gerät auch die Zeitzone des Betriebssystems; es gibt keine separate CURNT-Zeitzone.</small></label></div>
<div class="grid system-runtime-grid"><label>Betriebsmodus<select name="multi_role" disabled><option selected>{html.escape(operation_mode)}</option></select><small>Die Verbundrolle wird durch Pairing und Master-Authority bestimmt, nicht durch dieses Formular.</small></label><label class="module-card"><input type="checkbox" name="daily_reboot_enabled"{" checked" if daily_reboot_enabled else ""}><span><b>Täglicher Neustart nach der Sleep-Phase</b><small>Empfohlen für 24/7-Betrieb. CURNT startet einmal täglich direkt nach Ende der Nachtpause neu.</small></span></label></div></section>
</form>{action_bar_html}
<section id="spotify-system"><h3>Spotify Web API</h3><p><b>{html.escape(spotify_status_label)}</b></p>
{help_trigger('spotify-developer', 'How do I create a Spotify developer token?' if language == 'en' else 'Wie erstelle ich einen Spotify Entwickler Token?')}
<details class="access-details"{' open' if spotify_pending or not spotify_connected else ''}><summary>Spotify-Konto verbinden / ändern</summary>{pending_hint}

<form method="post" action="/system/spotify/start" target="_blank"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><div class="grid"><label>Client-ID<input name="spotify_client_id" value="{spotify_client}" required autocomplete="off" placeholder="Spotify Client-ID"></label><label>Redirect-URI<input name="spotify_redirect_uri" required value="{spotify_redirect}"><small>Für den normalen HTTP-Betrieb die numerische Loopback-Adresse verwenden.</small></label></div><button type="submit">2. Spotify autorisieren</button></form>

<form method="post" action="/system/spotify/complete"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><label>Spotify-Rücksprungadresse<input name="spotify_callback_url" type="text" autocomplete="off" spellcheck="false" placeholder="http://127.0.0.1:8765/system/spotify/callback?code=…&amp;state=…" required></label><button type="submit">3. Autorisierung abschließen</button></form></details>
<div class="test-grid"><form method="post" action="/system/spotify/devices"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><button type="submit"{'' if spotify_connected else ' disabled'}>Spotify-Geräteliste aktualisieren</button></form><form method="post" action="/system/spotify/test"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><button type="submit"{'' if spotify_connected else ' disabled'}>Verbindung testen</button></form><form method="post" action="/system/spotify/disconnect"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><button type="submit"{'' if spotify_connected else ' disabled'} onclick="return confirm('Spotify-Zugang wirklich trennen?')">Verbindung trennen</button></form></div>{extra_html}</section>
{update_html}
<section id="reboot"><h2>Neustart</h2><p class="hint">Startet {html.escape(selected_device.name)} vollständig neu. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar.</p><form method="post" action="/system/reboot"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(selected_device.device_id, quote=True)}"><button type="submit" onclick="return confirm('Gerät wirklich vollständig neu starten?')">Gerät neu starten</button></form></section>'''

    # Keep HA and system credentials in separate forms, sharing the existing
    # CSRF-protected save path. Neither form submits fields of the other.
    access_pos = body.index('<section id="access">')
    general_pos = body.index('<section id="general">', access_pos)
    form_end = body.index('</form>', general_pos)
    access_html = body[access_pos:general_pos]
    ha_pos = access_html.index('<div class="access-separator"></div>')
    ha_html = access_html[ha_pos:].replace('<div class="access-separator"></div>','',1).removesuffix('</section>\n')
    ha_html = ha_html[ha_html.index('<input type="hidden" name="home_assistant_feature_present"'):]
    ha_html = ha_html.replace('<label class="module-card"><input type="checkbox" name="home_assistant_enabled"', '<label class="integration-toggle"><input type="checkbox" name="home_assistant_enabled"')
    general_html = body[general_pos:form_end]
    form_header=body[len(note):access_pos]
    body = body[:access_pos] + general_html + access_html[:ha_pos]+'</section>' + body[form_end:]

    # All audio outputs are stored at the Master, not on individual Tuftys.
    # Discover only on explicit clicks; display the persisted list immediately.
    from curnt.services.tufty_audio_outputs import cached_outputs
    speaker_items = cached_outputs(CONFIG_PATH.parent)
    def speaker_row(item):
        kind = ('HA · Ansage' if item['mode']=='announce' else 'HA · MP3'
                if item['source']=='ha' else 'Raumfeld · UPnP')
        return ('<div class="raumfeld-device"><strong>'+html.escape(item['name'])+
                '</strong><span class="hint">'+html.escape(kind)+'</span><code>'+
                html.escape(item['location'])+'</code></div>')
    speaker_rows = ''.join(speaker_row(item) for item in speaker_items)
    raumfeld_button = 'Discover Raumfeld' if language == 'en' else 'Raumfeld suchen'
    ha_button = 'Load HA media players' if language == 'en' else 'HA-Mediaplayer laden'
    from curnt.services import raumfeld_multiroom as multiroom
    from curnt.services import raumfeld_radio as radio
    def option_form(part,field,label,checked,help_text=''):
        return ('<form method="post" action="/system/raumfeld-radio"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'">'
                '<input type="hidden" name="return_page" value="integrations"><input type="hidden" name="part" value="'+part+'">'
                '<label class="integration-toggle"><span>'+label+'</span><input type="checkbox" name="'+field+'" value="1"'+(' checked' if checked else '')+' onchange="this.form.requestSubmit()"></label>'
                +('<p class="hint">'+help_text+'</p>' if help_text else '')+'<noscript><button type="submit">'+('Save' if language=='en' else 'Speichern')+'</button></noscript></form>')
    radio_form=option_form('radio','enabled','TuneIn internet radio' if language=='en' else 'TuneIn-Internetradio',radio.enabled(CONFIG_PATH.parent))
    multiroom_form=('<form method="post" action="/system/raumfeld-multiroom">'
        '<input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'">'
        '<input type="hidden" name="return_page" value="integrations">'
        '<label class="integration-toggle"><span>Spotify Multiroom</span><input type="checkbox" name="enabled" value="1"'+(' checked' if multiroom.enabled(CONFIG_PATH.parent) else '')+' onchange="this.form.requestSubmit()"></label>'
        '<p class="hint">'+('Automatically recognize and control speaker groups. First join may switch Spotify to Multiroom.' if language=='en' else 'Lautsprechergruppen automatisch erkennen und steuern. Der erste Beitritt kann Spotify auf Multiroom umstellen.')+'</p>'
        '<noscript><button type="submit">'+('Save' if language=='en' else 'Speichern')+'</button></noscript></form>')
    artwork_form=option_form('artwork','album_art','Find album artwork via MusicBrainz / TheAudioDB (experimental)' if language=='en' else 'Albumcover über MusicBrainz / TheAudioDB suchen (experimentell)',radio.artwork_enabled(CONFIG_PATH.parent),
        'Song and artist are sent to MusicBrainz and, if needed, TheAudioDB. Station logo is the fallback. TheAudioDB uses its public development API.' if language=='en' else 'Titel und Interpret werden an MusicBrainz und bei Bedarf TheAudioDB gesendet. Senderlogo als Fallback. TheAudioDB verwendet den öffentlichen Entwicklungszugang.')
    from curnt.services import radio_browser
    from curnt.services import badgeware as bw
    audio_doc=bw.load(CONFIG_PATH.parent/'tufty_music.json')
    room_audio=''
    if any(bw.hardware_type(v)=='presto' for v in bw.entries(audio_doc).values()):
        e=lambda value:html.escape(str(value),quote=True)
        t=lambda de,en:en if language=='en' else de
        targets=bw.presto_timer_targets(audio_doc)
        rows=[]
        for rid,room in audio_doc.get('room_control_rooms',{}).items():
            selected=targets.get(rid,'')
            opts='<option value="">'+t('Kein Gongziel','No chime output')+'</option>'
            if selected and selected not in {i['location'] for i in speaker_items}:
                opts+='<option selected value="'+e(selected)+'">'+t('Bisheriges Ziel (nicht gefunden)','Previous target (not found)')+'</option>'
            for i in speaker_items:
                opts+='<option value="'+e(i['location'])+'"'+(' selected' if i['location']==selected else '')+'>'+e(i['name'])+'</option>'
            rows.append('<label class="system-row"><span>'+e(room.get('name',rid))+'</span><select name="gong_'+e(rid)+'">'+opts+'</select></label>')
        if rows:
            room_audio=('<details><summary>'+t('Gongziele für Presto-Räume','Chime outputs for Presto rooms')+'</summary><form method="post" action="/system/presto-timer-rooms"><input type="hidden" name="csrf_token" value="'+e(csrf_token)+'"><input type="hidden" name="return_page" value="integrations"><div class="system-list">'+''.join(rows)+'</div><button type="submit">'+t('Speichern','Save')+'</button></form></details>')
    raumfeld_html = (
        '<section id="raumfeld-system">'
        '<div class="test-grid"><button type="button" class="secondary" id="bw-raumfeld-search">'+raumfeld_button+'</button>'
        '<button type="button" class="secondary" id="bw-ha-audio-search">'+ha_button+'</button>'
        '<span class="hint" id="bw-raumfeld-status" role="status"></span></div>'
        '<details id="audio-output-list"><summary>'+str(len(speaker_items))+' '+('saved audio outputs' if language=='en' else 'gespeicherte Audioausgaben')+'</summary><div id="bw-raumfeld-results" class="raumfeld-results">'+speaker_rows+'</div></details>'
        +radio_browser.render_output_aliases(CONFIG_PATH.parent,csrf_token,language)+room_audio+
        '<script>(()=>{const room=document.getElementById("bw-raumfeld-search"),ha=document.getElementById("bw-ha-audio-search"),'
        'status=document.getElementById("bw-raumfeld-status"),results=document.getElementById("bw-raumfeld-results");if(!room||!ha)return;'
        'async function scan(source){room.disabled=true;ha.disabled=true;status.textContent="Suche …";'
        'try{const response=await fetch("/api/tufty/timer/speakers?source="+encodeURIComponent(source),{credentials:"same-origin",cache:"no-store"});const data=await response.json();'
        'if(!response.ok||!Array.isArray(data.speakers))throw new Error(data.error||"Suche fehlgeschlagen");'
        'results.replaceChildren();const group=document.getElementById("audio-output-list");if(group){group.open=true;group.querySelector("summary").textContent=data.speakers.length+" Audioausgaben";}'
        'for(const item of data.speakers){if(!item||!item.name||!item.location)continue;'
        'const row=document.createElement("div"),name=document.createElement("strong"),kind=document.createElement("span"),url=document.createElement("code");'
        'row.className="raumfeld-device";name.textContent=item.name;kind.className="hint";'
        'kind.textContent=item.source==="ha"?(item.mode==="announce"?"HA · Ansage":"HA · MP3"):"Raumfeld · UPnP";'
        'url.textContent=item.location;row.append(name,kind,url);results.append(row);}'
        'status.textContent=data.speakers.length?data.speakers.length+" Audioausgaben gespeichert":"Keine Audioausgaben gefunden";'
        '}catch(e){status.textContent=e.message||"Suche fehlgeschlagen";}finally{room.disabled=false;ha.disabled=false;}}'
        'room.addEventListener("click",()=>scan("raumfeld"));ha.addEventListener("click",()=>scan("ha"));'
        '})();</script></section>'
    )

    # Present one task after another: identity, HA, Spotify, local audio,
    # printers, unified NFC/rooms, backup, updates, restart. Each integration
    # keeps its own POST form outside the general /save form.
    from curnt.web_nfc_tags import system_section as nfc_section
    from curnt.web_prusalink import system_section as prusalink_section
    from curnt.web_core import master_backup_section
    nfc_html = nfc_section(CONFIG_PATH.parent/'tufty_music.json',csrf_token,language)
    prusalink_html = prusalink_section(CONFIG_PATH.parent,csrf_token,language)
    from curnt.web_hue import system_section as hue_section
    hue_html = hue_section(CONFIG_PATH.parent,csrf_token,language) if role in {"active","standalone"} else ""
    from curnt.edition import is_core
    backup_html = master_backup_section(csrf_token,language,core=is_core())
    spotify_start = body.index('<section id="spotify-system">')
    reboot_start = body.index('<section id="reboot">',spotify_start)
    music_and_update = body[spotify_start:reboot_start]
    update_start = music_and_update.find('<section id="update">')
    if update_start >= 0:
        spotify_html = music_and_update[:update_start]
        updates_html = music_and_update[update_start:]
    else:
        spotify_html,updates_html = music_and_update,''
    ha_check_form = ('<form id="ha-master-check" method="post" action="/diagnostics/reload">'
                     '<input type="hidden" name="return_page" value="integrations"><input type="hidden" name="csrf_token" value="'+html.escape(csrf_token,quote=True)+'"></form>')
    extra_script=''
    integration_css=''
    if integrations:
        t=lambda de,en:en if language=='en' else de
        def state(on): return t('Aktiv','Enabled') if on else t('Deaktiviert','Disabled')
        def count(n,de,en): return f'{n} '+t(de,en)
        def panel(title,content,ident='',opened=False,status='',positive=False):
            return ('<details class="integration-panel"'+(' id="'+ident+'"' if ident else '')+(' open' if opened else '')+
                    '><summary><span class="integration-title">'+title+'</span><span class="integration-status"'+(' data-positive="1"' if positive else '')+'>'+html.escape(status)+'</span></summary><div class="integration-body">'+content+'</div></details>')
        def group(title,contents):return '<section class="integration-group"><h2>'+title+'</h2>'+contents+'</section>'
        ha_form=form_header.replace('name="return_page" value="system"','name="return_page" value="integrations"')+ha_html+'</form>'+ha_check_form
        # All summaries describe local configuration or an existing runtime snapshot.
        # Rendering the dashboard must not trigger service discovery or network calls.
        rb_enabled=bool(radio_browser.load(CONFIG_PATH.parent).get('enabled'))
        radio_on=radio.enabled(CONFIG_PATH.parent)
        multi_on=multiroom.enabled(CONFIG_PATH.parent)
        art_on=radio.artwork_enabled(CONFIG_PATH.parent)
        spotify_ok=spotify_connected and spotify_status.get('reason')=='ok'
        spotify_summary=(t('Verbunden','Connected') if spotify_ok else t('Konfiguriert','Configured') if spotify_connected else t('Nicht eingerichtet','Not configured'))
        from curnt.services import hue_bridge
        from curnt.services.prusa_runtime import printers
        try:
            hue_doc=hue_bridge.load(CONFIG_PATH.parent)
            hue_paired=bool(hue_doc['connection'])
            hue_summary=t('Gekoppelt','Paired') if hue_paired else t('Nicht eingerichtet','Not configured')
            room_count=sum(bool(v.get('enabled')) for v in hue_doc['rooms'].values() if isinstance(v,dict))
        except (OSError,ValueError,TypeError):
            hue_paired=False;room_count=0;hue_summary=t('Konfiguration prüfen','Check configuration')
        printer_count=len(printers(CONFIG_PATH.parent))
        audio_group=group(t('Audio &amp; Musik','Audio &amp; music'),
            panel('Spotify Web API',spotify_html,status=spotify_summary,positive=spotify_ok)+
            panel('Radio Browser',radio_browser.render(CONFIG_PATH.parent,csrf_token,language),status=(state(True)+' · '+count(len(radio_browser.rows(CONFIG_PATH.parent)),'Favoriten','favorites')) if rb_enabled else state(False),positive=rb_enabled)+
            panel('Raumfeld',radio_form+multiroom_form,'raumfeld-radio',status=' · '.join(v for v,on in (('TuneIn',radio_on),('Multiroom',multi_on)) if on)+(' '+state(True) if radio_on or multi_on else state(False)),positive=radio_on or multi_on)+
            panel(t('Audioausgabe &amp; Lautsprecher','Audio outputs &amp; speakers'),raumfeld_html,status=count(len(speaker_items),'gespeichert','saved'))+
            panel(t('Albumcover-Suche','Album artwork lookup'),artwork_form,'radio-artwork',status=state(art_on),positive=art_on))
        light=panel('Philips Hue',hue_html,status=hue_summary,positive=hue_paired)
        if is_core():
            from curnt.web_hue import room_section,HUE_ROOM_CSS,HUE_ROOM_JS
            from curnt.web_setup import load_ha_entity_cache
            states,_=load_ha_entity_cache() if ha_enabled else ([],None)
            light+=panel('Room Ambient',room_section(CONFIG_PATH.parent,csrf_token,language,ha_states=states,collapse=True),status=count(room_count,'aktive Räume','enabled rooms'),positive=bool(room_count))
            integration_css+=HUE_ROOM_CSS
            extra_script+='<script>'+HUE_ROOM_JS+'</script>'
        body=note+'<div id="integrations-page">'+audio_group+group(t('Licht &amp; Ambient','Lighting &amp; ambient'),light)+group('Smart Home',panel('Home Assistant',ha_form,'ha-integration',status=t('Konfiguriert','Configured') if ha_enabled and ha_url else t('Nicht eingerichtet','Not configured'),positive=bool(ha_enabled and ha_url)))+group(t('3D-Druck','3D printing'),panel('PrusaLink',prusalink_html,status=count(printer_count,'Drucker','printers')) )+'</div>'
        body+=render_action_bar(csrf_token=csrf_token,return_page="integrations",save_form_id="system-config-form",restart_required=CONFIG_PATH.with_name("restart_required").exists(),current_device_id=selected_device.device_id)
        # Open the affected panel after POST redirects or old setup links, not
        # all panels. Keep the current radio results visible after actions.
        extra_script+="<script>(()=>{function reveal(){let id=location.hash.slice(1);if(!id)return;const node=document.getElementById(id);if(!node)return;for(let p=node;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;node.scrollIntoView({block:'nearest'});}reveal();window.addEventListener('hashchange',reveal);})();</script>"
        integration_css+= """
#integrations-page .integration-group{padding:0!important;margin:0 0 24px!important;border:0!important}
#integrations-page .integration-group>h2{text-align:left;font-size:1.04rem;margin:0 0 9px}
#integrations-page .integration-panel{border:0!important;background:var(--option);padding:0!important;margin:0 0 5px!important;min-width:0}
#integrations-page .integration-panel[open]{background:var(--option-open);padding-bottom:8px!important}
#integrations-page .integration-panel>summary{display:flex;align-items:center;gap:10px;list-style:none;cursor:pointer;padding:11px 14px!important;font-weight:650;min-height:44px}
#integrations-page summary::-webkit-details-marker{display:none}
#integrations-page .integration-panel>summary::before,#integrations-page .integration-body details>summary::before{content:"";display:inline-block;width:7px;height:7px;border:solid currentColor;border-width:0 1.6px 1.6px 0;transform:rotate(-45deg);flex:none;margin-right:3px}
#integrations-page details[open]>summary::before{transform:rotate(45deg)}
#integrations-page .integration-panel>summary:hover{background:var(--option-hover)}
#integrations-page .integration-title{flex:1;min-width:0;overflow-wrap:anywhere}
#integrations-page .integration-status{font-size:.76rem;font-weight:500;color:var(--muted);text-align:right;max-width:45%;overflow-wrap:anywhere}
#integrations-page .integration-status[data-positive="1"]{color:#32643c}
#integrations-page .integration-body{background:var(--option-inner);margin:0 8px;padding:13px 15px;min-width:0;font-size:.88rem}
#integrations-page .integration-body>section{padding:0!important;margin:0!important;border:0!important}
#integrations-page .integration-body>section>h3:first-child,#integrations-page #hue-room-ambient>h3:first-child{display:none}
#integrations-page .integration-body details,#integrations-page #hue-room-ambient details.hue-room{background:var(--option)!important;border:0!important;margin:6px 0!important;padding:0 10px 6px!important}
#integrations-page .integration-body details>summary,#integrations-page #hue-room-ambient .hue-room>summary{display:flex;align-items:center;gap:7px;list-style:none;font-size:.85rem;font-weight:550;padding:9px 0!important}
#integrations-page .integration-body details>summary:focus-visible,#integrations-page .integration-panel>summary:focus-visible{outline:2px solid var(--ink);outline-offset:-2px}
#integrations-page .integration-body .test-grid button,#integrations-page .radio-row button{background:#3A3A35;color:#fff;border:0}
#integrations-page .integration-body .test-grid button:hover,#integrations-page .radio-row button:hover{background:#252521;color:#fff}
#integrations-page .radio-list>.radio-item:nth-child(even){background:var(--option)}
#integrations-page .radio-list>.radio-item:hover,#integrations-page .radio-list>.radio-item:focus-within{background:var(--option-hover)}
#integrations-page .radio-list>.radio-item{min-width:0;padding:0 9px}
#integrations-page .radio-list{margin:0 0 12px}
#integrations-page #raumfeld-system .raumfeld-device{border:0!important;padding:8px 10px!important}
#integrations-page #raumfeld-system .raumfeld-device:nth-child(even){background:var(--option)}
#integrations-page .integration-body h4{margin:12px 0 6px}
#integrations-page .integration-body p{margin:6px 0 10px}
@media(max-width:500px){#integrations-page .integration-panel>summary{padding:9px!important;gap:6px;font-size:.88rem}#integrations-page .integration-body{margin:0 5px;padding:9px}#integrations-page .integration-status{font-size:.69rem}}
#integrations-page .integration-toggle{display:flex!important;align-items:center;justify-content:space-between;gap:12px;margin:6px 0;min-height:36px;border:0!important}
#integrations-page .integration-toggle>input[type=checkbox]{order:2;width:20px!important;height:20px!important;flex:0 0 20px;margin:0}
#integrations-page .radio-row{display:flex!important;align-items:center;gap:10px;justify-content:space-between;min-height:44px;padding:4px 0;min-width:0}
#integrations-page .radio-row>span,#integrations-page .radio-row>label{flex:1 1 0;min-width:0;overflow-wrap:anywhere;margin:0}
#integrations-page .radio-row small{display:block;color:var(--muted);font-size:.77rem}
#integrations-page .radio-row button,#integrations-page .integration-body button{width:auto!important;max-width:100%;flex:0 0 auto!important;min-height:32px!important;padding:6px 11px!important;white-space:normal;font-size:.82rem;font-weight:550;border-radius:3px}
#integrations-page #radio-browser form,#integrations-page .audio-aliases form{display:block!important;margin:0!important;padding:0!important}
#integrations-page .radio-search{align-items:flex-end}
@media(max-width:500px){#integrations-page .audio-aliases .radio-row{flex-wrap:wrap}#integrations-page .audio-aliases .radio-row>label{flex-basis:100%}}
"""
    else:
        body = body[:spotify_start]+nfc_html+backup_html+updates_html+body[reboot_start:]
        extra_script='<script>(()=>{const h=location.hash;if(["#spotify-system","#hue-system","#prusalink-system","#raumfeld-system","#radio-browser"].includes(h)){const u=new URL(location.href);u.searchParams.set("page","integrations");location.replace(u.href);}})();</script>'
    body = body.replace('<section id="reboot"><h2>Neustart</h2>', '<section id="reboot"><h2>CURNT neu starten</h2>', 1)
    from curnt.edition import is_core
    if is_core():
        body = (body.replace('Optional. Das Hinzufügen ändert weder CURNT-Verbund noch MeshCore-Konfiguration.', 'Optional. Home Assistant kann jederzeit hinzugefügt werden.')
                .replace('CURNT-Verbund, Displays und MeshCore bleiben erhalten.', 'Der Badgeware-Verbund bleibt erhalten.')
                .replace('Name dieser CURNT-Instanz; erscheint auch auf dem Splashscreen.', 'Name dieser CURNT-Instanz.')
                .replace('Das E-Paper übernimmt die Sprache beim nächsten regulären Update.', 'Sprache des Webinterfaces.')
                .replace('Prüft ausschließlich den neuesten Stable-Release im privaten offiziellen CURNT-GitHub-Repository. Ein Update wird erst nach deiner Bestätigung installiert; anschließend verteilt der Master es wie gewohnt an seine CURNT-Nodes.', 'Prüft den neuesten öffentlichen Core-Stable-Release. Ein Update wird erst nach deiner Bestätigung installiert.')
                .replace('GitHub-Zugang nicht eingerichtet', 'Kein GitHub-Token (öffentlicher Zugriff)')
                .replace('Täglicher Neustart nach der Sleep-Phase','Täglicher Neustart')
                .replace('Empfohlen für 24/7-Betrieb. CURNT startet einmal täglich direkt nach Ende der Nachtpause neu.', 'Optional. Täglich um 00:00 Uhr.'))
    return _render_master_shell(
        active_page="integrations" if integrations else "system", body_html=body, data=selected_data,
        username=username, csrf_token=csrf_token, current_device_id=selected_device.device_id,
        extra_script=extra_script,
        extra_css=integration_css+("#spotify-system .test-grid{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}"
                   "#spotify-system button:disabled{opacity:.45;cursor:not-allowed}"
                   "#access .access-details,#prusalink-system>details,#spotify-system>details{border-top:0;padding-top:0}"
                   "#raumfeld-system .test-grid{display:flex;flex-wrap:wrap;gap:8px;align-items:center}"
                   "#raumfeld-system .raumfeld-device{display:flex;flex-wrap:wrap;gap:8px 18px;padding:9px 0;border-bottom:1px solid var(--line);font-size:.84rem}"
                   "#raumfeld-system .raumfeld-device code{font-size:.77rem;overflow-wrap:anywhere;word-break:break-word}"
                   "#access label.module-card{border-bottom:0}"
                   "#access .access-separator{border-top:1px solid var(--ink);margin:22px 0 8px}"),
    )
