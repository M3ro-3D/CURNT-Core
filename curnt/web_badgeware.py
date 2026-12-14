"""Master-owned touch-device navigation and application setup (Tufty / Presto)."""
import html
from urllib.parse import urlencode
from curnt.services import badgeware
from curnt.web_help import help_trigger
from curnt.services.spotify_direct import authorized_client_id

PREFIX = 'badgeware-'

def esc(value): return html.escape(str(value), quote=True)

def url(key, page='device'):
    if page not in ('device', 'applications', 'applications_print', 'applications_room', 'applications_timer'):
        raise ValueError('Invalid Badgeware page')
    return '/?' + urlencode({'page': page, 'device': PREFIX + key})

def items(path):
    try:
        return badgeware.entries(badgeware.load(path))
    except (OSError, ValueError):
        return {}

def hardware_type(item):
    return badgeware.hardware_type(item)

def hardware_name(item, language='de'):
    if hardware_type(item) == 'presto':
        return 'Pimoroni Presto'
    return 'Pimoroni Tufty'

def hardware_icon(item):
    if hardware_type(item) == 'presto':
        return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="3" y="3" width="18" height="18" rx="2.6"/><rect x="6" y="6" width="12" height="12" rx="1"/></svg>'
    return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="4" y="5" width="16" height="14" rx="2"/><rect x="7" y="8" width="10" height="6"/><path d="M8 16h1m3 0h1m3 0h1"/></svg>'

def tabs(path, selected=''):
    rows = []
    for key, item in items(path).items():
        css = 'device-tab badgeware-tab badgeware-' + hardware_type(item) + (' active' if key == selected else '')
        title = hardware_name(item) + ' – ' + str(item.get('name', ''))
        current = 'page' if key == selected else 'false'
        rows.append('<a class="' + esc(css) + '" href="' + esc(url(key, 'applications')) + '" title="' + esc(title) + '" aria-current="' + current + '">' + hardware_icon(item) + esc(item.get('name', '')) + '</a>')
    return ''.join(rows)

def render(path, csrf, language='de'):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="return_page" value="multi">'
    form = (
        '<div id="multi-badgeware" hidden><h4>' + t('Fernbedienung hinzufügen', 'Add remote') + '</h4>'
        '<div class="compact-form-grid">'
        '<form method="post" action="/multi/badgeware/add">' + hidden + '<input type="hidden" name="badgeware_hardware" value="tufty">'
        '<div class="compact-form-row"><label>' + t('Tufty-Name', 'Tufty name') + '<input name="badgeware_name" maxlength="64" required placeholder="Tufty"></label>'
        '<button type="submit">' + t('Tufty hinzufügen', 'Add Tufty') + '</button></div>'
        '<p class="hint">' + t('Mobiles Badgeware-Gerät mit Tasten und optionalem NFC-Dock.', 'Mobile badgeware device with buttons and optional NFC dock.') + '</p></form>'
        '<form method="post" action="/multi/badgeware/add">' + hidden + '<input type="hidden" name="badgeware_hardware" value="presto">'
        '<div class="compact-form-row"><label>' + t('Presto-Name', 'Presto name') + '<input name="badgeware_name" maxlength="64" required placeholder="Presto"></label>'
        '<button type="submit">' + t('Presto hinzufügen', 'Add Presto') + '</button></div>'
        '<p class="hint">' + t('Stationäres Touch-Gerät mit festem Raum, aktuell ohne NFC.', 'Stationary touch device with a fixed room, currently without NFC.') + '</p></form>'
        '</div></div>'
    )
    rows = []
    for key, item in items(path).items():
        app = 'CURNT Music Remote' if item.get('application', 'curnt_music') == 'curnt_music' else t('Keine Anwendung eingerichtet', 'No application configured')
        rows.append(
            f'<article class="multi-node-card" data-badgeware-id="{esc(key)}"><div class="multi-node-main">'
            f'<div class="multi-node-title">{hardware_icon(item)}{esc(item["name"])}</div>'
            f'<div class="multi-node-meta">{esc(hardware_name(item))} · {app}</div></div>'
            '<div class="multi-node-actions"><form method="post" action="/multi/badgeware/remove">' + hidden +
            f'<input type="hidden" name="badgeware_id" value="{esc(key)}"><button type="submit" class="secondary">' + t('Entfernen', 'Remove') + '</button></form></div></article>'
        )
    cards = ('<section id="badgeware-devices"><h3>' + t('Touch-Geräte', 'Touch devices') + '</h3><div class="multi-node-list">' + ''.join(rows) + '</div></section>') if rows else ''
    return form, cards

# Compact settings rows shared by the touch-device pages; FLOW shell untouched.
COMPACT_CSS = r"""<style>
.bw-settings{font-size:14px;line-height:1.4}.bw-settings h3{margin:0!important;font-size:1.08rem}.bw-settings h4{margin:0 0 6px!important;font-size:.94rem}.bw-settings .bw-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}.bw-settings .bw-head .context-help-row{margin:0!important}.bw-settings form{margin:0!important;padding:0!important}.bw-settings .bw-group{border-top:1px solid var(--line,#ccc);padding:12px 0;margin:0!important}.bw-settings .bw-row{display:grid;grid-template-columns:minmax(130px,210px) minmax(0,340px) auto;align-items:center;gap:8px 14px;padding:5px 0;max-width:740px}.bw-settings .bw-row>label,.bw-settings .bw-row>span,.bw-settings label.bw-check{margin:0!important;line-height:1.35;font-size:14px}.bw-settings .bw-row select,.bw-settings .bw-row input:not([type=checkbox]),.bw-settings textarea{font:inherit;width:100%;max-width:340px;min-width:0;min-height:32px;margin:0!important;padding:5px 8px!important}.bw-settings .bw-row input[type=range]{padding:0!important;min-height:24px;accent-color:#111}.bw-settings .bw-slider{display:flex;align-items:center;gap:10px}.bw-settings .bw-slider output{min-width:44px;text-align:right;font-variant-numeric:tabular-nums}.bw-settings button:not(.context-help-link){min-height:32px;width:auto!important;margin:0!important;padding:6px 11px!important;font-size:13px!important;white-space:normal}.bw-settings .bw-check{display:flex;align-items:center;gap:7px}.bw-settings .bw-check input[type=checkbox]{margin:0!important;width:auto;flex:none}.bw-settings .bw-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0 0}.bw-settings .bw-status{font-size:13px;color:var(--muted,#666);margin:4px 0}.bw-settings .bw-code{max-width:570px;margin-top:8px;padding:8px 0}.bw-settings .bw-code textarea{max-width:100%;font-family:monospace;min-height:105px;display:block}.bw-settings .bw-nfc-assignments{padding:9px 0;margin-top:8px}.bw-settings .bw-nfc-assignments>summary{margin-bottom:5px}.bw-settings details.bw-code,.bw-settings details.bw-dock{border:0!important;padding:7px 0!important;margin:4px 0!important;background:none!important}.bw-settings details summary{cursor:pointer;font-weight:600}.bw-settings .bw-media-head{font-size:12px;color:var(--muted,#666);border-bottom:1px solid var(--line,#ccc)}.bw-settings .badgeware-media-row{padding:0;margin:0!important}.bw-settings .badgeware-media-row:not(:has(input[type=checkbox]:checked)) .badgeware-media-options{display:none}.bw-settings .bw-row.bw-media-sub{padding-left:30px;border-left:2px solid var(--line,#ccc);margin:4px 0 6px 14px;max-width:726px}.bw-settings .bw-row.bw-media-sub select{max-width:294px}.bw-settings .bw-status:empty{display:none}.bw-settings [data-badgeware-details]{padding-top:6px}.bw-settings .bw-row>button{justify-self:start}.bw-settings .bw-code label{margin:0!important}.bw-settings .bw-head h3{min-width:0}.bw-settings .bw-head{justify-content:flex-start!important}.bw-settings .bw-head h3{white-space:nowrap!important;width:max-content!important;max-width:none!important;flex:0 0 auto!important}.bw-settings .bw-head .context-help-row{flex:0 0 auto!important}.bw-settings .bw-group [hidden]{display:none!important}.bw-settings form:not(:has(input[name=caselights_enabled]:checked)) .bw-led-level{display:none}.bw-settings form:not(:has(input[name=display_auto_brightness]:checked)) .bw-auto-brightness{display:none}
@media(max-width:600px){.bw-settings .bw-row{grid-template-columns:minmax(110px,.85fr) minmax(0,1.15fr);gap:6px 10px;padding:5px 0}.bw-settings .bw-row>button{grid-column:2}.bw-settings .bw-row.bw-media-sub{padding-left:15px;margin-left:8px}.bw-settings .bw-row.bw-media-sub select{max-width:100%}.bw-settings .bw-row select,.bw-settings .bw-row input:not([type=checkbox]){max-width:100%;font-size:13px}.bw-settings .bw-row>label,.bw-settings .bw-row>span,.bw-settings label.bw-check{font-size:13px}.bw-settings .bw-head{margin-bottom:10px}.bw-settings .bw-group{padding:10px 0}}
@media(max-width:340px){.bw-settings .bw-row{grid-template-columns:1fr}.bw-settings .bw-row>button{grid-column:1}.bw-settings .bw-media-head{display:none}}
</style>"""

COMPACT_CSS = COMPACT_CSS.replace('</style>', r"""
.bw-settings .bw-head .context-help-row{width:auto!important;max-width:max-content!important;flex:0 0 auto!important}
.bw-settings .bw-music-top{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-top:1px solid var(--line,#ccc);gap:0;align-items:start}
.bw-settings .bw-music-top>.bw-group{border-top:0!important;padding:12px 0!important;min-width:0}
.bw-settings .bw-music-top>.bw-music-source{padding-right:22px!important}
.bw-settings .bw-music-top>.bw-music-layout{border-left:1px solid var(--line,#ccc);padding-left:22px!important}
.bw-settings .bw-music-top .bw-row{grid-template-columns:minmax(0,95px) minmax(0,1fr);gap:7px;max-width:none}
.bw-settings .bw-music-top .bw-row select,.bw-settings .bw-music-top .bw-row input{width:100%;max-width:none}
.bw-settings .bw-media-choices{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 12px;max-width:none;padding:2px 0 5px}
.bw-settings .bw-media-group{padding:7px 0!important}
.bw-settings .bw-media-footer{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.bw-settings .bw-media-footer details.bw-media-advanced{width:100%;min-width:0;border:0!important;margin:0!important;padding:5px 0!important;background:none!important}
.bw-settings .bw-media-footer .bw-app-save{padding:0!important;border:0!important;min-height:0;margin-left:0!important}
.bw-settings .bw-media-footer details[open]+.bw-app-save{margin-left:0!important}
@media(max-width:720px){.bw-settings .bw-media-choices{grid-template-columns:repeat(2,minmax(0,1fr))}}
.bw-settings .bw-playlists-fixed{font-size:13px;font-weight:600;line-height:1.35}
.bw-settings .bw-media-option{min-width:0}
.bw-settings .bw-app-save{padding:10px 0 18px!important;margin:0!important;border-bottom:1px solid var(--line,#ccc);min-height:44px}
.bw-settings .bw-music-dock{border-top:0!important;padding:12px 0!important}
.bw-settings .bw-music-dock details.bw-dock{margin:0!important;padding:0!important}
@media(max-width:720px){.bw-settings .bw-music-top{grid-template-columns:1fr}.bw-settings .bw-music-top>.bw-music-source{padding-right:0!important}.bw-settings .bw-music-top>.bw-music-layout{border-left:0;border-top:1px solid var(--line,#ccc)!important;padding-left:0!important}.bw-settings .bw-music-top .bw-row{grid-template-columns:minmax(95px,1fr) minmax(0,1.8fr)}}
@media(max-width:400px){.bw-settings .bw-media-choices{grid-template-columns:1fr 1fr;gap:8px}.bw-settings .bw-media-choices label.bw-check{font-size:12px;line-height:1.25}.bw-settings .bw-music-top .bw-row{grid-template-columns:minmax(82px,1fr) minmax(0,1.4fr)}}
.bw-settings .bw-source-head{display:flex;align-items:baseline;gap:4px 12px;flex-wrap:wrap;min-height:1.55rem;margin-bottom:6px}
.bw-settings .bw-source-head h4{margin:0!important}
.bw-settings .bw-source-status{font-size:12px;line-height:1.35;color:var(--muted,#666);min-width:0;overflow-wrap:anywhere}
.bw-settings .bw-music-layout h4{min-height:1.55rem;margin-bottom:6px!important}
.bw-settings .bw-music-top>.bw-group{padding-top:10px!important;padding-bottom:10px!important}
.bw-settings .bw-music-top{column-gap:0}
.bw-settings .bw-music-top>.bw-music-source{padding-right:22px!important}
.bw-settings .bw-music-top>.bw-music-layout{padding-left:22px!important}
@media(max-width:720px){.bw-settings .bw-music-top>.bw-music-source{padding-right:0!important}.bw-settings .bw-music-top>.bw-music-layout{padding-left:0!important}}
.bw-settings .bw-device-downloads{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));align-items:start;gap:12px 24px}
.bw-settings .bw-device-downloads>.bw-actions{display:grid;justify-items:start;align-items:start;gap:6px;margin:3px 0;min-width:0}
.bw-settings .bw-update{display:grid;gap:10px;max-width:760px}
.bw-settings .bw-update form.bw-upload{display:flex;flex-wrap:wrap;gap:10px;align-items:end}
.bw-settings .bw-upload label{display:grid;gap:6px;min-width:0;flex:1 1 260px;margin:0!important}
.bw-settings .bw-upload input[type=file]{width:100%;max-width:100%;min-width:0;box-sizing:border-box}
.bw-settings .bw-update form.bw-update-actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.bw-settings .bw-update button,.bw-settings .bw-device-downloads button{min-height:38px}
.bw-settings .bw-update .bw-status{margin:0}

.bw-settings .bw-inline-settings{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:4px 20px;align-items:center;max-width:950px}
.bw-settings .bw-inline-settings>.bw-row{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px}
.bw-settings .bw-inline-settings input[type=number]{max-width:110px}
.bw-settings .bw-inline-settings .bw-slider{min-width:0}
.bw-settings .bw-inline-settings .bw-slider input{min-width:0}
.compact-form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px 20px;max-width:900px}
.compact-form-grid form{border-top:1px solid var(--line,#ccc);padding-top:10px}
</style>""")

def compact_head(title, topic, language):
    return COMPACT_CSS + '<section class="page-section page-active page-first bw-settings"><div class="bw-head"><h3>' + esc(title) + '</h3>' + help_trigger(topic, 'Help' if language == 'en' else 'Hilfe') + '</div>'

def row(label, control, suffix=''):
    return '<div class="bw-row"><span>' + label + '</span>' + control + suffix + '</div>'

def check(name, label, selected):
    return '<label class="bw-check"><input type="checkbox" name="' + name + '" value="1"' + (' checked' if selected else '') + '>' + label + '</label>'

def device_body(path, key, csrf, language='de', message=''):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    doc = badgeware.load(path)
    item = badgeware.entries(doc)[key]
    is_presto = hardware_type(item) == 'presto'
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    out = compact_head(t('Gerät', 'Device'), ('presto-device' if is_presto else 'tufty-device'), language)
    if message:
        out += '<p role="status">' + esc(message[0] if isinstance(message, (tuple, list)) else message) + '</p>'
    out += '<div class="bw-group badgeware-master-connection" data-badgeware-id="' + esc(key) + '" data-language="' + ('en' if en else 'de') + '" data-nfc-reader-enabled="' + ('0' if is_presto else ('1' if item.get('nfc_reader_enabled') is True else '0')) + '">' + hidden + '<h4>' + t('CURNT-Verbindung', 'CURNT connection') + '</h4>'
    from curnt.services.tufty_download import enabled_apps, APP_LABELS
    selected_apps = enabled_apps(doc, key)
    out += '<div class="bw-device-downloads"><div class="bw-actions"><button type="button" class="secondary" data-badgeware-reveal>' + t('Konfigurationsdatei erstellen', 'Create configuration file') + '</button><span class="bw-status">' + (t('Für alle Tufty-Apps', 'For all Tufty apps') if not is_presto else t('Presto-Konfiguration', 'Presto configuration')) + '</span></div>'
    out += '<div class="bw-actions bw-package"><form method="post" action="/multi/badgeware/app-package">' + hidden
    out += '<button type="submit"' + ('' if selected_apps or is_presto else ' disabled') + '>' + (t('Presto herunterladen (.zip)', 'Download Presto (.zip)') if is_presto else t('Aktivierte Apps herunterladen (.zip)', 'Download enabled apps (.zip)')) + '</button></form>'
    out += '<span class="bw-status">' + (t('Presto-Software', 'Presto software') if is_presto else (', '.join(APP_LABELS[app] for app in selected_apps) if selected_apps else t('Noch keine App aktiviert', 'No app enabled'))) + '</span></div></div>'
    out += '<p class="bw-status">' + t('Nur ausgewählte Apps und gemeinsame UI-Dateien. Zugangsdaten bleiben separat.', 'Enabled apps and shared UI files only. Credentials stay separate.') + '</p>'
    if is_presto:
        out += '<p class="bw-status"><strong>' + t('Hinweis:', 'Note:') + '</strong> ' + t('Presto: feste Raumzuordnung unter Gerät.', 'Presto: fixed room assignment under Device.') + '</p>'
    out += '<div data-badgeware-details hidden>' + row(t('Master-Adresse', 'Master address'), '<input aria-label="' + t('Master-Adresse', 'Master address') + '" type="url" data-badgeware-master-url placeholder="https://192.168.x.x:8443" autocomplete="off">')
    out += '<div class="bw-actions"><button type="button" data-badgeware-download disabled>' + t('curnt_shared_config.py herunterladen', 'Download curnt_shared_config.py') + '</button><span class="bw-status">' + t('Ziel: /curnt_shared_config.py', 'Target: /curnt_shared_config.py') + '</span></div>'
    out += '<details class="bw-code"><summary>' + t('Dateiinhalt anzeigen / kopieren', 'Show / copy file contents') + '</summary><label for="badgeware-credentials-' + esc(key) + '">curnt_shared_config.py</label><textarea readonly id="badgeware-credentials-' + esc(key) + '" rows="5" spellcheck="false" data-badgeware-config></textarea><div class="bw-actions"><button type="button" class="secondary" data-badgeware-copy disabled>' + t('Kopieren', 'Copy') + '</button></div></details><p class="bw-status" data-badgeware-error role="status"></p></div></div>'
    if not is_presto and selected_apps:
        from curnt.services.badgeware_update import status, available
        u=status(path,key); phase=u.get('state','idle')
        try: release=available(path,key)
        except (ValueError,OSError): release={'version':'—','source':'invalid'}
        phases={'idle':('Bereit','Ready'),'queued':('Wartet auf Gerät','Waiting for device'),'downloading':('Download / Neustart ausstehend','Download / reboot pending'),'installed':('Installiert','Installed'),'failed':('Fehlgeschlagen','Failed'),'cancelled':('Abgebrochen','Cancelled')}
        out += '<div class="bw-group bw-update"><h4>'+t('Software-Update (experimentell)','Software update (experimental)')+'</h4><p class="bw-status">'+t('Installiert: ','Installed: ')+esc(u.get('installed','—'))+' · '+t('Verfügbar: ','Available: ')+esc(release['version'])+' · '+t(*phases.get(phase,phases['idle']))+'</p>'
        out += '<p class="bw-status">'+t('Quelle: ','Source: ')+t(*({'tufty_uploaded':('Hochgeladenes Tufty-Paket','Uploaded Tufty package'),'tufty_bundled':('Mitgeliefertes Tufty-Paket','Bundled Tufty package'),'invalid':('Ungültiges Paket','Invalid package')}[release['source']]))+'</p>'
        out += '<form class="bw-upload" method="post" enctype="multipart/form-data" action="/multi/badgeware/update-upload">'+hidden+'<label>'+t('Tufty-Testpaket (.zip)','Tufty test package (.zip)')+' <input type="file" name="presto_package" accept=".zip,application/zip" required></label> <button type="submit">'+t('Paket hochladen','Upload package')+'</button></form>'
        out += '<form class="bw-update-actions" method="post" action="/multi/badgeware/update">'+hidden
        if phase in ('queued','downloading'):
            out += '<button name="update_action" value="cancel">'+t('Abbrechen','Cancel')+'</button>'
        else:
            out += '<button name="update_action" value="queue">'+t('Manuell bereitstellen','Prepare manually')+'</button>'
            if release['source']!='tufty_bundled':out += ' <button class="secondary" name="update_action" value="bundled">'+t('Mitgeliefertes Paket wählen','Use bundled package')+'</button>'
        out += '</form><p class="bw-status">'+t('Neue Versionen werden automatisch bereitgestellt. Einmalig USB-Bootstrap installieren. USB-Strom oder Akku über 50 %, CURNT UPDATE öffnen und B drücken.','New versions are available automatically. Install USB bootstrap once. Use USB power or a battery above 50%, open CURNT UPDATE and press B.')+'</p></div>'
    if is_presto:
        from curnt.services.badgeware_update import status, available
        u=status(path,key); phase=u.get('state','idle')
        try: release=available(path)
        except (ValueError,OSError): release={'version':'—','source':'invalid'}
        names={'idle':('Bereit','Ready'),'queued':('Wartet auf Gerät','Waiting for device'),'downloading':('Download / Neustart ausstehend','Download / reboot pending'),'installed':('Installiert','Installed'),'failed':('Fehlgeschlagen','Failed'),'cancelled':('Abgebrochen','Cancelled')}
        out += '<div class="bw-group bw-update"><h4>'+t('Software-Update','Software update')+'</h4><p class="bw-status">'+t('Installiert: ','Installed: ')+esc(u.get('installed','—'))+' · '+t('Verfügbar: ','Available: ')+esc(release['version'])+' · '+t(*names.get(phase,names['idle']))+'</p>'
        out += '<p class="bw-status">'+t('Quelle: ','Source: ')+t(*({'uploaded':('Hochgeladenes Presto-Paket','Uploaded Presto package'),'bundled':('Mitgeliefertes Presto-Paket','Bundled Presto package'),'invalid':('Ungültiges Paket','Invalid package')}[release['source']]))+'</p>'
        out += '<form class="bw-upload" method="post" enctype="multipart/form-data" action="/multi/badgeware/update-upload">'+hidden+'<label>'+t('Neues Presto-ZIP (für alle Presto-Geräte)','New Presto ZIP (all Presto devices)')+' <input type="file" name="presto_package" accept=".zip,application/zip" required></label> <button type="submit">'+t('Paket hochladen','Upload package')+'</button></form>'
        out += '<form class="bw-update-actions" method="post" action="/multi/badgeware/update">'+hidden
        if phase=='queued': out += '<button name="update_action" value="cancel">'+t('Abbrechen','Cancel')+'</button>'
        elif phase=='downloading': out += '<p>'+t('Dateien angefordert: ','Files requested: ')+esc(str(u.get('sent',0)))+' / '+esc(str(u.get('total',0)))+' B</p>'
        else:
            if release['source']!='invalid': out += '<button name="update_action" value="queue">'+t('Manuell bereitstellen','Prepare manually')+'</button>'
            if release['source']!='bundled': out += ' <button class="secondary" name="update_action" value="bundled">'+t('Mitgeliefertes Paket wählen','Use bundled package')+'</button>'
        out += '</form><p class="bw-status">'+t('Neue Versionen werden automatisch bereitgestellt. Presto installiert im unbenutzten Hauptmenü.','New versions are available automatically. Presto installs in the idle main menu.')+'</p></div>'
    if is_presto:
        from curnt.services.room_control import rooms
        selected = badgeware.resolved_fixed_room(doc,key)
        options = '<option value="">'+t('Raum auswählen','Select room')+'</option>'
        options += ''.join('<option value="'+esc(rid)+'"'+(' selected' if rid==selected else '')+'>'+esc(room['name'])+'</option>' for rid,room in rooms(doc).items())
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="presto_room_settings" value="1"><div class="bw-group"><h4>'+t('Standardraum','Default room')+'</h4>'+row(t('Raum','Room'),'<select name="fixed_room">'+options+'</select>')
        out += row(t('Spotify-Wiedergabeziel (exakter Gerätename)','Spotify playback target (exact device name)'),'<input name="presto_music_target" maxlength="256" value="'+esc(item.get('presto_music_target',''))+'">')
        out += '<p class="bw-status">'+t('Weitere freigegebene Räume: optionales exaktes Spotify-Ziel pro Raum. Ohne Ziel ist dort keine Musiksteuerung möglich.','Additional allowed rooms: optional exact Spotify target per room. No target means no music control there.')+'</p>'
        mapping=item.get('presto_room_targets',{})
        out += '<input type="hidden" name="presto_room_choices_present" value="1">'
        for rid,room in rooms(doc).items():
            out += row(room['name'],'<label><input type="checkbox" name="presto_room_access" value="'+esc(rid)+'"'+(' checked' if rid in mapping else '')+'>'+t('Raumwechsel erlauben','Allow room selection')+'</label> <input name="presto_target_'+esc(rid)+'" maxlength="256" placeholder="Spotify" value="'+esc(mapping.get(rid,''))+'">')
        out += '<p class="bw-status">'+t('Der Standardraum gilt nach Neustart; die Auswahl am Presto ist temporär.','The default room applies after restart; selection on Presto is temporary.')+'</p><button>'+t('Speichern','Save')+'</button></div></form>'
    if is_presto:
        idle=badgeware.presto_idle_seconds(doc,key)
        opts=''.join('<option value="'+str(n)+'"'+(' selected' if n==idle else '')+'>'+label+'</option>' for n,label in [(0,t('Nie','Never'))]+[(n,str(n//60)+' min') for n in (60,120,180,300,600,900,1800)])
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="presto_standby_settings" value="1"><div class="bw-group"><h4>'+t('Display-Standby','Display standby')+'</h4>'+row(t('Display aus nach','Display off after'),'<select name="presto_idle_seconds">'+opts+'</select>')+'<p class="bw-status">'+t('Erste Berührung weckt nur das Display. WLAN bleibt aktiv. Musik, Timer und laufender Druck in Print Monitor verhindern Standby. USB-Strom ist keine Ausnahme.','First touch only wakes the display. Wi-Fi stays connected. Music, timers and active prints in Print Monitor prevent standby. USB power is not an exception.')+'</p><button>'+t('Speichern','Save')+'</button></div></form>'
    brightness = badgeware.display_brightness(doc, key)
    ambient = badgeware.display_ambient_settings(doc, key)
    led_enabled = item.get('caselights_enabled', doc.get('caselights_enabled', False) if key == 'legacy' else False)
    led_brightness = item.get('caselights_brightness', doc.get('caselights_brightness', 12) if key == 'legacy' else 12)
    def slider(name, value, minimum, label):
        return '<div class="bw-slider"><input aria-label="' + label + '" type="range" name="' + name + '" min="' + str(minimum) + '" max="100" value="' + esc(value) + '" oninput="this.nextElementSibling.textContent=this.value+&quot;%&quot;"><output>' + esc(value) + '%</output></div>'
    out += '<form method="post" action="/multi/badgeware/device">' + hidden + '<input type="hidden" name="device_visual_settings" value="1">'
    out += '<div class="bw-group"><h4>' + t('Display und Beleuchtung', 'Display and illumination') + '</h4>'
    out += row(t('Manuelle Displayhelligkeit (%)', 'Manual display brightness (%)'), slider('display_brightness', brightness, 5, t('Manuelle Displayhelligkeit', 'Manual display brightness')))
    if not is_presto:
        out += '<div class="bw-row"><span>' + t('Automatische Displayhelligkeit', 'Automatic display brightness') + '</span>' + check('display_auto_brightness', t('Lichtsensor verwenden', 'Use light sensor'), ambient['display_auto_brightness']) + '</div>'
        out += '<div class="bw-auto-brightness"><div class="bw-inline-settings">'
        out += row(t('Minimum bei Dunkelheit (%)', 'Minimum in darkness (%)'), slider('display_brightness_min', ambient['display_brightness_min'], 5, t('Minimale Helligkeit', 'Minimum brightness')))
        out += row(t('Maximum bei Helligkeit (%)', 'Maximum in bright light (%)'), slider('display_brightness_max', ambient['display_brightness_max'], 5, t('Maximale Helligkeit', 'Maximum brightness')))
        out += '</div><p class="bw-status">' + t('Misst das Umgebungslicht direkt am Gerät. Regelt sanft nach; bei ausgeschaltetem Display bleibt die Beleuchtung aus.', 'Reads ambient light on the device itself. Adjusts smoothly; stays off while the screen sleeps.') + '</p></div>'
    out += '<div class="bw-row"><span>' + t('Rückseitige Beleuchtung', 'Rear illumination') + '</span>' + check('caselights_enabled', t('Aktiviert', 'Enabled'), led_enabled) + '</div><div class="bw-led-level">' + row(t('LED-Helligkeit (%)', 'LED brightness (%)'), slider('caselights_brightness', led_brightness, 0, t('LED-Helligkeit', 'LED brightness'))) + ('<p class="bw-status">'+t('Full-Cover: native LED-Helligkeit (0 % = aus).','Full-cover: native LED brightness (0% = off).')+'</p>' if is_presto else '') + '</div>'
    out += '</div>'
    if not is_presto:
        sleep_minutes = badgeware.deep_sleep_minutes(doc, key)
        out += '<div class="bw-group"><h4>' + t('Energieverwaltung', 'Power management') + '</h4><input type="hidden" name="deep_sleep_settings" value="1">'
        out += '<div class="bw-inline-settings">' + row(t('Automatischer Tiefschlaf', 'Automatic deep sleep'), check('deep_sleep_enabled', t('Aktiviert', 'Enabled'), bool(sleep_minutes)))
        out += row(t('Inaktivitätsdauer (Minuten)', 'Inactivity timeout (minutes)'), '<input type="number" name="deep_sleep_minutes" min="1" max="1440" step="1" required value="' + str(sleep_minutes or 15) + '">')
        out += '</div><p class="bw-status">' + t('Kein Tiefschlaf bei USB-Strom, laufender Musik, aktivem Timer, offenem Alarm, laufendem Druck (nur in Print Monitor) oder unbekanntem relevanten Status.', 'Deep sleep is prevented by USB power, music playback, active timers, unacknowledged alarms, active print jobs (only in Print Monitor) or unknown relevant status.') + '</p>'
        out += '<p class="bw-status"><strong>' + t('Einschränkungen:', 'Limitations:') + '</strong> ' + t('Im Tiefschlaf keine NFC-Erkennung, Statusaktualisierung oder automatische Aktivierung durch Musik, Timer oder Druck. Zum Aufwecken eine Fronttaste drücken. Bei aktiviertem Tiefschlaf verbindet sich WLAN im Display-Standby kurz zur Aktivitätsprüfung. Für automatisches Fortsetzen siehe Tufty-Installationsanleitung.', 'In deep sleep, NFC detection and status updates stop. Music, timers and print jobs cannot wake the device. Press a front button to wake. When enabled, Wi-Fi briefly reconnects in display standby to check activity. For automatic resume see the Tufty installation guide.') + '</p>'
        out += '</div>'
    if not is_presto:
        out += '<div class="bw-group"><h4>' + t('NFC und Zubehör', 'NFC and accessories') + '</h4>'
        out += '<div class="bw-row"><span>' + t('NFC-Leser (PN532)', 'NFC reader (PN532)') + '</span>' + check('nfc_reader_enabled', t('Aktiviert (I²C)', 'Enabled (I2C)'), item.get('nfc_reader_enabled') is True) + '</div>'
        out += '<p class="bw-status">' + t('Nach dem Aktivieren die Konfigurationsdatei oben neu erzeugen und auf den Tufty kopieren. Der PN532 muss auf I²C stehen. In Room Control zusätzlich passive NFC-Docks einschalten.', 'After enabling, regenerate the configuration file above and copy it to the Tufty. PN532 must use I2C mode. Also enable passive NFC docks in Room Control.') + '</p>'
        from curnt.services.nfc_tags import last_seen
        seen = last_seen(path, key)
        out += '<div class="bw-nfc-last"><h5>' + t('Letzter NFC-Scan', 'Last NFC scan') + '</h5><p class="bw-status">' + t('Tag am Tufty scannen; der Master zeigt hier die zuletzt gemeldete UID.', 'Scan a tag on the Tufty; the master displays the last reported UID.') + '</p><div class="bw-actions"><code data-nfc-scan-uid>' + esc(seen.get('uid') or '—') + '</code><span data-nfc-scan-name>' + esc(seen.get('name') or '') + '</span><button type="button" class="secondary" data-nfc-refresh data-device="' + esc(key) + '">' + t('Aktualisieren', 'Refresh') + '</button></div><p class="bw-status">' + t('Tag-Namen und neue Tags verwaltest du zentral unter Master → System.', 'Manage tag names and new tags centrally under Master → System.') + '</p></div>'
        out += '''<script>(function(){const b=document.querySelector('[data-nfc-refresh]');if(!b)return;async function refresh(){try{const r=await fetch('/api/tufty/nfc/last?device='+encodeURIComponent(b.dataset.device),{cache:'no-store'});if(!r.ok)return;const data=await r.json();document.querySelector('[data-nfc-scan-uid]').textContent=data.uid||'—';document.querySelector('[data-nfc-scan-name]').textContent=data.name&&data.name!==data.uid?data.name:'';}catch(e){}}b.addEventListener('click',refresh);})();</script>'''
    out += '<div class="bw-actions"><button type="submit">' + t('Speichern', 'Save') + '</button></div></form></section>'
    return out

def application_body(path, key, csrf, language='de', message='', *, ha_states=()):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    doc = badgeware.load(path)
    item = badgeware.entries(doc)[key]
    cfg = {**doc, **item}
    is_presto = hardware_type(item) == 'presto'
    active = item.get('application', 'curnt_music') == 'curnt_music'
    connected = bool(authorized_client_id(path.parent / 'spotify_direct_tokens.json'))
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    def select(name, current, choices, label):
        return '<select name="' + name + '" aria-label="' + label + '">' + ''.join('<option value="' + v + '"' + (' selected' if v == current else '') + '>' + t(de, en) + '</option>' for v, de, en in choices) + '</select>'
    out = compact_head('MUSIC REMOTE', ('presto-music' if is_presto else 'tufty-music'), language)
    if message:
        out += '<p role="status">' + esc(message[0] if isinstance(message, (tuple, list)) else message) + '</p>'
    out += '<form method="post" action="/multi/badgeware/application" id="bw-music-all">' + hidden + '<input type="hidden" name="music_all_settings" value="1">'
    provider = item.get('provider', 'home_assistant')
    entity = str(cfg.get('entity_id') or '')
    out += '<div class="bw-music-top"><div class="bw-group bw-music-source"><div class="bw-source-head"><h4>' + t('Musikquelle', 'Music source') + '</h4>'
    out += '<span data-direct-music-source class="bw-source-status"' + (' hidden' if provider != 'spotify_direct' else '') + '>' + (t('Spotify autorisiert', 'Spotify authorized') if connected else t('Spotify nicht autorisiert', 'Spotify not authorized') + ' · <a href="/?page=system#spotify-system">' + t('Einrichten', 'Set up Spotify') + '</a>') + '</span></div>'
    out += row(t('Datenquelle', 'Source'), select('music_provider', provider, [('spotify_direct', 'Spotify Web API', 'Spotify Web API'), ('home_assistant', 'Spotify über Home Assistant', 'Spotify via Home Assistant')], t('Datenquelle', 'Source')))
    out += '<div data-ha-music-source' + (' hidden' if provider != 'home_assistant' else '') + '>' + row(t('Spotify-Entität', 'Spotify entity'), '<input aria-label="' + t('Spotify-Entität', 'Spotify entity') + '" name="music_entity" list="badgeware-ha-players" value="' + esc(entity) + '" placeholder="media_player.spotify_..." autocomplete="off">') + '<datalist id="badgeware-ha-players">'
    for state in ha_states or ():
        eid = state.get('entity_id', '')
        if isinstance(eid, str) and eid.startswith('media_player.'):
            out += '<option value="' + esc(eid) + '">' + esc((state.get('attributes') or {}).get('friendly_name', eid)) + '</option>'
    out += '</datalist></div></div>'
    if not active:
        return out + '</div><div class="bw-actions"><button type="submit">' + t('Anwendung einrichten', 'Set up application') + '</button></div></form></section>'
    out += '<div class="bw-group bw-music-layout"><h4>' + t('Darstellung', 'Display layout') + '</h4>' + row(t('Player-Layout', 'Player layout'), select('display_mode', badgeware.display_mode(doc, key), [('cover', 'Mit Albumcover', 'With album cover'), ('text', 'Ohne Albumcover – große Schrift', 'Without album cover – large text'), ('full_cover', 'Vollbild-Cover mit schwebenden Infos', 'Fullscreen cover with floating information')] + ([('contour_large','Großes Cover mit Verlauf (Presto)','Large cover with gradient (Presto)')] if is_presto else []), t('Player-Layout', 'Player layout'))) + ' </div></div>'
    if provider in ('spotify_direct', 'home_assistant'):
        enabled = badgeware.media_categories(doc, key)
        sorts = badgeware.media_sort(doc, key)
        sort_options = [('spotify', 'Spotify-Reihenfolge', 'Spotify order'), ('alphabetical', 'Alphabetisch (A–Z)', 'Alphabetical (A–Z)'), ('recent', 'Zuletzt gehört (CURNT)', 'Recently played (CURNT)')]
        def sorting(category, label):
            opts = sort_options if provider == 'spotify_direct' or category == 'tracks' else sort_options[:2]
            current = sorts[category] if any(o[0] == sorts[category] for o in opts) else 'spotify'
            return select('sort_' + category, current, opts, t('Sortierung', 'Sort order') + ' · ' + label)
        out += '<div class="bw-group bw-media-group"><h4>' + t('Medienauswahl', 'Media selection') + '</h4>'
        out += '<div class="bw-media-choices"><span class="bw-playlists-fixed">' + t('✓ Playlists (immer verfügbar)', '✓ Playlists (always available)') + '</span>'
        for category, de, eng in [('podcasts', 'Podcasts (experimentell)', 'Podcasts (experimental)'), ('artists', 'Gefolgte Künstler', 'Followed artists'), ('albums', 'Gespeicherte Alben', 'Saved albums'), ('tracks', 'Lieblingssongs', 'Liked songs')]:
            out += '<div class="bw-media-option">' + check('media_' + category, t(de, eng), category in enabled) + '</div>'
        out += '</div><div class="bw-media-footer"><details class="bw-media-advanced"><summary>' + t('Sortierung und weitere Einstellungen', 'Sorting and advanced settings') + '</summary>'
        out += row('Playlists', sorting('playlists', 'Playlists'))
        for category, de, eng in [('podcasts', 'Podcasts', 'Podcasts'), ('artists', 'Künstler', 'Artists'), ('albums', 'Alben', 'Albums'), ('tracks', 'Lieblingssongs', 'Liked songs')]:
            out += '<div data-media-dep="' + category + '"' + ('' if category in enabled else ' style="display:none"') + '>'
            out += row(t(de, eng), sorting(category, t(de, eng)))
            if category == 'podcasts' and provider == 'spotify_direct':
                out += '<div class="bw-row bw-media-sub"><span>' + t('Podcast-Wiedergabe', 'Podcast playback') + '</span>' + select('podcast_mode', badgeware.podcast_mode(doc, key), [('episodes', 'Folge auswählen', 'Choose episode'), ('latest', 'Neueste Folge starten', 'Play latest episode')], t('Podcast-Wiedergabe', 'Podcast playback')) + '</div>'
            out += '</div>'
        out += '</details><div class="bw-actions bw-app-save"><button type="submit">' + t('Musikeinstellungen speichern', 'Save music settings') + '</button></div></div></div></form>'
    else:
        out += '<div class="bw-actions bw-app-save"><button type="submit">' + t('Musikeinstellungen speichern', 'Save music settings') + '</button></div></form>'
    if not is_presto:
        out += '<div class="bw-group bw-music-dock"><details class="bw-dock"><summary>' + t('NFC-Optionen', 'NFC options') + '</summary>'
        out += '<form method="post" action="/multi/badgeware/application" id="bw-music-docks">' + hidden + '<input type="hidden" name="music_dock_settings" value="1">'
        out += '<div class="bw-inline-settings">' + row(t('Beim Einsetzen', 'On insertion'), select('dock_insert_action', cfg.get('dock_insert_action', 'transfer'), [('transfer', 'Wiedergabe übertragen', 'Transfer playback'), ('remember', 'Wiedergabegerät merken', 'Remember device'), ('none', 'Keine Aktion', 'No action')], t('Beim Einsetzen', 'On insertion')))
        out += row(t('Beim Entnehmen', 'On removal'), select('dock_remove_action', cfg.get('dock_remove_action', 'continue'), [('continue', 'Wiedergabe fortsetzen', 'Continue playback'), ('pause', 'Wiedergabe pausieren', 'Pause playback')], t('Beim Entnehmen', 'On removal')))
        out += '</div><p class="bw-status">' + t('NFC-Tags, Räume und Spotify-Wiedergabeziele zentral verwalten:', 'Manage NFC tags, rooms and Spotify playback targets centrally:') + ' <a href="/?page=system#nfc-tags">' + t('Master → System → NFC-Tags', 'Master → System → NFC tags') + '</a></p>'
        out += '<div class="bw-actions"><button type="submit">' + t('Dock-Verhalten speichern', 'Save dock behaviour') + '</button></div></form></details></div>'
    else:
        out += '<p class="hint">' + t('Presto nutzt keinen Dock- oder NFC-Workflow. Musikbeleuchtung bleibt masterweit unter Master → Musik konfigurierbar.', 'Presto does not use dock or NFC workflows. Music lighting remains configurable master-wide under Master → Music.') + '</p>'
    from curnt.edition import is_core
    if is_core():
        out += '<p class="hint"><a href="/?page=music">Room Ambient · Philips Hue</a></p>'
    return out + '</section>'

def print_body(path, key, csrf, language='de', message='', *, ha_states=()):
    from curnt.web_prusalink import access_section
    doc = badgeware.load(path)
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    is_presto = hardware_type(badgeware.entries(doc)[key]) == 'presto'
    return (compact_head('PRINT MONITOR', ('presto-print' if is_presto else 'tufty-print'), language)
            + ('<p role="status">' + esc(message[0] if isinstance(message, (tuple, list)) else message) + '</p>' if message else '')
            + access_section(doc, key, hidden, language, ha_states=ha_states) + '</section>')

CREDENTIAL_SCRIPT = r"""<script>
document.querySelectorAll('select[name="music_provider"]').forEach(select=>{
 const update=()=>{const form=select.closest('form');form.querySelector('[data-ha-music-source]').hidden=select.value!=='home_assistant';form.querySelector('[data-direct-music-source]').hidden=select.value!=='spotify_direct';};select.addEventListener('change',update);update();
});
document.querySelectorAll('#bw-music-all').forEach(form=>{
 const update=()=>form.querySelectorAll('[data-media-dep]').forEach(panel=>{
  const name=panel.getAttribute('data-media-dep');
  panel.style.display=form.querySelector('[name="media_'+name+'"]')?.checked?'':'none';
 });
 form.addEventListener('change',e=>{if(e.target.name?.startsWith('media_'))update();});
 update();
});
document.querySelectorAll('select[name="print_provider"]').forEach(select=>{
 const update=()=>{const form=select.closest('form');form.querySelector('[data-print-ha]').hidden=select.value!=='home_assistant';form.querySelector('[data-print-direct]').hidden=select.value!=='prusalink_direct';form.querySelector('[name=print_control]').disabled=select.value!=='prusalink_direct';};select.addEventListener('change',update);update();
});
document.querySelectorAll('[data-badgeware-reveal]').forEach(btn=>btn.addEventListener('click',async()=>{
 const card=btn.closest('[data-badgeware-id]'),details=card.querySelector('[data-badgeware-details]');
 const config=card.querySelector('[data-badgeware-config]'), error=card.querySelector('[data-badgeware-error]');
 const urlField=card.querySelector('[data-badgeware-master-url]'), copy=card.querySelector('[data-badgeware-copy]'), download=card.querySelector('[data-badgeware-download]');
 if(!details.hidden){details.hidden=true;urlField.oninput=null;config.value='';copy.disabled=true;download.disabled=true;error.textContent='';return;}
 details.hidden=false;btn.disabled=true;copy.disabled=true;download.disabled=true;
 if(!urlField.value)urlField.value=location.hostname?'https://'+location.hostname+':8443':'';
 try{
  const r=await fetch('/multi/badgeware/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:card.querySelector('[name=csrf_token]').value,badgeware_id:card.dataset.badgewareId})});
  const x=await r.json();if(!r.ok||!x.token||!x.tls_ca_der_b64)throw new Error(x.error||'Unavailable');
  const format=()=>{
    const master=urlField.value.trim().replace(/\/$/,'');
    if(!/^https:\/\/[a-zA-Z0-9.-]+:8443$/.test(master)){
      config.value='';copy.disabled=true;download.disabled=true;error.textContent=card.dataset.language==='en'?'Enter a complete master address without a path (https://IP:8443).':'Bitte eine vollständige Master-Adresse ohne Pfad eintragen (https://IP:8443).';return;
    }
    error.textContent='';
    config.value='SERVER_URL = '+JSON.stringify(master)+'\nTLS_CA_DER_B64 = '+JSON.stringify(x.tls_ca_der_b64)+'\nAPI_TOKEN = '+JSON.stringify(x.token)+'\nBRIGHTNESS = 0.5\nMUSIC_SERVICE = "Spotify"\nCASELIGHTS_ENABLED = False\nCASELIGHTS_BRIGHTNESS = 0.12\nNFC_ENABLED = '+(card.dataset.nfcReaderEnabled==='1'?'True':'False')+'\nNFC_I2C_BUS = None\n\ndef make_nfc_i2c():\n    from machine import I2C\n    return I2C() if NFC_I2C_BUS is None else I2C(NFC_I2C_BUS, freq=100000)\n';
    copy.disabled=false;download.disabled=false;
  };
  urlField.oninput=format;format();
 }catch(e){error.textContent=e.message;config.value='';copy.disabled=true;download.disabled=true;}finally{btn.disabled=false;}
}));
document.querySelectorAll('[data-badgeware-download]').forEach(btn=>btn.addEventListener('click',()=>{
 const card=btn.closest('[data-badgeware-id]');const config=card.querySelector('[data-badgeware-config]');
 if(!config.value)return;
 const blob=new Blob([config.value],{type:'text/x-python;charset=utf-8'}), url=URL.createObjectURL(blob);
 try{const a=document.createElement('a');a.href=url;a.download='curnt_shared_config.py';document.body.appendChild(a);a.click();a.remove();}
 finally{setTimeout(()=>URL.revokeObjectURL(url),1000);}
}));
document.querySelectorAll('[data-badgeware-copy]').forEach(btn=>btn.addEventListener('click',()=>{
 const card=btn.closest('[data-badgeware-id]');const config=card.querySelector('[data-badgeware-config]');
 config.focus();config.select();
 try{document.execCommand('copy')}catch(e){}
}));
</script>"""

def timer_body(*args, **kwargs):
    from curnt.web_tufty_timer import body
    return body(*args, **kwargs)

def room_body(*args, **kwargs):
    from curnt.web_room_control import body
    return body(*args, **kwargs)


def update_overview(path, language='de'):
    from curnt.services.badgeware_update import overview
    en=language=='en'
    def t(de,eng):return esc(eng if en else de)
    try:rows=overview(path)
    except (OSError,ValueError):return ''
    if not rows:return ''
    out='<section id="badgeware-update-overview"><h2>'+t('Geräteupdates','Device updates')+'</h2><div class="bw-update-list">'
    for r in rows:
        installed=esc(r['installed']) if r['installed'] else t('Version unbekannt','Version unknown')
        hint=t('CURNT UPDATE auf dem Tufty öffnen und B drücken.','Open CURNT UPDATE on Tufty and press B.') if r['hardware']=='tufty' else t('Presto ins Hauptmenü wechseln.','Return Presto to the main menu.')
        if r['state'] in ('failed','cancelled'):hint=t('Manuelle Bereitstellung unter Gerät erforderlich.','Prepare manually under Device.')
        out+='<div class="bw-update-row"><a href="'+esc(url(r['key']))+'">'+esc(r['name'])+'</a><b>'+installed+' → '+esc(r['target'])+'</b><small>'+hint+'</small></div>'
    return out+'</div></section>'


UPDATE_OVERVIEW_CSS = """<style>
#badgeware-update-slot:empty{display:none!important}
#badgeware-update-overview{margin:0!important;padding:8px 0!important;border:0!important;max-width:none!important}
#badgeware-update-overview h2{margin:0 0 7px!important;text-align:left!important;font-size:1.05rem!important}
.bw-update-list{width:100%;min-width:0}
.bw-update-row{display:grid;grid-template-columns:minmax(90px,1fr) minmax(0,1.35fr) minmax(0,2fr);align-items:baseline;gap:4px 12px;padding:5px 0;border-bottom:1px solid var(--line,#ccc);font-size:.85rem}
.bw-update-row:last-child{border-bottom:0}
.bw-update-row a{color:inherit;overflow-wrap:anywhere;font-weight:600}
.bw-update-row b{font-size:.85rem;overflow-wrap:anywhere}
.bw-update-row small{color:var(--muted,#666);font-size:.8rem;line-height:1.35}
@media(max-width:900px){.bw-update-row{grid-template-columns:minmax(0,1fr) minmax(0,1.6fr)}.bw-update-row small{grid-column:1/-1}}
</style>"""

def live_update_overview(path, language='de'):
    # Session-authenticated read-only fragment. No device discovery or update writes.
    lang='en' if language=='en' else 'de'
    return UPDATE_OVERVIEW_CSS+'<div id="badgeware-update-slot">'+update_overview(path,lang)+'</div>'+"""<script>(function(){const slot=document.getElementById('badgeware-update-slot');if(!slot)return;let busy=false;async function refresh(){if(busy||document.hidden||!slot.isConnected)return;busy=true;try{const r=await fetch('/api/device-updates?lang="""+lang+"""',{cache:'no-store',credentials:'same-origin'});if(r.ok){const data=await r.json();if(typeof data.html==='string'&&slot.innerHTML!==data.html)slot.innerHTML=data.html;}}catch(e){}finally{busy=false;}}setInterval(refresh,10000);document.addEventListener('visibilitychange',refresh);})();</script>"""
