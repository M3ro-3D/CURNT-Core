"""SILK device-specific Room Control editor. Never renders the central room editor."""
from html import escape
from curnt.services import badgeware, room_control as rc
from curnt.web_help import help_trigger
from curnt.web_loading import render_flash_message


def esc(value):
    return escape(str(value), quote=True)


CSS = """<style>
.device-room{--dr-line:var(--line,#cfcfc6);--dr-muted:var(--muted,#66665f);max-width:100%;font-size:14px;line-height:1.45}
.device-room .dr-title{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:0 0 16px}
.device-room .dr-title h3{margin:0!important;font-size:1.08rem!important;width:auto!important}
.device-room .dr-title .context-help-row{margin:0!important;width:auto!important}
.device-room .dr-layout{max-width:880px;display:grid;gap:24px}
.device-room .dr-panel{min-width:0;border-top:1px solid var(--dr-line);padding-top:14px}
.device-room .dr-panel h4{font-size:15px!important;margin:0 0 4px!important;font-weight:650}
.device-room .dr-note{font-size:13px;color:var(--dr-muted);margin:3px 0 12px!important;max-width:68ch}
.device-room form{margin:0!important;padding:0!important;min-width:0}
.device-room label{margin:0!important;font-size:14px!important;font-weight:400}
.device-room input[type=checkbox],.device-room input[type=radio]{width:17px!important;height:17px;margin:0!important;accent-color:#393934;flex:none}
.device-room .dr-row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid var(--dr-line);min-height:32px}
.device-room .dr-row>span{min-width:0;overflow-wrap:anywhere}
.device-room .dr-row select{width:auto!important;max-width:100%;min-width:96px;margin:0!important;min-height:32px;font-size:13px}
.device-room .dr-actions{display:flex;justify-content:flex-end;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 0 0}
.device-room button{width:auto!important;margin:0!important;min-height:32px;font-size:13px!important;padding:6px 12px!important}
.device-room .dr-rooms{display:grid;gap:8px}
.device-room .dr-room{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:8px}
.device-room .dr-room details{min-width:0;border:1px solid var(--dr-line)!important;border-radius:4px;padding:0!important;margin:0!important;background:transparent!important;overflow:hidden}
.device-room .dr-room details[open]{border-color:#929289!important}
.device-room .dr-room summary{display:flex;align-items:center;justify-content:space-between;gap:10px;cursor:pointer;list-style:none;padding:12px 14px!important;margin:0!important;min-width:0}
.device-room .dr-room summary::-webkit-details-marker{display:none}
.device-room .dr-room summary::after{content:'›';font-size:20px;line-height:1;color:var(--dr-muted);margin-left:2px;flex:none;transition:transform .15s}
.device-room .dr-room details[open]>summary::after{transform:rotate(90deg)}
.device-room .dr-room summary strong{font-size:14px;overflow-wrap:anywhere;flex:1}
.device-room .dr-meta{font-size:12px;font-weight:400;text-align:right;color:var(--dr-muted);max-width:60%;overflow-wrap:anywhere}
.device-room .dr-edit{padding:0 14px 14px}
.device-room .dr-edit .dr-row:first-of-type{border-top:1px solid var(--dr-line)}
.device-room fieldset{margin:14px 0 0!important;padding:0!important;border:0!important;min-width:0}
.device-room legend{font-weight:600;font-size:13px;padding:0 0 8px}
.device-room .dr-mode{display:flex;align-items:flex-start;gap:9px;padding:7px 8px;border:1px solid var(--dr-line);border-radius:3px;margin:0 0 6px!important}
.device-room .dr-mode:has(input:checked){border-color:#77776f;background:rgba(127,127,118,.08)}
.device-room .dr-mode small{display:block;color:var(--dr-muted);font-size:12px;margin-top:3px}
.device-room .dr-controls{border-left:2px solid var(--dr-line);padding-left:12px;margin:8px 0}
.device-room fieldset:not(:has(input[value=custom]:checked)) .dr-controls{display:none}
.device-room .dr-category{font-size:12px;color:var(--dr-muted);font-weight:600;margin:9px 0 3px}
.device-room .dr-choice{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:7px 8px;min-height:30px}
.device-room .dr-choice span{overflow-wrap:anywhere;min-width:0}
.device-room .dr-choice:nth-of-type(even){background:rgba(127,127,118,.07)}
.device-room .dr-move{display:flex;gap:4px;padding-top:5px!important}
.device-room .dr-move button{padding:4px 8px!important;min-width:32px}
.device-room .dr-move button:disabled{opacity:.35}
.device-room .dr-link{display:inline-block;font-size:13px}
@media(max-width:520px){.device-room .dr-layout{gap:18px}.device-room .dr-room summary{padding:10px!important;gap:6px}.device-room .dr-edit{padding:0 10px 10px}.device-room .dr-meta{font-size:11px}.device-room .dr-room{gap:4px}.device-room .dr-move{flex-direction:column}.device-room .dr-move button{min-width:28px;min-height:28px;padding:2px 6px!important}.device-room .dr-row{flex-wrap:wrap}}
</style>"""


def body(path, key, csrf, language='de', message='', *, ha_states=(), document=None, **_):
    t = lambda de, en: en if language == 'en' else de
    doc = badgeware.load(path) if document is None else document
    item = doc if key == 'legacy' else badgeware.entries(doc)[key]
    hardware = badgeware.hardware_type(item)
    tufty = hardware == 'tufty'
    registry = rc.rooms(doc)
    allowed = set(rc.allowed_room_ids(doc, key))
    order = rc.ordered_room_ids(registry, item.get('room_order', []))
    controls = rc.catalog(ha_states)
    kinds = dict(zip(rc.KINDS, [t('Heizung / Klima','Heating / AC'),t('Licht','Lighting'),t('Rollläden','Blinds'),t('Ventilatoren','Fans'),t('Luftfeuchte','Humidity'),t('Steckdosen','Switches'),t('Szenen / Skripte','Scenes / scripts')]))
    hidden = f'<input type="hidden" name="csrf_token" value="{esc(csrf)}"><input type="hidden" name="badgeware_id" value="{esc(key)}">'
    def form(action, rid='', cls=''):
        return f'<form class="{cls}" method="post" action="/multi/badgeware/application">{hidden}<input type="hidden" name="room_settings" value="{action}"><input type="hidden" name="room_id" value="{esc(rid)}">'
    def checkbox(name, value, checked):
        return f'<input type="checkbox" name="{name}" value="{esc(value)}"'+(' checked' if checked else '')+'>'
    def row(label, control):
        return '<label class="dr-row"><span>'+label+'</span>'+control+'</label>'
    def save(label):
        return '<div class="dr-actions"><button type="submit">'+label+'</button></div></form>'
    topic = 'device-room-scope'
    out = CSS+'<section class="page-section page-active page-first device-room"><div class="dr-title"><h3>ROOM CONTROL</h3>'+help_trigger(topic,t('Hilfe','Help'))+'</div>'
    if message: out += render_flash_message(message)
    out += '<div class="dr-layout"><section class="dr-panel"><h4>'+t('Anwendung','Application')+'</h4>'+form('settings')
    out += row(t('Room Control aktivieren','Enable Room Control'),checkbox('room_enabled','1',item.get('room_enabled')))
    if tufty:
        idle=item.get('room_idle_seconds',180)
        values=(0,60,120,180,300,600,900)
        if idle not in values: idle=180
        options=''.join(f'<option value="{n}"'+(' selected' if n==idle else '')+'>'+ (t('Nie','Never') if not n else f'{n//60} min')+'</option>' for n in values)
        out+=row(t('Display ausschalten nach','Turn display off after'),'<select name="room_idle_seconds">'+options+'</select>')
        out+=row(t('Display bei USB-Strom eingeschaltet lassen','Keep display on with USB power'),checkbox('room_keep_awake_charging','1',item.get('room_keep_awake_charging',True)))
        out+=row(t('Passive NFC-Docks (alle 5 s)','Passive NFC docks (every 5 s)'),checkbox('room_passive_docks','1',item.get('room_passive_docks',False)))
    out+=save(t('Einstellungen speichern','Save settings'))+'</section>'
    out+='<section class="dr-panel"><h4>'+t('Räume & Bedienumfang','Rooms & controls')+'</h4><p class="dr-note">'+t('Raumfunktionen werden zentral eingerichtet. Wähle hier nur, was auf diesem Gerät bedienbar sein soll.','Room controls are configured centrally. Choose only which controls are available on this device.')+'</p>'
    if not tufty:
        out+='<p class="dr-note"><a class="dr-link" href="/?page=device&amp;device=badgeware-'+esc(key)+'">'+t('Standardraum und Raumfreigaben ändern','Change default room and room access')+'</a></p>'
    out+='<div class="dr-rooms">'
    visible_order=order if tufty else [rid for rid in order if rid in allowed]
    overrides=item.get('room_control_overrides',{})
    if not isinstance(overrides,dict): overrides={}
    default=badgeware.resolved_fixed_room(doc,key) if not tufty else ''
    for i,rid in enumerate(visible_order):
        room=registry[rid]
        pairs=rc.control_pairs(room)
        selected=set(k+'|'+e for k,e in rc.control_pairs(rc.effective_room(room,item,rid)))
        custom=rid in overrides
        from curnt.services import room_ambient
        from pathlib import Path
        ambient=room_ambient.device(Path(path).parent,rid)
        if ambient:
            pairs.append(('switch',room_ambient.ENTITY))
            if not custom or room_ambient.PAIR in overrides.get(rid,[]):
                selected.add(room_ambient.PAIR)
        summary=t('Nicht freigegeben','Not available') if rid not in allowed else (t('Standardraum','Default room')+' · ' if rid==default else '')+(f'{len(selected)}/{len(pairs)} '+t('Bedienelemente','controls') if pairs else t('Keine Raumfunktionen','No room controls'))+(' · '+t('Angepasst','Custom') if custom else '')
        out+='<div class="dr-room" data-room-id="'+esc(rid)+'"><details id="device-room-'+esc(rid)+'"><summary><strong>'+esc(room['name'])+'</strong><span class="dr-meta">'+summary+'</span></summary><div class="dr-edit">'+form('room_scope',rid)
        if tufty:
            out+='<input type="hidden" name="room_access_present" value="1">'+row(t('Auf diesem Tufty verfügbar','Available on this Tufty'),checkbox('room_assigned','1',rid in allowed))
        out+='<input type="hidden" name="room_revision" value="'+rc.control_revision(room)+'"><fieldset><legend>'+t('Bedienumfang','Controls')+'</legend>'
        for value,title,note in [('inherit',t('Alle Funktionen aus Mein Zuhause → Räume','All controls from My home → Rooms'),t('Neue Funktionen aus der zentralen Raumkonfiguration erscheinen automatisch.','New room controls appear automatically.')),('custom',t('Nur ausgewählte Funktionen auf diesem Gerät','Selected controls on this device'),t('Neue Raumfunktionen müssen einzeln ausgewählt werden.','New room controls must be selected individually.'))]:
            out+='<label class="dr-mode"><input type="radio" name="room_scope" value="'+value+'"'+(' checked' if custom==(value=='custom') else '')+'><span>'+title+'<small>'+note+'</small></span></label>'
        out+='<div class="dr-controls">'
        if not pairs:
            out+='<p class="dr-note">'+t('Noch keine Raumfunktionen eingerichtet.','No controls configured for this room yet.')+'</p>'
        previous=None
        for kind,eid in pairs:
            if kind!=previous:
                out+='<div class="dr-category">'+kinds[kind]+'</div>';previous=kind
            name=(ambient['name_en'] if language=='en' else ambient['name']) if ambient and eid==ambient['id'] else (controls.get(eid,{}).get('name') or eid)
            out+='<label class="dr-choice"><span title="'+esc(eid)+'">'+esc(name)+'</span>'+checkbox('room_visible',kind+'|'+eid,kind+'|'+eid in selected)+'</label>'
        out+='<p class="dr-note">'+t('Raumwerte bleiben unverändert. Gruppen steuern weiterhin alle zugehörigen Komponenten.','Room readings are unchanged. Groups still control all of their members.')+'</p></div></fieldset>'
        out+=save(t('Raum speichern','Save room'))+'</div></details>'
        if tufty:
            out+=form('move_room',rid,'dr-move')
            for direction, label, off in [('up',t('Nach oben','Move up'),i==0),('down',t('Nach unten','Move down'),i==len(visible_order)-1)]:
                out+='<button type="submit" class="secondary" name="direction" value="'+direction+'" aria-label="'+label+'" title="'+label+'"'+(' disabled' if off else '')+'>'+('↑' if direction=='up' else '↓')+'</button>'
            out+='</form>'
        out+='</div>'
    if not visible_order:
        out+='<p class="dr-note">'+(t('Noch keine Räume angelegt.','No rooms configured yet.') if not registry else t('Diesem Gerät sind noch keine Räume zugeordnet.','No rooms assigned to this device yet.'))+'</p>'
    out+='</div><div class="dr-actions"><a class="dr-link" href="/?page=rooms">'+t('Räume zentral verwalten','Manage rooms centrally')+'</a></div></section></div></section>'
    return out
