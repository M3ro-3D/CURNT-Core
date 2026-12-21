"""One room speaker selector and one central identity editor (admin only)."""
from html import escape
from pathlib import Path
from curnt.services import unified_audio as ua,badgeware

def labels(groups,rows):
    from collections import Counter
    counts=Counter(g['name'].casefold() for g in groups.values())
    result={sid:g['name']+(' · '+', '.join(ua.LABELS[k] for k in g['routes']) if counts[g['name'].casefold()]>1 else '') for sid,g in groups.items()}
    duplicates=Counter(result.values())
    return {sid:label+(' · '+sid[-6:] if duplicates[label]>1 else '') for sid,label in result.items()}

def options(groups,rows,selected='',skip='',allowed=None):
    labels_by_id=labels(groups,rows)
    return ''.join('<option value="'+escape(sid,quote=True)+'"'+(' selected' if sid==selected else '')+'>'+escape(labels_by_id[sid])+'</option>' for sid,g in groups.items() if sid!=skip and (allowed is None or sid in allowed))

def room_form(doc,rid,csrf,groups,rows,language='de',legacy_form='',legacy_chime='',integrated=False):
    en=language=='en';t=lambda de,en_:en_ if en else de;e=lambda v:escape(str(v),quote=True)
    current=(doc.get('room_speaker_ids') or {}).get(rid,ua.KEEP)
    old=ua.legacy_refs(doc,rid) if current==ua.KEEP else set()
    match=ua.legacy_match(doc,rid,groups) if old else ''
    # Keep migration explicit. Even a proven match may add a new capability or override a deliberately empty old field.
    val=current if current!=ua.KEEP else ua.KEEP if old else ''
    opts='<option value=""'+(' selected' if val=='' else '')+'>'+t('Kein Lautsprecher','No speaker')+'</option>'
    if old:opts+='<option value="'+ua.KEEP+'" selected>'+t('Bisherige Zuordnung beibehalten','Keep previous assignment')+'</option>'
    if current not in (ua.KEEP,'') and current not in groups:opts+='<option value="'+e(current)+'" selected>'+t('Bisheriger Lautsprecher nicht gefunden','Previous speaker not found')+'</option>'
    opts+=options(groups,rows,val)

    note=''
    if old:
        if match:note=t('Passender Lautsprecher erkannt: ','Matching speaker found: ')+e(groups[match]['name'])
        else:note=t('Bisherige Ziele sind noch nicht eindeutig zusammengeführt.','Previous outputs have not yet been linked unambiguously.')
        note='<p class="hint">'+note+'</p>'
    elif current in groups:
        routes=groups[current]['routes'];caps=[]
        if any(routes.get(k) for k in ('spotify_direct','music_assistant','home_assistant','alexa')):caps.append(t('Musik','Music'))
        if routes.get('radio_browser'):caps.append(t('Webradio','Web radio'))
        if ua.chime(doc,rid):caps.append(t('Timer-Gong','Timer chime'))
        note='<p class="hint">'+(e(' · '.join(caps))+' · ' if caps else '')+'<a href="/?page=speakers#speaker-'+e(current)+'">'+t('Lautsprecher bearbeiten','Edit speaker')+'</a></p>'
    # Existing unconverted configurations remain editable as an escape hatch, never overwrite silently.
    legacy=('<details class="silk-audio-details"><summary>'+t('Bisherige Einzelzuordnungen','Previous individual assignments')+'</summary>'+legacy_form+legacy_chime+'</details>') if old else ''
    if integrated:
        fields='<div class="silk-edit-group"><h4>'+t('Audio','Audio')+'</h4><input type="hidden" name="room_speaker_present" value="1"><label class="silk-output-row"><span>'+t('Lautsprecher','Speaker')+'</span><select name="room_speaker_id">'+opts+'</select></label>'+note+'<p class="hint"><a href="/?page=speakers">'+t('Lautsprecher verwalten','Manage speakers')+'</a></p></div>'
        return fields,legacy
    return ('<details class="silk-room-extra silk-room-music" open><summary>'+t('Lautsprecher','Speaker')+'</summary>'
        '<form method="post" action="/system/rooms" class="silk-unified-speaker"><input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="room_id" value="'+e(rid)+'"><input type="hidden" name="room_speaker_present" value="1"><input type="hidden" name="return_page" value="rooms">'
        '<label class="silk-output-row"><span>'+t('Lautsprecher auswählen','Select speaker')+'</span><select name="room_speaker_id" aria-label="'+t('Lautsprecher','Speaker')+'">'+opts+'</select></label>'+note+
        ('<p class="hint">'+t('Eine neue Auswahl ersetzt die bisherigen Raumziele. NFC-Sonderzuordnungen bleiben erhalten.','A new selection replaces previous room outputs. NFC overrides are retained.')+'</p>' if old else '')+
        '<div class="silk-section-actions"><button>'+t('Speichern','Save')+'</button> <a href="/?page=speakers">'+t('Lautsprecher verwalten','Manage speakers')+'</a></div></form>'+legacy+'</details>')

def render(path,csrf,language='de',ha_states=(),heading=True):
    en=language=='en';t=lambda de,en_:en_ if en else de;e=lambda v:escape(str(v),quote=True)
    doc=badgeware.load(Path(path)/'tufty_music.json');rows=ua.inventory(path,doc=doc,ha_states=ha_states);groups=ua.groups(doc,rows)
    used=ua.owners(groups)
    from curnt.services import speaker_power
    from curnt.web_silk_workspace import icon,trigger,dialog
    def editor(sid,g):
        routes=g['routes'];out='<form method="post" action="/system/rooms" class="silk-speaker-editor">'
        for k,v in {'csrf_token':csrf,'return_page':'speakers','speaker_edit':'1','speaker_id':sid,'speaker_revision':ua.revision(g) if sid else ''}.items():
            out+='<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">'
        out+='<label class="silk-output-row"><span>'+t('Name','Name')+'</span><input name="speaker_name" required maxlength="64" value="'+e(g['name'])+'"></label>'
        from curnt.services import speaker_power
        power=g.get('power') or {}; selected=power.get('entity','')
        switches=speaker_power.switch_options(ha_states)
        if selected and selected not in switches:switches[selected]=selected+' · '+t('nicht bestätigt','not confirmed')
        opts='<option value="">'+t('Keine Steckdose','No socket')+'</option>'
        for entity,label in sorted(switches.items(),key=lambda x:x[1].casefold()):
            opts+='<option value="'+e(entity)+'"'+(' selected' if entity==selected else '')+'>'+e(label)+'</option>'
        power_fields='<details class="silk-audio-details"><summary>'+t('Stromversorgung (optional)','Power supply (optional)')+(' · '+e(switches.get(selected,selected)) if selected else '')+'</summary>'
        power_fields+='<label class="silk-output-row"><span>'+t('Steckdose','Power socket')+'</span><select name="speaker_power_entity">'+opts+'</select></label>'
        power_fields+='<label class="silk-output-row" data-power-timeout'+('' if selected else ' hidden')+'><span>'+t('Max. Startzeit (s)','Max. startup time (s)')+'</span><input name="speaker_power_timeout" type="number" min="5" max="120" required value="'+e(power.get('timeout',speaker_power.DEFAULT_TIMEOUT))+'"></label>'
        power_fields+='<p class="hint">'+t('Bei direktem Webradio über DLNA: CURNT schaltet die Steckdose ein und wartet auf den Lautsprecher. Kein automatisches Ausschalten.','For direct DLNA web radio: CURNT turns on the socket and waits for the speaker. No automatic power-off.')+'</p>'
        if selected and not power.get('dlna'):power_fields+='<p class="hint">'+t('Steckdose zugeordnet. Automatisches Einschalten benötigt eine bestätigte direkte DLNA-Webradio-Anbindung (siehe Anbindungen).','Socket assigned. Automatic power-on requires a verified direct DLNA web radio connection (see connections).')+'</p>'
        power_fields+='<div class="silk-toolbar"><button type="button" class="silk-action" data-silk-sockets>'+icon('search')+t('Steckdosen suchen','Find sockets')+'</button><span class="hint" role="status" data-silk-sockets-status>'+('' if switches else t('Noch keine Steckdosen gefunden.','No sockets found yet.'))+'</span></div>'
        power_fields+='</details>'
        out+='<div class="silk-edit-group speaker-connections"><h4>'+t('Wiedergabe','Playback')+'</h4><p class="hint">'+t('Nur vorhandene Anbindungen zuordnen.','Assign only connected services.')+'</p>'
        shown_routes=0
        for role in ua.ROLES:
            if role=='alexa' and not routes.get(role) and not any(r=='alexa' for r,v in rows):
                out+='<input type="hidden" name="speaker_route_alexa" value="">';continue
            own=routes.get(role,'');values={v:m for (r,v),m in rows.items() if r==role and ((r,v) not in used or v==own) and (m.get('selectable',True) or v==own) and ((role=='radio_browser' and m.get('eligible') is not False) or ua.route_eligible(rows,r,v,routes) or v==own)}
            if own and own not in values:values[own]={'name':t('Bisherige Zuordnung','Previous assignment'),'available':False}
            if not values and not own:
                out+='<input type="hidden" name="speaker_route_'+role+'" value="">';continue
            shown_routes+=1
            # An ambiguous legacy name is not an identifier; show a discriminator in details.
            from collections import Counter
            counts=Counter(m.get('display_name',m['name']).casefold() for m in values.values())
            opts='<option value=""'+(' selected' if not own else '')+'>'+t('Keine Zuordnung','Not assigned')+'</option>'
            for value,m in sorted(values.items(),key=lambda x:(not x[1].get('available'),x[1].get('display_name',x[1]['name']).casefold(),x[0])):
                label=m.get('display_name',m['name'])
                if counts[label.casefold()]>1:
                    import hashlib
                    label+=' · '+(m.get('identity') or hashlib.sha256(value.encode()).hexdigest())[-6:]
                if not ua.route_eligible(rows,role,value,routes):label+=' · '+t('Zuordnung prüfen','Check assignment')
                elif not m.get('available'):label+=' · '+t('zuletzt erkannt','last seen')
                attrs=''
                if role=='raumfeld_chime' and 'native_room' in m:attrs+=' data-native-room="'+e(m['native_room'])+'"'
                if role=='radio_browser':
                    attrs+=' data-radio-kind="'+e(m.get('radio_kind',''))+'" data-label="'+e(m['name'])+'"'
                    if m.get('ha_target'):attrs+=' data-ha-target="'+e(m['ha_target'])+'"'
                    if not ua.route_eligible(rows,role,value,routes) and value!=own:attrs+=' hidden disabled'
                opts+='<option value="'+e(value)+'"'+attrs+(' selected' if value==own else '')+'>'+e(label)+'</option>' 
            out+='<label class="silk-output-row"><span>'+e(ua.LABELS[role])+'</span><select name="speaker_route_'+role+'" aria-label="'+e(ua.LABELS[role])+'">'+opts+'</select></label>'
        if not shown_routes:out+='<p class="hint">'+t('Keine freien Anbindungen gefunden.','No unassigned connections found.')+' <a href="#speaker-help">'+t('Geräte fehlen?','Missing devices?')+'</a></p>'
        out+='</div>'+power_fields
        out+='<div class="silk-section-actions"><button type="button" class="silk-action" data-silk-close>'+t('Abbrechen','Cancel')+'</button><button>'+t('Speichern','Save')+'</button></div></form>' 
        if sid:
            linked=[(doc.get('room_control_rooms') or {}).get(rid,{}).get('name',rid) for rid,value in (doc.get('room_speaker_ids') or {}).items() if value==sid]
            nfc=sum(value==ua.SPEAKER_PREFIX+sid for value in (doc.get('nfc_tag_audio_targets') or {}).values())
            out+='<p class="hint">'+t('Gerät ersetzen: Anbindungen ändern, die Raum- und NFC-Zuordnungen bleiben erhalten.','Replace device: change connections; room and NFC assignments remain.')+'</p>'
            if linked or nfc:out+='<p class="hint">'+t('Entfernen erst nach Auflösen der Zuordnungen: ','Remove only after clearing assignments: ')+e(', '.join(linked))+' · NFC: '+str(nfc)+'</p>'
        if sid and sid not in (doc.get('room_speaker_ids') or {}).values() and ua.SPEAKER_PREFIX+sid not in (doc.get('nfc_tag_audio_targets') or {}).values():
            out+='<form method="post" action="/system/rooms" onsubmit="return confirm(&#39;'+t('Lautsprecher entfernen und Anbindungen freigeben?','Remove speaker and release connections?')+'&#39;)">'
            for k,v in {'csrf_token':csrf,'return_page':'speakers','speaker_delete':'1','speaker_id':sid,'speaker_revision':ua.revision(g)}.items():out+='<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">'
            out+='<div class="silk-section-actions"><button class="secondary">'+t('Lautsprecher entfernen','Remove speaker')+'</button></div></form>'
        return out
    room_names=doc.get('room_control_rooms') or {}
    out='<section id="logical-speakers">'+('<h3>'+t('Lautsprecher','Speakers')+'</h3>' if heading else '')
    out+='<div id="silk-speaker-list" class="silk-card-grid">'
    dialogs=[]
    for sid,g in groups.items():
        rooms=[str((room_names.get(rid) or {}).get('name') or rid) for rid,value in (doc.get('room_speaker_ids') or {}).items() if value==sid]
        routes=g['routes'];power=g.get('power') or {};ident='speaker-'+sid
        room_label=', '.join(rooms) if rooms else t('Nicht zugeordnet','Not assigned')
        socket_label=speaker_power.switch_options(ha_states).get(power['entity'],power['entity']) if power.get('entity') else t('Ohne schaltbare Steckdose','No switched socket')
        caps=', '.join(ua.LABELS[r] for r in routes) or t('Noch nicht eingerichtet','Not set up')
        status=t('Einrichtung erforderlich','Setup required') if not routes else t('Anbindung erkannt','Connection discovered') if any(rows.get((r,v),{}).get('available') for r,v in routes.items()) else t('Nicht bestätigt','Not confirmed')
        out+='<article class="silk-card" data-silk-card="'+e(g['name']+' '+room_label+' '+socket_label)+'"><div class="silk-card-head">'+icon('speaker')+'<div class="silk-card-title">'+e(g['name'])+'</div></div><dl class="silk-card-data"><dt>'+t('Raum','Room')+'</dt><dd>'+e(room_label)+'</dd><dt>'+t('Status','Status')+'</dt><dd>'+e(status)+'</dd><dt>'+t('Steckdose','Socket')+'</dt><dd>'+e(socket_label)+'</dd><dt>'+t('Anbindungen','Connections')+'</dt><dd>'+e(caps)+'</dd></dl><div class="silk-card-actions">'+trigger(ident,t('Bearbeiten','Edit'))+'</div></article>'
        linked_rooms=[(rid,room_names.get(rid,{}).get('name',rid)) for rid,value in (doc.get('room_speaker_ids') or {}).items() if value==sid and rid in room_names]
        related=' · '.join('<a href="/?page=rooms#room-'+e(rid)+'">'+e(name)+'</a>' for rid,name in linked_rooms)
        dialogs.append(dialog(ident,g['name'],editor(sid,g)+'<p class="hint">'+(related+' · ' if related else '')+'<a href="/?page=rooms">'+t('Raumzuordnung ändern','Change room assignment')+'</a></p>',language))
    out+='</div>'
    free=[(r,m) for (r,v),m in rows.items() if (r,v) not in used and m.get('available') and m.get('selectable',True)]
    free_names=sorted(set((m.get('display_name',m['name']),ua.LABELS[r]) for r,m in free))
    if free_names:
        out+='<div class="silk-toolbar">'+trigger('speaker-free',str(len(free_names))+' '+t('freie Anbindungen','unassigned connections'),'search')+'</div>'
        out+=dialog('speaker-free',t('Freie Anbindungen','Unassigned connections'),'<div>'+''.join('<p><strong>'+e(n)+'</strong> · '+e(role)+'</p>' for n,role in free_names)+'</div><p class="hint">'+t('Beim Hinzufügen oder Bearbeiten eines Lautsprechers auswählen.','Select when adding or editing a speaker.')+'</p>',language)
    if not groups:out+='<p class="silk-empty">'+t('Noch kein Lautsprecher eingerichtet.','No speakers configured.')+'</p>'
    out+=dialog('speaker-add',t('Lautsprecher hinzufügen','Add speaker'),editor('',{'name':'','routes':{}}),language)
    return out+''.join(dialogs)+'</section>'+STYLE+SCRIPT

STYLE="""<style>
#logical-speakers{margin:0 0 16px} #logical-speakers h3{margin:0 0 8px}
.silk-logical-device{border-bottom:1px solid var(--line);padding:3px 0}
.silk-logical-device>summary{cursor:pointer;display:flex;align-items:center;gap:8px;padding:7px 4px;font-weight:600;list-style:none}
.silk-logical-device>summary::before{content:'›';font-size:1.15em;color:var(--muted)}
.silk-logical-device[open]>summary::before{transform:rotate(90deg)}
.silk-logical-device>summary small{margin-left:auto;color:var(--muted);font-weight:400;font-size:.78rem}
.silk-logical-routes{padding:0 8px 8px 20px}.silk-logical-route{display:grid;grid-template-columns: minmax(100px,1fr) minmax(0,1.3fr) auto;gap:8px;align-items:center;padding:4px 0;font-size:.8rem}.silk-logical-route small{color:var(--muted)}
.silk-speaker-editor{display:grid;gap:6px;padding:8px 0}.silk-speaker-editor .silk-output-row{display:grid!important;grid-template-columns:minmax(0,170px) minmax(0,1fr);align-items:center;gap:12px;width:100%;max-width:570px;margin:0!important;font-size:13px;font-weight:400}.silk-speaker-editor .silk-output-row select,.silk-speaker-editor .silk-output-row input{min-width:0;width:100%!important;margin:0!important}.silk-speaker-editor .silk-output-row span{min-width:0;overflow-wrap:anywhere}.silk-speaker-editor .silk-section-actions{margin-top:4px}.silk-unified-speaker .hint{font-size:.77rem;margin:6px 0}
.silk-speaker-editor h4{margin:10px 0 2px}.speaker-connections{margin:6px 0;padding:8px}.speaker-connections>summary{cursor:pointer;font-weight:600}.speaker-connections .silk-output-row{margin-top:6px!important}.silk-speaker-editor .silk-output-row[hidden]{display:none!important}
#logical-speakers .speaker-table-heading,#logical-speakers .speaker-table-row{display:grid!important;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) minmax(0,1.3fr) auto;align-items:center;gap:12px;padding:8px 10px!important}
#logical-speakers .speaker-table-heading{font-size:.77rem;color:var(--muted);border-bottom:1px solid var(--line)}
#logical-speakers .speaker-table-row::before{display:none}
#logical-speakers .speaker-table-row>span{min-width:0;overflow-wrap:anywhere;font-size:.83rem;font-weight:400}
#logical-speakers .speaker-table-row .speaker-name{font-weight:600}
#logical-speakers .speaker-name small{display:block;color:var(--muted)}
#logical-speakers .speaker-table-row .speaker-edit-label{text-decoration:underline;font-size:.8rem}
#logical-speakers details.silk-logical-device:nth-of-type(even)>summary{background:var(--option)}
#logical-speakers details[open]>.speaker-table-row{background:var(--option-open)}
@media(max-width:600px){#logical-speakers .speaker-table-heading{display:none!important}#logical-speakers .speaker-table-row{grid-template-columns:minmax(0,1fr) auto!important;gap:4px 10px!important}#logical-speakers .speaker-table-row>span:nth-child(2),#logical-speakers .speaker-table-row>span:nth-child(3){grid-column:1;color:var(--muted);font-size:.76rem}#logical-speakers .speaker-table-row .speaker-edit-label{grid-column:2;grid-row:1/4}.silk-speaker-editor .silk-output-row{grid-template-columns:1fr;gap:3px}.silk-logical-route{grid-template-columns:1fr 1fr}.silk-logical-route small{grid-column:2}.silk-logical-device>summary small{max-width:40%;text-align:right}}
</style>"""

SCRIPT="""<script>(function(){document.querySelectorAll('#logical-speakers .silk-speaker-editor').forEach(function(f){var n=f.elements.speaker_route_raumfeld_chime,r=f.elements.speaker_route_radio_browser,h=f.elements.speaker_route_ha_chime;var p=f.elements.speaker_power_entity,q=f.querySelector('[data-power-timeout]');var b=f.querySelector('[data-silk-sockets]'),msg=f.querySelector('[data-silk-sockets-status]');if(b&&p)b.addEventListener('click',async()=>{const en=document.documentElement.lang==='en';b.disabled=true;msg.textContent=en?'Searching…':'Suche läuft…';try{const r=await fetch('/diagnostics/reload',{method:'POST',credentials:'same-origin',body:new URLSearchParams({csrf_token:f.elements.csrf_token.value,speaker_socket_choices:'1'})});const d=await r.json();if(!r.ok||!d.sockets)throw Error();const selected=p.value;for(const [id,caption] of Object.entries(d.sockets))if(!Array.from(p.options).some(o=>o.value===id)){const o=document.createElement('option');o.value=id;o.textContent=caption;p.append(o);}p.value=selected;msg.textContent=(Object.keys(d.sockets).length)+(en?' sockets found':' Steckdosen gefunden');}catch(e){msg.textContent=en?'Home Assistant unavailable':'Home Assistant nicht erreichbar';}finally{b.disabled=false;}});if(p&&q){var sync=function(){q.hidden=!p.value;};p.addEventListener('change',sync);sync();}if(!r||!r.options)return;function suggest(match){if(r.value)return;var eligible=Array.from(r.options).filter(x=>x.value&&!x.disabled&&!x.hidden&&match(x));if(eligible.length===1)r.value=eligible[0].value;}if(h&&h.options)h.addEventListener('change',function(){if(h.value&&!(n&&n.value))suggest(x=>x.dataset.haTarget===h.value);});if(!n||!n.options)return;n.addEventListener('change',function(){var o=n.options[n.selectedIndex],room=o&&o.dataset.nativeRoom;Array.from(r.options).forEach(function(x){var valid=!x.value||!n.value||room===undefined||!!room&&x.value===room&&x.dataset.radioKind==='native';if(!valid&&x.selected)r.value='';x.hidden=!valid;x.disabled=!valid;if(valid&&x.dataset.label)x.textContent=x.dataset.label;});if(n.value&&room)suggest(x=>x.value===room&&x.dataset.radioKind==='native');});});})();</script>"""
