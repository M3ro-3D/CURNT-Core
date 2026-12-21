"""Shared FLOW layout and CSS anchor geometry. No runtime layout repair."""

FLOW_LAYOUT_CSS = r'''
/* Shared workspace geometry. One definition per viewport; no post-render repair. */
.shell{width:100%;max-width:none;height:100dvh;overflow:hidden;margin:0;display:flex;flex-direction:column;padding:0}
.curnt-workspace{flex:1 1 auto;min-height:0;display:flex;overflow:hidden;width:100%;margin:0;border:0;background:none;box-shadow:none}
.topbar{flex:0 0 auto;padding:14px 32px 0;background:var(--bg);position:sticky;top:0;z-index:100;border-bottom:0}
.topbar-row{display:grid;grid-template-columns:minmax(110px,1fr) minmax(0,auto) minmax(110px,1fr);align-items:center;gap:12px;min-width:0;position:relative}
.top-actions{justify-self:end}
.device-tabs{display:flex;align-items:center;justify-content:safe center;gap:8px;min-width:0;overflow-x:auto;margin:0;scrollbar-width:thin;flex:1 1 auto}
.device-tab,.device-tab:link,.device-tab:visited{position:relative;flex:0 0 auto;min-width:130px;max-width:240px;padding:8px 16px;border:1px solid var(--line);text-align:center;font-size:.76rem;font-weight:500;white-space:nowrap;overflow:visible;background:transparent;color:var(--ink);text-decoration:none}
.device-tab:not(:last-child)::after{content:"";position:absolute;z-index:0;left:100%;top:50%;width:9px;height:1px;background:var(--muted);transform:translateY(-.5px);pointer-events:none}
.device-tab.master,.device-tab.master:link,.device-tab.master:visited{font-weight:800}
.device-tab:hover{border-color:var(--ink)}
.device-tab:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.device-tab.active,.device-tab.active:link,.device-tab.active:visited{background:var(--ink);border-color:var(--ink);color:var(--paper);text-decoration:none}
.primary-nav{position:relative;display:flex;align-items:center;justify-content:center;gap:26px;height:42px;min-height:42px;overflow-x:auto;margin:18px 0 0}
.primary-nav a{display:flex;align-items:center;gap:7px;color:var(--ink);text-decoration:none;padding:7px 9px;font-size:.88rem;font-weight:650;white-space:nowrap;border:0;min-height:34px;height:34px}
html.curnt-flow-ui .curnt-workspace>main{min-width:0;overflow-anchor:none;scrollbar-gutter:auto;position:relative;display:flex;flex-direction:column;flex:0 1 auto;min-height:0;max-width:1092px;width:calc(100% - 40px);margin:0 auto;padding:0;border:0;overflow:hidden;background:none;isolation:isolate}
.topbar:has(+ .curnt-workspace .frame-tabs){padding-bottom:18px}
@media(max-width:1100px){
 .device-tab,.device-tab:link,.device-tab:visited{flex:1 1 0;min-width:0;max-width:none;padding-left:10px;padding-right:10px}
 .topbar{padding-left:22px;padding-right:22px}
 .device-tabs{grid-column:1/-1;grid-row:2;width:100%;overflow:visible}
 .primary-nav{overflow:visible;gap:22px}
}
@media(max-width:780px){
 html.curnt-flow-ui,html.curnt-flow-ui body{height:auto;min-height:100%;overflow-x:hidden;overflow-y:auto;overflow-anchor:none}
 .shell{height:auto;min-height:100dvh;overflow:visible}
 .topbar{position:relative;padding:12px 16px 0}
 .topbar-row{grid-template-columns:minmax(0,1fr) auto;gap:10px 14px}
 .top-actions{justify-self:auto}
 .top-logout{grid-column:2;grid-row:1}
 .device-tabs{justify-content:center}
 .primary-nav{height:auto;flex-wrap:nowrap;gap:2px;min-height:40px;padding:2px 0;margin:17px 0 0;overflow:visible;scrollbar-width:none}
 .primary-nav a{font-size:.72rem;padding:6px 5px;min-height:30px;height:30px;margin:0}
 .primary-nav[data-silk-global="1"]{flex-wrap:wrap;justify-content:center;gap:3px}
 .primary-nav::-webkit-scrollbar{display:none}
 .curnt-workspace{display:block;flex:0 0 auto;height:auto;overflow:visible;margin-bottom:20px}
 html.curnt-flow-ui .curnt-workspace>main{height:auto;overflow:visible;flex:none;width:calc(100% - 24px)}
 .topbar:has(+ .curnt-workspace .frame-tabs){padding-bottom:17px}
}
/* One scroll owner; frame top is outside the content viewport. */
/* Frame rails are fixed to the viewport and fade at the bottom, not to scrolled content. */
html.curnt-flow-ui .curnt-workspace>main::before,html.curnt-flow-ui .curnt-workspace>main::after{content:"";display:block;position:absolute;top:46px;bottom:0;width:1px;background:linear-gradient(to bottom,var(--ink) 0%,var(--ink) 65%,transparent 100%);z-index:4;pointer-events:none}
html.curnt-flow-ui .curnt-workspace>main::before{left:0}
html.curnt-flow-ui .curnt-workspace>main::after{right:0}
html.curnt-flow-ui .curnt-workspace>main:not(.has-frame-tabs)::before,html.curnt-flow-ui .curnt-workspace>main:not(.has-frame-tabs)::after{top:1px}
.flow-register-frame{position:relative;display:block;box-sizing:border-box;flex:1 1 auto;min-height:0;height:auto;max-height:none;width:100%;margin:0;padding:24px 32px 70px;border:0;overflow-y:auto;overflow-x:hidden;scrollbar-width:thin;scrollbar-color:#999990 transparent;overscroll-behavior:contain;overflow-anchor:none;background:none}
html.curnt-flow-ui .curnt-workspace>main:not(.has-frame-tabs)>.curnt-frame-top{border-top:1px solid var(--ink)}
/* The shared main frame owns the two side rails. */
.curnt-frame-top{position:relative;flex:0 0 auto;height:46px;min-height:46px;display:flex;align-items:flex-end;justify-content:center;z-index:2}
.curnt-frame-top::before,.curnt-frame-top::after{content:"";height:1px;background:var(--ink);flex:1 1 0;align-self:flex-end}
.curnt-frame-top:not(:has(.frame-tabs)){height:1px;min-height:1px;border-top:0}


.curnt-frame-top>.frame-tabs{position:relative;display:flex;flex:0 0 auto;justify-content:center;align-items:flex-end;gap:0;overflow:visible;margin:0;padding:0;width:auto;height:46px;min-height:46px;border:0;background:var(--bg);z-index:3}
.curnt-frame-top>.frame-tabs a{display:flex;align-items:center;justify-content:center;box-sizing:border-box;height:46px;min-height:46px;padding:10px 22px;margin:0;border:1px solid var(--ink);border-bottom:0;border-radius:0;background:#ebebe6;color:var(--muted);text-decoration:none;font-weight:650;white-space:nowrap}
.curnt-frame-top>.frame-tabs a+a{margin-left:-1px;border-left-color:var(--line)}
.curnt-frame-top>.frame-tabs a:not(:last-child){border-right-color:var(--line)}
.curnt-frame-top>.frame-tabs a.active{background:var(--bg);color:var(--ink);font-weight:800}
/* When app count grows, mobile uses one native selector instead of clipped tabs. */
.curnt-frame-top>.frame-app-picker{display:none;align-items:center;width:min(100%,340px);min-width:0;height:46px;padding:3px 4px;margin:0;flex:0 1 340px;background:var(--bg)}
.curnt-frame-top>.frame-app-picker select{display:block;width:100%;height:39px;min-height:39px;margin:0;padding:7px 34px 7px 12px;border:1px solid var(--ink);border-radius:0;background:var(--bg);color:var(--ink);font:inherit;font-weight:750;font-size:.88rem;text-overflow:ellipsis;cursor:pointer}
.curnt-frame-top>.frame-app-picker select:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
@media(max-width:780px){
 .curnt-frame-top:has(>.frame-app-picker)>.frame-tabs{display:none}
 .curnt-frame-top>.frame-app-picker{display:flex}
}

.flow-register-frame>.page-section.page-active{margin-top:0;padding-top:18px;max-width:100%;min-width:0}
.flow-register-frame>.page-section.page-active:first-of-type{border-top:0}

@media(max-width:780px){
 html.curnt-flow-ui .device-tabs .device-tab{padding-inline:4px;font-size:.7rem}
}
/* Shared device-card rules retained. */
.multi-node-title,.multi-node-meta,.multi-node-state{overflow-wrap:anywhere}
.multi-node-actions button{white-space:normal;overflow-wrap:anywhere;min-width:0}
.multi-node-card .battery-history{grid-column:1/-1;min-width:0;max-width:100%;overflow-x:auto}
#module-inline-slot .module-config{position:static;width:100%;height:auto;max-width:760px;margin:0 auto;padding:0;border:0;box-shadow:none;background:transparent;overflow:visible}
body.module-editor-open #modules{border:0;background:transparent;padding:0}
body.module-editor-open #curnt-action-bar:has(#curnt-save-button[hidden]){display:none}
body.module-editor-open .module-flow-finish{padding-bottom:160px}
#module-inline-slot .module-config>h2{margin:0 0 30px}
.module-flow-step{position:relative;padding:20px 22px;margin:0 0 30px;border:1px solid var(--line);background:var(--paper);min-width:0}
.module-flow-step::after{content:"";position:absolute;top:100%;left:50%;width:1px;height:31px;background:var(--ink);pointer-events:none}
.module-flow-step h3{margin:0 0 12px;text-align:left}
.module-flow-step fieldset{margin:8px 0 12px;min-width:0}
.module-flow-explanation{margin:0 auto 18px;max-width:760px;background:var(--bg)}
.module-flow-finish{text-align:center;max-width:760px;margin:26px auto 0}
.module-flow-finish button{min-width:220px;max-width:100%}
body.module-editor-open #custom-module{display:none}
@media(max-width:780px){.module-flow-step{padding:15px 12px}.module-flow-finish button{min-width:0;width:100%}}
#display-presentation{border-top:1px solid var(--line);margin-top:20px;padding-top:18px}
#display-design{padding-top:0;margin-top:0}
@media(max-width:780px){
 .flow-register-frame{flex:none;overflow:visible;padding:20px 16px 28px}
 html.curnt-flow-ui .curnt-workspace>main::before,html.curnt-flow-ui .curnt-workspace>main::after{background-attachment:fixed}
 .curnt-frame-top>.frame-tabs a{padding:10px 12px;font-size:.8rem}
 html.curnt-flow-ui .module-flow-map>.module-row{grid-template-rows:minmax(0,auto) auto;align-content:space-between;min-height:0;gap:12px 8px}
 html.curnt-flow-ui .module-flow-map>.module-row .module-open{grid-row:1;align-self:start;min-height:0}
 html.curnt-flow-ui .module-flow-map>.module-row .module-switch,html.curnt-flow-ui .module-flow-map>.module-row .module-row-actions{grid-row:2;align-self:end}
 html.curnt-flow-ui .module-flow-map>.module-row .module-copy small{overflow-wrap:anywhere;line-height:1.4}
 html.curnt-flow-ui .page-section,html.curnt-flow-ui .page-section.page-active{min-width:0;max-width:100%}
 html.curnt-flow-ui .node-diag-summary,html.curnt-flow-ui .node-event-grid{grid-template-columns:minmax(0,1fr)}
 html.curnt-flow-ui .node-diag-row{grid-template-columns:minmax(0,44%) minmax(0,1fr);gap:10px}
 html.curnt-flow-ui .node-diag-row strong{overflow-wrap:anywhere}
 html.curnt-flow-ui .rules-wrap,html.curnt-flow-ui .battery-history{max-width:100%;overflow-x:auto}
 html.curnt-flow-ui table{max-width:100%}
}

/* CSS-only navigation. Anchor offsets are used only in inset properties;
   right:anchor() is a right-side offset, not a left-coordinate. */
html.curnt-flow-ui .device-tab.active{anchor-name:--flow-device}
html.curnt-flow-ui .device-tabs:has(.badgeware-tab){overflow-x:auto;justify-content:safe center;scrollbar-width:thin}
html.curnt-flow-ui .device-tabs:has(.badgeware-tab) .device-tab{flex:0 0 auto;min-width:130px;max-width:240px}
@media(max-width:780px){
 html.curnt-flow-ui .device-tabs:has(.badgeware-tab){overflow:visible;justify-content:center}
 html.curnt-flow-ui .device-tabs:has(.badgeware-tab) .device-tab{flex:1 1 0;min-width:0;max-width:none;min-height:42px;display:flex;flex-direction:column;align-items:center;justify-content:center;white-space:normal;overflow-wrap:anywhere;line-height:1.15;font-size:.65rem}
 html.curnt-flow-ui .device-tabs:has(.badgeware-tab) .badgeware-icon{margin:0!important;width:12px;height:12px}
}
html.curnt-flow-ui .badgeware-tab .badgeware-icon{flex:none;vertical-align:middle}

html.curnt-flow-ui .primary-nav a.active{anchor-name:--flow-page}
html.curnt-flow-ui .curnt-frame-top{anchor-name:--flow-frame}
html.curnt-flow-ui .curnt-frame-top .frame-tabs a.active{anchor-name:--flow-tab}
.curnt-css-bridge{display:contents;--flow-stroke:1px}
.curnt-css-bridge .flow-elbow>i{position:absolute;display:block;box-sizing:border-box;border:0;min-width:0;min-height:0;pointer-events:none;z-index:101}
/* Three-segment orthogonal connector: device -> mid-gap -> selected page. */
.curnt-css-bridge .device-to-page .from{left:anchor(--flow-device center);top:anchor(--flow-device bottom);bottom:anchor(--flow-page top);height:auto;transform:scaleY(.5);transform-origin:top;border-left:var(--flow-stroke) solid var(--ink)}
.curnt-css-bridge .device-to-page .across{left:min(anchor(--flow-page center),anchor(--flow-device center));right:calc(min(anchor(--flow-page center),anchor(--flow-device center)) - var(--flow-stroke));top:calc((anchor(--flow-page top) + anchor(--flow-device bottom))/2);height:var(--flow-stroke);background:var(--ink)}
.curnt-css-bridge .device-to-page .to{display:block;left:anchor(--flow-page center);top:anchor(--flow-device bottom);bottom:anchor(--flow-page top);height:auto;transform:scaleY(.5);transform-origin:bottom;border-left:var(--flow-stroke) solid var(--ink)}
/* Same three-segment geometry for page -> active register tab. */
.curnt-css-bridge .page-to-tab .from{left:anchor(--flow-page center);top:anchor(--flow-page bottom);bottom:anchor(--flow-tab top);height:auto;transform:scaleY(.5);transform-origin:top;border-left:var(--flow-stroke) solid var(--ink)}
.curnt-css-bridge .page-to-tab .across{left:min(anchor(--flow-page center),anchor(--flow-tab center));right:calc(min(anchor(--flow-page center),anchor(--flow-tab center)) - var(--flow-stroke));top:calc((anchor(--flow-tab top) + anchor(--flow-page bottom))/2);height:var(--flow-stroke);background:var(--ink)}
.curnt-css-bridge .page-to-tab .to{display:block;left:anchor(--flow-tab center);top:anchor(--flow-page bottom);bottom:anchor(--flow-tab top);height:auto;transform:scaleY(.5);transform-origin:bottom;border-left:var(--flow-stroke) solid var(--ink)}
.curnt-css-bridge:not(.has-tabs) .page-to-tab{display:none}
.curnt-css-bridge .page-to-frame{display:none;position:absolute;pointer-events:none;z-index:101;left:anchor(--flow-page center);top:anchor(--flow-page bottom);bottom:anchor(--flow-frame top);border-left:var(--flow-stroke) solid var(--ink)}
.curnt-css-bridge:not(.has-tabs) .page-to-frame{display:block}

/* Compact, context-aware settings; keep FLOW navigation and CSS-only anchors untouched. */
#night-mode-options .night-standard-label{font-size:.78rem;font-weight:700;margin:10px 0 5px}
#night-mode-options .night-weekend-row{display:grid;grid-template-columns:minmax(130px,1fr) minmax(115px,1fr) minmax(115px,1fr);gap:12px;align-items:end;margin:10px 0 6px}
#night-mode-options .night-weekend-label{font-size:.78rem;font-weight:700;padding-bottom:12px}
#night-mode-options input[type=time]{max-width:170px;min-width:0;width:100%;padding:8px}
#night-mode-options .grid{grid-template-columns:repeat(2,minmax(115px,170px));gap:12px}
#access .system-global-note{font-size:.81rem;color:var(--muted);margin:0 0 16px}
#prusalink-system .prusalink-printer{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:8px;padding:6px 0}
#prusalink-system .prusalink-printer~.prusalink-printer{border-top:1px solid var(--line)}
#general .system-locale-grid,#general .system-runtime-grid{grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));align-items:start;gap:8px 14px}
#general .system-locale-grid label,#general .system-runtime-grid label{min-width:0}
#general .system-runtime-grid .module-card{border:0;margin:0;padding:0;align-self:center}
.compact-form-row{display:flex;align-items:end;gap:10px 14px;flex-wrap:wrap}
.compact-form-row>label{flex:1 1 240px;min-width:0;max-width:520px;margin:0}
.compact-form-row>button{flex:0 0 auto;margin:0;width:auto;max-width:100%}
.compact-form-row input{width:100%;min-width:0;box-sizing:border-box}
@media(max-width:460px){.compact-form-row>label{flex:1 1 100%}}
#general .system-locale-grid select{width:100%;min-width:0;max-width:100%}
#prusalink-system .prusalink-printer details{min-width:0;grid-column:1;grid-row:1;border:0;margin:0}
#prusalink-system .prusalink-printer details[open]{grid-column:1/-1;grid-row:1/3;padding-top:0}
#prusalink-system .prusalink-printer details>summary{padding:10px 0;margin-right:95px;list-style-position:inside}
#prusalink-system .prusalink-remove{grid-column:2;grid-row:1;justify-self:end;z-index:2;margin:0;padding:3px 0}
#prusalink-system .prusalink-remove button{font-size:.78rem;padding:8px 11px;width:auto;min-width:0}
#prusalink-system .prusalink-printer .grid{gap:10px 14px}
#prusalink-system .prusalink-printer label{min-width:0}
@media(max-width:560px){#night-mode-options .night-weekend-row{grid-template-columns:repeat(2,minmax(0,1fr))}#night-mode-options .night-weekend-label{grid-column:1/-1;padding-bottom:0}#prusalink-system .prusalink-printer details>summary{margin-right:90px}#prusalink-system .prusalink-printer .grid{grid-template-columns:minmax(0,1fr)}#prusalink-system .prusalink-printer .grid input,#prusalink-system .prusalink-printer .grid select{width:100%;min-width:0;box-sizing:border-box}}




/* On phones navigation scrolls horizontally; no connector crosses labels. */
@media(max-width:780px){
 html.curnt-flow-ui .device-tabs:has(.badgeware-tab){overflow-x:auto;overflow-y:hidden;justify-content:safe center;align-items:stretch;scrollbar-width:thin;gap:6px;padding:2px 0 5px}
 html.curnt-flow-ui .device-tabs:has(.badgeware-tab) .device-tab{flex:0 0 auto;min-width:88px;max-width:220px;min-height:48px;white-space:nowrap;overflow-wrap:normal;word-break:normal;padding:7px 10px;font-size:.73rem}
 html.curnt-flow-ui .device-tabs .device-tab:not(:last-child)::after{display:none}
 html.curnt-flow-ui .primary-nav[data-silk-global="1"]{flex-wrap:nowrap;justify-content:safe center;overflow-x:auto;overflow-y:hidden;scrollbar-width:thin;gap:6px;margin-top:8px}
 html.curnt-flow-ui .primary-nav[data-silk-global="1"] a{flex:0 0 auto;min-height:36px;height:auto;padding:7px 10px}
 html.curnt-flow-ui .curnt-css-bridge{display:none!important}
 .flow-register-frame .silk-home-shortcut{gap:6px}
}
@media(max-width:600px){
 html.curnt-flow-ui .primary-nav[data-silk-global="1"]{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px;overflow:visible}
 html.curnt-flow-ui .primary-nav[data-silk-global="1"] a{justify-content:center;text-align:center;min-width:0;padding:7px 4px;white-space:nowrap;font-size:.81rem}
}
'''
