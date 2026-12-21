"""Authenticated CURNT.AV configuration inside the existing master workspace."""
from html import escape
import json
from urllib.parse import urlencode
from curnt.services import av, av_ir, av_ir_learning, badgeware

CSS = """
.av-setup{max-width:100%;margin:auto}.av-setup h1{font-size:1.55rem;margin:0 0 8px}.av-setup h2{font-size:1.12rem;margin:0 0 12px}.av-setup p{margin:8px 0 16px}
.av-setup .av-block{border:1px solid var(--line);border-radius:8px;padding:16px;margin:12px 0;background:var(--paper)}
.av-setup .av-block>summary{cursor:pointer;font-weight:650;padding:4px 0}
.av-setup .av-block[open]>summary{margin-bottom:18px}
.av-setup .av-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 16px}
.av-setup label{display:flex;flex-direction:column;gap:6px;min-width:0;margin:0}
.av-setup input,.av-setup select{width:100%;min-width:0;margin:0}
.av-setup .av-roomnav{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 24px}
.av-setup .av-roomnav a{padding:8px 13px;border:1px solid var(--line);border-radius:6px;text-decoration:none}
.av-setup .av-roomnav a.active{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.av-setup .av-sequence{margin:20px 0 0;padding-top:16px;border-top:1px solid var(--line)}
.av-setup .av-sequence-title{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px}.av-setup .av-sequence-title h3{margin:0}
.av-setup .av-step{display:grid;grid-template-columns:minmax(0,2fr) minmax(100px,1fr) minmax(92px,.55fr) auto;align-items:end;gap:8px;padding:10px 0;border-bottom:1px solid var(--line)}
.av-setup .av-step .av-source-field{grid-column:1/4}.av-setup .av-step-buttons{display:flex;gap:4px;align-items:center}.av-setup .av-step-buttons button{padding:6px;min-width:32px}
.av-setup .av-actions{display:flex;justify-content:flex-end;align-items:center;flex-wrap:wrap;gap:8px;margin-top:18px}
.av-setup .av-delete{background:transparent;color:#934343;border:0}
.av-setup .av-check{flex-direction:row;align-items:center;justify-content:space-between;border-top:1px solid var(--line);padding:10px 0}
.av-setup .av-check input{width:auto;margin:0;accent-color:var(--ink)}
.av-setup .av-ir-row{border-top:1px solid var(--line);padding:10px 0}.av-setup .av-ir-row summary{cursor:pointer;display:list-item}.av-setup .av-ir-row .av-fields{margin-top:12px}.av-setup .av-ir-filter{margin:12px 0}.av-setup .av-learn{margin:18px 0;padding:16px;border:1px solid var(--line);border-radius:8px}.av-setup .av-learn h3{margin:0 0 12px}.av-setup .av-learn-status{font-size:.92rem;min-height:1.5em;margin:12px 0}.av-setup .av-learn-status[data-state=captured]{color:#168b45;font-weight:650}.av-setup .av-learn-status[data-state=failed],.av-setup .av-learn-status[data-state=timeout]{color:#934343}.av-setup .av-learn-result textarea{width:100%;font-family:monospace;font-size:.8rem}.av-setup .av-learn .av-actions{justify-content:flex-start}.av-setup [hidden]{display:none!important}
.av-setup .av-notice{padding:10px 12px;border:1px solid var(--line);border-radius:6px}.av-setup .av-error{color:#934343}
@media(max-width:680px){.av-setup .av-fields{grid-template-columns:1fr}.av-setup .av-step{grid-template-columns:1fr 1fr}.av-setup .av-step>label:first-child,.av-setup .av-step .av-source-field{grid-column:1/-1}.av-setup .av-step-buttons{grid-column:1/-1;justify-content:flex-end}}
"""
SCRIPT = """<script>(()=>{const root=document.querySelector('.av-setup');if(!root)return;
const inputSources=JSON.parse(root.dataset.inputs||'{}');let inputSequence=0;
function sync(row){const ent=row.querySelector('[data-av-entity]'),action=row.querySelector('[data-av-action]'),field=row.querySelector('.av-source-field'),domain=ent.value.split('.')[0];
for(const o of action.options)o.disabled=o.value==='off'?!['switch','media_player'].includes(domain):o.value==='source'?domain!=='media_player':false;
if(action.selectedOptions[0]?.disabled)action.value='on';field.hidden=action.value!=='source';const input=field.querySelector('input');input.required=!field.hidden;
let list=field.querySelector('datalist');if(!list){list=document.createElement('datalist');list.id='av-inputs-'+(++inputSequence);field.append(list);input.setAttribute('list',list.id);}
list.replaceChildren(...(inputSources[ent.value]||[]).map(v=>{const el=document.createElement('option');el.value=v;return el;}));}
function update(section){const rows=section.querySelectorAll('.av-step');rows.forEach((row,i)=>{sync(row);row.querySelector('[data-av-up]').disabled=i===0;row.querySelector('[data-av-down]').disabled=i===rows.length-1;});section.querySelector('[data-av-add]').disabled=rows.length>=16;}
root.querySelectorAll('.av-sequence').forEach(update);
root.addEventListener('change',e=>{if(e.target.matches('[data-av-entity],[data-av-action]')){const row=e.target.closest('.av-step');if(e.target.matches('[data-av-entity]'))row.querySelector('.av-source-field input').value='';sync(row);}});
root.addEventListener('click',e=>{const b=e.target.closest('button[data-av-add],button[data-av-up],button[data-av-down],button[data-av-remove]');if(!b)return;
const section=b.closest('.av-sequence'),list=section.querySelector('.av-steps'),row=b.closest('.av-step');
if(b.hasAttribute('data-av-add')){if(list.children.length<16){const next=section.querySelector('template').content.cloneNode(true);list.append(next);list.lastElementChild.querySelector('select').focus();}}
else if(b.hasAttribute('data-av-up')&&row.previousElementSibling)list.insertBefore(row,row.previousElementSibling);
else if(b.hasAttribute('data-av-down')&&row.nextElementSibling)list.insertBefore(row.nextElementSibling,row);
else if(b.hasAttribute('data-av-remove'))row.remove();update(section);});
// Learning uses the existing authenticated form endpoint. No new public API.
const filter=root.querySelector('[data-ir-filter]');
if(filter)filter.addEventListener('input',()=>{const q=filter.value.trim().toLocaleLowerCase();root.querySelectorAll('[data-ir-row]').forEach(row=>row.hidden=!row.dataset.irRow.toLocaleLowerCase().includes(q));});
const learner=root.querySelector('[data-ir-learner]');
if(learner){
 const bridge=learner.elements.bridge,frequency=learner.elements.frequency,device=learner.elements.device,name=learner.elements.name,replace=learner.elements.replace_id;
 const status=learner.querySelector('[data-ir-status]'),result=learner.querySelector('[data-ir-result]'),code=learner.querySelector('[data-ir-code]');
 const start=learner.querySelector('[data-ir-start]'),cancel=learner.querySelector('[data-ir-cancel]'),test=learner.querySelector('[data-ir-test]'),save=learner.querySelector('[data-ir-save]');
 let token='',generation=0,timer=null,pending=false,state='idle';
 const stopTimer=()=>{if(timer!==null){clearTimeout(timer);timer=null;}};
 function show(next,message){state=next;status.dataset.state=next;status.textContent=message;
  const running=next==='arming'||next==='waiting',captured=next==='captured';
  start.disabled=running||pending||!bridge.value;cancel.hidden=!token;cancel.disabled=pending;
  bridge.disabled=running||captured||pending;frequency.disabled=running||captured||pending;replace.disabled=running||captured||pending;
  result.hidden=!captured;test.disabled=!captured||pending;save.disabled=!captured||pending;
  start.textContent=captured?'Erneut anlernen':'Anlernen starten';
 }
 async function request(op,extra={}){const data=new URLSearchParams({csrf_token:learner.elements.csrf_token.value,room:learner.elements.room.value,op,token,...extra});
  const response=await fetch('/av/setup',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:data});
  if(!(response.headers.get('content-type')||'').includes('application/json'))throw Error('Sitzung abgelaufen. Bitte Seite neu laden.');
  const payload=await response.json();if(!response.ok)throw Error(payload.error||'Aktion fehlgeschlagen.');return payload;
 }
 function display(data,g){if(g!==generation)return;
  if(data.state==='arming'){show('arming','IR-Bridge wird vorbereitet …');}
  else if(data.state==='waiting'){show('waiting','Jetzt die Taste der Originalfernbedienung kurz drücken · '+data.remaining+' s');}
  else if(data.state==='captured'){code.value=data.code;show('captured','IR-Signal erkannt. Jetzt testen oder speichern.');return;}
  else{token='';show(data.state,data.message||'Lernvorgang beendet.');return;}
  timer=setTimeout(()=>poll(g),700);
 }
 async function poll(g){try{const data=await request('ir_learn_status');display(data,g);}catch(e){if(g===generation){show('failed',e.message+' · Die Bridge beendet den Lernmodus automatisch.');}}}
 start.addEventListener('click',async()=>{if(pending||!bridge.value)return;
  stopTimer();const g=++generation;pending=true;show('arming','IR-Bridge wird vorbereitet …');
  try{if(token)await request('ir_learn_cancel');token='';const data=await request('ir_learn_start',{bridge:bridge.value,frequency:frequency.value});if(g!==generation)return;token=data.token;pending=false;display(data,g);}
  catch(e){pending=false;if(g===generation)show('failed',e.message);}
 });
 cancel.addEventListener('click',async()=>{stopTimer();const g=++generation;pending=true;show(state,'Lernvorgang wird beendet …');
  try{if(token)await request('ir_learn_cancel');token='';}catch(e){pending=false;if(g===generation)show('failed',e.message);return;}
  pending=false;if(g===generation)show('idle','Lernvorgang beendet.');
 });
 test.addEventListener('click',async()=>{pending=true;show('captured','Testbefehl wird gesendet …');try{await request('ir_learn_test');show('captured','IR-Befehl gesendet. Reaktion am Gerät prüfen.');}catch(e){show('captured',e.message);}finally{pending=false;show('captured',status.textContent);}});
 save.addEventListener('click',async()=>{if(!device.reportValidity()||!name.reportValidity())return;pending=true;show('captured','Befehl wird gespeichert …');
  try{const data=await request('ir_learn_save',{device:device.value,name:name.value,replace_id:replace.value});token='';location.assign(data.redirect);}
  catch(e){pending=false;show('captured',e.message);}
 });
 replace.addEventListener('change',()=>{const option=replace.selectedOptions[0];if(option?.value){device.value=option.dataset.device||'';name.value=option.dataset.name||'';if(Array.from(bridge.options).some(o=>o.value===option.dataset.bridge))bridge.value=option.dataset.bridge;}show('idle','');});
 bridge.addEventListener('change',()=>show('idle',''));
 learner.addEventListener('submit',e=>e.preventDefault());
 window.addEventListener('pagehide',()=>{stopTimer();if(token){const data=new URLSearchParams({csrf_token:learner.elements.csrf_token.value,room:learner.elements.room.value,op:'ir_learn_cancel',token});fetch('/av/setup',{method:'POST',credentials:'same-origin',body:data,keepalive:true}).catch(()=>{});}});
 show('idle','');
}
})();</script>"""
ICON_NAMES={'tv':'Fernsehen','game':'Gaming','cinema':'Kino','music':'Musik','other':'Sonstiges'}

def e(value):return escape(str(value),quote=True)
def hidden(name,value):return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'
def select(name,label,options,selected='',empty=True,attrs=''):
    opts=('<option value="">Bitte auswählen</option>' if empty else '')
    if selected and selected not in options:
        opts+=f'<option value="{e(selected)}" selected>{e(selected)} (nicht verfügbar)</option>'
    opts+=''.join(f'<option value="{e(k)}"'+(' selected' if k==selected else '')+f'>{e(v)}</option>' for k,v in options.items())
    return f'<label>{e(label)}<select name="{e(name)}" {attrs}>{opts}</select></label>'

def render_content(path,private,csrf,query,message='',error=False):
    doc=badgeware.load(path);rooms=doc.get('room_control_rooms',{})
    rid=(query.get('room') or [''])[0]
    if rid not in rooms:rid=next(iter(rooms),'')
    try:
        ha=av.HA(private); states=ha.states();known=av.catalog(ha,doc,rid,states=states);online=True
    except Exception:known={};states={};online=False
    sources={}
    for eid,row in states.items():
        attrs=row.get('attributes') or {};raw=attrs.get('source_list')
        if eid.startswith('media_player.') and isinstance(raw,list):
            sources[eid]=list(dict.fromkeys(v for v in raw if isinstance(v,str) and 0<len(v)<=160))[:60]
    def ir_section():
        return render_ir(path,private,csrf,doc,rid,query,online)
    def domain_options(domains):return {k:f'{v} · {k}' for k,v in known.items() if k.split('.')[0] in domains}
    def step_row(phase,step):
        return ('<div class="av-step">'
            +select(phase+'_entity','Gerät / Skript / IR-Befehl',domain_options(av.START_DOMAINS),step.get('entity',''),True,'data-av-entity required')
            +select(phase+'_action','Aktion',{'on':'Einschalten / ausführen','off':'Ausschalten','source':'Eingang wählen'},step.get('action','on'),False,'data-av-action')
            +f'<label>Warten vor Aktion (s)<input type="number" name="{phase}_delay" value="{e(step.get("delay",0))}" min="0" max="300" step="1" required></label>'
            +'<div class="av-step-buttons"><button type="button" class="secondary" data-av-up title="Nach oben" aria-label="Nach oben">↑</button><button type="button" class="secondary" data-av-down title="Nach unten" aria-label="Nach unten">↓</button><button type="button" class="av-delete" data-av-remove title="Schritt entfernen" aria-label="Schritt entfernen">×</button></div>'
            +f'<label class="av-source-field"{" hidden" if step.get("action")!="source" else ""}>Eingangsname (wie am Gerät)<input name="{phase}_value" maxlength="160" value="{e(step.get("value",""))}"></label></div>')
    def sequence_fields(phase,row):
        steps=av.sequence(row,phase)
        if not steps and phase=='start':steps=[{}]
        title='Startsequenz' if phase=='start' else 'Endsequenz (optional)'
        return ('<section class="av-sequence"><div class="av-sequence-title"><h3>'+title+'</h3><button type="button" class="secondary" data-av-add>+ Schritt</button></div>'
            +'<div class="av-steps">'+''.join(step_row(phase,v) for v in steps)+'</div><template>'+step_row(phase,{})+'</template></section>')
    def fields(aid,row):
        common=hidden('csrf_token',csrf)+hidden('room',rid)+hidden('id',aid)+hidden('return_page','av')
        return ('<form action="/av/setup" method="post">'+common+'<div class="av-fields">'
                +f'<label>Name<input name="name" maxlength="64" required value="{e(row.get("name",""))}" placeholder="z. B. Xbox spielen"></label>'
                +select('icon','Symbol',ICON_NAMES,row.get('icon','other'),False)
                +select('player','AV-Receiver / Mediaplayer (optional)',domain_options({'media_player'}),row.get('player',''))
                +'</div>'+sequence_fields('start',row)+sequence_fields('stop',row)
                +'<div class="av-actions">'+('<a class="silk-link-button" href="/?'+e(urlencode({'page':'av','room':rid,'copy':aid}))+'">Duplizieren</a>' if aid else '')+('<button class="av-delete" name="op" value="delete" formnovalidate>Entfernen</button>' if aid else '')
                +'<button name="op" value="save"'+('' if online else ' disabled')+'>Speichern</button></div></form>')
    nav=''.join(f'<a href="/?{e(urlencode({"page":"av","room":k}))}" class="{"active" if k==rid else ""}"'+(' aria-current="page"' if k==rid else '')+f'>{e(v.get("name",k))}</a>' for k,v in rooms.items())
    body='<section class="av-setup" data-inputs="'+e(json.dumps(sources))+'"><h1>CURNT.AV</h1>'
    if not message and query.get('ir_saved')==['1']:body+='<p class="av-notice">Angelernten IR-Befehl gespeichert.</p>'
    if not message and query.get('ir_sent')==['1']:body+='<p class="av-notice">IR-Befehl an Home Assistant gesendet. Reaktion am Gerät prüfen.</p>'
    if message:body+=f'<p class="av-notice {"av-error" if error else ""}">{e(message)}</p>'
    if not online:body+='<p class="av-notice av-error">Home Assistant nicht erreichbar. Vorhandene Aktivitäten bleiben erhalten.</p>'
    if not rid:body+='<p>Lege zunächst einen Raum in „Mein Zuhause“ an.</p>'
    else:
        body+='<nav class="av-roomnav" aria-label="Raum">'+nav+'</nav><h2>Aktivitäten</h2>'
        for aid,row in av.activities(doc,rid).items():
            body+=f'<details class="av-block"><summary>{e(row["name"])}</summary>{fields(aid,row)}</details>'
        copy_id=(query.get('copy') or [''])[0]
        original=av.activities(doc,rid).get(copy_id)
        copied={**original,'name':original['name'][:55]+' (Kopie)'} if original else {}
        body+='<details class="av-block"'+(' open' if copied or not av.activities(doc,rid) else '')+'><summary>'+('Aktivität duplizieren' if copied else '+ Aktivität hinzufügen')+'</summary>'+fields('',copied)+'</details>'
        body+='<p class="hint">Die Wartezeit gilt vor dem jeweiligen Schritt. Maximal 16 Schritte pro Ablauf. Steckdosen werden nur bei einer ausdrücklich eingerichteten Ausschaltaktion ausgeschaltet. Abkühlzeiten z. B. für Projektoren berücksichtigen.</p>'
        body+=ir_section()
    body+='<section class="av-block"><h2>Gerätefreigaben</h2><a href="/?page=multi#app-matrix">Anwendungen für alle Geräte verwalten</a></section></section>'
    return body

def render_ir(path,private,csrf,doc,rid,query,online):
    db=av_ir.read_db(path);models=db.get('models',{})
    model=(query.get('ir_model') or [''])[0]
    if model not in models:model=''
    try:bridges,learners=av_ir.bridge_capabilities(av.HA(private)) if online else ({},{})
    except Exception:bridges,learners={},{}
    common=hidden('csrf_token',csrf)+hidden('room',rid)+hidden('return_page','av')
    body='<details class="av-block"'+(' open' if model or query.get('ir_model') is not None else '')+'><summary>Infrarot · Geräte und Befehle</summary>'
    body+='<p class="hint">ESPHome-IR-Bridges über Home Assistant verwenden. Gespeicherte Befehle stehen in Start- und Endsequenzen als eigene Geräteaktionen bereit.</p>'
    body+='<form method="post" action="/av/setup">'+common+'<p>OpenInfrared (GPL-2.0) · '+str(len(models))+' Geräteprofile'+(' · '+str(db.get('skipped',0))+' übersprungen' if db.get('skipped') else '')+'</p><button name="op" value="ir_import">'+('Datenbank aktualisieren' if models else 'Datenbank laden')+'</button> <a href="https://github.com/openinfrared/database" target="_blank" rel="noopener noreferrer">Quelle und Lizenz</a></form>'
    if not bridges:body+='<p class="av-notice">Keine ESPHome-IR-Bridge gefunden. ESPHome mit der CURNT-Bridge-Konfiguration einrichten und in Home Assistant hinzufügen.</p>'
    configured=av_ir.commands(doc,rid)
    if configured:
        body+='<h3>Gespeicherte IR-Befehle</h3><label class="av-ir-filter">Befehle filtern<input type="search" data-ir-filter placeholder="Gerät oder Befehl"></label>'
    for eid,row in sorted(configured.items(),key=lambda item:av_ir.caption(item[1]).casefold()):
        origin=row.get('model') or ('Angelernt' if row.get('origin')=='learned' else 'Manueller Pronto-Code')
        body+='<details class="av-ir-row" data-ir-row="'+e(av_ir.caption(row))+'"><summary><strong>'+e(av_ir.caption(row))+'</strong> <span class="hint">· '+e(origin)+'</span></summary><form method="post" action="/av/setup">'+common+hidden('id',eid)+'<div class="av-fields"><label>Gerät<input name="device" maxlength="80" required value="'+e(row['device'])+'"></label><label>Befehl<input name="name" maxlength="80" required value="'+e(row['name'])+'"></label>'+select('bridge','IR-Bridge',bridges,row.get('bridge',''),False,'required')+'</div><div class="av-actions"><button class="secondary" name="op" value="ir_test" formnovalidate'+('' if row.get('bridge') in bridges else ' disabled')+'>Gespeicherten Befehl testen</button><button name="op" class="av-delete" value="ir_delete" formnovalidate>Entfernen</button><button name="op" value="ir_edit"'+('' if bridges else ' disabled')+'>Änderungen speichern</button></div></form></details>'
    if learners:body+=render_learner(common,learners,av_ir.commands(doc,rid))
    elif bridges:body+='<p class="hint">Anlernen noch nicht verfügbar. IR-Bridge mit aktueller Firmware ausstatten und Empfänger anschließen.</p>'
    if models:
        body+='<form method="get" action="/">'+hidden('page','av')+hidden('room',rid)+select('ir_model','Geräteprofil in der Datenbank',{k:k.replace('/',' · ') for k in sorted(models,key=str.casefold)},model)+'<div class="av-actions"><button>Profil auswählen</button></div></form>'
    body+='<form method="post" action="/av/setup">'+common+hidden('model',model)+'<h3>'+('Befehl aus '+e(model.replace('/',' · ')) if model else 'Manuellen IR-Befehl anlegen')+'</h3><div class="av-fields">'+select('bridge','IR-Bridge',bridges,'',True,'required')+'<label>Gerätename<input name="device" maxlength="80" placeholder="z. B. AV-Receiver" required value="'+e(model.rsplit('/',1)[-1] if model else '')+'"></label>'
    if model:
        body+=select('command','Befehl',{k:k for k in models[model]},'',True,'required')+'<label>Eigene Bezeichnung (optional)<input name="name" maxlength="80" placeholder="z. B. HDMI 1"></label>'
    else:body+='<label>Befehlsname<input name="name" maxlength="80" required placeholder="z. B. Power On"></label><label>Pronto-Hex-Code<textarea name="code" rows="3" maxlength="10240" required placeholder="0000 …"></textarea></label>'
    body+='</div><div class="av-actions"><button name="op" value="ir_save"'+('' if bridges else ' disabled')+'>IR-Befehl speichern</button></div></form></details>'
    return body

def render_learner(common,learners,rows):
    options='<option value="">Neuen Befehl anlegen</option>'
    for eid,row in rows.items():
        options+=f'<option value="{e(eid)}" data-device="{e(row["device"])}" data-name="{e(row["name"])}" data-bridge="{e(row["bridge"])}">{e(av_ir.caption(row))}</option>'
    return ('<form class="av-learn" data-ir-learner><h3>IR-Befehl anlernen</h3>'+common+
            '<div class="av-fields"><label>Befehl anlegen / ersetzen<select name="replace_id">'+options+'</select></label>'+
            select('bridge','IR-Bridge',learners,next(iter(learners)) if len(learners)==1 else '',True,'required')+
            select('frequency','Trägerfrequenz (geschätzt)',{'38000':'38 kHz · Standard','36000':'36 kHz','40000':'40 kHz'},'38000',False)+
            '<label>Gerät<input name="device" maxlength="80" required placeholder="z. B. Fernseher"></label><label>Befehlsname<input name="name" maxlength="80" required placeholder="z. B. HDMI 1"></label></div>'+
            '<p class="hint">Fernbedienung auf den Empfänger richten. Zum Anlernen eine einzelne Taste kurz drücken. Die Trägerfrequenz kann ein demodulierter Empfänger nicht messen.</p>'+
            '<div class="av-actions"><button type="button" data-ir-start>Anlernen starten</button><button type="button" class="secondary" data-ir-cancel hidden>Abbrechen</button></div>'+
            '<p class="av-learn-status" data-ir-status role="status" aria-live="polite"></p>'+
            '<div data-ir-result class="av-learn-result" hidden><details><summary>Erkannter Pronto-Hex-Code</summary><textarea rows="3" data-ir-code readonly></textarea></details>'+
            '<div class="av-actions"><button type="button" class="secondary" data-ir-test>Testen</button><button type="button" data-ir-save>IR-Befehl speichern</button></div></div></form>')

def post_learning(h,path,private,csrf,form):
    def val(k):return (form.get(k) or [''])[0]
    rid=val('room');op=val('op');token=val('token')
    try:
        if op=='ir_learn_start':
            with av._LOCK:
                if any(key[0]==str(path) for key in av._BUSY):raise ValueError('Eine AV-Sequenz läuft. Bitte zuerst abwarten.')
                result=av_ir_learning.start(path,rid,csrf,val('bridge'),int(val('frequency')),av.HA(private))
        elif op=='ir_learn_status':result=av_ir_learning.status(path,rid,csrf,token)
        elif op=='ir_learn_cancel':result=av_ir_learning.cancel(path,rid,csrf,token)
        elif op in ('ir_learn_test','ir_learn_save'):
            with av._LOCK:
                if any(key[0]==str(path) for key in av._BUSY):raise ValueError('Eine AV-Sequenz läuft. Bitte zuerst abwarten.')
                learned=av_ir_learning.draft(path,rid,csrf,token)
                if op=='ir_learn_test':
                    av_ir.send(av.HA(private),learned)
                    result={'sent':True}
                else:
                    values={**learned,'device':val('device'),'name':val('name')}
                    eid=av_ir.save(path,rid,values,av.HA(private),learned=True,replace_id=val('replace_id'))
                    av_ir_learning.consumed(path,rid,csrf,token)
                    result={'saved':True,'id':eid,'redirect':'/?'+urlencode({'page':'av','room':rid,'ir_model':'','ir_saved':'1'})}
        else:raise ValueError('Unbekannte Aktion.')
        h.send_json(result)
    except ValueError as exc:h.send_json({'error':str(exc)},400)
    except Exception:h.send_json({'error':'IR-Aktion fehlgeschlagen. Verbindung zu Home Assistant prüfen.'},503)

def render(path,private,csrf,query,message='',error=False):
    return '<!doctype html><html lang="de"><head><meta charset="utf-8"><title>CURNT.AV</title><style>:root{--line:#ccc;--paper:#fff;--ink:#111}body{font-family:system-ui;max-width:940px;margin:24px auto}'+CSS+'</style></head><body>'+render_content(path,private,csrf,query,message,error)+SCRIPT+'</body></html>'

def parse_steps(form,phase):
    items=[form.get(phase+'_'+k,[]) for k in ('entity','action','delay','value')]
    if len(set(map(len,items)))!=1:raise ValueError('Ungültige Schrittfolge.')
    return [{'entity':eid,'action':action,'delay':int(delay),'value':value} for eid,action,delay,value in zip(*items)]

def post(h,path,private,csrf,form):
    def val(k):return (form.get(k) or [''])[0]
    rid=val('room');op=val('op')
    if op.startswith('ir_learn_'):return post_learning(h,path,private,csrf,form)
    try:
        if op=='ir_import':av_ir.import_db(path)
        elif op in ('ir_save','ir_edit','ir_delete','ir_test'):
            with av._LOCK:
                if any(key[0]==str(path) for key in av._BUSY):raise ValueError('Ablauf läuft noch. Bitte zuerst abwarten.')
                if op=='ir_save':av_ir.save(path,rid,{k:val(k) for k in ('bridge','device','name','model','command','code')},av.HA(private))
                elif op=='ir_edit':av_ir.edit(path,rid,val('id'),{k:val(k) for k in ('bridge','device','name')},av.HA(private))
                elif op=='ir_delete':av_ir.delete(path,rid,val('id'))
                else:
                    row=av_ir.commands(badgeware.load(path),rid).get(val('id'))
                    if not row:raise ValueError('IR-Befehl nicht vorhanden.')
                    av_ir.send(av.HA(private),row)
        elif op=='permissions': av.permissions(path,form.get('device',[]))
        elif op=='delete':av.delete(path,rid,val('id'))
        elif op=='save':
            values={k:val(k) for k in ('name','icon','player')}
            for phase in ('start','stop'):values[phase+'_steps']=parse_steps(form,phase)
            av.save(path,rid,val('id'),values,av.catalog(av.HA(private),badgeware.load(path),rid))
        else:raise ValueError('Unbekannte Aktion.')
        h.redirect('/?'+urlencode({'page':'av','room':rid,**({'ir_model':val('model')} if op.startswith('ir_') else {}),**({'ir_sent':'1'} if op=='ir_test' else {})}))
    except Exception as exc:
        h._curnt_av_room=rid
        msg=str(exc) if isinstance(exc,ValueError) else 'Aktion fehlgeschlagen. Home Assistant und gespeicherte Einstellungen prüfen.'
        h.send_html(h.current_page(msg,active_page='av',current_device_id=''),400 if isinstance(exc,ValueError) else 503)
