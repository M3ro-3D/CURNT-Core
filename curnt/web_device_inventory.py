"""Shared device management surfaces, using the existing SILK cards and dialogs."""
from html import escape
from pathlib import Path
from curnt.services import badgeware, device_registry as registry
from curnt.web_silk_workspace import icon,trigger,dialog,field_search

def esc(x):return escape(str(x),quote=True)

def hidden(csrf,page):
    return '<input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="return_page" value="'+esc(page)+'">'

def card(kind,name,meta,fields,actions):
    return '<article class="silk-card" data-silk-card="'+esc(name+' '+meta+' '+' '.join(str(v) for _,v in fields))+'"><div class="silk-card-head">'+icon(kind)+'<div><div class="silk-card-title">'+esc(name)+'</div><div class="silk-card-meta">'+esc(meta)+'</div></div></div><dl class="silk-card-data">'+''.join('<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>' for k,v in fields)+'</dl><div class="silk-card-actions">'+actions+'</div></article>'

def render(page,path,csrf,language='de',ha_states=()):
    if page=='printers':
        from curnt.web_prusalink import system_section
        return system_section(path,csrf,language,ha_states=ha_states)
    t=lambda de,en:en if language=='en' else de
    doc=badgeware.load(Path(path)/'tufty_music.json')
    cache=registry.bridge_cache(path);senders=cache.get('senders',{});refs=registry.bridge_refs(doc)
    rooms=doc.get('room_control_rooms') or {}
    head='<section class="silk-workspace"><div class="silk-workspace-header"><h2>IR-Bridges</h2><div class="silk-toolbar">'+field_search('ir-bridge-list',t('Bridges filtern','Filter bridges'))+'<form method="post" action="/system/device-inventory">'+hidden(csrf,page)+'<button class="silk-action" name="operation" value="ir_scan">'+icon('search')+t('Bridges suchen','Find bridges')+'</button></form></div></div>'
    cards=[];dialogs=[]
    for i,bridge in enumerate(sorted(set(senders)|set(refs))):
        uses=refs.get(bridge,[]);ident='ir-bridge-'+str(i);label=senders.get(bridge,bridge.removesuffix('_send_pronto').replace('_',' '))
        room_names=', '.join(sorted({rooms.get(rid,{}).get('name',rid) for rid,_ in uses})) or t('Nicht zugeordnet','Not assigned')
        state=t('Dienst erkannt','Service discovered') if bridge in senders and cache.get('ok') else t('Nicht bestätigt','Not confirmed')
        actions=trigger(ident,t('Details / ersetzen','Details / replace'))
        cards.append(card('device',label,'ESPHome · Home Assistant',[(t('Räume','Rooms'),room_names),(t('Status','Status'),state),(t('IR-Befehle','IR commands'),len(uses)),(t('Anlernen','Learning'),t('Verfügbar','Available') if bridge in cache.get('learners',[]) and cache.get('ok') else t('Nicht bestätigt','Not confirmed'))],actions))
        detail='<p><code>'+esc(bridge)+'</code></p><p>'+t('Die Diensterkennung bestätigt nicht, dass die IR-Hardware erreichbar ist.','Service discovery does not verify physical IR hardware connectivity.')+'</p><p><a href="/?page=av">'+t('IR-Befehle in CURNT.AV verwalten','Manage IR commands in CURNT.AV')+'</a></p>'
        choices=[(b,n) for b,n in senders.items() if b!=bridge]
        if uses and choices and cache.get('ok'):
            detail+='<form method="post" action="/system/device-inventory" onsubmit="return confirm(\''+t('Alle zugehörigen IR-Befehle auf die neue Bridge umstellen?','Move all associated IR commands to the replacement bridge?')+'\')">'+hidden(csrf,page)+'<input type="hidden" name="operation" value="ir_replace"><input type="hidden" name="old" value="'+esc(bridge)+'"><input type="hidden" name="revision" value="'+registry.revision(uses)+'"><label>'+t('Ersatz-Bridge','Replacement bridge')+'<select name="new" required><option value="">'+t('Bitte auswählen','Please select')+'</option>'+''.join('<option value="'+esc(b)+'">'+esc(n)+'</option>' for b,n in choices)+'</select></label><p class="hint">'+t('Befehle und Aktivitäten behalten ihre IDs. Es wird kein IR-Signal gesendet.','Commands and activities retain their IDs. No IR signal is sent.')+'</p><button>'+t('Bridge ersetzen','Replace bridge')+'</button></form>'
        dialogs.append(dialog(ident,label,detail,language))
    return head+'<div class="silk-card-grid" id="ir-bridge-list">'+''.join(cards)+'</div>'+('' if cards else '<p class="silk-empty">'+t('Noch keine IR-Bridge bestätigt. ESPHome mit Home Assistant verbinden und Bridges suchen.','No IR bridge confirmed yet. Connect ESPHome to Home Assistant and find bridges.')+'</p>')+('' if cache.get('ok') is not False else '<p class="hint">'+t('Letzte Dienstabfrage fehlgeschlagen.','Last service query failed.')+'</p>')+''.join(dialogs)+'<p><a href="/?page=integrations#ha-integration">Home Assistant</a> · <a href="/?page=av">CURNT.AV</a></p></section>'

def tools_panel(path,csrf,language,page):
    from curnt.services import silk_discovery, badgeware_update
    from curnt.version import VERSION
    from curnt.web_badgeware import url
    t=lambda de,en:en if language=='en' else de
    path=Path(path);doc=badgeware.load(path/'tufty_music.json');snap=silk_discovery.read(path)
    plan=registry.orphan_plan(doc);findings=registry.findings(doc)+silk_discovery.problems(path,snap)
    audit=''.join('<p><b>'+esc(n)+'</b> · '+esc(t(de,en))+' <a href="'+esc(link)+'">'+t('Prüfen','Review')+'</a></p>' for n,de,en,link in findings)
    if plan:
        audit+='<p>'+str(len(plan))+' '+t('verwaiste Raumzuordnungen','orphaned room assignments')+'</p><form method="post" action="/system/device-inventory" onsubmit="return confirm(\''+t('Nur verwaiste Raumzuordnungen entfernen?','Remove only orphaned room assignments?')+'\')">'+hidden(csrf,page)+'<input type="hidden" name="revision" value="'+registry.revision(plan)+'"><button name="operation" value="cleanup">'+t('Verwaiste Zuordnungen bereinigen','Clean orphaned assignments')+'</button></form>'
    if not audit:audit='<p>'+t('Keine verwaisten Raumzuordnungen oder fehlenden IR-Befehle gefunden.','No orphaned room assignments or missing IR commands found.')+'</p>'
    versions='<div class="bw-update-row"><a href="/?page=system">Master</a><b>'+esc(VERSION)+'</b></div>'
    from curnt.edition import is_core
    if not is_core():
        from curnt.web_context import store_for
        from curnt.web_setup import CONFIG_PATH
        # The real cluster registry remains authoritative for satellite versions.
        if CONFIG_PATH.parent == path:
            try:
                store=store_for(CONFIG_PATH)
                for member in store.load_cluster().members.values():
                    if member.device_id==store.node_identity().device_id:continue
                    versions+='<div class="bw-update-row"><a href="/?page=multi">'+esc(member.name or member.device_id)+'</a><b>'+esc(member.version or t('Unbekannt','Unknown'))+'</b></div>'
            except (OSError,ValueError,AttributeError,TypeError):pass
    for key,item in badgeware.entries(doc).items():
        if item.get('web_remote'):continue
        state=badgeware_update.status(path/'tufty_music.json',key)
        versions+='<div class="bw-update-row"><a href="'+esc(url(key))+'">'+esc(item['name'])+'</a><b>'+esc(state.get('installed') or t('Unbekannt','Unknown'))+'</b><small>'+esc(state.get('state') or '')+'</small></div>'
    for name in sorted(set(registry.bridge_cache(path).get('senders',{}))|set(registry.bridge_refs(doc))):
        versions+='<div class="bw-update-row"><a href="/?page=ir-bridges">'+esc(name.removesuffix('_send_pronto').replace('_',' '))+'</a><b>'+t('Unbekannt · ESPHome','Unknown · ESPHome')+'</b></div>'
    import datetime
    stamp=datetime.datetime.fromtimestamp(snap['at']).strftime('%d.%m. %H:%M') if snap.get('at') else t('Noch keine Suche','No scan yet')
    return '<section class="silk-workspace" id="device-tools"><div class="silk-workspace-header"><h3>'+t('Geräte & Verbindungen','Devices & connections')+'</h3><div class="silk-toolbar"><form method="post" action="/system/device-inventory">'+hidden(csrf,page)+'<button name="operation" value="scan" class="silk-action">'+icon('search')+t('Netzwerk durchsuchen','Scan network')+'</button></form>'+trigger('device-audit',t('Konfiguration prüfen','Check configuration'),'search')+trigger('device-versions',t('Versionsübersicht','Version overview'),'device')+'</div></div><p class="hint">'+t('Letzte Netzwerksuche: ','Last network scan: ')+esc(stamp)+' · <a href="?page='+esc(page)+'">'+t('Aktualisieren','Refresh')+'</a> · <a href="/?page=start#silk-discovery">'+t('Entdeckungen & Hinweise','Discoveries & alerts')+'</a></p>'+dialog('device-audit',t('Konfiguration prüfen','Check configuration'),audit,language)+dialog('device-versions',t('Versionsübersicht','Version overview'),versions,language)+'</section>'
