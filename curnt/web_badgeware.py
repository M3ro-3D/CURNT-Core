"""Master-owned touch-device navigation and application setup (Tufty / Presto)."""
from curnt.web_loading import render_flash_message
import html
from urllib.parse import urlencode
from curnt.services import badgeware
from curnt.web_help import help_trigger
from curnt.web_surface_styles import SELECTION_CSS

PREFIX = 'badgeware-'

def esc(value): return html.escape(str(value), quote=True)

def url(key, page='device'):
    if page not in ('device', 'applications', 'applications_print', 'applications_room', 'applications_timer'):
        raise ValueError('Invalid Badgeware page')
    return '/?' + urlencode({'page': page, 'device': PREFIX + key})

def app_matrix_link(key, language='de'):
    label='Manage apps' if language=='en' else 'Apps verwalten'
    return '<a class="button secondary bw-app-access" href="/?page=multi#app-matrix-'+esc(key)+'">'+label+'</a>'

def with_app_matrix_link(body,key,language='de'):
    # Headings and help stay together; the action is aligned with them.
    link=app_matrix_link(key,language)
    for marker in ('<div class="bw-head">','<div class="rc-topline">'):
        start=body.find(marker)
        if start>=0:
            end=body.find('</div>',start+len(marker))
            if end>=0:return body[:end]+link+body[end:]
    return link+body


def items(path):
    try:
        return badgeware.entries(badgeware.load(path))
    except (OSError, ValueError):
        return {}

def hardware_type(item):
    return badgeware.hardware_type(item)

def hardware_name(item, language='de'):
    if item.get('web_remote') is True: return 'Web Remote'
    if hardware_type(item) == 'android': return 'Android'
    if hardware_type(item) == 'presto':
        return 'Pimoroni Presto'
    return 'Pimoroni Tufty'

def hardware_icon(item):
    if item.get('web_remote') is True:
        return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M12 17v4M8 21h8" stroke-linecap="round"/></svg>'
    if hardware_type(item) == 'android':
        return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M10 18.5h4" stroke-linecap="round"/></svg>'
    if hardware_type(item) == 'presto':
        return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="3" y="3" width="18" height="18" rx="2.6"/><rect x="6" y="6" width="12" height="12" rx="1"/></svg>'
    return '<svg class="badgeware-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" style="vertical-align:middle;margin-right:6px;fill:none;stroke:currentColor;stroke-width:1.8"><rect x="4" y="5" width="16" height="14" rx="2"/><rect x="7" y="8" width="10" height="6"/><path d="M8 16h1m3 0h1m3 0h1"/></svg>'

def tab_items(path, selected=''):
    rows = []
    for key, item in items(path).items():
        css = 'device-tab badgeware-tab badgeware-' + ('web' if item.get('web_remote') is True else hardware_type(item)) + (' active' if key == selected else '')
        title = hardware_name(item) + ' – ' + str(item.get('name', ''))
        current = 'page' if key == selected else 'false'
        rows.append('<a class="' + esc(css) + '" href="' + esc(url(key, 'applications')) + '" title="' + esc(title) + '" aria-current="' + current + '">' + hardware_icon(item) + esc(item.get('name', '')) + '</a>')
    return rows

def tabs(path, selected=''):
    return ''.join(tab_items(path, selected))

def app_matrix_panel(path,doc,hidden,language):
    from pathlib import Path
    from curnt.services.tufty_library import CATEGORIES
    en=language=='en'
    def t(de,eng):return esc(eng if en else de)
    matrix=badgeware.app_matrix(doc,Path(path))
    states=badgeware.entries(doc)
    labels={'music':'Music','room':'Room','timer':'Timer','print':'Print','av':'AV'}
    if not matrix:return ''
    out='<details id="app-matrix" class="silk-card" style="margin-top:16px"><summary>'+t('Anwendungen verwalten','Manage applications')+'</summary><form method="post" action="/multi/badgeware/apps">'+hidden+'<input type="hidden" name="revision" value="'+badgeware.matrix_revision(matrix)+'"><div style="overflow-x:auto"><table class="silk-app-matrix"><thead><tr><th>'+t('Gerät','Device')+'</th>'+''.join('<th>'+v+'</th>' for v in labels.values())+'</tr></thead><tbody>'
    for key,row in matrix.items():
        name=states[key]['name']
        out+='<tr id="app-matrix-'+esc(key)+'"><th scope="row"><a href="'+esc(url(key,'applications'))+'">'+esc(name)+'</a></th>'
        for app,(active,editable) in row.items():
            label=esc(name+' · '+labels[app])
            if editable:control='<input type="checkbox" name="app" value="'+esc(key+'|'+app)+'" aria-label="'+label+'"'+(' checked' if active else '')+'>'
            else:control='<span title="'+t('Bereits fest eingerichtet' if active else 'Zuerst einrichten oder nicht unterstützt','Already configured' if active else 'Set up first or not supported')+'">'+('✓' if active else '—')+'</span>'
            out+='<td>'+control+'</td>'
        out+='</tr>'
    out+='</tbody></table></div><p class="hint">'+t('Raumfreigaben, Konten und Druckersteuerung werden hier nicht erteilt. Nicht verfügbare Apps zuerst am Gerät einrichten.','Room permissions, accounts and printer control are not granted here. Set up unavailable apps on the device first.')+'</p><button>'+t('Anwendungen speichern','Save applications')+'</button></form></details>'
    prefs=doc.get('music_preferences') or {}
    cats=badgeware.media_categories({'music_preferences':prefs},'defaults')
    sorts=badgeware.media_sort({'music_preferences':prefs},'defaults')
    pod=badgeware.podcast_mode({'music_preferences':prefs},'defaults')
    category_labels={'playlists':('Playlists','Playlists'),'podcasts':('Podcasts','Podcasts'),'artists':('Künstler','Artists'),'albums':('Alben','Albums'),'tracks':('Lieblingssongs','Liked songs')}
    sort_labels={'spotify':('Bibliotheksreihenfolge','Library order'),'alphabetical':('Alphabetisch','Alphabetical'),'recent':('Zuletzt gehört','Recently played')}
    out+='<details id="music-defaults" class="silk-card" style="margin-top:12px"><summary>'+t('Standard-Musikbibliothek','Default music library')+'</summary><form method="post" action="/multi/badgeware/media-defaults">'+hidden+'<p class="hint">'+t('Gilt für Geräte ohne eigene Bibliothekseinstellungen. Konten, Musikquelle und Player-Layout bleiben gerätespezifisch.','Applies to devices without custom library settings. Accounts, music source and player layout stay device-specific.')+'</p><div style="overflow-x:auto"><table class="silk-app-matrix"><thead><tr><th>'+t('Bibliothek','Library')+'</th><th>'+t('Anzeigen','Show')+'</th><th>'+t('Sortierung','Sort')+'</th></tr></thead><tbody>'
    for cat in CATEGORIES:
        label=t(*category_labels[cat])
        out+='<tr><th scope="row">'+label+'</th><td>'+('✓' if cat=='playlists' else '<input type="checkbox" name="media_'+cat+'" value="1" aria-label="'+label+'"'+(' checked' if cat in cats else '')+'>')+'</td><td><select name="sort_'+cat+'" aria-label="'+t('Sortierung','Sort')+' · '+label+'">'+''.join('<option value="'+v+'"'+(' selected' if sorts[cat]==v else '')+'>'+t(*labels)+'</option>' for v,labels in sort_labels.items())+'</select></td></tr>'
    out+='</tbody></table></div><label>'+t('Podcast-Wiedergabe','Podcast playback')+' <select name="podcast_mode"><option value="episodes"'+(' selected' if pod=='episodes' else '')+'>'+t('Folge auswählen','Choose episode')+'</option><option value="latest"'+(' selected' if pod=='latest' else '')+'>'+t('Neueste Folge starten','Play latest episode')+'</option></select></label><div><button>'+t('Standards speichern','Save defaults')+'</button></div></form></details>'
    out+='<script>(()=>{const open=()=>{const el=document.getElementById(location.hash.slice(1));if(el&&["app-matrix","music-defaults"].includes(el.id)){el.open=true;el.scrollIntoView({block:"nearest"});}else if(el&&el.id.startsWith("app-matrix-")){const panel=document.getElementById("app-matrix");if(panel){panel.open=true;el.scrollIntoView({block:"center",inline:"nearest"});}}};open();window.addEventListener("hashchange",open);window.addEventListener("pageshow",()=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(open))));})();</script><style>.silk-app-matrix{width:100%;border-collapse:collapse;font-size:.88rem;margin:10px 0}.silk-app-matrix th,.silk-app-matrix td{padding:9px 8px;border-bottom:1px solid var(--line,#ccc);text-align:center;white-space:nowrap}.silk-app-matrix tr:target{background:#e8e8df;outline:2px solid #66665f;outline-offset:-2px}.bw-app-access{margin-left:auto;white-space:nowrap}.silk-app-matrix th:first-child{text-align:left;white-space:normal}.silk-app-matrix select{min-width:120px}.silk-app-matrix input[type=checkbox]{width:auto;margin:0}.silk-card>summary{cursor:pointer;font-weight:600}.silk-card form{margin:10px 0 0}</style>'
    return out

def render(path, csrf, language='de'):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="return_page" value="multi">'
    form = ('<div id="multi-badgeware" hidden><h4>'+t('Fernbedienung hinzufügen','Add remote')+'</h4>'
        '<form method="post" action="/multi/badgeware/add">'+hidden+'<div class="compact-form-row silk-new-remote">'
        '<label>'+t('Gerätetyp','Device type')+'<select name="badgeware_hardware" required><option value="tufty">Tufty</option><option value="presto">Presto</option><option value="android">'+t('Smartphone / Android','Phone / Android')+'</option><option value="web">Web Remote</option></select></label>'
        '<label>'+t('Name','Name')+'<input name="badgeware_name" maxlength="64" required placeholder="'+t('z. B. Küche','e.g. Kitchen')+'"></label><button type="submit">'+t('Gerät hinzufügen','Add device')+'</button></div></form></div>')
    from curnt.services.tufty_download import enabled_apps,APP_LABELS
    doc=badgeware.load(path)
    from curnt.web_silk_workspace import icon,trigger,dialog,field_search
    rows=[]; dialogs=[]
    for key,item in items(path).items():
        apps=[APP_LABELS[a] for a in enabled_apps(doc,key) if a!='curnt_hub']
        tags=''.join('<span class="silk-tag">'+esc(a.title())+'</span>' for a in apps) or '<span class="silk-tag">'+t('Keine Anwendung','No application')+'</span>'
        ident='remove-device-'+key
        from curnt.services import device_registry as registry
        rid=badgeware.resolved_fixed_room(doc,key)
        room=(doc.get('room_control_rooms') or {}).get(rid,{}).get('name')
        state=t('Profil eingerichtet','Profile configured')
        fields='<dl class="silk-card-data"><dt>'+t('Standardraum','Default room')+'</dt><dd>'+esc(room or t('Nicht festgelegt','Not set'))+'</dd><dt>'+t('Status','Status')+'</dt><dd>'+state+'</dd></dl>'
        rows.append('<article class="silk-card" data-badgeware-id="'+esc(key)+'" data-silk-card="'+esc(item['name']+' '+hardware_name(item)+' '+(room or ''))+'"><div class="silk-card-head">'+hardware_icon(item)+'<div><div class="silk-card-title">'+esc(item['name'])+'</div><div class="silk-card-meta">'+esc(hardware_name(item))+'</div></div></div>'+fields+'<div class="silk-app-tags">'+tags+'</div><div class="silk-card-actions"><a class="silk-link-button" href="'+esc(url(key,'device'))+'">'+icon('edit')+t('Gerät','Device')+'</a><a class="silk-link-button" href="'+esc(url(key,'applications'))+'">'+t('Apps','Apps')+'</a>'+trigger(ident,t('Verwalten','Manage'),'device')+'</div></article>')
        content='<form method="post" action="/multi/badgeware/remove" onsubmit="return confirm(&#39;'+t('Dieses Gerät wirklich entfernen?','Remove this device?')+'&#39;)">'+hidden+'<input type="hidden" name="badgeware_id" value="'+esc(key)+'"><p class="hint">'+t('Geräteprofil und Zugriffsberechtigung entfernen.','Remove this device profile and access permission.')+'</p><p>'+t('Anwendungen: ','Applications: ')+esc(', '.join(apps) or '–')+'</p><button class="silk-action silk-danger">'+t('Gerät entfernen','Remove device')+'</button></form>'
        if not item.get('web_remote'):
            content+='<hr><form method="post" action="/system/device-inventory" onsubmit="return confirm(&#39;'+t('Alten Gerätezugang widerrufen?','Revoke old device access?')+'&#39;)">'+hidden+'<input type="hidden" name="badgeware_id" value="'+esc(key)+'"><input type="hidden" name="revision" value="'+registry.revision([key,item['token']])+'"><p>'+t('Beim Ersetzen bleiben Raum, Apps und Freigaben erhalten. Das alte Gerät verliert den Zugang; das neue muss erneut gekoppelt werden.','Replacement retains room, apps and permissions. The old device loses access; pair the new one again.')+'</p><button name="operation" value="remote_replace">'+t('Gerät ersetzen','Replace device')+'</button></form>'
        dialogs.append(dialog(ident,item['name'],content,language))
    cards='<section id="badgeware-devices" class="silk-workspace"><div class="silk-workspace-header"><h2>'+t('Fernbedienungen','Remotes')+'</h2><div class="silk-toolbar">'+field_search('silk-device-list',t('Geräte filtern','Filter devices'))+trigger('silk-new-remote',t('Hinzufügen','Add'),'add',True)+'</div></div><div id="silk-device-list" class="silk-card-grid">'+''.join(rows)+'</div>'+('' if rows else '<p class="silk-empty">'+t('Noch keine Fernbedienung eingerichtet.','No remotes set up.')+'</p>')+''.join(dialogs)+app_matrix_panel(path,doc,hidden,language)+'</section>'
    form=dialog('silk-new-remote',t('Fernbedienung hinzufügen','Add remote'),form.replace('id="multi-badgeware" hidden','id="multi-badgeware"').replace('<h4>'+t('Fernbedienung hinzufügen','Add remote')+'</h4>',''),language)
    return form, cards

# Compact settings rows shared by the touch-device pages; FLOW shell untouched.
COMPACT_CSS = r"""<style>
.bw-settings{font-size:14px;line-height:1.4}.bw-settings h3{margin:0!important;font-size:1.08rem}.bw-settings h4{margin:0 0 6px!important;font-size:.94rem}.bw-settings .bw-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}.bw-settings .bw-head .context-help-row{margin:0!important}.bw-settings form{margin:0!important;padding:0!important}.bw-settings .bw-group{border-top:1px solid var(--line,#ccc);padding:12px 0;margin:0!important}.bw-settings .bw-row{display:grid;grid-template-columns:minmax(130px,210px) minmax(0,340px) auto;align-items:center;gap:8px 14px;padding:5px 0;max-width:740px}.bw-settings .bw-row>label,.bw-settings .bw-row>span,.bw-settings label.bw-check{margin:0!important;line-height:1.35;font-size:14px}.bw-settings .bw-row select,.bw-settings .bw-row input:not([type=checkbox]),.bw-settings textarea{font:inherit;width:100%;max-width:340px;min-width:0;min-height:32px;margin:0!important;padding:5px 8px!important}.bw-settings .bw-row input[type=range]{padding:0!important;min-height:24px;accent-color:#111}.bw-settings .bw-slider{display:flex;align-items:center;gap:10px}.bw-settings .bw-slider output{min-width:44px;text-align:right;font-variant-numeric:tabular-nums}.bw-settings button:not(.context-help-link){min-height:32px;width:auto!important;margin:0!important;padding:6px 11px!important;font-size:13px!important;white-space:normal}.bw-settings .bw-check{display:flex;align-items:center;gap:7px}.bw-settings .bw-check input[type=checkbox]{margin:0!important;width:auto;flex:none}.bw-settings .bw-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:8px 0 0}.bw-settings .bw-status{font-size:13px;color:var(--muted,#666);margin:4px 0}.bw-settings .bw-code{max-width:570px;margin-top:8px;padding:8px 0}.bw-settings .bw-code textarea{max-width:100%;font-family:monospace;min-height:105px;display:block}.bw-settings .bw-nfc-assignments{padding:9px 0;margin-top:8px}.bw-settings .bw-nfc-assignments>summary{margin-bottom:5px}.bw-settings details.bw-code,.bw-settings details.bw-dock{border:0!important;padding:7px 0!important;margin:4px 0!important;background:none!important}.bw-settings details summary{cursor:pointer;font-weight:600}.bw-settings .bw-media-head{font-size:12px;color:var(--muted,#666);border-bottom:1px solid var(--line,#ccc)}.bw-settings .badgeware-media-row{padding:0;margin:0!important}.bw-settings .badgeware-media-row:not(:has(input[type=checkbox]:checked)) .badgeware-media-options{display:none}.bw-settings .bw-row.bw-media-sub{padding-left:30px;border-left:2px solid var(--line,#ccc);margin:4px 0 6px 14px;max-width:726px}.bw-settings .bw-row.bw-media-sub select{max-width:294px}.bw-settings .bw-status:empty{display:none}.bw-settings [data-badgeware-details]{padding-top:6px}.bw-settings .bw-row>button{justify-self:start}.bw-settings .bw-code label{margin:0!important}.bw-settings .bw-head h3{min-width:0}.bw-settings .bw-head{justify-content:flex-start!important}.bw-settings .bw-head h3{white-space:nowrap!important;width:max-content!important;max-width:none!important;flex:0 0 auto!important}.bw-settings .bw-head .context-help-row{flex:0 0 auto!important}.bw-settings .bw-group [hidden]{display:none!important}.bw-settings form:not(:has(input[name=caselights_enabled]:checked)) .bw-led-level{opacity:.45;pointer-events:none}.bw-settings .bw-app-notice{background:#E2E2DB;padding:9px 12px;font-size:13px}.bw-settings .bw-version-status{margin:8px 0 12px}.bw-settings .bw-device-downloads button:disabled{opacity:.5;cursor:not-allowed}.bw-settings form:not(:has(input[name=display_auto_brightness]:checked)) .bw-auto-brightness{display:none}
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
COMPACT_CSS += '<style>'+SELECTION_CSS+'''
.bw-settings .bw-connection-details{background:var(--option);padding:10px 12px;margin:6px 0 12px}.bw-settings .bw-connection-details>summary{font-weight:600;cursor:pointer}.bw-settings .bw-connection-details .bw-group{border:0}.silk-new-remote{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}
.bw-settings .bw-music-top.bw-music-single{grid-template-columns:minmax(0,1fr)}
.bw-settings .bw-music-top.bw-music-single .bw-row{max-width:740px;grid-template-columns:minmax(110px,210px) minmax(0,340px)}
.bw-settings .bw-source-status{margin:4px 0 0;font-size:12px;line-height:1.45;font-weight:400}
.bw-settings .bw-group>h4,.bw-settings .bw-source-head>h4{font-size:14px!important;font-weight:600!important;line-height:1.4;margin:0 0 6px!important;text-align:left!important}
.bw-settings .silk-source-ok{color:#32643c}.bw-settings .silk-source-warn{color:#825b16}
.bw-settings .bw-music-top.bw-music-single>.bw-group{padding-right:0!important}
@media(max-width:600px){.bw-settings .bw-music-top.bw-music-single .bw-row{grid-template-columns:minmax(90px,1fr) minmax(0,1.6fr)}}
@media(max-width:340px){.bw-settings .bw-music-top.bw-music-single .bw-row{grid-template-columns:1fr}}
'''+'</style>'

def compact_head(title, topic, language):
    return COMPACT_CSS + '<section class="page-section page-active page-first bw-settings"><div class="bw-head"><h3>' + esc(title) + '</h3>' + help_trigger(topic, 'Help' if language == 'en' else 'Hilfe') + '</div>'

def row(label, control, suffix=''):
    return '<div class="bw-row"><span>' + label + '</span>' + control + suffix + '</div>'

def check(name, label, selected):
    return '<label class="bw-check"><input type="checkbox" name="' + name + '" value="1"' + (' checked' if selected else '') + '>' + label + '</label>'


def selection_item(name, label, selected, value='1', *, disabled=False, extra_class=''):
    """One compact, labelled selection row. Native form semantics retained."""
    return ('<label class="silk-selection-item '+esc(extra_class)+'"><span>'+label+'</span>'
            '<input type="checkbox" name="'+esc(name)+'" value="'+esc(value)+'"'+(' checked' if selected else '')+(' disabled' if disabled else '')+'></label>')


def room_access_list(registry, selected, mapping, choices, doc, provider, t):
    """The default room is implicitly available; explicit additional access is independent."""
    from curnt.services.room_targets import explicit
    out = '<div class="silk-access-list" data-room-access-list><div class="silk-access-heading"><span>'+t('Raum','Room')+'</span><span>'+t('Zusätzliche Freigabe','Additional access')+'</span></div>'
    details=[]
    for rid,room in registry.items():
        name=esc(room['name'])
        label='<span class="silk-room-name">'+name+'</span><span class="silk-default-room" data-default-room'+('' if rid==selected else ' hidden')+'>'+t('Standardraum','Default room')+'</span>'
        out+= '<div class="silk-access-entry" data-room-id="'+esc(rid)+'">'+selection_item('presto_room_access',label,rid in mapping,rid)+'</div>'
        if rid in choices:
            saved=explicit(doc,rid); value=choices[rid]['music_target']
            if provider in saved:
                info=t('Zentrales Musikziel','Central music target')+': '+(esc(value) if value else t('Nicht eingerichtet / deaktiviert','Not configured / disabled'))
            elif value:
                info=t('Bisheriges individuelles Musikziel','Previous individual music target')+': '+esc(value)
            else:
                info=t('Kein Musikziel eingerichtet','No music target configured')
            details.append('<div class="silk-target-row"><span>'+name+'</span><span>'+info+' · <a href="/?page=rooms#room-'+esc(rid)+'/music">'+t('Raum bearbeiten','Edit room')+'</a></span></div>')
    out+='</div>'
    if details:
        out+='<details class="silk-target-details"><summary>'+t('Musikziel-Zuordnungen','Playback target assignments')+'</summary>'+''.join(details)+'</details>'
    return out

ROOM_ACCESS_SCRIPT = r"""<script>(function(){document.querySelectorAll('form:has([data-room-access-list])').forEach(function(form){const select=form.querySelector('[name=fixed_room]');if(!select)return;function sync(){form.querySelectorAll('[data-room-access-list] [data-room-id]').forEach(function(row){row.querySelector('[data-default-room]').hidden=row.dataset.roomId!==select.value;});}select.addEventListener('change',sync);sync();});})();</script>"""

def device_body(path, key, csrf, language='de', message=''):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    doc = badgeware.load(path)
    item = badgeware.entries(doc)[key]
    is_android = hardware_type(item) == 'android'
    is_presto = hardware_type(item) in ('presto','android')
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    is_web = item.get('web_remote') is True
    out = compact_head('Web Remote' if is_web else t('Android-Gerät','Android device') if is_android else t('Gerät', 'Device'), ('web-device' if is_web else 'android-device' if is_android else 'presto-device' if is_presto else 'tufty-device'), language)
    if message:
        out += render_flash_message(message)
    from curnt.services import badgeware_update as update_state
    already_used=bool(item.get('web_username')) if is_web else bool(update_state.status(path,key).get('installed')) if not is_android else False
    out += '<details class="bw-connection-details"'+('' if already_used else ' open')+'><summary>'+t('Gerät verbinden / Zugang','Connect device / access')+'</summary><div class="bw-group badgeware-master-connection" data-badgeware-id="' + esc(key) + '" data-language="' + ('en' if en else 'de') + '" data-nfc-reader-enabled="' + ('0' if is_presto else ('1' if item.get('nfc_reader_enabled') is True else '0')) + '">' + hidden + '<h4>' + t('CURNT-Verbindung', 'CURNT connection') + '</h4>'
    from curnt.services.tufty_download import enabled_apps, APP_LABELS
    selected_apps = enabled_apps(doc, key)
    if not selected_apps:
        out += '<p class="bw-app-notice" role="status">' + t('Aktiviere zuerst mindestens eine App in der zentralen App-Auswahl.', 'Enable at least one app in the central app matrix first.') + ' <a href="' + esc('/?page=multi#app-matrix-'+key) + '">' + t('Zur App-Konfiguration', 'Configure apps') + '</a></p>'
    if is_web:
        from curnt.web_remote_auth import active_count
        out += '<p class="bw-status">'+t('Apps und Räume freigeben, dann Benutzername und Passwort festlegen. HTTP nur im vertrauenswürdigen Heimnetz.','Enable apps and rooms, then set the username and password. Use HTTP only on your trusted home network.')+'</p><p><a href="/remote" target="_blank" rel="noopener noreferrer">'+t('Web Remote öffnen','Open Web Remote')+'</a></p>'
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="web_credentials" value="1">'+row(t('Benutzername','Username'),'<input name="web_username" autocomplete="off" required maxlength="64" value="'+esc(item.get('web_username',''))+'">')+row(t('Neues Passwort','New password'),'<input name="web_password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>')+'<p class="bw-status">'+t('Das Speichern meldet alle bisherigen Browser ab.','Saving signs out all existing browsers.')+'</p><button type="submit">'+t('Zugang speichern','Save credentials')+'</button></form>'
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="web_revoke" value="1"><p class="bw-status">'+t('Aktive Sitzungen: ','Active sessions: ')+str(active_count(item))+'</p><button class="secondary" type="submit">'+t('Alle Browser abmelden','Sign out all browsers')+'</button></form>'
        out += '<details><summary>HTTPS (optional)</summary><p class="bw-status">'+t('Mit lokal vertrauenswürdiger CURNT-CA:','With locally trusted CURNT CA:')+' <a href="https://curnt-master.local:8443/remote">HTTPS Web Remote</a></p><button type="button" class="secondary" data-web-ca>'+t('CURNT-CA herunterladen','Download CURNT CA')+'</button></details><p class="bw-status" data-badgeware-error role="status"></p></div>'
    elif is_android:
        out += '<p class="bw-status">'+t('CURNT-App öffnen → Einstellungen → QR-Code scannen.','Open CURNT → Settings → Scan pairing QR.')+'</p>'
    else:
        out += '<div class="bw-device-downloads"><div class="bw-actions"><button type="button" class="secondary" data-badgeware-reveal>' + t('Konfigurationsdatei erstellen', 'Create configuration file') + '</button><span class="bw-status">' + (t('Für alle Tufty-Apps', 'For all Tufty apps') if not is_presto else t('Presto-Konfiguration', 'Presto configuration')) + '</span></div>'
        out += '<div class="bw-actions bw-package"><form method="post" action="/multi/badgeware/app-package">' + hidden
        out += '<button type="submit"' + ('' if selected_apps else ' disabled') + '>' + (t('Presto herunterladen (.zip)', 'Download Presto (.zip)') if is_presto else t('Aktivierte Apps herunterladen (.zip)', 'Download enabled apps (.zip)')) + '</button></form>'
        out += '<span class="bw-status">' + (', '.join(APP_LABELS[app] for app in selected_apps if app != 'curnt_hub') if selected_apps else t('Noch keine App aktiviert', 'No app enabled')) + '</span></div></div>'
    if not is_web:
        out += ('<div data-badgeware-details>' if is_android else '<div data-badgeware-details hidden>') + row(t('Master-Adresse', 'Master address'), '<input aria-label="' + t('Master-Adresse', 'Master address') + '" type="url" data-badgeware-master-url placeholder="https://192.168.x.x:8443" autocomplete="off">')
        if not is_android: out += '<div class="bw-actions"><button type="button" data-badgeware-download disabled>' + t('curnt_shared_config.py herunterladen', 'Download curnt_shared_config.py') + '</button><span class="bw-status">' + t('Ziel: /curnt_shared_config.py', 'Target: /curnt_shared_config.py') + '</span></div>'
        if is_android and not is_web:
            out += '<div class="bw-actions"><button type="button" class="secondary" data-android-qr>' + t('Android-Kopplungscode anzeigen', 'Show Android pairing QR') + '</button></div><div data-android-qr-box hidden><p>' + t('Nur privat anzeigen: Der QR-Code enthält den Gerätezugang. Nach dem Scan schließen.', 'Display privately: this QR contains device credentials. Close after scanning.') + '</p><img data-android-qr-image alt="CURNT QR" style="max-width:100%;width:600px;image-rendering:pixelated;background:white"><button type="button" data-android-qr-close>' + t('Schließen','Close') + '</button></div>'
        if is_android: out += '<div class="bw-actions"><button type="button" class="secondary" data-android-config>'+t('Konfigurationsdatei herunterladen','Download configuration file')+'</button></div>'
        out += ('<details class="bw-code" hidden>' if is_android else '<details class="bw-code">')+'<summary>' + t('Dateiinhalt anzeigen / kopieren', 'Show / copy file contents') + '</summary><label for="badgeware-credentials-' + esc(key) + '">curnt_shared_config.py</label><textarea readonly id="badgeware-credentials-' + esc(key) + '" rows="5" spellcheck="false" data-badgeware-config></textarea><div class="bw-actions"><button type="button" class="secondary" data-badgeware-copy disabled>' + t('Kopieren', 'Copy') + '</button></div></details><p class="bw-status" data-badgeware-error role="status"></p></div></div>'
    out+='</details>'
    # Compact read-only device version status; OTA endpoints and policy unchanged.
    if not is_android:
        from curnt.services import badgeware_update as updates
        from curnt.version import VERSION
        u = updates.status(path,key)
        installed = u.get('installed') or '—'
        target = VERSION if is_presto or selected_apps else '—'
        override = (updates.packages if is_presto else updates.tufty_packages).package_path(path).is_file()
        selected_source = None
        if override and target != '—':
            try:
                selected_release = updates.available(path,key)
                target = selected_release['version']
                selected_source = selected_release['source']
            except (ValueError,OSError): target = '—'
        phase = u.get('state','idle')
        phase_labels = {'queued':('Wartet auf Gerät','Waiting for device'), 'downloading':('Download / Neustart ausstehend','Download / reboot pending'), 'failed':('Fehlgeschlagen','Failed'), 'cancelled':('Abgebrochen','Cancelled')}
        version_line = t('Installiert: ','Installed: ')+esc(installed)+' · '+t('Verfügbar: ','Available: ')+esc(target)
        if phase in phase_labels: version_line += ' · '+t(*phase_labels[phase])
        if override:
            if is_presto and selected_source=='bundled':
                version_line += ' · '+t('Mitgelieferte Version aktiv · altes/inkompatibles ZIP bleibt gespeichert','Bundled release active · old/incompatible ZIP retained')
            else: version_line += ' · '+t('Manuelles Paket hinterlegt','Manual package configured')
        out += '<p class="bw-status bw-version-status">'+version_line+'</p>'
    if is_presto:
        from curnt.services.room_control import rooms
        from curnt.services.room_targets import explicit
        registry = rooms(doc)
        selected = badgeware.resolved_fixed_room(doc,key)
        old_target = item.get('presto_music_target','')
        unresolved = not selected and bool(badgeware.fixed_room(doc,key) or old_target)
        options = '<option value=""'+(' selected' if not selected and not unresolved else '')+'>'+t('Kein Standardraum','No default room')+'</option>'
        if unresolved:
            options += '<option selected value="'+esc(badgeware.KEEP_UNRESOLVED_ROOM)+'">'+t('Bisherige Zuordnung beibehalten','Keep previous assignment')+' · '+esc(badgeware.fixed_room(doc,key) or old_target)+'</option>'
        options += ''.join('<option value="'+esc(rid)+'"'+(' selected' if rid==selected else '')+'>'+esc(room['name'])+'</option>' for rid,room in registry.items())
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="silk_room_access" value="1"><div class="bw-group"><h4>'+t('Räume für dieses Gerät','Rooms for this device')+'</h4>'+row(t('Standardraum','Default room'),'<select name="fixed_room" aria-label="'+t('Standardraum','Default room')+'">'+options+'</select>')
        mapping=item.get('presto_room_targets',{})
        if not isinstance(mapping,dict):mapping={}
        provider=item.get('provider','home_assistant')
        choices=badgeware.presto_room_choices(doc,key)
        if unresolved:
            out += '<p class="hint">'+t('Die alte Zuordnung ist keinem vorhandenen Raum eindeutig zugeordnet. Sie bleibt bis zu einer ausdrücklichen Änderung erhalten.','The previous assignment does not identify an existing room unambiguously. It is retained until explicitly changed.')+'</p>'
        if not registry:
            out += '<p class="hint">'+t('Noch keine Räume eingerichtet.','No rooms configured yet.')+' <a href="/?page=rooms#silk-add-room">'+t('Ersten Raum anlegen','Create first room')+'</a></p>'
        else:
            out += '<p class="bw-status silk-access-note">'+t('Der Standardraum ist immer verfügbar. Haken gelten auch nach einem Wechsel des Standardraums.','The default room is always available. Ticked rooms stay available if the default room changes.')+'</p>'
            out += room_access_list(registry,selected,mapping,choices,doc,provider,t)
        out += '<div class="silk-section-actions"><a href="'+esc(url(key,'applications_room'))+'">'+t('Bedienumfang anpassen','Customize room controls')+'</a> · <a href="/?page=rooms">'+t('Räume verwalten','Manage rooms')+'</a><button type="submit">'+t('Raumfreigaben speichern','Save room access')+'</button></div></div></form>'+ROOM_ACCESS_SCRIPT
    if is_android:
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="personalization_settings" value="1"><div class="bw-group"><h4>'+t('Personalisierung','Personalization')+'</h4>'+row(t('Persönlicher Anzeigename (optional)','Personal display name (optional)'),'<input name="display_name" maxlength="64" value="'+esc(item.get('display_name',''))+'" placeholder="'+t('Leer = neutral','Empty = neutral')+'">')+'<div class="silk-section-actions"><button type="submit">'+t('Speichern','Save')+'</button></div></div></form>'
    out+='<p class="bw-status"><a href="'+esc(url(key,'applications'))+'#spotify-account">'+t('Spotify-Konto und Musikauswahl bearbeiten','Edit Spotify account and music selection')+'</a></p>'
    if is_web: return out + '</section>'
    if is_android:
        out += '<form method="post" action="/multi/badgeware/device">'+hidden+'<input type="hidden" name="header_weather_settings" value="1"><div class="bw-group">'+row(t('Wetterinformationen anzeigen','Show weather information'),check('header_weather_enabled','',item.get('header_weather_enabled') is True))+'<p class="hint">'+t('Wetterquelle zentral einrichten:','Configure the weather source centrally:')+' <a href="/?page=system#header-weather">'+t('Mein Zuhause → System → Wetter','My home → System → Weather')+'</a>'+'</p><button>'+t('Speichern','Save')+'</button></div></form>'
        return out + '</section>'
    brightness = badgeware.display_brightness(doc, key)
    ambient = badgeware.display_ambient_settings(doc, key)
    led_enabled = item.get('caselights_enabled', doc.get('caselights_enabled', False) if key == 'legacy' else False)
    led_brightness = item.get('caselights_brightness', doc.get('caselights_brightness', 12) if key == 'legacy' else 12)
    def slider(name, value, minimum, label):
        return '<div class="bw-slider"><input aria-label="' + label + '" type="range" name="' + name + '" min="' + str(minimum) + '" max="100" value="' + esc(value) + '" oninput="this.nextElementSibling.textContent=this.value+&quot;%&quot;"><output>' + esc(value) + '%</output></div>'
    out += '<form method="post" action="/multi/badgeware/device">' + hidden + '<input type="hidden" name="device_visual_settings" value="1">'
    out += '<div class="bw-group"><h4>' + t('Display und Beleuchtung', 'Display and illumination') + '</h4>'
    if not is_presto:
        from curnt.services.theme_extensions import load as load_theme
        extension=load_theme(path.parent)
        from curnt.services.theme_extensions import tufty_choices
        theme=badgeware.tufty_theme(doc,key,extension)
        opts=''.join('<option value="'+esc(value)+'"'+(' selected' if theme==value else '')+'>'+label+'</option>' for value,label in [('standard',t('Standard','Standard'))]+[(v['id'],esc(v['label'])) for v in tufty_choices(extension)])
        out += row(t('Design','Theme'),'<select name="tufty_theme">'+opts+'</select>')
    if is_presto:
        from curnt.services.theme_extensions import load as load_theme
        extension=load_theme(path.parent)
        from curnt.services.theme_extensions import presto_choices
        theme=badgeware.presto_theme(doc,key,extension)
        opts=''.join('<option value="'+esc(value)+'"'+(' selected' if theme==value else '')+'>'+label+'</option>' for value,label in [('standard',t('Standard','Standard'))]+[(x['id'],esc(x['label'])) for x in presto_choices(extension)])
        out += row(t('Design','Theme'),'<select name="presto_theme">'+opts+'</select>')
        idle=badgeware.presto_idle_seconds(doc,key)
        opts=''.join('<option value="'+str(n)+'"'+(' selected' if n==idle else '')+'>'+label+'</option>' for n,label in [(0,t('Nie','Never'))]+[(n,str(n//60)+' min') for n in (60,120,180,300,600,900,1800)])
        out += row(t('Display aus nach','Display off after'),'<select name="presto_idle_seconds">'+opts+'</select>')
    out += row(t('Manuelle Displayhelligkeit (%)', 'Manual display brightness (%)'), slider('display_brightness', brightness, 5, t('Manuelle Displayhelligkeit', 'Manual display brightness')))
    if not is_presto:
        out += '<div class="bw-row"><span>' + t('Automatische Displayhelligkeit', 'Automatic display brightness') + '</span>' + check('display_auto_brightness', t('Lichtsensor verwenden', 'Use light sensor'), ambient['display_auto_brightness']) + '</div>'
        out += '<div class="bw-auto-brightness"><div class="bw-inline-settings">'
        out += row(t('Minimum bei Dunkelheit (%)', 'Minimum in darkness (%)'), slider('display_brightness_min', ambient['display_brightness_min'], 5, t('Minimale Helligkeit', 'Minimum brightness')))
        out += row(t('Maximum bei Helligkeit (%)', 'Maximum in bright light (%)'), slider('display_brightness_max', ambient['display_brightness_max'], 5, t('Maximale Helligkeit', 'Maximum brightness')))
        out += '</div></div>'
    out += '<div class="bw-row"><span>' + t('Rückseitige Beleuchtung', 'Rear illumination') + '</span>' + check('caselights_enabled', t('Aktiviert', 'Enabled'), led_enabled) + '</div><div class="bw-led-level"' + ('' if led_enabled else ' inert') + '>' + row(t('LED-Helligkeit (%)', 'LED brightness (%)'), slider('caselights_brightness', led_brightness, 0, t('LED-Helligkeit', 'LED brightness'))) + '</div>'
    out += '</div>'
    if not is_presto:
        sleep_minutes = badgeware.deep_sleep_minutes(doc, key)
        out += '<div class="bw-group"><h4>' + t('Energieverwaltung', 'Power management') + '</h4><input type="hidden" name="deep_sleep_settings" value="duration">'
        out += row(t('Tiefschlaf nach (Minuten; 0 = nie)', 'Deep sleep after (minutes; 0 = never)'), '<input type="number" name="deep_sleep_minutes" min="0" max="1440" step="1" required value="' + str(sleep_minutes) + '">')
        out += '</div>'
    if not is_presto:
        out += '<div class="bw-group"><h4>' + t('NFC und Zubehör', 'NFC and accessories') + '</h4>'
        out += '<div class="bw-row"><span>' + t('NFC-Leser (PN532)', 'NFC reader (PN532)') + '</span>' + check('nfc_reader_enabled', t('Aktiviert (I²C)', 'Enabled (I2C)'), item.get('nfc_reader_enabled') is True) + '</div>'
        out += '<p class="bw-status">'+t('Nach Änderung Konfigurationsdatei neu erstellen und kopieren.','After changing, regenerate and copy the configuration file.')+'</p>'
        from curnt.services.nfc_tags import last_seen
        seen = last_seen(path, key)
        out += '<div class="bw-nfc-last"><h5>' + t('Letzter NFC-Scan', 'Last NFC scan') + '</h5><p class="bw-status">' + t('Tag am Tufty scannen; der Master zeigt hier die zuletzt gemeldete UID.', 'Scan a tag on the Tufty; the master displays the last reported UID.') + '</p><div class="bw-actions"><code data-nfc-scan-uid>' + esc(seen.get('uid') or '—') + '</code><span data-nfc-scan-name>' + esc(seen.get('name') or '') + '</span><button type="button" class="secondary" data-nfc-refresh data-device="' + esc(key) + '">' + t('Aktualisieren', 'Refresh') + '</button></div><p class="bw-status">' + t('Tag-Namen und neue Tags verwaltest du zentral unter Mein Zuhause → Räume.', 'Manage tag names and new tags centrally under My home → Rooms.') + '</p></div>'
        out += '''<script>(function(){const b=document.querySelector('[data-nfc-refresh]');if(!b)return;async function refresh(){try{const r=await fetch('/api/tufty/nfc/last?device='+encodeURIComponent(b.dataset.device),{cache:'no-store'});if(!r.ok)return;const data=await r.json();document.querySelector('[data-nfc-scan-uid]').textContent=data.uid||'—';document.querySelector('[data-nfc-scan-name]').textContent=data.name&&data.name!==data.uid?data.name:'';}catch(e){}}b.addEventListener('click',refresh);})();</script>'''
    out += '<div class="bw-actions"><button type="submit">' + t('Speichern', 'Save') + '</button></div></form><script>document.querySelectorAll(".bw-settings input[name=caselights_enabled]").forEach(function(c){c.addEventListener("change",function(){const el=c.form.querySelector(".bw-led-level");if(el)el.inert=!c.checked;});});</script></section>'
    return out

def application_body(path, key, csrf, language='de', message='', *, ha_states=()):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    doc = badgeware.load(path)
    item = badgeware.entries(doc)[key]
    cfg = {**doc, **item}
    is_android = hardware_type(item) == 'android'
    is_presto = hardware_type(item) in ('presto','android')
    active = item.get('application', 'curnt_music') == 'curnt_music'
    from curnt.services import spotify_profiles as profiles
    profile=item.get('spotify_profile','default')
    available=[v for v in profiles.SLOTS if profiles.configured(v,path.parent)]
    if not active and 'spotify_profile' not in item and len(available)==1:profile=available[0]
    connected=profiles.configured(profile,path.parent)
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    def select(name, current, choices, label):
        return '<select name="' + name + '" aria-label="' + label + '">' + ''.join('<option value="' + v + '"' + (' selected' if v == current else '') + '>' + t(de, en) + '</option>' for v, de, en in choices) + '</select>'
    out = compact_head('MUSIC REMOTE', ('web-music' if item.get('web_remote') is True else 'android-music' if is_android else 'presto-music' if is_presto else 'tufty-music'), language)
    if message:
        out += render_flash_message(message)
    out += '<form method="post" action="/multi/badgeware/application" id="bw-music-all">' + hidden + '<input type="hidden" name="music_all_settings" value="1">'
    provider = item.get('provider', 'home_assistant')
    from curnt.services import music_assistant as ma
    ma_configured=ma.enabled(path.parent)
    from curnt.services import alexa
    alexa_options=[('alexa','Amazon Alexa (experimentell)','Amazon Alexa (experimental)')] if (is_android or is_presto) and (alexa.enabled(path.parent) or provider=='alexa') else []
    combined=is_android and provider=='spotify_direct' and ma_configured and item.get('combined_music',True)
    entity = str(cfg.get('entity_id') or '')
    out += '<div class="bw-music-top'+(' bw-music-single' if is_android else '')+'"><div class="bw-group bw-music-source"><div class="bw-source-head"><h4>' + t('Musikdienste', 'Music services') + '</h4>'
    out += '</div>'
    out += row(t('Musikquelle', 'Music source'), select('music_provider', ('all' if combined else provider), ([('all','Alle (Spotify + Music Assistant)','All (Spotify + Music Assistant)')] if is_android and ma_configured else []) + [('spotify_direct', 'Spotify', 'Spotify'), ('home_assistant', 'Spotify über Home Assistant', 'Spotify via Home Assistant'), ('radio_browser','Nur Internetradio','Internet radio only'), ('music_assistant','Music Assistant (experimentell)','Music Assistant (experimental)')]+alexa_options, t('Datenquelle', 'Source')))
    account_options=''.join('<option value="'+v+'"'+(' selected' if profile==v else '')+'>'+esc(profiles.display_label(v,path.parent,language))+(' · '+t('nicht verbunden','not connected') if not profiles.configured(v,path.parent) else '')+'</option>' for v in profiles.SLOTS if v==profile or profiles.configured(v,path.parent))
    account_control=('<span>'+esc(profiles.display_label(profile,path.parent,language))+'</span><input type="hidden" name="spotify_profile" value="'+esc(profile)+'">') if available==[profile] else '<select name="spotify_profile">'+account_options+'</select>'
    out += '<div id="spotify-account" data-direct-music-source'+(' hidden' if provider!='spotify_direct' else '')+'>'+row(t('Spotify-Konto','Spotify account'),account_control)+'<p class="bw-source-status"><a href="/?page=integrations#spotify-system">'+t('Spotify-Konten verwalten / hinzufügen','Manage / add Spotify accounts')+'</a></p></div>'
    ha_options=[]
    for state in ha_states or ():
        eid=state.get('entity_id','');attrs=state.get('attributes') or {}
        if isinstance(eid,str) and eid.startswith('media_player.') and (eid==entity or attrs.get('source_list') or 'spotify' in eid.casefold()):
            name=str(attrs.get('friendly_name') or eid);ha_options.append((eid,name,name))
    if entity and not any(o[0]==entity for o in ha_options):ha_options.append((entity,entity+' · bisherige Zuordnung',entity+' · previous assignment'))
    out += '<div data-ha-music-source'+(' hidden' if provider!='home_assistant' else '')+'>'+row(t('Spotify-Konto in Home Assistant','Spotify account in Home Assistant'),select('music_entity',entity,[('', 'Entität auswählen','Select entity')]+ha_options,t('Spotify-Konto in Home Assistant','Spotify account in Home Assistant')))+'</div>'
    out += '<div data-ma-music-source class="bw-source-status"'+('' if provider=='music_assistant' or combined else ' hidden')+'><span class="'+('silk-source-ok' if ma_configured else 'silk-source-warn')+'">'+t('Music Assistant eingerichtet' if ma_configured else 'Music Assistant nicht eingerichtet','Music Assistant configured' if ma_configured else 'Music Assistant not configured')+'</span> · <a href="/?page=integrations#music-assistant">'+t('Music Assistant einrichten','Set up Music Assistant')+'</a></div></div>'
    if not active:
        return out + '</div><div class="bw-actions"><button type="submit">' + t('Anwendung einrichten', 'Set up application') + '</button></div></form></section>'
    if not is_android: out += '<div class="bw-group bw-music-layout"><h4>' + t('Darstellung', 'Display layout') + '</h4>' + row(t('Player-Layout', 'Player layout'), select('display_mode', badgeware.display_mode(doc, key), [('cover', 'Mit Albumcover', 'With album cover'), ('text', 'Ohne Albumcover – große Schrift', 'Without album cover – large text'), ('full_cover', 'Vollbild-Cover mit schwebenden Infos', 'Fullscreen cover with floating information')] + ([('contour_large','Großes Cover mit Verlauf (Presto)','Large cover with gradient (Presto)')] if is_presto else []), t('Player-Layout', 'Player layout'))) + ' </div></div>'
    if is_android: out += '</div>'
    if provider in ('spotify_direct', 'home_assistant','music_assistant'):
        enabled = badgeware.media_categories(doc, key)
        sorts = badgeware.media_sort(doc, key)
        sort_options = [('spotify', 'Spotify-Reihenfolge', 'Spotify order'), ('alphabetical', 'Alphabetisch (A–Z)', 'Alphabetical (A–Z)'), ('recent', 'Zuletzt gehört (CURNT)', 'Recently played (CURNT)')]
        def sorting(category, label):
            opts = sort_options if provider == 'spotify_direct' or (provider=='home_assistant' and category == 'tracks') else sort_options[:2]
            if provider=='music_assistant':opts=[('spotify','Bibliotheksreihenfolge','Library order'),opts[1]]
            current = sorts[category] if any(o[0] == sorts[category] for o in opts) else 'spotify'
            return select('sort_' + category, current, opts, t('Sortierung', 'Sort order') + ' · ' + label)
        out += '<div class="bw-group bw-media-group"><h4>' + t('Medienauswahl', 'Media selection') + '</h4>'
        custom=badgeware.media_custom(doc,key)
        out += row(t('Bibliothekseinstellungen','Library settings'),select('media_scope','custom' if custom else 'inherit',[('inherit','Gemeinsamer Standard','Shared defaults'),('custom','Für dieses Gerät','For this device')],t('Bibliothekseinstellungen','Library settings')),'<a href="/?page=multi#music-defaults">'+t('Standards bearbeiten','Edit defaults')+'</a>')
        out += '<style>#bw-music-all:has(select[name=media_scope] option[value=inherit]:checked) .bw-media-table{display:none}</style>'

        out += '<div class="bw-media-table"><div class="bw-media-table-head"><span>'+t('Bibliothek','Library')+'</span><span>'+t('Anzeigen','Show')+'</span><span>'+t('Sortierung','Sort order')+'</span></div>'
        for category,de,eng in [('playlists','Playlists','Playlists'),('podcasts','Podcasts (experimentell)','Podcasts (experimental)'),('artists','Gefolgte Künstler','Followed artists'),('albums','Gespeicherte Alben','Saved albums'),('tracks','Lieblingssongs','Liked songs')]:
            if provider=='music_assistant' and category=='podcasts':continue
            label=t(de,eng)
            check='<span aria-label="'+t('Immer verfügbar','Always available')+'">✓</span>' if category=='playlists' else '<input type="checkbox" name="media_'+category+'" value="1" aria-label="'+label+'"'+(' checked' if category in enabled else '')+'>'
            dep='' if category=='playlists' else ' data-media-dep="'+category+'"'+('' if category in enabled else ' style="display:none"')
            out += '<div class="bw-media-table-row"><span>'+label+'</span><span>'+check+'</span><div'+dep+'>'+sorting(category,label)+'</div></div>'
            if category=='podcasts' and provider=='spotify_direct':
                out += '<div class="bw-media-playback"'+dep+'><label>'+t('Podcast-Wiedergabe','Podcast playback')+'</label>'+select('podcast_mode', badgeware.podcast_mode(doc,key), [('episodes','Folge auswählen','Choose episode'),('latest','Neueste Folge starten','Play latest episode')],t('Podcast-Wiedergabe','Podcast playback'))+'</div>'
        out += '</div><div class="bw-actions bw-app-save"><button type="submit">'+t('Musikeinstellungen speichern','Save music settings')+'</button></div></div></form>'
    else:
        out += '<div class="bw-actions bw-app-save"><button type="submit">' + t('Musikeinstellungen speichern', 'Save music settings') + '</button></div></form>'
    if not is_presto:
        if provider=='music_assistant':out += '<p class="hint">'+t('NFC merkt nur das Wiedergabeziel; automatische Übertragung und Pausieren beim Entfernen sind in dieser Ausbaustufe nicht verfügbar.','NFC remembers the output only; automatic transfer and pause on removal are not available in this stage.')+'</p>'
        out += '<div class="bw-group bw-music-dock"><details class="bw-dock"><summary>' + t('NFC-Optionen', 'NFC options') + '</summary>'
        out += '<form method="post" action="/multi/badgeware/application" id="bw-music-docks">' + hidden + '<input type="hidden" name="music_dock_settings" value="1">'
        out += '<div class="bw-inline-settings">' + row(t('Beim Einsetzen', 'On insertion'), select('dock_insert_action', cfg.get('dock_insert_action', 'transfer'), [('transfer', 'Wiedergabe übertragen', 'Transfer playback'), ('remember', 'Wiedergabegerät merken', 'Remember device'), ('none', 'Keine Aktion', 'No action')], t('Beim Einsetzen', 'On insertion')))
        out += row(t('Beim Entnehmen', 'On removal'), select('dock_remove_action', cfg.get('dock_remove_action', 'continue'), [('continue', 'Wiedergabe fortsetzen', 'Continue playback'), ('pause', 'Wiedergabe pausieren', 'Pause playback')], t('Beim Entnehmen', 'On removal')))
        out += '</div><p class="bw-status">' + t('NFC-Tags, Räume und Spotify-Wiedergabeziele zentral verwalten:', 'Manage NFC tags, rooms and Spotify playback targets centrally:') + ' <a href="/?page=rooms#nfc-tags">' + t('Mein Zuhause → Räume → NFC-Tags', 'My home → Rooms → NFC tags') + '</a></p>'
        out += '<div class="bw-actions"><button type="submit">' + t('Dock-Verhalten speichern', 'Save dock behaviour') + '</button></div></form></details></div>'
    from curnt.edition import is_core
    if is_core():
        out += '<div class="silk-section-actions bw-related-settings"><a href="/?page=rooms#hue-room-ambient">Room Ambient · Philips Hue</a></div>'
    return out + '</section>'

def print_body(path, key, csrf, language='de', message='', *, ha_states=()):
    from curnt.web_prusalink import access_section
    doc = badgeware.load(path)
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    item = badgeware.entries(doc)[key]
    hardware = 'web' if item.get('web_remote') is True else hardware_type(item)
    return (compact_head('PRINT MONITOR', hardware+'-print', language)
            + (render_flash_message(message) if message else '')
            + access_section(doc, key, hidden, language, ha_states=ha_states, private_dir=path.parent) + '</section>')

CREDENTIAL_SCRIPT = r"""<script>
document.querySelectorAll('select[name="music_provider"]').forEach(select=>{
 const update=()=>{const form=select.closest('form');form.querySelector('[data-ha-music-source]').hidden=select.value!=='home_assistant';form.querySelector('[data-direct-music-source]').hidden=!['spotify_direct','all'].includes(select.value);const ma=form.querySelector('[data-ma-music-source]');if(ma)ma.hidden=!['music_assistant','all'].includes(select.value);};select.addEventListener('change',update);update();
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
 const qr=card.querySelector('[data-android-qr]'), box=card.querySelector('[data-android-qr-box]'), img=card.querySelector('[data-android-qr-image]');
 const clearQR=()=>{if(box){box.hidden=true;img.removeAttribute('src');}};
 clearQR();if(qr)qr.disabled=true;
 if(!details.hidden){details.hidden=true;urlField.oninput=null;config.value='';copy.disabled=true;download.disabled=true;error.textContent='';return;}
 details.hidden=false;btn.disabled=true;copy.disabled=true;download.disabled=true;
 if(!urlField.value)urlField.value=location.hostname?'https://'+location.hostname+':8443':'';
 try{
  const r=await fetch('/multi/badgeware/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:card.querySelector('[name=csrf_token]').value,badgeware_id:card.dataset.badgewareId})});
  const x=await r.json();if(!r.ok||!x.token||!x.tls_ca_der_b64)throw new Error(x.error||'Unavailable');
  const format=()=>{
    clearQR();if(qr)qr.disabled=true;
    const master=urlField.value.trim().replace(/\/$/,'');
    if(!/^https:\/\/[a-zA-Z0-9.-]+:8443$/.test(master)){
      config.value='';copy.disabled=true;download.disabled=true;error.textContent=card.dataset.language==='en'?'Enter a complete master address without a path (https://IP:8443).':'Bitte eine vollständige Master-Adresse ohne Pfad eintragen (https://IP:8443).';return;
    }
    error.textContent='';
    config.value='SERVER_URL = '+JSON.stringify(master)+'\nTLS_CA_DER_B64 = '+JSON.stringify(x.tls_ca_der_b64)+'\nAPI_TOKEN = '+JSON.stringify(x.token)+'\nBRIGHTNESS = 0.5\nMUSIC_SERVICE = "Spotify"\nCASELIGHTS_ENABLED = False\nCASELIGHTS_BRIGHTNESS = 0.12\nNFC_ENABLED = '+(card.dataset.nfcReaderEnabled==='1'?'True':'False')+'\nNFC_I2C_BUS = None\n\ndef make_nfc_i2c():\n    from machine import I2C\n    return I2C() if NFC_I2C_BUS is None else I2C(NFC_I2C_BUS, freq=100000)\n';
    copy.disabled=false;download.disabled=false;if(qr)qr.disabled=false;
  };
  urlField.oninput=format;format();
 }catch(e){error.textContent=e.message;config.value='';copy.disabled=true;download.disabled=true;}finally{btn.disabled=false;}
}));
document.querySelectorAll('[data-android-config]').forEach(btn=>btn.addEventListener('click',async()=>{
 const card=btn.closest('[data-badgeware-id]'),field=card.querySelector('[data-badgeware-master-url]'),error=card.querySelector('[data-badgeware-error]');const master=(card.querySelector('[data-web-ca]')?'https://curnt-master.local:8443':field.value.trim().replace(/\/$/,''));
 if(!/^https:\/\/[a-zA-Z0-9.-]+:8443$/.test(master)){error.textContent='Invalid master address';return;}
 btn.disabled=true;try{const r=await fetch('/multi/badgeware/token',{method:'POST',cache:'no-store',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:card.querySelector('[name=csrf_token]').value,badgeware_id:card.dataset.badgewareId})});const x=await r.json();if(!r.ok||!x.token||!x.tls_ca_der_b64)throw new Error('Unavailable');const cfg='SERVER_URL = '+JSON.stringify(master)+'\nTLS_CA_DER_B64 = '+JSON.stringify(x.tls_ca_der_b64)+'\nAPI_TOKEN = '+JSON.stringify(x.token)+'\n';const url=URL.createObjectURL(new Blob([cfg],{type:'text/plain'}));const a=document.createElement('a');a.href=url;a.download='curnt_shared_config.py';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);error.textContent='';}catch(e){error.textContent=e.message;}finally{btn.disabled=false;}
}));
document.querySelectorAll('[data-web-ca]').forEach(btn=>btn.addEventListener('click',async()=>{
 const card=btn.closest('[data-badgeware-id]'),error=card.querySelector('[data-badgeware-error]');btn.disabled=true;
 try{const r=await fetch('/multi/badgeware/token',{method:'POST',cache:'no-store',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:card.querySelector('[name=csrf_token]').value,badgeware_id:card.dataset.badgewareId})});const x=await r.json();if(!r.ok||!x.tls_ca_der_b64)throw new Error('CA unavailable');const bytes=Uint8Array.from(atob(x.tls_ca_der_b64),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:'application/x-x509-ca-cert'}));const a=document.createElement('a');a.href=url;a.download='CURNT-local-CA.crt';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);error.textContent='';}catch(e){error.textContent=e.message;}finally{btn.disabled=false;}
}));
document.querySelectorAll('[data-android-qr]').forEach(btn=>{
 const card=btn.closest('[data-badgeware-id]'),box=card.querySelector('[data-android-qr-box]'),img=card.querySelector('[data-android-qr-image]'),field=card.querySelector('[data-badgeware-master-url]');
 if(!field.value)field.value=location.hostname?'https://'+location.hostname+':8443':'';
 let generation=0;const clear=()=>{generation++;box.hidden=true;img.removeAttribute('src');};
 card.querySelector('[data-android-qr-close]').addEventListener('click',clear);field.addEventListener('input',clear);card.querySelector('[data-badgeware-reveal]')?.addEventListener('click',clear);
 btn.addEventListener('click',async()=>{clear();const g=generation;btn.disabled=true;try{
  const r=await fetch('/multi/badgeware/token',{method:'POST',cache:'no-store',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:card.querySelector('[name=csrf_token]').value,badgeware_id:card.dataset.badgewareId,android_qr:'1',master_url:field.value.trim().replace(/\/$/,'')})});
  const data=await r.json();if(!r.ok||typeof data.qr_png!=='string')throw new Error(data.error||'QR unavailable');if(g!==generation)return;img.src='data:image/png;base64,'+data.qr_png;box.hidden=false;
  setTimeout(()=>{if(g===generation)clear();},120000);
 }catch(e){if(g===generation)card.querySelector('[data-badgeware-error]').textContent=e.message;}finally{btn.disabled=!!card.querySelector('[data-badgeware-reveal]')&&!card.querySelector('[data-badgeware-config]').value;}});
});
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
