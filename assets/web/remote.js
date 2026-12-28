
const icons={"curnt_mark_light":"<svg viewBox=\"0 0 100 100\" aria-hidden=\"true\"><path d=\"M13.565 13.565 A19 19 0 0 1 27 8 H92\" fill=\"none\" stroke=\"#1ED760\" stroke-width=\"3.8\"/><path d=\"M92 8 V73 A19 19 0 0 1 86.435 86.435\" fill=\"none\" stroke=\"#3498DB\" stroke-width=\"3.8\"/><path d=\"M86.435 86.435 A19 19 0 0 1 73 92 H8\" fill=\"none\" stroke=\"#F77721\" stroke-width=\"3.8\"/><path d=\"M8 92 V27 A19 19 0 0 1 13.565 13.565\" fill=\"none\" stroke=\"#D13F4F\" stroke-width=\"3.8\"/><path d=\"M 74.8961,57.3636 C 74.5062,71.1376 58.6464,79.5270 45.9918,76.9112 C 33.2351,74.2743 23.7353,60.4540 24.7368,47.5520 C 25.7148,34.9539 36.7052,23.2315 49.4751,22.4862 C 60.8983,21.8195 73.7454,29.9369 74.1948,41.9351 L 65.7792,42.6364 C 65.0965,33.6865 55.9586,29.2824 48.2956,30.7703 C 40.1502,32.3518 33.6710,40.5902 33.3391,49.0282 C 32.9967,57.7333 39.1968,66.6506 47.5011,68.7808 C 55.4034,70.8078 65.2112,66.6888 66.4807,57.3635 Z\" fill=\"#0C0C0B\"/></svg>","nav_music":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M12,2 A10,10 0 1,1 12,22 A10,10 0 1,1 12,2\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/><path d=\"M12,9 A3,3 0 1,1 12,15 A3,3 0 1,1 12,9\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/><path d=\"M6,9 A6,6 0 0,1 9,6 M15,18 A6,6 0 0,0 18,15\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","nav_room":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M3,10 L12,3 L21,10 V21 H15 V14 H9 V21 H3 Z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","nav_timer":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M9,2 H15 M12,2 V5 M19,5 L21,7\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/><path d=\"M12,5 A8.5,8.5 0 1,1 12,22 A8.5,8.5 0 1,1 12,5 M12,9 V14 L15,16\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","nav_print":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M3,3 H21 V21 H3 Z M7,6 H17 M12,6 V11 M9,11 H15 L12,14 Z M7,17 H17 M6,19 H18\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_album":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M12,3 A9,9 0,1 0,12.01 3 M12,9 A3,3 0,1 0,12.01 9\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_artist":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M12,4 A4,4 0,1 0,12.01 4 M4,21 L4,19 Q4,14 12,14 Q20,14 20,19 L20,21\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_heart":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M12,20 L4,12 Q0,6 6,4 Q10,3 12,7 Q14,3 18,4 Q24,6 20,12 Z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_playlist":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M3,5 L19,5 M3,10 L19,10 M3,15 L13,15 M16,14 L21,17 L16,20 Z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_podcast":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M8,9 A4,4 0,1 1,16 9 M5,14 A8,8 0,1 1,19 14 M10,13 L14,13 L13,21 L11,21 Z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","library_radio":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M3,10 L21,10 L21,20 L3,20 Z M3,10 L19,3 M7,15 L10,15 M16,15 L17,15\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","player_play":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M7 3L21 12 7 21Z\" fill=\"currentColor\"/></svg>","player_pause":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M6 4H10V20H6Z M14 4H18V20H14Z\" fill=\"currentColor\"/></svg>","player_next":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M16 5H19V19H16Z M4 4L15 12 4 20Z\" fill=\"currentColor\"/></svg>","player_bookmark":"<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M6 3H18V21L12 17 6 21Z\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>","search":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0\"/></svg>","pin":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0z M12 7a3 3 0 1 0 0 6 3 3 0 1 0 0-6\"/></svg>","chevron":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m9 18 6-6-6-6\"/></svg>","down":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m6 9 6 6 6-6\"/></svg>","volume":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M3 9h4l5-4v14l-5-4H3z M16 9a5 5 0 0 1 0 6 M19 6a9 9 0 0 1 0 12\"/></svg>","moon":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10z\"/></svg>","shuffle":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M3 6h3c5 0 7 12 12 12h3m-4-4 4 4-4 4 M3 18h3c2 0 4-3 5-6 M14 8c1-2 2-2 4-2h3m-4-4 4 4-4 4\"/></svg>","repeat":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M4 10V6h15l-3-3m3 3-3 3 M20 14v4H5l3-3m-3 3 3 3\"/></svg>","more":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M5 12h.1 M12 12h.1 M19 12h.1\"/></svg>","star":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z\"/></svg>","sun":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M12 6a6 6 0 1 0 0 12 6 6 0 1 0 0-12\"/></svg>","check":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"m5 12 4 4L19 6\"/></svg>","clock":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18 M12 7v5l3 2\"/></svg>","plus":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M12 5v14 M5 12h14\"/></svg>","minus":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.7\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M5 12h14\"/></svg>","prev":"<svg style=\"transform:scaleX(-1)\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M16 5H19V19H16Z M4 4L15 12 4 20Z\" fill=\"#FFFFFF\"/></svg>","logout":"<svg viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M10 17v3H4V4h6v3m4 10 5-5-5-5m5 5H8\"/></svg>"};
'use strict';
const $=s=>document.querySelector(s), icon=n=>icons[n]||'', el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=String(text);if(cls)e.className=cls;return e};
icons.nav_av='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4M10 8l5 3-5 3z"/></svg>';
const pages=[['Music','nav_music','#168b45',0],['Room','nav_room','#226c9f',1],['Timer','nav_timer','#aa4c12',3],['Print','nav_print','#a22b3c',2],['AV','nav_av','#7952ac',4]];
const categories={playlists:['Playlists','library_playlist'],liked:['Lieblingssongs','library_heart'],tracks:['Titel','library_heart'],albums:['Alben','library_album'],artists:['Künstler','library_artist'],podcasts:['Podcasts','library_podcast'],episodes:['Episoden','library_podcast'],radio:['Internetradio','library_radio'],football:['Fußball','library_radio']};
let connected=false, cfg={}, music={}, page='', room='', generation=0, busy=false, polling=false, sample=0, artKey='', artRequest='', currentView='', timerState=null, timerSample=0, pageData=null, toastTimer, lastHome='', refreshCount=0, musicError=null, pageError=null;
// UI feedback is local to the initiating control; polling never starts it.
const feedbackRefs=new WeakMap();
let interactionOrigin=null,interactionSerial=0,playbackIntent=null,playbackFailure=null;
function rememberInteraction(node){
 const serial=++interactionSerial;interactionOrigin=node||null;
 setTimeout(()=>{if(serial===interactionSerial)interactionOrigin=null},0);
}
function beginFeedback(node){
 if(!node)return ()=>{};
 const old=feedbackRefs.get(node)||0;
 if(!old){node.classList.add('action-pending');node.setAttribute('aria-busy','true')}
 feedbackRefs.set(node,old+1);
 let released=false;
 return ()=>{if(released)return;released=true;const n=(feedbackRefs.get(node)||1)-1;
  if(n>0)feedbackRefs.set(node,n);else{feedbackRefs.delete(node);node.classList.remove('action-pending');node.removeAttribute('aria-busy')}
 };
}
const mediaStartActions=new Set(['play_media','play_playlist','resume_episode','series_play','bookmark_resume','bookmark_from_start','shortcut_play']);
const playbackActions=new Set(['play','pause','next','previous','play_media','series_play','bookmark_resume','bookmark_from_start','shortcut_play','play_playlist','resume_episode']);
function beginPlayback(action,value,extra,target,scope,r){
 if(playbackIntent)return null;
 const shortcut=action==='shortcut_play'?(music.shortcuts||[]).find(v=>v.id===value):null;
 const id=action==='series_play'?extra.album_uri:action.startsWith('bookmark_')?value:shortcut?.value||value;
 const start=mediaStartActions.has(action),series=(music.series||[]).find(x=>x.id===value),bookmark=(music.bookmarks||[]).find(x=>x.album_uri===value);
 const label=extra.uiLabel||series?.current_episode?.name||series?.name||bookmark?.album||shortcut?.media_name||shortcut?.name||'';
 const origin=interactionOrigin,main=$('#play');
 const pending={action,id,value,extra,start,label,restart:!!(extra.restart||extra.from_start||action==='bookmark_from_start'),previousPlaying:music.playing===true,previousSource:music.source,category:extra.category||shortcut?.category,target,scope,room:r,previousTrack:music.track_id,previousPosition:Number(music.position)||0,previousContext:music.spotify_context_uri,previousStation:music.radio_station_id,ack:false,deadline:Date.now()+95000,release:beginFeedback(origin),releaseMain:origin===main?()=>{}:beginFeedback(main)};
 playbackFailure=null;playbackIntent=pending;if(start){artKey='';artRequest='';if(page==='Music'){currentView='player-start';$('#main').replaceChildren();window.scrollTo?.(0,0)}}return pending;
}
function finishPlayback(message){
 if(!playbackIntent)return false;
 const p=playbackIntent;playbackIntent=null;p.release();p.releaseMain();
 if(p.start){if(message){playbackFailure={...p,message};}else if(currentView==='player-start'&&page==='Music'){renderMusicHome();}}
 if(message)toast(message);return true;
}
function playbackConfirmed(s){
 const p=playbackIntent;if(!p)return;
 if(p.room!==room||p.scope!==cfg.account_scope||p.target!==cfg.music_target){finishPlayback();return}
 if(!p.ack||s.account_scope!==p.scope)return;
 if(s.speaker_start==='failed'){finishPlayback(s.speaker_start_message||'Lautsprecher nicht erreichbar');return}
 if(s.speaker_start==='pending'){if(!p.speakerDeadline){p.speakerDeadline=true;p.deadline=Math.max(p.deadline,Date.now()+(Math.min(120,Math.max(5,Number(s.speaker_start_timeout)||120))+10)*1000)}return}if(s.source!==p.target||s.account_scope!==p.scope)return;
 if(p.action==='pause'){if(s.playing===false&&!['buffering','unknown','unavailable'].includes(s.ha_state))finishPlayback();return}
 if(p.action==='next'||p.action==='previous'){if(p.confirmed||s.track_id&&s.track_id!==p.previousTrack||s.radio_station_id&&s.radio_station_id!==p.previousStation||p.action==='previous'&&Number(s.position)+2<p.previousPosition)finishPlayback();return}
 if(s.playing!==true||['buffering','unknown','unavailable'].includes(s.ha_state))return;
 if(p.action==='play'){finishPlayback();return}
 const exact=p.id&&[s.track_id,s.spotify_album_uri,s.spotify_context_uri,s.radio_station_id,s.media_content_id].includes(p.id);
 const transitioned=!p.previousPlaying||p.previousSource!==p.target||Boolean(s.track_id&&s.track_id!==p.previousTrack||s.spotify_context_uri&&s.spotify_context_uri!==p.previousContext||s.radio_station_id&&s.radio_station_id!==p.previousStation||Number(s.position)+2<p.previousPosition);
 if(exact&&(p.confirmed||transitioned||!p.restart&&p.previousContext===p.id||String(p.id).startsWith('radio-browser:')||String(p.id).startsWith('ard-sounds:'))){finishPlayback();return}
 // Other providers may expose a different ID namespace. Accept only a real
 // playback transition (or an explicitly confirmed command from the master).
 const changed=(s.track_id&&s.track_id!==p.previousTrack)||(s.spotify_context_uri&&s.spotify_context_uri!==p.previousContext)||(s.radio_station_id&&s.radio_station_id!==p.previousStation);
 if((!p.id||!String(p.id).startsWith('spotify:')&&!['radio','football'].includes(p.category))&&(transitioned||p.confirmed))finishPlayback();
}
function hydrate(){document.querySelectorAll('[data-icon]').forEach(x=>{x.innerHTML=icon(x.dataset.icon);x.style.display='inline-flex';x.style.alignItems='center'})}
function toast(t){$('#notice').textContent=t;$('#notice').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#notice').classList.remove('show'),3500)}
function status(t,kind=''){ $('#statusText').textContent=t;$('#status').className='status '+kind;$('#status').title=t;const link=$('#rackLink');if(link){link.setAttribute('data-state',kind==='offline'?'offline':kind==='waiting'||kind==='warning'?'waiting':'online');link.setAttribute('aria-label',t);link.title=t;} const point=$('#brandLed');if(point){if(kind==='offline'||!connected)point.dataset.state='off';else if(kind!=='waiting')point.dataset.state='on';point.title=point.dataset.state==='on'?'Master verbunden':'Nicht verbunden';} const warning=$('#rackAlert');if(warning){warning.textContent=t;warning.hidden=!['offline','warning'].includes(kind);warning.dataset.state=kind;} }
function button(text,fn,cls='secondary-action',symbol){let b=el('button',null,cls);if(text.startsWith('← ')||text==='Zurück')b.classList.add('nav-action');b.type='button';if(symbol){let i=el('span');i.innerHTML=icon(symbol);b.append(i)}b.append(document.createTextNode(text));b.onclick=fn;return b}
function msg(parent,t,err=false){parent.append(el('p',t,err?'error-text':''))}
function format(s){s=Math.max(0,Math.floor(Number(s)||0));return (s>=3600?Math.floor(s/3600)+':'+String(Math.floor(s/60)%60).padStart(2,'0'):Math.floor(s/60))+':'+String(s%60).padStart(2,'0')}
function section(parent,title,cls='section'){let s=el('section',null,cls);const h=el('h2',title);if(document.body.classList.contains('rack-theme')){s.classList.add('rack-module');h.classList.add('rack-module-title')}s.append(h);parent.append(s);return s}
function tile(n,s,i,fn){let b=button('',fn,'tile',i), words=el('span',null,'grow');words.append(el('span',n,'name'));if(s){let sub=el('span',s,'sub');sub.style.display='block';words.append(sub)}b.append(words);return b}
function epoch(g){return g===generation&&connected}
class RemoteError extends Error{constructor(message,http=0,code=''){super(message);this.http=http;this.code=code}}
async function request(path,body,roomOverride=''){
 const release=beginFeedback(interactionOrigin);try{
 const headers={'X-CURNT-Web':'1'};if(roomOverride)headers['X-CURNT-Room']=roomOverride;if(body!==undefined)headers['Content-Type']='application/json';
 let r;try{r=await fetch('/remote/'+path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',credentials:'same-origin',redirect:'error',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(path.startsWith('api/music/media?category=series_artist_preview&')||path==='api/music/command'&&mediaStartActions.has(body?.action)?95000:20000):undefined})}catch{throw new RemoteError('Master nicht erreichbar')}
 if(r.status===401&&path.startsWith('api/'))resetConnection();
 let j;try{j=await r.json()}catch{throw new RemoteError(r.status>=500?'Interner Master-Fehler (HTTP '+r.status+')':'Ungültige Master-Antwort (HTTP '+r.status+')',r.status)}
 if(!r.ok||j.error){let code=j.error||'',labels={internal_error:'Interner Master-Fehler (HTTP '+r.status+')',unavailable:'Gerät nicht erreichbar',printer_http:'Druckerstatus nicht verfügbar',app_not_configured:'App nicht eingerichtet',unauthorized_or_disabled:'Nicht freigegeben',rejected:'Anfrage abgelehnt'};throw new RemoteError(j.diagnostic?.[cfg.language==='en'?'en':'de']||labels[code]||code||'Master (HTTP '+r.status+')',r.status,code)}
 return j
 }finally{release()}
}
async function api(path,body,roomOverride=room){if(!connected)throw Error('Nicht verbunden');return request('api/'+path,body,roomOverride)}
function activePages(){return pages.filter(x=>x[0]==='AV'?cfg.av_enabled===true:cfg.apps?.[x[3]]===true)}
function roomLabel(){return (cfg.rooms||[]).find(x=>x.id===room)?.name||'Kein Raum zugeordnet'}
// Keep local adjustment intent until the user finishes; one absolute write.
const ADJUST_IDLE_MS=500;
let volumeDraft=null,volumeTimer=null,volumeHeld=false,volumeSent=null;
function volumeScope(){return [room,cfg.account_scope,cfg.music_target,music.audio_source||''].join('|')}
function cancelVolumeDraft(){clearTimeout(volumeTimer);volumeTimer=null;volumeDraft=null;volumeHeld=false;volumeSent=null}
function volumeDraftValue(){
 const scope=volumeScope();
 if(volumeDraft&&volumeDraft.scope!==scope)cancelVolumeDraft();
 if(volumeSent&&(volumeSent.scope!==scope||Number(music.volume)===volumeSent.value||Date.now()>=volumeSent.until))volumeSent=null;
 return volumeDraft?.value??volumeSent?.value??Number(music.volume);
}
// Use the same normalized fill for all native range controls.
function paintRangeMeter(input){const min=Number(input.min||0),max=Number(input.max||100),v=Number(input.value);input.style?.setProperty?.('--range-progress',Math.max(0,Math.min(100,(v-min)*100/Math.max(.0001,max-min)))+'%')}
function paintVolumeValue(v){$('#volume').value=v;$('#volume').style.setProperty('--range-progress',Math.max(0,Math.min(100,v))+'%');$('#vol').textContent=Math.round(v)+' %'}
function stageVolume(v){
 if(!connected||!own()||music.can_volume!==true)return;
 volumeDraft={scope:volumeScope(),value:Math.max(0,Math.min(100,Number(v))),at:Date.now()};
 paintVolumeValue(volumeDraft.value);scheduleVolume();
}
function scheduleVolume(delay=ADJUST_IDLE_MS){clearTimeout(volumeTimer);if(volumeDraft)volumeTimer=setTimeout(flushVolume,delay)}
async function flushVolume(){
 volumeTimer=null;const d=volumeDraft;
 if(!d)return;
 if(!connected||!own()||music.can_volume!==true||d.scope!==volumeScope()||document.hidden||Date.now()-d.at>30000){cancelVolumeDraft();renderPlayer();return}
 if(busy||volumeHeld){scheduleVolume(150);return}
 volumeDraft=null;
 if(d.value===Number(music.volume)&&!volumeSent){renderPlayer();return}
 volumeSent={...d,until:Date.now()+20000};
 const res=await musicCommand('volume',d.value);
 if((!res||res.accepted===false)&&volumeSent?.at===d.at){volumeSent=null;renderPlayer()}
}

function resetMusic(){cancelVolumeDraft();cancelRoomAdjustments();finishPlayback();playbackFailure=null;musicError=null;music={};sample=0;artKey='';artRequest='';$('#art').replaceChildren();renderPlayer()}
function resetConnection(){printViews.clear();generation++;connected=false;cfg={};applyRemoteTheme(desiredTheme);room='';page='';pageData=null;pageError=null;busy=false;polling=false;try{sessionStorage.removeItem('curnt.web.token')}catch{};$('#connection').hidden=false;$('#remoteHeader').hidden=true;$('#remoteFooter').hidden=true;$('#shell').hidden=true;$('#disconnect').hidden=true;$('#room').replaceChildren();$('#room').disabled=true;$('.nav').replaceChildren();$('#sectionName').textContent='REMOTE';status('Nicht verbunden','offline');resetMusic()}
function configure(data){cfg=data;applyRemoteTheme(desiredTheme);let opts=cfg.rooms||[];room=opts.some(x=>x.id===room)?room:(cfg.room_id||opts[0]?.id||'');let select=$('#room');select.replaceChildren();if(!opts.length)select.append(new Option('Kein Raum zugeordnet',''));else for(const r of opts)select.append(new Option(r.name,r.id));select.value=room;select.disabled=opts.length<=1;$('#playerRoom').textContent=roomLabel();if(!activePages().some(x=>x[0]===page))page=activePages()[0]?.[0]||'';renderNav();$('.player').hidden=cfg.apps?.[0]!==true;$('#shell').classList.toggle('no-player',cfg.apps?.[0]!==true)}
async function connect(){generation++;const g=generation;connected=true;room='';status('Verbindung …','waiting');$('#pairError').textContent='';try{let data=await api('presto/settings?metadata=1');if(!epoch(g))return;if(!data.room_id&&data.rooms?.length){data=await api('presto/settings?metadata=1',undefined,data.rooms[0].id);if(!epoch(g))return}if(data.web_remote!==true)throw Error('Web-Remote-Profil nicht verfügbar.');configure(data);$('#connection').hidden=true;$('#remoteHeader').hidden=false;$('#remoteFooter').hidden=false;$('#shell').hidden=false;$('#disconnect').hidden=false;$('#password').value='';resetMusic();await openAndSample(page,g)}catch(e){if(epoch(g)){resetConnection();$('#pairError').textContent=e.message}}}
function renderNav(){$('#shell').classList.toggle('av-only',page==='AV');$('body').setAttribute('data-page',page);$('#shell').setAttribute('data-page',page);const nav=$('.nav');nav.replaceChildren();for(const [n,i,c] of activePages()){let b=button(n,()=>openPage(n),page===n?'active':'',i);if(document.body.classList.contains('rack-theme')){b.classList.add('rack-nav-key');const legend=el('span',n.toUpperCase(),'rack-nav-label'),lamp=el('span',null,'rack-nav-lamp');lamp.setAttribute('aria-hidden','true');b.replaceChildren(legend,lamp)}b.setAttribute('data-section',n);if(page===n)b.setAttribute('aria-current','page');nav.append(b)}$('#sectionName').textContent=page.toUpperCase()||'REMOTE';document.documentElement.style.setProperty('--accent',pages.find(x=>x[0]===page)?.[2]||'#168b45')}
async function openPage(n,g=generation){if(!epoch(g)||busy)return;speakerPanelOpen=false;cancelGroupAdjustments();cancelRoomAdjustments();cancelVolumeDraft();generation++;const e=generation;page=n;currentView='';lastHome='';pageData=null;pageError=null;renderNav();let main=$('#main');main.classList.remove('room-content');main.replaceChildren();if(!page){msg(main,'Keine App freigegeben. Aktiviere die gewünschten Apps im Master.');return}if(page==='Music'){renderMusicHome();return}main.append(el('h1',page));msg(main,'Wird geladen …');try{let d=await loadPage();if(epoch(e)){pageError=null;renderPage(d);musicStatus()}}catch(x){if(epoch(e)){pageError=x;musicStatus();main.replaceChildren(el('h1',page));msg(main,x.message,true)}}}
async function openAndSample(n,g){
 const view=openPage(n,g),active=generation;polling=active;
 try{await Promise.all([view,sampleMusic(active)])}finally{if(polling===active)polling=false}
}
async function sampleMusic(g){
 if(!epoch(g)||!cfg.apps?.[0]||(!room&&!cfg.music_target))return;
 try{const state=await api('music/state');if(epoch(g)){setMusic(state,g);musicStatus()}}catch(e){if(epoch(g)){invalidateMusic(e);musicStatus()}}
}
async function loadPage(){if(page==='AV')return room?api('av/state?room='+encodeURIComponent(room)):{activities:[]};if(page==='Room'){if(!room)return {categories:[]};return api('room/state?room='+encodeURIComponent(room))}if(page==='Timer')return api('timer/state');if(page==='Print'){const p=Array.isArray(cfg.printers)?{printers:cfg.printers}:await api('print/printers');const results=await Promise.all((p.printers||[]).map(async v=>{try{return {...await api('print/state?printer='+encodeURIComponent(v.id)),printerName:v.name,id:v.id}}catch(e){return {printerName:v.name,id:v.id,error:e.message,code:e.code,http:e.http}}}));return {printers:results}}return {}}
function setMusic(s,g){if(!epoch(g))return;musicError=null;music=s||{};sample=Date.now();playbackConfirmed(music);renderPlayer();if(page==='Music'&&currentView==='series'&&!music.series_supported){seriesOpenSerial++;renderMusicHome();return}if(page==='Music'&&!currentView&&!playbackIntent){const sig=JSON.stringify([music.media_categories,music.bookmarks,music.bookmark_write_authorized,music.series_supported,music.series,music.shortcuts,cfg.display_name,cfg.catalogue_search]);if(sig!==lastHome&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName))renderMusicHome()}}
function invalidateMusic(e){musicError=e;music={media_categories:music.media_categories,bookmarks:music.bookmarks,shortcuts:music.shortcuts};sample=0;artKey='';artRequest='';renderPlayer()}
function applySettingsMusic(data,g){if(data.music_state)setMusic(data.music_state,g);else if(cfg.apps?.[0]&&cfg.music_target)invalidateMusic(new RemoteError('Wiedergabestatus nicht verfügbar',200));else resetMusic()}
function musicStatus(){const err=pageError||musicError;if(err)status(err.http?'Master verbunden · Statusfehler':'Master nicht erreichbar',err.http?'warning':'offline');else if(music.speaker_start==='pending')status('Lautsprecher wird gestartet …','waiting');else if(music.speaker_start==='failed')status(music.speaker_start_message||'Lautsprecher nicht erreichbar','warning');else if(playbackIntent)status('Status wird geprüft …','waiting');else status('Verbunden')}
function own(){return !musicError&&!!cfg.music_target&&music.source===cfg.music_target&&music.account_scope===cfg.account_scope}
let speakerPanelOpen=false,speakerPanelSig='',groupAdjustTimer=null,groupEditing=false,speakerScope='';
const groupDrafts=new Map(),groupHeld=new Set();
function groupStamp(source=music.group_source){return [room,cfg.account_scope,cfg.music_target,music.audio_source||'',String(source||'').split(',').map(x=>x.trim()).sort().join(',')].join('|')}
function cancelGroupAdjustments(){clearTimeout(groupAdjustTimer);groupAdjustTimer=null;groupDrafts.clear();groupHeld.clear();groupEditing=false}
function scheduleGroupDrain(delay=ADJUST_IDLE_MS){clearTimeout(groupAdjustTimer);groupAdjustTimer=setTimeout(drainGroupAdjustments,delay)}
async function drainGroupAdjustments(){
 groupAdjustTimer=null;
 for(const [key,d] of groupDrafts)if(d.stamp!==groupStamp())groupDrafts.delete(key);
 if(!groupDrafts.size){groupEditing=groupHeld.size>0;if(!groupEditing)renderSpeakers(true);return}
 if(busy||music.group_job==='pending'||!connected){scheduleGroupDrain(300);return}
 const ready=[...groupDrafts].find(([key,d])=>!groupHeld.has(key)&&Date.now()>=d.due);
 if(!ready){scheduleGroupDrain(100);return}
 const [key,d]=ready;groupDrafts.delete(key);groupEditing=groupDrafts.size>0||groupHeld.size>0;
 await musicCommand(d.action,d.value,{group_target:d.target,group_source:music.group_source});
 if(groupDrafts.size)scheduleGroupDrain(300);else if(!groupHeld.size){groupEditing=false;renderSpeakers(true)}
}
function stageGroupAdjustment(action,target,source,value){
 const key=action+'|'+target;
 groupDrafts.set(key,{action,target,value,stamp:groupStamp(source),due:Date.now()+ADJUST_IDLE_MS});
 groupEditing=true;scheduleGroupDrain();
}
function groupVolumeSlider(panel,label,value,action,target,source,pending){
 const row=el('label',null,'group-volume'),range=el('input'),readout=el('small',value+' %','sub');range.type='range';range.min='0';range.max='100';range.value=value;paintRangeMeter(range);range.disabled=pending;range.setAttribute('aria-label',label);
 const key=action+'|'+target,stamp=groupStamp(source);
 const send=()=>{if(stamp===groupStamp())stageGroupAdjustment(action,target,source,Number(range.value))};
 range.onpointerdown=()=>{groupHeld.add(key);groupEditing=true};
 range.onpointerup=()=>{groupHeld.delete(key);send()};
 range.onlostpointercapture=()=>{if(groupHeld.delete(key))send()};
 range.oninput=()=>{paintRangeMeter(range);readout.textContent=range.value+' %';send()};
 range.onpointercancel=()=>{groupHeld.delete(key);groupDrafts.delete(key);groupEditing=groupDrafts.size>0||groupHeld.size>0;renderSpeakers(true)};
 row.append(el('span',label,'sub'),range,readout);panel.append(row);
}
function renderSpeakers(force=false){
 const toggle=$('#speakersToggle'),panel=$('#speakersPanel');if(!toggle||!panel)return;
 const scope=[room,cfg.account_scope,cfg.music_target].join('|');if(scope!==speakerScope){speakerScope=scope;speakerPanelOpen=false;cancelGroupAdjustments()}
 const available=(own()&&!!music.group_source&&Array.isArray(music.group_speakers))||(speakerPanelOpen&&['pending','failed'].includes(music.group_job));
 toggle.disabled=!available;toggle.title=available?'Lautsprecher':'Lautstärke';
 if(!available){speakerPanelOpen=false;cancelGroupAdjustments()}
 toggle.setAttribute('aria-expanded',String(speakerPanelOpen));panel.hidden=!speakerPanelOpen;
 if(!speakerPanelOpen)return;
 const signature=JSON.stringify([room,cfg.account_scope,music.group_source,music.group_job,music.group_action,music.group_error,music.group_level,music.group_speakers,busy]);
 if(groupEditing||(!force&&signature===speakerPanelSig))return;speakerPanelSig=signature;panel.replaceChildren();
 const pending=busy||music.group_job==='pending',source=music.group_source,rows=music.group_speakers||[];
 panel.append(el('h3','Lautsprecher'));
 const volumeJob=['group_level','group_volume'].includes(music.group_action);
 if(music.group_job==='pending')msg(panel,volumeJob?'Lautstärke wird geprüft …':'Gruppenwechsel läuft …');else if(music.group_job==='failed'){const reason={spotify_rate_limit:'Spotify-Anfragelimit erreicht.',device_unreachable:'Lautsprecher antworten nicht.',speaker_unavailable:'Lautsprecher nicht erreichbar oder Zuordnung geändert.',device_rejected:'Befehl abgelehnt.',playback_changed:'Wiedergabe geändert oder nicht bestätigt.',group_changed:'Gruppe hat sich geändert.',confirmation_missing:'Keine Bestätigung von den Lautsprechern.'}[music.group_error]||'Status der Lautsprecher prüfen.';msg(panel,(volumeJob?'Lautstärke nicht bestätigt. ':'Gruppenwechsel nicht bestätigt. ')+reason,true);}
 if(!rows.length){if(!pending&&music.group_job!=='failed')msg(panel,'Kompatible Lautsprecher werden geprüft …');return}
 const members=rows.filter(v=>v.member),levels=members.filter(v=>Number.isFinite(v.volume));
 if(members.length>1&&(Number.isFinite(music.group_level)||levels.length===members.length))groupVolumeSlider(panel,'Gesamt',Number.isFinite(music.group_level)?music.group_level:Math.max(...levels.map(v=>v.volume)),'group_level','',source,pending);
 for(const v of [...members,...rows.filter(v=>!v.member)]){const line=el('div',null,'group-speaker'),words=el('div',null,'grow');words.append(el('strong',v.name),el('small',v.member?'In der Gruppe':v.action==='join'?'Verfügbar':({busy:'Gruppenwechsel läuft',checking:'Status wird geprüft',unreachable:'Nicht erreichbar',ambiguous:'Zuordnung nicht eindeutig',room_unknown:'Nicht kompatibel',other_playback:'Andere Wiedergabe aktiv oder unklar',native_zone_busy:'Lautsprechergruppe belegt oder unklar'}[v.reason]||'Derzeit nicht beitrittsfähig'),'sub'));line.append(words);
  if(v.action){const act=button(v.action==='join'?'+ Hinzufügen':'Entfernen',()=>musicCommand('group_'+v.action,null,{group_target:v.target,group_source:source}),'secondary-action group-action');act.disabled=pending;line.append(act)}
  panel.append(line);if(v.member&&Number.isFinite(v.volume))groupVolumeSlider(panel,'Lautstärke',v.volume,'group_volume',v.target,source,pending);
 }
}
function renderStartPlayer(p){
 const panel=$('.player');panel.classList.remove('is-idle','no-owned','is-playing','is-radio','can-discover');panel.classList.add('is-starting');
 $('#radioHeart').hidden=true;$('#bookmarkActions').hidden=true;$('#radioActions').hidden=true;$('#sleepActions').hidden=true;
 $('#track').textContent=p.label||'Musik';$('#artist').textContent=p.message||'Wiedergabe wird gestartet …';$('#source').textContent=roomLabel();
 const art=$('#art');if(art.dataset.startKey!==(p.action+'|'+p.id+'|'+(p.message||''))){
  art.dataset.startKey=p.action+'|'+p.id+'|'+(p.message||'');art.replaceChildren();
  const content=el('div',null,'playback-start-art');
  if(!p.message){const spin=el('span',null,'playback-start-spinner');spin.setAttribute('aria-hidden','true');content.append(spin,el('span','Wiedergabe wird gestartet …'));}
  else{content.append(el('span',p.message),button('Erneut versuchen',()=>{if(p.room===room&&p.scope===cfg.account_scope&&p.target===cfg.music_target)musicCommand(p.action,p.value,p.extra)},'secondary-action'),button('Zur Musikauswahl',()=>{playbackFailure=null;renderMusicHome();renderPlayer()},'secondary-action'));}
  art.append(content);
 }
 panel.setAttribute('aria-busy',String(!p.message));$('#play').disabled=true;
}
function renderPlayer(){renderSpeakers();const start=playbackIntent?.start?playbackIntent:playbackFailure;if(start&&start.room===room&&start.scope===cfg.account_scope&&start.target===cfg.music_target){renderStartPlayer(start);return}const panel=$('.player');panel.classList.remove('is-starting');panel.removeAttribute('aria-busy');delete $('#art').dataset.startKey;let isOwn=own(),radio=music.audio_source==='radio',playing=isOwn&&music.playing===true;$('.player').classList.toggle('is-idle',!isOwn||(!music.title&&!playing));$('.player').classList.toggle('no-owned',!isOwn);$('.player').classList.toggle('is-radio',isOwn&&radio);$('.player').classList.toggle('is-playing',playing);$('.player').classList.toggle('can-discover',isOwn&&radio&&!!music.radio_discovery);$('#radioHeart').hidden=!isOwn||!radio||!music.radio_discovery;$('#radioHeart').disabled=busy;$('#track').textContent=musicError?'Wiedergabestatus nicht verfügbar':isOwn?(music.title||'Keine Wiedergabe'):(cfg.music_target?'Keine Wiedergabe im Raum':'Kein Wiedergabeziel');$('#artist').textContent=musicError?musicError.message:isOwn?[music.artist,music.album].filter(Boolean).join(' · '):'';$('#source').textContent=isOwn?(radio?'Radio':music.audio_source==='music_assistant'?'Music Assistant':'Musik'):'–';const canMark=isOwn&&!radio&&music.can_bookmark===true;$('#bookmarkActions').hidden=!canMark;const marked=(music.bookmarks||[]).find(v=>v.track_uri===music.track_id);$('#bookmarkSave').textContent=marked?'Position aktualisieren':'Lesezeichen setzen';$('#bookmarkAuto').textContent=marked?.auto?'Automatisch aktiv':'Automatisch merken';$('#bookmarkSave').disabled=busy;$('#bookmarkAuto').disabled=busy||marked?.auto===true;renderSleep();$('#radioActions').hidden=!isOwn||!radio||!music.radio_discovery;for(const id of ['radioSearch','radioPlaylist','radioFavorite'])$('#'+id).disabled=busy;$('#play').innerHTML=icon(playing?'player_pause':'player_play');$('#play').setAttribute('aria-label',playing?'Pause':'Abspielen');$('#play').setAttribute('aria-pressed',String(playing));$('#play').disabled=!isOwn||busy||!!playbackIntent||music.speaker_start==='pending'||music.speaker_start==='failed';for(const id of ['prev','next'])$('#'+id).disabled=!isOwn||radio||busy;for(const id of ['shuffle','repeat']){$('#'+id).disabled=!isOwn||radio||music['can_'+id]!==true||busy;const selected=isOwn&&!radio&&!!music[id]&&music[id]!=='off';$('#'+id).classList.toggle('selected',selected);$('#'+id).setAttribute('aria-pressed',String(selected))}$('#volume').disabled=!isOwn||music.can_volume!==true;let v=volumeDraftValue();if(isOwn&&Number.isFinite(v)&&music.volume!=null){if(!volumeHeld||volumeDraft||volumeSent)paintVolumeValue(v)}else if(!isOwn||music.volume==null){cancelVolumeDraft();$('#vol').textContent='–';$('#volume').value=0;$('#volume').style.setProperty('--range-progress','0%')};tick();const ref=isOwn?music.cover_reference||'':'';if(!ref){artKey='';$('#art').innerHTML=icon('library_album');return}const size=document.body.classList.contains('console-theme')?'presto_clean':'presto';const key=room+'|'+cfg.account_scope+'|'+ref+'|'+size;if(artKey!==key&&artRequest!==key){$('#art').innerHTML=icon('library_album');artRequest=key;const g=generation;api('music/cover?size='+size).then(x=>{if(epoch(g)&&!playbackIntent?.start&&!playbackFailure&&own()&&size===(document.body.classList.contains('console-theme')?'presto_clean':'presto')&&music.cover_reference===ref&&x.cover_reference===ref&&x.jpeg&&/^[A-Za-z0-9+/=\r\n]+$/.test(x.jpeg)){let img=el('img');img.alt='Albumcover';img.src='data:image/jpeg;base64,'+x.jpeg;$('#art').replaceChildren(img);artKey=key}}).catch(()=>{}).finally(()=>{if(artRequest===key)artRequest=''})}}
function tick(){if(playbackIntent&&Date.now()>=playbackIntent.deadline){finishPlayback('Wiedergabe noch nicht bestätigt');renderPlayer()}renderSleep();let dur=own()?Number(music.duration)||0:0,pos=own()?Number(music.position)||0:0;if(own()&&music.playing&&dur)pos+=Number(music.sample_age_seconds||0)+(Date.now()-sample)/1000;$('#seek').max=Math.max(1,dur);$('#seek').value=Math.min(pos,dur);$('#seek').style.setProperty('--range-progress',(dur>0?Math.max(0,Math.min(100,pos/dur*100)):0)+'%');$('#elapsed').textContent=format(Math.min(pos,dur));$('#duration').textContent=format(dur);if($('#timerCount')&&timerState){$('#timerCount').textContent=format(timerState.status==='running'?Math.max(0,timerState.remaining-(Date.now()-timerSample)/1000):0)}}
function feedbackFrame(){
 if(typeof requestAnimationFrame!=='function'||document.hidden)return Promise.resolve();
 return new Promise(resolve=>{let done=false;const finish=()=>{if(!done){done=true;clearTimeout(fallback);resolve()}};const fallback=setTimeout(finish,80);requestAnimationFrame(()=>setTimeout(finish,0));});
}
async function perform(fn,after){if(busy||!connected)return;const release=beginFeedback(interactionOrigin);busy=true;const g=++generation;renderPlayer();status('Wird ausgeführt …','waiting');try{await feedbackFrame();if(!epoch(g))return;let res=await fn();if(epoch(g)){if(res?.bookmark){toast('Lesezeichen gespeichert'+(res.bookmark.sync_status==='pending'?' · Spotify-Abgleich läuft':''));if(page==='Music'&&!currentView)document.activeElement?.blur?.();}else if(res?.saved_to)toast((res.already_saved?'Bereits enthalten · ':'Hinzugefügt · ')+res.saved_to);else if(res?.radio_playlist)toast('Standard-Playlist: '+res.radio_playlist.name);else if(res?.speaker_start==='pending')toast('Lautsprecher wird gestartet …');else if(res?.scene_warning)toast('Musik gestartet, Szene nicht bestätigt');else if(!playbackIntent&&(res?.confirmed===false||res?.accepted===true&&!res?.confirmed))status('Status wird geprüft …','waiting');if(page==='Music'&&!currentView&&res?.accepted===true)document.activeElement?.blur?.();if(res?.speaker_start==='pending')status('Lautsprecher wird gestartet …','waiting');else {if(after)await after(res);musicStatus()}return res}}catch(e){if(epoch(g)){toast(e.message);status('Aktion nicht bestätigt','waiting')}}finally{busy=false;try{if(epoch(g)){renderPlayer();await refresh()}}finally{release()}}}
function musicCommand(action,value=null,extra={},after){
 if(!cfg.music_target||!cfg.account_scope){toast('Kein Wiedergabeziel oder Konto');return}
 if(busy||!connected)return;
 const target=cfg.music_target,scope=cfg.account_scope,r=room,isPlayback=playbackActions.has(action);
 const {uiLabel,...wireExtra}=extra;
 if(isPlayback&&playbackIntent){toast('Wiedergabeaktion läuft noch');return}
 const p=isPlayback?beginPlayback(action,value,extra,target,scope,r):null;
 return perform(async()=>{
  try{
   const res=await api('music/command',{action,value,source:target,expected_source:target,expected_account_scope:scope,scoped:true,audio_source:music.audio_source||'',radio_station_id:music.radio_station_id||music.track_id||'',...wireExtra},r);
   if(p&&playbackIntent===p){
    if(res?.accepted===false||res?.outcome==='rejected'){finishPlayback('Wiedergabeaktion abgelehnt');throw Error('Wiedergabeaktion abgelehnt')}
    p.ack=true;p.confirmed=res?.confirmed===true;for(const delay of [900,2500,5000])setTimeout(()=>{if(playbackIntent===p&&p.room===room&&p.scope===cfg.account_scope)refresh()},delay);p.deadline=Date.now()+(res?.speaker_start==='pending'?(Math.min(120,Math.max(5,Number(res.speaker_start_timeout)||120))+10)*1000:25000);
   }
   return res
  }catch(e){if(p&&playbackIntent===p){if(e.http>=400&&e.http<500)finishPlayback(e.message||'Wiedergabe abgelehnt');else{p.ack=true;p.deadline=Date.now()+25000;for(const delay of [900,2500,5000])setTimeout(()=>{if(playbackIntent===p)refresh()},delay)}}throw e}
 },after);
}
function option(value,label){return new Option(label,value)}
function labelledSelect(label,choices,value){let wrap=el('label',null,'filter-label'),sel=el('select');wrap.append(el('span',label,'sub'),sel);for(const [v,n] of choices)sel.append(option(v,n));if(choices.some(x=>x[0]===value))sel.value=value;return [wrap,sel]}
const sourceNames={spotify_direct:'Spotify',music_assistant:'Music Assistant',home_assistant:'Home Assistant'};
let searchDraft='',searchSource='all',searchKind='all';
function renderSearch(main){
 let f=el('form',null,'search-form'),line=el('div',null,'search'),i=el('span');i.innerHTML=icon('search');
 const q=el('input');q.type='search';q.placeholder='Musik und Hörinhalte suchen';q.setAttribute('aria-label','Musik, Hörbücher und Podcasts suchen');q.value=searchDraft;q.minLength=2;q.maxLength=120;q.required=true;q.oninput=()=>searchDraft=q.value;
 const submit=button('Suchen',()=>{},'secondary-action search-submit');submit.type='submit';submit.setAttribute('aria-label','Suchen');const submitIcon=el('span',null,'search-submit-icon');submitIcon.innerHTML=icon('search');const submitText=el('span','Suchen','search-submit-text');submit.replaceChildren(submitIcon,submitText);line.append(i,q,submit);f.append(line);
 const filters=el('div',null,'search-filters'),[srcWrap,src]=labelledSelect('Quelle',[['all','Alle'],...cfg.search_sources.map(x=>[x,sourceNames[x]||x])],searchSource);
 const kinds=[['all','Alle'],['tracks','Titel'],['albums','Alben'],['artists','Künstler'],['playlists','Playlists'],['podcasts','Podcasts'],['episodes','Folgen']];
 const [kindWrap,kind]=labelledSelect('Medientyp',kinds,searchKind);
 const update=()=>{for(const opt of kind.children)if(opt.value==='podcasts'||opt.value==='episodes')opt.disabled=src.value==='music_assistant'||!cfg.search_sources.includes('spotify_direct');if(kind.children&&[...kind.children].some(o=>o.value===kind.value&&o.disabled))kind.value='all';searchSource=src.value;searchKind=kind.value};src.onchange=update;kind.onchange=update;update();
 if(document.body.classList.contains('rack-theme')){f.classList.add('rack-search-form');f.replaceChildren(el('h2','Musik & Hörinhalte','rack-module-title'),line);q.classList.add('rack-edit');kind.classList.add('rack-choice');submit.classList.add('rack-key');kind.setAttribute('aria-label','Medientyp');q.placeholder='Suchen …';line.replaceChildren(q,kind,submit);if(cfg.search_sources.length>1)filters.append(srcWrap);else{src.value='all';update();filters.hidden=true}}else{filters.append(kindWrap);if(cfg.search_sources.length>1)filters.append(srcWrap);else{src.value='all';update()}}f.append(filters);f.onsubmit=e=>{e.preventDefault();searchDraft=q.value;searchSource=src.value;searchKind=kind.value;browse(kind.value,'q='+encodeURIComponent(q.value.trim())+'&search_source='+encodeURIComponent(src.value),'Suchergebnisse')};main.append(f);
}
async function openRadioDiscovery(intent){
 if(busy||!connected||!music.radio_discovery)return;
 if(page!=='Music'){page='Music';renderNav()}
 const g=++generation;const discoveryRoom=room,discoveryScope=cfg.account_scope;let searchNo=0;const still=()=>connected&&currentView==='radio-discovery'&&room===discoveryRoom&&cfg.account_scope===discoveryScope;currentView='radio-discovery';const main=$('#main');main.classList.remove('room-content');main.replaceChildren(button('← Zurück',()=>{openPage('Music');if(window.matchMedia?.('(max-width:720px)').matches)window.scrollTo(0,0)}),el('h1','Radiofunde'));
 const q=el('input');q.value=music.radio_query||'';q.placeholder='Interpret und Titel';q.setAttribute('aria-label','Interpret und Titel');q.required=true;q.minLength=2;q.maxLength=120;
 const form=el('form',null,'search'),submit=button('Suchen',()=>{});submit.type='submit';form.append(q,submit);main.append(form);
 if(!q.value)msg(main,'Keine eindeutigen Titelinformationen vom Sender. Du kannst selbst suchen.');
 const panel=el('section',null,'discovery-destination'),label=el('h2','Ziel-Playlist');panel.append(label);
 const note=el('p','','sub');panel.append(note);main.append(panel);
 const results=el('div',null,'result-box');main.append(results);
 const perms=music.radio_discovery;
 let selected=music.radio_playlist||null,chosen='',destinationReady=false,selector=null;
 const message=()=>{note.textContent=selected?'Standard: '+selected.name:'Noch keine Standard-Playlist ausgewählt.'};
 message();
 if(!perms.favorite||!perms.playlist)msg(panel,'Für fehlende Spotify-Schreibrechte bitte Spotify im Master erneut autorisieren.');
 if(perms.playlist){
  const [wrap,sel]=labelledSelect('Playlist auswählen',[['','Bitte auswählen']],'');selector=sel;const save=button('Als Standard speichern',()=>{if(sel.value)musicCommand('radio_playlist_target',sel.value,{},res=>{selected=res.radio_playlist;message();save.disabled=true})});save.disabled=true;sel.onchange=()=>{chosen=sel.value;save.disabled=!chosen||chosen===selected?.id};panel.append(wrap,save);
  if(perms.create_private){const createForm=el('form',null,'shortcut-editor'),name=el('input');name.required=true;name.maxLength=100;name.placeholder='Name der neuen privaten Playlist';name.setAttribute('aria-label','Neue private Playlist');
  const standard=el('input');standard.type='checkbox';const standardLabel=el('label',null,'check-label');standardLabel.append(standard,document.createTextNode(' Als Standard für Radiofunde verwenden'));
  const create=button('Private Playlist erstellen',()=>{});create.type='submit';createForm.append(name,standardLabel,create);panel.append(createForm);
  createForm.onsubmit=e=>{e.preventDefault();if(!name.value.trim())return;musicCommand('radio_playlist_create',null,{name:name.value.trim(),make_default:standard.checked},res=>{if(!still()||!res.created_playlist)return;const v=res.created_playlist;sel.append(option(v.id,v.name));sel.value=v.id;chosen=v.id;destinationReady=true;selected=res.radio_playlist||selected;message();save.disabled=chosen===selected?.id;name.value='';toast('Private Playlist erstellt · '+v.name)})};}
  api('music/media?category=radio_playlists').then(x=>{if(!still())return;sel.replaceChildren(option('','Bitte auswählen'),...(x.items||[]).map(v=>option(v.id,v.name)));selected=x.default||null;if(selected&&(x.items||[]).some(v=>v.id===selected.id)){sel.value=selected.id;chosen=selected.id}else if(selected){selected=null;message()}destinationReady=true;message();if(!x.items?.length)msg(panel,'Keine beschreibbaren eigenen Playlists verfügbar.');}).catch(e=>{if(still())msg(panel,e.message,true)});
 }
 async function search(){
  if(!still()||busy||q.value.trim().length<2)return;const call=++searchNo;const query=q.value.trim();results.replaceChildren();msg(results,'Suche in Spotify …');
  try{const x=await api('music/media?category=tracks&search_source=spotify_direct&q='+encodeURIComponent(query));if(!still()||call!==searchNo)return;results.replaceChildren();if(!x.items?.length)msg(results,'Keine passenden Titel gefunden.');else msg(results,'Bitte den richtigen Titel auswählen. Das Radio läuft weiter.');
   for(const v of x.items||[]){const row=el('article',null,'discovery-result'),w=el('div',null,'grow');w.append(el('strong',v.name),el('p',v.subtitle||'','sub'));const a=el('div',null,'row-actions'),args={category:'tracks',search_ref:v.search_ref};
    if(perms.playlist){a.append(button('Zur gewählten Playlist',()=>{const dest=selector?.value||'';if(!destinationReady||!dest){toast('Bitte zuerst eine Playlist auswählen');return}musicCommand('radio_add_playlist',v.id,{...args,playlist:dest})},intent==='playlist'?'primary':'secondary-action'))}
    if(perms.favorite)a.append(button('Zu Lieblingssongs',()=>musicCommand('radio_add_favorite',v.id,args),intent==='favorite'?'primary':'secondary-action'));
    row.append(w,a);results.append(row);
   }
  }catch(e){if(still()&&call===searchNo){results.replaceChildren();msg(results,e.message,true)}}
 }
 // No playback command; even a station without metadata supports manual search.
 form.onsubmit=e=>{e.preventDefault();search()};
 if(q.value.length>=2)search();
 if(window.matchMedia?.('(max-width:720px)').matches)main.scrollIntoView({block:'start'});
}
function recentWeb(){try{return JSON.parse(localStorage.getItem('curnt_recent_'+cfg.account_scope)||'[]').slice(0,12)}catch(e){return []}}
function rememberWeb(item,cat){if(!cfg.account_scope||!/^spotify:(album|playlist|track):[A-Za-z0-9]+$/.test(item.id||''))return;const entry={id:item.id,name:item.name||item.title,cat};try{localStorage.setItem('curnt_recent_'+cfg.account_scope,JSON.stringify([entry,...recentWeb().filter(v=>v.id!==entry.id)].slice(0,12)))}catch(e){}}
async function playRecentWeb(v){
 if(busy||!connected||!cfg.music_target)return;
 const g=generation,r=room,scope=cfg.account_scope;
 try{const x=await api('music/media?shared='+encodeURIComponent(v.id));if(!epoch(g)||room!==r||cfg.account_scope!==scope)return;const item=(x.items||[]).find(i=>i.id===v.id);if(!item?.search_ref)throw Error('Titel nicht mehr verfügbar');musicCommand('play_media',v.id,{category:v.cat,search_ref:item.search_ref,ordered_album:v.cat==='albums',uiLabel:item.name||v.name},res=>{if(res?.accepted===true)rememberWeb(v,v.cat)})}catch(e){if(epoch(g))toast(e.message)}
}
const rackBookmarkMenus=new Set();
function rackLegend(symbol){const mark=el('span',null,'rack-history-legend');mark.innerHTML=icon(symbol);mark.setAttribute('aria-hidden','true');return mark}
function rackIconKey(b,symbol,label){const i=el('span');i.innerHTML=icon(symbol);b.replaceChildren(i);b.classList.add('rack-icon-key');b.setAttribute('aria-label',label);b.title=label;return b}
function renderBookmarks(main){
 const s=section(main,document.body.classList.contains('rack-theme')?'Weiterhören & Verlauf':'Weiterhören & zuletzt gestartet','section bookmark-section');
 const rack=document.body.classList.contains('rack-theme'),bar=el('div',null,'bookmark-tools');
 const sync=button(rack?'Abgleichen':'Mit Spotify abgleichen',()=>musicCommand('bookmark_sync'));sync.title='Mit Spotify abgleichen';sync.setAttribute('aria-label','Mit Spotify abgleichen');bar.append(sync);
 if(music.bookmarks?.length){if(rack){const heading=s.children[0],head=el('div',null,'rack-bookmark-head');s.replaceChildren(head);head.append(heading,bar)}else s.append(bar)}
 if(music.bookmark_write_authorized===false)s.append(el('p','Lesezeichen sind lokal gespeichert. Für den Spotify-Abgleich unter Mein Zuhause → Spotify erneut autorisieren.','sub'));
 const statuses={pending:'Spotify-Abgleich läuft',synced:'Mit Spotify abgeglichen',local_only:'Lokal gespeichert',error:'Spotify-Abgleich nicht bestätigt',external_retained:'Abgeglichen · andere Favoriten beibehalten'};
 for(const v of music.bookmarks||[]){
  const r=el('article',null,'bookmark-card'),w=el('div',null,'grow');
  const title=el('h3',v.album,'name'),subtitle=el('div',[v.chapter,format(v.position_ms/1000)].filter(Boolean).join(' · '),'sub');
  title.title=v.album||'';subtitle.title=[v.chapter,format(v.position_ms/1000)].filter(Boolean).join(' · ');w.append(title,subtitle);
  const details=el('div',null,'rack-history-details');
  if(Number.isFinite(v.duration_ms)&&v.duration_ms>0){
   const progress=el('progress');progress.max=v.duration_ms;progress.value=Math.min(v.position_ms,v.duration_ms);progress.setAttribute('aria-label','Fortschritt im Kapitel');
   const duration=el('div',format(v.position_ms/1000)+' von '+format(v.duration_ms/1000)+' im Kapitel','sub');
   if(rack){w.append(progress);details.append(duration)}else w.append(progress,duration);
  }
  const syncStatus=el('div',statuses[v.sync_status]||'Lokal gespeichert','bookmark-status '+(v.sync_status==='error'?'fault':''));
  if(rack){if(v.sync_status==='error'||v.sync_status==='pending')w.append(syncStatus);else details.append(syncStatus);details.append(el('div',v.album,'rack-history-fulltitle'));if(v.chapter)details.append(el('div',v.chapter,'sub'))}else w.append(syncStatus);
  const actions=el('div',null,'bookmark-card-actions');
  const auto=button(v.auto?'Automatisch speichern · an':'Automatisch speichern · aus',()=>musicCommand('bookmark_auto_set',v.album_uri,{enabled:!v.auto}),'secondary-action');
  auto.setAttribute('aria-pressed',String(!!v.auto));
  const remove=button('Lesezeichen entfernen',()=>{if(confirm('Lesezeichen „'+v.album+'“ entfernen? Andere Spotify-Favoriten bleiben erhalten.'))musicCommand('bookmark_remove',v.album_uri)},'bookmark-remove');
  const resume=button('Weiterhören',()=>musicCommand('bookmark_resume',v.album_uri),'primary','player_play');
  const restart=button('Album von Anfang an',()=>musicCommand('bookmark_from_start',v.album_uri));
  if(document.body.classList.contains('rack-theme')){
   r.classList.add('rack-history-card');const key=(cfg.account_scope||'')+'|'+v.album_uri;
   const more=button('',()=>{actions.hidden=!actions.hidden;more.setAttribute('aria-expanded',String(!actions.hidden));if(actions.hidden)rackBookmarkMenus.delete(key);else rackBookmarkMenus.add(key)},'rack-icon-key','more');
   more.title='Weitere Aktionen';more.setAttribute('aria-label','Weitere Aktionen für '+v.album);actions.hidden=!rackBookmarkMenus.has(key);more.setAttribute('aria-expanded',String(!actions.hidden));
   const keys=el('div',null,'rack-history-keys');keys.append(more,rackIconKey(resume,'player_play','Weiterhören · '+v.album));actions.append(details,restart,auto,remove);
   r.append(rackLegend('player_bookmark'),w,keys,actions);
  }else{actions.append(resume,restart,auto,remove);r.append(w,actions)}s.append(r);
 } const seen=new Set((music.bookmarks||[]).flatMap(v=>[v.album_uri,v.track_uri]));
 for(const v of recentWeb().filter(v=>!seen.has(v.id)).slice(0,4)){const r=el('article',null,'bookmark-card'),w=el('div',null,'grow');w.append(el('h3',v.name,'name'),el('div','Zuletzt gestartet','sub'));const play=button('Abspielen',()=>playRecentWeb(v),'primary','player_play');if(document.body.classList.contains('rack-theme')){r.classList.add('rack-history-card','rack-recent-card');const keys=el('div',null,'rack-history-keys');keys.append(rackIconKey(play,'player_play','Abspielen · '+v.name));r.append(rackLegend('library_playlist'),w,keys)}else r.append(w,play);s.append(r)}
}

function renderSeries(main){
 const s=section(main,'Hörspiel-Serien','section series-section');
 if(music.series?.length){
  for(const series of music.series){
   const card=el('article',null,'series-card'),w=el('div',null,'grow');
   const ep=series.current_episode;
   w.append(el('strong',series.name),el('p',ep?('Als Nächstes: '+episodeTitle(ep)):series.finished?'Ende der gewählten Folgen erreicht':series.count?'Startfolge auswählen oder neue Folgen hinzufügen':'Noch keine Folgen','sub'));
   if(ep?.position)w.append(el('p','Weiter bei '+(ep.position.chapter||'Kapitel')+' · '+format(Math.floor(ep.position.position_ms/1000)),'sub'));
   const actions=el('div',null,'series-actions');
   if(ep){const label=ep.position?'Weiterhören':'Folge starten',play=button(label,()=>musicCommand('series_play',series.id,{album_uri:ep.album_uri}),'primary series-play','player_play');play.setAttribute('aria-label',label+' · '+series.name);play.title=label;actions.append(play)}
   const manage=button('Serie verwalten',()=>openSeries(series.id),'secondary-action series-manage-link');
   if(document.body.classList.contains('rack-theme')){card.classList.add('rack-series-card');const play=actions.querySelector('.series-play');if(play)rackIconKey(play,'player_play',(ep.position?'Weiterhören':'Folge starten')+' · '+series.name);actions.append(rackIconKey(manage,'more','Serie verwalten · '+series.name));card.append(w,actions)}else{actions.append(manage);card.append(w,actions)}s.append(card)
  }
 }
 const addPanel=el('details',null,'series-add');addPanel.append(el('summary','Serie hinzufügen'));const create=el('form',null,'series-search'),name=el('input');name.placeholder='Name der Hörspiel-Serie';name.required=true;name.maxLength=80;name.setAttribute('aria-label','Name der Hörspiel-Serie');
 const add=button('Serie anlegen',()=>{});add.type='submit';create.append(name,add);create.onsubmit=e=>{e.preventDefault();musicCommand('series_create',null,{name:name.value.trim()},()=>{name.value='';addPanel.open=false;toast('Serie angelegt')})};addPanel.append(create);s.append(addPanel)
}
function episodeTitle(v){return 'Folge '+v.number+' · '+episodeName(v)}
function episodeName(v){const name=String(v.name||'');const m=name.match(/^(\d{1,4})[\s:/.–-]+(.*)$/);return m&&Number(m[1])===Number(v.number)?m[2]:name}
let seriesOpenSerial=0;
async function openSeries(id){
 const serial=++seriesOpenSerial;
 currentView='series';const main=$('#main'),sc=cfg.account_scope,r=room,g=generation;main.replaceChildren(button('← Zurück',()=>openPage('Music')),el('h1','Reihe'));msg(main,'Wird geladen …');let series;
 try{series=await api('music/media?category=series_detail&series_id='+encodeURIComponent(id));if(serial!==seriesOpenSerial||!epoch(g)||sc!==cfg.account_scope||r!==room||currentView!=='series')return}catch(e){if(epoch(g)){msg(main,e.message,true)}return}
 main.replaceChildren(button('← Zurück',()=>openPage('Music')),el('h1',series.name));
 const ep=series.episodes.find(v=>v.album_uri===series.current);
 const focus=el('section',null,'series-current');
 if(ep){
  const copy=el('div',null,'grow');copy.append(el('div',ep.position?'Weiterhören':'Aktuelle Folge','sub'),el('h2',episodeTitle(ep)));
  if(ep.position)copy.append(el('p',(ep.position.chapter||'Kapitel')+' · '+format(Math.floor(ep.position.position_ms/1000)),'sub'));
  const actions=el('div',null,'series-actions');
  actions.append(button(ep.position?'Weiterhören':'Folge starten',()=>musicCommand('series_play',id,{album_uri:ep.album_uri}),'primary','player_play'),button('Aktuelle Folge von Anfang an',()=>musicCommand('series_play',id,{album_uri:ep.album_uri,restart:true})),button('Als gehört markieren',()=>{if(confirm('Folge vollständig gehört?'))seriesAction('series_complete',{album_uri:ep.album_uri})}));
  focus.append(copy,actions);main.append(focus)
 }else if(series.finished){msg(main,'Alle gewählten Folgen gehört. Wähle eine andere Folge oder ergänze die Reihe.')}
 const manage=el('details',null,'series-manage');manage.append(el('summary','Serie bearbeiten · Folgen hinzufügen'));manage.open=!series.episodes.length;main.append(manage);
 const importSection=section(manage,'Serienfolgen aus Spotify übernehmen'),artistForm=el('form',null,'series-search'),artistQuery=el('input'),artistSubmit=button('Interpreten suchen',()=>{});artistQuery.value=series.name;artistQuery.required=true;artistQuery.minLength=2;artistQuery.maxLength=120;artistQuery.setAttribute('aria-label','Interpret der Hörspielreihe');artistSubmit.type='submit';artistForm.append(artistQuery,artistSubmit);importSection.append(artistForm);
 const imports=el('div',null,'result-box');importSection.append(imports);let importCall=0;
 const importStill=()=>connected&&currentView==='series'&&room===r&&cfg.account_scope===sc&&main.contains(imports);
 artistForm.onsubmit=async e=>{e.preventDefault();if(busy)return;let n=++importCall;imports.replaceChildren();msg(imports,'Suche …');try{let x=await api('music/media?category=artists&search_source=spotify_direct&q='+encodeURIComponent(artistQuery.value.trim()));if(!importStill()||n!==importCall)return;imports.replaceChildren();if(!x.items?.length)msg(imports,'Keine Interpreten gefunden.');for(const artist of x.items||[]){const result=el('div',null,'series-result');result.append(el('strong',artist.name),button('Alben prüfen',()=>previewArtist(artist)));imports.append(result)}}catch(e){if(importStill()&&n===importCall){imports.replaceChildren();msg(imports,e.message,true)}}};
 async function previewArtist(artist){
  if(busy)return;let n=++importCall;imports.replaceChildren();msg(imports,'Nummerierte Alben werden geprüft …');try{
   const x=await api('music/media?category=series_artist_preview&artist='+encodeURIComponent(artist.id)+'&ref='+encodeURIComponent(artist.search_ref));if(!importStill()||n!==importCall)return;imports.replaceChildren();if(x.partial)msg(imports,'Katalog begrenzt; möglicherweise fehlen weitere Alben.');if(x.skipped)msg(imports,x.skipped+' Alben ohne eindeutige Folgenummer oder mit doppelter Nummer ausgelassen. Specials einzeln hinzufügen.');if(!x.items?.length){msg(imports,'Keine eindeutig nummerierten Folgen gefunden. Einzelne Alben unten hinzufügen.');return}
   const group=el('div',null,'series-import-list'),checks=[],existing=new Set(series.episodes.map(v=>v.album_uri)),numbers=new Set(series.episodes.map(v=>v.number));
   const accept=button('Auswahl übernehmen',()=>{let mask=checks.map(c=>c.checked&&!c.disabled?'1':'0').join('');if(!mask.includes('1'))return;musicCommand('series_import',id,{preview_id:x.preview_id,selection:mask},async res=>{toast(res.imported_count+' Folgen übernommen');await openSeries(id)})},'primary');
   const count=()=>{let total=checks.filter(c=>c.checked&&!c.disabled).length;accept.textContent=total+' Folgen übernehmen';accept.disabled=total===0};
   for(const v of x.items){const label=el('label',null,'check-label'),check=el('input');check.type='checkbox';check.disabled=existing.has(v.album_uri)||numbers.has(v.number);check.checked=!check.disabled;check.onchange=count;checks.push(check);label.append(check,el('span',episodeTitle(v)+(check.disabled?' (bereits zugeordnet)':'')));group.append(label)}
   const tools=el('div',null,'series-import-tools'),all=button('Alle / keine',()=>{let enable=!checks.some(c=>c.checked&&!c.disabled);for(let c of checks)if(!c.disabled)c.checked=enable;count()});tools.append(el('span','Folgen prüfen und auswählen','sub'),all);const footer=el('div',null,'series-import-footer');footer.append(accept);count();imports.append(tools,group,footer)
  }catch(e){if(importStill()&&n===importCall){imports.replaceChildren();msg(imports,e.message,true)}}
 }
 const search=section(manage,'Einzelne Folgen hinzufügen'),form=el('form',null,'series-search'),q=el('input'),submit=button('Spotify durchsuchen',()=>{});q.value=series.name;q.required=true;q.maxLength=120;q.minLength=2;q.setAttribute('aria-label','Spotify-Albensuche');submit.type='submit';form.append(q,submit);search.append(form);
 const results=el('div',null,'result-box');search.append(results);
 const searchRoom=room,searchScope=cfg.account_scope;let searchNo=0;
 const still=()=>connected&&currentView==='series'&&room===searchRoom&&cfg.account_scope===searchScope&&main.contains(results);
 async function reload(){if(still())await openSeries(id)}
 function seriesAction(action,extra){musicCommand(action,id,extra,()=>reload())}
 form.onsubmit=async e=>{e.preventDefault();if(busy)return;const n=++searchNo;results.replaceChildren();msg(results,'Suche …');try{let x=await api('music/media?category=albums&search_source=spotify_direct&q='+encodeURIComponent(q.value.trim()));if(!still()||n!==searchNo)return;results.replaceChildren();if(!x.items?.length)msg(results,'Keine Alben gefunden.');for(const v of x.items||[]){const row=el('article',null,'discovery-result'),w=el('div',null,'grow');w.append(el('strong',v.name),el('p',v.subtitle||'','sub'));const f=el('form',null,'series-episode-form'),number=el('input');number.type='number';number.min=1;number.max=9999;number.step=1;number.required=true;number.placeholder='Nr.';number.setAttribute('aria-label','Folgenummer für '+v.name);
 const match=(v.name||'').match(/(?:^|[\s:–-])(?:Folge\s*)?(\d{1,4})(?=[:.\s–-]|$)/i);if(match)number.value=String(Number(match[1]));
 const add=button('Hinzufügen',()=>{});add.type='submit';f.append(number,add);f.onsubmit=e=>{e.preventDefault();if(!f.checkValidity())return;musicCommand('series_add',v.id,{series_id:id,number:Number(number.value),category:'albums',search_ref:v.search_ref},()=>{add.disabled=true;add.textContent='Hinzugefügt';number.disabled=true;toast('Folge '+number.value+' hinzugefügt')})};row.append(w,f);results.append(row)}}catch(e){if(still()&&n===searchNo){results.replaceChildren();msg(results,e.message,true)}}};
 manage.append(button('Folgenliste aktualisieren',()=>openSeries(id)));manage.append(button('Serie löschen',()=>{if(confirm('Serie mit sämtlichen Folgen und ihrem Hörfortschritt löschen? Spotify-Alben und separate Lesezeichen bleiben erhalten.'))musicCommand('series_remove',id,{},async()=>{music=await api('music/state');currentView='';renderMusicHome()})},'bookmark-remove'));
 const list=section(main,'Folgen · '+series.episodes.length,'series-episodes section');
 if(!series.episodes.length){msg(list,'Füge zuerst Folgen aus Spotify hinzu.');return}
 const bar=el('div',null,'series-list-tools'),filter=el('input'),edit=button('Folgen bearbeiten',()=>{const on=list.classList.toggle('editing');edit.textContent=on?'Bearbeitung beenden':'Folgen bearbeiten';edit.setAttribute('aria-pressed',String(on))});
 filter.type='search';filter.placeholder='Folge suchen …';filter.setAttribute('aria-label','Folge nach Nummer oder Titel suchen');edit.setAttribute('aria-pressed','false');bar.append(filter,edit);list.append(bar);
 const rows=el('div',null,'series-episode-list'),empty=el('p','Keine passenden Folgen','sub');empty.hidden=true;list.append(rows,empty);
 for(const v of series.episodes){const row=el('article',null,'series-episode'),w=el('div',null,'grow'),current=v.album_uri===series.current;row.classList.toggle('current',current);w.append(el('strong',episodeName(v)));if(current||v.completed)w.append(el('span',current?'Aktuelle Folge':'Gehört','sub'));const remove=button('Entfernen',()=>{if(confirm('Diese Folge aus der Reihe entfernen?'))seriesAction('series_remove_episode',{album_uri:v.album_uri})},'series-remove bookmark-remove');row.append(el('span',String(v.number),'episode-number'),w,button(current?'Ausgewählt':'Hier beginnen',()=>seriesAction('series_select',{album_uri:v.album_uri})),remove);if(current)row.children[2].disabled=true;row.dataset.search=(v.number+' '+v.name).toLowerCase();rows.append(row)}
 filter.oninput=()=>{let found=0;for(const row of rows.children){row.hidden=!row.dataset.search.includes(filter.value.trim().toLowerCase());if(!row.hidden)found++}empty.hidden=found>0};
}
let sleepOpen=false;
const velvetSleepBank=$('#velvetSleepBank');
if(velvetSleepBank)velvetSleepBank.onchange=e=>{
 if(e.target.name==='velvetSleepDuration'&&e.target.checked&&!e.target.disabled)$('#sleepMode').value=e.target.value;
};
function renderSleep(){
 const box=$('#sleepActions'),job=music.sleep_timer;
 const running=job&&['running','pausing'].includes(job.status);
 box.hidden=!(music.can_sleep_timer||job);
 $('#sleepToggle').hidden=!!running||!music.can_sleep_timer;
 $('#sleepCancel').hidden=!running;
 $('#sleepExtend').hidden=!running||job?.status==='pausing';
 $('#sleepExtend').disabled=busy;
 $('#sleepExtend').textContent=job?.mode==='end'?'15 min ab jetzt':'+15 min';
 $('#sleepCancel').disabled=busy||job?.status==='pausing';
 $('#sleepStatus').textContent=running?(job.status==='pausing'?'Pause wird bestätigt …':job.mode==='end'?'Sleep-Timer · am Folgenende':'Sleep-Timer · '+format(Math.max(0,Math.ceil((job.deadline||0)-Date.now()/1000)))):(job?.message||'');
 if(job?.save_error)$('#sleepStatus').textContent+=' · Lesezeichen nicht gespeichert';
 $('#sleepForm').hidden=!sleepOpen||!music.can_sleep_timer||!!running;
 $('#sleepEnd').disabled=!music.can_sleep_end;
 if(!music.can_sleep_end&&$('#sleepMode').value==='end')$('#sleepMode').value='15';
 const bank=$('#velvetSleepBank');
 if(bank)for(const key of bank.querySelectorAll('input')){
   key.checked=key.value===$('#sleepMode').value;
   key.disabled=busy||(key.value==='end'&&!music.can_sleep_end);
   key.parentElement.hidden=key.value==='end'&&!music.can_sleep_end;
 }
 $('#sleepSave').disabled=!music.can_sleep_save;
 if(!music.can_sleep_save)$('#sleepSave').checked=false;
 $('#sleepFade').disabled=music.can_volume!==true;
 if(music.can_volume!==true)$('#sleepFade').checked=false;
 $('#sleepStart').disabled=busy;
 if(!music.can_sleep_timer||running)sleepOpen=false;
}
function renderMusicHome(){if(page!=='Music')return;currentView='';let main=$('#main');main.replaceChildren();let hero=el('div',null,'hero music-home-title'),words=el('div');words.append(el('h1','Was möchtest du hören?'));hero.append(words);if(!document.body.classList.contains('rack-theme'))main.append(hero);if(cfg.catalogue_search&&cfg.search_sources?.length)renderSearch(main);if(music.bookmarks?.length||recentWeb().length)renderBookmarks(main);if(music.series_supported)renderSeries(main);if(music.shortcuts?.length){let s=section(main,'Meine Schnellzugriffe'),grid=el('div',null,'shortcuts');for(const v of music.shortcuts){const item=el('div',null,'shortcut-card');item.append(tile(v.name,v.media_name,'star',()=>musicCommand('shortcut_play',v.id)),button('Entfernen',()=>{if(confirm('Schnellzugriff entfernen?'))musicCommand('shortcut_remove',v.id,{},()=>toast('Schnellzugriff entfernt'))},'bookmark-remove'));grid.append(item)}s.append(grid)}let cats=music.media_categories||[];if(cats.length){let s=section(main,'Bibliothek'),grid=el('div',null,'library');for(const c of cats){let label=categories[c]||[c,'library_playlist'];grid.append(tile(label[0],'',label[1],()=>browse(c)))}s.append(grid)}else msg(main,'Noch keine Musikquellen verfügbar. Prüfe Raum- und App-Konfiguration im Master.');lastHome=JSON.stringify([music.media_categories,music.bookmarks,music.bookmark_write_authorized,music.series_supported,music.series,music.shortcuts,cfg.display_name,cfg.catalogue_search])}
function shortcutEditor(row,v,options){
 if(row.querySelector('.shortcut-editor'))return;
 const form=el('form',null,'shortcut-editor'),name=el('input');name.required=true;name.maxLength=60;name.value=String(v.name||v.title||'').slice(0,60);name.placeholder='Name des Schnellzugriffs';name.setAttribute('aria-label','Name des Schnellzugriffs');
 const [sceneWrap,scene]=labelledSelect('Raumszene (optional)',[['','Keine'],...(music.shortcut_scenes||[]).map(s=>[s.id,s.name])],'');
 form.append(el('label','Name','sub'),name);if(music.shortcut_scenes?.length)form.append(sceneWrap);
 const act=el('div',null,'row-actions'),save=button('Speichern',()=>{},'primary');save.type='submit';act.append(save,button('Abbrechen',()=>form.remove()));form.append(act);
 form.onsubmit=e=>{e.preventDefault();musicCommand('shortcut_save',v.id,{...options,name:name.value.trim(),scene:scene.value||''},()=>{toast('Schnellzugriff gespeichert');form.remove()})};row.append(form)
}
async function browse(c,extra='',heading){if(busy)return;const g=++generation;currentView='browse';const main=$('#main');main.replaceChildren(button('← Zurück',()=>openPage('Music')),el('h1',heading||categories[c]?.[0]||c));let box=el('div',null,'result-box');msg(box,'Wird geladen …');main.append(box);try{let x=await api('music/media?category='+encodeURIComponent(c)+(extra?'&'+extra:''));if(!epoch(g))return;box.replaceChildren();if(x.partial)msg(box,'Nicht alle Musikquellen sind verfügbar.');if(!x.items?.length)msg(box,'Keine Einträge gefunden.');for(const v of x.items||[]){const cat=v.category||c, row=el('div',null,'media-row'),w=el('div',null,'grow');w.append(el('div',v.name||v.title,'name'),el('div',[v.subtitle,v.media_provider].filter(Boolean).join(' · '),'sub'));row.append(w);let options={uiLabel:v.name||v.title,category:cat,search_ref:v.search_ref,ordered_album:cat==='albums',show:cat==='episodes'?new URLSearchParams(extra).get('show')||undefined:undefined};if(v.available!==false&&v.is_playable!==false){if(cat==='artists'||cat==='podcasts'||cat==='albums'||cat==='playlists'){row.append(button('Öffnen',()=>cat==='podcasts'?browse('episodes','show='+encodeURIComponent(v.id),v.name):browse(cat,'parent='+encodeURIComponent(v.id)+(v.search_ref?'&ref='+encodeURIComponent(v.search_ref):''),v.name)))}if(cat!=='artists'&&cat!=='podcasts'){row.append(button('Abspielen',()=>musicCommand('play_media',v.id,options,res=>{if(res?.accepted===true)rememberWeb(v,cat)}),'primary','player_play'));if(cat==='tracks'&&cfg.queue_tracks_supported&&own()&&music.playing){let ma=music.audio_source==='music_assistant'&&v.id?.includes('://track/'),sp=music.audio_source!=='radio'&&music.audio_source!=='music_assistant'&&v.id?.startsWith('spotify:track:');if(ma||sp)row.append(button('Zur Warteschlange',()=>musicCommand('queue_track',v.id,{...options,mode:'add'})));if(ma)row.append(button('Als Nächstes',()=>musicCommand('queue_track',v.id,{...options,mode:'next'})))} }if(cfg.music_shortcuts_supported&&['tracks','albums','playlists','radio'].includes(cat))row.append(button('Schnellzugriff',()=>shortcutEditor(row,v,options)));}box.append(row)}}catch(e){if(epoch(g)){box.replaceChildren();msg(box,e.message,true)}}}
const PRINT_STATES={
 PRINTING:['Druckt','active'],PAUSED:['Pausiert','warning'],PAUSING:['Pausiert …','warning'],RESUMING:['Wird fortgesetzt','active'],
 READY:['Bereit','active'],OPERATIONAL:['Bereit','active'],IDLE:['Bereit','neutral'],FINISHED:['Druck abgeschlossen','active'],COMPLETED:['Druck abgeschlossen','active'],COMPLETE:['Druck abgeschlossen','active'],
 STOPPED:['Gestoppt','neutral'],CANCELLED:['Abgebrochen','neutral'],CANCELED:['Abgebrochen','neutral'],ABORTED:['Abgebrochen','neutral'],
 BUSY:['Beschäftigt','warning'],PREPARING:['Bereitet Druck vor','warning'],ATTENTION:['Aufmerksamkeit erforderlich','warning'],ERROR:['Druckerfehler','fault'],
 OFFLINE:['Nicht erreichbar','fault'],UNAVAILABLE:['Nicht erreichbar','fault'],UNKNOWN:['Status unbekannt','neutral']
};
// Image reads reuse the existing device authorization. The model is cached
// for the job; the camera refreshes only in a visible, explicitly selected
// Print view, through the ordinary status-poll cadence (no separate timer).
const printViews=new Map();
function printView(v){
 const id=String(v.id||''),job=String(v.job_id??'')+'|'+String(v.job_name||v.name||v.file||v.filename||'');
 let entry=printViews.get(id);
 if(!entry||entry.gen!==generation||entry.job!==job){entry={id,gen:generation,job,mode:'model',image:null,attempt:0,waiting:false,holder:null};printViews.set(id,entry)}
 if(!v.camera&&entry.mode==='camera'){entry.mode='model';entry.image=null;entry.attempt=0}
 return entry;
}
function paintPrintImage(entry){
 const h=entry.holder;if(!h)return;h.replaceChildren();
 if(entry.note){entry.note.hidden=true;entry.note.textContent='';}
 const data=entry.image;
 if(data?.jpeg&&/^[A-Za-z0-9+/=\r\n]+$/.test(data.jpeg)){
  const img=el('img');img.alt=data.source==='camera'?'Kamerabild':'Modellvorschau';img.src='data:image/jpeg;base64,'+data.jpeg;h.append(img);
  if(entry.mode==='camera'&&data.source!=='camera'&&entry.note){entry.note.hidden=false;entry.note.textContent='Kamera nicht verfügbar · Modellvorschau';}
 }else h.append(el('span',entry.waiting?'Vorschau wird geladen …':'Keine Vorschau verfügbar','pc-image-note'));
}
function fetchPrintImage(entry){
 if(!entry.id||entry.waiting||page!=='Print'||document.hidden||!document.body.classList.contains('console-theme')||entry.gen!==generation)return;
 const now=Date.now();if(entry.mode==='model'&&entry.image?.jpeg)return;
 if(now-entry.attempt<(entry.mode==='camera'?5000:15000))return;
 entry.attempt=now;entry.waiting=true;if(!entry.image?.jpeg)paintPrintImage(entry);
 const mode=entry.mode,g=entry.gen;
 api('print/image?printer='+encodeURIComponent(entry.id)+'&mode='+mode).then(data=>{
  if(epoch(g)&&page==='Print'&&printViews.get(entry.id)===entry&&entry.mode===mode)entry.image=data;
 }).catch(()=>{}).finally(()=>{
  entry.waiting=false;
  if(epoch(g)&&printViews.get(entry.id)===entry&&entry.mode===mode)paintPrintImage(entry);
  else if(epoch(g)&&printViews.get(entry.id)===entry)fetchPrintImage(entry);
 });
}
function renderPrintPreview(v,card){
 const entry=printView(v),holder=el('div',null,'pc-preview');entry.holder=holder;
 card.append(holder);entry.note=el('div',null,'pc-preview-status');entry.note.hidden=true;card.append(entry.note);
 if(v.camera){
  const modes=el('div',null,'pc-preview-modes');
  for(const [mode,label] of [['model','Modell'],['camera','Kamera']]){
    const b=button(label,()=>{if(entry.mode!==mode){entry.mode=mode;entry.image=null;entry.attempt=0;renderPage(pageData)}});
    b.setAttribute('aria-pressed',String(entry.mode===mode));modes.append(b);
  }card.append(modes);
 }paintPrintImage(entry);fetchPrintImage(entry);
}
function printJobDetails(v,name,info){
 const job=v.job_display||{},wrap=el('div',null,'pc-display-job');
 wrap.append(el('div','Druckauftrag','pc-job-caption'),el('strong',job.title||name,'pc-job-title'));
 if(job.version)wrap.append(el('span','Version '+job.version,'pc-job-version'));
 const facts=el('div',null,'pc-facts pc-job-spec');
 for(const [label,k] of [['Düse','nozzle_mm'],['Schicht','layer_mm'],['Material','material']]){
  if(typeof job[k]!=='string'||!job[k])continue;
  const item=el('div');item.append(el('span',label),el('strong',k.endsWith('_mm')?job[k].replace('.',',')+' mm':job[k]));facts.append(item);
 }
 if(facts.children.length)wrap.append(facts);
 const detail=el('details',null,'pc-original-name'),entry=printView(v);detail.open=!!entry.originalOpen;detail.addEventListener('toggle',()=>{entry.originalOpen=detail.open});detail.append(el('summary','Originaldateiname'),el('p',name,'pc-file'));wrap.append(detail);info.append(wrap);
}
function renderPrintPage(data,main){
 const grid=el('div',null,'pc-grid');main.append(el('h1','Drucker','pc-heading'));
 for(const v of data.printers||[]){
  const state=String(v.state||'UNKNOWN').toUpperCase(),offline=v.code==='unavailable'||['OFFLINE','UNAVAILABLE'].includes(state)||v.http===0;
  const [label,tone]=v.error?(offline?['Nicht erreichbar','fault']:['Status nicht verfügbar','warning']):(PRINT_STATES[state]||PRINT_STATES.UNKNOWN);
  const card=el('article',null,'pc-card'),head=el('div',null,'pc-head'),symbol=el('span',null,'pc-symbol'),title=el('div',null,'grow');
  symbol.innerHTML=icon('nav_print');title.append(el('h2',v.printerName||v.printer_name||'Drucker'),el('span',label,'pc-state '+tone));head.append(symbol,title);card.append(head);
  if(v.error||offline){card.append(el('p',offline?'Der Drucker liefert derzeit keine Daten.':'Der Druckerstatus konnte nicht abgerufen werden.','pc-note'));grid.append(card);continue}
  const idle=['READY','IDLE','OPERATIONAL'].includes(state);const job=!idle&&(v.job_id!=null||!!v.job_name||!!v.name||!!v.file||!!v.filename||['PRINTING','PAUSED','PAUSING','RESUMING','FINISHED','COMPLETED','COMPLETE'].includes(state));
  if(job){
   const consoleView=document.body.classList.contains('console-theme');if(consoleView)renderPrintPreview(v,card);const info=el('div',null,'pc-job');const name=(consoleView&&v.job_name)||v.name||v.file||v.filename;if(name){if(consoleView)printJobDetails(v,name,info);else info.append(el('p',name,'pc-file'));}
   const instrumentView=consoleView||document.body.classList.contains('rack-theme');
   const validProgress=Number.isFinite(v.progress)&&v.progress>=0&&v.progress<=100;
   if(validProgress){
    const progress=el('progress');progress.max=100;progress.value=v.progress;progress.setAttribute('aria-label','Druckfortschritt');
    if(instrumentView){
     const pair=el('div',null,'pc-instrument-pair');
     for(const [label,value] of [['Fortschritt',Math.round(v.progress)+' %'],['Restzeit',Number.isFinite(v.remaining)&&v.remaining>=0?format(v.remaining):'—']]){
      const cell=el('div',null,'pc-instrument-cell');cell.append(el('span',label),el('strong',value));pair.append(cell);
     }
     info.append(pair,progress);
    }else{
     const row=el('div',null,'pc-progress-label');row.append(el('span','Fortschritt'),el('strong',Math.round(v.progress)+' %'));info.append(row,progress);
    }
   }
   const facts=el('div',null,'pc-facts');for(const [label,value] of [['Restzeit',!(instrumentView&&validProgress)&&Number.isFinite(v.remaining)&&v.remaining>=0?format(v.remaining):null],['Druckzeit',Number.isFinite(v.elapsed)&&v.elapsed>=0?format(v.elapsed):null],['Material',!consoleView&&typeof v.material==='string'&&v.material&&!['–','-','unknown','unavailable'].includes(v.material.toLowerCase())?v.material:null]])if(value!=null){const item=el('div');item.append(el('span',label),el('strong',value));facts.append(item)}
   if(facts.children.length)info.append(facts);if(info.children.length)card.append(info);
  }else if(idle)card.append(el('p','Kein Druckauftrag aktiv.','pc-note'));
  grid.append(card)
 }
 if(grid.children.length)main.append(grid);else msg(main,'Keine Drucker freigegeben.')
}
function renderAV(d,main){
 main.append(el('h1','Aktivitäten'));const grid=el('div',null,'av-grid'),last=d.last||{};
 const symbols={tv:'▣',game:'✚',cinema:'▶',music:'♫',other:'◉'};
 for(const a of d.activities||[]){
  const card=el('section',null,'av-card'),head=el('div',null,'av-head'),symbol=el('span',symbols[a.icon]||'◉','av-symbol'),title=el('div',null,'grow');
  title.append(el('h2',a.name));if(last.id===a.id){
   const phase=last.action==='stop'?'Endsequenz':'Startsequenz';
   const label=last.status==='running'?phase+' · Schritt '+last.step+' / '+last.total+(last.phase==='waiting'?' · Wartezeit':' · Wird ausgeführt'):last.status==='failed'?phase+' bei Schritt '+last.step+' abgebrochen':phase+' übermittelt';
   title.append(el('p',label,'av-note'));if(['running','failed'].includes(last.status)&&last.step_name){const operation=({on:'Ein / Ausführen',off:'Aus',source:'Eingang'})[last.step_action]||'';title.append(el('p',[last.step_name,operation,last.step_source,last.phase==='waiting'?last.wait_seconds+' s':''].filter(Boolean).join(' · '),'av-note'))}if(last.status==='running'&&!document.body.classList.contains('velvet-theme')){const progress=el('progress');progress.max=last.total||1;progress.value=Math.max(0,last.step-1);progress.setAttribute('aria-label',label);title.append(progress)}
  }
  head.append(symbol,title);card.append(head);
  const buttons=el('div',null,'row-actions'),cmd=(action,value)=>perform(()=>api('av/command',{room,id:a.id,action,value}));
  const start=button('Starten',()=>cmd('start'),'primary','player_play');start.disabled=d.busy;buttons.append(start);
  if(a.can_stop){const stop=button('Beenden',()=>cmd('stop'));stop.disabled=d.busy;buttons.append(stop)}
  if(document.body.classList.contains('velvet-theme')){
   for(let j=0;j<buttons.children.length;j++){
    const key=buttons.children[j], executing=last.id===a.id&&last.status==='running'&&last.action===(j===0?'start':'stop');
    const count=6,lit=executing&&Number(last.total)>0?Math.min(count,Math.max(0,Math.floor((Number(last.step)-1)*count/Number(last.total)))):0;
    const meter=el('span',null,'velvet-key-meter');meter.setAttribute('aria-hidden','true');
    for(let i=0;i<count;i++){const dot=el('span');dot.classList.toggle('lit',i<lit);meter.append(dot)}
    key.classList.add('velvet-meter-key');key.append(meter);
   }
  }
  card.append(buttons);
  if(last.id===a.id&&last.action==='start'&&last.status==='sent'&&a.has_player){
   const p=d.player||{},ctl=el('div',null,'av-controls');
   ctl.append(el('strong',p.name||'AV-Receiver'));
   if(!p.available)msg(ctl,'Gerätestatus nicht verfügbar');else{
    if(p.source)msg(ctl,'Eingang · '+p.source);
    if(p.sources?.length){const sel=el('select');sel.setAttribute('aria-label','Eingang wählen');sel.append(new Option('Eingang wählen',''));for(const source of p.sources)sel.append(new Option(source,source));sel.value=p.sources.includes(p.source)?p.source:'';const apply=button('Wechseln',()=>{if(sel.value)cmd('source',sel.value)});apply.disabled=d.busy;const line=el('div',null,'av-source');line.append(sel,apply);ctl.append(line)}
    if(p.volume!=null)msg(ctl,'Lautstärke · '+Math.round(p.volume*100)+' %');
    if(p.volume_step||p.volume_set&&p.volume!=null){const volume=el('div',null,'row-actions');volume.append(button('−',()=>p.volume_step?cmd('volume_down'):cmd('volume',Math.max(0,Math.round(p.volume*100)-3))),button('+',()=>p.volume_step?cmd('volume_up'):cmd('volume',Math.min(100,Math.round(p.volume*100)+3))));ctl.append(volume)}
    if(p.mute!=null){const mute=button(p.mute?'Ton einschalten':'Stummschalten',()=>cmd('mute',!p.mute));if(document.body.classList.contains('velvet-theme'))mute.setAttribute('aria-pressed',String(!!p.mute));ctl.append(mute)}
   }for(const control of ctl.querySelectorAll('button,select'))control.disabled=!!d.busy;card.append(ctl)
  }grid.append(card)
 }
 if(!grid.children.length)msg(main,'Für diesen Raum sind keine AV-Aktivitäten eingerichtet.');else main.append(grid);
}
function renderPage(d){pageData=d;let main=$('#main');main.classList.remove('room-content');main.replaceChildren();if(page==='AV'){renderAV(d,main);return}if(page==='Room'){renderRoomPage(d,main);return}if(page==='Print'){renderPrintPage(d,main);return}main.append(el('h1',page,'page-title'));if(page==='Timer'){timerState=d;timerSample=Date.now();let card=section(main,d.name||'Mein Timer','demo-card timer-panel'),count=el('strong',format(d.remaining),'timer-number');count.id='timerCount';card.append(count);let actions=el('div',null,'row-actions');const tcmd=(command,extra={})=>perform(()=>api('timer/command',{command,...extra}));if(d.status==='running'){actions.append(button('+ 1 Minute',()=>tcmd('extend',{expected_run_id:d.run_id})),button('Stoppen',()=>tcmd('stop',{expected_run_id:d.run_id})))}else if(d.needs_ack){actions.append(button('Quittieren',()=>tcmd('ack',{expected_run_id:d.run_id})))}else if(d.status==='firing'){msg(card,'Gong wird ausgeführt …')}else if(['finished','acknowledged','error'].includes(d.status)){actions.append(button('Neuer Timer',()=>tcmd('reset')))}else{let f=el('input');f.type='number';f.min=1;f.max=720;f.step=1;f.value=Math.max(1,Math.round((d.manual_seconds||300)/60));f.setAttribute('aria-label','Minuten');card.append(el('p','Minuten','timer-minutes-label'),f);f.className='timer-minutes-input';actions.append(button('Start',()=>{if(f.checkValidity())tcmd('start',{preset:0,seconds:Number(f.value)*60})},'primary'));(d.presets||[]).forEach((v,i)=>actions.append(button(v.name+' · '+format(v.seconds),()=>tcmd('start',{preset:i+1}))))}card.append(actions);if(d.shared_runs?.length){let s=section(main,'Gemeinsame Timer');for(const v of d.shared_runs){let r=el('div',null,'media-row');r.append(el('div',v.name+' · '+v.device,'grow'),el('strong',format(v.remaining)));for(const [a,t] of v.needs_ack?[['ack','Quittieren']]:v.status==='running'?[['extend','+ 1 Min.'],['stop','Stoppen']]:[])r.append(button(t,()=>tcmd(a,{shared:true,expected_run_id:v.run_id})));s.append(r)}}if(d.external_timers?.length){let s=section(main,'Restlaufzeiten');for(const v of d.external_timers)msg(s,(v.name||v.entity_id||'')+' · '+(v.remaining!=null?format(v.remaining):'–'))}}}
async function refresh(){if(!connected||busy||polling===generation||document.hidden)return;const g=generation;polling=g;
 try{
  if(++refreshCount%10===0){let s=await api('presto/settings?metadata=1');if(!epoch(g))return;if(s.web_remote!==true)throw new RemoteError('Web-Remote-Profil nicht mehr verfügbar',200);let old=room,oldPage=page,oldScope=cfg.account_scope,oldTarget=cfg.music_target;configure(s);if(room!==old||page!==oldPage||oldScope!==cfg.account_scope||oldTarget!==cfg.music_target){resetMusic();await openAndSample(page,g);return}}
  const tasks=[];
  if(cfg.apps?.[0]&&(room||cfg.music_target))tasks.push(sampleMusic(g));
  if(page!=='Music'&&page&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName)&&!roomTapActive&&!roomAdjustmentActive())tasks.push((async()=>{try{let d=await loadPage();if(epoch(g)){pageError=null;if(!busy&&!roomTapActive&&!roomAdjustmentActive()&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName)&&JSON.stringify(d)!==JSON.stringify(pageData))renderPage(d);musicStatus()}}catch(e){if(epoch(g)){pageError=e;if(!busy&&!roomTapActive&&!roomAdjustmentActive()){const m=$('#main');m.replaceChildren(el('h1',page));msg(m,e.message,true);pageData=null}musicStatus()}}})());
  await Promise.all(tasks);if(epoch(g)){if(page==='Print'&&document.body.classList.contains('console-theme'))for(const v of pageData?.printers||[]){const e=printViews.get(String(v.id||''));if(e?.holder?.isConnected)fetchPrintImage(e)}musicStatus()}
 }catch(e){if(epoch(g)){pageError=e;invalidateMusic(e);musicStatus()}}finally{if(polling===g)polling=false}
}
$('#pair').onsubmit=async e=>{e.preventDefault();const button=$('#pair button');button.disabled=true;$('#pairError').textContent='';try{await request('login',{username:$('#username').value,password:$('#password').value,remember:$('#remember').checked});$('#password').value='';await connect()}catch(e){$('#pairError').textContent=e.message}finally{button.disabled=false}};
$('#disconnect').onclick=async()=>{try{await request('logout',{});resetConnection()}catch(e){toast('Abmelden fehlgeschlagen: '+e.message)}};$('#room').onchange=async()=>{if(busy){$('#room').value=room;return}const old=room,r=$('#room').value,g=++generation;room=r;resetMusic();status('Raumwechsel …','waiting');try{let s=await api('presto/settings?metadata=1',undefined,r);if(!epoch(g))return;if(s.room_id!==r)throw Error('Raum nicht freigegeben');configure(s);await openAndSample(page,g);musicStatus()}catch(e){if(epoch(g)){room=old;$('#room').value=old;toast(e.message);status('Raumwechsel fehlgeschlagen','offline')}}};const baseThemes=['light','dark'];
const rackTheme={"format":1,"id":"rack","label":"RACK","layout":"segmented","palette":{"background":"#C9CDCB","foreground":"#303630","muted":"#505856","panel":"#E3E6E3","track":"#747E7F"},"accents":{"music":"#A8400F","room":"#A8400F","print":"#A8400F","timer":"#A8400F","agenda":"#A8400F","av":"#A8400F"}};
const velvetTheme={format:1,id:'velvet',label:'VELVET',layout:'segmented',palette:{background:'#18191D',foreground:'#E5E7EC',muted:'#A9AEB9',panel:'#1E1F23',track:'#34363B'},accents:Object.fromEntries(['music','room','print','timer','agenda','av'].map(k=>[k,'#E5E7EC']))};
function velvetLed(){const v=cfg.velvet_theme?.led_color;return typeof v==='string'&&/^#[a-fA-F0-9]{6}$/.test(v)?v:'#D3D8FF'}
let remoteTheme='light',desiredTheme='light';
function extensionTheme(){
    const t=cfg.theme_extension;
    if(!t||t.format!==1||!['segmented','console'].includes(t.layout)||typeof t.id!=='string'||[...baseThemes,'standard','lumen','rack','slate','velvet'].includes(t.id)||!t.label)return null;
    const valid=c=>typeof c==='string'&&/^#[a-fA-F0-9]{6}$/.test(c);
    if(!['background','foreground','muted','panel','track'].every(k=>valid(t.palette?.[k]))||!['music','room','print','timer','agenda','av'].every(k=>valid(t.accents?.[k])))return null;
    return t;
}
function applyRemoteTheme(mode,persist=false){
    const legacyMode=mode==='lumen'||mode==='slate';
    if(mode==='lumen')mode='rack';
    if(mode==='slate')mode='velvet';
    if(persist||legacyMode)desiredTheme=mode;
    // Migrate saved preferences even when this is the initial render.
    if(legacyMode)try{localStorage.setItem('curnt.web.theme',mode);localStorage.setItem('curnt.web.dark','1')}catch{};
    const uploaded=extensionTheme();const ext=mode==='rack'?rackTheme:mode==='velvet'?velvetTheme:uploaded, custom=ext&&mode===ext.id;
    remoteTheme=baseThemes.includes(mode)?mode:custom?ext.id:'dark';
    const style=document.body.style;
    if(custom){
        for(const k of ['background','foreground','muted','panel','track'])style.setProperty('--theme-'+k,ext.palette[k]);
        for(const k of ['music','room','print','timer','agenda','av'])style.setProperty('--theme-'+k,ext.accents[k]);
    }
    document.body.classList.toggle('dark',remoteTheme!=='light');
    document.body.classList.toggle('custom-theme',!!custom);
    document.body.classList.toggle('lumen-theme',false);
    document.body.classList.toggle('rack-theme',mode==='rack'||mode==='velvet');
    document.body.classList.toggle('velvet-theme',mode==='velvet');
    style.setProperty('--velvet-led',velvetLed());
    for(const id of ['#rackBrandMark','#rackRoomPin']){$(id).hidden=mode==='rack'||mode==='velvet'}
    document.body.classList.toggle('slate-theme',false);
    document.body.classList.toggle('console-theme',!!custom&&ext.layout==='console');
    if(typeof setOrbitLayout==='function')setOrbitLayout(!!custom&&ext.layout==='console');
    const option=$('#customThemeOption');option.hidden=!uploaded;option.value=uploaded?uploaded.id:'';
    $('#customThemeLabel').textContent=uploaded?uploaded.label:'';
    if(uploaded)option.querySelector('.custom-swatch').style.background='linear-gradient(110deg,'+uploaded.accents.music+' 45%,'+uploaded.accents.room+' 45% 72%,'+uploaded.accents.av+' 72%)';
    const label=custom?ext.label:remoteTheme==='light'?'Hell':'Dunkel';
    const trigger=$('#theme');trigger.innerHTML=icon(remoteTheme==='light'?'moon':'sun');
    trigger.title='Design: '+label;trigger.setAttribute('aria-label','Design wählen: '+label);
    document.querySelectorAll('#themePicker .theme-option').forEach(b=>b.setAttribute('aria-pressed',String(b.value===remoteTheme)));
    if(persist&&typeof page!=='undefined'&&page)renderNav();if(persist&&typeof page!=='undefined'&&['Print','Room','Timer','AV'].includes(page)&&pageData)renderPage(pageData);if(persist&&typeof page!=='undefined'&&page==='Music'){renderPlayer();if(!currentView)renderMusicHome();}if(persist)try{localStorage.setItem('curnt.web.theme',desiredTheme);localStorage.setItem('curnt.web.dark',remoteTheme==='light'?'0':'1')}catch{}
}
function themeChoices(){const ext=extensionTheme();return ext?[...baseThemes,'rack','velvet',ext.id]:[...baseThemes,'rack','velvet']}
$('#theme').onclick=()=>{const dlg=$('#themePicker');if(typeof dlg.showModal==='function'){dlg.returnValue='';dlg.showModal()}else{const choices=themeChoices();applyRemoteTheme(choices[(choices.indexOf(remoteTheme)+1)%choices.length],true)}};
$('#themePicker').addEventListener('close',()=>{const choice=$('#themePicker').returnValue;if(themeChoices().includes(choice))applyRemoteTheme(choice,true)});
$('#sleepExtend').onclick=()=>musicCommand('sleep_extend',music.sleep_timer?.id,{},()=>toast('Sleep-Timer angepasst'));$('#sleepToggle').onclick=()=>{sleepOpen=!sleepOpen;renderSleep()};$('#sleepCancel').onclick=()=>musicCommand('sleep_cancel',music.sleep_timer?.id,{},()=>toast('Sleep-Timer beendet'));$('#sleepForm').onsubmit=e=>{e.preventDefault();const mode=$('#sleepMode').value;musicCommand('sleep_start',mode==='end'?'end':Number(mode),{fade:$('#sleepFade').checked,save:$('#sleepSave').checked,expected_track:music.track_id},()=>{sleepOpen=false;toast('Sleep-Timer eingestellt')})};$('#bookmarkSave').onclick=()=>musicCommand('bookmark_save',music.track_id);$('#bookmarkAuto').onclick=()=>musicCommand('bookmark_auto',music.track_id);$('#radioHeart').onclick=()=>openRadioDiscovery('search');$('#radioSearch').onclick=()=>openRadioDiscovery('search');$('#radioPlaylist').onclick=()=>openRadioDiscovery('playlist');$('#radioFavorite').onclick=()=>openRadioDiscovery('favorite');$('#play').onclick=()=>musicCommand(music.playing?'pause':'play');$('#prev').onclick=()=>musicCommand('previous');$('#next').onclick=()=>musicCommand('next');$('#shuffle').onclick=()=>musicCommand('shuffle',!music.shuffle);$('#repeat').onclick=()=>musicCommand('repeat',music.repeat==='off'||!music.repeat?'context':'off');$('#volume').onpointerdown=()=>{volumeHeld=true;clearTimeout(volumeTimer)};
$('#speakersToggle').onclick=()=>{speakerPanelOpen=!speakerPanelOpen;cancelGroupAdjustments();renderSpeakers(true)};
$('#volume').onpointerup=()=>{volumeHeld=false;scheduleVolume()};
$('#volume').onlostpointercapture=()=>{if(volumeHeld){volumeHeld=false;scheduleVolume()}};
$('#volume').onpointercancel=()=>{cancelVolumeDraft();renderPlayer()};
$('#volume').oninput=()=>stageVolume(Number($('#volume').value));
$('#volume').onchange=()=>{stageVolume(Number($('#volume').value));volumeHeld=false;scheduleVolume()};
hydrate();try{desiredTheme=localStorage.getItem('curnt.web.theme')||(localStorage.getItem('curnt.web.dark')==='1'?'dark':'light');applyRemoteTheme(desiredTheme);sessionStorage.removeItem('curnt.web.token')}catch{applyRemoteTheme('light')};$('#transportWarning').hidden=location.protocol==='https:';request('session').then(connect).catch(()=>{});setInterval(tick,1000);setInterval(refresh,5000);document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelRoomAdjustments();cancelVolumeDraft()}else refresh()});

// Capture before existing click/change/submit handlers dispatch their request.
document.addEventListener('click',e=>rememberInteraction(e.target.closest?.('button')),true);
document.addEventListener('submit',e=>rememberInteraction(e.submitter||e.target.querySelector('button[type="submit"]')||e.target.querySelector('button')),true);
document.addEventListener('change',e=>rememberInteraction(e.target.matches?.('input,select')?e.target:null),true);
