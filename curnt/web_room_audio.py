"""Room-scoped chime editor; speaker discovery remains under Integrations."""
from html import escape
from curnt.services import badgeware

def room_chime_form(path,doc,rid,csrf,language='de',*,outputs=(),targets=None):
    e=lambda v:escape(str(v),quote=True)
    t=lambda de,en:en if language=='en' else de
    selected=(badgeware.presto_timer_targets(doc) if targets is None else targets).get(rid,'')
    opts='<option value="">'+t('Kein Gongziel','No chime output')+'</option>'
    if selected and selected not in {i['location'] for i in outputs}:
        opts+='<option selected value="'+e(selected)+'">'+t('Bisheriges Ziel (nicht gefunden)','Previous target (not found)')+'</option>'
    for i in outputs:
        opts+='<option value="'+e(i['location'])+'"'+(' selected' if i['location']==selected else '')+'>'+e(i['name'])+'</option>'
    return ('<details class="silk-room-extra silk-room-chime"><summary>'+t('Timer-Gong','Timer chime')+'</summary><form method="post" action="/system/presto-timer-rooms"><input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="return_page" value="rooms"><input type="hidden" name="room_chime_id" value="'+e(rid)+'"><label>'+t('Gongziel für Presto / Android','Chime output for Presto / Android')+'<select name="gong_'+e(rid)+'">'+opts+'</select></label><p class="hint">'+t('NFC-Gongziele bleiben unabhängig.','NFC chime targets remain independent.')+' <a href="/?page=speakers">'+t('Lautsprecher verwalten','Manage speakers')+'</a></p><button>'+t('Gongziel speichern','Save chime output')+'</button></form></details>')
