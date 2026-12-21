"""Master Hue connection and music-specific ambience configuration."""
from __future__ import annotations
import html
import json
from pathlib import Path
from curnt.services import hue_ambient as hue
from curnt.services import hue_bridge as bridge
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt.services.spotify_runtime import read_snapshot, runtime_dir


def esc(value): return html.escape(str(value),quote=True)


def fields(csrf,page,device=''):
    return (f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="return_page" value="{esc(page)}">'
            f'<input type="hidden" name="current_device_id" value="{esc(device)}">')


def system_section(private,csrf,language='de'):
    t=lambda de,en: esc(en if language=='en' else de)
    hidden=fields(csrf,'integrations')
    out=['<section id="hue-system"><h3>Philips Hue</h3>']
    try: doc=bridge.load(private)
    except (OSError,ValueError):
        return ''.join(out)+f'<p class="hint">{t("Hue-Konfiguration ungültig.","Invalid Hue configuration.")}</p></section>'
    conn=doc['connection']
    out.append('<p class="hint">'+t('Optional · lokale Hue-API v2 (Bridge / Bridge Pro), unabhängig von Home Assistant.','Optional · local Hue API v2 (Bridge / Bridge Pro), independent of Home Assistant.')+'</p>')
    if conn:
        out.append(f'<p><b>{t("Gekoppelt","Paired")}</b> · {esc(conn.get("ip",""))} · {len(doc["inventory"])} {t("Räume/Zonen","rooms/zones")}</p>')
    out.append('<form method="post" action="/system/hue/pair">'+hidden+'<div class="compact-form-row"><label>'+t('IP-Adresse der Bridge','Bridge IP address')+f'<input name="hue_ip" value="{esc(conn.get("ip",""))}" placeholder="192.168.1.20" required autocomplete="off" inputmode="decimal"></label><button type="submit">'+t('Adresse aktualisieren' if conn else 'Bridge koppeln','Update address' if conn else 'Pair bridge')+'</button></div></form>')
    if not conn: out.append('<p class="hint">'+t('Drücke zuerst die Kopplungstaste an der Bridge und klicke dann auf „Bridge koppeln“.','Press the bridge link button, then click “Pair bridge”.')+'</p>')
    else:
        out.append('<div class="test-grid"><form method="post" action="/system/hue/refresh">'+hidden+'<button type="submit" class="secondary">'+t('Verbindung prüfen & Lampen erkennen','Test connection & discover lights')+'</button></form><form method="post" action="/system/hue/disconnect">'+hidden+'<button type="submit" class="secondary">'+t('Trennen','Disconnect')+'</button></form></div>')
        out.append('<p class="hint">'+t('Zum Trennen zuerst die Hue-Ausgaben in den jeweiligen Modulen deaktivieren. Den CURNT-Zugang kannst du anschließend auch in Hue entfernen.','Disable Hue outputs in their modules before disconnecting. You can then remove CURNT application access in Hue.')+'</p>')
    out.append('</section>')
    return ''.join(out)


STATUS={'active':('Aktiv','Active'),'starting':('Wird gestartet','Starting'),'idle':('Bereit','Ready'),'source_unavailable':('Musikquelle nicht verfügbar','Music source unavailable'),'not_playing':('Keine aktive Wiedergabe','No active playback'),'other_device':('Wiedergabe auf anderem Gerät','Playing on another device'),'stale_playback':('Wiedergabedaten veraltet','Playback data stale'),'bridge_unavailable':('Bridge nicht erreichbar · wartet','Bridge unavailable · waiting'),'retry_wait':('Wartet auf erneuten Versuch','Waiting to retry'),'manual_override':('Manuell beendet · wartet auf Wiedergabeende','Manual override · waiting for playback to end'),'waiting_cover':('Wartet auf Cover','Waiting for artwork'),'waiting_lights':('Keine verfügbaren Leuchten','No available lights'),'refresh_required':('Lampenliste aktualisieren','Refresh light inventory'),'error':('Fehler · siehe CURNT-Log','Error · see CURNT log')}


HUE_ROOM_CSS = r"""
#hue-room-ambient{max-width:760px;margin:0 auto;min-width:0}
#hue-room-ambient h3{margin:0 0 6px}
#hue-room-ambient .hint{font-size:.78rem;line-height:1.45;margin:0 0 8px;overflow-wrap:anywhere}
#hue-room-ambient details.hue-room{padding:0!important;margin:0!important;border:0!important;border-bottom:1px solid var(--line)!important;background:none!important}
#hue-room-ambient details.hue-room:last-child{border-bottom:0!important}
#hue-room-ambient .hue-room>summary{cursor:pointer;padding:12px 0!important;display:list-item;list-style-position:inside;font-weight:600;overflow-wrap:anywhere}
#hue-room-ambient .hue-summary{display:inline-flex;vertical-align:middle;align-items:baseline;justify-content:space-between;gap:6px 12px;width:calc(100% - 1.5em);min-width:0}
#hue-room-ambient .hue-type,#hue-room-ambient .hue-status{color:var(--muted);font-size:.76rem;font-weight:400}
#hue-room-ambient .hue-status{text-align:right}
#hue-room-ambient .hue-room form{display:grid!important;gap:12px;margin:0 0 15px!important;padding:0!important;min-width:0}
#hue-room-ambient .hue-grid,#hue-room-ambient .hue-levels{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 16px;align-items:end;min-width:0}
#hue-room-ambient .hue-levels{max-width:420px}
#hue-room-ambient .hue-field{display:grid!important;grid-template-rows:auto auto;gap:5px;min-width:0;margin:0!important}
#hue-room-ambient .hue-field label{display:block!important;margin:0!important;font-size:.8rem;line-height:1.35;font-weight:600;overflow-wrap:anywhere}
#hue-room-ambient .hue-field :is(input,select){display:block!important;width:100%!important;max-width:100%!important;min-width:0!important;box-sizing:border-box;margin:0!important;min-height:40px;padding:8px!important;font:inherit;font-size:.86rem}
#hue-room-ambient label.hue-check{display:flex!important;align-items:center;gap:7px;line-height:1.35;margin:0!important;min-width:0;font-size:.84rem;overflow-wrap:anywhere}
#hue-room-ambient .hue-check input{width:auto!important;margin:0!important;flex:none}
#hue-room-ambient .hue-lamps,#hue-room-ambient .hue-options{display:flex!important;gap:8px 18px;flex-wrap:wrap;align-items:center;min-width:0}
#hue-room-ambient .hue-light-label{font-size:.8rem;font-weight:600;margin-bottom:7px}
#hue-room-ambient .hue-footer{display:flex!important;gap:12px 18px;flex-wrap:wrap;align-items:center;justify-content:space-between}
#hue-room-ambient .hue-footer button{width:auto!important;margin:0!important;min-height:40px;padding:8px 14px!important;font-size:.84rem!important}
@media(max-width:520px){#hue-room-ambient .hue-grid{grid-template-columns:minmax(0,1fr)}#hue-room-ambient .hue-options{flex-direction:column;align-items:flex-start}#hue-room-ambient .hue-summary{align-items:flex-start}#hue-room-ambient .hue-status{max-width:48%}}
"""


def music_options(private,ha_states,configured=()):
    from curnt.services.spotify_direct import authorized_client_id
    options={}; sources={}
    configured=set(configured)
    from curnt.services import badgeware
    try:
        doc=badgeware.load(Path(private)/'tufty_music.json')
        configured.update(str(item.get('entity_id') or doc.get('entity_id') or '') for item in badgeware.entries(doc).values() if item.get('provider','home_assistant')=='home_assistant')
    except (OSError,ValueError,TypeError): pass
    # Full master also has a music entity in its existing config.
    try:
        import tomllib
        config=tomllib.loads((Path(private)/'config.toml').read_text())
        configured.add(str(config.get('entities',{}).get('spotify_entity') or ''))
    except (OSError,ValueError,TypeError): pass
    from curnt.services.raumfeld_radio import all_rooms
    radio_rooms=all_rooms(private)
    if authorized_client_id(Path(private)/'spotify_direct_tokens.json') or radio_rooms:
        options[DIRECT_ENTITY_ID]='Spotify Web API' if not radio_rooms else 'CURNT Music (Spotify / Radio)'
        snap=read_snapshot(private).get('entity') or {}
        sources[DIRECT_ENTITY_ID]=list(dict.fromkeys(source_names(snap.get('attributes') or {})+radio_rooms))
    for state in ha_states:
        if not isinstance(state,dict): continue
        eid=str(state.get('entity_id','')); a=state.get('attributes') or {}
        if not eid.startswith('media_player.'): continue
        name=str(a.get('friendly_name') or eid)
        if eid not in configured and 'spotify' not in (eid+' '+name+' '+str(a.get('app_name',''))).casefold(): continue
        options[eid]=name+' · Home Assistant'
        sources[eid]=source_names(a)
    return options,sources


def source_names(a):
    values=a.get('source_list') or []
    if not isinstance(values,(list,tuple)): values=[]
    return sorted({v for v in [*values,a.get('source')] if isinstance(v,str) and v and v!='all'},key=str.casefold)


def room_section(private,csrf,language='de',*,ha_states=(),device='',collapse=False):
    t=lambda de,en: esc(en if language=='en' else de)
    hidden=fields(csrf,'rooms')
    out=['<div id="hue-room-ambient"><h3>'+t('Ambient-Beleuchtung · Philips Hue','Ambient lighting · Philips Hue')+'</h3>']
    try: doc=hue.load(private)
    except (OSError,ValueError): return ''.join(out)+'<p class="hint">'+t('Hue-Konfiguration ungültig.','Invalid Hue configuration.')+'</p></div>'
    if not doc['connection']:
        return ''.join(out)+'<p class="hint">'+t('Albumcover-Farben im Raum. Zuerst ','Album artwork colours in the room. First ')+f'<a href="/?page=integrations#hue-system">{t("Philips Hue koppeln","pair Philips Hue")}</a>.</p></div>'
    out.append('<p class="hint">'+t('Coverfarben für die Räume und Zonen der Hue-Bridge, unabhängig von Displays und Fernbedienungen.','Artwork colours for Hue bridge rooms and zones, independently of displays and remotes.')+' · <a href="/?page=integrations#hue-system">'+t('Bridge verwalten','Manage bridge')+'</a></p>')
    try:
        info=json.loads((runtime_dir(private)/'hue_ambient_status.json').read_text())
        statuses=info['rooms'] if info.get('bridge_id')==doc['connection']['id'] else {}
    except (OSError,ValueError,KeyError,TypeError): statuses={}
    options,sources=music_options(private,ha_states,{c.get('entity') for c in doc['rooms'].values()})
    if not options: out.append('<p class="hint">'+t('Keine Musikquelle verfügbar. Spotify oder Home Assistant unter Integrationen einrichten.','No music source available. Configure Spotify or Home Assistant in Integrations.')+'</p>')
    def field(name,label,control,uid):
        return f'<div class="hue-field"><label for="{uid}">{label}</label>{control}</div>'
    def select(name,uid,choices,current,placeholder,attrs=''):
        values=dict(choices)
        if current and current not in values: values[current]=current+' · '+t('derzeit nicht verfügbar','currently unavailable')
        return f'<select name="{name}" id="{uid}" {attrs}>' + ''.join(f'<option value="{esc(k)}"{" selected" if k==current else ""}>{esc(v)}</option>' for k,v in [('',placeholder),*values.items()])+'</select>'
    from curnt.services import badgeware
    room_choices={k:r['name'] for k,r in badgeware.load(Path(private)/'tufty_music.json').get('room_control_rooms',{}).items()}
    groups={**doc['inventory']}
    for rid,cfg in doc['rooms'].items():
        if rid not in groups: groups[rid]={'name':cfg.get('name',rid),'type':'missing','lights':{}}
    if not groups: out.append('<p class="hint">'+t('Keine kompatiblen Farblichter gefunden. Lampenliste unter Integrationen aktualisieren.','No compatible colour lights found. Refresh the inventory under Integrations.')+'</p>')
    def chk(name,label,on,value='1'):
        return f'<label class="hue-check"><input type="checkbox" name="{name}" value="{esc(value)}"{" checked" if on else ""}>{label}</label>'
    for rid,g in sorted(groups.items(),key=lambda i:(i[1].get('type',''),i[1].get('name','').casefold())):
        cfg=doc['rooms'].get(rid,{})
        enabled=bool(cfg.get('enabled'))
        status=t(*STATUS.get(statuses.get(rid),('Bereit','Ready'))) if enabled else t('Aus','Off')
        out.append(f'<details class="hue-room"{" open" if enabled and not collapse else ""}><summary><span class="hue-summary"><span>{esc(g["name"])} <span class="hue-type">· {t("Zone","Zone") if g["type"]=="zone" else t("Raum","Room")}</span></span><span class="hue-status">{status}</span></span></summary><form method="post" action="/music/hue/room">{hidden}<input type="hidden" name="hue_room" value="{esc(rid)}">')
        out.append(chk('hue_enabled',t('Albumcover-Beleuchtung aktivieren','Enable album artwork lighting'),enabled))
        if g['type']=='missing':
            out.append('<p class="hint">'+t('Raum nicht mehr vorhanden. Bitte deaktivieren.','Room no longer available. Please disable.')+'</p>')
        uid='hue-'+esc(rid)
        out.append(field('hue_curnt_room',t('In CURNT.ROOM bedienbar','Control in CURNT.ROOM'),select('hue_curnt_room',uid+'-curnt-room',room_choices.items(),cfg.get('curnt_room',''),t('Nicht verknüpft','Not linked')),uid+'-curnt-room'))
        entity=cfg.get('entity',''); source=cfg.get('source','')
        source_map={k:list(v) for k,v in sources.items()}
        if source: source_map.setdefault(entity,[]); source_map[entity]=list(dict.fromkeys([*source_map[entity],source]))
        room_player=t('Eigener Raumplayer (ohne Gerätefilter)','Room-specific player (no device filter)')
        choices=[(v,v) for v in source_map.get(entity,[])]
        if entity.startswith('media_player.'):
            choices.append(('__room_player__',room_player))
        selected_source=source or ('__room_player__' if entity.startswith('media_player.') and 'source' in cfg else '')
        source_select=select('hue_source',uid+'-source',choices,selected_source,'— '+t('Bitte auswählen','Select')+' —',f'data-room-player="{room_player}"')
        entity_select=select('hue_entity',uid+'-entity',options.items(),entity,'— '+t('Bitte auswählen','Select')+' —',f'data-hue-source-map="{esc(json.dumps(source_map,ensure_ascii=False))}"')
        out.append('<div class="hue-grid">'+field('hue_entity',t('Musikquelle','Music source'),entity_select,uid+'-entity')+field('hue_source',t('Wiedergabegerät','Playback device'),source_select,uid+'-source')+'</div>')
        out.append('<div><div class="hue-light-label">'+t('Leuchten','Lights')+'</div><div class="hue-lamps">'+''.join(chk('hue_light',esc(name),lrid in cfg.get('lights',[]),lrid) for lrid,name in g['lights'].items())+'</div></div>')
        out.append('<div class="hue-levels">'+field('hue_brightness',t('Helligkeit (%)','Brightness (%)'),f'<input id="{uid}-brightness" type="number" name="hue_brightness" min="1" max="100" value="{esc(cfg.get("brightness",35))}" required>',uid+'-brightness')+field('hue_speed',t('Farbwechsel (%)','Colour cycle (%)'),f'<input id="{uid}-speed" type="number" name="hue_speed" min="0" max="100" value="{esc(cfg.get("speed",35))}" required>',uid+'-speed')+'</div>')
        out.append('<p class="hint">'+t('0 = statisch · 1–100 = langsam bis schnell.','0 = static · 1–100 = slow to fast.')+'</p>')
        out.append('<div class="hue-footer"><div class="hue-options">'+chk('hue_only_on',t('Nur eingeschaltete Lampen','Only lights already on'),cfg.get('only_on',True))+chk('hue_restore',t('Lichtzustand wiederherstellen','Restore light state'),cfg.get('restore',True))+'</div>')
        out.append('<button type="submit">'+t('Speichern','Save')+'</button></div></form></details>')
    return ''.join(out)+'</div>'


HUE_ROOM_JS = r"""
document.querySelectorAll('#hue-room-ambient select[data-hue-source-map]').forEach(entity=>{
 const source=entity.form.elements.hue_source, placeholder=source.options[0].textContent;
 const map=JSON.parse(entity.dataset.hueSourceMap);
 function sync(reset){const old=reset?'':source.value; source.replaceChildren(new Option(placeholder,''));
  for(const name of map[entity.value]||[])source.add(new Option(name,name));
  if(entity.value.startsWith('media_player.'))source.add(new Option(source.dataset.roomPlayer,'__room_player__'));
  source.value=old; if(source.selectedIndex<0)source.selectedIndex=0;
  source.required=entity.form.elements.hue_enabled.checked;
  entity.required=entity.form.elements.hue_enabled.checked;
 }
 entity.addEventListener('change',()=>sync(true));entity.form.elements.hue_enabled.addEventListener('change',()=>sync(false));sync(false);
});
"""


def handle(handler,private,form):
    def first(key,default=''):
        return str((form.get(key) or [default])[0]).strip()
    path=handler.path
    if path=='/modules/hue':
        from curnt.services import hue_modules
        from curnt.web_setup import CONFIG_PATH, read_private
        from curnt.web_context import device_context
        from curnt.module_sdk.registry import ModuleRegistry
        device=first('current_device_id'); module=first('hue_module')
        if not device: raise ValueError('CURNT auswählen.')
        selected,data=device_context(CONFIG_PATH,read_private(),device)
        if selected.device_id!=device: raise ValueError('Unbekanntes CURNT.')
        if module!='spotify':
            manifest=ModuleRegistry(Path(private)/'modules').get_cached(module)
            if manifest is None or not (manifest.hue_effect or manifest.hue_state is not None):
                raise ValueError('Modul bietet keine Hue-Ausgabe an.')
        hue_modules.configure(private,device,module,enabled=first('hue_enabled')=='1',group=first('hue_room'),lights=form.get('hue_light',[]),brightness=int(first('hue_brightness','35')),speed=int(first('hue_speed','0')),only_on=first('hue_only_on')=='1',restore=first('hue_restore')=='1')
        handler.send_json({'ok':True}); return
    if path=='/system/hue/pair': bridge.pair(private,first('hue_ip')); message='Hue Bridge gekoppelt.'
    elif path=='/system/hue/refresh': bridge.refresh(private); message='Hue-Verbindung geprüft; Räume und Lampen aktualisiert.'
    elif path=='/system/hue/disconnect': bridge.disconnect(private); message='Hue Bridge getrennt.'
    elif path in {'/system/hue/room','/music/hue/room'}:
        from curnt.edition import is_core
        from curnt.services import badgeware
        link=first('hue_curnt_room') if 'hue_curnt_room' in form else None
        if link and link not in badgeware.load(Path(private)/'tufty_music.json').get('room_control_rooms',{}):
            raise ValueError('CURNT-Raum nicht vorhanden.')
        if not is_core() and not link and first('hue_enabled')=='1':
            raise ValueError('Bitte einen CURNT-Raum zuordnen oder die Hue-Ausgabe im jeweiligen Modul konfigurieren.')
        entity=first('hue_entity'); source=first('hue_source'); enabled=first('hue_enabled')=='1'
        if path=='/music/hue/room' and enabled and not source: raise ValueError('Bitte ein Wiedergabegerät oder einen eigenen Raumplayer auswählen.')
        if source=='__room_player__':
            if not entity.startswith('media_player.'): raise ValueError('Eigener Raumplayer ist nur mit Home Assistant möglich.')
            source=''
        hue.configure(private,first('hue_room'),enabled=enabled,entity=entity,source=source,lights=form.get('hue_light',[]),brightness=int(first('hue_brightness')),speed=int(first('hue_speed')),only_on=first('hue_only_on')=='1',restore=first('hue_restore')=='1',curnt_room=link)
        message='Room Ambient gespeichert.'
    else: raise ValueError('Unknown Hue action')
    handler.action_redirect(message,page="rooms" if path in {'/system/hue/room','/music/hue/room'} else "integrations")


def module_section(private,device,module,csrf,language='de',*,config=None):
    """Inline controls with an independent HTML form owner, not a nested form."""
    t=lambda de,en: esc(en if language=='en' else de)
    heading='<div class="module-flow-step hue-module"><h3>Philips Hue · '+t('Raumbeleuchtung','Room lighting')+'</h3>'
    try: doc=bridge.load(private)
    except (OSError,ValueError): return heading+'<p class="hint">'+t('Hue-Konfiguration ungültig.','Invalid Hue configuration.')+'</p></div>',''
    if not doc['connection']:
        return heading+'<p class="hint"><a href="/?page=integrations#hue-system">'+t('Hue am Master koppeln','Pair Hue on the master')+'</a></p></div>',''
    cfg=doc.get('outputs',{}).get(device,{}).get(module,{})
    # Old settings remain visible as an explicit prefill, not an implicit claim.
    legacy={}
    if module=='spotify' and not cfg:
        from curnt.services.hue_modules import music_source
        entity,source=music_source(config or {})
        matches=[(r,c) for r,c in doc['rooms'].items() if c.get('entity')==entity and c.get('source','')==source]
        if len(matches)==1:
            r,c=matches[0];legacy={**c,'group':r,'enabled':False}
    view=cfg or legacy
    fid='hue-output-'+esc(module)
    form=f'<form id="{fid}" method="post" action="/modules/hue" data-hue-output-form hidden>'+fields(csrf,'modules',device)+f'<input type="hidden" name="hue_module" value="{esc(module)}"></form>'
    attr=f' form="{fid}"'
    def chk(name,label,on,value='1'):
        return f'<label class="hue-check"><input type="checkbox"{attr} name="{name}" value="{esc(value)}"{" checked" if on else ""}>{label}</label>'
    def number(name,label,value,minimum):
        return f'<label class="hue-field">{label}<input{attr} type="number" name="{name}" min="{minimum}" max="100" value="{esc(value)}" required></label>'
    group=view.get('group','');groups=dict(doc['inventory'])
    if group and group not in groups: groups[group]={'name':group,'type':'missing','lights':{}}
    out=[heading, f'<div data-hue-module="{fid}" class="hue-module-body">',chk('hue_enabled',t('Hue-Ausgabe aktivieren','Enable Hue output'),bool(cfg.get('enabled')))]
    if cfg.get('enabled'):
        status='waiting_module'
        try:
            info=json.loads((runtime_dir(private)/'hue_ambient_status.json').read_text())
            if info.get('bridge_id')==doc['connection']['id'] and info.get('modules',{}).get(device)==module:
                status=info.get('rooms',{}).get(device,status)
        except (OSError,ValueError,TypeError): pass
        out.append('<p class="hint">'+t('Status: ','Status: ')+t(*STATUS.get(status,('Wartet auf aktives Modul','Waiting for active module')) )+'</p>')
    if legacy: out.append('<p class="hint">'+t('Bisherige Zuordnung vorgeschlagen. Bitte prüfen und aktivieren.','Previous assignment suggested. Review and enable.')+'</p>')
    if module=='spotify': out.append('<p class="hint">'+t('Verwendet die Musikquelle und das Wiedergabegerät dieses Moduls.','Uses this module’s music source and playback device.')+'</p>')
    options='<option value="">'+t('Bitte auswählen','Select')+'</option>'
    options+=''.join(f'<option value="{esc(r)}"{" selected" if r==group else ""}>{esc(g["name"])} · {t("Zone","Zone") if g["type"]=="zone" else t("Raum","Room")}</option>' for r,g in sorted(groups.items(),key=lambda i:(i[1]['name'].casefold(),i[0])))
    out.append(f'<label class="hue-field">{t("Hue-Raum / Zone","Hue room / zone")}<select{attr} name="hue_room">{options}</select></label>')
    out.append('<div class="hue-light-label">'+t('Leuchten','Lights')+'</div>')
    for r,g in groups.items():
        out.append(f'<div class="hue-lamps" data-hue-group="{esc(r)}"{" hidden" if r!=group else ""}>')
        for lid,name in g['lights'].items():
            c=chk('hue_light',esc(name),r==group and lid in view.get('lights',[]),lid)
            if r!=group: c=c.replace('<input ', '<input disabled ',1)
            out.append(c)
        out.append('</div>')
    out.append('<div class="hue-grid">'+number('hue_brightness',t('Helligkeit (%)','Brightness (%)'),view.get('brightness',35),1))
    if module=='spotify': out.append(number('hue_speed',t('Farbwechsel (%)','Colour cycle (%)'),view.get('speed',35),0))
    out.append('</div>')
    if module=='spotify': out.append('<p class="hint">'+t('0 = statisch · 1–100 = langsam bis schnell.','0 = static · 1–100 = slow to fast.')+'</p>')
    out.append('<div class="hue-options">'+chk('hue_only_on',t('Nur eingeschaltete Lampen','Only lights already on'),view.get('only_on',True))+chk('hue_restore',t('Lichtzustand wiederherstellen','Restore light state'),view.get('restore',True))+'</div>')
    out.append('<p class="hint">'+t('Nur bei aktivem Fokusmodul im CURNT Mode. Overview hat keinen einzelnen Lichtbesitzer.','Only while this is the active focus module in CURNT Mode. Overview has no single light owner.')+'</p>')
    out.append(f'<div class="hue-footer"><button type="submit"{attr} class="secondary">{t("Hue-Einstellungen speichern","Save Hue settings")}</button><span data-hue-result role="status" aria-live="polite"></span></div></div></div>')
    return ''.join(out),form


MODULE_HUE_CSS = r"""
.hue-module .hue-module-body{max-width:760px;display:grid;gap:10px;min-width:0}
.hue-module .hue-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;max-width:420px;align-items:end}
.hue-module label.hue-field{display:grid!important;grid-template-columns:minmax(0,1fr);gap:5px;margin:0!important;font-size:.85rem;line-height:1.35;min-width:0}
.hue-module label.hue-field :is(input,select){display:block!important;box-sizing:border-box;width:100%!important;max-width:100%!important;margin:0!important;min-width:0;font:inherit;padding:8px;min-height:40px}
.hue-module .hue-lamps,.hue-module .hue-options{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}
.hue-module .hue-lamps[hidden]{display:none!important}
.hue-module label.hue-check{display:inline-flex!important;align-items:center;gap:7px;margin:0!important;font-size:.84rem;min-width:0;line-height:1.35}
.hue-module label.hue-check input{width:auto!important;flex:none;margin:0!important}
.hue-module .hint{font-size:.78rem;margin:0!important;line-height:1.45}
.hue-module .hue-footer{display:flex;align-items:center;flex-wrap:wrap;gap:10px 16px}
.hue-module .hue-footer button{width:auto!important;margin:0!important;font-size:.84rem;min-height:38px}
.hue-module [data-hue-result]{font-size:.8rem;overflow-wrap:anywhere}
.hue-module .hue-light-label{font-size:.84rem;font-weight:600}
"""
MODULE_HUE_JS = r"""
<script>
document.querySelectorAll('[data-hue-module]').forEach(box=>{
 const form=document.getElementById(box.dataset.hueModule), select=box.querySelector('[name=hue_room]');
 const result=box.querySelector('[data-hue-result]'), button=box.querySelector('button[type=submit]');
 if(!form||!select||!button)return;
 const enabled=box.querySelector('[name=hue_enabled]');
 function sync(){box.querySelectorAll('[data-hue-group]').forEach(g=>{g.hidden=g.dataset.hueGroup!==select.value;g.querySelectorAll('input').forEach(i=>i.disabled=g.hidden);});select.required=enabled.checked;}
 select.addEventListener('change',sync);enabled.addEventListener('change',sync);sync();
 form.addEventListener('submit',async e=>{e.preventDefault();button.disabled=true;result.textContent='…';
 try{const response=await fetch(form.action,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams(new FormData(form))});const data=await response.json();if(!response.ok||!data.ok)throw Error(data.error||'HTTP '+response.status);result.textContent=document.documentElement.lang==='en'?'Saved.':'Gespeichert.';}
 catch(error){result.textContent=error.message;}finally{button.disabled=false;}});
});
</script>
"""
