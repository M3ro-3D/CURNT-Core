"""Small cross-page navigation and form quality layer for the admin workspace."""
import json
import re
from urllib.parse import quote

def registry_index(path, language):
    """Authenticated admin links; only visible labels and stable IDs, no secrets."""
    from curnt.services import badgeware
    from curnt.web_badgeware import url
    try: doc=badgeware.load(path)
    except (OSError,ValueError): return ''
    en=language=='en'
    result=[]
    def add(name,destination,kind,trail):
        if isinstance(name,str) and name.strip():
            result.append({'label':name[:160]+' · '+kind,'url':destination,'keys':name[:160]+' '+kind,'trail':trail})
    for key,row in doc.get('room_control_rooms',{}).items():
        if isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,110}',key):
            add(row.get('name'),'/?page=rooms#room-'+quote(key),'Room' if en else 'Raum','My home › Rooms' if en else 'Mein Zuhause › Räume')
    for key,row in doc.get('logical_speakers',{}).items():
        if isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,110}',key):
            add(row.get('name'),'/?page=speakers#speaker-'+quote(key),'Speaker' if en else 'Lautsprecher','My home › Devices › Speakers' if en else 'Mein Zuhause › Geräte › Lautsprecher')
    for key,row in badgeware.entries(doc).items():
        add(row.get('name'),url(key,'device'),'Remote' if en else 'Fernbedienung','My home › Devices › Remotes' if en else 'Mein Zuhause › Geräte › Fernbedienungen')
    # Protect the raw-text script element even for user-defined HTML-like names.
    data=json.dumps(result,ensure_ascii=True).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    return '<script type="application/json" id="silk-registry-index">'+data+'</script>'

def search_trigger(language):
    from curnt.web_silk_workspace import icon
    en=language=='en'
    label='Search settings' if en else 'Einstellungen suchen'
    return ('<button type="button" class="silk-global-trigger" id="silk-global-trigger" aria-haspopup="dialog" aria-controls="silk-global-search" aria-expanded="false" aria-label="'+label+'" title="'+label+' (Ctrl+K / ⌘K)">'+icon('search')+'<span>'+('Search' if en else 'Suchen')+'</span></button>')


def search_dialog(language, *, core=False):
    from curnt.web_silk_workspace import icon
    en=language=='en'
    label='Search settings' if en else 'Einstellungen suchen'
    return ('<dialog id="silk-global-search" class="silk-global-search" aria-label="'+label+'" data-language="'+('en' if en else 'de')+'" data-backup="'+('core-backup' if core else 'master-backup')+'">'
        '<div class="silk-global-search-body"><div class="silk-global-search-field">'+icon('search')+
        '<input id="silk-global-query" type="search" placeholder="'+label+' …" aria-label="'+label+'" autocomplete="off" spellcheck="false" autofocus>'
        '<button type="button" id="silk-global-close" aria-label="'+('Close' if en else 'Schließen')+'">'+icon('close')+'</button></div>'
        '<div class="silk-global-results" id="silk-global-results"></div><div class="silk-global-hint">'+
        ('↑ ↓ Select · Enter Open · Esc Close' if en else '↑ ↓ Auswählen · Enter Öffnen · Esc Schließen')+'</div>'
        '<span class="silk-search-sr" id="silk-global-status" role="status" aria-live="polite"></span></div></dialog>')


CSS=r'''<style id="silk-polish">
/* Global search is a top-layer dialog, outside the FLOW connector geometry. */
.topbar-row:has(.silk-global-trigger){grid-template-columns:minmax(140px,1fr) minmax(0,auto) minmax(max-content,1fr)}
.top-actions .silk-global-trigger{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:34px;padding:7px 10px;margin:0;background:transparent;color:var(--ink);border:1px solid var(--line);border-radius:8px;white-space:nowrap;flex:none}
.top-actions .silk-global-trigger:hover{background:var(--paper);border-color:var(--muted)}
.top-actions .silk-global-trigger .silk-icon{width:17px;height:17px}
.silk-global-trigger:focus-visible,.silk-global-search :is(a,button):focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.silk-global-search{position:fixed;inset:0;width:min(560px,calc(100vw - 28px));max-width:none;max-height:calc(100dvh - 28px);margin:auto;padding:0;border:1px solid var(--silk-rule,#deded5);border-radius:14px;background:var(--silk-surface,#fff);color:var(--silk-text,#0c0c0b);box-shadow:0 18px 70px #0003;overflow:hidden;text-align:left}
.silk-global-search::backdrop{background:#16161366;backdrop-filter:blur(2px)}
.silk-global-search-body{display:flex;flex-direction:column;max-height:calc(100dvh - 30px);min-height:0}
.silk-global-search-field{display:flex;align-items:center;gap:12px;padding:14px 16px;border-bottom:1px solid var(--silk-rule,#deded5)}
.silk-global-search-field>.silk-icon{width:22px;height:22px;color:var(--silk-muted,#66665f)}
.silk-global-search-field #silk-global-query{flex:1;min-width:0;width:100%;margin:0!important;padding:8px 0!important;min-height:42px;border:0!important;border-radius:0!important;outline:none!important;box-shadow:none!important;background:transparent!important;color:inherit;font:inherit;font-size:1.04rem}
.silk-global-search-field:focus-within{box-shadow:inset 0 -2px var(--ink)}
.silk-global-search-field #silk-global-close{display:grid;place-items:center;flex:none;width:36px;height:36px;padding:0;margin:0;border:0;border-radius:8px;background:transparent;color:var(--silk-muted,#66665f)}
.silk-global-search-field #silk-global-close:hover{background:var(--silk-subtle,#efefe9)}
.silk-global-results{overflow:auto;overscroll-behavior:contain;max-height:min(480px,60dvh);min-height:0;padding:6px 8px}
.silk-global-results a{display:flex;align-items:center;justify-content:space-between;gap:12px;color:inherit;text-decoration:none;padding:11px 12px;border-radius:8px;min-width:0;line-height:1.35}
.silk-global-results a:hover,.silk-global-results a:focus-visible{background:var(--silk-subtle,#efefe9)}
.silk-global-results a:focus-visible{outline-offset:-2px}
.silk-global-result-text{display:flex;flex-direction:column;gap:3px;min-width:0;overflow-wrap:anywhere}
.silk-global-result-text strong{font-weight:650;font-size:.94rem}
.silk-global-result-text small{color:var(--silk-muted,#66665f);font-size:.77rem}
.silk-global-result-arrow{color:var(--silk-muted,#66665f);flex:none;font-size:1.15rem}
.silk-global-results p{margin:0;padding:18px 12px;color:var(--silk-muted,#66665f)}
.silk-global-hint{border-top:1px solid var(--silk-rule,#deded5);padding:10px 20px;font-size:.73rem;color:var(--silk-muted,#66665f)}
.silk-search-sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
@media(max-width:780px){.top-actions .silk-global-trigger span{display:none}.top-actions .silk-global-trigger{width:34px;padding:0}}
@media(max-width:1300px){.topbar-row:has(.silk-global-trigger){grid-template-columns:minmax(0,1fr) auto}.topbar-row:has(.silk-global-trigger) .device-tabs{grid-column:1/-1;grid-row:2;width:100%}.topbar-row:has(.silk-global-trigger) .top-actions{grid-column:2;grid-row:1}}
@media(max-width:780px){.silk-global-search{margin:clamp(12px,8vh,64px) auto auto}.silk-global-search-field{padding:10px 12px;gap:8px}.silk-global-hint{display:none}.silk-global-results{max-height:calc(100dvh - 130px)}}
@media(max-width:480px){.top-actions{gap:5px}.top-actions .silk-global-trigger{width:32px;min-height:32px}.top-actions .remote-entry{padding:7px 6px;font-size:.66rem}.top-actions form button{padding:7px 8px;font-size:.73rem}.topbar-row:has(.silk-global-trigger){gap:8px}.topbar-row:has(.silk-global-trigger) .brand{font-size:21px}}
@media(max-width:355px){.topbar-row:has(.silk-global-trigger) .top-actions{flex-wrap:wrap;justify-content:flex-end}}
.silk-savebar{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:20;display:flex;align-items:center;gap:12px;padding:8px 12px;background:var(--silk-surface,#fff);color:var(--silk-text,#161616);border:1px solid var(--silk-rule,#ccc);border-radius:10px;box-shadow:0 4px 24px #0003;max-width:calc(100% - 24px)}
.silk-savebar button{margin:0!important;white-space:nowrap;min-height:40px}
.silk-field-error{display:block;color:#a33;font-size:.81rem;margin:3px 0 8px}
.silk-field-error[hidden],.silk-savebar[hidden]{display:none!important}
</style>'''
# Route list is limited to existing admin pages/anchors; no API searches or
# user input is saved other than the section/filter context in this tab.
SCRIPT=r'''<script id="silk-polish-script">(()=>{
const main=document.querySelector('.curnt-workspace > main');if(!main)return;
const en=document.documentElement.lang==='en',tr=(a,b)=>en?b:a;
const trigger=document.getElementById('silk-global-trigger'),dialog=document.getElementById('silk-global-search');
if(trigger&&dialog){
 const en=dialog.dataset.language==='en',tr=(a,b)=>en?b:a;
 const home=tr('Mein Zuhause','My home'),rooms=tr('Räume','Rooms'),devices=tr('Geräte','Devices'),integrations=tr('Integrationen','Integrations'),system=tr('System','System');
 const path=(...parts)=>[home,...parts].join(' › ');
 const entries=[
 ['Räume · Raumfunktionen','Rooms · Room controls','/?page=rooms#rooms','licht, lampe, heizung, temperatur, luftfeuchtigkeit, light, climate, sensor',path(rooms)],
 ['Albumcover-Beleuchtung','Album artwork lighting','/?page=rooms#hue-room-ambient','hue, farben, ambient, musik, cover, lamps, lights',path(rooms)],
 ['NFC-Tags','NFC tags','/?page=rooms#nfc-tags','dock, tag, ladeschale, raumerkennung',path(rooms)],
 ['Lautsprecher','Speakers','/?page=speakers#logical-speakers','spotify connect, raumfeld, sonos, multiroom, audio, lautstärke, volume, dlna, gong',path(devices)],
 ['Fernbedienungen & Geräte','Remotes & devices','/?page=multi#badgeware-devices','presto, tufty, android, pc, remote',path(devices)],
 ['Anwendungen verwalten','Manage applications','/?page=multi#app-matrix','apps, freigaben, aktivieren, permissions',path(devices)],
 ['Standard-Musikbibliothek','Default music library','/?page=multi#music-defaults','playlist, podcast, künstler, alben, artists, albums, sortierung',path(devices)],
 ['3D-Drucker','3D printers','/?page=printers#prusalink-system','prusa, print, printer, drucker',path(devices)],
 ['AV-Aktivitäten','AV activities','/?page=av','fernseher, ir, infrarot, receiver, eingänge, xbox, television, scenes',path(tr('AV','AV'))],
 ['Spotify-Konten','Spotify accounts','/?page=integrations#spotify-system','spotify, konto, playlist, account',path(integrations,'Spotify')],
 ['Hörspiel-Serien aktivieren','Enable audio series','/?page=integrations#spotify-system','hörspiel, hörspielserien, spotify, audiobook, audio series',path(integrations,'Spotify')],
 ['Home Assistant','Home Assistant','/?page=integrations#ha-integration','ha, smart home, entity, entität, verbindung',path(integrations)],
 ['Music Assistant','Music Assistant','/?page=integrations#music-assistant','ma, musik, music',path(integrations)],
 ['Amazon Alexa','Amazon Alexa','/?page=integrations#alexa-integration','echo, alexa',path(integrations)],
 ['Philips Hue','Philips Hue','/?page=integrations#hue-system','bridge, lampen, koppeln, lights',path(integrations)],
 ['Radio Browser','Radio Browser','/?page=integrations#radio-browser','radio, sender, webradio',path(integrations)],
 ['TuneIn (Raumfeld)','TuneIn (Raumfeld)','/?page=integrations#raumfeld-radio','radio, sender, webradio',path(integrations)],
 ['ARD Sounds','ARD Sounds','/?page=integrations#ard-sounds','radio, fußball, sport, podcast',path(integrations)],
 ['Name, Sprache & Standort','Name, language & location','/?page=system#general','zeitzone, ort, sprache, name, timezone',path(system)],
 ['Anmeldung & Sicherheit','Sign-in & security','/?page=system#access','passwort, zugangsdaten, login, password, security',path(system)],
 ['Wetter','Weather','/?page=system#header-weather','regen, niederschlag, temperatur, forecast',path(system)],
 ['Backup & Wiederherstellung','Backup & restore','/?page=system#'+dialog.dataset.backup,'sicherung, wiederherstellen, backup, restore',path(system)],
 ['CURNT aktualisieren','Update CURNT','/?page=system#update','version, update, upgrade',path(system)],
 ['CURNT neu starten','Restart CURNT','/?page=system#reboot','restart, neustart, reboot',path(system)]
 ];
 const index=entries.map(([a,b,url,keys,trail])=>({label:tr(a,b),url,keys:a+' '+b+' '+keys,trail}));
 try{const rows=JSON.parse(document.getElementById('silk-registry-index')?.textContent||'[]');if(Array.isArray(rows))index.push(...rows)}catch(_){}
 function revealDetails(){
  let id;try{id=decodeURIComponent(location.hash.slice(1))}catch(_){return}
  const el=document.getElementById(id);
  if(!el||!main.contains(el)||el.closest('dialog'))return;
  let changed=false;
  for(let n=el;n&&n!==main;n=n.parentElement)if(n.tagName==='DETAILS'&&!n.open){n.open=true;changed=true}
  if(changed)requestAnimationFrame(()=>el.scrollIntoView({block:'start'}));
 }
 window.addEventListener('hashchange',revealDetails);revealDetails();
 const input=document.getElementById('silk-global-query'),results=document.getElementById('silk-global-results'),status=document.getElementById('silk-global-status');
 const normalize=s=>String(s||'').toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ß/g,'ss');
 const links=()=>Array.from(results.querySelectorAll('a'));
 let origin=null;
 function update(){
  results.replaceChildren();
  const q=normalize(input.value).trim(),words=q.split(/\s+/);
  const score=x=>{const label=normalize(x.label),key=normalize(x.keys);return (label===q?100:label.startsWith(q)?30:label.includes(q)?20:0)+words.filter(w=>label.includes(w)).length*5+(key.includes(q)?2:0)};
  const matches=q?index.filter(x=>words.every(w=>normalize(x.keys+' '+x.trail).includes(w))).sort((a,b)=>score(b)-score(a)):index.slice(0,6);
  const seen=new Set();
  for(const x of matches){
   if(seen.has(x.url)||typeof x.url!=='string'||!x.url.startsWith('/?page='))continue;
   seen.add(x.url);const a=document.createElement('a');a.href=x.url;
   const content=document.createElement('span');content.className='silk-global-result-text';
   const label=document.createElement('strong');label.textContent=x.label;content.append(label);
   if(x.trail){const hint=document.createElement('small');hint.textContent=x.trail;content.append(hint)}
   const arrow=document.createElement('span');arrow.className='silk-global-result-arrow';arrow.textContent='›';arrow.setAttribute('aria-hidden','true');
   a.append(content,arrow);results.append(a);
   if(seen.size===10)break;
  }
  if(!seen.size){const p=document.createElement('p');p.textContent=tr('Keine passenden Einstellungen.','No matching settings.');results.append(p)}
  status.textContent=tr(seen.size+' Ergebnisse',seen.size+' results');
 }
 function openSearch(){
  if(dialog.open||document.querySelector('dialog[open]'))return;
  origin=document.activeElement===document.body?trigger:document.activeElement;input.value='';update();dialog.showModal();trigger.setAttribute('aria-expanded','true');input.focus();
 }
 trigger.addEventListener('click',openSearch);
 document.getElementById('silk-global-close').addEventListener('click',()=>dialog.close());
 dialog.addEventListener('close',()=>{trigger.setAttribute('aria-expanded','false');if(origin?.isConnected)origin.focus({preventScroll:true});origin=null});
 let backdropDown=false;dialog.addEventListener('pointerdown',e=>{backdropDown=e.target===dialog});dialog.addEventListener('click',e=>{if(backdropDown&&e.target===dialog)dialog.close();backdropDown=false});
 input.addEventListener('input',update);
 dialog.addEventListener('keydown',e=>{
  if(e.isComposing)return;
  if(e.key==='Escape'){e.preventDefault();dialog.close();return}
  const rows=links(),i=rows.indexOf(document.activeElement);
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   if(!rows.length)return;e.preventDefault();
   const next=e.key==='ArrowDown'?i+1:(i<0?rows.length-1:i-1);
   if(next<0||next>=rows.length)input.focus();else rows[next].focus();
  }else if(e.key==='Enter'&&e.target===input&&rows.length){e.preventDefault();rows[0].click()}
 });
 results.addEventListener('click',e=>{
  const link=e.target.closest('a');if(!link)return;
  if(e.defaultPrevented||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||e.button!==0)return;
  dialog.close();
  if(link.href===location.href){e.preventDefault();window.dispatchEvent(new Event('hashchange'));const el=document.getElementById(decodeURIComponent(link.hash.slice(1)));if(el&&!el.closest('dialog'))el.scrollIntoView({block:'start'});}
 });
 document.addEventListener('keydown',e=>{
  if(e.key.toLowerCase()!=='k'||!(e.ctrlKey||e.metaKey)||e.altKey||e.shiftKey||e.isComposing)return;
  if(document.querySelector('dialog[open]')&&!dialog.open)return;
  e.preventDefault();if(dialog.open)input.focus();else openSearch();
 });
}

// Restore non-sensitive local context across normal saves/navigation; anchors
// deliberately take precedence. No form values, passwords or tokens persisted.
const key='curnt.silk.context.v1:'+location.pathname+location.search;
let context={};try{context=JSON.parse(sessionStorage.getItem(key)||'{}')||{}}catch(_){}
if(Array.isArray(context.open))for(const id of context.open){if(typeof id!=='string')continue;const d=document.getElementById(id);if(d&&d.tagName==='DETAILS'&&!d.closest('dialog')&&!location.hash)d.open=true}
const filters=[...main.querySelectorAll('input[data-silk-filter]')];
if(context.filters&&typeof context.filters==='object'&&!location.hash)for(const f of filters){const v=context.filters[f.dataset.silkFilter];if(typeof v==='string'){f.value=v;f.dispatchEvent(new Event('input',{bubbles:true}))}}
if(!location.hash&&Number.isFinite(context.y))requestAnimationFrame(()=>window.scrollTo({top:context.y,behavior:'instant'}));
window.addEventListener('pagehide',()=>{try{sessionStorage.setItem(key,JSON.stringify({y:window.scrollY,open:[...main.querySelectorAll('details[id][open]')].filter(d=>!d.closest('dialog')).map(d=>d.id),filters:Object.fromEntries(filters.map(f=>[f.dataset.silkFilter,f.value]))}))}catch(_){}});

// Save only existing configuration forms. Do not duplicate dialogs, actions,
// login, deletion, restore or restart. Trigger the actual original submitter.
const isSave=b=>!b.disabled&&/^(speichern|save|raum speichern|save room|freigaben speichern|save permissions)$/i.test(b.textContent.trim());
const dirty=new Set(),save=document.createElement('div');save.className='silk-savebar';save.hidden=true;
const label=document.createElement('span');label.textContent=tr('Ungespeicherte Änderungen','Unsaved changes');
const button=document.createElement('button');button.type='button';button.textContent=tr('Speichern','Save');save.append(label,button);document.body.append(save);
const forms=new Map();let active=null,submitting=false;
function signature(f){return JSON.stringify([...f.elements].filter(x=>x.name&&!x.disabled&&!['hidden','submit','button','reset','file'].includes(x.type)).map(x=>[x.name,x.type==='checkbox'||x.type==='radio'?x.checked:x.value,x.multiple?[...x.selectedOptions].map(o=>o.value):null]))}
function redraw(){const visible=[...dirty].filter(f=>f.isConnected&&f.getClientRects().length&&!f.closest('dialog'));if(!visible.includes(active))active=visible.at(-1)||null;const original=active&&forms.get(active)?.button;save.hidden=!original||original.disabled||!!document.querySelector('dialog[open]')||!!(original.getBoundingClientRect().bottom<=innerHeight-20&&original.getBoundingClientRect().top>=0)}
for(const f of main.querySelectorAll('form[method="post" i]')){if(f.closest('dialog')||/restore|reboot|delete|disconnect|remove|login/i.test(f.getAttribute('action')||''))continue;const b=[...f.querySelectorAll('button:not([type]),button[type=submit]')].find(isSave);if(!b)continue;forms.set(f,{button:b,baseline:signature(f)});const change=()=>{if(signature(f)===forms.get(f).baseline)dirty.delete(f);else{dirty.add(f);active=f}redraw()};f.addEventListener('input',change);f.addEventListener('change',change);f.addEventListener('submit',()=>{submitting=true;dirty.delete(f);redraw()})}
button.addEventListener('click',()=>{if(active&&forms.get(active))active.requestSubmit(forms.get(active).button)});
document.addEventListener('scroll',redraw,{passive:true,capture:true});window.addEventListener('resize',redraw);
window.addEventListener('beforeunload',e=>{if(!submitting&&dirty.size){e.preventDefault();e.returnValue=''}});
const errors=new WeakMap();let errorId=0;
main.addEventListener('invalid',e=>{const el=e.target;if(!el.form||!el.validationMessage||el.type==='hidden')return;let item=errors.get(el);if(!item){item=document.createElement('small');item.className='silk-field-error';item.id='silk-invalid-'+(++errorId);errors.set(el,item);el.after(item);el.setAttribute('aria-describedby',((el.getAttribute('aria-describedby')||'')+' '+item.id).trim())}item.textContent=el.validationMessage;item.hidden=false;el.setAttribute('aria-invalid','true')},true);
main.addEventListener('input',e=>{const el=e.target,item=errors.get(el);if(!item)return;if(el.validity.valid){item.hidden=true;el.removeAttribute('aria-invalid')}else item.textContent=el.validationMessage});
})();</script>'''
