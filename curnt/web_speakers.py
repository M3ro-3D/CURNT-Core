"""The single administration page for physical speakers, power and groups."""
from html import escape
import json
from pathlib import Path
from curnt.services import badgeware, dlna_audio, radio_browser
from curnt.services.tufty_audio_outputs import cached_outputs
from curnt.web_unified_audio import render as speaker_editor
from curnt.web_help import help_trigger
from curnt.web_silk_workspace import icon,trigger,field_search,dialog

def render(path,csrf,language='de',ha_states=(),ha_enabled=False):
    path=Path(path);en=language=='en';t=lambda de,eng:eng if en else de;e=lambda value:escape(str(value),quote=True)
    hidden='<input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="return_page" value="speakers">'
    from curnt.services import silk_discovery
    snapshot=silk_discovery.read(path);identities=snapshot.get('audio_identity',{})
    items=sorted(cached_outputs(path)+dlna_audio.cached(path),key=lambda x:(x.get('name','').casefold(),x.get('location','')))
    technical=[]
    out='<section class="silk-speaker-page silk-workspace"><div class="silk-workspace-header"><h2>'+t('Lautsprecher','Speakers')+'</h2><div class="silk-toolbar">'+field_search('silk-speaker-list',t('Lautsprecher filtern','Filter speakers'))+'<button type="button" class="silk-action" id="speaker-discover">'+icon('search')+t('Geräte suchen','Find devices')+'</button>'+trigger('speaker-add',t('Hinzufügen','Add'),'add',True)+'</div></div>'
    out+='<p class="hint" id="speaker-discover-status" role="status" aria-live="polite"></p>'
    out+=speaker_editor(path,csrf,language,ha_states=ha_states,heading=False)
    out+='<div class="silk-toolbar">'+trigger('speaker-help',t('Geräte fehlen?','Missing devices?'),'search')+trigger('audio-output-list',t('Erweitert','Advanced'),'plug')+'</div>'
    out+=dialog('speaker-help',t('Geräte fehlen?','Missing devices?'),'<p>'+t('Schalte den Lautsprecher ein und suche erneut. Schalte für Steckdosen Home Assistant frei und aktualisiere die Geräteliste. Spotify Connect-Geräte müssen in Spotify sichtbar sein.','Turn on the speaker and search again. For sockets, connect Home Assistant and refresh the device list. Spotify Connect devices must be visible in Spotify.')+'</p><form method="post" action="/diagnostics/reload">'+hidden+'<button class="secondary">'+t('Home-Assistant-Geräteliste aktualisieren','Refresh Home Assistant device list')+'</button></form><p><a href="/?page=integrations#ha-integration">'+t('Home Assistant verbinden','Connect Home Assistant')+'</a> · <a href="/?page=integrations#spotify-system">'+t('Spotify-Konten','Spotify accounts')+'</a></p>',language)
    out+=help_trigger('audio-compatibility',t('Kompatibilität & Einrichtung','Compatibility & setup'))
    advanced='<div class="speaker-toolbar"><button type="button" class="secondary" data-scan="raumfeld">'+t('Raumfeld suchen','Find Raumfeld')+'</button><button type="button" class="secondary" data-scan="ha">'+t('Home Assistant laden','Load Home Assistant')+'</button><button type="button" class="secondary" data-scan="dlna">'+t('DLNA suchen','Find DLNA')+'</button><button type="button" class="secondary" data-scan="dlna_clear">'+t('DLNA-Suchergebnisse löschen','Clear DLNA results')+'</button></div><div class="speaker-inventory">'
    for item in items:
        loc=item.get('location','')
        if item.get('source')=='raumfeld' and (silk_discovery.virtual_renderer(snapshot,loc,identities.get(loc,'')) or snapshot.get('at') and not any(r.get('url')==loc for r in snapshot.get('devices',[]))):
            technical.append(item);continue
        advanced+='<details><summary>'+e(item.get('name',''))+' <small>'+e({'ha':'Home Assistant','dlna':'DLNA'}.get(item.get('source'),'Raumfeld'))+'</small></summary><code>'+e(item.get('location',''))+'</code></details>'
    if technical:
        advanced+='<details><summary>'+t('Technische / zuletzt erkannte Raumfeld-Ziele','Technical / last seen Raumfeld targets')+' ('+str(len(technical))+')</summary>'
        for item in technical:advanced+='<details><summary>'+e(item.get('name',''))+'</summary><code>'+e(item.get('location',''))+'</code></details>'
        advanced+='</details>'
    out+=dialog('audio-output-list',t('Erweiterte Geräteerkennung','Advanced device discovery'),advanced+'</div>'+radio_browser.render_output_aliases(path,csrf,language).replace('name="return_page" value="integrations"','name="return_page" value="speakers"'),language,wide=True)+'</section>'
    out+=STYLE+SCRIPT.replace('__CSRF__',json.dumps(csrf).replace('<',r'\u003c')).replace('__SCAN_SOURCES__',json.dumps(['raumfeld']+(['ha'] if ha_enabled else [])+['dlna']))
    return out

STYLE="""<style>
.silk-speaker-page .speaker-toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.silk-speaker-page .speaker-toolbar>a.button{display:inline-flex;align-items:center}
.silk-speaker-page .speaker-toolbar button,.silk-speaker-page button{width:auto;min-height:32px}
.silk-speaker-page .speaker-setting{display:flex;align-items:center;justify-content:space-between;gap:12px}
.silk-speaker-page>details,.silk-speaker-page>section{margin-top:16px}
.silk-speaker-page .speaker-inventory{margin:10px 0;overflow-wrap:anywhere}
.silk-speaker-page .speaker-inventory small{color:var(--muted);font-weight:400}
.silk-speaker-page #speaker-discover-status:empty{display:none}
</style>"""
SCRIPT="""<script>(()=>{const page=document.querySelector('.silk-speaker-page'),status=document.querySelector('#speaker-discover-status');if(!page||!status)return;
const en=document.documentElement.lang==='en',csrf=__CSRF__,buttons=[...page.querySelectorAll('[data-scan],#speaker-discover')];
async function scan(sources){buttons.forEach(b=>b.disabled=true);status.textContent=en?'Looking for speakers…':'Lautsprecher werden gesucht …';let failed=[];let ok=0;
for(const source of sources){try{const r=source.startsWith('dlna')?await fetch('/system/dlna-audio',{method:'POST',credentials:'same-origin',body:new URLSearchParams({operation:source,csrf_token:csrf})}):await fetch('/api/tufty/timer/speakers?include_dlna=1&source='+encodeURIComponent(source),{credentials:'same-origin',cache:'no-store'});const d=await r.json();if(!r.ok||!Array.isArray(d.speakers))throw Error();ok++;}catch(e){failed.push(source);}}
if(!failed.length){const u=new URL(location.href);u.searchParams.set('speaker_scan','done');u.hash='logical-speakers';location.replace(u.href);return;}
status.textContent=ok?(en?'Some searches failed. Reload to use the results found.':'Einige Suchen sind fehlgeschlagen. Aktualisieren, um gefundene Geräte zu verwenden.'):(en?'Search failed. Check connections.':'Suche fehlgeschlagen. Verbindungen prüfen.');
if(ok){const a=document.createElement('a');a.textContent=en?' Refresh list':' Liste aktualisieren';a.href='/?page=speakers#logical-speakers';status.append(a);}buttons.forEach(b=>b.disabled=false);}
document.querySelector('#speaker-discover').addEventListener('click',()=>scan(__SCAN_SOURCES__));
page.querySelectorAll('[data-scan]').forEach(b=>b.addEventListener('click',()=>{if(b.dataset.scan==='dlna_clear'&&!confirm(en?'Clear stored DLNA discovery results?':'Gespeicherte DLNA-Suchergebnisse löschen?'))return;scan([b.dataset.scan]);}));
const u=new URL(location.href);if(u.searchParams.get('speaker_scan')==='done'){status.textContent=en?'Search complete. Choose an existing speaker or add one.':'Suche abgeschlossen. Vorhandenen Lautsprecher wählen oder neuen hinzufügen.';u.searchParams.delete('speaker_scan');history.replaceState(null,'',u);}
function reveal(){let el=document.getElementById(location.hash.slice(1));if(!el)return;for(let p=el;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;el.scrollIntoView({block:'nearest'});}reveal();window.addEventListener('hashchange',reveal);
})();</script>"""
