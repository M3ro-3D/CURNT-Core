"""Compact per-Tufty TIMER settings. No synchronous Home Assistant reads."""
from curnt.web_loading import render_flash_message
from pathlib import Path
import json
from curnt.services.tufty_audio_outputs import cached_outputs
from curnt.services import badgeware, tufty_timer
from curnt.services.tufty_timer_sounds import available
from curnt.web_badgeware import compact_head, esc

ACTION_LABELS = [
    ('none', 'Keine Aktion', 'No action'),
    ('scene', 'Szene aktivieren', 'Activate scene'),
    ('script', 'HA-Skript starten (auch für Ton)', 'Run HA script (including audio)'),
    ('light_on', 'Licht einschalten', 'Turn light on'),
    ('light_off', 'Licht ausschalten', 'Turn light off'),
    ('switch_on', 'Steckdose einschalten', 'Turn switch on'),
    ('switch_off', 'Steckdose ausschalten', 'Turn switch off'),
]

def duration_parts(seconds):
    """Show existing second-based durations as hours + minute component."""
    seconds = int(seconds)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return str(hours), str(minutes) if seconds == 0 else str(minutes) + '.5'

CSS = '''<style>
/* Same compact sizing and visual hierarchy as the other Tufty pages. */
.timer-configuration{max-width:850px;--timer-line:var(--line,#ccc)}
.timer-configuration .timer-section{border-top:1px solid var(--timer-line);padding:15px 0 17px;margin:0}
.timer-configuration .timer-section-head{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.timer-configuration .timer-section-head h4{margin:0!important;font-size:15px!important;white-space:normal}
.timer-configuration .timer-muted{color:var(--muted,#666);font-size:12px;line-height:1.45}
.timer-configuration .timer-enable{display:flex;align-items:center;gap:8px;margin:0 0 13px!important;font-weight:600}
.timer-configuration .timer-enable input{margin:0!important;min-width:auto}
.timer-configuration .timer-manual,.timer-configuration .timer-row{display:grid;grid-template-columns:minmax(135px,1.2fr) 65px 74px minmax(150px,1.1fr) minmax(155px,1.25fr) 32px;gap:8px;align-items:end;margin:0}
.timer-configuration .timer-manual>span:first-child{align-self:center;font-size:13px;color:var(--muted,#666)}
.timer-configuration .timer-manual{margin-bottom:8px}
.timer-configuration .timer-manual>select{grid-column:4}
.timer-configuration .timer-manual>input[name=timer_manual_entity]{grid-column:5}
.timer-configuration .timer-row{padding:10px 0;border-top:0}
.timer-configuration .timer-row:first-child{border-top:0;padding-top:0}
.timer-configuration .timer-time-field{display:flex;flex-direction:column;gap:4px;margin:0!important;min-width:0;color:var(--muted,#666);font-size:11px;font-weight:500}
.timer-configuration input:not([type=checkbox]):not([type=file]),.timer-configuration select{box-sizing:border-box;width:100%!important;max-width:none!important;min-width:0;height:35px!important;min-height:35px!important;margin:0!important;padding:5px 8px!important;border-radius:0;font-size:13px!important;line-height:22px!important;color:var(--ink,#111)}
.timer-configuration .timer-time-field input{margin-top:0!important}
.timer-configuration .timer-row .timer-time-field span{display:none}
.timer-configuration .timer-row>input[name=timer_name]{height:35px!important}
.timer-configuration .timer-remove{height:35px!important;min-height:35px!important;padding:0!important;min-width:32px!important;align-self:end}
.timer-configuration .timer-head{color:var(--muted,#666);font-size:11px;padding:0 0 6px;display:grid;grid-template-columns:minmax(135px,1.2fr) 65px 74px minmax(150px,1.1fr) minmax(155px,1.25fr) 32px;gap:8px}
.timer-configuration .timer-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0 0}
.timer-configuration #timer-settings-form>.timer-actions{margin:18px 0 22px}
.timer-configuration .timer-actions button,.timer-configuration .timer-audio-upload button{min-height:35px!important;padding:7px 12px!important;font-size:13px!important}
.timer-configuration .timer-alarm-detail{grid-column:1/-1;border:0!important;padding:0!important;margin:2px 0 0!important;background:none!important}
.timer-configuration .timer-alarm-detail>summary{cursor:pointer;font-size:12px;font-weight:500!important;color:var(--muted,#666);line-height:1.4}
.timer-configuration .timer-alarm{display:grid;grid-template-columns:minmax(110px,1fr) 95px minmax(130px,1.15fr) minmax(145px,1.4fr) 96px;gap:8px;padding:12px 0 2px 12px;margin-top:7px;border-left:2px solid var(--timer-line)}
.timer-configuration .timer-alarm.is-once{grid-template-columns:minmax(110px,1fr) minmax(130px,1.15fr) minmax(145px,1.4fr) 96px}
.timer-configuration .timer-alarm.is-once>.timer-gong-repeat{display:none!important}
.timer-configuration .timer-alarm.is-silent{grid-template-columns:minmax(130px,1fr) minmax(130px,1.15fr)}
.timer-configuration .timer-alarm.is-silent>.timer-gong-repeat,.timer-configuration .timer-alarm.is-silent>.timer-speaker-label,.timer-configuration .timer-alarm.is-silent>.timer-spotify-restore{display:none!important}
.timer-configuration .timer-light{grid-column:1/-1;display:grid;grid-template-columns:minmax(140px,2fr) repeat(3,minmax(85px,1fr));gap:8px;margin-top:10px;padding-top:10px;border-top:1px solid var(--timer-line)}
.timer-configuration .timer-alarm label{display:flex;flex-direction:column;gap:4px;min-width:0;font-size:11px;color:var(--muted,#666);margin:0!important}
.timer-configuration .timer-audio-upload{display:flex;align-items:end;gap:10px;flex-wrap:wrap}
.timer-configuration .timer-audio-upload label{display:flex;flex-direction:column;gap:5px;margin:0!important;min-width:0;flex:1 1 275px;font-size:12px;color:var(--muted,#666)}
.timer-configuration .timer-audio-upload input[type=file]{font-size:12px!important;box-sizing:border-box;max-width:100%;width:100%;min-height:35px;padding:4px;border:1px solid var(--timer-line);background:var(--surface,#fff)}
.timer-configuration .timer-audio-upload input[type=file]::file-selector-button{border:1px solid var(--timer-line);background:transparent;padding:4px 8px;margin-right:10px;cursor:pointer}
.timer-configuration .timer-section .timer-hint{margin:0 0 11px;font-size:12px;color:var(--muted,#666);line-height:1.45}
@media(max-width:760px){
 .timer-configuration .timer-manual,.timer-configuration .timer-row{grid-template-columns:minmax(110px,1fr) 70px 75px 36px}
 .timer-configuration .timer-manual>select,.timer-configuration .timer-manual>input[name=timer_manual_entity]{grid-column:1/3}
 .timer-configuration .timer-row>select{grid-column:1/3}
 .timer-configuration .timer-row>input[name=timer_entity]{grid-column:3/5}
 .timer-configuration .timer-alarm{grid-template-columns:repeat(2,minmax(0,1fr))}
 .timer-configuration .timer-alarm.is-once,.timer-configuration .timer-alarm.is-silent{grid-template-columns:repeat(2,minmax(0,1fr))}
 .timer-configuration .timer-alarm .timer-speaker-label{grid-column:1/-1}
 .timer-configuration .timer-light{grid-template-columns:repeat(2,minmax(0,1fr))}
 .timer-configuration .timer-head{display:none}
 .timer-configuration .timer-row .timer-time-field span{display:block}
}
@media(max-width:460px){
 .timer-configuration .timer-manual,.timer-configuration .timer-row{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
 .timer-configuration .timer-manual>span:first-child{grid-column:1/-1}
 .timer-configuration .timer-manual>select,.timer-configuration .timer-manual>input[name=timer_manual_entity]{grid-column:1/-1}
 .timer-configuration .timer-row>input[name=timer_name]{grid-column:1/-1}
 .timer-configuration .timer-row>select,.timer-configuration .timer-row>input[name=timer_entity]{grid-column:1/-1}
 .timer-configuration .timer-row>.timer-remove{grid-column:1;justify-self:start;width:35px!important}
 .timer-configuration .timer-alarm{grid-template-columns:repeat(2,minmax(0,1fr));padding-left:8px}
 .timer-configuration .timer-alarm.is-once,.timer-configuration .timer-alarm.is-silent{grid-template-columns:repeat(2,minmax(0,1fr))}
 .timer-configuration .timer-audio-upload button{width:100%!important}
}
/* rc126: per-timer actions are explicitly grouped by behavior. */
.timer-configuration .timer-default-duration{display:flex;align-items:end;gap:10px;margin-bottom:12px}
.timer-configuration .timer-default-duration>span{font-size:12px;color:var(--muted,#666);padding-bottom:9px;margin-right:8px}
.timer-configuration .timer-default-duration>.timer-time-field{width:90px}
.timer-configuration .timer-row{display:block!important;padding:13px 0 16px!important;border-bottom:1px solid var(--timer-line)}
.timer-configuration .timer-row:last-child{border-bottom:0}
.timer-configuration .timer-preset-main{display:flex;align-items:end;gap:10px;flex-wrap:wrap}
.timer-configuration .timer-preset-main>label:first-child{flex:1 1 220px}
.timer-configuration .timer-preset-main>.timer-time-field{width:85px}
.timer-configuration .timer-preset-main label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted,#666);margin:0!important}
.timer-configuration .timer-end-actions{display:flex;flex-direction:column;gap:10px;margin:14px 0 6px;padding:12px 14px;border-left:2px solid var(--timer-line)}
.timer-configuration .timer-end-title{font-size:14px}
.timer-configuration .timer-action-detail{grid-column:1/-1;margin-top:9px;border:0;padding:0}
.timer-configuration .timer-action-detail>summary{cursor:pointer;color:var(--muted,#666);font-size:12px;font-weight:600;padding:4px 0}
.timer-configuration .timer-action-detail>.timer-end-actions{margin-top:4px}
.timer-configuration .timer-end-toggle{display:flex!important;align-items:center;gap:8px;font-size:13px!important;font-weight:600;margin:0!important;cursor:pointer}
.timer-configuration .timer-end-toggle input{min-width:auto;margin:0}
.timer-configuration .timer-end-options{display:none;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px 12px;margin:0 0 6px 24px}
.timer-configuration .timer-end-options label{display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--muted,#666);min-width:0;margin:0!important}
.timer-configuration .timer-end-options label[hidden]{display:none!important}
.timer-configuration .timer-end-actions.has-gong .gong-fields,.timer-configuration .timer-end-actions.has-light .light-fields,.timer-configuration .timer-end-actions.has-ha .ha-fields{display:grid}
.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2),.timer-configuration .timer-end-options.light-fields label:first-of-type{grid-column:span 2}
.timer-configuration .timer-end-actions:not(.is-ack) .timer-gong-repeat{display:none}
@media(max-width:760px){.timer-configuration .timer-end-options{grid-template-columns:repeat(2,minmax(0,1fr))}.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2){grid-column:span 2}}
@media(max-width:460px){.timer-configuration .timer-end-options{grid-template-columns:1fr;margin-left:8px}.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2),.timer-configuration .timer-end-options.light-fields label:first-of-type{grid-column:auto}.timer-configuration .timer-preset-main>.timer-time-field{width:75px}.timer-configuration .timer-end-actions{padding-left:8px}}
/* rc127: the timer's top level is a concise list of equal-weight editors. */
.timer-configuration .timer-card,.timer-configuration .timer-preset-card{border:1px solid var(--timer-line);border-radius:5px;margin:0;background:transparent}
.timer-configuration .timer-card>summary,.timer-configuration .timer-preset-card>summary{display:flex;align-items:center;justify-content:space-between;gap:12px;cursor:pointer;padding:12px 13px;font-size:13px}
.timer-configuration .timer-card>summary span,.timer-configuration .timer-preset-card>summary span{color:var(--muted,#666);font-size:12px;text-align:right}
.timer-configuration .timer-card-content,.timer-configuration .timer-preset-content{padding:8px 13px 15px;border-top:1px solid var(--timer-line)}
.timer-configuration .timer-row{border-bottom:0!important;padding:0 0 8px!important}
.timer-configuration .timer-row .timer-preset-main{padding-top:5px}
.timer-configuration .timer-row .timer-preset-main .timer-time-field span{display:block}
@media(max-width:460px){.timer-configuration .timer-card>summary,.timer-configuration .timer-preset-card>summary{align-items:flex-start;flex-direction:column;gap:3px}.timer-configuration .timer-card>summary span,.timer-configuration .timer-preset-card>summary span{text-align:left}}
/* rc128: visible affordance, equal vertical centering; no invisible native marker. */
.timer-configuration .timer-card>summary,.timer-configuration .timer-preset-card>summary{display:grid!important;grid-template-columns:minmax(0,1fr) auto auto;align-items:center!important;gap:12px!important;min-height:50px;box-sizing:border-box;list-style:none!important}
.timer-configuration .timer-card>summary::-webkit-details-marker,.timer-configuration .timer-preset-card>summary::-webkit-details-marker{display:none}
.timer-configuration .timer-card>summary>strong,.timer-configuration .timer-preset-card>summary>strong{min-width:0;line-height:1.35;align-self:center}
.timer-configuration .timer-card>summary>span:not(.timer-edit-cue),.timer-configuration .timer-preset-card>summary>span:not(.timer-edit-cue){min-width:0;line-height:1.35;align-self:center}
.timer-configuration .timer-card>summary>.timer-edit-cue,.timer-configuration .timer-preset-card>summary>.timer-edit-cue{font-weight:600!important;color:var(--ink,#222)!important;font-size:12px!important;white-space:nowrap;align-self:center;display:inline-flex;justify-content:flex-end;align-items:center;min-width:78px}
.timer-configuration details:not([open])>.timer-card-content,.timer-configuration details:not([open])>.timer-preset-content{display:none}
.timer-configuration details:not([open])>summary .timer-edit-open,.timer-configuration details[open]>summary .timer-edit-closed{display:none}
.timer-configuration .timer-card>summary:hover,.timer-configuration .timer-preset-card>summary:hover{background:var(--surface-hover,#00000007)}
.timer-configuration .timer-card>summary:focus-visible,.timer-configuration .timer-preset-card>summary:focus-visible{outline:2px solid currentColor;outline-offset:-3px}
@media(max-width:600px){.timer-configuration .timer-card>summary,.timer-configuration .timer-preset-card>summary{grid-template-columns:minmax(0,1fr) auto!important;gap:4px 8px!important;flex-direction:unset!important;align-items:center!important}.timer-configuration .timer-card>summary>strong,.timer-configuration .timer-preset-card>summary>strong{grid-column:1;grid-row:1}.timer-configuration .timer-card>summary>.timer-edit-cue,.timer-configuration .timer-preset-card>summary>.timer-edit-cue{grid-column:2;grid-row:1;justify-self:end}.timer-configuration .timer-card>summary>span:not(.timer-edit-cue),.timer-configuration .timer-preset-card>summary>span:not(.timer-edit-cue){grid-column:1/-1;grid-row:2;text-align:left}}
.timer-configuration .timer-end-flags{grid-column:1/-1;display:flex;align-items:center;gap:7px 22px;flex-wrap:wrap;margin:2px 0 4px}
.timer-configuration .timer-end-flags .timer-end-toggle{grid-column:auto;white-space:normal}
/* rc154: the manual timer is the direct default editor; presets alone are collapsible. */
.timer-configuration{max-width:none}
.timer-configuration .timer-section{padding:11px 0 13px}
.timer-configuration .timer-section-head{margin-bottom:8px;align-items:center}
.timer-configuration .timer-manual-editor{padding:0!important;margin:0!important;border:0!important}
.timer-configuration .timer-default-duration{margin:0 0 11px;gap:9px}
.timer-configuration .timer-default-duration>span{padding-bottom:8px;margin-right:0;font-weight:600}
.timer-configuration .timer-end-actions{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));align-items:start;gap:6px 12px;margin:4px 0 5px;padding:0;border-left:0}
.timer-configuration .timer-end-title{grid-column:1/-1;font-size:13px;margin:3px 0}
.timer-configuration .timer-end-toggle{grid-column:1/-1;min-height:24px}
.timer-configuration .timer-end-options{grid-column:1/-1;margin:0 0 5px 0;gap:7px 10px;grid-template-columns:repeat(4,minmax(0,1fr))}
.timer-configuration .timer-end-options label{min-width:0}
.timer-configuration .timer-end-options.ha-fields{grid-template-columns:repeat(2,minmax(0,1fr))}
.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2){grid-column:span 2}
.timer-configuration .timer-row{padding:0 0 6px!important}
.timer-configuration .timer-preset-card>summary{min-height:42px;padding:7px 10px}
.timer-configuration .timer-preset-content{padding:8px 10px 10px}
.timer-configuration .timer-preset-main{gap:7px}
.timer-configuration .timer-preset-main>label:first-child{flex:1 1 155px}
.timer-configuration .timer-action-detail{border:0!important}
.timer-configuration .timer-action-detail>.timer-end-actions{margin-top:5px}
.timer-configuration .timer-card-content{padding:0;border:0}
@media(max-width:760px){.timer-configuration .timer-end-options{grid-template-columns:repeat(2,minmax(0,1fr))}.timer-configuration .timer-end-options.ha-fields{grid-template-columns:repeat(2,minmax(0,1fr))}.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2){grid-column:span 1}}
@media(max-width:460px){.timer-configuration .timer-end-options{grid-template-columns:repeat(2,minmax(0,1fr))}.timer-configuration .timer-end-options.ha-fields{grid-template-columns:1fr}.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2){grid-column:span 2}.timer-configuration .timer-default-duration>.timer-time-field{width:74px}.timer-configuration .timer-preset-main>.timer-time-field{width:68px}}

/* rc11: duration and alarm mode share one row; no leftover mode separator. */
.timer-configuration .timer-default-duration,.timer-configuration .timer-preset-main{flex-wrap:wrap;align-items:end;gap:8px 12px}
.timer-configuration .timer-mode-field{flex:0 1 235px;min-width:0;display:flex;flex-direction:column;gap:4px;margin:0!important;font-size:12px;color:var(--muted,#666)}
.timer-configuration .timer-preset-main>label:first-child{flex:1 1 150px;min-width:100px}
.timer-configuration .timer-preset-main>.timer-time-field{flex:0 0 74px}
.timer-configuration .timer-end-actions.has-gong .gong-fields{display:flex;flex-wrap:wrap;align-items:end;gap:7px 10px}
.timer-configuration .gong-fields>label{flex:1 1 155px}
.timer-configuration .gong-fields>p{flex:1 0 100%}
.timer-configuration .timer-end-options.gong-fields label:nth-of-type(2){grid-column:auto}
.timer-configuration .timer-end-options.gong-fields .timer-hint{margin:0}
.timer-configuration .timer-end-options [hidden]{display:none!important}
@media(max-width:600px){.timer-configuration .timer-default-duration>span{flex:1 0 100%;padding-bottom:0}.timer-configuration .timer-preset-main>label:first-child{flex:1 0 100%}.timer-configuration .timer-mode-field{flex:1 1 150px}.timer-configuration .timer-preset-main>.timer-remove{flex:0 0 32px}}
</style>'''


def body(path, key, csrf, language='de', message='', *, ha_states=()):
    en = language == 'en'
    def t(de, eng): return esc(eng if en else de)
    doc = badgeware.load(path)
    cfg = tufty_timer.config(doc, key)
    hardware = badgeware.hardware_type(badgeware.entries(doc)[key])
    is_presto = hardware in ('presto','android')
    tones = available(Path(path).parent)
    speakers_json = json.dumps(cached_outputs(Path(path).parent), ensure_ascii=False).replace('<', r'\u003c')
    out = compact_head('CURNT TIMER', ('web' if badgeware.entries(doc)[key].get('web_remote') else hardware)+'-timer', language) + CSS
    out += '<div class="timer-configuration">'
    if is_presto: out += '<style>.timer-configuration label:has([data-gong-output]),.timer-configuration [data-nfc-gong-hint]{display:none!important}</style>'
    if is_presto: out += '<p class="timer-hint">'+t('Gongziele pro Raum zentral einrichten:','Configure room chime outputs centrally:')+' <a href="/?page=rooms">'+t('Mein Zuhause → Räume','My home → Rooms')+'</a></p>'
    if message:
        out += render_flash_message(message) 

    out += '<form method="post" action="/multi/badgeware/application" id="timer-settings-form">'
    out += '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="badgeware_id" value="'+esc(key)+'"><input type="hidden" name="timer_settings" value="save">'
    from curnt.web_badgeware import selection_item
    out += '<div class="silk-access-list">'+selection_item('timer_enabled',t('Timer aktivieren','Enable timer'),cfg['enabled'],extra_class='timer-enable')+'<input type="hidden" name="timer_shared_present" value="1">'+selection_item('timer_shared',t('Timer im Haushalt teilen','Share timers in household'),cfg['shared'],extra_class='timer-enable')+'</div>'
    external_html=''
    if hardware=='android':
        from curnt.services.external_timers import choices
        sources=choices(ha_states or ()); selected=cfg['external_sources']
        for eid in selected:sources.setdefault(eid,eid)
        external_html+='<details class="timer-section"><summary>'+t('Externe Restlaufzeiten','External countdowns')+'</summary><p class="timer-hint">'+t('Home-Assistant-Timer und Sensoren mit Endzeitpunkt; nur Anzeige, keine Steuerung.','Home Assistant timers and end-time sensors; display only.')+'</p><input type="hidden" name="timer_external_present" value="1">'
        if not sources:external_html+='<p class="timer-hint">'+t('Keine passenden Entitäten gefunden.','No compatible entities found.')+'</p>'
        for eid,name in sources.items():external_html+='<label><input type="checkbox" name="timer_external_source" value="'+esc(eid)+'"'+(' checked' if eid in selected else '')+'> '+esc(name)+'</label>'
        external_html+='</details>'
    out += '<section class="timer-section timer-manual-section"><div class="timer-section-head"><h4>'+t('Manueller Timer','Manual timer')+'</h4><span class="timer-muted">'+t('Standard beim Öffnen','Default when opened')+'</span></div><div class="timer-manual-editor">'
    manual_h, manual_m = duration_parts(cfg['manual_seconds'])
    out += '<div class="timer-default-duration"><span>'+t('Startwert','Default duration')+'</span>'
    out += _time_field('timer_manual_hours', manual_h, 'Stunden', 'Hours', '12', '1', en)
    out += _time_field('timer_manual_minutes', manual_m, 'Minuten', 'Minutes', '59.5', '0.5', en)
    out += _alarm_mode_field('timer_manual_', cfg['manual_alarm'], en) + '</div>'
    out += _end_actions('timer_manual_', cfg['manual_action'], cfg['manual_alarm'], en, tones, is_presto)
    out += '</div></section><section class="timer-section"><div class="timer-section-head"><h4>'+t('Timer-Vorlagen','Timer presets')+' (<span id="timer-row-count">'+str(len(cfg['presets']))+'</span>/8)</h4></div>'
    out += '<div id="timer-rows">'
    for preset in cfg['presets']:
        out += _preset_row(preset, en, tones, is_presto)
    out += '</div><div class="timer-actions"><button class="secondary" type="button" id="timer-add">+ '+t('Vorlage hinzufügen','Add preset')+'</button></div></section>'
    out+=external_html
    out += '<datalist id="timer-ha-entities">'
    for record in ha_states or ():
        eid = str(record.get('entity_id',''))
        if eid.split('.')[0] in ('scene','script','light','switch'):
            label = str((record.get('attributes') or {}).get('friendly_name') or eid)
            out += '<option value="'+esc(eid)+'">'+esc(label)+'</option>'
    out += '</datalist>'
    out += '<datalist id="timer-light-entities">' + ''.join('<option value="'+esc(str(r.get('entity_id','')))+'">'+esc(str((r.get('attributes') or {}).get('friendly_name') or r.get('entity_id','')) )+'</option>' for r in (ha_states or ()) if str(r.get('entity_id','')).startswith('light.')) + '</datalist>'
    out += '<div class="timer-actions"><button type="submit">'+t('Alle Änderungen speichern','Save all changes')+'</button></div></form>'
    out += '<section class="timer-section"><details class="timer-card"><summary><strong>'+t('Klangdateien','Sound files')+'</strong><span>'+t('Eigene MP3 hochladen','Upload your MP3')+'</span></summary><div class="timer-card-content">'
    out += '<p class="timer-hint">'+t('Optional: Einen eigenen kurzen MP3-Ton für Alarmaktionen hochladen. Audioausgaben werden unter Mein Zuhause → Integrationen gesucht und stehen allen Timern zur Verfügung.', 'Optional: Upload a short MP3 sound for alarms. Discover audio outputs under My home → Integrations; they will be available to all timers.')+'</p>'
    out += '<form method="post" action="/multi/badgeware/timer-audio-upload" enctype="multipart/form-data" class="timer-audio-upload">'
    out += '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="badgeware_id" value="'+esc(key)+'">'
    out += '<label>'+t('MP3 auswählen (max. 128 KiB)','Choose MP3 (max. 128 KiB)')+'<input type="file" name="timer_audio_upload" accept="audio/mpeg,.mp3" required></label>'
    out += '<button class="secondary" type="submit">'+t('Hochladen','Upload')+'</button></form></div></details></section></div>'
    out += '<template id="timer-row-template">'+_preset_row({'name':'','seconds':300,'action':{'type':'none','entity':''},'alarm':{'mode':'once','repeat':10,'speaker':'','restore':True,'tone':'none'}}, en, tones, is_presto)+'</template>'
    out += '''<script>(()=>{
const form=document.querySelector('#timer-settings-form');if(!form)return;
const rows=form.querySelector('#timer-rows'),count=form.querySelector('#timer-row-count');
function sync(panel){
 if(!panel)return;
 const enabled=(name)=>panel.querySelector('[data-toggle="'+name+'"]')?.checked;
 panel.classList.toggle('has-gong',!!enabled('gong'));
 const useNfc=panel.querySelector('[data-gong-output]')?.value==='nfc';
 const speakerLabel=panel.querySelector('[data-speaker-label]');
 if(speakerLabel)speakerLabel.textContent=useNfc?speakerLabel.dataset.nfc:speakerLabel.dataset.fixed;
 const hint=panel.querySelector('[data-nfc-gong-hint]');if(hint)hint.hidden=!useNfc;
 const restoreSetting=panel.querySelector('[data-restore-setting]');if(restoreSetting&&useNfc)restoreSetting.closest('label').hidden=false;
 panel.classList.toggle('has-light',!!enabled('light'));
 panel.classList.toggle('has-ha',!!enabled('ha'));
 panel.classList.toggle('is-ack',panel.parentElement.querySelector('[data-timer-mode]')?.value==='ack');
 // Keep all row-aligned fields in the POST. Inactive extras are represented
 // as the canonical no-op values, preserving the server's existing schema.
 panel.querySelector('[data-field="tone"]')?.setAttribute('name',panel.dataset.prefix+'tone');
 const tone=panel.querySelector('[data-field="tone"]');
 if(tone){const stored=panel.querySelector('[data-field="tone_saved"]');if(stored){
   if(enabled('gong')){if(tone.value==='none')tone.value=stored.value==='none'?'gong':stored.value;stored.value=tone.value;}
   else {if(tone.value!=='none')stored.value=tone.value;tone.value='none';}
 }}
 const entity=panel.querySelector('[data-field="light_entity"]');
 const entitySaved=panel.querySelector('[data-field="light_saved"]');
 if(entity&&entitySaved){if(enabled('light')){if(!entity.value)entity.value=entitySaved.value;}else {if(entity.value)entitySaved.value=entity.value;entity.value='';}}
 const action=panel.querySelector('[data-field="action"]');
 const actionSaved=panel.querySelector('[data-field="action_saved"]');
 if(action&&actionSaved){if(enabled('ha')){if(action.value==='none')action.value=actionSaved.value==='none'?'scene':actionSaved.value;actionSaved.value=action.value;}
 else {if(action.value!=='none')actionSaved.value=action.value;action.value='none';}}
}
function refresh(){count.textContent=String(rows.children.length);form.querySelector('#timer-add').disabled=rows.children.length>=8;}
form.querySelector('#timer-add').addEventListener('click',()=>{
 if(rows.children.length>=8)return;
 rows.insertAdjacentHTML('beforeend',document.querySelector('#timer-row-template').innerHTML);
 rows.lastElementChild.querySelector('.timer-preset-card').open=true;
 sync(rows.lastElementChild.querySelector('.timer-end-actions'));refresh();
});
rows.addEventListener('click',e=>{const b=e.target.closest('.timer-remove');if(b){b.closest('.timer-row').remove();refresh();}});
form.querySelectorAll('.timer-end-actions').forEach(sync);
form.addEventListener('change',e=>{
 const panel=e.target.closest('.timer-end-actions')||(e.target.matches('[data-timer-mode]')?e.target.closest('.timer-manual-editor,.timer-preset-content')?.querySelector('.timer-end-actions'):null);if(!panel)return;
 if(e.target.matches('[data-field="tone"]'))panel.querySelector('[data-field="tone_saved"]').value=e.target.value;
 if(e.target.matches('[data-field="light_entity"]'))panel.querySelector('[data-field="light_saved"]').value=e.target.value;
 if(e.target.matches('[data-field="action"]'))panel.querySelector('[data-field="action_saved"]').value=e.target.value;
 sync(panel);
});
form.addEventListener('invalid',e=>{
 let d=e.target.closest('details');while(d){d.open=true;d=d.parentElement.closest('details');}
},true);
form.addEventListener('submit',()=>form.querySelectorAll('.timer-end-actions').forEach(sync));
try {
const speakers=__CURNT_SPEAKERS_JSON__;
 const fillSpeakers=(panel)=>{for(const select of panel.querySelectorAll('[data-speaker-choice]')){
   const previous=select.value;
   for(const item of speakers){
     if(!item.location||!item.name)continue;
     let option=Array.from(select.options).find(o=>o.value===item.location);
     if(!option){option=document.createElement('option');option.value=item.location;select.append(option);}
     option.textContent=(item.source==='ha'?'HA · ':'Raumfeld · ')+item.name+(item.mode==='announce'?' · Ansage':item.mode==='direct'?' · MP3':'');
   }
   select.value=previous;
   const restore=select.closest('.timer-end-actions')?.querySelector('[data-restore-setting]');
   const change=()=>{const chosen=speakers.find(s=>s.location===select.value);
     if(restore)restore.closest('label').hidden=select.closest('.timer-end-actions')?.querySelector('[data-gong-output]')?.value!=='nfc'&&!!chosen&&chosen.source==='ha';};
   select.addEventListener('change',change);select.closest('.timer-end-actions')?.querySelector('[data-gong-output]')?.addEventListener('change',change);change();
 }};
 fillSpeakers(form);form.querySelector('#timer-add').addEventListener('click',()=>fillSpeakers(rows.lastElementChild));
} catch(e) {}
refresh();
})();</script>'''
    return (out + '</section>').replace('__CURNT_SPEAKERS_JSON__', speakers_json)


def _action_select(name, selected, en):
    options = ''.join('<option value="'+key+'"'+(' selected' if key==selected else '')+'>'+esc(english if en else german)+'</option>' for key, german, english in ACTION_LABELS)
    return '<label>'+('Action' if en else 'Aktion')+'<select aria-label="'+('End action' if en else 'Ablaufaktion')+'" name="'+name+'">'+options+'</select></label>'


def _time_field(name, value, german, english, maximum, step, en):
    title = esc(english if en else german)
    return ('<label class="timer-time-field"><span>'+title+'</span>'
            '<input type="number" name="'+name+'" min="0" max="'+maximum+'" step="'+step+'"'
            ' required aria-label="'+title+'" value="'+esc(value)+'"></label>')


def _action_summary(action, alarm, en):
    alarm = tufty_timer._alarm(alarm)
    parts = []
    if alarm['tone'] != 'none' and (alarm['speaker'] or alarm['output']=='nfc'):
        parts.append('Chime' if en else 'Gong')
    if alarm['light']['entity']:
        parts.append('Light' if en else 'Licht')
    if action.get('type', 'none') != 'none':
        parts.append('Home Assistant')
    return ' + '.join(parts) if parts else ('No end action' if en else 'Keine Ablaufaktion')


def _preset_row(p, en, tones=None, is_presto=False):
    action = p.get('action') or {'type':'none', 'entity':''}
    h, m = duration_parts(p.get('seconds',300))
    return ('<div class="timer-row"><details class="timer-preset-card"><summary><strong>'+esc(p.get('name','') or ('New timer' if en else 'Neue Vorlage'))+'</strong><span>'+str(int(p.get('seconds',300))//3600)+' h '+str((int(p.get('seconds',300))%3600)//60)+' min · '+esc(_action_summary(action,p.get('alarm') or {},en))+'</span><span class="timer-edit-cue"><span class="timer-edit-closed">▸ '+('Edit' if en else 'Bearbeiten')+'</span><span class="timer-edit-open">▾ '+('Close' if en else 'Schließen')+'</span></span></summary><div class="timer-preset-content">'
            '<div class="timer-preset-main"><label>'+('Name' if en else 'Name')+'<input name="timer_name" maxlength="30" required value="'+esc(p.get('name',''))+'"></label>'
            + _time_field('timer_hours', h, 'Stunden', 'Hours', '12', '1', en)
            + _time_field('timer_minutes', m, 'Minuten', 'Minutes', '59.5', '0.5', en)
            + _alarm_mode_field('timer_', p.get('alarm') or {}, en)
            + '<button type="button" class="timer-remove secondary" aria-label="'+('Remove timer' if en else 'Timer entfernen')+'">×</button></div>'
            + _end_actions('timer_', action, p.get('alarm') or {}, en, tones, is_presto)
            + '</div></details></div>')


def _alarm_mode_field(prefix, alarm, en):
    alarm = tufty_timer._alarm(alarm)
    t = lambda de, eng: esc(eng if en else de)
    modes = (('once', t('Einmalig','Once')), ('ack', t('Bis zur Quittierung','Until acknowledged')))
    options = ''.join('<option value="'+code+'"'+(' selected' if alarm['mode']==code else '')+'>'+label+'</option>' for code,label in modes)
    return '<label class="timer-mode-field">'+t('Alarmverhalten','Alarm behavior')+'<select name="'+prefix+'mode" data-timer-mode>'+options+'</select></label>'


def _end_actions(prefix, action, alarm, en, tones=None, is_presto=False):
    alarm = tufty_timer._alarm(alarm)
    def t(de, english): return esc(english if en else de)
    light = alarm['light']
    output = alarm['output']
    if output == 'legacy': output = 'nfc' if alarm['speaker'] else 'fixed'
    if is_presto: output='fixed'
    gong_on = alarm['tone'] != 'none' and (output=='nfc' or bool(alarm['speaker']))
    ha_on = action.get('type','none') != 'none'
    light_on = bool(light['entity'])
    def checkbox(kind, checked, label):
        return ('<label class="timer-end-toggle"><input type="checkbox" data-toggle="'+kind+'"'
                + (' checked' if checked else '') + '> '+label+'</label>')
    reps = ''.join('<option value="'+str(v)+'"'+(' selected' if alarm['repeat']==v else '')+'>'+str(v)+' s</option>' for v in tufty_timer.REPEAT_OPTIONS)
    files = ''.join('<option value="'+esc(r['id'])+'"'+(' selected' if alarm['tone']==r['id'] else '')+'>'+esc(t('Kein Gong','No chime') if r['id']=='none' else r['name'])+'</option>' for r in (tones or [{'id':'none','name':'Kein Gong'}, {'id':'gong','name':'CURNT Gong'}]))
    def select(name, options, label, data=''):
        return '<label>'+label+'<select name="'+prefix+name+'"'+data+'>'+options+'</select></label>'
    restore = '<option value="1"'+(' selected' if alarm['restore'] else '')+'>'+t('Ja','Yes')+'</option><option value="0"'+(' selected' if not alarm['restore'] else '')+'>'+t('Nein','No')+'</option>'
    lightopts=lambda attr,options: ''.join('<option value="'+str(v)+'"'+(' selected' if light[attr]==v else '')+'>'+ (t('Bis Quittierung','Until acknowledged') if v=='ack' else str(v)+ ('×' if attr=='cycles' else ' s')) +'</option>' for v in options)
    result = '<div class="timer-end-actions'+(' has-gong' if gong_on else '')+(' has-light' if light_on else '')+(' has-ha' if ha_on else '')+(' is-ack' if alarm['mode']=='ack' else '')+'" data-prefix="'+prefix+'">'
    result += '<strong class="timer-end-title">'+t('Bei Ablauf','When timer ends')+'</strong>'
    result += '<div class="timer-end-flags">'+checkbox('gong',gong_on,t('Gong abspielen','Play chime'))+checkbox('light',light_on,t('Lichtsequenz ausführen','Run light sequence'))+checkbox('ha',ha_on,t('Home-Assistant-Aktion ausführen','Run Home Assistant action'))+'</div>'
    result += '<div class="timer-end-options gong-fields">'
    result += '<input type="hidden" data-field="tone_saved" value="'+esc(alarm['tone'])+'">'
    result += select('tone',files,t('Klangdatei','Sound file'),' data-field="tone"')
    # Preserve the selected transport identifier (legacy UPnP URL or HA entity).
    # Human-readable names are resolved from the master-wide audio registry.
    speaker_value = esc(alarm['speaker'])
    speaker_options = '<option value="">'+t('Kein Lautsprecher','No speaker')+'</option>'
    if speaker_value:
        speaker_options += '<option selected value="'+speaker_value+'">'+t('Zuletzt gewähltes Gerät','Previously selected speaker')+'</option>'
    output_opts = ''.join('<option value="'+v+'"'+(' selected' if output==v else '')+'>'+label+'</option>' for v,label in ((('fixed',t('Fester Lautsprecher','Fixed speaker')),) if is_presto else (('fixed',t('Fester Lautsprecher','Fixed speaker')),('nfc',t('NFC-Lautsprecher bevorzugen','Prefer NFC speaker')))))
    result += select('output',output_opts,t('Ausgabemodus','Output mode'),' data-gong-output')
    result += '<label><span data-speaker-label data-fixed="'+t('Lautsprecher','Speaker')+'" data-nfc="'+t('Fallback-Lautsprecher','Fallback speaker')+'">'+(t('Fallback-Lautsprecher','Fallback speaker') if output=='nfc' else t('Lautsprecher','Speaker'))+'</span><select data-speaker-choice name="'+prefix+'speaker">'+speaker_options+'</select></label>'
    result += '<label class="timer-gong-repeat">'+t('Gong alle','Repeat chime')+'<select name="'+prefix+'repeat">'+reps+'</select></label>'
    result += select('restore',restore,t('Musik danach fortsetzen (wenn unterstützt)','Resume music where supported'),' data-restore-setting')
    result += '<p data-nfc-gong-hint class="timer-hint" style="grid-column:1/-1"'+(' hidden' if output!='nfc' else '')+'>'+t('Beim Start wird der Lautsprecher des NFC-Tags gewählt. Ohne Zuordnung gilt der Fallback; ohne Fallback bleibt der Gong stumm.','At start, the NFC tag speaker takes priority. Without an assignment, the fallback is used; without a fallback, no chime plays.')+'</p>'
    result += '</div>'
    result += '<div class="timer-end-options light-fields"><input type="hidden" data-field="light_saved" value="'+esc(light['entity'])+'">'
    result += '<label>'+t('Licht','Light')+'<input data-field="light_entity" name="'+prefix+'light_entity" list="timer-light-entities" value="'+esc(light['entity'])+'" placeholder="light.wohnzimmer"></label>'
    result += select('light_on',lightopts('on',tufty_timer.LIGHT_SECONDS),t('An (Sek.)','On (sec.)'))
    result += select('light_off',lightopts('off',tufty_timer.LIGHT_SECONDS),t('Aus (Sek.)','Off (sec.)'))
    result += select('light_cycles',lightopts('cycles',tufty_timer.LIGHT_CYCLES),t('Wiederholen','Repeat'))
    result += '</div>'
    result += '<div class="timer-end-options ha-fields"><input type="hidden" data-field="action_saved" value="'+esc(action.get('type','none'))+'">'
    result += _action_select(prefix+'action',action.get('type','none'),en).replace('<select ', '<select data-field="action" ',1)
    result += '<label>'+t('HA-Entität','HA entity')+'<input name="'+prefix+'entity" list="timer-ha-entities" value="'+esc(action.get('entity',''))+'" placeholder="scene. / script."></label></div>'
    result += '</div>'
    return result
