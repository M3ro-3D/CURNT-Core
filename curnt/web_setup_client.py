from __future__ import annotations

import json
from curnt.web_help import HELP_FUNCTIONS


def render_client_script(language: str = "de") -> str:
    """Return browser-only behaviour for the main CURNT configuration page.

    Server-side HTML composition and browser interaction deliberately live in
    different modules so changes to client behaviour cannot silently acquire
    configuration ownership.
    """
    phrases = [
        "ON", "OFF", "Display preview", "No preview available — reload Home Assistant data.",
        "modules are enabled for this view. Overview Mode may not show all of them at once.",
        "module is enabled for this view.", "modules are enabled for this view.",
        "Invalid server response", "Current display preview", "Preview unavailable",
        "Preview could not be rendered", "Morning report", "Day view", "Evening report",
        "Show in", "Applies to Morning report, Day view and Evening report. CURNT Mode is independent of these views.",
        "All rooms", "No new CURNT display nodes found.",
        "This satellite belongs to this CURNT cluster, but its master connection is incomplete. Generate a repair code on the satellite under System → CURNT cluster and enter it here.",
        "New CURNT display node", "Repair code", "Pairing code", "Repair code from satellite",
        "Code from display node", "Copy configuration", "Repair connection", "Connect as CURNT display",
        "Repair failed: ", "Pairing failed: ", "Up to date", "Manual bootstrap update required",
        "Update in progress", "Update pending", "display", "displays", "connection issue", "connection issues",
        "all online", "Checking …", "Check again", "Found displays", "New standard configuration",
        "Node search failed.", "No destinations assigned yet.", "Direction",
    ]
    if str(language).lower() == "en":
        ui = {item: item for item in phrases}
    else:
        ui = {
            "ON":"AN", "OFF":"AUS", "Display preview":"Display-Vorschau",
            "No preview available — reload Home Assistant data.":"Keine Vorschau verfügbar – Home-Assistant-Daten neu einlesen.",
            "modules are enabled for this view. Overview Mode may not show all of them at once.":"Module sind für diese Ansicht aktiviert. Im Übersichtsmodus werden nicht alle gleichzeitig sichtbar sein.",
            "module is enabled for this view.":"Modul für diese Ansicht aktiviert.",
            "modules are enabled for this view.":"Module für diese Ansicht aktiviert.",
            "Invalid server response":"Ungültige Serverantwort", "Current display preview":"Aktuelle Display-Vorschau",
            "Preview unavailable":"Vorschau nicht verfügbar", "Preview could not be rendered":"Vorschau konnte nicht gerendert werden",
            "Morning report":"Morgenreport", "Day view":"Tagesansicht", "Evening report":"Abendreport",
            "Show in":"Anzeigen in", "Applies to Morning report, Day view and Evening report. CURNT Mode is independent of these views.":"Gilt für Morgenreport, Tagesansicht und Abendreport. CURNT Mode ist davon unabhängig.",
            "All rooms":"Alle Räume", "No new CURNT display nodes found.":"Keine neuen CURNT-Display-Nodes gefunden.",
            "This satellite belongs to this CURNT cluster, but its master connection is incomplete. Generate a repair code on the satellite under System → CURNT cluster and enter it here.":"Dieser Satellite gehört zu diesem CURNT-Verbund, aber die Master-Verbindung ist unvollständig. Reparatur-Code auf dem Satellite unter System → CURNT-Verbund erzeugen und hier eingeben.",
            "New CURNT display node":"Neuer CURNT-Display-Node", "Repair code":"Reparatur-Code", "Pairing code":"Pairing-Code",
            "Repair code from satellite":"Reparatur-Code vom Satellite", "Code from display node":"Code vom Display-Node",
            "Copy configuration":"Konfiguration übernehmen", "Repair connection":"Verbindung reparieren", "Connect as CURNT display":"Als CURNT-Display verbinden",
            "Repair failed: ":"Reparatur fehlgeschlagen: ", "Pairing failed: ":"Pairing fehlgeschlagen: ",
            "Up to date":"Aktuell", "Update in progress":"Update läuft", "Update pending":"Update ausstehend",
            "display":"Anzeige", "displays":"Anzeigen", "connection issue":"Verbindung gestört", "connection issues":"Verbindungen gestört",
            "all online":"alle online", "Checking …":"Prüfe …", "Check again":"Erneut prüfen",
            "Found displays":"Gefundene Displays", "New standard configuration":"Neue Standardkonfiguration",
            "Node search failed.":"Node-Suche fehlgeschlagen.", "No destinations assigned yet.":"Noch keine Ziele zugeordnet.", "Direction":"Fahrtrichtung",
        }
    ui_json = json.dumps(ui, ensure_ascii=False).replace("</", "<\\/")
    return f'''
const I18N={ui_json};
const tx=(key)=>I18N[key]||key;
const uiText=(de,en)=>document.documentElement.lang==='en'?en:de;
let selectedModule=document.querySelector('[name=editing_module_id]')?.value||'';
function updateModules(){{
 document.querySelectorAll('#module-inline-slot .module-config[data-module]').forEach(el=>{{
  const visible=selectedModule===el.dataset.module;
  el.hidden=!visible;
  el.classList.toggle('page-active',visible);
 }});
 document.querySelectorAll('[data-module-row]').forEach(row=>{{
  const id=row.dataset.moduleRow;
  const toggle=document.querySelector('[data-module-toggle="'+id+'"]');
  const label=row.querySelector('[data-module-switch-label]');
  if(label&&toggle)label.textContent=toggle.checked?tx('ON'):tx('OFF');
 }});
 const wifi=document.getElementById('wifi-qr-config');
 const wifiToggle=document.querySelector('[data-module-toggle="wifi_qr"]');
 if(wifi&&wifiToggle)wifi.hidden=!wifiToggle.checked;
}}
// A module is edited in the same vertical position as the module selector.
// Keep all controls in the existing native save form; never clone fields.
let moduleReturnScroll=0;
function openModule(id){{
 const target=document.querySelector('#module-inline-slot .module-config[data-module="'+CSS.escape(id)+'"]');
 const overview=document.getElementById('modules');
 if(!target||!overview)return;
 moduleReturnScroll=window.CURNTScrollHost?.()?.scrollTop||0;
 selectedModule=id;
 const editing=document.querySelector('[name=editing_module_id]');if(editing)editing.value=id;
 document.body.classList.add('module-editor-open');
 const slot=document.getElementById('module-inline-slot');
 if(!slot)return;
 updateModules();
 overview.querySelectorAll('.module-list,.modules-intro,.module-group-heading').forEach(el=>el.hidden=true);
 slot.hidden=false;
 updateModuleFinish();
 overview.scrollIntoView({{block:'start',behavior:'instant'}});
}}
function moduleEditorDirty(){{return !!selectedModule&&!!window.CURNTActionBar?.isScopeDirty?.('module:'+selectedModule);}}
function updateModuleFinish(){{
 const button=document.querySelector('[data-inline-module-close]');if(!button)return;
 const dirty=moduleEditorDirty();button.hidden=dirty;
 const save=document.getElementById('curnt-save-button');if(save)save.textContent=dirty?uiText('Speichern und schließen','Save and close'):uiText('Änderungen speichern','Save changes');
}}
function finishModule(){{
 if(moduleEditorDirty()){{document.getElementById('display-config-form')?.requestSubmit(document.getElementById('curnt-save-button'));return;}}
 closeModule();
}}
window.addEventListener('curnt:dirty-scope',updateModuleFinish);
function closeModule(){{
 if(moduleEditorDirty())return;
 document.body.classList.remove('module-editor-open');
 selectedModule='';const editing=document.querySelector('[name=editing_module_id]');if(editing)editing.value='';updateModules();updateModuleFinish();
 const overview=document.getElementById('modules');
 overview?.querySelectorAll('.module-list,.modules-intro,.module-group-heading').forEach(el=>el.hidden=false);
 const slot=document.getElementById('module-inline-slot');if(slot)slot.hidden=true;
 const pane=window.CURNTScrollHost?.();if(pane)pane.scrollTo({{top:moduleReturnScroll,behavior:'instant'}});
}}
{HELP_FUNCTIONS}
function updateTouchHardware(){{const count=Number(document.getElementById('touch-count')?.value||0);const side=document.querySelector('[name=touch_side]')?.value||'left';const choice=document.getElementById('touch-side-choice');if(choice)choice.hidden=count!==1;document.querySelectorAll('[data-touch-config]').forEach(el=>el.hidden=!(count===2||(count===1&&el.dataset.touchConfig===side)));document.querySelectorAll('[data-touch-side]').forEach(el=>el.hidden=!(count===2||(count===1&&el.dataset.touchSide===side)));const opts=document.getElementById('touch-options');if(opts)opts.hidden=count===0;const empty=document.getElementById('touch-flow-empty');if(empty)empty.hidden=count!==0;const touchState=document.getElementById('touch-flow-state');if(touchState)touchState.textContent=count===0?uiText('Keine Tasten: Tastenaktionen sind nicht verfügbar.','No buttons: button actions are unavailable.'):count===1?uiText('Eine Taste: Nur die ausgewählte Seite konfigurieren.','One button: configure only the selected side.'):uiText(count+' Tasten: Jede Taste kann unabhängig konfiguriert werden.',count+' buttons: Each button can be configured independently.');const mode=document.querySelector('#display-config-form [name=display_design]:checked')?.value||'overview';const curntButtons=document.getElementById('curnt-mode-options');if(curntButtons)curntButtons.hidden=mode!=='curnt'||count===0;const light=document.getElementById('lighting-type')?.value||'none';const tempLight=document.querySelector('.temporary-touch-lighting');if(tempLight)tempLight.hidden=count===0||!['cob','ws2812','sk6812'].includes(light);}}
function updateLighting(){{
  const selector=document.getElementById('lighting-type');
  if(!selector)return;
  const type=selector.value;
  const available=type==='cob'||type==='ws2812'||type==='sk6812';const lightingState=document.getElementById('lighting-flow-state');if(lightingState)lightingState.textContent=!available?uiText('Keine Beleuchtung: LED-abhängige Optionen werden ausgeblendet.','No lighting: LED-dependent options are hidden.'):type==='cob'?uiText('COB-Beleuchtung: Nur die Einstellungen für statisch dimmbare LEDs sind relevant.','COB lighting: only settings for static dimmable LEDs apply.'):uiText('Adressierbare LEDs: LED-Segmente und Effekte können konfiguriert werden.','Addressable LEDs: LED segments and effects can be configured.');
  document.querySelectorAll('[data-lighting]').forEach(el=>el.hidden=!el.dataset.lighting.split(' ').includes(type));
  document.querySelectorAll('[data-requires-lighting]').forEach(el=>{{
    el.hidden=!available;
    // Hidden fields deliberately remain enabled: visibility must never erase saved settings.
  }});
  updateTouchHardware();
  updateHomeAssistantDependencies();
}}
function updateHomeAssistantDependencies(){{
  const url=document.querySelector('[name=home_assistant_url]');
  const token=document.querySelector('[name=home_assistant_token]');
  document.querySelectorAll('[data-requires-ha]').forEach(el=>{{
    const configured=el.dataset.haConfigured==='1';
    const available=configured||!!(url&&url.value.trim()&&token&&token.value.trim());
    const lighting=document.getElementById('lighting-type')?.value||'none';
    el.hidden=!available||!['cob','ws2812','sk6812'].includes(lighting);
    // Visibility never changes the submitted or persisted value.
  }});
}}
function updateDesign(){{const mode=document.querySelector('#display-config-form [name=display_design]:checked')?.value||document.querySelector('[name=display_design]:checked')?.value||'overview';const count=Number(document.getElementById('touch-count')?.value||0);const opts=document.getElementById('curnt-mode-options');if(opts)opts.hidden=mode!=='curnt'||count===0;const views=document.getElementById('views');if(views)views.hidden=mode==='curnt';const previewView=document.getElementById('preview-view-field');if(previewView)previewView.hidden=mode==='curnt';const previewToolbar=document.querySelector('.preview-toolbar');if(previewToolbar)previewToolbar.classList.toggle('single-control',mode==='curnt');document.querySelectorAll('[data-mode-only]').forEach(el=>el.hidden=el.dataset.modeOnly!==mode);updateBrowserPreview(mode);updatePreviewLoadHint();}}
function updateBrowserPreview(mode){{const preview=document.getElementById('screen-preview');if(!preview)return;invalidateLivePreview();preview.dataset.mode=mode;const src=mode==='curnt'?preview.dataset.curntSrc:preview.dataset.overviewSrc;preview.innerHTML=src?'<img src="'+src+'" alt="'+tx('Display preview')+'">':'<span>'+uiText('Vorschau mit „Vorschau aktualisieren“ laden.','Select “Refresh preview” to render the display.')+'</span>';}}
function updatePreviewLoadHint(){{
  const view=document.getElementById('preview-view')?.value||'day';
  let count=0;
  document.querySelectorAll('[data-module-row]').forEach(row=>{{
    const id=row.dataset.moduleRow;const enabled=document.querySelector('[data-module-toggle="'+id+'"]')?.checked;
    const visibility=document.querySelector('[name="module_visibility_'+id+'"][value="'+view+'"]');
    if(enabled&&(!visibility||visibility.checked))count++;
  }});
  const hint=document.getElementById('preview-load-hint');
  if(hint)hint.textContent=count>3?count+' '+tx('modules are enabled for this view. Overview Mode may not show all of them at once.'):count+' '+tx(count===1?'module is enabled for this view.':'modules are enabled for this view.');
}}
let previewRequestId=0;
function invalidateLivePreview(){{
  // Switching the display mode installs a different preview immediately.
  // In-flight responses from the previous mode must not replace that image.
  ++previewRequestId;
  const preview=document.getElementById('screen-preview');
  if(preview)preview.classList.remove('loading');
  const button=document.getElementById('preview-refresh');
  if(button)button.disabled=false;
}}
async function renderLivePreview(){{
  const preview=document.getElementById('screen-preview');const form=document.querySelector('#display-config-form');if(!preview||!form)return;
  const requestId=++previewRequestId;
  const button=document.getElementById('preview-refresh');if(button)button.disabled=true;
  preview.classList.add('loading');
  try{{
    const formData=new FormData(form);
    formData.set('preview_view',document.getElementById('preview-view')?.value||'day');
    formData.set('preview_module',document.getElementById('preview-module')?.value||'');
    const body=new URLSearchParams(formData);
    const response=await fetch('/preview/render',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body}});
    const raw=await response.text();
    let result={{}};
    try{{result=JSON.parse(raw);}}catch(parseError){{throw new Error(tx('Invalid server response')+' (HTTP '+response.status+')');}}
    if(!response.ok)throw new Error(result.error||('HTTP '+response.status));
    if(requestId!==previewRequestId)return;
    if(result.image){{preview.innerHTML='<img src="'+result.image+'" alt="'+tx('Current display preview')+'">';}}
    else{{preview.innerHTML='<span>'+tx('Preview unavailable')+(result.error?': '+result.error:'')+'</span>';}}
  }}catch(error){{if(requestId!==previewRequestId)return;preview.innerHTML='<span>'+tx('Preview could not be rendered')+': '+String(error.message||error)+'</span>';}}
  finally{{if(requestId===previewRequestId){{preview.classList.remove('loading');if(button)button.disabled=false;}}}}
}}
function setupModuleOutputs(){{
  const mesh=document.querySelector('.module-config[data-module="meshcoretastic"]');
  if(mesh){{
    const sync=()=>{{
      ['overview','curnt'].forEach(channel=>{{
        const enabled=!!mesh.querySelector(`input[name="module_outputs_meshcoretastic"][value="${{channel}}"]`)?.checked;
        mesh.querySelectorAll(`[data-meshcore-output-settings="${{channel}}"]`).forEach(el=>el.hidden=!enabled);
      }});
    }};
    mesh.querySelectorAll('input[name="module_outputs_meshcoretastic"]').forEach(el=>el.addEventListener('change',sync));
    sync();
  }}
}}
function setupModulePresentationFlow(){{
 document.querySelectorAll('.module-config[data-module]').forEach(section=>{{
  const output=section.querySelector('.module-output-targets input[value="overview"]');
  const views=section.querySelector('.module-view-targets');
  const sync=()=>{{if(output&&views)views.hidden=output.disabled||!output.checked;}};
  output?.addEventListener('change',sync);sync();
 }});
}}
function setupModuleConditions(){{
  document.querySelectorAll('.module-config .module-conditions').forEach(box=>{{
    const explicit=box.querySelector('input[name^="module_conditions_explicit_"]');
    const logic=box.querySelector('[data-condition-logic]');
    const rows=[...box.querySelectorAll('[data-condition-index]')];
    const mark=()=>{{explicit.value='1';window.CURNTActionBar?.markControlDirty?.(explicit);}};
    rows.forEach(row=>{{
      const entity=row.querySelector('[data-condition-entity]');
      const loadCatalog=()=>{{
        const template=document.getElementById('module-condition-entities');
        if(!template||entity.dataset.catalogLoaded)return;
        const selected=entity.value;
        const previous=entity.selectedOptions[0]?.cloneNode(true);
        entity.replaceChildren(template.content.cloneNode(true));
        if(previous&&![...entity.options].some(option=>option.value===selected))entity.appendChild(previous);
        entity.value=selected;entity.dataset.catalogLoaded='1';
      }};
      entity.addEventListener('focus',loadCatalog);entity.addEventListener('pointerdown',loadCatalog);
      row.querySelectorAll('select,input').forEach(el=>el.addEventListener('change',mark));
      row.querySelector('[data-condition-remove]')?.addEventListener('click',()=>{{entity.value='';row.hidden=true;mark();}});
    }});
    box.querySelector('[data-condition-add]')?.addEventListener('click',()=>{{const row=rows.find(r=>r.hidden);if(row){{row.hidden=false;row.querySelector('[data-condition-entity]')?.focus();mark();}}}});
    logic.addEventListener('change',mark);
  }});
}}
function setupCustomConditionRows(){{
  document.querySelectorAll('[data-custom-module-drawer]').forEach(section=>{{
    const rows=[...section.querySelectorAll('[data-custom-condition-row]')];if(!rows.length)return;
    // These rows are part of the existing Display form.  Revealing/removing a
    // condition is a real configuration edit, even without typing into a field.
    const mark=()=>{{window.CURNTActionBar?.markControlDirty?.(rows[0]?.querySelector('[data-entity-input]'));}};
    section.querySelector('[data-custom-condition-add]')?.addEventListener('click',()=>{{
      const row=rows.find(r=>r.hidden);
      if(row){{row.hidden=false;row.querySelector('[data-entity-input]')?.focus();mark();}}
    }});
    rows.forEach(row=>row.querySelector('[data-custom-condition-remove]')?.addEventListener('click',()=>{{
      const input=row.querySelector('[data-entity-input]');
      // Never discard a condition without marking the native save form dirty.
      if(input){{input.value='';input.dispatchEvent(new Event('change',{{bubbles:true}}));}}
      row.hidden=true;mark();
    }}));
  }});
}}

function setupPrioritySort(){{
  const list=document.getElementById('module-priority-list');
  const hidden=document.getElementById('module-priority-order');
  const defaultSelect=document.getElementById('curnt-default-module');
  if(!list||!hidden)return;
  let dragged=null;
  const markPriorityDirty=()=>{{window.CURNTActionBar?.markControlDirty?.(hidden);}};
  const sync=()=>{{
    const defaultId=defaultSelect?.value||'weather';
    const defaultItem=defaultId?[...list.querySelectorAll('.priority-item')].find(item=>item.dataset.priorityModule===defaultId):null;
    if(defaultItem){{
      if(defaultItem!==list.lastElementChild)list.appendChild(defaultItem);
    }}
    const items=[...list.querySelectorAll('.priority-item')];
    items.forEach((item,index)=>{{
      const isDefault=!!defaultId&&item.dataset.priorityModule===defaultId;
      item.draggable=!isDefault;
      item.classList.toggle('priority-default',isDefault);
      const marker=item.querySelector('.priority-default-label');
      if(marker){{marker.hidden=!isDefault;marker.textContent='Fallback';}}
      const rank=item.querySelector('.priority-rank');
      if(rank)rank.textContent=String(index+2)+'.';
      const handle=item.querySelector('.drag-handle');
      const move=item.querySelector('.priority-move');
      if(handle)handle.hidden=isDefault;
      if(move)move.hidden=isDefault;
      const up=item.querySelector('.priority-up');
      const down=item.querySelector('.priority-down');
      if(up)up.disabled=index===0||isDefault;
      if(down)down.disabled=index===items.length-1||isDefault;
    }});
    hidden.value=items.map(item=>item.dataset.priorityModule).join(',');
    hidden.dispatchEvent(new Event('change',{{bubbles:true}}));
  }};
  list.querySelectorAll('.priority-item').forEach(item=>{{
    item.addEventListener('dragstart',()=>{{dragged=item;item.classList.add('dragging');}});
    item.addEventListener('dragend',()=>{{item.classList.remove('dragging');dragged=null;list.querySelectorAll('.drag-over').forEach(x=>x.classList.remove('drag-over'));sync();markPriorityDirty();}});
    item.addEventListener('dragover',ev=>{{ev.preventDefault();if(!dragged||dragged===item)return;item.classList.add('drag-over');}});
    item.addEventListener('dragleave',()=>item.classList.remove('drag-over'));
    item.addEventListener('drop',ev=>{{
      ev.preventDefault();item.classList.remove('drag-over');
      if(!dragged||dragged===item)return;
      const rect=item.getBoundingClientRect();
      const before=ev.clientY < rect.top + rect.height/2;
      list.insertBefore(dragged,before?item:item.nextSibling);
      sync();
    }});
    const handle=item.querySelector('.drag-handle');
    if(handle){{
      let pointerDragging=false;
      handle.addEventListener('pointerdown',ev=>{{
        if(ev.pointerType==='mouse')return;
        pointerDragging=true;dragged=item;item.classList.add('dragging');
        handle.setPointerCapture?.(ev.pointerId);ev.preventDefault();
      }});
      handle.addEventListener('pointermove',ev=>{{
        if(!pointerDragging)return;
        const target=document.elementFromPoint(ev.clientX,ev.clientY)?.closest?.('.priority-item');
        if(!target||target===item||target.parentElement!==list)return;
        const rect=target.getBoundingClientRect();
        list.insertBefore(item,ev.clientY<rect.top+rect.height/2?target:target.nextSibling);
        sync();markPriorityDirty();ev.preventDefault();
      }});
      const endPointer=ev=>{{
        if(!pointerDragging)return;
        pointerDragging=false;dragged=null;item.classList.remove('dragging');
        try{{handle.releasePointerCapture?.(ev.pointerId)}}catch(e){{}}
        sync();markPriorityDirty();
      }};
      handle.addEventListener('pointerup',endPointer);
      handle.addEventListener('pointercancel',endPointer);
    }}
    item.querySelector('.priority-up')?.addEventListener('click',()=>{{
      const prev=item.previousElementSibling;
      if(prev)list.insertBefore(item,prev);
      sync();markPriorityDirty();
    }});
    item.querySelector('.priority-down')?.addEventListener('click',()=>{{
      const next=item.nextElementSibling;
      if(next)list.insertBefore(next,item);
      sync();markPriorityDirty();
    }});
  }});
  defaultSelect?.addEventListener('change',sync);
}}

function setupOverviewSlots(){{
  const list=document.getElementById('overview-slot-list');
  const hidden=document.getElementById('overview-slots');
  if(!list||!hidden)return;
  const markDirty=()=>{{window.CURNTActionBar?.markControlDirty?.(hidden);}};
  const sync=()=>{{
    const slots=[...list.querySelectorAll(':scope > [data-overview-slot]')];
    slots.forEach((slot,index)=>{{
      const rank=slot.querySelector('[data-overview-slot-rank]');if(rank)rank.textContent=String(index+1).padStart(2,'0');
      slot.querySelectorAll('.overview-slot-up').forEach(up=>up.disabled=index===0);
      slot.querySelectorAll('.overview-slot-down').forEach(down=>down.disabled=index===slots.length-1);
      slot.querySelectorAll('.overview-slot-merge').forEach(merge=>merge.hidden=index===0);
      const members=[...slot.querySelectorAll(':scope > .overview-slot-module')];
      const primaryName=members[0]?.querySelector('.priority-name > b')?.textContent?.trim()||'';
      members.forEach((member,mi)=>{{
        const mup=member.querySelector('.overview-member-up');if(mup)mup.disabled=mi===0;
        const mdown=member.querySelector('.overview-member-down');if(mdown)mdown.disabled=mi===members.length-1;
        const split=member.querySelector('.overview-member-split');if(split)split.hidden=members.length===1;
        const role=member.querySelector('[data-overview-role-copy]');
        if(role){{role.hidden=mi===0;role.textContent=mi===0?'':(uiText('Alternative zu ','Alternative to ')+primaryName);}}
      }});
    }});
    hidden.value=slots.map(slot=>[...slot.querySelectorAll(':scope > .overview-slot-module')].map(x=>x.dataset.overviewModule).join(',')).filter(Boolean).join(';');
    hidden.dispatchEvent(new Event('change',{{bubbles:true}}));
  }};
  let dragged=null;
  list.addEventListener('dragstart',ev=>{{
    const member=ev.target.closest('.overview-slot-module');if(!member)return;
    dragged=member;member.classList.add('dragging');ev.dataTransfer.effectAllowed='move';
  }});
  list.addEventListener('dragend',()=>{{dragged?.classList.remove('dragging');dragged=null;list.querySelectorAll('.drag-over').forEach(x=>x.classList.remove('drag-over'));}});
  list.addEventListener('dragover',ev=>{{
    if(!dragged)return;ev.preventDefault();
    list.querySelectorAll('.drag-over').forEach(x=>x.classList.remove('drag-over'));
    const member=ev.target.closest('.overview-slot-module');const slot=ev.target.closest('[data-overview-slot]');
    if(member&&member!==dragged)member.classList.add('drag-over');else slot?.classList.add('drag-over');
  }});
  list.addEventListener('drop',ev=>{{
    if(!dragged)return;ev.preventDefault();
    const targetMember=ev.target.closest('.overview-slot-module');const targetSlot=ev.target.closest('[data-overview-slot]');
    const oldSlot=dragged.closest('[data-overview-slot]');
    if(targetMember&&targetMember!==dragged){{
      const slot=targetMember.closest('[data-overview-slot]');slot.appendChild(dragged);
    }} else if(targetSlot&&targetSlot!==oldSlot){{
      const fresh=document.createElement('div');fresh.className='overview-slot';fresh.dataset.overviewSlot='';
      fresh.innerHTML='<div class="overview-slot-head"><span class="overview-position-number"><span data-overview-slot-rank></span></span></div>';
      fresh.appendChild(dragged);
      const rect=targetSlot.getBoundingClientRect();
      if(ev.clientY<rect.top+rect.height/2)list.insertBefore(fresh,targetSlot);else targetSlot.insertAdjacentElement('afterend',fresh);
    }}
    if(oldSlot&&!oldSlot.querySelector('.overview-slot-module'))oldSlot.remove();
    sync();markDirty();
  }});
  list.addEventListener('click',ev=>{{
    const button=ev.target.closest('button');if(!button)return;
    const slot=button.closest('[data-overview-slot]');if(!slot)return;
    if(button.classList.contains('overview-slot-up')){{const prev=slot.previousElementSibling;if(prev)list.insertBefore(slot,prev);}}
    else if(button.classList.contains('overview-slot-down')){{const next=slot.nextElementSibling;if(next)list.insertBefore(next,slot);}}
    else if(button.classList.contains('overview-slot-merge')){{const prev=slot.previousElementSibling;if(prev){{[...slot.querySelectorAll(':scope > .overview-slot-module')].forEach(x=>prev.appendChild(x));slot.remove();}}}}
    else {{
      const member=button.closest('.overview-slot-module');if(!member)return;
      if(button.classList.contains('overview-member-up')){{const prev=member.previousElementSibling;if(prev?.classList.contains('overview-slot-module'))slot.insertBefore(member,prev);}}
      else if(button.classList.contains('overview-member-down')){{const next=member.nextElementSibling;if(next?.classList.contains('overview-slot-module'))slot.insertBefore(next,member);}}
      else if(button.classList.contains('overview-member-split')){{
        const fresh=document.createElement('div');fresh.className='overview-slot';fresh.dataset.overviewSlot='';
        fresh.innerHTML='<div class="overview-slot-head"><span class="overview-position-number"><span data-overview-slot-rank></span></span></div>';
        fresh.appendChild(member);slot.insertAdjacentElement('afterend',fresh);
      }}
    }}
    const menu=button.closest('.overview-move-menu');if(menu)menu.open=false;
    sync();markDirty();
  }});
  const closeMenus=(except=null)=>list.querySelectorAll('.overview-move-menu[open]').forEach(menu=>{{if(menu!==except)menu.open=false;}});
  list.addEventListener('click',ev=>{{const summary=ev.target.closest('.overview-move-menu > summary');if(summary)closeMenus(summary.parentElement);}});
  list.querySelectorAll('.overview-move-menu').forEach(menu=>menu.addEventListener('toggle',()=>{{if(menu.open)closeMenus(menu);}}));
  document.addEventListener('click',ev=>{{if(!ev.target.closest('.overview-move-menu'))closeMenus();}});
  document.addEventListener('keydown',ev=>{{if(ev.key==='Escape')closeMenus();}});
}}
function setupAutoForegroundDisclosure(){{
  document.querySelectorAll('[data-auto-foreground]').forEach(toggle=>{{
    const id=toggle.dataset.autoForeground;
    const sync=()=>document.querySelectorAll('[data-auto-foreground-dependent="'+id+'"]').forEach(el=>el.hidden=!toggle.checked);
    toggle.addEventListener('change',sync);sync();
  }});
}}
function setupRefreshProvenance(){{
  document.querySelectorAll('[data-refresh-policy]').forEach(el=>{{
    el.addEventListener('change',()=>{{
      const id=el.dataset.refreshPolicy;
      const marker=document.querySelector('[data-refresh-explicit="'+id+'"]');
      if(marker)marker.value='1';
    }});
  }});
  document.querySelectorAll('[data-visibility-duration]').forEach(el=>{{
    el.addEventListener('change',()=>{{
      const id=el.dataset.visibilityDuration;
      const marker=document.querySelector('[data-visibility-explicit="'+id+'"]');
      if(marker)marker.value='1';
    }});
  }});
  document.querySelectorAll('[data-default-refresh-policy]').forEach(el=>el.addEventListener('change',()=>{{
    const marker=document.getElementById('curnt-default-refresh-explicit');
    if(marker)marker.value='1';
  }}));
}}
function updateProviders(){{const pp=document.getElementById('printer-provider');document.querySelectorAll('[data-printer-help]').forEach(el=>el.hidden=!(pp&&el.dataset.printerHelp===pp.value));const ph=document.getElementById('printer-ha-fields');if(ph)ph.hidden=pp?.value==='prusalink_direct';const mp=document.getElementById('music-provider');document.querySelectorAll('[data-music-help]').forEach(el=>el.hidden=!(mp&&el.dataset.musicHelp===mp.value));const sw=document.getElementById('spotify-source-wrap');const entity=document.querySelector('[name=spotify_entity]');const haFields=document.getElementById('spotify-ha-fields');const direct=mp?.value==='spotify_direct';if(haFields)haFields.hidden=direct;if(sw)sw.hidden=!!(mp&&mp.value==='music_assistant')||(!direct&&!entity?.value?.trim());}}
function setupEntityPickers(){{
  document.querySelectorAll('[data-entity-picker]').forEach(picker=>{{
    if(picker.dataset.entityPickerReady==='1')return;picker.dataset.entityPickerReady='1';
    const input=picker.querySelector('[data-entity-input]');const box=picker.querySelector('[data-entity-results]');
    if(!input||!box)return;let timer=0;let controller=null;let checkController=null;
    let validation=picker.querySelector('[data-entity-validation]');if(!validation){{validation=document.createElement('span');validation.className='entity-validation';validation.dataset.entityValidation='';picker.appendChild(validation);}}
    const hide=()=>{{box.hidden=true;box.innerHTML='';}};
    const selectValue=(value)=>{{input.value=value;window.CURNTActionBar?.markControlDirty?.(input);input.dispatchEvent(new Event('input',{{bubbles:true}}));input.dispatchEvent(new Event('change',{{bubbles:true}}));hide();validate();}};
    const render=(items)=>{{box.innerHTML='';if(!items.length){{const empty=document.createElement('div');empty.className='entity-search-empty';empty.textContent=uiText('Keine passende Entity gefunden – Entity-ID kann direkt eingetragen werden.','No matching entity found – you can enter the entity ID directly.');box.appendChild(empty);box.hidden=false;return;}}
      items.forEach(item=>{{const button=document.createElement('button');button.type='button';button.className='entity-search-item';const context=[item.device_name,item.integration,item.unit].filter(Boolean).join(' · ');button.innerHTML='<b></b><small></small><em></em>';button.querySelector('b').textContent=item.name||item.entity_id;button.querySelector('small').textContent=item.entity_id+(context?' · '+context:'');button.querySelector('em').textContent=item.state!==undefined?String(item.state):'';button.addEventListener('click',()=>selectValue(item.entity_id));box.appendChild(button);}});box.hidden=false;}};
    const search=async(force=false)=>{{const q=input.value.trim();if(!force&&q.length===1)return;controller?.abort();controller=new AbortController();const params=new URLSearchParams({{q,field:picker.dataset.field||'',device:picker.dataset.device||'',domain:picker.dataset.domain||'',limit:'25'}});try{{const response=await fetch('/api/ha-entities?'+params,{{signal:controller.signal}});if(!response.ok)return;const payload=await response.json();render(Array.isArray(payload.results)?payload.results:[]);}}catch(error){{if(error.name!=='AbortError')hide();}}}};
    const validate=async()=>{{const entityId=input.value.trim();validation.textContent='';validation.classList.remove('entity-invalid');if(!entityId)return;checkController?.abort();checkController=new AbortController();const params=new URLSearchParams({{entity_id:entityId,field:'',domain:''}});try{{const response=await fetch('/api/ha-entity-check?'+params,{{signal:checkController.signal}});const payload=await response.json();validation.textContent=payload.message||'';if(!payload.ok)validation.classList.add('entity-invalid');}}catch(error){{if(error.name!=='AbortError')validation.textContent=uiText('Entity konnte momentan nicht geprüft werden.','The entity could not be checked right now.');}}}};
    input.addEventListener('input',()=>{{validation.textContent='';validation.classList.remove('entity-invalid');clearTimeout(timer);timer=setTimeout(()=>search(false),180);}});input.addEventListener('focus',()=>search(true));input.addEventListener('blur',()=>setTimeout(validate,80));input.addEventListener('change',validate);
    document.addEventListener('click',ev=>{{if(!picker.contains(ev.target))hide();}});
  }});
  document.querySelectorAll('.entity-suggestion[data-entity-value]').forEach(button=>{{if(button.dataset.entitySuggestionReady==='1')return;button.dataset.entitySuggestionReady='1';button.addEventListener('click',()=>{{const label=button.closest('.entity-picker-label');const input=label?.querySelector('[data-entity-input]');if(input){{input.value=button.dataset.entityValue||'';window.CURNTActionBar?.markControlDirty?.(input);input.dispatchEvent(new Event('change',{{bubbles:true}}));}}}});}});
}}
function updateSpotifySources(){{const entity=document.querySelector('[name=spotify_entity]');const select=document.getElementById('spotify-source');const provider=document.getElementById('music-provider')?.value;if(!select)return;const direct=provider==='spotify_direct';let map={{}};try{{map=JSON.parse(select.dataset.map||'{{}}')}}catch(e){{}}const first=!select.dataset.provider;const previous=(first?select.dataset.current:select.value)||'';const values=[...new Set(map[direct?'curnt.spotify_direct':entity?.value]||[])].filter(value=>value!=='all');if(previous&&previous!=='all'&&!values.includes(previous))values.unshift(previous);select.innerHTML='';if(direct){{const option=document.createElement('option');option.value='';option.textContent=uiText('Bitte auswählen','Please select');select.appendChild(option);}}const all=document.createElement('option');all.value='all';all.textContent=tx('All rooms');select.appendChild(all);values.forEach(value=>{{const option=document.createElement('option');option.value=value;option.textContent=value;select.appendChild(option);}});select.value=previous||(direct?'':'all');select.dataset.current=select.value;select.dataset.provider=provider||'';}}
function updateTransportAssistant(){{const groups={{}};document.querySelectorAll('.transport-group').forEach(select=>{{const group=select.value;const destination=select.dataset.destination;if(group){{groups[group]=groups[group]||[];groups[group].push(destination);}}}});for(let index=1;index<=4;index++){{const holder=document.getElementById('transport-terms-'+index);if(!holder)continue;holder.innerHTML='';(groups[String(index)]||[]).forEach(destination=>{{const input=document.createElement('input');input.type='hidden';input.name='transport_direction_terms_'+index;input.value=destination;holder.appendChild(input);}});}}const preview=document.getElementById('transport-preview');if(preview){{preview.innerHTML=Object.keys(groups).sort().map(group=>{{const label=document.querySelector('[name=transport_direction_label_'+group+']')?.value||(tx('Direction')+' '+group);return '<p><b>'+label+'</b><br>'+groups[group].join(' · ')+'</p>';}}).join('')||'<p>'+tx('No destinations assigned yet.')+'</p>';}}}}

function updateContextualControls(){{
  document.querySelectorAll('[data-view-toggle]').forEach(toggle=>{{const cfg=document.querySelector('[data-view-config="'+toggle.dataset.viewToggle+'"]');if(cfg)cfg.hidden=!toggle.checked;}});
  const rain=document.querySelector('[name=ventilation_consider_rain]');
  const rainLimit=document.getElementById('ventilation-rain-limit');
  if(rainLimit)rainLimit.hidden=!(rain&&rain.checked);
  const security=document.querySelector('[name=wifi_security]');
  const password=document.getElementById('wifi-password-field');
  if(password)password.hidden=security?.value==='OPEN';
  ['left','right'].forEach(side=>{{
    const hold=document.querySelector('[name=touch_'+side+'_hold_enabled]');
    const holdFields=document.querySelectorAll('[data-touch-hold="'+side+'"]');
    holdFields.forEach(el=>el.hidden=!(hold&&hold.checked));
    const feedback=document.querySelector('[name=touch_'+side+'_feedback]');
    const feedbackField=document.querySelector('[data-touch-feedback="'+side+'"]');
    if(feedbackField)feedbackField.hidden=!(feedback&&feedback.checked);
  }});
}}
document.querySelectorAll('.transport-group,[name^=transport_direction_label_]').forEach(el=>el.addEventListener('change',updateTransportAssistant));
function applyIntegration(selectId){{const select=document.getElementById(selectId);if(!select)return;select.addEventListener('change',()=>{{let map={{}};try{{map=JSON.parse(select.dataset.map||'{{}}')}}catch(e){{}}const fields=map[select.value]||{{}};Object.entries(fields).forEach(([name,value])=>{{const input=document.querySelector('[name="'+name+'"]');if(input){{input.value=value;input.dispatchEvent(new Event('input',{{bubbles:true}}));}}}});if(selectId==='printer-integration'){{let providers={{}};try{{providers=JSON.parse(select.dataset.providerMap||'{{}}')}}catch(e){{}}const provider=providers[select.value]||'';const providerSelect=document.getElementById('printer-provider');if(provider&&providerSelect){{providerSelect.value=provider;providerSelect.dispatchEvent(new Event('change',{{bubbles:true}}));}}let materials={{}};try{{materials=JSON.parse(select.dataset.materialMap||'{{}}')}}catch(e){{}}const holder=document.getElementById('printer-material-entities');if(holder)holder.value=JSON.stringify(materials[select.value]||[]);document.querySelectorAll('[data-entity-picker][data-field^="printer"]').forEach(p=>p.dataset.device=select.value||'');}}}});}}
function wireNina(){{const list=document.getElementById('nina-list'),add=document.getElementById('nina-add'),tpl=document.getElementById('nina-template');if(!list||!add||!tpl)return;const bind=()=>list.querySelectorAll('.nina-remove').forEach(btn=>{{btn.onclick=()=>{{const rows=list.querySelectorAll('.nina-row');if(rows.length>1)btn.closest('.nina-row').remove();else{{const input=btn.closest('.nina-row').querySelector('[name=nina_entity]');if(input)input.value='';}}}};}});bind();add.onclick=()=>{{list.appendChild(tpl.content.cloneNode(true));bind();setupEntityPickers();}};}}
applyIntegration('weather-integration');applyIntegration('printer-integration');wireNina();
document.getElementById('touch-count')?.addEventListener('change',updateTouchHardware);
document.querySelector('[name=home_assistant_url]')?.addEventListener('input',updateHomeAssistantDependencies);
document.querySelector('[name=home_assistant_token]')?.addEventListener('input',updateHomeAssistantDependencies);
document.querySelector('[name=ventilation_consider_rain]')?.addEventListener('change',updateContextualControls);
document.querySelector('[name=wifi_security]')?.addEventListener('change',updateContextualControls);
document.querySelectorAll('[data-view-toggle]').forEach(el=>el.addEventListener('change',updateContextualControls));
document.querySelectorAll('[name=touch_left_hold_enabled],[name=touch_right_hold_enabled],[name=touch_left_feedback],[name=touch_right_feedback]').forEach(el=>el.addEventListener('change',updateContextualControls));document.querySelector('[name=touch_side]')?.addEventListener('change',updateTouchHardware);
document.querySelectorAll('[data-open-module]').forEach(btn=>btn.addEventListener('click',()=>openModule(btn.dataset.openModule)));
document.querySelector('[data-inline-module-close]')?.addEventListener('click',finishModule);
document.getElementById('preview-refresh')?.addEventListener('click',renderLivePreview);
document.getElementById('preview-view')?.addEventListener('change',()=>{{updatePreviewLoadHint();renderLivePreview();}});
document.getElementById('preview-module')?.addEventListener('change',renderLivePreview);
// Form edits invalidate the image and any in-flight response: it was rendered from older inputs.
const livePreviewForm=document.querySelector('#display-config-form');
function markLivePreviewStale(){{
  const preview=document.getElementById('screen-preview');
  if(!preview)return;
  invalidateLivePreview();
  preview.innerHTML='<span>'+uiText('Konfiguration geändert – Vorschau aktualisieren.','Configuration changed – refresh the preview.')+'</span>';
}}
livePreviewForm?.addEventListener('input',markLivePreviewStale);
livePreviewForm?.addEventListener('change',markLivePreviewStale);
document.querySelectorAll('[data-preview-module-link]').forEach(btn=>btn.addEventListener('click',()=>{{const select=document.getElementById('preview-module');if(select)select.value=btn.dataset.previewModuleLink||'';location.hash='display-preview';renderLivePreview();}}));
document.querySelectorAll('[data-module-toggle]').forEach(el=>{{
  el.addEventListener('change',()=>{{
    const row=el.closest('[data-module-row]');const label=row?.querySelector('[data-module-switch-label]');
    if(label)label.textContent=el.checked?tx('ON'):tx('OFF');
    // Some display-adjacent toggles (currently WLAN-QR on the controls page)
    // own a dependent configuration block. Keep that block in sync immediately
    // instead of requiring a reload after the toggle changes.
    // Module activation must not rebuild/hide any layout around the clicked
    // row. Only WLAN-QR owns a dependent block that needs immediate visibility.
    if(el.dataset.moduleToggle==='wifi_qr')updateModules();
    updatePreviewLoadHint();
  }});
}});function showRestartRequired(){{window.CURNTActionBar?.setRestartRequired(true);}}
function openConfigTarget(id){{
  const target=document.getElementById(id);if(!target)return;
  const details=target.matches('details')?target:target.closest('details');
  if(details)details.open=true;
  target.scrollIntoView({{behavior:'smooth',block:'center'}});
}}
document.querySelectorAll('[data-open-config-target]').forEach(button=>button.addEventListener('click',()=>openConfigTarget(button.dataset.openConfigTarget)));
const previewEpaperModal=document.getElementById('preview-epaper-modal');
const closePreviewEpaperModal=()=>{{if(previewEpaperModal)previewEpaperModal.hidden=true;}};
document.getElementById('preview-epaper-open')?.addEventListener('click',()=>{{if(previewEpaperModal)previewEpaperModal.hidden=false;}});
document.getElementById('preview-epaper-cancel')?.addEventListener('click',closePreviewEpaperModal);
previewEpaperModal?.addEventListener('click',event=>{{if(event.target===previewEpaperModal)closePreviewEpaperModal();}});
document.getElementById('preview-epaper-confirm')?.addEventListener('click',()=>{{
  closePreviewEpaperModal();
  const submit=document.getElementById('preview-epaper-submit');
  const form=document.getElementById('display-config-form');
  if(form&&submit)form.requestSubmit(submit);
}});
// Built-in module drawers are children of display-config-form. Keep native
// browser form ownership as the single serialization path; duplicating values
// through a formdata rewrite caused the visible UI and submitted transaction to
// drift apart across drawer/layout changes.
document.addEventListener('keydown',ev=>{{if(ev.key!=='Escape')return;if(!document.getElementById('help-drawer')?.hidden){{closeHelp();return;}}if(selectedModule)closeModule();}});document.getElementById('printer-provider')?.addEventListener('change',updateProviders);document.getElementById('music-provider')?.addEventListener('change',()=>{{updateProviders();updateSpotifySources();}});document.querySelectorAll('[name=display_design]').forEach(el=>el.addEventListener('change',updateDesign));document.getElementById('lighting-type').addEventListener('change',updateLighting);document.querySelector('[name=spotify_entity]')?.addEventListener('change',()=>{{updateSpotifySources();updateProviders();}});document.querySelector('[name=spotify_entity]')?.addEventListener('input',updateProviders);updateModules();updateLighting();updateDesign();updateContextualControls();updateProviders();updateTransportAssistant();setupModuleOutputs();setupModulePresentationFlow();setupModuleConditions();setupCustomConditionRows();setupPrioritySort();setupOverviewSlots();setupAutoForegroundDisclosure();
  setupRefreshProvenance();setupEntityPickers();setupContextHelp();updatePreviewLoadHint();
function curntNavigationUrl(page){{
  const current=document.getElementById('curnt-display-switch')?.value||new URLSearchParams(location.search).get('device')||'';
  const url=new URL('/',location.origin);url.searchParams.set('page',page);if(current)url.searchParams.set('device',current);
  return url.pathname+'?'+url.searchParams.toString();
}}
document.getElementById('ui-language')?.addEventListener('change',async ev=>{{const csrf=document.querySelector('input[name=csrf_token]')?.value||'';const body=new URLSearchParams({{csrf_token:csrf,language:ev.target.value}});const response=await fetch('/quick-language',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded'}},body}});if(!response.ok){{const result=await response.json().catch(()=>({{}}));alert(result.error||uiText('Sprache konnte nicht gespeichert werden.','Language could not be saved.'));return;}}window.CURNTPageContext?.capture();window.CURNTPageLoader?.show();location.replace(curntNavigationUrl('system'));}});

function multiCsrf(){{return document.querySelector('input[name=csrf_token]')?.value||'';}}
async function pairMultiNode(data){{
  const body=new URLSearchParams({{...data,csrf_token:multiCsrf()}});
  const response=await fetch('/multi/pair',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body}});
  const raw=await response.text();let result={{}};
  try{{result=JSON.parse(raw)}}catch(e){{throw new Error(raw.replace(/<[^>]+>/g,' ').replace(/\\s+/g,' ').trim()||('HTTP '+response.status))}}
  if(!response.ok||!result.ok)throw new Error(result.error||('HTTP '+response.status));
  location.replace(curntNavigationUrl('multi'));
}}
function renderDiscoveredNodes(nodes){{
  const holder=document.getElementById('multi-discovered-list');if(!holder)return;
  const candidates=(nodes||[]).filter(node=>!node.known);
  if(!candidates.length){{holder.innerHTML='<p class="hint">'+tx('No new CURNT display nodes found.')+'</p>';return;}}
  holder.innerHTML='<h4>'+tx('Found displays')+'</h4>';
  candidates.forEach(node=>{{
    const card=document.createElement('div');card.className='multi-discovered';
    const title=document.createElement('b');title.textContent=node.name||'CURNT Display';card.appendChild(title);
    const info=document.createElement('small');info.textContent=node.repair?tx('This satellite belongs to this CURNT cluster, but its master connection is incomplete. Generate a repair code on the satellite under System → CURNT cluster and enter it here.'):([node.model,node.panel].filter(Boolean).join(' · ')||tx('New CURNT display node'));card.appendChild(info);
    const label=document.createElement('label');label.textContent=node.repair?tx('Repair code'):tx('Pairing code');
    const input=document.createElement('input');input.autocomplete='one-time-code';input.placeholder=node.repair?tx('Repair code from satellite'):tx('Code from display node');label.appendChild(input);card.appendChild(label);
    const copyLabel=document.createElement('label');copyLabel.textContent=tx('Copy configuration');
    const copy=document.createElement('select');copy.innerHTML=document.getElementById('multi-manual-copy')?.innerHTML||'<option value="">'+tx('New standard configuration')+'</option>';copyLabel.appendChild(copy);if(!node.repair)card.appendChild(copyLabel);
    const button=document.createElement('button');button.type='button';button.textContent=node.repair?tx('Repair connection'):tx('Connect as CURNT display');
    button.onclick=async()=>{{button.disabled=true;try{{await pairMultiNode({{device_id:node.device_id||'',host:node.host||'',port:String(node.port||47772),pairing_code:input.value,copy_from_device:node.repair?'':(copy.value||'')}})}}catch(error){{alert((node.repair?tx('Repair failed: '):tx('Pairing failed: '))+error.message);button.disabled=false;}}}};
    card.appendChild(button);holder.appendChild(card);
  }});
}}
async function discoverMultiNodes(){{
  const button=document.getElementById('multi-discover');if(button)button.disabled=true;
  try{{const response=await fetch('/api/multi/discover',{{cache:'no-store'}});const result=await response.json();renderDiscoveredNodes(Array.isArray(result.nodes)?result.nodes:[]);}}
  catch(error){{const holder=document.getElementById('multi-discovered-list');if(holder)holder.innerHTML='<p class="hint">'+tx('Node search failed.')+'</p>';}}
  finally{{if(button)button.disabled=false;}}
}}
async function refreshMultiStatus(){{
  try{{
    const response=await fetch('/api/multi/status',{{cache:'no-store'}});const result=await response.json();
    (result.nodes||[]).forEach(node=>{{
      const card=document.querySelector('.multi-node-card[data-node-id="'+CSS.escape(node.device_id)+'"]');if(!card)return;
      const status=card.querySelector('[data-node-status]');if(status){{status.textContent=node.online?'Online':'Offline';status.className=node.online?'health-ok':'health-warning';}}
      const name=card.querySelector('[data-node-name]');if(name&&node.name)name.textContent=node.name;
      const meta=card.querySelector('[data-node-meta]');if(meta)meta.textContent=[node.room,node.role].filter(Boolean).join(' · ');
      const update=card.querySelector('[data-node-update]');if(update)update.textContent=node.update_state==='current'?tx('Up to date'):(node.update_state==='updating'?tx('Update in progress'):tx('Update pending'));
      const option=document.querySelector('#curnt-display-switch option[value="'+CSS.escape(node.device_id)+'"]');if(option&&node.name)option.textContent=node.name;
      const error=card.querySelector('[data-node-error]');if(error)error.textContent=node.last_error||'';
    }});
  }}catch(error){{}}
}}
function renderFederationSummary(result){{
  const el=document.getElementById('federation-status');if(!el)return;
  const total=Number(result.display_total||0),online=Number(result.display_online||0);
  const broken=Array.isArray(result.broken_names)?result.broken_names.filter(Boolean):[];
  if(broken.length===1){{el.textContent=total+' '+tx(total===1?'display':'displays')+' · '+broken[0]+': '+tx('connection issue');el.classList.add('federation-broken');el.onclick=()=>location.href=curntNavigationUrl('multi');return;}}
  if(broken.length>1){{el.textContent=total+' '+tx(total===1?'display':'displays')+' · '+broken.length+' '+tx('connection issues');el.classList.add('federation-broken');el.onclick=()=>location.href=curntNavigationUrl('multi');return;}}
  el.classList.remove('federation-broken');el.onclick=null;
  if(total===0)el.textContent='0 '+tx('displays');
  else if(online>=total)el.textContent=total+' '+tx(total===1?'display':'displays')+' · '+tx('all online');
  else el.textContent=total+' '+tx(total===1?'display':'displays')+' · '+online+' online, '+Math.max(0,total-online)+' offline';
}}
async function refreshFederationSummary(probe=false){{
  const button=document.getElementById('federation-retry');if(button&&probe){{button.disabled=true;button.textContent=tx('Checking …');}}
  try{{
    let response,result;
    if(probe){{
      const body=new URLSearchParams({{csrf_token:multiCsrf()}});
      response=await fetch('/multi/retry',{{method:'POST',headers:{{'Content-Type':'application/x-www-form-urlencoded;charset=UTF-8'}},body}});
      result=await response.json();
      if(response.ok){{renderFederationSummary(result.status||result);await refreshMultiStatus();}}
    }}else{{
      response=await fetch('/api/multi/status',{{cache:'no-store'}});
      result=await response.json();if(response.ok)renderFederationSummary(result);
    }}
  }}catch(error){{}}
  finally{{if(button&&probe){{button.disabled=false;button.textContent=tx('Check again');}}}}
}}
document.getElementById('federation-retry')?.addEventListener('click',()=>refreshFederationSummary(true));
if(document.getElementById('federation-status')&&document.getElementById('federation-retry'))refreshFederationSummary(false);
function setMultiAddMode(mode){{
  const discovery=mode==='discovery';
  const badgeware=mode==='badgeware';
  const badgewareButton=document.getElementById('multi-badgeware-toggle');
  const badgewarePanel=document.getElementById('multi-badgeware');
  badgewareButton?.setAttribute('aria-pressed',badgeware?'true':'false');
  if(badgewarePanel&&!badgewarePanel.closest("dialog"))badgewarePanel.hidden=!badgeware;
  const discoverButton=document.getElementById('multi-discover');
  const manualButton=document.getElementById('multi-manual-toggle');
  const discovered=document.getElementById('multi-discovered-list');
  const manual=document.getElementById('multi-manual');
  discoverButton?.setAttribute('aria-pressed',discovery?'true':'false');
  manualButton?.setAttribute('aria-pressed',mode==='manual'?'true':'false');
  if(discovered)discovered.hidden=!discovery;
  if(manual)manual.hidden=mode!=='manual';
}}
document.getElementById('multi-discover')?.addEventListener('click',async()=>{{setMultiAddMode('discovery');await discoverMultiNodes();}});
document.getElementById('multi-manual-toggle')?.addEventListener('click',()=>setMultiAddMode('manual'));
 document.getElementById('multi-badgeware-toggle')?.addEventListener('click',()=>setMultiAddMode('badgeware'));


if(document.getElementById('multi-discover')&&document.getElementById('multi-manual-toggle'))setMultiAddMode('discovery');
document.getElementById('multi-manual-pair')?.addEventListener('click',async ev=>{{
  ev.currentTarget.disabled=true;
  try{{await pairMultiNode({{host:document.getElementById('multi-manual-host')?.value||'',port:document.getElementById('multi-manual-port')?.value||'47772',pairing_code:document.getElementById('multi-manual-code')?.value||'',copy_from_device:document.getElementById('multi-manual-copy')?.value||'',source:'manual'}});}}
  catch(error){{alert(tx('Pairing failed: ')+error.message);ev.currentTarget.disabled=false;}}
}});
const displaySwitch=document.getElementById('curnt-display-switch');
if(displaySwitch){{
  const key='curnt.lastDisplay';
  const url=new URL(location.href);
  const explicitDisplay=url.searchParams.get('device');
  // The server-rendered device in the current URL is authoritative. Sidebar
  // links carry it explicitly, so there is no second client-side redirect after
  // first paint. localStorage is only a preference written by an intentional
  // display selection, never a hidden navigation source.
  displaySwitch.addEventListener('change',()=>{{
    // Only an intentional user selection updates the remembered display.
    localStorage.setItem(key,displaySwitch.value);
    const nextUrl=new URL('/',location.origin);
    nextUrl.searchParams.set('device',displaySwitch.value);
    nextUrl.searchParams.set('page',new URLSearchParams(location.search).get('page')||'start');
    location.replace(nextUrl.pathname+'?'+nextUrl.searchParams.toString());
  }});
}}
const panelSelect=document.getElementById('display-panel');
const refreshInterval=document.getElementById('refresh-interval');
function refreshPolicyForPanel(panel){{
  if(panel==='gooddisplay_gdey075t7')return {{minimum:30,defaultValue:'300'}};
  if(panel==='waveshare_7in5b_v1'||panel==='waveshare_7in5b_v2'||panel==='waveshare_7in5b_v3_bwr')return {{minimum:1800,defaultValue:'3600'}};
  return {{minimum:180,defaultValue:'300'}};
}}
function syncRefreshChoices(preferDefault=false){{
  if(!panelSelect||!refreshInterval)return;
  const policy=refreshPolicyForPanel(panelSelect.value);
  [...refreshInterval.options].forEach(option=>{{option.disabled=Number(option.value)<policy.minimum;}});
  const selected=refreshInterval.options[refreshInterval.selectedIndex];
  if(preferDefault||(selected&&selected.disabled))refreshInterval.value=policy.defaultValue;
}}
panelSelect?.addEventListener('change',()=>syncRefreshChoices(true));
syncRefreshChoices();
const currentDevicePage=new URLSearchParams(location.search).get('page');
if(currentDevicePage==='multi'){{refreshMultiStatus();setTimeout(discoverMultiNodes,250);}}
'''
