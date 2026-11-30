"""Temporary developer workspace, deliberately not part of device-start preferences."""
from __future__ import annotations
import html
import json


def allowed(role, selected_local=True):
    return bool(selected_local and role in {'active', 'standalone'})


def render_developer_page(data, username, csrf_token, current_device_id):
    from curnt.web_setup_view_impl import render_page
    from curnt.services.spotify_runtime import ACTIVE_INTERVAL, IDLE_INTERVAL, LONG_IDLE_INTERVAL, IDLE_AFTER
    en = str(data.get('local', {}).get('language', 'de')) == 'en'
    def tr(de, eng):
        return html.escape(eng if en else de)
    body = f'''<section id="developer-spotify" class="developer-spotify"><h2>Spotify Web API</h2>
<p class="hint">{tr('Temporäre Entwickleransicht. Zeigt die letzten tatsächlichen Antworten des Master-Pollers. Automatische Aktualisierung ohne zusätzliche Spotify-Abfragen; Playlist-Abfrage nur per Klick. Tufty liest den gemeinsamen Zustand; nach Steuerbefehlen kann der Master früher pollen. Keine OAuth-Daten. Nur flüchtiger RAM-Speicher.', 'Temporary developer view. Shows the latest actual master poller responses. Auto-refresh makes no additional Spotify calls; playlists only on request. Tufty reads shared state; commands may advance the master poll. No OAuth data. Volatile RAM storage only.')}</p>
<div class="system-list"><div class="system-row"><span>{tr('Wiedergabe aktiv', 'Playing')}</span><b>{ACTIVE_INTERVAL} s</b></div><div class="system-row"><span>{tr('Pause / Stopp', 'Paused / stopped')}</span><b>{IDLE_INTERVAL} s</b></div><div class="system-row"><span>{tr(f'Seit {IDLE_AFTER//60} Minuten keine Musik', f'No playback for {IDLE_AFTER//60} minutes')}</span><b>{LONG_IDLE_INTERVAL} s</b></div><div class="system-row"><span>{tr('Geräteliste', 'Device list')}</span><b>{tr('Bei Bedarf', 'On demand')}</b></div></div>
<div class="developer-toolbar"><button type="button" id="developer-refresh">{tr('Jetzt aktualisieren', 'Refresh now')}</button><label><input type="checkbox" id="developer-live" checked> {tr('Automatisch aktualisieren (2 s)', 'Auto-refresh (2 s)')}</label></div>
<p class="hint" id="developer-status" role="status">{tr('Warte auf Daten …', 'Waiting for data …')}</p>
<h3>{tr('API-Abfragen', 'API requests')}</h3><p class="hint">{tr('Lokal erfasste Web-API-Anfragen dieses Masters einschließlich Tufty und manueller Aufrufe. Ohne OAuth. Seit Start des RAM-Speichers, kein Spotify-Kontingent.', 'Locally recorded Web API requests from this master including Tufty and manual calls. Excludes OAuth. Since RAM storage started; not the Spotify quota.')}</p>
<div class="system-list"><div class="system-row"><span>{tr('Letzte 30 Sekunden','Last 30 seconds')}</span><b id="developer-count-30">—</b></div><div class="system-row"><span>{tr('Letzte Stunde','Last hour')}</span><b id="developer-count-3600">—</b></div><div class="system-row"><span>{tr('Letzte 24 Stunden','Last 24 hours')}</span><b id="developer-count-86400">—</b></div><div class="system-row"><span>{tr('Verbleibende Wartezeit bei Sperre des Pollers','Remaining poller cooldown')}</span><b id="developer-cooldown">—</b></div></div>
<h3>GET /v1/me/player</h3><p class="hint" id="developer-player-meta"></p><pre id="developer-player">—</pre>
<h3>GET /v1/me/player/devices</h3><p class="hint" id="developer-devices-meta"></p><pre id="developer-devices">—</pre>
<h3>{tr('Verarbeiteter CURNT-Zustand', 'Processed CURNT state')}</h3><pre id="developer-entity">—</pre>
<h3>{tr('Spotify Playlists', 'Spotify playlists')}</h3>
<p class="hint">{tr('Eigene und abonnierte Playlists, wie sie Spotify für dieses Konto liefert. Nur auf Anforderung; alle Seiten der API werden abgerufen.', 'Own and followed playlists as returned by Spotify for this account. On demand only; all API pages are fetched.')}</p>
<input type="hidden" id="developer-playlist-csrf" value="{html.escape(csrf_token, quote=True)}">
<button type="button" id="developer-playlist-load">{tr('Playlists abrufen', 'Fetch playlists')}</button>
<p class="hint" id="developer-playlist-status" role="status">{tr('Noch nicht abgerufen', 'Not fetched yet')}</p>
<ol id="developer-playlist-list" class="developer-playlist-list"></ol>
<details><summary>{tr('Vollständige API-Antworten (JSON)', 'Full API responses (JSON)')}</summary><pre id="developer-playlist-json">—</pre></details>
</section>'''
    css = '''.developer-spotify{padding:8px 0 24px;min-width:0}.developer-spotify h3{margin:24px 0 6px}.developer-spotify pre{padding:12px;background:var(--bg);border:1px solid var(--line);font-size:.8rem;max-height:420px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0 16px;tab-size:2}.developer-toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:16px;margin-top:18px}.developer-toolbar label{display:flex;align-items:center;gap:8px;margin:0}.developer-toolbar input{width:auto}.developer-playlist-list{max-height:350px;overflow:auto;overflow-wrap:anywhere;padding-left:24px}.developer-playlist-list li{padding:3px 0}'''
    script = r'''<script>(()=>{
const en=__EN__, $=id=>document.getElementById('developer-'+id), t=(d,e)=>en?e:d;
const stamp=x=>typeof x==='number'?new Date(x*1000).toLocaleString(en?'en-GB':'de-DE'):'—';
const secs=x=>typeof x==='number'?x+' s':'—';
const reasons={ok:t('Verbunden','Connected'),not_authorized:t('Nicht autorisiert','Not authorized'),waiting:t('Warte auf erste Abfrage','Waiting for first poll'),connection_failed:t('Verbindungsfehler','Connection failed'),authorization_failed:t('Autorisierung fehlgeschlagen','Authorization failed'),rate_limited:'HTTP 429 / Rate Limit',quota_exceeded:'QUOTA_EXCEEDED'};
let timer=0,busy=false,stopped=false;
function put(id,text){const node=$(id);if(node.textContent!==text)node.textContent=text;}
function sample(name,record){const attempts=record?.attempts||[], a=attempts[0];
 if(!a){put(name+'-meta',t('Noch keine Abfrage','No request yet'));put(name,'—');return;}
 put(name+'-meta',t('Letzte Abfrage: ','Last request: ')+stamp(a.requested_at)+' · '+t('Tatsächlicher Abstand: ','Actual interval: ')+secs(a.interval_seconds)+' · '+attempts.map(x=>'HTTP '+(x.http_status??'—')+' / '+x.duration_ms+' ms').join(' → '));
 put(name,JSON.stringify(attempts.length===1?a:attempts,null,2));}
async function refresh(){if(busy||stopped)return;busy=true;try{
 const r=await fetch('/api/developer/spotify',{cache:'no-store',credentials:'same-origin'});if(!r.ok)throw new Error('HTTP '+r.status);
 const x=await r.json();if(stopped)return;
 put('status',(reasons[x.reason]||x.reason)+(x.overdue?' · '+t('Poll überfällig','Poll overdue'):'')+' · '+t('Datenstand: ','Updated: ')+stamp(x.updated_at)+' · '+t('Wartezeit bis nächste Abfrage: ','Scheduled delay: ')+secs(x.next_delay_seconds)+' · '+t('Nächste Abfrage ca.: ','Next poll approx.: ')+stamp(x.next_poll_at));
 for(const w of [30,3600,86400])put('count-'+w,String(x.request_counts?.[w]??'—'));
 put('cooldown',['rate_limited','quota_exceeded'].includes(x.reason)&&typeof x.next_poll_at==='number'?secs(Math.max(0,Math.ceil(x.next_poll_at-Date.now()/1000))):'—');
 sample('player',x.responses?.player);sample('devices',x.responses?.devices);put('entity',x.entity?JSON.stringify(x.entity,null,2):'—');
 }catch(e){put('status',t('Diagnosedaten nicht abrufbar: ','Cannot read diagnostics: ')+e.message);}finally{busy=false;}}
async function loadPlaylists(){
 const button=$('playlist-load');if(button.disabled||stopped)return;
 button.disabled=true;put('playlist-status',t('Playlists werden abgerufen …','Fetching playlists …'));
 $('playlist-list').replaceChildren();put('playlist-json','—');
 try{
  const r=await fetch('/api/developer/spotify/playlists',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({csrf_token:$('playlist-csrf').value})});
  const x=await r.json();if(stopped)return;
  const items=x.playlists||[];
  for(const item of items){const li=document.createElement('li');li.textContent=item.name;li.title=item.id;$('playlist-list').append(li);}
  put('playlist-json',JSON.stringify(x.responses||[],null,2));
  const message=x.complete?t('Vollständig','Complete'):t('Nicht vollständig','Incomplete')+' · '+(reasons[x.error]||x.error||('HTTP '+r.status));
  put('playlist-status',items.length+' '+t('Playlists','playlists')+(x.total!=null?' / '+x.total:'')+' · '+message+' · '+(x.responses||[]).length+' '+t('API-Seiten','API pages')+' · '+stamp(x.fetched_at));
 }catch(e){put('playlist-status',t('Abruf fehlgeschlagen: ','Fetch failed: ')+e.message);}finally{button.disabled=false;}
}
$('playlist-load').addEventListener('click',loadPlaylists);
function stop(){stopped=true;clearInterval(timer);}
$('refresh').addEventListener('click',refresh);$('live').addEventListener('change',()=>{if($('live').checked)refresh();});
refresh();timer=setInterval(()=>{if($('live').checked&&!document.hidden)refresh();},2000);
window.addEventListener('pagehide',stop,{once:true});window.addEventListener('curnt:navigation-start',stop,{once:true});
})();</script>'''.replace('__EN__', json.dumps(en))
    return render_page(data=data, username=username, csrf_token=csrf_token, active_page='developer',
                       current_device_id=current_device_id, auxiliary_body=body, auxiliary_css=css, auxiliary_script=script)
