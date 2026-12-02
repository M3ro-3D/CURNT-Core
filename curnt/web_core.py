"""Core-only content for the common FLOW shell; no duplicate auth or Spotify API."""
from __future__ import annotations
import html


def master_backup_section(csrf, language='de', *, core=False):
    """One System-page backup form for either Master edition."""
    t=lambda de,en: html.escape(en if language=='en' else de)
    hidden='<input type="hidden" name="csrf_token" value="'+html.escape(csrf,quote=True)+'">'
    kind='core' if core else 'master'
    note=(t('Core kann ausschließlich Core-Backups wiederherstellen.', 'Core only restores Core backups.')
          if core else t('Eine Full-Sicherung enthält auch Display- und Moduldaten.', 'A Full backup also includes display and module data.'))
    body=('<section id="'+kind+'-backup"><h2>'+t('Backup & Wiederherstellung','Backup & restore')+'</h2>'
          '<p class="hint">'+t('Enthält Zugangsdaten und Geräte-Tokens. Nur privat aufbewahren. ',
                                'Contains credentials and device tokens. Keep private. ')+note+'</p>'
          '<a class="button" href="/diagnostics/backup">'+t('Backup herunterladen','Download backup')+'</a>'
          '<form method="post" action="/diagnostics/restore" id="'+kind+'-restore" style="margin-top:18px">'+hidden+
          '<label>'+t('Backup wiederherstellen','Restore backup')+
          '<input type="file" id="'+kind+'-backup-file" accept=".zip,application/zip" required></label>'
          '<input type="hidden" name="backup_data" id="'+kind+'-backup-data"><button>'+t('Backup hochladen und wiederherstellen',
          'Upload and restore backup')+'</button></form></section>')
    script=('''<script>(function(){const kind='''+repr(kind)+''';const f=document.getElementById(kind+'-restore');if(!f)return;
        f.addEventListener('submit',async e=>{e.preventDefault();const file=document.getElementById(kind+'-backup-file').files[0];if(!file)return;
        const data=new Uint8Array(await file.arrayBuffer());let b='';for(let i=0;i<data.length;i+=32768)b+=String.fromCharCode(...data.subarray(i,i+32768));
        document.getElementById(kind+'-backup-data').value=btoa(b);window.CURNTPageLoader?.show();f.submit();});})();</script>''')
    return body+script


def core_backup_section(csrf, language='de'):
    return master_backup_section(csrf, language, core=True)


def render_content(page, data, private, csrf, message):
    from curnt.web_loading import render_flash_message
    from curnt.web_badgeware import render, items
    from curnt.web_setup_cache import load_ha_runtime_status
    from curnt.services.spotify_runtime import read_snapshot
    from curnt.features import home_assistant_enabled
    en = data.get('local', {}).get('language') == 'en'
    def t(de, eng): return html.escape(eng if en else de)
    hidden = '<input type="hidden" name="csrf_token" value="'+html.escape(csrf,quote=True)+'">'
    body = render_flash_message(message)
    script = ''
    if page == 'multi':
        form, cards = render(private / 'tufty_music.json', csrf, 'en' if en else 'de')
        body += '<section><h2>CURNT-'+t('Verbund','network')+'</h2>'+form.replace('id="multi-badgeware" hidden', 'id="multi-badgeware"')+cards+'</section>'
    else:
        ha = load_ha_runtime_status()
        spotify = read_snapshot(private)
        hs = t('Nicht aktiviert','Disabled') if not home_assistant_enabled(data) else t('Verbunden','Connected') if ha.get('connected') else t('Nicht verbunden','Not connected')
        ss = t('Verbunden','Connected') if spotify.get('reason') == 'ok' else t('Nicht verbunden / wird geprüft','Not connected / checking')
        body += '<section><h2>CURNT Core Edition</h2><div class="system-list"><div class="system-row"><span>Home Assistant</span><b>'+hs+'</b></div><div class="system-row"><span>Spotify Web API</span><b>'+ss+'</b></div><div class="system-row"><span>Pimoroni Badgeware</span><b>'+str(len(items(private / 'tufty_music.json')))+' '+t('eingerichtet','registered')+'</b></div></div></section>'
        body += '<section><p class="hint">'+t('Datenquellen unter System konfigurieren. Badgeware-Geräte im CURNT-Verbund hinzufügen.', 'Configure data sources in System. Add Badgeware devices in the CURNT network.')+'</p></section>'
        from curnt.core_release_notes import render as render_release_notes
        from curnt.version import VERSION
        body += render_release_notes('en' if en else 'de', VERSION)
    return body, script
