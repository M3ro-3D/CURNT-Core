"""Global PrusaLink credentials form, shared by Full and Core."""
from html import escape
from curnt.services.prusa_runtime import printers
from curnt.services import badgeware
from curnt.web_help import help_trigger


def esc(x): return escape(str(x), quote=True)


def system_section(path, csrf, language='de'):
    en = language == 'en'
    def t(de,eng): return esc(eng if en else de)
    hidden = '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'">'
    def form(pid,cfg):
        selected = cfg.get('auth','key' if pid else 'digest')
        return ('<form method="post" action="/system/prusalink">'+hidden+'<input type="hidden" name="print_settings" value="save"><input type="hidden" name="printer_id" value="'+esc(pid)+'">'
                '<div class="grid"><label>'+t('Name','Name')+'<input name="printer_name" maxlength="64" required value="'+esc(cfg.get('name',''))+'"></label>'
                '<label>PrusaLink URL<input name="printer_url" required placeholder="http://192.168.1.42" value="'+esc(cfg.get('url',''))+'"></label>'
                '<label>'+t('Authentifizierung','Authentication')+'<select name="printer_auth"><option value="key"'+(' selected' if selected=='key' else '')+'>API Key</option><option value="digest"'+(' selected' if selected=='digest' else '')+'>Digest</option></select></label>'
                '<label>'+t('Benutzername (Digest)','Username (Digest)')+'<input name="printer_username" value="'+esc(cfg.get('username','maker'))+'"></label>'
                '<label>'+t('API-Key / Passwort','API key / password')+'<input type="password" name="printer_secret" autocomplete="new-password" '+('' if pid else 'required')+' placeholder="'+(t('Leer lassen zum Beibehalten','Leave empty to retain') if pid else t('PrusaLink-Passwort oder API-Schlüssel','PrusaLink password or API key'))+'"></label>'
                '<label>'+t('Kamera-URL (optional)','Camera URL (optional)')+'<input name="printer_camera" placeholder="rtsp://192.168.1.43/live" value="'+esc(cfg.get('camera',''))+'"></label></div><button>'+t('Speichern','Save')+'</button></form>')
    out=('<section id="prusalink-system"><h3>PrusaLink</h3>'
         +help_trigger('prusalink-setup', 'Wo finde ich die PrusaLink-Zugangsdaten?' if not en else 'Where do I find my PrusaLink credentials?')
         )
    for pid,cfg in printers(path).items():
        remove_form=('<form class="prusalink-remove" method="post" action="/system/prusalink">'+hidden
                     +'<input type="hidden" name="print_settings" value="remove">'
                     +'<input type="hidden" name="printer_id" value="'+esc(pid)+'">'
                     +'<button type="submit" onclick="return confirm(\'Remove printer configuration?\')">'
                     +t('Entfernen','Remove')+'</button></form>')
        out+=('<div class="prusalink-printer"><details><summary>'+esc(cfg['name'])+'</summary>'
              +form(pid,cfg)+'</details>'+remove_form+'</div>')
    return out+'<details><summary>'+t('Drucker hinzufügen','Add printer')+'</summary>'+form('',{})+'</details></section>'


def access_section(doc,key,hidden,language,*,ha_states=()):
    from curnt.services.tufty_print_ha import groups
    en=language=='en'; t=lambda de,eng: esc(eng if en else de)
    item=doc if key=='legacy' else badgeware.entries(doc)[key]
    provider=item.get('print_provider','prusalink_direct')
    selected=item.get('print_ha_id',''); available=groups(ha_states)
    if selected and selected not in available and item.get('print_ha_config'):
        available[selected]=item['print_ha_config']
    options='<option value="">'+t('Drucker wählen','Select printer')+'</option>'+''.join('<option value="'+esc(k)+'"'+(' selected' if k==selected else '')+'>'+esc(v['name'])+'</option>' for k,v in available.items())
    # Direct PrusaLink exposes the centrally configured printer set, not a
    # per-Tufty printer selection. Show the actual available targets.
    direct_names = [str(v.get('name') or 'PrusaLink') for v in (doc.get('prusa_printers') or {}).values() if isinstance(v, dict)]
    # System config may be held outside the badgeware document.
    direct_markup = ('<span class="bw-printer-list">'+', '.join(esc(n) for n in direct_names)+'</span> · ') if direct_names else '<p class="bw-status">'+t('Noch kein PrusaLink-Drucker eingerichtet.','No PrusaLink printer configured yet.')+'</p>'
    from curnt.web_badgeware import row, check
    source='<select name="print_provider" aria-label="'+t('Datenquelle','Source')+'"><option value="prusalink_direct"'+(' selected' if provider=='prusalink_direct' else '')+'>'+t('PrusaLink direkt (ohne HA)','PrusaLink direct (no HA)')+'</option><option value="home_assistant"'+(' selected' if provider=='home_assistant' else '')+'>'+t('PrusaLink über Home Assistant','PrusaLink via Home Assistant')+'</option></select>'
    return ('<div class="bw-group"><form method="post" action="/multi/badgeware/application">'+hidden+'<input type="hidden" name="print_settings" value="access">'
            '<div class="bw-actions">'+check('print_enabled',t('Print Monitor aktivieren','Enable Print Monitor'),item.get('print_enabled'))+'</div>'
            +row(t('Datenquelle','Source'),source)
            +'<div data-print-direct'+(' hidden' if provider!='prusalink_direct' else '')+'>'+row(t('Drucker','Printers'),direct_markup+'<a href="/?page=integrations#prusalink-system">'+t('Drucker verwalten','Manage printers')+'</a>')+'<div class="bw-actions">'+check('print_control',t('Druckersteuerung erlauben (mit Bestätigung)','Allow printer control (with confirmation)'),item.get('print_control'))+'<p class="bw-status">'+t('Pausieren und Abbrechen benötigen eine Bestätigung.','Pause and cancel actions require confirmation.')+'</p></div></div>'
            '<div data-print-ha'+(' hidden' if provider!='home_assistant' else '')+'>'+row(t('Prusa-Drucker','Prusa printer'),'<select name="print_ha_id" aria-label="'+t('Prusa-Drucker','Prusa printer')+'">'+options+'</select>')+'<p class="bw-status">'+t('Nur Status und Modellvorschau','Status and model preview only')+'</p></div>'
            '<div class="bw-actions"><button>'+t('Speichern','Save')+'</button></div></form></div>')
