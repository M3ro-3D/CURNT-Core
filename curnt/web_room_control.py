'Compact responsive room settings: progressive entity lists and client-only Tufty preview.'
from curnt.web_loading import render_flash_message
from html import escape
import json
from curnt.web_help import help_trigger
from curnt.services import badgeware, room_control as rc


from curnt.web_silk_workspace import icon as silk_icon,trigger as silk_trigger,dialog as silk_dialog,field_search

def esc(x):
    return escape(str(x), quote=True)


def body(path, key, csrf, language='de', message='', *, ha_states=(), ha_areas=None, global_room_extra=None, device_only=False, document=None):
    if device_only and key is not None:
        from curnt.web_device_room import body as device_body
        return device_body(path,key,csrf,language,message,ha_states=ha_states,document=document)
    en = language == 'en'
    t = lambda de, eng: eng if en else de
    names = dict(zip(rc.KINDS, [t('Heizung / Klima','Heating / AC'),t('Licht','Light'),t('Rollladen','Cover'),t('Ventilator','Fan'),t('Luftfeuchte','Humidifier'),t('Steckdosen','Switches'),t('Szenen / Skripte','Scenes / scripts')]))
    icons = {'climate':'','light':'☀','cover':'▤','fan':'✣','humidifier':'◉','switch':'◫','scene':'✦'}
    preview_names = {**names, 'climate':t('Heizung','Heating')}
    doc = badgeware.load(path) if document is None else document
    global_scope = key is None
    item = {} if global_scope else doc if key=='legacy' else badgeware.entries(doc)[key]
    is_android = badgeware.hardware_type(item) == 'android'
    is_presto = badgeware.hardware_type(item) in ('presto','android')
    registry = rc.rooms(doc)
    rooms = {rid: registry[rid] for rid in rc.ordered_room_ids(registry,item.get('room_order',[]))}
    states = {s['entity_id']:s for s in ha_states if isinstance(s,dict) and isinstance(s.get('entity_id'),str)}
    entities = rc.catalog(ha_states)
    temp_candidates = {e['entity_id']:{'name':str((e.get('attributes') or {}).get('friendly_name') or e['entity_id']),'area':str((e.get('_curnt') or {}).get('area_id') or '')} for e in ha_states if isinstance(e,dict) and rc.temperature_sensor(e.get('entity_id'),e)}
    humidity_candidates = {e['entity_id']:{'name':str((e.get('attributes') or {}).get('friendly_name') or e['entity_id']),'area':str((e.get('_curnt') or {}).get('area_id') or '')} for e in ha_states if isinstance(e,dict) and rc.humidity_sensor(e.get('entity_id'),e)}
    hidden = '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="badgeware_id" value="'+esc(key)+'">'
    def speaker_summary(rid):
        sid=(doc.get('room_speaker_ids') or {}).get(rid)
        return esc((doc.get('logical_speakers') or {}).get(sid,{}).get('name')) if sid and sid in (doc.get('logical_speakers') or {}) else t('Kein Lautsprecher','No speaker')
    if global_scope:
        hidden = '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="return_page" value="rooms">'
    def form(action,rid=''):
        cls=' class="rc-room-switch-form"' if action=='assignment' else ''
        return '<form'+cls+' method="post" action="'+('/system/rooms' if global_scope else '/multi/badgeware/application')+'">'+hidden+'<input type="hidden" name="room_settings" value="'+action+'"><input type="hidden" name="room_id" value="'+esc(rid)+'">'
    if ha_areas is None:
        from curnt.web_setup_cache import load_ha_area_cache
        ha_areas = load_ha_area_cache()
    areas = {**{v['area']:v.get('area_name') or v['area'] for v in entities.values() if v['area']}, **ha_areas}
    def light_palette(value):
        return ''.join('<option value="'+hexcode+'"'+(' selected' if hexcode==value else '')+'>'+esc(label_en if en else label_de)+'</option>'
                       for hexcode,label_de,label_en in rc.LIGHT_COLORS)
    def light_picker(value, field, extra=False):
        label = t('Kennfarbe', 'Identifier colour')
        return ('<span class="rc-color-dot" aria-hidden="true" style="background:'+esc(value)+'"></span>'
                '<select class="rc-light-color'+(' rc-extra-color' if extra else ' rc-main-color')+'"'
                ' name="'+esc(field)+'" aria-label="'+label+'">'+light_palette(value)+'</select>')
    def area_select(a):
        opts=dict(areas)
        if a and a not in opts: opts[a]=a
        return '<select class="rc-area" name="room_area" aria-label="'+t('Raum aus Home Assistant','Home Assistant room')+'"><option value="">'+t('Eigenen Raum anlegen','Create manual room')+'</option>'+''.join('<option value="'+esc(k)+'"'+(' selected' if k==a else '')+'>'+esc(v)+'</option>' for k,v in sorted(opts.items(),key=lambda kv:kv[1].casefold()))+'</select>'
    css=r'''<style>
.rc-rooms{font-size:14px}.rc-rooms h3{margin:0 0 8px!important}.rc-rooms h4{margin:8px 0 4px!important}.rc-rooms p{margin:5px 0!important}.rc-room{border:1px solid var(--line,#777);border-radius:7px;margin:6px 0!important;padding:7px 9px!important;max-width:880px}.rc-room>summary{cursor:pointer;font-weight:600;padding:4px 0!important;line-height:1.25}.rc-room-add .rc-manual-name[hidden]{display:none!important}.rc-rooms form{margin:0!important;padding:0!important}.rc-rooms button{width:auto!important;min-height:30px!important;margin:0!important;padding:5px 9px!important;font-size:13px!important}.rc-rooms input:not([type=checkbox]),.rc-rooms select{box-sizing:border-box;min-width:0;max-width:100%;height:31px!important;min-height:31px!important;margin:0!important;padding:4px 7px!important;font-size:13px!important}.rc-rooms input[type=checkbox]{width:auto!important;margin:0!important;flex:none}.rc-flex{display:flex;flex-wrap:wrap;align-items:center;gap:7px}.rc-flex label{margin:0!important;display:flex;align-items:center;gap:5px}.rc-identity{margin:5px 0 8px}.rc-identity input,.rc-identity select{width:auto;flex:1 1 140px;max-width:250px}.rc-note{font-size:12px!important;opacity:.8}.rc-categories{display:flex;flex-direction:column;gap:2px}.rc-row{display:grid;grid-template-columns:28px minmax(110px,155px) minmax(135px,1fr) 62px;align-items:center;gap:6px;padding:3px 4px;border-bottom:1px solid #8883;border-radius:3px;min-height:34px}.rc-row.rc-dragging{opacity:.4}.rc-row.rc-drop{outline:2px solid #6eaeff}.rc-row label{margin:0!important;display:flex;align-items:center;gap:6px;line-height:1.15;font-size:13px}.rc-main{width:100%!important;grid-column:3;grid-row:1}.rc-row>label{grid-column:2;grid-row:1}.rc-row>.rc-drag{grid-column:1;grid-row:1}.rc-drag{cursor:grab;user-select:none;touch-action:none;text-align:center;opacity:.8;font-size:20px}.rc-drag[aria-disabled=true]{opacity:.25;cursor:default}.rc-row details{grid-column:4;grid-row:1;margin:0!important;border:0!important;padding:0!important;background:none!important}.rc-row details[open]{grid-column:1/-1;grid-row:2;padding:5px 6px!important}.rc-row details summary{white-space:nowrap;font-size:12px;cursor:pointer}.rc-row:not(:has(input[name^=enable_]:checked)) .rc-main,.rc-row:not(:has(input[name^=enable_]:checked)) .rc-drag,.rc-row:not(:has(input[name^=enable_]:checked)) details{display:none}.rc-extra{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));max-height:175px;overflow:auto;gap:5px;padding:6px 0}.rc-extra label{font-size:12px}.rc-extra label[hidden]{display:none!important}.rc-row:not(:has(input[name^=enable_]:checked)) .rc-order{display:none!important}.rc-nfc{margin:8px 0!important}.rc-nfc textarea{width:100%;max-width:320px}.rc-actions{display:flex;gap:9px;align-items:center;margin:6px 0}.rc-edit-and-preview{display:grid;grid-template-columns:minmax(320px,1fr) 320px;gap:14px;align-items:start}.rc-tu-block{position:sticky;top:12px}.rc-tu-label{font-size:12px;opacity:.8;margin-bottom:5px}.rc-tu-screen{background:#111;color:#f1f1f1;width:320px;height:240px;border:2px solid #444;border-radius:5px;box-sizing:border-box;display:flex;flex-direction:column;overflow:hidden;padding:8px;font-family:system-ui,Arial,sans-serif}.rc-tu-head{height:22px;border-bottom:1px solid #555;font-size:11px;font-weight:600;display:flex;justify-content:space-between}.rc-tu-name{text-align:center;font-weight:600;font-size:16px;height:28px;padding-top:4px;box-sizing:border-box}.rc-tu-room-status{height:18px;font-size:11px;color:#bebebe;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.rc-room-sensors{display:flex;align-items:center;flex-wrap:wrap;gap:6px 12px;margin:4px 0 7px}.rc-room-sensors label{display:flex;align-items:center;gap:5px;font-size:12px;min-width:0}.rc-room-sensors select{max-width:220px!important;min-width:95px!important;width:auto!important}.rc-tu-content{flex:1;min-height:0;display:flex;gap:5px}.rc-tu-card{flex:1;min-width:0;border:2px solid #555;background:#222;border-radius:5px;display:flex;flex-direction:column;align-items:center;gap:3px;padding:6px 3px;box-sizing:border-box;overflow:hidden}.rc-tu-card:first-child{border-color:#eea265}.rc-tu-card .ic{font-size:23px;height:30px}.rc-thermo{position:relative;display:inline-block;width:28px;height:30px;flex:none;color:#eea265}.rc-thermo::before{content:"";position:absolute;box-sizing:border-box;left:10px;top:2px;width:8px;height:21px;border:2px solid currentColor;border-radius:6px;background:#222}.rc-thermo::after{content:"";position:absolute;box-sizing:border-box;left:7px;bottom:1px;width:14px;height:14px;border:2px solid #222;border-radius:50%;background:currentColor}.rc-tu-card .nm{font-size:11px;text-align:center;white-space:nowrap;max-width:100%;text-overflow:ellipsis;overflow:hidden}.rc-tu-card .val{font-size:21px;font-weight:600}.rc-tu-card .sub{font-size:10px;color:#aaa;text-align:center;white-space:nowrap;max-width:100%;text-overflow:ellipsis;overflow:hidden}.rc-tu-tabs{display:flex;gap:2px;justify-content:space-around;border-bottom:1px solid #555;height:40px}.rc-tu-tab{min-width:28px;text-align:center;font-size:24px;color:#999}.rc-tu-tab:first-child{color:#eea265}.rc-tu-detail{flex:1;text-align:center;padding:10px 0}.rc-tu-detail strong{font-size:28px;display:block}.rc-tu-foot{margin-top:5px;border-top:1px solid #555;display:flex;justify-content:space-between;font-size:11px;padding-top:4px}.rc-room[data-preview-ready] .rc-tu-block{display:block}.rc-rooms .rc-preview-fallback{font-size:11px;display:flex;flex-wrap:wrap;gap:4px}.rc-preview-fallback[hidden]{display:none!important}.rc-preview-fallback span{padding:2px 5px;border:1px solid #888;border-radius:3px}.rc-settings-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:4px 0}.rc-nfc label{display:block}.rc-delete{margin:6px 0}.rc-delete button{font-size:12px!important}
@media(max-width:840px){.rc-edit-and-preview{grid-template-columns:minmax(0,1fr)}.rc-tu-block{position:static;max-width:100%}.rc-tu-screen{max-width:100%}}@media(max-width:460px){.rc-room{padding:6px!important}.rc-row{grid-template-columns:24px minmax(90px,1fr) minmax(85px,1.15fr) 53px;gap:3px;padding:4px 0}.rc-row label{font-size:12px}.rc-rooms input:not([type=checkbox]),.rc-rooms select{font-size:12px!important;padding:3px!important}.rc-row details[open]{grid-column:1/-1;grid-row:2}.rc-rooms h3{font-size:16px!important}.rc-identity input,.rc-identity select{flex:1 1 112px}.rc-tu-screen{margin:0 auto}.rc-tu-label{text-align:center}}
</style>'''
    css += r'''<style>
.rc-rooms .rc-topline{display:flex;justify-content:flex-start!important;align-items:center;gap:12px;margin-bottom:8px}.rc-rooms .rc-topline h3{margin:0!important;white-space:nowrap!important;width:max-content!important;max-width:none!important;flex:0 0 auto!important}.rc-rooms .rc-topline .context-help-row{flex:0 0 auto!important;margin:0!important}.rc-rooms .rc-room{max-width:none}.rc-rooms .rc-settings-row{border-top:1px solid var(--line,#ccc);border-bottom:1px solid var(--line,#ccc);padding:8px 0;gap:8px 16px}.rc-rooms .rc-settings-row label{margin:0!important;display:flex;align-items:center;gap:6px;font-size:13px}.rc-rooms .rc-settings-row select{width:auto!important}.rc-rooms .rc-identity label{display:flex;flex-wrap:wrap;gap:5px;align-items:center;flex:1 1 180px;font-size:13px;margin:0!important}.rc-rooms .rc-identity label input,.rc-rooms .rc-identity label select{flex:1;max-width:100%;width:auto!important}.rc-rooms .rc-room-sensors label{font-size:13px}.rc-rooms .rc-room>summary .rc-room-summary-meta{font-size:12px;color:var(--muted,#666);font-weight:400;margin-left:8px}.rc-rooms .rc-category-head{display:grid;grid-template-columns: minmax(140px,189px) 1fr;gap:6px;font-size:11px;color:var(--muted,#666);padding:0 0 3px 30px}.rc-rooms .rc-categories{gap:0}.rc-rooms .rc-row{min-height:31px;padding:2px 0}.rc-rooms .rc-row:not(:has(input[name^=enable_]:checked)){min-height:29px}.rc-rooms .rc-actions{justify-content:space-between;margin:7px 0 0}.rc-rooms .rc-room-titleline{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:12px 0 4px}.rc-rooms .rc-room-titleline h4{margin:0!important}.rc-rooms .rc-room-add summary{font-size:13px}.rc-rooms .rc-extra label[hidden]{display:none!important}.rc-rooms .rc-delete{margin:4px 0 0;text-align:right}.rc-rooms .rc-delete button{background:transparent;color:var(--muted,#666);border:none;text-decoration:underline}.rc-rooms .rc-edit-and-preview{grid-template-columns:minmax(0,1fr) minmax(0,320px)}.rc-rooms .rc-tu-screen{max-width:100%}.rc-rooms .rc-row details[open]{grid-column:1/-1;grid-row:2}
@media(max-width:840px){.rc-rooms .rc-edit-and-preview{grid-template-columns:minmax(0,1fr)}.rc-rooms .rc-settings-row{gap:6px 12px}.rc-rooms .rc-tu-block{max-width:320px;margin:4px auto;width:100%}}
@media(max-width:460px){.rc-rooms .rc-row{grid-template-columns:20px minmax(82px,1fr) minmax(70px,1.1fr) 52px;gap:3px}.rc-rooms .rc-row label{font-size:11px}.rc-rooms .rc-category-head{grid-template-columns: minmax(82px,1fr) minmax(70px,1.1fr) 52px;gap:3px;padding-left:23px}.rc-rooms .rc-room-summary-meta{display:inline-block}.rc-rooms .rc-identity label{flex-basis:100%}.rc-rooms .rc-room-sensors{display:grid;grid-template-columns:1fr}.rc-rooms .rc-row details summary{font-size:11px}}
</style>'''
    css += r'''<style>
.rc-rooms .rc-room-shell{position:relative;min-width:0}
.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:102px!important;min-height:28px}
.rc-rooms .rc-room-switch-form{position:absolute;right:15px;top:7px;z-index:2}
.rc-rooms .rc-room-switch{display:flex;align-items:center;gap:9px;margin:0!important;padding:0!important;position:relative;cursor:pointer}
.rc-rooms .rc-room-switch input[type=checkbox]{position:absolute;inset:0;width:100%!important;height:100%!important;opacity:0!important;margin:0!important;cursor:pointer;z-index:1}
.rc-rooms .rc-room-switch .module-switch-label{min-width:29px;text-align:right}
.rc-rooms .rc-room-switch .module-switch-track{flex:none}
.rc-rooms .rc-room-switch:has(input:disabled){opacity:.55;cursor:progress}
.rc-rooms .rc-room-switch-status{position:absolute;right:0;top:28px;font-size:11px;white-space:nowrap;color:var(--muted,#666)}
@media(max-width:460px){.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:92px!important}.rc-rooms .rc-room-switch-form{right:10px;top:7px}.rc-rooms .rc-room-summary-meta{font-size:11px!important}}
</style>'''
    css += r'''<style>
.rc-rooms .rc-row details.rc-extras{grid-column:2/-1;grid-row:2;padding:1px 0 4px!important;margin:0!important;min-width:0}
.rc-rooms .rc-row details.rc-extras[open]{grid-column:2/-1;grid-row:2;padding:3px 0 6px!important}
.rc-rooms .rc-row details.rc-extras>summary{white-space:normal!important;font-size:12px;line-height:1.35;max-width:100%;overflow-wrap:anywhere}
.rc-rooms .rc-row details.rc-extras .rc-extra{max-width:100%;}
.rc-rooms details.rc-nfc{margin:8px 0 4px!important;min-width:0}
.rc-rooms details.rc-nfc>summary{font-size:13px;line-height:1.35;font-weight:600;cursor:pointer;max-width:max-content}
.rc-rooms .rc-nfc-content{display:flex;flex-direction:column;align-items:flex-start;gap:5px;margin:8px 0 0 17px;max-width:min(100%,370px)}
.rc-rooms .rc-nfc-content label{display:block!important;width:auto!important;font-size:13px;line-height:1.25;margin:0!important;padding:0!important}
.rc-rooms .rc-nfc-content textarea{display:block!important;box-sizing:border-box;width:100%!important;max-width:100%!important;min-width:0!important;min-height:62px!important;resize:vertical;margin:0!important;padding:7px 9px!important;font:13px/1.4 ui-monospace,SFMono-Regular,Consolas,monospace}
@media(max-width:460px){.rc-rooms .rc-nfc-content{margin-left:12px;max-width:calc(100% - 12px)}}
</style>'''
    css += r'''<style>
/* Light identifiers are compact, visible and selectable without expanding a separate wizard. */
.rc-rooms .rc-row[data-kind="light"]:not(:has(input[name="enable_light"]:checked)) .rc-light-main-color{display:none!important}
.rc-rooms .rc-row[data-kind="light"] .rc-light-main-color{grid-column:3/-1;grid-row:2;display:flex;align-items:center;gap:7px;min-width:0;padding:1px 0 3px;font-size:12px}
.rc-rooms .rc-row[data-kind="light"] details.rc-extras,.rc-rooms .rc-row[data-kind="light"] details.rc-extras[open]{grid-column:2/-1;grid-row:3;padding:3px 0!important}
.rc-rooms .rc-row[data-kind="light"] details.rc-extras>summary{color:var(--accent,#62aaf0);font-weight:600;cursor:pointer}
.rc-rooms .rc-row[data-kind="light"] .rc-extra{grid-template-columns:1fr;max-height:200px}
.rc-rooms .rc-row[data-kind="light"] .rc-extra label.rc-light-choice{display:grid;grid-template-columns:18px minmax(90px,1fr) auto auto;gap:7px;align-items:center;min-height:30px;margin:0!important}
.rc-rooms .rc-row[data-kind="light"] .rc-extra label.rc-light-choice>span:not(.rc-color-dot){min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.rc-rooms .rc-light-color{width:98px!important;max-width:98px!important;font-size:12px!important;flex:none}
.rc-rooms .rc-color-dot{display:inline-block;flex:none;width:13px;height:13px;border:1px solid #777;border-radius:50%;vertical-align:middle}
.rc-rooms .rc-row[data-kind="light"] .rc-extra label.rc-light-choice:not(:has(input:checked)) .rc-light-color{opacity:.5}
@media(max-width:460px){.rc-rooms .rc-row[data-kind="light"] .rc-light-main-color{grid-column:2/-1;justify-content:flex-end;flex-wrap:wrap}.rc-rooms .rc-row[data-kind="light"] .rc-extra label.rc-light-choice{grid-template-columns:18px minmax(40px,1fr) auto auto;gap:4px}.rc-rooms .rc-light-color{width:80px!important;max-width:80px!important}}
</style>'''
    css += r'''<style>
/* Room ordering is per Tufty; compact touch-sized buttons beside the switch. */
.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:168px!important}
.rc-rooms .rc-room-order-actions{position:absolute;right:112px;top:7px;z-index:3;display:flex;gap:3px}
.rc-rooms .rc-room-order-actions button{width:27px!important;min-width:27px!important;height:28px!important;min-height:28px!important;padding:1px!important;font-size:17px!important;line-height:1!important}
.rc-rooms .rc-room-order-actions button:disabled{opacity:.3}
.rc-rooms .rc-room-order-status{position:absolute;right:110px;top:37px;z-index:4;font-size:11px;color:var(--danger,#d66);pointer-events:none}
@media(max-width:460px){.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:153px!important}.rc-rooms .rc-room-order-actions{right:97px;top:7px}.rc-rooms .rc-room-order-actions button{width:25px!important;min-width:25px!important}}
</style>'''
    css += r'''<style>
/* The direct layout is a self-contained list of category/entity card pairs. */
.rc-rooms .rc-nav-settings{margin:6px 0;padding:7px;border:1px solid var(--line,#777);border-radius:6px}
.rc-rooms .rc-nav-settings>label{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:13px;font-weight:600}
.rc-rooms .rc-nav-mode{width:auto!important;max-width:100%;flex:0 1 230px}
.rc-rooms .rc-nav-custom{padding-top:7px}.rc-rooms .rc-nav-custom[hidden]{display:none!important}
.rc-rooms .rc-room:has(.rc-nav-mode option[value="tiles"]:checked) .rc-category-panel{display:none!important}
.rc-rooms .rc-nav-list{display:flex;flex-direction:column;gap:4px}
.rc-rooms .rc-nav-item{display:grid;grid-template-columns:12px minmax(80px,1fr) minmax(105px,1.6fr) repeat(3,28px);gap:4px;align-items:center;min-height:32px;padding:4px;border:1px solid #8884;border-radius:5px}
.rc-rooms .rc-nav-item .rc-nav-dot{width:11px;height:11px;border-radius:50%;background:#aaa}
.rc-rooms .rc-nav-item .rc-nav-kind,.rc-rooms .rc-nav-item .rc-nav-entity{width:100%!important}
.rc-rooms .rc-nav-item button{min-width:27px!important;min-height:28px!important;padding:2px!important;font-size:15px!important}
.rc-rooms .rc-nav-color-box{grid-column:2/-1;display:flex;align-items:center;gap:8px;font-size:12px}
.rc-rooms .rc-nav-color-box[hidden]{display:none!important}
.rc-rooms .rc-nav-add{margin-top:6px;display:flex;justify-content:flex-start}
.rc-rooms .rc-nav-add button{min-height:30px!important}
.rc-rooms .rc-nav-error{color:var(--danger,#db6666);font-size:12px;min-height:1em;margin-top:4px}
@media(max-width:460px){.rc-rooms .rc-nav-item{grid-template-columns:11px minmax(68px,1fr) minmax(90px,1.35fr) repeat(3,26px);gap:3px;padding:3px}.rc-rooms .rc-nav-item button{min-width:25px!important}}
</style>'''
    css += r'''<style>
/* rc154: passive NFC is a normal device option, not a separate disclosure. */
.rc-rooms .rc-topline .context-help-row{width:auto!important;max-width:max-content!important;flex:0 0 auto!important}
.rc-rooms .rc-settings-row>.rc-passive-docks{margin:0!important;display:flex;align-items:center;gap:6px;max-width:100%}
.rc-rooms .rc-settings-row>button{flex:0 0 auto;align-self:center;margin:0!important}
.rc-rooms .rc-room-sensors{border-top:1px solid var(--line,#ccc);padding-top:8px;margin:9px 0 7px}
.rc-rooms .rc-room-sensors::before{content:attr(data-section-label);font-weight:600;font-size:12px;flex:0 0 100%;margin-bottom:1px}
</style>'''
    css += '<style>.rc-tag-assignments{padding:9px 12px!important}.rc-tag-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid var(--line,#ccc)}.rc-tag-row label{display:grid;gap:2px!important;margin:0!important}.rc-tag-row small{font-size:11px;opacity:.7}.rc-tag-row select{width:100%!important}@media(max-width:460px){.rc-tag-row{grid-template-columns:1fr}}</style>'
    css += r'''<style>
/* One room frame; internal grouping comes from alignment, not nested boxes. */
.rc-rooms .rc-settings-row{border-top:0;border-bottom:0;padding:3px 0;margin:3px 0;gap:5px 10px}
.rc-rooms .rc-room-sensors{border:0!important;padding:0!important;margin:3px 0 5px!important;gap:4px 10px}
.rc-rooms .rc-nav-settings{border:0!important;border-radius:0!important;padding:0!important;margin:4px 0!important;container-type:inline-size}
.rc-rooms .rc-nav-custom{padding-top:4px}
.rc-rooms .rc-nav-list{gap:0}
.rc-rooms .rc-nav-item{border:0!important;border-radius:0!important;border-bottom:1px solid var(--line,#ccc)!important;padding:3px 0!important;gap:3px 4px;min-height:30px}
.rc-rooms .rc-nav-item:last-child{border-bottom:0!important}
.rc-rooms .rc-nav-color-box{grid-column:3/4;grid-row:2;margin:0!important;justify-content:flex-end;gap:4px}
.rc-rooms .rc-nav-color-box>span{display:none}
.rc-rooms .rc-nav-color-box select{width:auto!important;max-width:115px!important;min-height:26px!important;padding:3px 5px!important;margin:0!important;font-size:12px!important}
.rc-rooms .rc-nav-add{margin-top:4px}
.rc-rooms .rc-nav-error:empty{display:none}
@container (min-width:550px){
 .rc-rooms .rc-nav-item{grid-template-columns:12px minmax(96px,1fr) minmax(125px,1.6fr) minmax(82px,100px) repeat(3,28px)}
 .rc-rooms .rc-nav-kind{grid-column:2;grid-row:1}.rc-rooms .rc-nav-entity{grid-column:3;grid-row:1}
 .rc-rooms .rc-nav-color-box{grid-column:4;grid-row:1}.rc-rooms .rc-nav-color-box select{width:100%!important;max-width:100%!important}
 .rc-rooms .rc-nav-up{grid-column:5;grid-row:1}.rc-rooms .rc-nav-down{grid-column:6;grid-row:1}.rc-rooms .rc-nav-remove{grid-column:7;grid-row:1}
}
</style>'''
    out = css+'<section class="page-section page-active page-first rc-rooms" data-functions-label="'+t('Funktionen','functions')+'" data-assigned-label="'+(t('Raumwechsel erlaubt','Room selection allowed') if is_presto else t('Auf diesem Tufty','On this Tufty'))+'" data-unassigned-label="'+t('Nicht zugeordnet','Not assigned')+'" data-switch-error="'+t('Änderung konnte nicht gespeichert werden','Change could not be saved')+'" data-extra-label="'+t('Weitere Einzelgeräte','Additional individual devices')+'" data-selected-label="'+t('ausgewählt','selected')+'" data-tile-invalid-label="'+t('Kachelgerät ist nicht mehr ausgewählt','Tile device is no longer selected')+'" data-tile-empty-label="'+t('Bitte mindestens eine Kachel hinzufügen','Add at least one tile')+'"><div class="rc-topline"><h3>ROOM CONTROL</h3>'+('' if global_scope else help_trigger(('android-room' if is_android else 'presto-room' if is_presto else 'tufty-room'),t('Hilfe','Help')))+'</div>'
    if message: out+=render_flash_message(message)
    idle=item.get('room_idle_seconds',180)
    if idle not in (0,60,120,180,300,600,900):idle=180

    if global_scope:
        out += '<style>.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:12px!important}.rc-rooms .silk-room-extra{padding:10px 0;margin-top:8px;border-top:1px solid var(--line)}.rc-rooms .silk-room-extra label{display:block;margin:5px 0!important}.rc-rooms .silk-room-extra form{padding:8px 0!important}.rc-rooms .silk-room-extra input:not([type=checkbox]),.rc-rooms .silk-room-extra select{width:100%;max-width:360px}.rc-rooms .silk-room-extra summary{cursor:pointer;font-weight:600}</style>'
        out=out.replace('<h3>ROOM CONTROL</h3>', '')
    elif is_presto:
        out += '<style>.rc-rooms .rc-tu-block,.rc-rooms .rc-room-order-actions,.rc-rooms .rc-room-switch-form,.rc-rooms .rc-light-main-color,.rc-rooms .rc-nav-color-box,.rc-rooms .rc-light-choice select,.rc-rooms .rc-room-order-status{display:none!important}.rc-rooms .rc-edit-and-preview,.rc-rooms .rc-editor-grid{grid-template-columns:1fr!important}.rc-rooms .rc-room-shell>.rc-room>summary{padding-right:16px!important}</style>'
        out += form('settings')+'<div class="rc-settings-row"><label class="silk-selection-item"><span>'+t('Anwendung aktivieren','Enable application')+'</span><input type="checkbox" name="room_enabled" value="1"'+(' checked' if item.get('room_enabled') else '')+'></label><button>'+t('Speichern','Save')+'</button></div></form>'
        out += '<p class="rc-note">'+t('Standardraum und weitere freigegebene Räume unter Gerät auswählen. Raumdefinitionen sind gemeinsam.','Select the default room and other allowed rooms under Device. Room definitions are shared.')+' <a href="/?page=device&amp;device=badgeware-'+esc(key)+'">'+t('Raumfreigaben bearbeiten','Edit room access')+'</a></p>'
    else:
        out+=form('settings')+'<div class="rc-settings-row"><label class="silk-selection-item"><span>'+t('Anwendung aktivieren','Enable application')+'</span><input type="checkbox" name="room_enabled" value="1"'+(' checked' if item.get('room_enabled') else '')+'></label><label>'+t('Display aus nach','Display off after')+' <select name="room_idle_seconds">'+''.join('<option value="'+str(n)+'"'+(' selected' if idle==n else '')+'>'+esc(label)+'</option>' for n,label in [(0,t('Nie','Never')),(60,'1 min'),(120,'2 min'),(180,'3 min'),(300,'5 min'),(600,'10 min'),(900,'15 min')])+'</select></label>'
        out+='<label><input type="checkbox" name="room_keep_awake_charging" value="1"'+(' checked' if item.get('room_keep_awake_charging',True) else '')+'>'+t('Display bei USB-Stromversorgung eingeschaltet lassen','Keep display on with USB power')+'</label>'
        out+='<label class="rc-passive-docks" title="'+t('Bei eingeschaltetem Display alle 5 Sekunden nach Tags suchen.','Check for tags every 5 seconds while the display is on.')+'"><input type="checkbox" name="room_passive_docks" value="1"'+(' checked' if item.get('room_passive_docks',False) is True else '')+'>'+t('Passive NFC-Docks (5 s)','Passive NFC docks (5 s)')+'</label><button>'+t('Geräteeinstellungen speichern','Save device settings')+'</button></div></form>'
        # NFC tags and room identities are globally managed in My home -> Rooms.
        # Room Control only owns the room-access/ordering for this Tufty.
        out+='<p class="rc-note">'+t('NFC-Raumzuordnungen zentral verwalten:', 'Manage NFC room assignments centrally:')+' <a href="/?page=rooms#nfc-tags">'+t('Mein Zuhause → Räume → NFC-Tags','My home → Rooms → NFC tags')+'</a></p>'
    if device_only and not is_presto:
        out += '<style>.rc-rooms .rc-room-order-list .rc-room-shell{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:0 8px;align-items:center;border-bottom:1px solid var(--line,#cfcfc6);max-width:760px;padding:2px 0}.rc-rooms .rc-room-order-list .rc-room-shell>.rc-room{display:flex;align-items:center;gap:8px;flex-wrap:wrap;background:transparent!important;border:0!important;margin:0!important;padding:4px 6px!important;min-height:32px!important}.rc-rooms .rc-room-order-list .rc-room-shell>.rc-room strong{font-weight:400;overflow-wrap:anywhere}.rc-rooms .rc-room-order-list .rc-room-summary-meta{font-size:12px!important;font-weight:400!important}.rc-rooms .rc-room-order-list .rc-room-switch-form,.rc-rooms .rc-room-order-list .rc-room-order-actions{position:static!important;margin:0!important;padding:0!important}.rc-rooms .rc-room-order-list .rc-room-order-status{position:static;grid-column:1/-1;white-space:normal}.rc-rooms .rc-room-order-list .rc-room-order-status:empty{display:none}.rc-rooms .rc-room-order-list .rc-room-switch-status{position:static;display:block;white-space:normal;max-width:120px}.rc-rooms .rc-room-order-list .rc-room-switch-status:empty{display:none}</style>'
    if is_presto or device_only:
        out+='<p class="rc-note"><a href="/?page=rooms">'+t('Mein Zuhause → Räume','My home → Rooms')+'</a></p>'
    if device_only and is_presto:
        return out+'</section>'
    if not entities and not device_only:out+='<p class="hint">'+t('Räume kannst du auch ohne Home Assistant anlegen. Für Heizung, Licht und Sensoren zuerst Home Assistant verbinden und dessen Geräte einlesen.','You can create rooms without Home Assistant. For heating, lights and sensors, first connect Home Assistant and load its devices.')+' <a href="/?page=integrations#ha-integration">'+t('Home Assistant einrichten / prüfen','Set up / check Home Assistant')+'</a></p>'
    if global_scope and not rooms:out+='<p class="hint">'+t('Noch keine Räume eingerichtet. Lege deinen ersten Raum über „Raum hinzufügen“ an. Musik und Gong kannst du danach zuordnen.','No rooms set up yet. Use “Add room” to create your first room. You can then assign music and chime outputs.')+'</p>'
    if global_scope:
        out+='<div class="silk-workspace"><div class="silk-workspace-header"><h2>'+t('Meine Räume','My rooms')+'</h2><div class="silk-toolbar">'+field_search('silk-room-list',t('Räume filtern','Filter rooms'))+(silk_trigger('silk-import-areas',t('HA-Räume übernehmen','Import HA rooms'),'add') if rc.importable_areas(doc,areas) else '')+silk_trigger('silk-add-room-dialog',t('Raum hinzufügen','Add room'),'add',True)+'</div></div>'
        add='<details open class="rc-room rc-room-add" id="silk-add-room"><summary>'+t('Raum hinzufügen','Add room')+'</summary>'+form('add')+'<div class="rc-flex rc-identity"><label>'+t('Home Assistant','Home Assistant')+area_select('')+'</label><label>'+t('Eigener Raumname','Manual room name')+'<input class="rc-manual-name" name="room_name" placeholder="'+t('z. B. Küche','e.g. Kitchen')+'" maxlength="64"></label></div><p class="rc-note rc-area-status" role="status"></p><div class="rc-actions"><button type="button" class="silk-action" data-silk-close>'+t('Abbrechen','Cancel')+'</button><button>'+t('Hinzufügen','Add')+'</button></div></form></details>'
        out+=silk_dialog('silk-add-room-dialog',t('Raum hinzufügen','Add room'),add,language)
        importable=rc.importable_areas(doc,areas)
        if importable:
            import_form=form('import')+'<p class="hint">'+t('Wähle die Räume aus. Geräte und Freigaben werden anschließend zugeordnet.','Select rooms. Devices and access can be assigned afterwards.')+'</p>'
            import_form+=''.join('<label class="silk-selection-item"><span>'+esc(name)+'</span><input type="checkbox" name="area_ids" value="'+esc(aid)+'"></label>' for aid,name in sorted(importable.items(),key=lambda x:x[1].casefold()))
            import_form+='<div class="rc-actions"><button type="submit">'+t('Räume übernehmen','Import rooms')+'</button></div></form>'
            out+=silk_dialog('silk-import-areas',t('Home Assistant-Räume übernehmen','Import Home Assistant rooms'),import_form,language)

        out+='<div class="rc-global-room-list silk-card-grid" id="silk-room-list">'
    else:
        out+='<div class="rc-room-titleline"><h4>'+t('Räume','Rooms')+'</h4><span class="rc-note">'+('' if is_presto or global_scope else t('Mit ↑ / ↓ für diesen Tufty sortieren','Sort for this Tufty with ↑ / ↓'))+'</span></div>'+('' if device_only else '<details class="rc-room rc-room-add" id="silk-add-room"><summary>+ '+t('Raum hinzufügen','Add room')+'</summary>'+form('add')+'<div class="rc-flex rc-identity">'+area_select('')+'<input class="rc-manual-name" name="room_name" aria-label="'+t('Eigener Raumname','Manual room name')+'" placeholder="'+t('Eigener Raumname','Manual room name')+'" maxlength="64">'+'<button>'+t('Hinzufügen','Add')+'</button></div><p class="rc-note rc-area-status" role="status"></p></form></details>')
        out+='<div class="'+('rc-global-room-list' if global_scope else 'rc-room-order-list')+'">'
    granted_rooms = badgeware.presto_room_choices(doc,key) if is_presto and rooms else item.get('room_access',[])
    default_room = badgeware.resolved_fixed_room(doc,key) if is_presto and rooms else ''
    for rid,r in rooms.items():
        cats={c['kind']:c for c in r['categories']};order=list(cats)+[k for k in rc.KINDS if k not in cats]
        granted=rid in granted_rooms
        if device_only:
            out+='<div class="rc-room-shell" data-room-id="'+esc(rid)+'"><div class="rc-room"><strong>'+esc(r['name'])+'</strong><span class="rc-room-summary-meta">'+str(len(cats))+' '+t('Funktionen','functions')+' · '+(t('Auf diesem Tufty','On this Tufty') if granted else t('Nicht zugeordnet','Not assigned'))+'</span></div>'
        elif global_scope:
            ident='room-'+rid
            label=', '.join(names[k] for k in cats) or t('Keine Raumgeräte','No room devices')
            from curnt.services import av
            remotes=[item['name'] for key,item in badgeware.entries(doc).items() if badgeware.resolved_fixed_room(doc,key)==rid]
            sensors=sum(bool(r.get(k)) for k in ('temperature_sensor','humidity_sensor'))
            av_count=len(av.activities(doc,rid))
            additional='<dt>'+t('Fernbedienungen (Standardraum)','Remotes (default room)')+'</dt><dd>'+esc(', '.join(remotes) or '–')+'</dd><dt>'+t('Raumwerte','Room readings')+'</dt><dd>'+str(sensors)+'</dd><dt>AV</dt><dd>'+str(av_count)+' '+(t('Aktivität','activity') if av_count==1 else t('Aktivitäten','activities'))+'</dd>'
            out+='<article class="silk-card" data-silk-card="'+esc(r['name']+' '+label)+'"><div class="silk-card-head">'+silk_icon('room')+'<div class="silk-card-title">'+esc(r['name'])+'</div></div><dl class="silk-card-data"><dt>'+t('Lautsprecher','Speaker')+'</dt><dd>'+speaker_summary(rid)+'</dd><dt>'+t('Bedienung','Controls')+'</dt><dd>'+esc(label)+'</dd>'+additional+'</dl><div class="silk-card-actions">'+silk_trigger(ident,t('Bearbeiten','Edit'))+'</div></article>'
            dialog_start=len(out)
            fields,legacy=global_room_extra(rid) if global_room_extra is not None else ('','')
            out+='<div class="rc-room-shell" data-room-id="'+esc(rid)+'"><details class="rc-room rc-existing-room" open><summary>'+esc(r['name'])+'</summary>'+form('save',rid)+'<div class="rc-flex rc-identity"><label>'+t('Raumname','Room name')+'<input name="room_name" value="'+esc(r['name'])+'" required maxlength="64"></label><label>'+t('Raum aus Home Assistant','Home Assistant room')+area_select(r.get('area',''))+'</label></div>'+fields
            out+='<h4 class="silk-section-title">'+t('Raumsteuerung','Room controls')+'</h4>'
        else:
            out+='<div class="rc-room-shell" data-room-id="'+esc(rid)+'" data-assigned-label="'+esc(t('Standardraum','Default room') if is_presto and rid==default_room else t('Raumwechsel erlaubt','Room selection allowed') if is_presto else t('Auf diesem Tufty','On this Tufty'))+'"><details class="rc-room rc-existing-room" name="rc-room-editor"'+(' open' if len(rooms)==1 else '')+'><summary>'+esc(r['name'])+'<span class="rc-room-summary-meta">'+str(len(cats))+' '+t('Funktionen','functions')+' · '+(((t('Standardraum','Default room') if rid==default_room else t('Raumwechsel erlaubt','Room selection allowed')) if is_presto else t('Auf diesem Tufty','On this Tufty')) if granted else t('Nicht zugeordnet','Not assigned'))+'</span></summary>'+form('save',rid)+'<div class="rc-flex rc-identity"><label>'+t('Raumname','Room name')+'<input name="room_name" value="'+esc(r['name'])+'" required maxlength="64"></label><label>'+t('Raum aus Home Assistant','Home Assistant room')+area_select(r.get('area',''))+'</label></div>'
        if not device_only:
            # Separate read-only sensors describe the room, not the heating control.
            def sensor_dropdown(kind, old_id, candidates, name, default_text):
                options=dict(candidates)
                if kind=='humidity':options['thermostat']={'name':t('Vom Thermostat','From thermostat'),'area':r.get('area','')}
                if old_id and old_id not in options:options[old_id]={'name':old_id,'area':''}
                candidates_order=sorted(options,key=lambda eid:(not bool(r.get('area') and options[eid]['area']==r['area']),options[eid]['name'].casefold()))
                return '<label>'+name+' <select class="rc-room-'+kind+'" name="room_'+kind+'_sensor"><option value="">'+default_text+'</option>'+''.join('<option value="'+esc(e)+'"'+(' selected' if e==old_id else '')+'>'+esc(options[e]['name'])+'</option>' for e in candidates_order)+'</select></label>'
            out+='<div class="rc-edit-and-preview"><div class="rc-left"><div class="rc-category-panel"><div class="rc-category-head"><span>'+t('Funktion','Function')+'</span><span>'+t('Hauptgerät / Gruppe','Primary device / group')+'</span></div><div class="rc-categories">'
            for i,k in enumerate(order):
                c=cats.get(k,{});chosen=c.get('main','');existing=c.get('entities',[])
                candidates={e:v for e,v in entities.items() if rc.valid_entity(k,e)}
                for e in existing:candidates.setdefault(e,{'name':e,'area':''})
                sorted_e=sorted(candidates,key=lambda e:(not bool(r.get('area') and candidates[e]['area']==r['area']),candidates[e]['name'].casefold()))
                opts='<option value="">'+t('Gerät / Gruppe','Device / group')+'</option>'+''.join('<option value="'+esc(e)+'"'+(' selected' if e==chosen else '')+'>'+esc(candidates[e]['name'])+'</option>' for e in sorted_e)
                old_colors=c.get('colors') if isinstance(c.get('colors'),dict) else {}
                def lamp_color(e):
                    if isinstance(old_colors.get(e),str) and old_colors[e] in rc.LIGHT_COLOR_VALUES:
                        return old_colors[e]
                    return rc.LIGHT_COLORS[(existing.index(e) if e in existing else (sorted_e.index(e)+1)) % len(rc.LIGHT_COLORS)][0]
                out+='<div class="rc-row" data-kind="'+k+'" data-icon="'+esc(icons[k])+'" data-label="'+esc(names[k])+'" data-preview-name="'+esc(preview_names[k])+'" draggable="true"><span class="rc-drag" role="button" aria-label="'+t('Reihenfolge ändern','Reorder')+'" title="'+t('Zum Verschieben ziehen','Drag to reorder')+'">⠿</span><label><input type="checkbox" name="enable_'+k+'" value="1"'+(' checked' if c else '')+'>'+esc(names[k])+'</label><select class="rc-main" aria-label="'+esc(names[k])+'" name="main_'+k+'">'+opts+'</select><input class="rc-order" type="hidden" name="order_'+k+'" value="'+str(i+1)+'">'+('<div class="rc-light-main-color"><span>'+t('Farbe auf Tufty','Tufty colour')+'</span>'+light_picker(lamp_color(chosen) if chosen else rc.LIGHT_COLORS[0][0],'main_color_light')+'</div>' if k=='light' else '')+'<details class="rc-extras"'+(' open' if k=='light' and len(existing)>1 else '')+'><summary><span class="rc-extra-count">'+(t('Weitere Lampen hinzufügen','Add more lights') if k=='light' else t('Weitere Einzelgeräte','Additional individual devices'))+' ('+str(len([e for e in existing if e!=chosen]))+' '+t('ausgewählt','selected')+')</span></summary><input type="search" placeholder="'+t('Geräte suchen','Find devices')+'" oninput="const q=this.value.toLowerCase();this.nextElementSibling.querySelectorAll(\'label\').forEach(e=>e.hidden=!e.textContent.toLowerCase().includes(q))"><div class="rc-extra">'
                for e in sorted_e:
                    out+='<label'+(' class="rc-light-choice"' if k=='light' else '')+' title="'+esc(e)+'"><input type="checkbox" name="extra_'+k+'" value="'+esc(e)+'"'+(' checked' if e in existing and e!=chosen else '')+'><span>'+esc(candidates[e]['name'])+'</span>'
                    if k=='light':
                        out+=light_picker(lamp_color(e),'color_light_'+e,True)
                    out+='</label>'
                out+='</div></details>'
                out+='</div>'
            nav_mode = r.get('navigation_mode', 'categories')
            if nav_mode not in ('categories', 'tiles'): nav_mode = 'categories'
            nav_items = [a for a in r.get('navigation_items',()) if isinstance(a,dict) and a.get('kind') in rc.KINDS and isinstance(a.get('entity'),str)]
            out+='</div></div>'
            out+='<div class="rc-room-sensors" data-section-label="'+t('Raumwerte anzeigen (optional)','Room readings (optional)')+'" data-temp-thermostat="'+t('Vom Thermostat','From thermostat')+'" data-temp-none="'+t('Nicht anzeigen','Not shown')+'">'+sensor_dropdown('temperature',r.get('temperature_sensor','') or next((c.get('temperature_sensor','') for c in r['categories'] if c['kind']=='climate'),''),temp_candidates,t('Isttemperatur','Room temperature'),t('Nicht anzeigen','Not shown'))+sensor_dropdown('humidity',r.get('humidity_sensor',''),humidity_candidates,t('Luftfeuchtigkeit','Humidity'),t('Nicht anzeigen','Not shown'))+'</div>'
            out+='<div class="rc-nav-settings"><label>'+t('Bedienung auf den Fernbedienungen','Controls on remotes')+' <select name="room_navigation_mode" class="rc-nav-mode"><option value="categories"'+(' selected' if nav_mode=='categories' else '')+'>'+t('Nach Funktionen gruppiert','Grouped by function')+'</option><option value="tiles"'+(' selected' if nav_mode=='tiles' else '')+'>'+t('Eigene Gerätekacheln','Custom device tiles')+'</option></select></label>'
            out+='<div class="rc-nav-custom"'+('' if nav_mode=='tiles' else ' hidden')+'><div class="rc-nav-list">'
            for a in nav_items:
                kind,eid=a['kind'],a['entity']
                old_light=cats.get('light',{})
                col=a.get('color') if a.get('color') in rc.LIGHT_COLOR_VALUES else rc.light_color(old_light,eid)
                out+='<div class="rc-nav-item" data-kind="'+esc(kind)+'" data-pair="'+esc(kind+'|'+eid)+'" data-color="'+esc(col)+'"></div>'
            out+='</div><div class="rc-nav-add"><button type="button" class="rc-nav-add-btn">+ '+t('Kachel hinzufügen','Add tile')+'</button></div><div class="rc-nav-error" role="status"></div></div></div><div class="rc-actions">'+('<button type="button" class="silk-action" data-silk-close>'+t('Abbrechen','Cancel')+'</button>' if global_scope else '')+'<button>'+t('Raum speichern','Save room')+'</button></div></div>'
            out+='<aside class="rc-tu-block"><div class="rc-tu-label">'+t('Tufty-Vorschau','Tufty preview')+'</div><div class="rc-tu-screen" role="img" aria-label="'+t('Raumansicht des Tufty','Tufty room preview')+'"><div class="rc-tu-head"><span>CURNT ROOM CONTROL</span><span>▰</span></div><div class="rc-tu-name">'+esc(r['name'])+'</div><div class="rc-tu-room-status"></div><div class="rc-tu-content"><span class="rc-note">'+t('Funktionen aktivieren','Enable controls')+'</span></div><div class="rc-tu-foot"><span>‹ A</span><span>B · OK</span><span>C ›</span></div></div><div class="rc-preview-fallback">'+''.join('<span>'+esc(names[k])+'</span>' for k in cats)+'</div></aside></div></form>'
            if global_scope:
                out+=legacy
            out+=form('remove',rid)+'<div class="rc-delete"><button class="secondary danger" onclick="return confirm(\''+t('Raum für alle Geräte entfernen?','Remove room for all devices?')+'\')">'+t('Raum für alle entfernen','Remove room for all')+'''</button></div></form></details>'''
        if global_scope:
            out+='</div>'
            editor=out[dialog_start:];out=out[:dialog_start]+silk_dialog(ident,r['name'],editor,language,wide=True)
        else:out+=form('assignment',rid)+'<label class="module-switch rc-room-switch" title="'+t('Auf diesem Tufty verwenden','Use on this Tufty')+'"><input type="checkbox" name="room_assigned" value="1" aria-label="'+t('Auf diesem Tufty verwenden','Use on this Tufty')+'"'+(' checked' if granted else '')+'><span class="module-switch-label" data-room-switch-label>'+(t('AN','ON') if granted else t('AUS','OFF'))+'</span><span class="module-switch-track" aria-hidden="true"><span class="module-switch-knob"></span></span></label><span class="rc-room-switch-status" role="status" aria-live="polite"></span></form><div class="rc-room-order-actions"><button type="button" class="rc-room-move-up" aria-label="'+t('Raum nach oben','Move room up')+'" title="'+t('Nach oben','Up')+'">↑</button><button type="button" class="rc-room-move-down" aria-label="'+t('Raum nach unten','Move room down')+'" title="'+t('Nach unten','Down')+'">↓</button></div><span class="rc-room-order-status" role="status" aria-live="polite"></span></div>'
    out+='</div>'+('</div>' if global_scope else '')
    # State values come from the already available HA cache; never request HA on editor load.
    payload={e:rc.model(e,s) for e,s in states.items() if e in entities}
    payload.update({e:dict(current=rc.temperature_reading(s)[0],current_unit=rc.temperature_reading(s)[1],available=True) for e,s in states.items() if rc.temperature_sensor(e,s)})
    payload.update({e:dict(current=rc.humidity_reading(s)[0],current_unit='%',available=True) for e,s in states.items() if rc.humidity_sensor(e,s)})
    state_json=json.dumps(payload,separators=(',',':'),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    entity_options={k:sorted([{'id':eid,'name':v['name'],'area':v.get('area','')} for eid,v in entities.items() if rc.valid_entity(k,eid)],key=lambda x:(not bool(x['area']),x['name'].casefold())) for k in rc.KINDS}
    for room in rooms.values():
        for tile in room.get('navigation_items',()):
            if not isinstance(tile,dict): continue
            kind,eid=tile.get('kind'),tile.get('entity')
            if kind not in rc.KINDS or not rc.valid_entity(kind,eid):continue
            if not any(x['id']==eid for x in entity_options[kind]):
                entity_options[kind].append({'id':eid,'name':eid,'area':''})
    catalog_json=json.dumps({'entities':entity_options,'classes':names,'colors':[(value,label_en if en else label_de) for value,label_de,label_en in rc.LIGHT_COLORS], 'language':language,'texts':{'room':t('Raum','Room'),'actual':t('Ist','Actual'),'humidity':t('Feuchte','Humidity'),'noControls':t('Keine Funktionen','No controls'),'chooseDevice':t('Gerät wählen','Select device'),'noState':t('Noch kein HA-Status','No HA status yet'),'target':t('Solltemperatur','Target temperature'),'lastState':t('Letzter HA-Stand','Last HA state'),'on':t('An','On'),'off':t('Aus','Off'),'open':t('Offen','Open'),'closed':t('Zu','Closed'),'switchOn':t('AN','ON'),'switchOff':t('AUS','OFF'),'loadingAreas':t('HA-Räume werden geladen …','Loading HA areas …'),'noAreas':t('Keine HA-Räume vorhanden.','No HA areas available.'),'areaError':t('HA-Räume nicht geladen. Eigenen Raum eingeben oder erneut öffnen.','Could not load HA areas. Enter a manual room or reopen.'),'extraLights':t('Weitere Lampen hinzufügen','Add more lights'),'class':t('Geräteklasse','Device class'),'entity':t('Gerät / Gruppe / Szene','Device / group / scene'),'color':(t('Kennfarbe','Identifier colour') if is_android else t('Kennfarbe auf Tufty','Tufty identifier colour')),'up':t('Nach oben','Move up'),'down':t('Nach unten','Move down'),'remove':t('Entfernen','Remove'),'invalid':t('Kachel ohne Gerät','Tile missing device'),'duplicate':t('Gerät mehrfach ausgewählt','Device used more than once')}} ,separators=(',',':'),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    out+='</section><script type="application/json" id="rc-preview-state">'+state_json+'</script><script type="application/json" id="rc-entity-catalog">'+catalog_json+'</script>'+SCRIPT
    return out

SCRIPT=r'''<script>
(()=>{
  const root=document.querySelector('.rc-rooms');if(!root)return;
  const states=JSON.parse(document.getElementById('rc-preview-state')?.textContent||'{}');
  const tileData=JSON.parse(document.getElementById('rc-entity-catalog')?.textContent||'{}');
  const tileTexts=tileData.texts||{};
  const number=v=>tileData.language==='en'?String(v):String(v).replace('.',',');
  // Areas are queried directly from HA when the editor is opened. Cached options
  // keep the page usable even if HA is temporarily offline.
  const roomList=root.querySelector('.rc-room-order-list');
  if(roomList){
    const shells=()=>Array.from(roomList.querySelectorAll(':scope > .rc-room-shell'));
    let saving=false;
    function buttonState(){
      const items=shells();items.forEach((shell,i)=>{
        shell.querySelector('.rc-room-move-up').disabled=saving||i===0;
        shell.querySelector('.rc-room-move-down').disabled=saving||i===items.length-1;
      });
    }
    buttonState();
    roomList.addEventListener('click',async event=>{
      const button=event.target.closest('.rc-room-move-up,.rc-room-move-down');
      if(!button||saving)return;
      event.preventDefault();event.stopPropagation();
      const shell=button.closest('.rc-room-shell'),items=shells();
      const index=items.indexOf(shell),up=button.classList.contains('rc-room-move-up');
      const neighbor=items[index+(up?-1:1)];if(!neighbor)return;
      const status=shell.querySelector('.rc-room-order-status');status.textContent='';
      const previous=items.slice();
      saving=true;
      roomList.insertBefore(shell,up?neighbor:neighbor.nextElementSibling);
      buttonState();
      const addForm=root.querySelector('.rc-room-add form')||root.querySelector('form:has([name=room_settings][value=settings])');
      const payload=new URLSearchParams({csrf_token:addForm.querySelector('[name=csrf_token]').value,
        badgeware_id:addForm.querySelector('[name=badgeware_id]').value,room_settings:'order'});
      shells().forEach(item=>payload.append('room_order',item.dataset.roomId));
      try{
        const response=await fetch(addForm.action,{method:'POST',body:payload,credentials:'same-origin',
          headers:{'X-CURNT-Partial':'1'}});
        if(response.status!==204)throw Error('order not saved');
      }catch(err){
        previous.forEach(item=>roomList.appendChild(item));
        status.textContent=root.dataset.switchError;
      }finally{saving=false;buttonState();}
    });
  }
  const addSection=root.querySelector('.rc-room-add');
  if(addSection){
    const addForm=addSection.querySelector('form'),area=addForm.querySelector('.rc-area'),manual=addForm.querySelector('.rc-manual-name');
    const status=addForm.querySelector('.rc-area-status');let loaded=false;
    const sync=()=>{manual.hidden=Boolean(area.value);manual.required=!area.value;};
    area.addEventListener('change',sync);sync();
    addSection.closest('dialog')?.addEventListener('silk:opened',()=>addSection.dispatchEvent(new Event('toggle')));
    addSection.addEventListener('toggle',async()=>{
      if(!addSection.open||loaded||addSection.closest('dialog')&&!addSection.closest('dialog').open)return;
      loaded=true;status.textContent=tileTexts.loadingAreas;
      try{
        const csrf=addForm.querySelector('input[name="csrf_token"]').value;
        const response=await fetch('/multi/badgeware/ha-areas',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'},body:new URLSearchParams({csrf_token:csrf})});
        const payload=await response.json();
        if(!response.ok||!payload.areas)throw Error(payload.error||'HA nicht erreichbar');
        const keep=area.value;area.querySelectorAll('option:not([value=""])').forEach(el=>el.remove());
        Object.entries(payload.areas).sort((a,b)=>a[1].localeCompare(b[1])).forEach(([id,name])=>{const option=document.createElement('option');option.value=id;option.textContent=name;area.appendChild(option)});
        area.value=keep&&payload.areas[keep]?keep:'';sync();
        status.textContent=Object.keys(payload.areas).length?'':tileTexts.noAreas;
      }catch(e){loaded=false;status.textContent=tileTexts.areaError}
    });
  }

  const colors={climate:'#eea265',light:'#f4ce56',cover:'#77b9ef',fan:'#7ed8ca',humidifier:'#77b9ef',switch:'#c49ef2',scene:'#c49ef2'};
  const rows=group=>Array.from(group.children).filter(e=>e.classList.contains('rc-row'));
  const enabled=row=>Boolean(row.querySelector('input[name^="enable_"]')?.checked);
  const text=(tag,cls,txt)=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
  // Use the same semantic thermostat shape as Badgeware; never a platform emoji.
  const icon=(row,cls)=>{if(row.dataset.kind==='climate'){const e=text('span',cls+' rc-thermo','');e.setAttribute('role','img');e.setAttribute('aria-label','Thermometer');return e;}return text('span',cls,row.dataset.icon);};
  function updateExtras(row){
    const main=row.querySelector('.rc-main')?.value||'';
    const labels=Array.from(row.querySelectorAll('.rc-extra label'));
    let count=0;
    labels.forEach(label=>{
      const input=label.querySelector('input[type=checkbox]');if(!input)return;
      const isMain=input.value===main;
      // Primary device is never offered a second time as an individual device.
      label.hidden=isMain;input.disabled=isMain;
      if(isMain)input.checked=false;
      const picker=label.querySelector('.rc-extra-color');
      if(picker)picker.disabled=isMain||!input.checked;
      if(!isMain&&input.checked)count++;
    });
    const counter=row.querySelector('.rc-extra-count');
    if(counter)counter.textContent=(row.dataset.kind==='light'?tileTexts.extraLights:(root.dataset.extraLabel||'Weitere Einzelgeräte'))+' ('+count+' '+(root.dataset.selectedLabel||'ausgewählt')+')';
    if(row.dataset.kind==='light'){
      const primary=row.querySelector('.rc-main-color');
      const oldMain=row.dataset.currentMain;
      if(oldMain && oldMain!==main){
        const oldExtra=labels.find(l=>l.querySelector('input[type=checkbox]')?.value===oldMain)?.querySelector('.rc-extra-color');
        if(oldExtra)oldExtra.value=primary.value;
      }
      const currentExtra=labels.find(l=>l.querySelector('input[type=checkbox]')?.value===main)?.querySelector('.rc-extra-color');
      if(currentExtra)primary.value=currentExtra.value;
      row.dataset.currentMain=main;
      row.querySelectorAll('.rc-light-color').forEach(p=>{
        const dot=p.previousElementSibling;if(dot?.classList.contains('rc-color-dot'))dot.style.backgroundColor=p.value;
      });
    }
  }
  function sync(group){let n=1;rows(group).forEach(row=>{row.querySelector('.rc-order').value=n++;row.querySelector('.rc-drag').setAttribute('aria-disabled',!enabled(row));updateExtras(row)});}
  function navOptions(form){
    const entries=[];
    form.querySelectorAll('.rc-nav-item').forEach(item=>{
      const kind=item.querySelector('.rc-nav-kind')?.value||'';
      const eid=item.querySelector('.rc-nav-entity')?.value||'';
      if(!kind||!eid)return;
      const row=form.querySelector('.rc-row[data-kind="'+kind+'"]');
      const entity=(tileData.entities?.[kind]||[]).find(e=>e.id===eid);
      const ink=kind==='light'?(item.querySelector('.rc-nav-color')?.value||colors.light):colors[kind];
      entries.push({pair:kind+'|'+eid,kind,eid,label:entity?.name||eid,ink,row});
    });
    return entries;
  }
  function refreshNavigation(form){
    const editor=form.querySelector('.rc-nav-settings');if(!editor)return;
    const list=editor.querySelector('.rc-nav-list');
    const mode=editor.querySelector('.rc-nav-mode').value;
    editor.querySelector('.rc-nav-custom').hidden=mode!=='tiles';
    const selected=navOptions(form);
    const pairs=selected.map(x=>x.pair);
    const invalid=Array.from(list.children).some(x=>!x.querySelector('.rc-nav-kind')?.value||!x.querySelector('.rc-nav-entity')?.value);
    const duplicate=pairs.length!==new Set(pairs).size;
    const error=editor.querySelector('.rc-nav-error');
    error.textContent=mode==='tiles'?(invalid?(tileTexts.invalid||'Kachel ohne Gerät'):(duplicate?(tileTexts.duplicate||'Gerät mehrfach ausgewählt'):(list.children.length===0?(root.dataset.tileEmptyLabel||'Bitte eine Kachel hinzufügen'):''))):'';
    editor.querySelector('.rc-nav-add-btn').disabled=list.children.length>=7;
    const categoryPanel=form.querySelector('.rc-category-panel');
    if(categoryPanel)categoryPanel.hidden=mode==='tiles';
  }
  function initNavigation(form){
    const editor=form.querySelector('.rc-nav-settings'),list=editor?.querySelector('.rc-nav-list');if(!list)return;
    const mode=editor.querySelector('.rc-nav-mode');
    function select(cls,placeholder,items,value){
      const e=document.createElement('select');e.className=cls;
      e.appendChild(new Option(placeholder,''));
      for(const [key,label] of items)e.appendChild(new Option(label,key));
      e.value=value||'';return e;
    }
    function populateEntity(item,keep){
      const kind=item.querySelector('.rc-nav-kind').value;
      const old=item.querySelector('.rc-nav-entity');
      const e=select('rc-nav-entity',tileTexts.entity||'Gerät / Gruppe / Szene',
        (tileData.entities?.[kind]||[]).map(x=>[x.id,x.name]),keep);
      e.setAttribute('aria-label',tileTexts.entity||'Gerät / Gruppe / Szene');
      old.replaceWith(e);
    }
    function syncItem(item){
      const kind=item.querySelector('.rc-nav-kind').value,eid=item.querySelector('.rc-nav-entity').value;
      item.dataset.pair=kind&&eid?kind+'|'+eid:'';
      item.querySelector('input[name="navigation_item"]').value=item.dataset.pair;
      const col=item.querySelector('.rc-nav-color');
      item.querySelector('.rc-nav-color-box').hidden=kind!=='light';
      item.querySelector('.rc-nav-dot').style.backgroundColor=kind==='light'?col.value:(colors[kind]||'#aaa');
    }
    function hydrate(item){
      const pair=item.dataset.pair||'',initialKind=item.dataset.kind||pair.split('|')[0]||'';
      const initialEid=pair.includes('|')?pair.split('|').slice(1).join('|'):'';
      const initialColor=item.dataset.color||'#f4ce56';
      item.replaceChildren();
      const dot=text('span','rc-nav-dot','');dot.setAttribute('aria-hidden','true');item.append(dot);
      const classSelect=select('rc-nav-kind',tileTexts.class||'Geräteklasse',Object.entries(tileData.classes||{}),initialKind);
      classSelect.setAttribute('aria-label',tileTexts.class||'Geräteklasse');item.append(classSelect);
      const entitySelect=select('rc-nav-entity',tileTexts.entity||'Gerät / Gruppe / Szene',[],initialEid);
      item.append(entitySelect);populateEntity(item,initialEid);
      const input=document.createElement('input');input.type='hidden';input.name='navigation_item';item.append(input);
      const box=text('label','rc-nav-color-box','');
      box.append(text('span','',tileTexts.color||'Kennfarbe auf Tufty'));
      const col=select('rc-nav-color','',(tileData.colors||[]),initialColor);col.name='navigation_color';
      col.setAttribute('aria-label',tileTexts.color||'Kennfarbe auf Tufty');box.append(col);
      for(const [cls,title,glyph] of [['rc-nav-up',tileTexts.up||'Nach oben','↑'],['rc-nav-down',tileTexts.down||'Nach unten','↓'],['rc-nav-remove',tileTexts.remove||'Entfernen','×']]){
        const b=text('button',cls,glyph);b.type='button';b.setAttribute('aria-label',title);item.append(b);
      }
      item.append(box);syncItem(item);
    }
    function add(kind='',eid='',color=''){
      if(list.children.length>=7)return;
      const item=text('div','rc-nav-item','');item.dataset.kind=kind;item.dataset.pair=kind&&eid?kind+'|'+eid:'';
      if(color)item.dataset.color=color;
      list.append(item);hydrate(item);
    }
    Array.from(list.children).forEach(hydrate);
    editor.querySelector('.rc-nav-add-btn').addEventListener('click',()=>{add();refreshNavigation(form);draw(form)});
    mode.addEventListener('change',()=>{
      if(mode.value==='tiles'&&!list.children.length)add();
      refreshNavigation(form);draw(form);
    });
    list.addEventListener('change',e=>{
      const item=e.target.closest('.rc-nav-item');if(!item)return;
      if(e.target.classList.contains('rc-nav-kind'))populateEntity(item,'');
      syncItem(item);refreshNavigation(form);draw(form);
    });
    list.addEventListener('click',e=>{
      const button=e.target.closest('button'),item=button?.closest('.rc-nav-item');if(!item)return;
      if(button.classList.contains('rc-nav-remove'))item.remove();
      else if(button.classList.contains('rc-nav-up')&&item.previousElementSibling)list.insertBefore(item,item.previousElementSibling);
      else if(button.classList.contains('rc-nav-down')&&item.nextElementSibling)list.insertBefore(item.nextElementSibling,item);
      refreshNavigation(form);draw(form);
    });
    form.addEventListener('submit',e=>{
      if(mode.value==='tiles'&&editor.querySelector('.rc-nav-error').textContent){e.preventDefault();return;}
    });
    refreshNavigation(form);
  }
  function draw(form){
    const group=form.querySelector('.rc-categories'),out=form.querySelector('.rc-tu-content');if(!group||!out)return;
    const enabledRows=rows(group).filter(enabled);
    const direct=form.querySelector('.rc-nav-mode')?.value==='tiles';
    const options=navOptions(form),navList=form.querySelector('.rc-nav-list');
    const active=direct?options:
      enabledRows.map(row=>({row,kind:row.dataset.kind,eid:row.querySelector('.rc-main').value,ink:row.dataset.kind==='light'?(row.querySelector('.rc-main-color')?.value||colors.light):colors[row.dataset.kind],label:row.dataset.previewName}));
    out.replaceChildren();
    const summary=form.closest('.rc-existing-room')?.querySelector('.rc-room-summary-meta');if(summary){const granted=form.closest('.rc-room-shell')?.querySelector('.rc-room-switch input[name=room_assigned]')?.checked;summary.textContent=active.length+' '+(active.length===1?(root.lang==='en'||document.documentElement.lang==='en'?'function':'Funktion'):root.dataset.functionsLabel)+(root.querySelector('.rc-global-room-list')?(summary.textContent.includes(' · ')?' · '+summary.textContent.split(' · ').slice(1).join(' · '):''):' · '+(granted?(form.closest('.rc-room-shell')?.dataset.assignedLabel||root.dataset.assignedLabel):root.dataset.unassignedLabel));}
    form.querySelector('.rc-tu-name').textContent=form.querySelector('input[name="room_name"]').value||tileTexts.room;
    const roomStatus=form.querySelector('.rc-tu-room-status');
    const sensorBox=form.querySelector('.rc-room-sensors');
    const tempSelect=form.querySelector('.rc-room-temperature');
    const directClimate=direct?active.find(o=>o.kind==='climate'&&o.eid)?.eid:null;
    const selectedClimate=rows(group).find(row=>row.dataset.kind==='climate'&&enabled(row))?.querySelector('.rc-main')?.value;
    const hasThermostat=!!(direct?directClimate:selectedClimate);
    // The automatic thermostat source is meaningful only after a thermostat is configured.
    if(tempSelect.options.length)tempSelect.options[0].textContent=hasThermostat?sensorBox.dataset.tempThermostat:sensorBox.dataset.tempNone;
    const tempEid=tempSelect.value;
    const humidityEid=form.querySelector('.rc-room-humidity').value;
    const thermostat=rows(group).find(row=>row.dataset.kind==='climate'&&enabled(row));
    const climateId=direct?active.find(o=>o.kind==='climate')?.eid:thermostat?.querySelector('.rc-main').value;
    const temp=tempEid?states[tempEid]:climateId?states[climateId]:null;
    const measured=temp?.current;
    const humidity=humidityEid==='thermostat'?states[climateId]?.current_humidity:humidityEid?states[humidityEid]?.current:null;
    let stats=[];
    if(tempEid||climateId)stats.push(tileTexts.actual+' '+(measured===undefined||measured===null?'—':number(measured)+' '+(temp.current_unit||'°C')));
    if(humidityEid)stats.push(tileTexts.humidity+' '+(humidity===undefined||humidity===null?'—':number(humidity)+' %'));
    roomStatus.textContent=stats.join(' · ');
    form.querySelector('.rc-preview-fallback').hidden=true;
    if(!active.length){out.appendChild(text('span','rc-note',tileTexts.noControls));return;}
    const value=(o)=>{const eid=o.eid,m=states[eid];
      if(!eid)return ['—',tileTexts.chooseDevice];if(!m||!m.available)return ['—',tileTexts.noState];
      if(m.mode==='value'&&m.value!==null){const unit=eid.startsWith('climate.')?'°':'%';
        return [number(m.value)+unit,o.kind==='climate'?tileTexts.target:tileTexts.lastState]}
      return [{on:tileTexts.on,off:tileTexts.off,open:tileTexts.open,closed:tileTexts.closed}[m.state]||'—',tileTexts.lastState];};
    if(active.length<=3){active.forEach(o=>{const row=o.row,kind=o.kind,card=text('div','rc-tu-card',''),select=row.querySelector('.rc-main');
      const ink=o.ink;
      card.style.borderColor=active[0]===o?ink:'#444';
      const val=value(o);const ic=icon(row,'ic');if(kind==='light')ic.style.color=ink;
      let label=direct?o.label:row.dataset.previewName;
      if(!direct&&kind==='light' && row.querySelectorAll('.rc-extra input[type=checkbox]:checked').length)
        label=select.selectedOptions[0]?.textContent||label;
      card.append(ic,text('span','nm',label),text('span','val',val[0]),text('span','sub',val[1]));out.appendChild(card)});
    }else{out.style.flexDirection='column';const tabs=text('div','rc-tu-tabs','');active.forEach((o,i)=>{const e=icon(o.row,'rc-tu-tab');e.style.color=o.ink;if(i>0)e.style.opacity='.65';tabs.appendChild(e)});out.appendChild(tabs);const detail=text('div','rc-tu-detail','');const o=active[0],val=value(o);detail.append(text('span','',direct?o.label:o.row.dataset.label),text('strong','',val[0]),text('span','rc-note',val[1]));out.appendChild(detail)}
    if(active.length<=3)out.style.flexDirection='row';
  }
  // Same on/off affordance and wording as the module switch; independent of the room editor.
  // POST only the assignment, preserving unsaved room details and other Tufty assignments.
  root.querySelectorAll('form:has(.rc-room-switch)').forEach(switchForm=>{
    const input=switchForm.querySelector('input[name=room_assigned]');
    const label=switchForm.querySelector('[data-room-switch-label]');
    const status=switchForm.querySelector('.rc-room-switch-status');
    const shell=switchForm.closest('.rc-room-shell');
    const meta=shell.querySelector('.rc-room-summary-meta');
    const update=()=>{
      label.textContent=input.checked?tileTexts.switchOn:tileTexts.switchOff;
      const count=meta.textContent.split(' ')[0];
      meta.textContent=count+' '+root.dataset.functionsLabel+' · '+(input.checked?(shell.dataset.assignedLabel||root.dataset.assignedLabel):root.dataset.unassignedLabel);
    };
    switchForm.addEventListener('submit',async e=>{
      e.preventDefault();input.disabled=true;status.dataset.state='pending';status.textContent=document.documentElement.lang==='en'?'Saving…':'Speichert …';
      try{
        const payload=new URLSearchParams(new FormData(switchForm));
        // A disabled input is not in FormData. Include the intended value explicitly.
        if(input.checked)payload.set('room_assigned','1');else payload.delete('room_assigned');
        const response=await fetch(switchForm.action,{method:'POST',body:payload,credentials:'same-origin',headers:{'X-CURNT-Partial':'1'}});
        if(response.status!==204)throw new Error('Speichern fehlgeschlagen');
        update();status.dataset.state='success';status.textContent=document.documentElement.lang==='en'?'Saved':'Gespeichert';
        switchForm.dispatchEvent(new CustomEvent('curnt:form-saved',{bubbles:true}));
        setTimeout(()=>{if(status.dataset.state==='success')status.textContent='';},3500);
      }catch(err){input.checked=!input.checked;update();status.dataset.state='error';status.textContent=root.dataset.switchError;}
      finally{input.disabled=false;}
    });
    input.addEventListener('change',()=>{label.textContent=input.checked?tileTexts.switchOn:tileTexts.switchOff;switchForm.requestSubmit()});
  });
  // The central editor exposes configured functions, not a checklist of every
  // possible integration. The underlying form names remain the migration contract.
  function enhanceRoomEditor(form,group){
    if(!form.closest('.silk-dialog'))return;
    form.classList.add('rc-room-editor');
    const en=document.documentElement.lang==='en',tr=(de,eng)=>en?eng:de;
    const head=form.querySelector('.rc-category-head');
    const toolbar=text('div','rc-function-toolbar','');
    const picker=document.createElement('select');picker.className='rc-add-function';
    picker.setAttribute('aria-label',tr('Funktion hinzufügen','Add function'));
    const add=text('button','silk-action rc-function-add','+ '+tr('Hinzufügen','Add'));add.type='button';
    const empty=text('p','rc-functions-empty',tr('Noch keine Raumsteuerung eingerichtet. Wähle eine Funktion aus.','No room controls yet. Select a function.'));
    const update=()=>{
      const list=rows(group),unused=list.filter(r=>!enabled(r)),previous=picker.value;
      list.forEach(r=>{r.hidden=!enabled(r);r.querySelector('.rc-drag').tabIndex=enabled(r)?0:-1;});
      picker.replaceChildren(new Option(tr('Funktion auswählen','Choose function'),''));
      unused.forEach(r=>picker.add(new Option(r.dataset.label,r.dataset.kind)));
      if(unused.some(r=>r.dataset.kind===previous))picker.value=previous;
      picker.disabled=!unused.length;add.disabled=!picker.value||picker.disabled;
      toolbar.hidden=!unused.length;empty.hidden=list.some(enabled);
    };
    head.replaceChildren(text('strong','rc-function-title',tr('Raumsteuerung','Room controls')));
    toolbar.append(picker,add);group.after(toolbar);group.before(empty);
    picker.addEventListener('change',()=>{add.disabled=!picker.value});
    add.addEventListener('click',()=>{
      const r=rows(group).find(r=>r.dataset.kind===picker.value&&!enabled(r));if(!r)return;
      const check=r.querySelector('input[name^="enable_"]');group.append(r);check.checked=true;
      check.dispatchEvent(new Event('change',{bubbles:true}));r.querySelector('.rc-main').focus();
    });
    function compactPicker(select){
      if(!select||select.options.length<9)return;
      const wrap=text('div','rc-picker',''),line=text('div','rc-picker-line','');
      const search=text('button','rc-picker-toggle',tr('Suchen','Search'));search.type='button';search.setAttribute('aria-expanded','false');
      const input=document.createElement('input');input.type='search';input.hidden=true;input.placeholder=tr('Gerätename suchen…','Find device name…');input.setAttribute('aria-label',input.placeholder);
      select.before(wrap);wrap.append(line,input);line.append(select,search);
      const filter=()=>{const q=input.value.toLocaleLowerCase().trim();Array.from(select.options).forEach(o=>{if(!o.disabled)o.hidden=!!q&&!o.selected&&!!o.value&&!o.textContent.toLocaleLowerCase().includes(q)})};
      search.addEventListener('click',()=>{input.hidden=!input.hidden;search.setAttribute('aria-expanded',String(!input.hidden));if(input.hidden){input.value='';filter();}else input.focus()});
      input.addEventListener('input',filter);
      select.addEventListener('change',()=>{input.value='';input.hidden=true;search.setAttribute('aria-expanded','false');filter()});
    }
    const symbols={climate:'♨',light:'☼',cover:'▤',fan:'✳',humidifier:'◈',switch:'⏻',scene:'✦'};
    rows(group).forEach(r=>{
      const label=r.querySelector(':scope > label'),main=r.querySelector('.rc-main'),check=label.querySelector('input'),handle=r.querySelector('.rc-drag');
      const title=text('div','rc-function-name','');
      const symbol=text('span','rc-function-icon',symbols[r.dataset.kind]||'•');symbol.setAttribute('aria-hidden','true');
      title.append(check,symbol,text('strong','',r.dataset.label));
      label.replaceWith(title);check.hidden=true;handle.textContent='⠿';
      const remove=text('button','rc-function-remove',tr('Entfernen','Remove'));remove.type='button';remove.setAttribute('aria-label',r.dataset.label+' '+tr('entfernen','remove'));
      remove.addEventListener('click',()=>{check.checked=false;check.dispatchEvent(new Event('change',{bubbles:true}));picker.focus()});
      r.append(remove);
      const field=text('div','rc-primary-device','');main.before(field);field.append(text('span','rc-field-label',tr('Hauptgerät oder Gruppe','Main device or group')),main);
      compactPicker(main);
      // A function may contain dormant device selections. Removing it disables
      // its category on save, as before; re-adding within this edit restores them.
      r.draggable=false;handle.draggable=true;
    });
    form.querySelectorAll('.rc-room-sensors select').forEach(compactPicker);
    group.addEventListener('change',update);
    update();
  }
  root.querySelectorAll('form:has(.rc-categories)').forEach(form=>{
    const group=form.querySelector('.rc-categories');sync(group);initNavigation(form);draw(form);
    enhanceRoomEditor(form,group);
    group.addEventListener('change',e=>{
      if(e.target.matches('.rc-main-color')){
        const row=e.target.closest('.rc-row');
        const main=row.querySelector('.rc-main').value;
        const choice=Array.from(row.querySelectorAll('.rc-light-choice')).find(l=>l.querySelector('input')?.value===main);
        if(choice)choice.querySelector('.rc-extra-color').value=e.target.value;
      }
      if(e.target.matches('input[name^="enable_"],.rc-main,input[name^="extra_"],.rc-light-color')){sync(group);refreshNavigation(form);draw(form)}
    });
    form.querySelector('.rc-room-sensors').addEventListener('change',()=>draw(form));
    form.querySelector('input[name="room_name"]').addEventListener('input',()=>draw(form));
    let moving=null;
    group.addEventListener('dragstart',e=>{const row=e.target.closest('.rc-row');if(!row||!enabled(row)||(form.classList.contains('rc-room-editor')&&!e.target.closest('.rc-drag'))){e.preventDefault();return}moving=row;row.classList.add('rc-dragging');e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',row.dataset.kind)});
    group.addEventListener('dragover',e=>{const row=e.target.closest('.rc-row');if(!moving||!row||!enabled(row)||row===moving)return;e.preventDefault();e.dataTransfer.dropEffect='move';row.classList.add('rc-drop')});
    group.addEventListener('dragleave',e=>{e.target.closest('.rc-row')?.classList.remove('rc-drop')});
    group.addEventListener('drop',e=>{const row=e.target.closest('.rc-row');if(!moving||!row||!enabled(row)||row===moving)return;e.preventDefault();const all=rows(group);const before=all.indexOf(moving)>all.indexOf(row);group.insertBefore(moving,before?row:row.nextElementSibling);group.querySelectorAll('.rc-drop').forEach(x=>x.classList.remove('rc-drop'));sync(group);draw(form);form.dispatchEvent(new Event('change',{bubbles:true}))});
    group.addEventListener('dragend',()=>{group.querySelectorAll('.rc-drop,.rc-dragging').forEach(x=>x.classList.remove('rc-drop','rc-dragging'));moving=null});
    // Keyboard and touchscreen alternative to HTML drag-and-drop.
    group.addEventListener('keydown',e=>{if(!e.target.classList.contains('rc-drag')||!['ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();const row=e.target.closest('.rc-row');if(!enabled(row))return;const siblings=rows(group).filter(enabled),i=siblings.indexOf(row),other=siblings[i+(e.key==='ArrowUp'?-1:1)];if(!other)return;group.insertBefore(row,e.key==='ArrowUp'?other:other.nextElementSibling);sync(group);draw(form);form.dispatchEvent(new Event('change',{bubbles:true}));e.target.focus()});
    group.querySelectorAll('.rc-drag').forEach(el=>{el.tabIndex=enabled(el.closest('.rc-row'))?0:-1;el.title+=' (↑/↓)'});
    if(form.closest('.silk-dialog'))group.querySelectorAll('.rc-row').forEach(row=>{const box=document.createElement('span');box.className='rc-order-actions';for(const [dir,delta] of [['↑',-1],['↓',1]]){const b=document.createElement('button');b.type='button';b.textContent=dir;b.setAttribute('aria-label',dir==='↑'?'Move up / Nach oben':'Move down / Nach unten');b.addEventListener('click',()=>{const siblings=rows(group).filter(enabled),i=siblings.indexOf(row),other=siblings[i+delta];if(!other)return;group.insertBefore(row,delta<0?other:other.nextElementSibling);sync(group);draw(form);form.dispatchEvent(new Event('change',{bubbles:true}));b.focus();});box.append(b);}row.append(box);});
    let touchRow=null;
    group.addEventListener('pointerdown',e=>{const handle=e.target.closest('.rc-drag');if(!handle||e.pointerType==='mouse')return;const row=handle.closest('.rc-row');if(!enabled(row))return;touchRow=row;handle.setPointerCapture(e.pointerId);e.preventDefault()});
    group.addEventListener('pointermove',e=>{if(!touchRow)return;group.querySelectorAll('.rc-drop').forEach(x=>x.classList.remove('rc-drop'));const row=document.elementFromPoint(e.clientX,e.clientY)?.closest('.rc-row');if(row&&enabled(row)&&row!==touchRow&&group.contains(row))row.classList.add('rc-drop')});
    group.addEventListener('pointerup',e=>{if(!touchRow)return;const row=document.elementFromPoint(e.clientX,e.clientY)?.closest('.rc-row');if(row&&enabled(row)&&row!==touchRow&&group.contains(row)){const before=rows(group).indexOf(touchRow)>rows(group).indexOf(row);group.insertBefore(touchRow,before?row:row.nextElementSibling);sync(group);draw(form);form.dispatchEvent(new Event('change',{bubbles:true}))}touchRow=null;group.querySelectorAll('.rc-drop').forEach(x=>x.classList.remove('rc-drop'))});
    group.addEventListener('pointercancel',()=>{touchRow=null;group.querySelectorAll('.rc-drop').forEach(x=>x.classList.remove('rc-drop'))});
  });
})();
</script>'''
