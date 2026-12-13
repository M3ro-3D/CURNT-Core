"""One master-only NFC setup: UID, name, room, optional Spotify device per UID.

Individual Tufty apps have no editable tag-to-room or tag-to-device lists.
"""
from __future__ import annotations

import html
from curnt.services import badgeware
from curnt.services.nfc_tags import known, tag_name, global_room_assignments, tag_music_targets


def system_section(path, csrf, language='de'):
    en = language == 'en'
    t = lambda de, english: english if en else de
    esc = lambda value: html.escape(str(value), quote=True)
    doc = badgeware.load(path)
    tags = known(doc)
    rooms = doc.get('room_control_rooms') or {}
    assigned = global_room_assignments(doc)
    music = tag_music_targets(doc)
    from pathlib import Path
    from curnt.services.tufty_audio_outputs import cached_outputs
    outputs = cached_outputs(Path(path).parent)
    audio = doc.get('nfc_tag_audio_targets') or {}
    show_audio = bool(outputs)
    def speaker_field(uid, selected=''):
        name = 'nfc_new_speaker' if uid is None else 'nfc_speaker_'+uid
        options = '<option value="">'+t('Standardlautsprecher','Default speaker')+'</option>'
        if selected and selected not in {item['location'] for item in outputs}:
            options += '<option selected value="'+esc(selected)+'">'+t('Bisheriges Ziel (nicht gefunden)','Previous target (not found)')+'</option>'
        for item in outputs:
            target = item['location']
            options += '<option value="'+esc(target)+'"'+(' selected' if target==selected else '')+'>'+esc(item['name']+' · '+('Raumfeld' if item.get('source')=='raumfeld' else 'Home Assistant'))+'</option>'
        return '<label class="nfc-speaker-cell"><span>'+t('Lautsprecher für Gong','Chime speaker')+'</span><select name="'+esc(name)+'">'+options+'</select></label>'
    scans = doc.get('nfc_last_seen') or {}
    recent = []
    devices = badgeware.entries(doc)
    for key, entry in scans.items():
        if key in devices and isinstance(entry, dict) and entry.get('uid'):
            recent.append((int(entry.get('at', 0)), devices[key]['name'], entry['uid']))
    recent.sort(reverse=True)
    # Newly scanned tags are the next logical thing to name, even if the user
    # already has an extensive catalogue.
    recent_uid = recent[0][2] if recent else ''
    order = sorted(tags, key=lambda uid: (uid != recent_uid, tag_name(tags[uid],uid).casefold(),uid))
    room_options = ''.join('<option value="'+esc(rid)+'">'+esc(room.get('name', rid))+'</option>' for rid,room in rooms.items())
    out = '<section id="nfc-tags" class="nfc-master-section"><h2>'+t('NFC-Tags &amp; Räume','NFC tags &amp; rooms')+'</h2>'
    out += '<p class="hint">'+t('1. Tag an den Tufty halten. 2. Name, Raum und gegebenenfalls Spotify-Gerät festlegen. 3. Einmal speichern. Alle Tuftys und Apps verwenden diese Zuordnung.', '1. Scan a tag with a Tufty. 2. Set its name, room and optional Spotify device. 3. Save once. All Tuftys and apps share this assignment.')+'</p>'
    from curnt.services.nfc_tags import retention_minutes
    retention=retention_minutes(doc)
    out += ('<form method="post" action="/system/nfc-assignments" class="nfc-retention-form">'
            '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="nfc_retention_present" value="1">'
            '<details class="nfc-add"'+(' open' if retention else '')+'><summary>'+t('NFC-Optionen','NFC options')+'</summary><div class="nfc-retention-row">'
            '<label><input type="checkbox" name="nfc_retention_enabled" value="1" onchange="this.form.elements.nfc_retention_minutes.disabled=!this.checked"'+(' checked' if retention else '')+'>'
            +t('Dock-Zuordnung nach Entnahme beibehalten','Keep dock assignment after removal')+'</label>'
            '<label class="nfc-retention-duration">'+t('Nachlaufzeit (Minuten)','Retention time (minutes)')+'<input type="number" name="nfc_retention_minutes" min="1" max="1440" step="1" value="'+str(retention or 5)+'" required'+(' disabled' if not retention else '')+' style="max-width:110px"></label></div>'
            '<p class="hint">'+t('Gilt pro Tufty über alle Apps hinweg. Ein neuer Tag ersetzt die Zuordnung; App-Wechsel und Standby verlängern die Zeit nicht.', 'Applies per Tufty across apps. A new tag replaces the assignment; app switching and standby do not extend the time.')+'</p>'
            '<button type="submit">'+t('NFC-Optionen speichern','Save NFC options')+'</button></details></form>')
    if recent:
        _, device, uid = recent[0]
        out += ('<p class="nfc-latest"><span>'+t('Zuletzt erkannt','Last scanned')+'</span><b>'+esc(tag_name(tags.get(uid, {}),uid))+'</b>'
                '<small>'+esc(device)+' · '+esc(uid)+'</small></p>')
    out += '<form method="post" action="/system/nfc-assignments" id="nfc-master-form">'
    out += '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="nfc_catalogue_present" value="1"><input type="hidden" name="nfc_tag_music_present" value="1">'
    if show_audio:
        out += '<input type="hidden" name="nfc_speakers_present" value="1">'
    if not tags:
        out += '<p class="hint">'+t('Noch kein NFC-Tag erkannt. Einen Tag an den aktivierten Leser halten und diese Seite neu laden – der Tag erscheint dann hier.', 'No NFC tags scanned yet. Hold a tag to an enabled reader and reload this page – it will appear here.')+'</p>'
    else:
        out += ('<div class="nfc-table-header" aria-hidden="true"><span>'+t('Tag / UID','Tag / UID')+'</span><span>'+t('Name','Name')+'</span><span>'+t('Raum','Room')+'</span><span>'+t('Spotify-Ziel (optional)','Spotify target (optional)')+'</span><span></span></div>')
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
                '<label class="nfc-edit-cell nfc-music-cell"><span class="nfc-mobile-label">'+t('Spotify-Ziel (optional)','Spotify target (optional)')+'</span>'
                '<input type="text" name="nfc_music_'+esc(uid)+'" list="nfc-global-music-targets" maxlength="256" autocomplete="off" aria-label="'+t('Spotify-Gerät für Tag','Spotify device for tag')+' '+esc(uid)+'" value="'+esc(music.get(uid,''))+'" placeholder="'+t('Kein Spotify-Ziel','No Spotify target')+'"></label>'
                '<button type="submit" class="secondary nfc-remove" name="nfc_remove_uid" value="'+esc(uid)+'" formnovalidate onclick="return confirm(&quot;'+t('Diesen NFC-Tag und seine Raumzuordnung entfernen? Nicht gespeicherte andere Änderungen gehen verloren.','Remove this NFC tag and its room assignment? Other unsaved changes will be lost.')+'&quot;)">'+t('Entfernen','Remove')+'</button>'+(speaker_field(uid,audio.get(uid,'')) if show_audio else '')+'</div>')
    if not rooms:
        out += '<p class="hint">'+t('Für die Zuordnung zuerst Räume unter Geräte → Tufty → Room Control anlegen.', 'Create rooms under Devices → Tufty → Room Control before assigning them.')+'</p>'
    # Manual registration is an exception, not the primary setup workflow.
    out += ('<details class="nfc-add"><summary>'+t('Tag manuell hinzufügen','Add a tag manually')+'</summary>'
            '<div class="nfc-add-grid"><label>UID<input name="nfc_new_uid" autocomplete="off" placeholder="04AABBCCDD1122"></label>'
            '<label>'+t('Name','Name')+'<input name="nfc_new_name" maxlength="64" placeholder="'+t('Tag benennen','Name tag')+'"></label>'
            '<label>'+t('Raum','Room')+'<select name="nfc_new_room"><option value="">'+t('Kein Raum','No room')+'</option>'+room_options+'</select></label>'
            '<label>'+t('Spotify-Ziel (optional)','Spotify target (optional)')+'<input name="nfc_new_music" list="nfc-global-music-targets" maxlength="256" placeholder="'+t('Kein Spotify-Ziel','No Spotify target')+'"></label>'+(speaker_field(None) if show_audio else '')+'</div></details>')
    # Device suggestions are shared; selected values belong to individual tags.
    suggestions=set(music.values())
    for device in devices.values():
        suggestions.update(str(v).strip() for v in (device.get('docks') or {}).values() if isinstance(v,str) and v.strip())
    out += '<datalist id="nfc-global-music-targets">'+''.join('<option value="'+esc(v)+'"></option>' for v in sorted(suggestions,key=str.casefold))+'</datalist>'
    out += '<div class="bw-actions nfc-save"><button type="submit">'+t('NFC-Zuordnungen speichern','Save NFC assignments')+'</button></div></form>'
    return out+'</section>'+STYLE


STYLE = """<style>
.nfc-master-section .nfc-latest{display:flex;align-items:baseline;gap:8px 14px;flex-wrap:wrap;border-left:3px solid var(--ink);background:var(--bg,#f7f7f3);padding:10px 12px;margin:12px 0 18px;font-size:.81rem}
.nfc-master-section .nfc-latest span{color:var(--muted)}
.nfc-master-section .nfc-latest small{color:var(--muted);overflow-wrap:anywhere}
.nfc-table-header,.nfc-master-row{display:grid;grid-template-columns:minmax(115px,.95fr) minmax(125px,1.1fr) minmax(125px,1.05fr) minmax(145px,1.1fr) auto;gap:10px;align-items:center}
.nfc-table-header{font-size:.72rem;color:var(--muted);padding:4px 0 7px;border-bottom:1px solid var(--line)}
.nfc-master-row{padding:10px 0;border-bottom:1px solid var(--line)}
.nfc-tag-cell{min-width:0;display:flex;align-items:center}
.nfc-tag-cell code{font-size:.76rem;color:var(--ink);overflow-wrap:anywhere}
.nfc-master-row label{min-width:0;margin:0!important;display:block!important}
.nfc-master-row input,.nfc-master-row select,.nfc-add-grid input,.nfc-add-grid select{width:100%!important;min-width:0!important;max-width:none!important;box-sizing:border-box}
.nfc-master-row input,.nfc-master-row select{margin:0!important}
.nfc-master-row .nfc-remove{margin:0!important;white-space:nowrap}
.nfc-master-row .nfc-speaker-cell{grid-column:2/5;display:grid!important;grid-template-columns: minmax(110px,auto) minmax(0,1fr);align-items:center;gap:8px;font-size:.75rem;color:var(--muted)}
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

@media(max-width:720px){.nfc-table-header{display:none}.nfc-master-row{grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-areas:"tag remove" "name room" "music music";gap:8px 10px}.nfc-tag-cell{grid-area:tag}.nfc-name-cell{grid-area:name}.nfc-room-cell{grid-area:room}.nfc-music-cell{grid-area:music}.nfc-mobile-label{display:block;font-size:.73rem;color:var(--muted);margin:0 0 4px}.nfc-master-row .nfc-remove{grid-area:remove;justify-self:end}.nfc-add-grid{grid-template-columns:1fr}.nfc-master-row .nfc-speaker-cell{grid-column:1/-1;grid-template-columns:1fr;gap:4px}}
</style>"""
