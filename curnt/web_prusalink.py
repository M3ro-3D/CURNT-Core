"""Global PrusaLink credentials form, shared by Full and Core."""
from html import escape
from curnt.services.prusa_runtime import printers
from curnt.services import badgeware
from curnt.web_help import help_trigger


def esc(x): return escape(str(x), quote=True)


def system_section(path, csrf, language='de', *, ha_states=()):
    en = language == 'en'
    def t(de,eng): return esc(eng if en else de)
    hidden = '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'">'
    def form(pid,cfg):
        selected = cfg.get('auth','key' if pid else 'digest')
        return ('<form method="post" action="/system/prusalink">'+hidden+'<input type="hidden" name="print_settings" value="save"><input type="hidden" name="printer_id" value="'+esc(pid)+'">'
                '<div class="grid"><label>'+t('Name','Name')+'<input name="printer_name" maxlength="64" required value="'+esc(cfg.get('name',''))+'"></label>'
                '<label>PrusaLink URL<input name="printer_url" required placeholder="http://192.168.1.42" value="'+esc(cfg.get('url',''))+'"></label>'
                '<label>'+t('Zugangsmethode','Sign-in method')+'<select name="printer_auth" data-printer-auth-select><option value="key"'+(' selected' if selected=='key' else '')+'>API Key</option><option value="digest"'+(' selected' if selected=='digest' else '')+'>'+t('Benutzer &amp; Passwort','Username &amp; password')+'</option></select></label>'
                '<label data-printer-username'+(' hidden' if selected=='key' else '')+'>'+t('Benutzername','Username')+'<input name="printer_username" value="'+esc(cfg.get('username','maker'))+'"></label>'
                '<label>'+t('API-Schlüssel / Passwort','API key / password')+'<input type="password" name="printer_secret" autocomplete="new-password" '+('' if pid else 'required')+' placeholder="'+(t('Leer lassen zum Beibehalten','Leave empty to retain') if pid else t('PrusaLink-Passwort oder API-Schlüssel','PrusaLink password or API key'))+'"></label>'
                '<label>'+t('Kamera-URL (optional)','Camera URL (optional)')+'<input name="printer_camera" placeholder="rtsp://192.168.1.43/live" value="'+esc(cfg.get('camera',''))+'"></label></div><button>'+t('Speichern','Save')+'</button></form>')
    from curnt.web_device_inventory import card
    from curnt.web_silk_workspace import trigger,dialog,field_search
    from curnt.services.prusa_runtime import read_printer_sample
    from pathlib import Path
    doc=badgeware.load(Path(path)/'tufty_music.json')
    users=[item['name'] for item in badgeware.entries(doc).values() if item.get('print_enabled') and item.get('print_provider','prusalink_direct')=='prusalink_direct']
    if doc.get('print_enabled') and 'legacy' in badgeware.entries(doc):users.append(badgeware.entries(doc)['legacy']['name'])
    out='<section id="prusalink-system" class="silk-workspace"><div class="silk-workspace-header"><h2>'+t('3D-Drucker','3D printers')+'</h2><div class="silk-toolbar">'+field_search('printer-list',t('Drucker filtern','Filter printers'))+trigger('printer-add',t('Hinzufügen','Add'),'add',True)+'</div></div><div class="silk-card-grid" id="printer-list">'
    dialogs=[]
    for pid,cfg in printers(path).items():
        ident='printer-'+pid
        sample=read_printer_sample(Path(path),pid,cfg)
        state=t('Status unbekannt','Status unknown') if not sample else t('Letzter Abruf erfolgreich','Last request successful')
        if sample and sample[1].get('state','').lower() in ('offline','error','unavailable'):state=t('Verbindung prüfen','Check connection')
        out+=card('print',cfg['name'],'PrusaLink',[(t('Status','Status'),state),(t('Zugriff','Access'),', '.join(users) or t('Keine Fernbedienung','No remote')),(t('Kamera','Camera'),t('Konfiguriert','Configured') if cfg.get('camera') else '–')],trigger(ident,t('Bearbeiten','Edit'))+'<form method="post" action="/system/device-inventory">'+hidden+'<input type="hidden" name="return_page" value="printers"><input type="hidden" name="printer_id" value="'+esc(pid)+'"><button class="silk-action" name="operation" value="printer_check">'+t('Prüfen','Check')+'</button></form>')
        remove_form=('<form method="post" action="/system/prusalink" onsubmit="return confirm(\''+t('Drucker wirklich entfernen?','Remove this printer?')+'\')">'+hidden
                     +'<input type="hidden" name="print_settings" value="remove"><input type="hidden" name="printer_id" value="'+esc(pid)+'">'
                     +'<p class="hint">'+t('Der Drucker verschwindet aus allen Print-Monitoren mit direktem PrusaLink-Zugriff.','The printer disappears from all Print Monitors using direct PrusaLink.')+'</p><button class="silk-action silk-danger">'+t('Entfernen','Remove')+'</button></form>')
        dialogs.append(dialog(ident,cfg['name'],form(pid,cfg)+'<p class="hint">'+t('Gerät ersetzen: URL und Zugangsdaten ändern. Die Drucker-ID bleibt erhalten.','Replace device: change URL and credentials. Printer ID is preserved.')+'</p>'+remove_form,language))
    from curnt.services.tufty_print_ha import groups
    from curnt.web_badgeware import url
    for i,(pid,cfg) in enumerate(groups(ha_states).items()):
        ident='ha-printer-'+str(i)
        users_ha=[(key,item['name']) for key,item in badgeware.entries(doc).items() if item.get('print_provider')=='home_assistant' and item.get('print_ha_id')==pid and item.get('print_enabled')]
        out+=card('print',cfg['name'],'Home Assistant',[(t('Status','Status'),t('Entität erkannt','Entity discovered')),(t('Zugriff','Access'),', '.join(name for _,name in users_ha) or t('Nicht zugeordnet','Not assigned'))],trigger(ident,t('Details','Details')))
        detail='<p>'+t('Dieser Drucker wird in Home Assistant verwaltet. In CURNT lässt er sich pro Fernbedienung im Print Monitor auswählen.','This printer is managed by Home Assistant. Select it in each remote’s Print Monitor in CURNT.')+'</p><p><a href="/?page=multi">'+t('Fernbedienungen verwalten','Manage remotes')+'</a></p>'+''.join('<p><a href="'+esc(url(key,'applications_print'))+'">'+esc(name)+'</a></p>' for key,name in users_ha)
        dialogs.append(dialog(ident,cfg['name'],detail,language))
    out+='</div>'+('' if dialogs else '<p class="silk-empty">'+t('Noch kein direkter Drucker eingerichtet.','No direct printer configured.')+'</p>')
    out+=dialog('printer-add',t('Drucker hinzufügen','Add printer'),form('',{}),language)+''.join(dialogs)
    out+=help_trigger('prusalink-setup', 'Wo finde ich die PrusaLink-Zugangsdaten?' if not en else 'Where do I find my PrusaLink credentials?')
    from curnt.services.silk_discovery import PREFILL_JS
    return out+'</section><script>document.querySelectorAll("[data-printer-auth-select]").forEach(e=>{const sync=()=>e.form.querySelector("[data-printer-username]").hidden=e.value!=="digest";e.addEventListener("change",sync);sync();});</script>'+PREFILL_JS



def access_section(doc,key,hidden,language,*,ha_states=(),private_dir=None):
    from curnt.services.tufty_print_ha import groups
    en=language=='en'; t=lambda de,eng: esc(eng if en else de)
    item=doc if key=='legacy' else badgeware.entries(doc)[key]
    provider=item.get('print_provider','prusalink_direct')
    selected=item.get('print_ha_id',''); available=groups(ha_states)
    if selected and selected not in available and item.get('print_ha_config'):
        available[selected]=item['print_ha_config']
    if not selected and len(available)==1:selected=next(iter(available))
    options='<option value="">'+t('Drucker wählen','Select printer')+'</option>'+''.join('<option value="'+esc(k)+'"'+(' selected' if k==selected else '')+'>'+esc(v['name'])+'</option>' for k,v in available.items())
    # Direct PrusaLink exposes the centrally configured printer set, not a
    # per-Tufty printer selection. Show the actual available targets.
    direct_names = [str(v.get('name') or 'PrusaLink') for v in (printers(private_dir) if private_dir is not None else (doc.get('prusa_printers') or {})).values() if isinstance(v, dict)]
    # System config may be held outside the badgeware document.
    direct_markup = ('<span class="bw-printer-list">'+', '.join(esc(n) for n in direct_names)+'</span> ') if direct_names else '<p class="bw-status">'+t('Noch kein PrusaLink-Drucker eingerichtet.','No PrusaLink printer configured yet.')+'</p>'
    from curnt.web_badgeware import row, selection_item
    source='<select name="print_provider" aria-label="'+t('Druckeranbindung','Printer connection')+'"><option value="prusalink_direct"'+(' selected' if provider=='prusalink_direct' else '')+'>'+t('PrusaLink direkt','Direct PrusaLink')+'</option><option value="home_assistant"'+(' selected' if provider=='home_assistant' else '')+'>'+t('Drucker aus Home Assistant','Printer from Home Assistant')+'</option></select>'
    return ('<div class="bw-group"><form method="post" action="/multi/badgeware/application">'+hidden+'<input type="hidden" name="print_settings" value="access">'
            '<h4>'+t('Auf diesem Gerät','On this device')+'</h4><div class="silk-access-list">'+selection_item('print_enabled',t('Print Monitor aktivieren','Enable Print Monitor'),item.get('print_enabled'))+'</div>'
            +'<h4>'+t('Drucker & Zugriff','Printers & access')+'</h4>'+row(t('Druckeranbindung','Printer connection'),source)
            +'<div data-print-direct'+(' hidden' if provider!='prusalink_direct' else '')+'>'+row(t('Drucker','Printers'),'<div class="bw-printer-summary">'+direct_markup+'<a href="/?page=printers#prusalink-system">'+t('Drucker verwalten','Manage printers')+'</a></div>')+'<div class="silk-access-list">'+selection_item('print_control',t('Druckersteuerung erlauben (mit Bestätigung)','Allow printer control (with confirmation)'),item.get('print_control'))+'<p class="bw-status">'+t('Pausieren und Abbrechen benötigen eine Bestätigung.','Pause and cancel actions require confirmation.')+'</p></div></div>'
            '<div data-print-ha'+(' hidden' if provider!='home_assistant' else '')+'>'+row(t('Prusa-Drucker','Prusa printer'),'<select name="print_ha_id" aria-label="'+t('Prusa-Drucker','Prusa printer')+'">'+options+'</select>')+'<p class="bw-status">'+t('Nur Status und Modellvorschau','Status and model preview only')+'</p></div>'
            '<div class="bw-actions"><button>'+t('Speichern','Save')+'</button></div></form></div>')
