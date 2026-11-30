from __future__ import annotations

"""Shared CURNT web lifecycle.

One small component owns the UX around server-rendered page transitions:
- stable CURNT skeleton while a real navigation/submission is in flight,
- restoration of the user's working context after POST-backed actions,
- one bottom action bar for unsaved changes and pending restart.

It is deliberately presentation-only. Product/configuration semantics remain in
existing handlers and forms.
"""

from html import escape

PAGE_LOADER_CSS = r'''
main.curnt-load-host{position:relative}
.curnt-page-loader[hidden]{display:none!important}
.curnt-page-loader{position:absolute;z-index:80;inset:0;min-height:100%;background:var(--bg,#f7f7f3);display:grid;align-content:start;justify-items:center;padding:34px 24px 90px;overflow:hidden;cursor:wait}
.curnt-loader-inner{width:min(100%,var(--content-column,900px));margin:0 auto}
.curnt-loader-brand{display:grid;justify-items:center;gap:10px;margin:10px 0 34px;text-align:center}
.curnt-loader-logo{font-size:2.55rem;line-height:1;font-weight:800;letter-spacing:.035em;color:var(--ink,#0c0c0b);animation:curnt-logo-breathe 1.6s ease-in-out infinite}
.curnt-loader-caption{font-size:.76rem;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--muted,#66665f)}
.curnt-skeleton-stack{display:grid;gap:22px;width:100%}
.curnt-skeleton-section{border-top:1px solid var(--line,#cfcfc6);padding-top:20px}
.curnt-skeleton-section:first-child{border-top:2px solid var(--ink,#0c0c0b)}
.curnt-skeleton-row{display:grid;grid-template-columns:minmax(130px,.32fr) minmax(0,1fr);gap:24px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line,#cfcfc6)}
.curnt-skeleton-row:last-child{border-bottom:0}
.curnt-skeleton-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 20px}
.curnt-skeleton-block{height:74px;border:1px solid var(--line,#cfcfc6);background:var(--paper,#fff);position:relative;overflow:hidden}
.curnt-skeleton-line{height:11px;max-width:100%;background:#e5e5de;position:relative;overflow:hidden}
.curnt-skeleton-line.short{width:42%}.curnt-skeleton-line.medium{width:68%}.curnt-skeleton-line.long{width:92%}
.curnt-skeleton-block::after,.curnt-skeleton-line::after{content:"";position:absolute;inset:0;transform:translateX(-110%);background:linear-gradient(90deg,transparent,rgba(255,255,255,.78),transparent);animation:curnt-skeleton-sweep 1.35s ease-in-out infinite}
@keyframes curnt-skeleton-sweep{to{transform:translateX(110%)}}
@keyframes curnt-logo-breathe{0%,100%{opacity:.62}50%{opacity:1}}
html.curnt-ui-loading main{overflow:hidden!important}
html.curnt-ui-restoring main>:not(.curnt-page-loader){visibility:hidden!important}
html.curnt-ui-restoring .curnt-page-loader[hidden]{display:grid!important;visibility:visible!important}
.curnt-flash-message{position:fixed!important;z-index:96;top:18px;left:50%;transform:translateX(-50%);width:min(calc(100vw - 32px),760px);margin:0!important;box-shadow:0 10px 28px rgba(0,0,0,.14);display:flex;align-items:flex-start;gap:12px}.curnt-flash-message>span{flex:1;min-width:0}.curnt-flash-error{border-width:2px}.curnt-flash-close{flex:0 0 auto;border:0;background:transparent;color:inherit;padding:0 2px;font:inherit;font-size:1.25rem;font-weight:800;line-height:1;cursor:pointer}
.curnt-action-bar[hidden]{display:none!important}
.curnt-action-bar{position:fixed;z-index:75;left:50%;bottom:18px;transform:translateX(-50%);width:min(calc(100vw - 32px),760px);display:flex;align-items:center;justify-content:space-between;gap:18px;padding:12px 14px 12px 16px;border:1px solid var(--ink,#0c0c0b);background:var(--paper,#fff);box-shadow:0 10px 28px rgba(0,0,0,.14)}
.curnt-action-copy{display:grid;gap:2px;min-width:0}.curnt-action-copy b{font-size:.88rem}.curnt-action-copy span{font-size:.76rem;color:var(--muted,#66665f);line-height:1.35}
.curnt-action-buttons{display:flex;align-items:center;gap:8px;flex:0 0 auto}.curnt-action-buttons form{margin:0}.curnt-action-bar button{white-space:nowrap}
@media(max-width:780px){.curnt-page-loader{padding:24px 0 70px}.curnt-loader-logo{font-size:2.25rem}.curnt-skeleton-grid{grid-template-columns:1fr}.curnt-skeleton-row{grid-template-columns:1fr;gap:8px}.curnt-action-bar{bottom:10px;width:calc(100vw - 20px);align-items:stretch;flex-direction:column;gap:9px}.curnt-action-buttons{width:100%}.curnt-action-buttons button{width:100%;white-space:normal}.curnt-action-buttons form{width:100%}}
@media(prefers-reduced-motion:reduce){.curnt-loader-logo,.curnt-skeleton-block::after,.curnt-skeleton-line::after{animation:none}.curnt-loader-logo{opacity:1}.curnt-skeleton-block::after,.curnt-skeleton-line::after{display:none}}

'''

PAGE_LOADER_BOOT_SCRIPT = r'''
<script>
(function(){
  // Keep scrolling logic aligned with the actual CSS scroll owner. Mobile
  // scrolls the document; desktop scrolls the frame's content viewport.
  window.CURNTScrollHost=()=>{
    const frame=document.querySelector('.flow-register-frame');
    if(frame)return /^(auto|scroll)$/.test(getComputedStyle(frame).overflowY)?frame:document.scrollingElement;
    const main=document.querySelector('main');
    return main&&/^(auto|scroll)$/.test(getComputedStyle(main).overflowY)?main:document.scrollingElement;
  };
  try{
    const state=JSON.parse(sessionStorage.getItem('curnt.ui.context.v1')||'null');
    if(state&&state.page===(new URLSearchParams(location.search).get('page')||'start')&&Date.now()-Number(state.at||0)<=30000)document.documentElement.classList.add('curnt-ui-restoring');
  }catch(_){ }
})();
</script>
'''


PAGE_LOADER_HTML = r'''
<div id="curnt-page-loader" class="curnt-page-loader" hidden aria-hidden="true">
  <div class="curnt-loader-inner">
    <div class="curnt-loader-brand">
      <div class="curnt-loader-logo">CURNT.</div>
      <div class="curnt-loader-caption">lädt</div>
    </div>
    <div class="curnt-skeleton-stack" aria-hidden="true">
      <div class="curnt-skeleton-section">
        <div class="curnt-skeleton-row"><div class="curnt-skeleton-line short"></div><div class="curnt-skeleton-line long"></div></div>
        <div class="curnt-skeleton-row"><div class="curnt-skeleton-line medium"></div><div class="curnt-skeleton-line medium"></div></div>
        <div class="curnt-skeleton-row"><div class="curnt-skeleton-line short"></div><div class="curnt-skeleton-line long"></div></div>
      </div>
      <div class="curnt-skeleton-section"><div class="curnt-skeleton-grid"><div class="curnt-skeleton-block"></div><div class="curnt-skeleton-block"></div></div></div>
      <div class="curnt-skeleton-section">
        <div class="curnt-skeleton-row"><div class="curnt-skeleton-line medium"></div><div class="curnt-skeleton-line long"></div></div>
        <div class="curnt-skeleton-row"><div class="curnt-skeleton-line short"></div><div class="curnt-skeleton-line medium"></div></div>
      </div>
    </div>
  </div>
</div>
'''


def render_flash_message(message: object) -> str:
    """Render one non-layout-shifting result message shared by all UI shells.

    Session flashes may arrive as ``(message, kind)``. Informational success
    messages remain transient; errors are persistent until the user closes them.
    Plain strings stay backwards compatible and are treated as informational.
    """
    kind = "info"
    text = message
    if isinstance(message, (tuple, list)) and message:
        text = message[0]
        if len(message) > 1:
            kind = str(message[1] or "info").strip().lower()
    if not text:
        return ""
    is_error = kind == "error"
    classes = "message curnt-flash-message" + (" curnt-flash-error" if is_error else "")
    role = "alert" if is_error else "status"
    live = "assertive" if is_error else "polite"
    close = '<button type="button" class="curnt-flash-close" aria-label="Fehlermeldung schließen" title="Schließen">×</button>' if is_error else ""
    return f'<div class="{classes}" role="{role}" aria-live="{live}" data-flash-kind="{escape(kind, quote=True)}"><span>{escape(str(text))}</span>{close}</div>'


def render_action_bar(*, csrf_token: str, return_page: str, save_form_id: str, restart_required: bool, current_device_id: str = "") -> str:
    """Render the one shared bottom action bar.

    Save and Apply are separate forms/actions. The client switches the bar from
    "dirty" to "restart required" without ever moving the user to the page top.
    """
    restart_hidden = "" if restart_required else " hidden"
    bar_hidden = "" if restart_required else " hidden"
    device = (
        f'<input type="hidden" name="current_device_id" value="{escape(current_device_id, quote=True)}">'
        if current_device_id else ""
    )
    save_button = (
        f'<button type="submit" form="{escape(save_form_id, quote=True)}" id="curnt-save-button" hidden>Änderungen speichern</button>'
        if save_form_id else ''
    )
    return (
        f'<div class="curnt-action-bar" id="curnt-action-bar" data-restart-required="{1 if restart_required else 0}"{bar_hidden}>'
        '<div class="curnt-action-copy"><b id="curnt-action-title">Gespeicherte Änderungen warten auf Anwendung.</b>'
        '<span id="curnt-action-detail">Die laufende Anzeige verwendet noch die vorherige Konfiguration.</span>'
        '<span id="curnt-t-unsaved-title" hidden>Nicht gespeicherte Änderungen</span>'
        '<span id="curnt-t-unsaved-detail" hidden>Deine Änderungen sind noch nicht gespeichert.</span>'
        '<span id="curnt-t-save-before-restart" hidden>Speichere zuerst die Änderungen; danach kann CURNT neu gestartet werden.</span>'
        '<span id="curnt-t-restart-title" hidden>Gespeicherte Änderungen warten auf Anwendung.</span>'
        '<span id="curnt-t-restart-detail" hidden>Die laufende Anzeige verwendet noch die vorherige Konfiguration.</span></div>'
        '<div class="curnt-action-buttons">' + save_button +
        f'<form method="post" action="/apply" id="curnt-restart-form"{restart_hidden}>'
        f'<input type="hidden" name="csrf_token" value="{escape(csrf_token, quote=True)}">'
        f'<input type="hidden" name="return_page" value="{escape(return_page, quote=True)}">{device}'
        '<button type="submit">CURNT neu starten und Änderungen anwenden</button></form></div></div>'
    )


PAGE_LOADER_SCRIPT = r'''
<script>
(function(){
  // Navigation geometry is CSS-owned. No SVG, measured rectangles, resize or scroll listeners.
  const loader=document.getElementById('curnt-page-loader');
  const host=loader?.parentElement||null;
  if(host){host.classList.add('curnt-load-host');host.setAttribute('aria-busy','false');}
  let active=false;
  let showTimer=0;
  function showNow(){if(!loader||active)return;active=true;loader.hidden=false;loader.setAttribute('aria-hidden','false');host?.setAttribute('aria-busy','true');document.documentElement.classList.add('curnt-ui-loading');}
  function show(){if(!loader||active||showTimer)return;showTimer=setTimeout(()=>{showTimer=0;showNow();},120);}
  function hide(){if(showTimer){clearTimeout(showTimer);showTimer=0;}active=false;if(loader){loader.hidden=true;loader.setAttribute('aria-hidden','true');}host?.setAttribute('aria-busy','false');document.documentElement.classList.remove('curnt-ui-loading');document.documentElement.classList.remove('curnt-ui-restoring');}
  window.CURNTPageLoader={show,hide};

  const CONTEXT_KEY='curnt.ui.context.v1';
  function contextPage(){const q=new URLSearchParams(location.search).get('page');if(q)return q;if(location.pathname==='/diagnostics')return 'diagnostics';if(location.pathname==='/modules')return 'module_builder';return 'start';}
  function scrollHost(){return window.CURNTScrollHost();}
  function capture(){
    try{
      const pane=scrollHost();
      const allDetails=[...document.querySelectorAll('details')];const openDetails=allDetails.map((el,i)=>el.open?i:null).filter(i=>i!==null);
      const drawer=document.querySelector('.module-config.drawer-active')?.dataset?.module||'';
      sessionStorage.setItem(CONTEXT_KEY,JSON.stringify({page:contextPage(),device:new URLSearchParams(location.search).get('device')||document.getElementById('curnt-display-switch')?.value||'',scroll:pane?.scrollTop||window.scrollY||0,drawer,openDetails,at:Date.now()}));
    }catch(_){ }
  }
  function restore(){
    let state=null;try{state=JSON.parse(sessionStorage.getItem(CONTEXT_KEY)||'null')}catch(_){ }
    if(!state||Date.now()-Number(state.at||0)>30000){hide();return;}
    const currentPage=contextPage();
    const pageMatches=!state.page||!currentPage||state.page===currentPage;
    if(!pageMatches){sessionStorage.removeItem(CONTEXT_KEY);hide();return;}
    // This is a real restoration step, not cosmetic loading: keep the newly
    // rendered page covered until scroll/details/drawer context is in place.
    showNow();
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
      // Restore layout-affecting state first. Setting scrollTop while details are
      // still collapsed clamps the old position to zero and causes the exact
      // post-skeleton jump this lifecycle is meant to prevent.
      (state.openDetails||[]).forEach(i=>{const el=document.querySelectorAll('details')[Number(i)];if(el)el.open=true;});
      if(state.drawer){document.querySelector('[data-open-module="'+CSS.escape(state.drawer)+'"]')?.click();}
      requestAnimationFrame(()=>{
        const pane=scrollHost();if(pane)pane.scrollTo({top:Number(state.scroll||0),behavior:"instant"});
        else window.scrollTo(0,Number(state.scroll||0));
        sessionStorage.removeItem(CONTEXT_KEY);
        requestAnimationFrame(hide);
      });
    }));
  }
  window.CURNTPageContext={capture,restore};
  window.addEventListener('pageshow',restore);

  document.addEventListener('click',function(event){
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    const link=event.target.closest?.('a[href]');if(!link||link.target==='_blank'||link.hasAttribute('download'))return;
    let url;try{url=new URL(link.href,location.href)}catch(_){return}if(url.origin!==location.origin)return;
    if(url.pathname===location.pathname&&url.search===location.search&&url.hash)return;
    window.dispatchEvent(new Event('curnt:navigation-start'));
    show();
  });

  document.addEventListener('submit',function(event){
    const form=event.target;if(!(form instanceof HTMLFormElement))return;
    // Add return context once for handlers that render via current_page().
    if(!form.querySelector('[name=return_page]')){const input=document.createElement('input');input.type='hidden';input.name='return_page';input.value=contextPage();form.appendChild(input);}
    if(!form.querySelector('[name=current_device_id]')){const device=document.getElementById('curnt-display-switch')?.value||new URLSearchParams(location.search).get('device')||'';if(device){const input=document.createElement('input');input.type='hidden';input.name='current_device_id';input.value=device;form.appendChild(input);}}
    // New-tab/window forms do not navigate this document.
    const target=(event.submitter?.getAttribute('formtarget')||form.getAttribute('target')||'_self').toLowerCase();
    if(!['_self','_parent','_top'].includes(target))return;
    capture();queueMicrotask(function(){if(!event.defaultPrevented){window.dispatchEvent(new Event('curnt:navigation-start'));show();}});
  });
  document.addEventListener('change',function(event){if(event.target?.id==='curnt-display-switch'){window.dispatchEvent(new Event('curnt:navigation-start'));show();}});

  // One shared save/restart bar for every configurable page.
  const bar=document.getElementById('curnt-action-bar');
  const saveButton=document.getElementById('curnt-save-button');
  const restartForm=document.getElementById('curnt-restart-form');
  const title=document.getElementById('curnt-action-title');
  const detail=document.getElementById('curnt-action-detail');
  const primarySaveForm=saveButton?.getAttribute('form')||'';
  let dirty=false;let restartRequired=bar?.dataset.restartRequired==='1';
  const uiText=id=>document.getElementById(id)?.textContent||'';
  function renderBar(){
    if(!bar)return;
    bar.hidden=!(dirty||restartRequired);
    if(dirty){title.textContent=uiText('curnt-t-unsaved-title');detail.textContent=uiText(restartRequired?'curnt-t-save-before-restart':'curnt-t-unsaved-detail');if(saveButton)saveButton.hidden=false;if(restartForm)restartForm.hidden=true;}
    else if(restartRequired){title.textContent=uiText('curnt-t-restart-title');detail.textContent=uiText('curnt-t-restart-detail');if(saveButton)saveButton.hidden=true;if(restartForm)restartForm.hidden=false;}
  }
  function setRestartRequired(value=true){restartRequired=!!value;if(bar)bar.dataset.restartRequired=restartRequired?'1':'0';renderBar();}
  function setDirtyForm(form){if(!form||!bar)return;dirty=true;renderBar();}
  window.CURNTActionBar={setRestartRequired,setDirtyForm,render:renderBar};
  if(bar){
    const form=primarySaveForm?document.getElementById(primarySaveForm):document.querySelector('form[data-curnt-save-form]');
    const dirtyScopes=new Set();
    window.CURNTActionBar.isScopeDirty=scope=>dirtyScopes.has(scope);
    const markDirty=event=>{
      if(event.target?.closest?.('[data-preview-only]')||event.target?.hasAttribute?.('data-preview-only'))return;
      setDirtyForm(form);
      const scope=form?.querySelector('[name=save_scope]');
      if(scope){const moduleSection=event.target?.closest?.('[data-module]');const moduleRow=event.target?.closest?.('[data-module-row]');const moduleId=moduleSection?.dataset?.module||moduleRow?.dataset?.moduleRow||'';const fallback=form.dataset.curntDefaultScope||new URLSearchParams(location.search).get('page')||'display';const workspace=event.target?.closest?.('[data-page]')?.dataset?.page||fallback;dirtyScopes.add(event.target?.dataset?.saveScope||(moduleId?'module:'+moduleId:(workspace==='modules'?'display':workspace)));scope.value=[...dirtyScopes].join(',');window.dispatchEvent(new Event("curnt:dirty-scope"));}
    };
    // Bind once at document level and accept only controls owned by the one
    // primary Save form. This also covers drawer controls associated through
    // form="display-config-form" even though they live outside the form in DOM.
    const belongsToPrimaryForm=control=>!!(form&&control&&(control.form===form||control.getAttribute?.('form')===primarySaveForm));
    const onEdit=event=>{
      // Only a real user edit may make the page dirty. CURNT hydrates and
      // synchronizes several controls programmatically after render; those
      // synthetic input/change events must never resurrect the Save button.
      if(!event.isTrusted)return;
      if(belongsToPrimaryForm(event.target))markDirty(event);
    };
    // Some controls (notably HA entity pickers) are changed by CURNT code as
    // the direct result of a user click. Their follow-up input/change events are
    // synthetic by definition, so the widget must explicitly report that one
    // user-intended control change here. This still keeps background hydration
    // and other synthetic initialization out of the dirty lifecycle.
    window.CURNTActionBar.markControlDirty=control=>{if(belongsToPrimaryForm(control))markDirty({target:control});};
    document.addEventListener('input',onEdit);
    document.addEventListener('change',onEdit);
  }
  renderBar();
  // Success/info feedback remains transient. Errors stay until explicitly closed.
  document.querySelectorAll('.curnt-flash-message').forEach(message=>{
    const close=message.querySelector('.curnt-flash-close');
    if(close){close.addEventListener('click',()=>message.remove());return;}
    setTimeout(()=>{message.remove();},5000);
  });
})();
</script>
'''
