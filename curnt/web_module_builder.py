from __future__ import annotations

import urllib.parse

# User-facing add-on module creator/configurator is kept separate from the main
# web page renderer so the web UI remains maintainable.
from curnt import web_setup as _ws
from curnt.gen2.capabilities import NodeCapabilities
from curnt.web_context import devices as web_devices
from curnt.web_loading import PAGE_LOADER_BOOT_SCRIPT, PAGE_LOADER_CSS, PAGE_LOADER_HTML, PAGE_LOADER_SCRIPT, render_action_bar, render_flash_message

MODULE_REGISTRY_PATH = _ws.MODULE_REGISTRY_PATH
ModuleRegistry = _ws.ModuleRegistry
SORA_CSS = _ws.SORA_CSS
html = _ws.html
json = _ws.json
load_module_configs = _ws.load_module_configs
read_private = _ws.read_private

def render_module_builder(username: str, csrf_token: str, message: str = "", data: dict | None = None, current_device_id: str = "") -> str:
    data = data if isinstance(data, dict) else _ws.read_private()
    # The module prompt must describe the selected node's real physical
    # capabilities.  NodeHardware is the only Gen-2 hardware truth; never infer
    # panel/LED/button data from master-owned DisplayConfig.
    selected_caps = {}
    selected_platform = "raspberry_pi"
    try:
        available = {item.device_id: item for item in web_devices(_ws.CONFIG_PATH, _ws.read_private())}
        selected = available.get(str(current_device_id or ""))
        if selected is not None:
            capability_view = NodeCapabilities.from_raw(selected.capabilities)
            selected_caps = capability_view.raw
            selected_platform = capability_view.system.platform
    except Exception:
        selected_caps = {}
    capability_view = NodeCapabilities.from_raw(selected_caps)
    display_caps = capability_view.display.raw
    lighting_caps = capability_view.lighting.raw
    input_caps = capability_view.input.raw
    hardware_inputs = input_caps.get("inputs", []) if isinstance(input_caps.get("inputs", []), list) else []
    hardware_profile = {
        "platform": selected_platform,
        "display_panel": str(display_caps.get("panel", "unknown")),
        "orientation": str(display_caps.get("orientation", "portrait")),
        "physical_resolution": f"{int(display_caps.get('width', 480) or 480)}x{int(display_caps.get('height', 800) or 800)}",
        "render_canvas": "480x800" if str(display_caps.get("orientation", "portrait")) == "portrait" else "800x480",
        "output_scaling": "node_owned",
        "render_color_semantics": ["black", "white"],
        "display_colors": list(display_caps.get("colors", []) or []),
        "minimum_refresh_seconds": int(display_caps.get("minimum_refresh_seconds", 0) or 0),
        "lighting": str(lighting_caps.get("type", "none")),
        "addressable_leds": bool(lighting_caps.get("addressable", False)),
        "led_count": int(lighting_caps.get("led_count", 0) or 0),
        "buttons": min(2, len(hardware_inputs)),
        "master_runtime": "Raspberry Pi Zero class, 32-bit compatible",
    }
    hardware_profile_json = json.dumps(hardware_profile, ensure_ascii=False)
    registry = ModuleRegistry(MODULE_REGISTRY_PATH)
    installed = registry.list()
    configs = load_module_configs(data)
    installed_rows = "".join(
        f'<div class="installed-module-row"><span><b>{html.escape(item.name)}</b><small>{html.escape(item.id)} · Version {html.escape(item.version)}</small></span></div>'
        for item in installed
    ) or '<p>Noch keine eigenen Module installiert.</p>'
    note = render_flash_message(message)
    action_bar_html = render_action_bar(
        csrf_token=csrf_token, return_page="module_builder", save_form_id="",
        restart_required=_ws.CONFIG_PATH.with_name("restart_required").exists(), current_device_id=current_device_id,
    )
    builder_back_url = "/?page=modules" + (("&device=" + urllib.parse.quote(current_device_id, safe="")) if current_device_id else "")
    language = "en" if str(data.get("local", {}).get("language", "de")).lower() == "en" else "de"
    return _ws.translate_html(f'''<!doctype html><html lang="{language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT</title><link rel="icon" href="/favicon.png" type="image/png"><style>
{SORA_CSS}:root{{--bg:#f7f7f3;--surface:#fff;--ink:#0c0c0b;--muted:#66665f;--line:#d9d9d0;--soft:#efefe9}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:Sora,system-ui,sans-serif;overflow:hidden}}.shell{{max-width:1080px;height:100dvh;overflow:hidden;margin:auto;padding:22px 26px}}main{{max-width:960px;height:100%;min-height:0;overflow-y:auto;padding:12px 0 70px;margin:0 auto}}.builder-head{{margin:8px 0 26px}}.builder-head h1{{font-size:2.25rem;line-height:1.05;margin:14px 0 8px}}.builder-head p{{max-width:720px;color:var(--muted);margin:0}}h2{{font-size:1.28rem;margin:0 0 8px}}fieldset legend{{font-size:1.05rem;font-weight:750}}section{{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:22px;margin:16px 0;box-shadow:0 1px 0 rgba(0,0,0,.02)}}section>p:first-of-type{{color:var(--muted)}}.builder-flow{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:16px;counter-reset:flow}}.builder-flow div{{background:var(--soft);border-radius:10px;padding:14px;min-height:96px}}.builder-flow div:before{{counter-increment:flow;content:counter(flow);display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--ink);color:#fff;font-weight:800;margin-bottom:10px}}.builder-flow b{{display:block;margin-bottom:4px}}a.button,button{{display:inline-block;padding:11px 16px;border:1px solid var(--ink);border-radius:9px;background:var(--ink);color:#fff;text-decoration:none;font-weight:700;cursor:pointer}}button.secondary{{background:transparent;color:var(--ink)}}textarea,input,select{{width:100%;box-sizing:border-box;padding:11px;margin:7px 0;border:1px solid #b8b8af;border-radius:8px;background:white;font:inherit}}input[type=checkbox],input[type=radio]{{width:auto}}textarea{{min-height:140px;font-family:inherit;resize:vertical}}#ai-prompt-output{{min-height:360px;font-family:ui-monospace,monospace;background:#f4f4ef}}.creator-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 18px}}.creator-grid .wide{{grid-column:1/-1}}.choice-row{{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}}.choice-row label{{display:flex;gap:7px;align-items:center;background:var(--soft);border-radius:999px;padding:8px 11px}}.choice-row input{{width:auto;margin:0}}#ai-module-form{{counter-reset:creatorstep}}.creator-step{{background:#fafaf7;border:1px solid var(--line);border-radius:11px;padding:16px;margin-top:14px}}.creator-step>b:first-child:before{{counter-increment:creatorstep;content:counter(creatorstep) " · ";color:var(--muted)}}.condition-row{{display:grid;grid-template-columns:1.35fr 1fr 1fr 1fr;gap:8px}}small{{display:block;color:var(--muted);margin-top:4px;line-height:1.45}}.installed-module-row{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:center;padding:12px 0;border-bottom:1px solid var(--line)}}.installed-module-row:last-child{{border-bottom:0}}.installed-module-row form{{margin:0}}.trash-button{{font-size:1.05rem;padding:8px 11px;background:transparent;color:var(--ink)}}.message{{border:1px solid var(--ink);border-radius:10px;padding:12px;background:white}}.warning{{border-left:3px solid var(--ink);padding-left:12px}}code{{background:var(--soft);padding:.12em .32em;border-radius:4px}}@media(max-width:780px){{body{{overflow:auto}}.shell{{height:auto;overflow:visible;padding:14px}}main{{height:auto;overflow:visible}}.builder-flow,.creator-grid,.condition-row{{grid-template-columns:1fr}}.creator-grid .wide{{grid-column:auto}}section{{padding:17px;border-radius:12px}}.choice-row label{{width:100%;border-radius:8px}}}}{PAGE_LOADER_CSS}</style>{PAGE_LOADER_BOOT_SCRIPT}</head><body><div class="shell"><main>{PAGE_LOADER_HTML}<div class="builder-head"><a class="button secondary" href="{html.escape(builder_back_url, quote=True)}">← Zurück zu Module</a><h1>Modulbaukasten</h1><p>Eigene CURNT-Module erstellen und sicher importieren. Installierte Module konfigurierst du anschließend wie mitgelieferte Module unter Anwendungen → Module.</p></div>{note}<section><h2>So funktioniert der Modulbaukasten</h2><div class="builder-flow"><div><b>Beschreiben</b><small>Formuliere Inhalt, HA-Daten, Darstellung und optionalen LED-Effekt.</small></div><div><b>Erzeugen &amp; prüfen</b><small>CURNT erstellt den API-2-Kontext; importierte Bundles werden vor der Installation validiert.</small></div><div><b>Konfigurieren</b><small>Nach der Installation erscheint das Modul unter Anwendungen → Module und wird dort wie ein mitgeliefertes Modul eingerichtet.</small></div></div></section>
<section id="ai-module-creator"><h2>Modul mit KI erstellen</h2><p>Beschreibe dein gewünschtes Modul. CURNT erzeugt daraus einen technischen Prompt, den du per Copy &amp; Paste in eine KI geben kannst. Der Prompt enthält automatisch die CURNT-API, die aktuelle Hardwareklasse und ihre Grenzen.</p>
<form id="ai-module-form" onsubmit="return false">
<div class="creator-grid">
<label>Modulname<input id="creator-name" placeholder="Kurzer verständlicher Name"></label>
<label>Home-Assistant-Integration<input id="creator-integration" placeholder="Name der verwendeten Integration"></label>
<label class="wide">Was soll das Modul tun?<textarea id="creator-description" placeholder="Beschreibe Zweck und gewünschtes Verhalten in normalen Worten."></textarea></label>
<label class="wide">Benötigte Sensoren / Entities<textarea id="creator-entities" placeholder="Liste die benötigten Entities bzw. Sensoren auf. Noch keine privaten Werte als feste Defaults definieren."></textarea></label>
<label class="wide">Ausgabe der HA-Entities<textarea id="creator-entity-output" placeholder="Hier State und relevante Attribute aus Home Assistant einfügen. Diese Daten dienen nur zum Verstehen der Struktur und dürfen nicht als feste Beispieldaten ins Modul übernommen werden."></textarea></label>
<label class="wide">Welche Daten sollen daraus angezeigt werden?<textarea id="creator-mapping" placeholder="Zum Beispiel: welcher State/Attributwert ist Status, Hauptwert, Einheit, Titel oder Zusatzinformation?"></textarea></label>
<label class="wide">Was soll auf dem E-Paper zu sehen sein?<textarea id="creator-display" placeholder="Beschreibe Inhalt, Hierarchie und was bewusst nicht angezeigt werden soll."></textarea></label>
</div>

<div class="creator-step"><b>Darstellungen und Ansichten</b>
<div class="choice-row"><label><input type="checkbox" id="creator-overview" checked> Overview Mode</label><label><input type="checkbox" id="creator-curnt" checked> CURNT Mode</label></div>
<small>„Anzeigen in“ wird nach der Installation vom Nutzer wie bei Standardmodulen konfiguriert. Der Modulbaukasten beschränkt Morgenreport, Tagesansicht und Abendreport nicht vorab.</small>
<label>Fachliche Zustände / Fälle<textarea id="creator-states" placeholder="Zum Beispiel aktiv, fertig, Fehler, keine Daten. Beschreibe, was jeweils angezeigt werden soll."></textarea></label>
<label>Verhalten bei unknown / unavailable / fehlenden Attributen<textarea id="creator-fallback" placeholder="Leer lassen = defensiver CURNT-Standard ohne Absturz."></textarea></label>
</div>

<div class="creator-step"><b>Notification</b><p>Optional. Das Modul nutzt CURNTs gemeinsamen Notification-Vertrag: im Overview im gemeinsamen Inhaltsbereich, im CURNT Mode als kompaktes Overlay-Fähnchen. Es gibt dafür keine zweite Notification-Logik.</p>
<div class="choice-row"><label><input type="checkbox" id="creator-notification"> Notification verwenden</label></div>
<div class="creator-grid"><label>Typ<select id="creator-notification-kind"><option value="message">Nachricht</option><option value="warning">Warnung</option><option value="info">Hinweis</option></select></label><label>Absender / Quelle<input id="creator-notification-source" placeholder="z. B. Statusdienst oder NINA"></label></div>
<label class="wide">Kurzer Notification-Text / Datenquelle<textarea id="creator-notification-text" placeholder="z. B. Bitte prüfen. Oder beschreibe, aus welchem HA-State/Attribut der kurze Text kommen soll."></textarea></label>
<small>Die Notification führt keine eigene Bedingungs-, Trigger- oder Prioritätslogik ein. Ob das Modul relevant ist, bestimmen weiterhin die bestehenden Modulbedingungen, Relevanz- und Presentation-Regeln.</small>
</div>

<div class="creator-step"><b>Modul-Relevanz / Mehrquellenvergleich</b><p>Optional. Rein deklarative fachliche Relevanz des Moduls; getrennt von den zentral konfigurierbaren Anzeige-Bedingungen.</p>
<label>Vergleichsregeln<textarea id="creator-relevance" placeholder="Zum Beispiel: mehrere Quellen; relevant wenn irgendein Status exakt attention ist. Quellen, Operatoren und Vergleichswerte beschreiben."></textarea></label>
<div class="choice-row"><label><input type="checkbox" id="creator-relevance-any" checked> Mehrere Regeln mit ANY / ODER zusammenfassen</label></div>
<small>Für API 2 kann die KI dafür [[relevance.any]] bzw. designbezogene Varianten verwenden. Keine eigene Conditions-, Scheduler- oder Triggerengine erzeugen.</small>
</div>

<div class="creator-step"><b>Anzeige-Bedingungen</b><p>Optional. Diese Bedingungen entscheiden, ob das Modul überhaupt als Anzeige-Kandidat auftreten darf. Maximal zwei Bedingungen gelten nur für dieses Modul.</p>
<label>Bedingung 1<textarea id="creator-condition-1" placeholder="Entity/Attribut, Vergleich und Zustand beschreiben, z. B. Status ist ein bestimmter Wert."></textarea></label>
<label>Verknüpfung<select id="creator-condition-logic"><option value="AND">UND</option><option value="OR">ODER</option></select></label>
<label>Bedingung 2<textarea id="creator-condition-2" placeholder="Optional zweite Bedingung."></textarea></label>
<small>Wenn keine Bedingung angegeben wird, darf das Modul entsprechend Aktivierung, Ansicht und Priorität regulär erscheinen.</small>
</div>

<div class="creator-step"><b>Aktualisierung</b>
<label>Welche Änderungen soll das Modul selbst als Refresh-Ereignis melden?<textarea id="creator-refresh" placeholder="Zum Beispiel Statuswechsel, geänderter Messwert, neuer Titel oder Scoreänderung. Nicht mit Anzeige-Bedingungen verwechseln."></textarea></label>
<label>Welche Ereignisse sollen das Modul im CURNT Mode in den Vordergrund holen?<textarea id="creator-focus" placeholder="Optional. Zum Beispiel Rennrunde, eingehender Anruf oder gestartete Session. Getrennt vom reinen Refresh."></textarea></label>
<div class="creator-grid"><label>Optionale modulinterne Cadence in Minuten<input type="number" min="1" max="60" id="creator-refresh-minutes" value="5"></label><label>Gewünschte Sichtbarkeitsdauer / Verhalten nach Trigger<input id="creator-duration" placeholder="Optional"></label></div>
</div>

<div class="creator-step"><b>Formatierung und Abhängigkeiten</b>
<div class="creator-grid"><label>Einheiten / Rundung / Format<input id="creator-format" placeholder="Optional"></label><label>Zusätzliche Abhängigkeit / Dokumentation<input id="creator-dependency" placeholder="Optional, z. B. erforderliche HACS-Integration"></label></div>
</div>

<div class="creator-step" id="creator-led-step"><b>LED-Effekt</b><p id="creator-led-hardware-hint" class="hint"></p>
<div class="choice-row"><label><input type="radio" name="creator_led" value="none" checked> Kein LED-Effekt</label><label><input type="radio" name="creator_led" value="yes"> LED-Effekt gewünscht</label></div>
<div id="creator-led-details" hidden><label>Gewünschter Effekt<textarea id="creator-led-description" placeholder="Farbe/Farbwirkung, Bewegung, Richtung, Geschwindigkeit, Helligkeit und Dauer beschreiben."></textarea></label>
<label>Wann soll der Effekt laufen?<input id="creator-led-trigger" placeholder="Zum Beispiel nur bei einem bestimmten Modulzustand"></label>
<label>Ohne geeignete LED-Hardware<select id="creator-led-fallback"><option value="display_only">Modul trotzdem ohne Effekt anzeigen</option><option value="require_addressable">Adressierbare LEDs als Voraussetzung markieren</option></select></label>
<small>CURNT erlaubt Zusatzmodulen keinen direkten GPIO-Zugriff. Die Ziel-KI darf ausschließlich die dokumentierte CURNT-LED-Abstraktion und freigegebene Effekte verwenden.</small></div>
</div>

<div class="creator-step"><b>{'Hue room lighting' if language=='en' else 'Hue-Raumbeleuchtung'}</b>
<label><input type="checkbox" id="creator-hue"> {'Offer optional Hue output' if language=='en' else 'Optionale Hue-Ausgabe anbieten'}</label>
<label>{'Colour / state mapping' if language=='en' else 'Farben / Zustandszuordnung'}<textarea id="creator-hue-description" placeholder="{'e.g. red flag: red, yellow flag: yellow, otherwise release lighting' if language=='en' else 'z. B. rote Flagge: Rot, gelbe Flagge: Gelb, sonst Beleuchtung freigeben'}"></textarea></label>
<small>{'Uses the centrally paired bridge only while the module is active in CURNT Mode. No direct API access or lamp IDs in the module.' if language=='en' else 'Verwendet die zentral gekoppelte Bridge nur im aktiven CURNT-Fokus. Keine direkten API-Zugriffe oder Lampen-IDs im Modul.'}</small></div>
<div class="creator-step"><button type="button" id="generate-ai-prompt">KI-Prompt erzeugen</button> <button type="button" class="secondary" id="copy-ai-prompt">Prompt kopieren</button>
<textarea id="ai-prompt-output" readonly placeholder="Hier erscheint der vollständige Prompt."></textarea></div>
</form></section>
<section><h2>Installierte eigene Module</h2><p>Diese Module erscheinen unter <b>Anwendungen → Module → Eigene Module</b>. Dort werden sie konfiguriert und können über <b>Modul entfernen</b> wieder gelöscht werden.</p>{installed_rows}</section>
<section><h2>Modul aus Text importieren</h2><p>Füge einen vollständigen Block im Format <code>CURNT_MODULE_BUNDLE_V1</code> oder <code>CURNT_MODULE_BUNDLE_V2</code> {('ein ' if language == 'de' else '')}<b>oder</b> wähle eine lokale Text-/Bundle-Datei aus. V2 kann lokale Binärassets wie PNG über <code>FILE-BASE64</code> vollständig mittransportieren.</p><form id="module-import-form" method="post" action="/modules/import-text"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(current_device_id, quote=True)}"><textarea id="module-text" name="module_text" placeholder="CURNT_MODULE_BUNDLE_V2&#10;---FILE: module.toml---&#10;...&#10;---FILE-BASE64: assets/logo.png---&#10;..."></textarea><label><b>Oder lokale Text-/Bundle-Datei auswählen</b><input id="module-file" type="file" accept=".txt,.bundle,.toml,text/plain"><small>Die Datei wird nur lokal im Browser gelesen und beim Import in das Textfeld übernommen.</small></label><button type="submit">Prüfen und installieren</button></form></section>
<section><h2>ZIP-Modul importieren</h2><p>Für Module mit mehreren lokalen Grafiken ist ZIP der bevorzugte Transportweg; <code>module.toml</code>, README und <code>assets/**</code> bleiben dabei gemeinsam im Bundle sichtbar.</p><p class="warning">Ausführbarer Code wird auch in ZIP-Dateien abgelehnt.</p><form method="post" action="/modules/import-zip"><input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}"><input type="hidden" name="current_device_id" value="{html.escape(current_device_id, quote=True)}"><input id="zip-file" type="file" accept=".zip,application/zip" required><input id="zip-data" type="hidden" name="zip_data"><button type="submit">ZIP prüfen und installieren</button></form></section>
<section><h2>KI-Kontext</h2><p><code>docs/AI_MODULE_CONTEXT.md</code> ist der vollständige technische Vertrag hinter dem Formular. Er beschreibt API 2, Bedingungen, Refresh, LED-Effekte, Hardwaregrenzen, Datenschutz und Tests. <code>examples/modules/example_temperature.bundle.txt</code> bleibt als importierbares Referenzmodul enthalten.</p><p><a class="button secondary" href="/modules/ai-context">Aktuellen KI-Modulvertrag herunterladen</a></p><small>Praktisch, wenn du den CURNT-Modulvertrag einer externen KI separat übergeben möchtest.</small></section>
{action_bar_html}{PAGE_LOADER_SCRIPT}<script>function updateCustomModules(){{document.querySelectorAll('[data-custom-module-toggle]').forEach(toggle=>{{const config=toggle.closest('form')?.querySelector('[data-custom-module-config]');if(config)config.hidden=!toggle.checked;}});}}document.querySelectorAll('[data-custom-module-toggle]').forEach(x=>x.addEventListener('change',updateCustomModules));updateCustomModules();const fileReadError={json.dumps('The selected file could not be read.' if language == 'en' else 'Die ausgewählte Datei konnte nicht gelesen werden.')};const bundleRequired={json.dumps('Paste bundle text or select a local bundle file.' if language == 'en' else 'Bitte Bundle-Text einfügen oder eine lokale Bundle-Datei auswählen.')};const textFile=document.getElementById('module-file');const moduleText=document.getElementById('module-text');const moduleImportForm=document.getElementById('module-import-form');textFile?.addEventListener('change',async()=>{{moduleText?.setCustomValidity('');const file=textFile.files[0];if(!file)return;try{{moduleText.value=await file.text();}}catch(error){{moduleText.value='';moduleText.setCustomValidity(fileReadError);moduleText.reportValidity();}}}});moduleText?.addEventListener('input',()=>moduleText.setCustomValidity(''));moduleImportForm?.addEventListener('submit',async event=>{{if(moduleText?.value.trim())return;const file=textFile?.files?.[0];if(!file){{event.preventDefault();moduleText?.setCustomValidity(bundleRequired);moduleText?.reportValidity();return;}}event.preventDefault();try{{moduleText.value=await file.text();moduleText.setCustomValidity('');moduleImportForm.requestSubmit();}}catch(error){{moduleText.setCustomValidity(fileReadError);moduleText.reportValidity();}}}});const zipFile=document.getElementById('zip-file');zipFile?.addEventListener('change',()=>{{const file=zipFile.files[0];if(!file)return;const reader=new FileReader();reader.onload=()=>{{document.getElementById('zip-data').value=String(reader.result).split(',')[1]||'';}};reader.readAsDataURL(file);}});
const hardwareProfile={hardware_profile_json};
// A module may target other devices: hide unavailable local LED controls, but
// preserve the explicit intent and fallback in the generated API-2 prompt.
function updateCreatorLedDependencies(){{
 const chosen=document.querySelector('[name=creator_led]:checked')?.value==='yes';
 const details=document.getElementById('creator-led-details');
 if(details)details.hidden=!chosen;
 const hint=document.getElementById('creator-led-hardware-hint');
 if(!hint)return;
 const available=hardwareProfile.addressable_leds&&hardwareProfile.led_count>0;
 hint.textContent=available?({json.dumps('Dieses Gerät unterstützt adressierbare LEDs.' if language == 'de' else 'This device supports addressable LEDs.')}):({json.dumps('Dieses Gerät hat keine gemeldeten adressierbaren LEDs. Ein Effekt kann für andere Geräte beschrieben werden; das Verhalten ohne geeignete Hardware wird ausdrücklich festgelegt.' if language == 'de' else 'This device does not report addressable LEDs. You may describe an effect for other devices; explicitly choose the fallback without compatible hardware.')});
}}
document.querySelectorAll('[name=creator_led]').forEach(el=>el.addEventListener('change',updateCreatorLedDependencies));
updateCreatorLedDependencies();
const valueOf=id=>document.getElementById(id)?.value?.trim()||'';
const checked=id=>!!document.getElementById(id)?.checked;
function generateAiModulePrompt(){{
 const led=document.querySelector('[name=creator_led]:checked')?.value||'none';
 const designs=[checked('creator-overview')?'Overview Mode':'',checked('creator-curnt')?'CURNT Mode':''].filter(Boolean);
 const prompt=`Erstelle ein installierbares deklaratives CURNT-Modul. Für reine UTF-8-Textmodule darf CURNT_MODULE_BUNDLE_V1 verwendet werden; sobald lokale Binärassets wie PNG enthalten sind, verwende CURNT_MODULE_BUNDLE_V2 mit FILE-BASE64-Abschnitten. Alternativ darfst du bei Grafikmodulen ein vollständiges ZIP-Bundle bereitstellen. Verwende API 2 und erfinde keine APIs oder Hardwarefähigkeiten.

NUTZERWUNSCH
Modulname: ${{valueOf('creator-name')}}
Beschreibung/Zweck:
${{valueOf('creator-description')}}

Home-Assistant-Integration: ${{valueOf('creator-integration')}}
Benötigte Sensoren/Entities:
${{valueOf('creator-entities')}}

Vom Nutzer eingefügter HA-State/Attribut-Output:
${{valueOf('creator-entity-output')}}

WICHTIG: Der reale HA-Output dient nur zum Verständnis der Datenstruktur. Übernimm daraus niemals private Entity-IDs bzw. andere nutzerspezifisch vergebene Entity-IDs, Räume, Orte, Namen oder andere nutzerspezifische Werte als Defaults, Beispieldaten, Screenshots oder öffentliche Dokumentation. Alle nutzerspezifischen Zuordnungen müssen über entity-Konfigurationsfelder erfolgen. Ausnahme: Wenn eine Integration selbst eine feste, dokumentierte Entity-ID für jede Installation vorgibt (z. B. eine von der Integration dokumentierte feste Sensor-ID), darf genau diese integrationsdefinierte ID als Manifest-Default des passenden entity-Feldes verwendet werden. Solche Defaults müssen weiterhin vom Nutzer überschreibbar sein.

DATENMAPPING
${{valueOf('creator-mapping')}}

DISPLAY
Gewünschter Inhalt:
${{valueOf('creator-display')}}
Benötigte Designs: ${{designs.join(', ')||'keine Auswahl'}}
Zielansichten: Nicht im Modul fest einschränken. Für API 2 muss [presentation].visibility alle drei Werte ["morning", "day", "evening"] enthalten; die tatsächliche Auswahl trifft der Nutzer später unter „Anzeigen in“.
Fachliche Zustände/Fälle:
${{valueOf('creator-states')}}
No-Data/unknown/unavailable:
${{valueOf('creator-fallback')||'Defensive CURNT-Standardbehandlung; niemals abstürzen.'}}
Formatierung/Einheiten: ${{valueOf('creator-format')}}

OVERVIEW-NOTIFICATION
Notification verwenden: ${{checked('creator-notification')?'ja':'nein'}}
Typ: ${{valueOf('creator-notification-kind')||'message'}}
Absender/Quelle: ${{valueOf('creator-notification-source')||'nicht angegeben'}}
Kurzer Text bzw. gewünschte Datenquelle: ${{valueOf('creator-notification-text')||'nicht angegeben'}}
Wenn Notification = ja: Verwende ausschließlich den dokumentierten API-2-[notification]-Vertrag. Notification ist ein unabhängiger dritter Ausgabekanal neben Overview und CURNT Mode. Im Overview wird sie im gemeinsamen Notification-Bereich dargestellt; im CURNT Mode wird dasselbe Notification-Objekt als Overlay über dem aktiven Modul dargestellt. Der Nutzer kann Overview, CURNT Mode und Benachrichtigungen unabhängig aktivieren, sofern das Manifest den jeweiligen Kanal anbietet. Eligibility, Relevanz, Conditions und bestehende Reihenfolgen bleiben maßgeblich. Keine parallele Notification-Bedingungs-, Prioritäts- oder Triggerengine bauen. CURNT zeichnet den bestehenden Trenner im Overview erst unterhalb des zusammengehörigen Datum/Uhrzeit-Kopfes; niemals eine Linie zwischen Datum und Uhrzeit hinzufügen.

MODUL-RELEVANZ / VERGLEICHE
Vergleichsregeln: ${{valueOf('creator-relevance')||'keine strukturierten Vergleichsregeln'}}
Mehrere Regeln mit ANY/ODER: ${{checked('creator-relevance-any')?'ja':'nein'}}
Wenn strukturierte Relevanz benötigt wird, nutze ausschließlich den dokumentierten API-2-Vertrag [[relevance.any]], [[relevance.overview_any]], [[relevance.curnt_any]] oder [[relevance.notification_any]] mit source, operator und statischem value. Bestehende [relevance].when-Syntax bleibt gültig. Relevanz ist keine Anzeige-Bedingung und darf CURNTs Conditions-/Triggerlogik nicht ersetzen.

ANZEIGE-BEDINGUNGEN
Bedingung 1: ${{valueOf('creator-condition-1')||'keine'}}
Verknüpfung: ${{valueOf('creator-condition-logic')}}
Bedingung 2: ${{valueOf('creator-condition-2')||'keine'}}
Das Modul darf maximal zwei vorgeschlagene Bedingungen verwenden. Bedingungen gehören zur normalen CURNT-Bedingungslogik: Entity, state oder Attribut, Operator und Wert; UND/ODER. Wenn sinnvolle Startbedingungen gewünscht sind, darf API 2 presentation.default_conditions mit config-field-Referenzen und default_condition_logic verwenden. Diese werden nur beim ersten Konfigurieren in normale benutzereigene Conditions materialisiert; Modulupdates dürfen gelöschte/geänderte Conditions nicht zurücksetzen. Keine eigene Parallel-Triggerengine implementieren.

REFRESH
Zeitnahe Refresh-Auslöser:
${{valueOf('creator-refresh')||'keine zusätzlichen'}}
Modulinterne Cadence (falls benötigt): ${{valueOf('creator-refresh-minutes')||'5'}} Minuten
CURNT-Fokus:
- [presentation].auto_foreground = true/false setzt nur den Installationsdefault für „Automatisch in den Vordergrund wechseln“. Der Benutzerwert in DisplayConfig ist danach maßgeblich.
- [live] ist der einzige API-2-Vertrag für einen fachlich andauernden Live-Zustand. Verwende capable/default_enabled/source/operator/value; presentation.focus_while ist entfernt und verboten.
- Es gibt dafür keinen modulprivaten Timer oder Scheduler. Sobald LIVE bzw. die normalen Präsentationsvoraussetzungen nicht mehr greifen, entscheidet wieder die normale Playlist.
Refresh-Trigger, LIVE, Auto-Vordergrund und Anzeige-Bedingungen sind getrennte Konzepte; keinen eigenen Fokus-Scheduler oder Prioritätshack verwenden.

CONFIG-DEFAULTS
Für API-2-Config-Felder gilt zentral: gerätespezifischer Override → verbundweiter Modul-Default → Manifest-Default → leer. Der erste im Verbund explizit konfigurierte Sensor-/Config-Wert kann den verbundweiten Default bilden; spätere Displays erben ihn, dürfen ihn aber pro Gerät überschreiben. Preview und Runtime müssen denselben effektiven Config-Vertrag verwenden. Hardwarewerte gehören niemals in Modul-Defaults oder Profile. Verwende Manifest-Entity-Defaults nur für stabile, von der Integration selbst fest vorgegebene Entity-IDs; niemals für nutzerspezifische Entity-Namen.

LED
LED-Effekt gewünscht: ${{led==='yes'?'ja':'nein'}}
Optionale Hue-Ausgabe gewünscht: ${{checked('creator-hue')?'ja':'nein'}}
Hue-Farben / Zustände: ${{checked('creator-hue')?(valueOf('creator-hue-description')||'passende Zustände deklarieren'):'keine'}}
Beschreibung: ${{valueOf('creator-led-description')||'keine'}}
Effekt-Trigger: ${{valueOf('creator-led-trigger')||'nur während der Modulanzeige'}}
Verhalten ohne geeignete Hardware: ${{valueOf('creator-led-fallback')}}
Erlaubte deklarative adressierbare CURNT-Effekte sind ausschließlich: blue_pulse, red_breathe, green_data, cyan_run, flux_capacitor, warp_core, solid_red, solid_yellow, solid_green, solid_blue, solid_white. Kein Modul darf GPIO oder LEDs direkt ansteuern. Wenn der beschriebene Effekt damit nicht sauber abbildbar ist, erkläre die Einschränkung und wähle keinen erfundenen Effekt.

ABHÄNGIGKEIT
${{valueOf('creator-dependency')||'keine zusätzliche Angabe'}}

AKTUELLES CURNT-HARDWAREPROFIL
${{JSON.stringify(hardwareProfile,null,2)}}

VERBINDLICHE CURNT-GRENZEN
- Architektur: Der Master ist Authority für Home-Assistant-Daten, Module, Conditions, Presentation, Sichtbarkeit, Refresh-/Triggerlogik und die semantischen Befehle. Der Node ist Authority für physische Hardware, Capabilities, Mindest-Refresh, Full/Fast/Partial-Ausführung, Auflösungsskalierung, GPIO/LED-Ausgabe und tatsächliches Apply. Ein Modul darf diese Trennung niemals umgehen.
- Layouts werden auf CURNTs kanonischem Render-Canvas erstellt (Portrait 480x800, Landscape 800x480). Eine abweichende physische Panelauflösung, z. B. 384x640 beim 7.5 B V1, wird erst node-seitig nach dem fertigen Render proportional skaliert. Niemals eigene Layoutvarianten oder hartcodierte Koordinaten für einzelne Panelmodelle erzeugen.
- display_colors beschreibt die physische Panelfähigkeit. Der aktuelle deklarative Modulvertrag rendert weiterhin monochrom in Schwarz/Weiß; insbesondere darf Rot bei Tri-Color-Panels nicht eigenmächtig semantisch verwendet oder vorausgesetzt werden.
- Zusätzliche Modultrigger sind opt-in. Keine versteckten Polling-, Zeit- oder Statuswechsel-Trigger erfinden. CURNTs bewusst eingebaute Sondertrigger anderer Kernmodule sind kein Präzedenzfall für Community-Module.
- Priorität, Sichtbarkeitsdauer und allgemeines Anzeigeverhalten gehören in CURNTs zentrale Presentation-Konfiguration. Im Overview ordnet CURNT Module in konfigurierbare Anzeigepositionen ein; mehrere Standard- oder Community-Module können sich eine Position teilen und das erste aktuell relevante Modul gewinnt. Notifications nutzen denselben gemeinsamen Notification-Datenvertrag in Overview und CURNT Mode; NINA ist ein Standard-Nutzer dieses Vertrags. Die bestehende Modul-/Presentation-Auswahl bleibt maßgeblich. Der CURNT Mode besitzt davon unabhängig eine flache Single-Focus-Prioritätenliste. Keine eigene Scheduler-/Prioritätslogik im Modul bauen. Wenn der Modulvertrag ein vorhandenes Standardfeld anbietet, dort konfigurieren statt einen zweiten versteckten Runtime-Default einzuführen.
- Zielplattform bleibt Raspberry-Pi-Zero-Klasse und 32-Bit-kompatibel; Nodes können Raspberry Pi oder ESP32 sein. Module dürfen keine plattformspezifische Runtime voraussetzen. Keine schweren neuen Dependencies, Polling-Loops, unnötigen Threads oder rechenintensive Dauerverarbeitung. Keine schweren neuen Dependencies, Polling-Loops, unnötigen Threads oder rechenintensive Dauerverarbeitung.
- E-Paper ist kein LCD: keine Animation auf dem Display, keine sekündlichen Refreshes. Finaler 1-Bit-Framebuffer wird verglichen; pixelgleiche Bilder dürfen nicht erneut geschrieben werden.
- Fähigkeiten wie Partial Refresh oder Graustufen niemals voraussetzen, wenn das konkrete Panel sie nicht zuverlässig unterstützt.
- GPIO, Display, LEDs, Frontlicht und Buttons ausschließlich über vorhandene CURNT-Abstraktionen verwenden.
- Keine eigene Home-Assistant-Verbindung oder aggressive Polling-Schleife. CURNT-State/Event-/Cache-Infrastruktur verwenden.
- Fehlendes HA, Netzwerk, unknown/unavailable oder fehlende Attribute dürfen die Runtime nie blockieren oder abstürzen lassen.
- API-2-RELEVANCE-COMPARE: Für rein fachliche Modul-Relevanz sind zusätzlich [[relevance.any]], [[relevance.overview_any]], [[relevance.curnt_any]] und [[relevance.notification_any]] erlaubt. Jede Regel hat source, operator = eq|ne|gt|gte|lt|lte und einen statischen skalaren value; die Regeln einer Gruppe sind ANY/ODER. Optional label_source kann den Anzeigenamen eines Treffers liefern. Designbezogene Gruppen fallen auf relevance.any zurück; wenn keine strukturierte Gruppe existiert, gilt unverändert [relevance].overview/[relevance].curnt/[relevance].when. Keine Conditions-/Triggerengine daraus bauen.
- API-2-NOTIFICATION-MATCHES: [notification].match_template darf {{matches}} verwenden und die label_source-Werte der aktuell treffenden notification_any-Regeln zusammenführen; fehlt notification_any, gilt für bestehende Bundles kompatibel die bisherige Overview-Relevanz; match_separator und match_last_separator sind rein statische Texttrenner. Das ist nur Textkomposition aus bereits ermittelter Relevanz, keine zweite Bedingungslogik.
- API-2-NOTIFICATION: Optional [notification] mit kind = warning|message|info, statischem source-Absender und genau einer Textform: text, text_source oder template+sources. Derselbe Notification-Vertrag gilt in beiden Modi: Er ist ein unabhängiger Ausgabekanal: Im Overview erscheint er im gemeinsamen Notification-Bereich, im CURNT Mode als kompaktes Overlay über dem gerade dargestellten Modul. Overview-Layout, CURNT-Layout und Notification können unabhängig angeboten und vom Nutzer unabhängig aktiviert werden. Er erzeugt keine eigene Condition, Priorität, Relevanz oder Trigger-/Refreshlogik. Das Datum bleibt im Overview immer sichtbar; die Uhrzeit ist optional. Der vorhandene Trenner beginnt erst unter diesem Kopfbereich.
- API-2-COMPOSE: Wenn mehrere Sources semantisch einen Text bilden, verwende template mit benannten sources, statt das Layout in künstliche Spalten aufzuteilen. Beispiel: template = "{{name}} · {{place}}" plus sources = {{ name = "entity.event.attribute.name", place = "entity.event.attribute.place" }}. Eine Source darf alternativ eine Inline-Tabelle {{ source = "...", format = "datetime_short", fallback = "–" }} sein und darin zusätzlich dieselbe statische map wie normale Textwerte verwenden, z. B. {{ source = "entity.plant_1.attribute.moisture_status", map = {{ Low = "braucht Wasser", ok = "genug Wasser", High = "genug Wasser" }}, fallback = "Status unbekannt" }}. Reihenfolge: Source auflösen → map → format → fallback → String komponieren → Layout. Nur einfache {{alias}}-Platzhalter, statische Maps, keine Ausdrücke oder Berechnungen.
- API-2-MAP: Ein title/text/entity_value/row mit normaler source darf optional eine statische map-Lookup-Tabelle verwenden, z. B. source = "entity.event.attribute.code", map = {{ a = "Anzeige A", b = "Anzeige B" }}, fallback = "–". Exakter Lookup, maximal 256 Einträge, nur statische skalare Manifestwerte; kein Code, keine Ausdrücke, kein Netzwerk und kein Einlesen von Asset-/JSON-/YAML-Dateien. Reihenfolge: Source → map → format → Darstellung.
- API-2-STRUCTURED-DATA: Sources dürfen verschachtelte HA-Objekt-/Listenpfade sicher adressieren, z. B. entity.driver_positions.attribute.positions[0].driver.code. Erlaubt sind nur Punktzugriffe und nichtnegative [index]-Zugriffe; fehlende Keys/Indizes müssen über fallback sauber ausfallen. Keine Wildcards, Slices oder Ausdrücke.
- API-2-LIST: type = "list" darf eine erlaubte Source auf ein HA-Array/eine Liste darstellen; max_items 1–10. Mapping-Items nur über statisches item_template + sichere item_fields wie driver.code oder tyres[0].compound, keine Ausdrücke, Sortier-/Filter-/Loop-Logik.
- API-2-TRANSFORM: Kleine kontrollierte Transformationen sind strip/upper/lower/prefix:/suffix:/truncate:/scale:/round:/clamp:. Maximal 8; keine freie Ausdruckssprache und keine Condition-Ersatzlogik.
- API-2-PREVIEW: Statische [preview]-Beispielentities/config nur für die explizite Vorschau sind erlaubt. Sie dürfen echte Live-Werte nicht überschreiben und niemals Runtime-/HA-Daten verändern.
- API-2-LED-STATE: Zustandsabhängige LEDs nur deklarativ via [led.state] source + map auf bekannte CURNT-Effekte; solid_red/yellow/green/blue/white sind zulässig. Keine freien Farben, GPIOs oder Hardwarezugriffe.
- API-2-HUE: Optional unabhängig von [led]. Nur [hue] effect oder [hue.state] source + map + fallback. Erlaubt: solid_red, solid_yellow, solid_green, solid_blue, solid_white, leerer String = Licht freigeben. Maximal 32 Zustände, source wie bei led.state. Nur angeben, wenn gewünscht; [compatibility] min_curnt = "0.7.7-rc16" verwenden. Keine Bridge-Zugangsdaten, IP-Adressen, Leuchten-IDs, direkten API-Zugriffe oder eigene Priorisierung. Die Master-Konfiguration bestimmt Lampen und Helligkeit je CURNT/Modul. Nur das aktive CURNT-Fokusmodul darf die Raumbeleuchtung beanspruchen.
- API-2-COMPAT: Neue Module API 2. Optional [compatibility] min_curnt = "0.6.7". API 1 ist nur Legacy-Kompatibilität.
- API-2-LAYOUT: Nutze bei Bedarf verschachtelbare container/group mit direction vertical/horizontal, align left/center/right/stretch, justify start/center/end/space_between, gap sowie width/height als auto/fill/Nfr/N%/Pixelzahl. Blatt-Elemente dürfen align left/center/right verwenden. Textrollen: hero, title, heading, body, small, caption. Keine freien x/y-Koordinaten.
- API-2-ASSETS: Lokale Bundle-Grafiken ausschließlich mit type = "image" aus assets/ referenzieren. SVG und PNG sind erlaubt. Unterstützt: width/height mit auto, max_width/max_height, align left/center/right, fit contain/cover, when und fallback_asset. Dynamische Auswahl darf einfache {{alias}}-Platzhalter im asset-Pfad verwenden, z. B. assets/tracks/{{circuit_id}}.svg plus sources.circuit_id. Keine URLs, absoluten Pfade, .. oder freien Dateisystemzugriffe. Für E-Paper-Outlines bevorzugt SVG + contain.
- API-2-REMOTE-ASSETS: Größere externe SVG/PNG-Bibliotheken dürfen nur deklarativ über [[assets.remote]] eingebunden werden; niemals Netzwerkcode im Modul. Pflicht: id, HTTPS-url, target relativ zu assets/ (z. B. tracks/monza.svg) und vollständiger sha256. CURNT bootstrappt und prüft Assets lokal; Renderer lädt nie aus dem Netz. Bei optionalen Grafiken fallback_asset/No-Asset vorsehen. Externe Quellen/Lizenzen im README attribuieren.
- API-2-FORMATE: number:N, percent, temperature, datetime_short, date_short, time_short. datetime_short erzeugt aus ISO-8601 in CURNTs Systemzeitzone eine kompakte Datum-/Zeitdarstellung.
- CURNT Mode: genau ein Fokusmodul und ein vollwertiger eigenständiger Screen. Die verfügbare Content-Fläche darf mit mehreren logisch gegliederten, verschachtelten Bereichen genutzt werden; stark reduziert, viel Weißraum, keine Karten/Icons/Rahmen; untere Ecken für konfigurierte Softkeys freihalten.
- Overview Mode: kompakt und kollisionsfrei für mehrere Informationen; darf dieselben Layoutprimitive verwenden, aber deutlich dichter und kleiner.
- Keine Buttons/Softkeys voraussetzen, wenn keine Eingabehardware konfiguriert ist.
- Keine LEDs = kein Effekt. COB/nicht adressierbar = keine Pixelanimation. Adressierbare WS2812/SK6812 = nur dokumentierte CURNT-Effekte.
- Wenn LED-Hardware optional ist, muss das Modul ohne sie sinnvoll degradieren. Nur bei ausdrücklich notwendiger Hardware darf [led].required = true gesetzt werden.
- Benutze die bestehende CURNT-Konfigurations-, Prioritäts-, Preview-, Test- und Migrationsarchitektur; keine parallelen Systeme.

LAYOUT-QUALITÄT
Erzeuge das Layout aus der fachlichen Informationshierarchie und nicht aus einem einzelnen Beispielmodul. F1, Wetter, Energie, Kalender, Verkehr, Sport oder Smart-Home-Module müssen mit denselben generischen Primitiven ausdrückbar sein. Nutze Container nur dort, wo sie die Informationsstruktur verbessern. Wenn mehrere Werte lediglich einen gemeinsamen Text ergeben, nutze String-Komposition statt Layoutcontainer. Keine F1-spezifischen Bausteine oder Sondertypen erfinden.

AUSGABE
1. Gib ein vollständiges importierbares Modul aus: Text-only als CURNT_MODULE_BUNDLE_V1; mit lokalen Binärassets als CURNT_MODULE_BUNDLE_V2 mit FILE-BASE64; bei mehreren Grafiken bevorzugt als ZIP-Bundle.
2. API 2 mit mindestens einem Ausgabekanal: layouts.overview, layouts.curnt oder [notification]. Biete nur sinnvolle Kanäle an; CURNT zeigt nicht angebotene Kanäle in der Modulkonfiguration deaktiviert. Notification ersetzt kein Layout.
3. Definiere alle benötigten entity/text/number/boolean/select-Konfigurationsfelder; keine privaten Defaults.
4. Verwende defensive fallbacks.
5. Falls LED-Effekt gewünscht und technisch unterstützt: [led] mit einem erlaubten effect und required passend zum gewünschten Fallback. Falls Hue gewünscht: optionales [hue] gemäß API-2-HUE unabhängig von LED-Hardware.
6. README mit Installations-/Integrationshinweis, aber ohne private Beispieldaten.
7. Erkläre nach dem Bundle kurz, welche Felder der Nutzer nach Import zuordnen und welche Anzeige-/Refresh-Bedingungen er in CURNT einstellen soll.
8. Keine Python-, JavaScript-, Shell- oder Netzwerklogik im Bundle.`;
 document.getElementById('ai-prompt-output').value=prompt;
}}
document.getElementById('generate-ai-prompt')?.addEventListener('click',generateAiModulePrompt);
document.getElementById('copy-ai-prompt')?.addEventListener('click',async()=>{{const out=document.getElementById('ai-prompt-output');if(!out.value)generateAiModulePrompt();try{{await navigator.clipboard.writeText(out.value);}}catch(e){{out.select();document.execCommand('copy');}}}});
</script></main></div></body></html>''', language)
