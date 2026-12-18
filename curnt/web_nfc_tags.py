"""One master-only NFC setup: UID, name, room, optional music playback target per UID.

Individual Tufty apps have no editable tag-to-room or tag-to-device lists.
"""
from __future__ import annotations

import html
from collections import Counter
from curnt.services import badgeware
from curnt.services.nfc_tags import known, tag_name, global_room_assignments, tag_music_targets


def system_section(path, csrf, language='de', *, ha_states=(), unified=False):
    en = language == 'en'
    t = lambda de, english: english if en else de
    esc = lambda value: html.escape(str(value), quote=True)
    doc = badgeware.load(path)
    tags = known(doc)
    rooms = doc.get('room_control_rooms') or {}
    assigned = global_room_assignments(doc)
    tag_counts = Counter(assigned.values())
    music = tag_music_targets(doc, rooms=assigned)
    from pathlib import Path
    from curnt.services.tufty_audio_outputs import cached_outputs
    outputs = cached_outputs(Path(path).parent)
    audio = doc.get('nfc_tag_audio_targets') or {}
    from curnt.services import unified_audio as ua
    speaker_inventory=ua.inventory(Path(path).parent,ha_states=ha_states,doc=doc)
    speaker_groups=ua.groups(doc,speaker_inventory)
    from curnt.web_unified_audio import labels as speaker_labels
    logical_labels=speaker_labels(speaker_groups,speaker_inventory)
    show_audio = bool(outputs or audio or speaker_groups)
    output_locations = {item['location'] for item in outputs}
    def speaker_field(uid, selected=''):
        name = 'nfc_new_speaker' if uid is None else 'nfc_speaker_'+uid
        options = '<option value="">'+t('Kein gesondertes Gongziel','No separate chime target')+'</option>'
        options += '<option value="'+ua.ROOM_SPEAKER+'"'+(' selected' if selected==ua.ROOM_SPEAKER else '')+'>'+t('Raumlautsprecher','Room speaker')+'</option>'
        valid={ua.ROOM_SPEAKER}
        for sid,group in speaker_groups.items():
            if not ua.chime_eligible(group,speaker_inventory) and ua.SPEAKER_PREFIX+sid!=selected:continue
            target=ua.SPEAKER_PREFIX+sid;valid.add(target)
            options+='<option value="'+esc(target)+'"'+(' selected' if target==selected else '')+'>'+esc(logical_labels[sid]+(' · '+t('Zuordnung prüfen','Check assignment') if not ua.chime_eligible(group,speaker_inventory) else ''))+'</option>'
        if selected and selected not in valid:
            label=next((x['name'] for x in outputs if x['location']==selected),t('Bisheriges Ziel (nicht gefunden)','Previous target (not found)'))
            options += '<option selected value="'+esc(selected)+'">'+esc(label)+' · '+t('bisherige Zuordnung','previous assignment')+'</option>'
        return '<label class="nfc-speaker-cell"><span>'+t('Gongziel','Chime target')+'</span><select aria-label="'+t('Lautsprecher für Gong','Chime speaker')+'" name="'+esc(name)+'"'+(' title="'+t('Bisheriges Ziel (nicht gefunden)','Previous target (not found)')+'"' if selected and selected not in valid and selected not in output_locations else '')+'>'+options+'</select></label>'
    scans = doc.get('nfc_last_seen') or {}
    recent = []
    devices = badgeware.entries(doc)
    from curnt.services.room_targets import explicit,candidates_by_room,PROVIDERS,priority,KEEP
    candidates = candidates_by_room(doc,rooms,device_entries=devices,rooms=assigned,music=music)
    # Suggestions are presentation only: existing values and already cached
    # provider-specific names, never a guess based on a matching room name.
    suggestions = {provider:set() for provider in PROVIDERS}
    from curnt.services import spotify_runtime, spotify_profiles, raumfeld_radio
    for profile in spotify_profiles.SLOTS:
        sample=spotify_runtime.read_snapshot(spotify_profiles.token_path(profile,Path(path).parent).parent)
        if sample.get('reason')=='ok':
            suggestions['spotify_direct'].update(v for v in (((sample.get('entity') or {}).get('attributes') or {}).get('source_list') or []) if isinstance(v,str))
    ha_entities={item.get('entity_id') for item in devices.values() if item.get('provider','home_assistant')=='home_assistant'}
    for state in ha_states or ():
        if isinstance(state,dict) and state.get('entity_id') in ha_entities:
            suggestions['home_assistant'].update(v for v in ((state.get('attributes') or {}).get('source_list') or []) if isinstance(v,str))
    suggestions['radio_browser'].update(raumfeld_radio.all_rooms(Path(path).parent))
    def valid_names(values):
        return sorted({v for v in values if isinstance(v,str) and v.strip() and len(v)<=256 and not any(ord(c)<32 for c in v) and v!=KEEP},key=lambda v:(v.casefold(),v))[:200]
    lists={provider:valid_names(values) for provider,values in suggestions.items()}
    from curnt.services import music_assistant as ma
    ma_options,ma_status=ma.room_player_options(Path(path).parent)
    ma_choices={o['value']:o['label'] for o in ma_options if isinstance(o,dict) and isinstance(o.get('value'),str) and isinstance(o.get('label'),str)}
    list_html=''
    for key, entry in scans.items():
        if key in devices and isinstance(entry, dict) and entry.get('uid'):
            recent.append((int(entry.get('at', 0)), devices[key]['name'], entry['uid']))
    recent.sort(reverse=True)
    # Newly scanned tags are the next logical thing to name, even if the user
    # already has an extensive catalogue.
    def nfc_music_select(field,selected='',aria=''):
        opts='<option value="">'+t('Kein Musikziel','No music target')+'</option>'
        values={ua.ROOM_SPEAKER:t('Raumlautsprecher','Room speaker')}
        if selected and selected not in values:values[selected]=selected+' · '+t('bisherige Zuordnung','previous assignment')
        for value,label in sorted(values.items(),key=lambda x:x[1].casefold()):
            opts+='<option value="'+esc(value)+'"'+(' selected' if value==selected else '')+'>'+esc(label)+'</option>'
        return '<select name="'+esc(field)+'" aria-label="'+esc(aria or t('Musikziel','Music target'))+'">'+opts+'</select>'
    recent_uid = recent[0][2] if recent else ''
    order = sorted(tags, key=lambda uid: (uid != recent_uid, tag_name(tags[uid],uid).casefold(),uid))
    room_options = ''.join('<option value="'+esc(rid)+'">'+esc(room.get('name', rid))+'</option>' for rid,room in rooms.items())
    # Independent rooms are available even if no NFC reader or device exists.
    out='<section id="rooms"><h2>'+t('Räume','Rooms')+'</h2><p class="hint">'+t('Räume unabhängig von NFC-Tags anlegen. Gerätefreigaben bleiben am jeweiligen Gerät. Raumfunktionen, Musikziele und Gongziele werden hier zentral eingerichtet.','Create rooms independently of NFC tags. Room access remains on each device. Configure room controls, playback and chime targets here.')+'</p>'
    def room_form(rid,name):
        count=tag_counts[rid]
        old=candidates[rid] if rid else {p:set() for p in PROVIDERS}
        saved=explicit(doc,rid)
        labels={'spotify_direct':'Spotify','home_assistant':'Home Assistant','music_assistant':'Music Assistant','radio_browser':'Webradio'}
        fields=''
        for provider in PROVIDERS:
            values=old[provider];conflict=provider not in saved and len(values)>1
            # A legacy value is preserved unless the administrator explicitly
            # selects a new output. Never infer an ID from a display name.
            val=saved.get(provider,KEEP if values else '')
            options={v:v for v in lists[provider]} if provider!='music_assistant' else dict(ma_choices)
            if provider in PROVIDERS:
                for value in values | ({saved[provider]} if saved.get(provider) else set()):
                    if value not in options:options[value]=value+' · '+t('bisherige Zuordnung','previous assignment')
            if val not in ('',KEEP) and val not in options:options[val]=val+' · '+t('nicht gefunden','not found')
            options_html='<option value=""'+(' selected' if not val else '')+'>'+t('Kein Ziel','No target')+'</option>'
            if values or val==KEEP:
                options_html+='<option value="'+KEEP+'"'+(' selected' if val==KEEP else '')+'>'+t('Bisherige Zuordnung beibehalten','Keep previous assignment')+'</option>'
            for value,label in sorted(options.items(),key=lambda x:x[1].casefold()):
                options_html+='<option value="'+esc(value)+'"'+(' selected' if value==val else '')+'>'+esc(label)+'</option>'
            fields+='<label class="silk-output-row"><span>'+labels[provider]+'</span><select name="room_target_'+provider+'" aria-label="'+labels[provider]+'">'+options_html+'</select></label>'
            if provider=='music_assistant' and ma_status!='ok':
                fields+='<div class="silk-output-status">'+t('Nicht erreichbar. Bisherige Ziele bleiben erhalten.' if ma_status=='offline' else 'Nicht eingerichtet.','Unavailable. Previous targets are retained.' if ma_status=='offline' else 'Not configured.')+' <a href="/?page=integrations#music-assistant">'+t('Integration öffnen','Open integration')+'</a></div>'
            elif provider=='music_assistant' and not ma_choices:
                fields+='<div class="silk-output-status">'+t('Keine unterstützten Einzelplayer gefunden.','No supported individual players found.')+'</div>'
            if conflict:fields+='<div class="silk-output-status">'+t('Bisherige individuelle Ziele: ','Previous individual targets: ')+esc(', '.join(sorted(values)))+'</div>'
        return ('<form method="post" action="/system/rooms"'+('' if unified else ' style="margin:12px 0;padding:12px;border:1px solid var(--line);border-radius:8px"')+'>'
                '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="room_id" value="'+esc(rid)+'"><input type="hidden" name="room_targets_present" value="1">'
                +('<input type="hidden" name="room_keep_name" value="1"><input type="hidden" name="return_page" value="rooms">' if unified else '<input required name="room_name" maxlength="64" value="'+esc(name)+'" aria-label="'+t('Raumname','Room name')+'" placeholder="'+t('Raumname','Room name')+'">')
                +fields+'<div class="silk-section-actions"><button>'+ (t('Speichern','Save') if rid else t('Raum hinzufügen','Add room'))+'</button></div></form>')
    if unified:
        from curnt.web_room_control import body as room_editor
        from curnt.web_room_audio import room_chime_form
        chime_targets=badgeware.presto_timer_targets(doc)
        from curnt.web_unified_audio import room_form as unified_form
        def extra(rid):
            return unified_form(doc,rid,csrf,speaker_groups,speaker_inventory,language,legacy_form=room_form(rid,rooms[rid]['name']),legacy_chime=room_chime_form(path,doc,rid,csrf,language,outputs=outputs,targets=chime_targets),integrated=True)
        out='<div id="rooms">'+room_editor(path,None,csrf,language,ha_states=ha_states,global_room_extra=extra,document=doc)+'</div>'
    else:
        for rid,room in rooms.items():out+=room_form(rid,room.get('name',''))
        out+=room_form('','')+'</section>'
    out += list_html
    out += '<section id="nfc-tags" class="nfc-master-section"><h2>'+t('NFC-Tags','NFC tags')+'</h2>'
    out += '<p class="hint">'+t('Tags können optional einem vorhandenen Raum zugeordnet werden.','Tags can optionally be assigned to an existing room.')+'</p>'
    from curnt.services.nfc_tags import retention_minutes
    retention=retention_minutes(doc)
    out += ('<form method="post" action="/system/nfc-assignments" class="nfc-retention-form">'
            '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="nfc_retention_present" value="1">'
            '<details class="nfc-add"><summary>'+t('NFC-Optionen','NFC options')+'</summary><div class="nfc-retention-row">'
            '<label><input type="checkbox" name="nfc_retention_enabled" value="1" onchange="this.form.elements.nfc_retention_minutes.disabled=!this.checked"'+(' checked' if retention else '')+'>'
            +t('Dock-Zuordnung nach Entnahme beibehalten','Keep dock assignment after removal')+'</label>'
            '<label class="nfc-retention-duration">'+t('Nachlaufzeit (Minuten)','Retention time (minutes)')+'<input type="number" name="nfc_retention_minutes" min="1" max="1440" step="1" value="'+str(retention or 5)+'" required'+(' disabled' if not retention else '')+' style="max-width:110px"></label></div>'
            '<p class="hint">'+t('Gilt pro Tufty über alle Apps hinweg. Ein neuer Tag ersetzt die Zuordnung; App-Wechsel und Standby verlängern die Zeit nicht.', 'Applies per Tufty across apps. A new tag replaces the assignment; app switching and standby do not extend the time.')+'</p>'
            '<button type="submit">'+t('NFC-Optionen speichern','Save NFC options')+'</button></details></form>')
    if recent:
        _, device, uid = recent[0]
        out += ('<p class="nfc-latest"><span>'+t('Zuletzt erkannt','Last scanned')+'</span><b>'+esc(tag_name(tags.get(uid, {}),uid))+'</b>'
                '<small>'+esc(device)+' · '+esc(uid)+'</small></p>')
    out += '<form method="post" action="/system/nfc-assignments" id="nfc-master-form"'+(' class="nfc-with-audio"' if show_audio else '')+'>'
    out += '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="nfc_catalogue_present" value="1"><input type="hidden" name="nfc_tag_music_present" value="1">'
    if show_audio:
        out += '<input type="hidden" name="nfc_speakers_present" value="1">'
    if not tags:
        out += '<p class="hint">'+t('Noch kein NFC-Tag erkannt. Einen Tag an den aktivierten Leser halten und diese Seite neu laden – der Tag erscheint dann hier.', 'No NFC tags scanned yet. Hold a tag to an enabled reader and reload this page – it will appear here.')+'</p>'
    else:
        out += ('<div class="nfc-table-header" aria-hidden="true"><span>'+t('Tag / UID','Tag / UID')+'</span><span>'+t('Name','Name')+'</span><span>'+t('Raum','Room')+'</span><span>'+t('Musikziel (optional)','Music target (optional)')+'</span>'+('<span>'+t('Gongziel','Chime target')+'</span>' if show_audio else '')+'<span></span></div>')
    for uid in order:
        tag=tags[uid]
        opts='<option value="">'+t('Kein Raum','No room')+'</option>'
        for rid,room in rooms.items():
            opts+='<option value="'+esc(rid)+'"'+(' selected' if assigned.get(uid)==rid else '')+'>'+esc(room.get('name',rid))+'</option>'
        out += ('<div class="nfc-master-row'+(' nfc-recent' if uid==recent_uid else '')+'">'
                '<div class="nfc-tag-cell"><code>'+esc(uid)+'</code></div>'
                '<input type="hidden" name="nfc_tag_uid" value="'+esc(uid)+'">'
                '<label class="nfc-edit-cell nfc-name-cell"><span class="nfc-mobile-label">'+t('Tag-Name','Tag name')+'</span>'
                '<input name="nfc_name_'+esc(uid)+'" aria-label="'+t('Name für','Name for')+' '+esc(uid)+'" maxlength="64" value="'+esc(tag.get('name',''))+'" placeholder="'+t('Tag benennen','Name tag')+'"></label>'
                '<label class="nfc-edit-cell nfc-room-cell"><span class="nfc-mobile-label">'+t('Raum','Room')+'</span>'
                '<select name="nfc_room_'+esc(uid)+'" aria-label="'+t('Raum für','Room for')+' '+esc(uid)+'">'+opts+'</select></label>'
                '<label class="nfc-edit-cell nfc-music-cell"><span class="nfc-mobile-label">'+t('Musikziel (optional)','Music target (optional)')+'</span>'
                +nfc_music_select('nfc_music_'+uid,music.get(uid,''),t('Musikziel für Tag','Music target for tag')+' '+uid)+'</label>'
                +(speaker_field(uid,audio.get(uid,'')) if show_audio else '')+
                '<button type="submit" class="secondary nfc-remove" name="nfc_remove_uid" value="'+esc(uid)+'" formnovalidate onclick="return confirm(&quot;'+t('Diesen NFC-Tag und seine Raumzuordnung entfernen? Nicht gespeicherte andere Änderungen gehen verloren.','Remove this NFC tag and its room assignment? Other unsaved changes will be lost.')+'&quot;)">'+t('Entfernen','Remove')+'</button></div>')
    if not rooms:
        out += '<p class="hint">'+t('Für die Zuordnung zuerst oben einen Raum anlegen.', 'Create a room above before assigning tags.')+'</p>'
    # Manual registration is an exception, not the primary setup workflow.
    out += ('<details class="nfc-add"><summary>'+t('Tag manuell hinzufügen','Add a tag manually')+'</summary>'
            '<div class="nfc-add-grid"><label>UID<input name="nfc_new_uid" autocomplete="off" placeholder="04AABBCCDD1122"></label>'
            '<label>'+t('Name','Name')+'<input name="nfc_new_name" maxlength="64" placeholder="'+t('Tag benennen','Name tag')+'"></label>'
            '<label>'+t('Raum','Room')+'<select name="nfc_new_room"><option value="">'+t('Kein Raum','No room')+'</option>'+room_options+'</select></label>'
            '<label>'+t('Musikziel (optional)','Music target (optional)')+nfc_music_select('nfc_new_music')+'</label>'+(speaker_field(None) if show_audio else '')+'</div></details>')
    out += '<div class="bw-actions nfc-save"><button type="submit">'+t('NFC-Zuordnungen speichern','Save NFC assignments')+'</button></div></form>'
    return out+'</section>'+STYLE


STYLE = """<style>
.nfc-master-section .nfc-latest{display:flex;align-items:baseline;gap:8px 14px;flex-wrap:wrap;border-left:3px solid var(--ink);background:var(--bg,#f7f7f3);padding:10px 12px;margin:12px 0 18px;font-size:.81rem}
.nfc-master-section .nfc-latest span{color:var(--muted)}
.nfc-master-section .nfc-latest small{color:var(--muted);overflow-wrap:anywhere}
.nfc-table-header,.nfc-master-row{display:grid;grid-template-columns:minmax(100px,.95fr) repeat(3,minmax(0,1fr)) 76px;gap:7px;align-items:center}
.nfc-table-header{font-size:.72rem;color:var(--muted);padding:4px 0 7px;border-bottom:1px solid var(--line)}
.nfc-master-row{padding:10px 0;border-bottom:1px solid var(--line)}
.nfc-tag-cell{min-width:0;display:flex;align-items:center}
.nfc-tag-cell code{font-size:.76rem;color:var(--ink);overflow-wrap:anywhere}
.nfc-master-row label{min-width:0;margin:0!important;display:block!important}
.nfc-master-row input,.nfc-master-row select,.nfc-add-grid input,.nfc-add-grid select{width:100%!important;min-width:0!important;max-width:none!important;box-sizing:border-box}
.nfc-master-row input,.nfc-master-row select{margin:0!important}
.nfc-master-row .nfc-remove{margin:0!important;white-space:nowrap}
.nfc-with-audio :is(.nfc-table-header,.nfc-master-row){grid-template-columns:minmax(100px,.85fr) repeat(3,minmax(0,1fr)) minmax(0,1.5fr) 76px}
.nfc-master-row .nfc-speaker-cell{display:block!important;min-width:0;font-size:.75rem;color:var(--muted)}
.nfc-master-row .nfc-speaker-cell>span{display:none}
.nfc-master-row .nfc-remove{font-size:.76rem;padding:4px 6px;min-height:30px}
.nfc-mobile-label{display:none}
.nfc-add{border-top:1px solid var(--line);margin-top:13px;padding:13px 0 0}
.nfc-add summary{font-weight:650;cursor:pointer;font-size:.86rem}
.nfc-add-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-top:12px}
.nfc-add-grid label{min-width:0;display:grid;gap:4px;font-size:.8rem}
.nfc-save{margin-top:18px!important}
.nfc-retention-form .nfc-add{margin:8px 0 16px;padding:12px 0;border-bottom:1px solid var(--line)}
.nfc-retention-row{display:flex;flex-wrap:wrap;gap:0 20px;align-items:center}
.nfc-retention-form label{margin:6px 0!important;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.nfc-retention-form input[type=checkbox]{width:auto!important;margin:0!important}
.nfc-retention-form input[type=number]{margin:0!important;width:110px!important}
.nfc-retention-form:not(:has(input[type=checkbox]:checked)) .nfc-retention-duration{display:none!important}

.nfc-master-section{container-type:inline-size}
@container(max-width:690px){.nfc-table-header{display:none}:is(.nfc-master-row,.nfc-with-audio .nfc-master-row){grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-areas:"tag remove" "name room" "music music";gap:8px 10px}.nfc-tag-cell{grid-area:tag}.nfc-name-cell{grid-area:name}.nfc-room-cell{grid-area:room}.nfc-music-cell{grid-area:music}.nfc-mobile-label{display:block;font-size:.73rem;color:var(--muted);margin:0 0 4px}.nfc-master-row .nfc-remove{grid-area:remove;justify-self:end}.nfc-add-grid{grid-template-columns:1fr}.nfc-master-row .nfc-speaker-cell{grid-column:1/-1;grid-row:auto}.nfc-master-row .nfc-speaker-cell>span{display:block;margin-bottom:4px}}
</style>"""
