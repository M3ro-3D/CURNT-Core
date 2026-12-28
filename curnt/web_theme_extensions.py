"""Authenticated Master UI for installing/removing optional theme data."""
from html import escape
from curnt.services import theme_extensions

def section(private,csrf,language):
    en=language=="en"
    def t(de,eng):return escape(eng if en else de)
    theme=theme_extensions.load(private)
    hidden='<input type="hidden" name="csrf_token" value="'+escape(csrf,quote=True)+'"><input type="hidden" name="return_page" value="system">'
    out='<section id="theme-extensions"><h2>'+t('Design-Erweiterungen','Theme extensions')+'</h2>'
    current=theme_extensions.velvet_led(private)
    out+='<form method="post" action="/system/velvet-led">'+hidden+'<label>'+t('VELVET · LED-Farbe','VELVET · LED color')+'<select name="velvet_led">'
    for key,label in (('violet',t('Weißviolett','White violet')),('red',t('Rot','Red')),('blue',t('Blau','Blue'))):
        out+='<option value="'+key+'"'+(' selected' if key==current else '')+'>'+label+'</option>'
    out+='</select></label><button type="submit">'+t('Speichern','Save')+'</button></form>'
    if theme:
        out+='<p>'+t('Installiert: ','Installed: ')+escape(theme["label"])+'</p>'
    out+='<form method="post" enctype="multipart/form-data" action="/system/theme-extension-upload">'+hidden+'<label>'+t('Design-Datei (.curnt)','Theme file (.curnt)')+'<input type="file" accept=".curnt" name="theme_file" required></label><button type="submit">'+t('Importieren','Import')+'</button></form>'
    if theme:
        out+='<form method="post" action="/system/theme-extension-remove">'+hidden+'<button type="submit" class="secondary">'+t('Erweiterung entfernen','Remove extension')+'</button></form>'
    return out+'</section>'
