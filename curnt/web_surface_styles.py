"""Shared warm neutral surface hierarchy; keep controls and navigation affordances."""
SURFACE_CSS = r"""
:root{--option:#E2E2DB;--option-open:#DDDDD5;--option-inner:#EEEEE8;--option-action:#D0D0C7;--option-hover:#D6D6CD}
.flow-register-frame section{border-top:0}
.flow-register-frame .system-list>.system-row,.flow-register-frame .module-card,.flow-register-frame .direction-card{border:0}
.flow-register-frame .system-list>.system-row{padding:5px 0}
.flow-register-frame .system-list>.system-row:nth-child(even){background:transparent}

.flow-register-frame .device-card,.flow-register-frame .multi-node-card,.flow-register-frame .module-flow-map>.module-row,.flow-register-frame .module-flow-step{border:0;background:var(--option-inner)}
.flow-register-frame .design-card{border-color:transparent;background:var(--option-inner)}
.flow-register-frame .design-card:has(input:checked){background:var(--option-open);outline:1px solid var(--muted)}
.flow-register-frame .module-config>details:not(.entity-suggestions):not(.entity-suggestions-more){border:0;border-top:1px solid var(--line);background:transparent;padding:0}
.flow-register-frame .module-card:hover{background:var(--option-inner)}
.flow-register-frame button:focus-visible,.flow-register-frame a:focus-visible,.flow-register-frame summary:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
/* Action controls are visually distinct from the neutral disclosure surfaces. */
.flow-register-frame .test-grid{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.flow-register-frame .test-grid>form{margin:0}
.flow-register-frame button.secondary,.flow-register-frame .button.secondary{background:#3A3A35;color:#fff;border-color:transparent;border-radius:3px}
.flow-register-frame button.secondary:hover,.flow-register-frame .button.secondary:hover{background:#252521;color:#fff}
.flow-register-frame button:disabled{opacity:.5;cursor:not-allowed}
#integrations-page form:has(input[name="operation"][value="remove"]) button{background:transparent;color:#934343;border:0}
#integrations-page form:has(input[name="operation"][value="remove"]) button:hover{background:#E2E2DB;color:#743232}
#bw-raumfeld-search,#bw-ha-audio-search{display:inline-flex;align-items:center;gap:6px}
#bw-raumfeld-search::before,#bw-ha-audio-search::before{content:"";width:14px;height:14px;flex:0 0 14px;background:currentColor;mask-position:center;mask-size:contain;mask-repeat:no-repeat}
#bw-raumfeld-search::before{mask-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round'%3E%3Ccircle cx='10.5' cy='10.5' r='6.5'/%3E%3Cpath d='m16 16 5 5'/%3E%3C/svg%3E")}
#bw-ha-audio-search::before{mask-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M20 7v5h-5M4 17v-5h5M20 12a8 8 0 0 0-14-5M4 12a8 8 0 0 0 14 5'/%3E%3C/svg%3E")}
/* SILK / visual layer. Flow geometry, preview geometry and form behavior remain owned
   by their existing components. Shared tokens describe roles, not application states. */
:root{
 --silk-space-1:4px;--silk-space-2:8px;--silk-space-3:12px;--silk-space-4:16px;--silk-space-5:24px;
 --silk-radius:3px;--silk-control-height:34px;--silk-action:#3A3A35;--silk-action-hover:#252521;
 --silk-danger:#934343;--silk-danger-hover:#743232;--silk-success:#32643c;--silk-warning:#825b16;
 --silk-error:#934343;--silk-info:#285f85;--silk-field-line:#9e9e96;
}
/* Keep the selected FLOW path fully dark; subordinate choices receive a quiet hover. */
.device-tab:not(.active):hover,.primary-nav a:not(.active):hover{background:var(--option-inner)}
.top-actions button{background:var(--silk-action);border-color:transparent;font-weight:550;border-radius:var(--silk-radius);min-height:var(--silk-control-height)}
.top-actions button:hover{background:var(--silk-action-hover)}
.flow-register-frame{line-height:1.55}
.flow-register-frame h2{line-height:1.25;font-weight:650}
.flow-register-frame h3{line-height:1.35;font-weight:600}
.flow-register-frame h4{line-height:1.4;font-weight:600}
.flow-register-frame .hint,.flow-register-frame .intro{font-size:.875rem;line-height:1.5}
.flow-register-frame label small,.flow-register-frame .module-card small{line-height:1.5}
.flow-register-frame p>a:not([class]),.flow-register-frame small>a:not([class]){color:var(--ink);text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:1px}
.flow-register-frame p>a:not([class]):hover,.flow-register-frame small>a:not([class]):hover{color:var(--muted)}
/* Auxiliary configuration pages use a common reading axis. The E-Ink preview,
   overview and individual module flow deliberately retain their own alignment. */
.flow-register-frame .page-content-column>section>h2,
.flow-register-frame .page-content-column>section>h3{font-size:1.16rem;text-align:left;margin:0 0 var(--silk-space-3)}
.flow-register-frame .page-content-column>section{margin:0 0 var(--silk-space-5);padding:0 0 var(--silk-space-2)}
.flow-register-frame .page-content-column>section+section{padding-top:var(--silk-space-3)}
.flow-register-frame .page-content-column>section>p{margin:0 0 var(--silk-space-3)}
.flow-register-frame .silk-home-shortcut{display:flex;flex-wrap:wrap;gap:var(--silk-space-2);margin:0 0 var(--silk-space-4)}
/* Ordinary controls only. Icon buttons, switch tracks, preview controls and chat
   retain their own geometry. Disabled/read-only styles are not reinterpreted. */
.flow-register-frame button.secondary,.flow-register-frame a.button.secondary{background:var(--silk-action);border-radius:var(--silk-radius);font-weight:550}
.flow-register-frame button.secondary[aria-pressed="true"]{background:var(--ink);color:var(--paper)}
.flow-register-frame button.secondary[aria-pressed="true"]:hover{background:var(--ink)}
.flow-register-frame a.button{display:inline-flex;align-items:center;justify-content:center;text-decoration:none;vertical-align:middle;box-sizing:border-box;line-height:1.25;min-height:32px}
.flow-register-frame button.danger,.flow-register-frame .button.danger,
#integrations-page button[name="operation"][value="remove"],.flow-register-frame button[name="remove_token"]{background:transparent;color:var(--silk-danger);border:1px solid transparent;font-weight:550}
.flow-register-frame button.danger:hover,.flow-register-frame .button.danger:hover,
#integrations-page button[name="operation"][value="remove"]:hover,.flow-register-frame button[name="remove_token"]:hover{background:var(--option);color:var(--silk-danger-hover)}
.flow-register-frame :is(input,select,textarea):not([type=checkbox]):not([type=radio]):not([type=range]):not([type=color]):not([type=hidden]):not([type=file]){border-radius:var(--silk-radius)}
.flow-register-frame :is(input,select,textarea):focus-visible{outline:2px solid var(--ink);outline-offset:1px}
/* The same warm-neutral disclosure hierarchy for room and integration cards. */
#integrations-page .integration-group>h2{font-size:1.16rem;margin:0 0 var(--silk-space-3)}
#integrations-page .integration-panel{border-radius:var(--silk-radius);margin-bottom:var(--silk-space-2)!important}
#integrations-page .integration-body{border-radius:var(--silk-radius)}
.flow-register-frame .rc-rooms .rc-room{background:transparent;border:1px solid var(--line);border-radius:var(--silk-radius)}
.flow-register-frame .rc-rooms .rc-room[open]{background:transparent}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room[open]>summary{margin-bottom:var(--silk-space-2)}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room:hover:not([open]){background:var(--option)}
.flow-register-frame .rc-rooms .rc-room-add{background:var(--option-inner);border-color:transparent}
.flow-register-frame .rc-rooms .rc-note{color:var(--muted);opacity:1;font-size:.875rem!important;line-height:1.5}
.flow-register-frame .rc-rooms .silk-room-extra{background:transparent;border:0;border-top:1px solid var(--line);border-radius:var(--silk-radius);padding:4px 0;margin:var(--silk-space-2) 0 0}
.flow-register-frame .rc-rooms .silk-room-extra>summary{font-size:.875rem;line-height:1.4;min-height:30px;padding:5px 0}
.flow-register-frame .rc-rooms .silk-room-extra[open]>summary{margin-bottom:var(--silk-space-2)}
.flow-register-frame .rc-rooms .silk-room-extra form{padding:var(--silk-space-2) 0!important}
.flow-register-frame .rc-rooms .silk-room-extra label{margin:var(--silk-space-2) 0!important}
/* Correct foreground contrast on the warm selected design tile (not its preview). */
.flow-register-frame .design-card:has(input:checked) small{color:var(--muted)}
/* Existing explicit semantic states only; never infer a health state from text. */
.flow-register-frame .health-ok,.flow-register-frame .multi-node-card .health-ok{color:var(--silk-success)}
.flow-register-frame .health-warning,.flow-register-frame .multi-node-card .health-warning{color:var(--silk-warning)}
.flow-register-frame .health-error{color:var(--silk-error)}
.flow-register-frame .status-dot.health-ok{background:var(--silk-success)}
.flow-register-frame .status-dot.health-warning{background:var(--silk-warning);border-color:var(--silk-warning)}
.flow-register-frame .status-dot.health-error{background:var(--silk-error)}
#integrations-page .integration-status[data-positive="1"]{color:var(--silk-success)}
@media(max-width:780px){
 .flow-register-frame .page-content-column>section>h2,.flow-register-frame .page-content-column>section>h3{font-size:1.08rem}
 .flow-register-frame .page-content-column>section{margin-bottom:var(--silk-space-4)}
 .flow-register-frame .rc-rooms .silk-room-extra{padding:var(--silk-space-2)}
}
/* Keep related NFC controls on the same disclosure surfaces and reading axis. */
.flow-register-frame #system-config-form>section>h2{font-size:1.16rem;text-align:left;margin:0 0 var(--silk-space-3)}
.flow-register-frame #system-config-form>section{margin:0 0 var(--silk-space-5);padding:0 0 var(--silk-space-2)}
.flow-register-frame #rooms .rc-rooms .rc-topline h3{font-size:1.16rem}
.flow-register-frame .nfc-master-section .nfc-add{background:transparent;border:0;border-radius:var(--silk-radius);padding:4px 0;margin:var(--silk-space-2) 0 var(--silk-space-3)}
.flow-register-frame .nfc-master-section .nfc-add[open]{background:transparent}
.flow-register-frame .nfc-master-section .nfc-master-row{padding:5px 0;border-bottom:1px solid var(--line)}
.flow-register-frame .nfc-master-section .nfc-master-row:nth-of-type(even){background:transparent}
.flow-register-frame .nfc-master-section .nfc-remove{background:transparent;color:var(--silk-danger);border:1px solid transparent}
.flow-register-frame .nfc-master-section .nfc-remove:hover{background:var(--option);color:var(--silk-danger-hover)}
.flow-register-frame .rc-rooms .rc-nav-remove{color:var(--silk-danger)}
.flow-register-frame .design-card:has(input:checked){color:var(--ink)}
/* Room output mapping: common label/field columns; stack before either becomes cramped. */
.flow-register-frame .rc-rooms :is(.silk-room-music,.silk-room-chime) form>label:has(> input[name^="room_target_"],>select){display:grid!important;grid-template-columns:minmax(0,260px) minmax(0,360px);align-items:center;gap:var(--silk-space-2);max-width:640px}
.flow-register-frame .rc-rooms :is(.silk-room-music,.silk-room-chime) form>label> :is(input:not([type=checkbox]),select){width:100%!important;max-width:100%;font-weight:400}
.flow-register-frame .rc-rooms :is(.silk-room-music,.silk-room-chime) .hint{max-width:78ch}
.flow-register-frame .rc-rooms .rc-delete button.danger{color:var(--silk-danger)}
.flow-register-frame .rc-rooms .rc-delete button.danger:hover{color:var(--silk-danger-hover)}
@media(max-width:780px){
 .flow-register-frame .rc-rooms :is(.silk-room-music,.silk-room-chime) form>label:has(> input[name^="room_target_"],>select){grid-template-columns:minmax(0,1fr);gap:var(--silk-space-1)}
}
/* Interaction feedback reflects the actual discovery response. */
#bw-raumfeld-status[data-state="success"]{color:var(--silk-success)}
#bw-raumfeld-status[data-state="warning"]{color:var(--silk-warning)}
#bw-raumfeld-status[data-state="error"]{color:var(--silk-error)}
.flow-register-frame .silk-audio-details{background:transparent;border:0;padding:0;margin:0;font-size:.76rem;min-width:0}
.flow-register-frame .silk-audio-details summary{cursor:pointer;color:var(--muted);font-weight:400}
.flow-register-frame .silk-audio-details code{display:block;white-space:normal;overflow-wrap:anywhere;max-width:100%}
.flow-register-frame .rc-room-switch-status[data-state="success"]{color:var(--silk-success)}
.flow-register-frame .rc-room-switch-status[data-state="error"]{color:var(--silk-error)}

/* SILK shared surface contract: the FLOW frame is structural, not a button. */
.device-tabs .device-tab,.primary-nav a,.top-actions button{border-radius:var(--silk-radius)}
.curnt-frame-top>.frame-tabs a{border-radius:var(--silk-radius) var(--silk-radius) 0 0}
.flow-register-frame :is(button,a.button):not(.icon-button):not(.module-open):not(.module-configure-button):not(.module-switch){border-radius:var(--silk-radius)}
.flow-register-frame :is(.device-card,.multi-node-card,.module-flow-map>.module-row,.module-flow-step,.design-card,.nfc-master-row){border-radius:var(--silk-radius)}
/* Each top-level settings group uses one reading axis, warm surface and spacing.
   Do not wrap the special E-Ink preview, display canvas or module editor. */
.flow-register-frame .page-content-column>section:not(.bw-settings):not(#integrations-page),
.flow-register-frame .page-content-column>form>section,
.flow-register-frame .page-content-column>#rooms,
.flow-register-frame .page-content-column .core-overview-grid>section,
.flow-register-frame .page-content-column #badgeware-update-slot>section{
 background:transparent;border:0;border-radius:var(--silk-radius);padding:0!important;margin:0 0 16px!important;max-width:none!important;min-width:0;
}
.flow-register-frame .page-content-column :is(section:not(.bw-settings),#rooms)>:is(h2,h3){text-align:left;margin:0 0 12px!important;font-size:1.16rem;line-height:1.3}
.flow-register-frame .page-content-column :is(.access-details,.bw-media-advanced,.bw-dock){border:0;border-radius:var(--silk-radius);background:transparent;padding:0;margin:6px 0}
.flow-register-frame .page-content-column :is(.access-details,.bw-media-advanced,.bw-dock)[open]{background:transparent}
.flow-register-frame .page-content-column .bw-settings .bw-group{background:transparent;border:0!important;border-radius:var(--silk-radius);padding:8px 0!important;margin:0 0 12px!important;min-width:0}
.flow-register-frame .page-content-column .bw-settings .bw-music-top{gap:12px}
.flow-register-frame .page-content-column .bw-settings .bw-music-top>.bw-group{padding:8px 0!important}
.flow-register-frame .page-content-column :is(.bw-source-status,.bw-status,.hint) a{color:var(--ink);text-decoration:underline;text-underline-offset:2px}
.flow-register-frame .page-content-column :is(input:not([type]),input[type=text],input[type=password],input[type=number],input[type=url],input[type=email],select,textarea):not([hidden]){font-family:inherit;font-size:.875rem;font-weight:400;border-radius:var(--silk-radius);line-height:1.35}
.flow-register-frame .page-content-column :is(input:not([type]),input[type=text],input[type=password],input[type=number],input[type=url],input[type=email],select):not([hidden]){min-height:32px;padding:5px 8px}
.flow-register-frame .page-content-column .nfc-master-section .nfc-master-row :is(input,select):not([type=hidden]):not([type=checkbox]){font-size:.875rem!important;font-weight:400!important;min-height:32px!important;padding:4px 7px!important}
.flow-register-frame .page-content-column .nfc-master-section .nfc-master-row:nth-of-type(even){background:transparent}
.flow-register-frame .silk-home-entry{margin:0 0 16px}
.flow-register-frame .silk-home-shortcut{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:0 0 16px}
.flow-register-frame .silk-home-shortcut a{display:flex;align-items:center;gap:10px;min-width:0;min-height:40px;padding:8px 10px;background:var(--option-inner);border:1px solid var(--line);border-radius:var(--silk-radius);color:var(--ink);font-size:.875rem;font-weight:600;text-decoration:none}
.flow-register-frame .silk-home-shortcut a:hover{background:var(--option);border-color:var(--muted)}
.flow-register-frame .silk-home-shortcut a span{min-width:0;overflow-wrap:anywhere;flex:1}
.flow-register-frame .silk-home-shortcut svg{flex:none;width:18px;height:18px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.flow-register-frame .core-overview-grid,.flow-register-frame .core-overview-grid:has(#badgeware-update-slot:empty){max-width:none!important;width:100%;margin:0!important;gap:12px;align-items:start}
.flow-register-frame #core-release-notes{padding:8px 0!important;margin:16px 0!important}
.flow-register-frame #hue-room-ambient{max-width:none!important;width:100%;margin:0!important}
.flow-register-frame #hue-room-ambient details.hue-room{background:transparent!important;border:1px solid var(--line)!important;border-radius:var(--silk-radius);padding:0 12px!important;margin:8px 0!important}
.flow-register-frame #hue-room-ambient details.hue-room[open]{background:transparent!important}
@media(max-width:650px){
 .flow-register-frame .silk-home-shortcut{grid-template-columns:1fr;gap:6px}
 .flow-register-frame .silk-home-shortcut a{min-height:36px;padding:6px 10px}
 .flow-register-frame .page-content-column>section:not(.bw-settings):not(#integrations-page),.flow-register-frame .page-content-column>form>section,.flow-register-frame .page-content-column>#rooms{padding:0!important}
}

/* The remaining full-edition configuration surfaces share the same tokens;
   preview graphics, progress indicators and connected module steps keep their geometry. */
.curnt-frame-top>.frame-app-picker select{border-radius:var(--silk-radius)}
.flow-register-frame>.page-section[data-page="start"],
.flow-register-frame #display-config-form>.page-section:is([data-page="hardware"],[data-page="buttons"]),
.flow-register-frame #display-presentation,
.flow-register-frame #custom-module{background:transparent;border:0;border-radius:var(--silk-radius);padding:0!important;margin:0 0 16px!important}
.flow-register-frame #display-config-form .page-section:is([data-page="hardware"],[data-page="buttons"],[data-page="modules"]) :is(input:not([type]),input[type=text],input[type=password],input[type=number],input[type=url],input[type=email],select,textarea):not([hidden]){font-family:inherit;font-size:.875rem;font-weight:400;border-radius:var(--silk-radius)}
.flow-register-frame .page-content-column #general .grid{align-items:start;gap:12px 16px}
.flow-register-frame .page-content-column #general .grid>label{margin:0;min-width:0}
.flow-register-frame .page-content-column #general .grid+.grid{margin-top:16px}
.flow-register-frame .page-content-column #general .system-runtime-grid>.module-card{align-self:start;margin-top:24px;padding:8px 0}
@media(max-width:650px){.flow-register-frame .page-content-column #general .system-runtime-grid>.module-card{margin-top:0}}

/* SILK compact reading contract. One reading plane, spacing rather than nested paint. */
.flow-register-frame{line-height:1.45}
.flow-register-frame .page-content-column>section:not(.bw-settings):not(#integrations-page)+section,
.flow-register-frame .page-content-column>form>section+section{padding-top:12px!important;border-top:1px solid var(--line)}
.flow-register-frame .page-content-column :is(section:not(.bw-settings),#rooms)>:is(h2,h3){font-size:1.05rem;margin-bottom:8px!important}
.flow-register-frame .page-content-column>section>p{margin-bottom:8px}
.flow-register-frame .page-content-column .hint{font-size:.82rem}
.flow-register-frame .page-content-column label:not(.module-card):not(.rc-tile){font-size:.875rem}
.flow-register-frame .page-content-column :is(.access-details,.bw-media-advanced,.bw-dock,.nfc-add)>summary,
.flow-register-frame .silk-release-disclosure>summary{font-size:.875rem;font-weight:550;line-height:1.35;min-height:30px;padding:5px 0;cursor:pointer;background:transparent}
.flow-register-frame .page-content-column #access .access-details{margin:0;padding:0;background:transparent}
.flow-register-frame #access .access-details>summary{display:flex;align-items:center;justify-content:space-between;gap:8px;list-style:none;flex-wrap:wrap}
.flow-register-frame #access .access-details>summary::-webkit-details-marker{display:none}
.flow-register-frame #access .access-user{font-size:.82rem;font-weight:400;color:var(--muted)}
.flow-register-frame #access .access-action{background:var(--silk-action);color:white;border-radius:var(--silk-radius);padding:6px 10px;font-size:.82rem;font-weight:550;display:inline-flex;align-items:center;gap:8px}
.flow-register-frame #access .access-action::after{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1px 1px 0;transform:rotate(45deg);margin:0 2px 3px}
.flow-register-frame #access details[open] .access-action::after{transform:rotate(225deg);margin-top:5px}
.flow-register-frame #access .access-details[open]>.grid{margin-top:10px}
/* Status words in a list must not inherit the standalone health headline. */
.flow-register-frame .system-list>.system-row{align-items:baseline;gap:6px 12px;font-size:.875rem;line-height:1.4;padding:5px 0;border-bottom:1px solid var(--line);background:transparent}
.flow-register-frame .system-list>.system-row:last-child{border-bottom:0}
.flow-register-frame .start-system-section .system-row:last-child{border-bottom:1px solid var(--line)}
.flow-register-frame .system-row :is(.health-ok,.health-warning,.health-error){font-size:inherit;line-height:inherit;margin:0;font-weight:600}
.flow-register-frame .system-row>b{font-weight:550;min-width:0;overflow-wrap:anywhere}
.flow-register-frame .system-row>span:first-child{color:var(--muted);min-width:0;overflow-wrap:anywhere}
.flow-register-frame .start-system-section h2{font-size:1.05rem;text-align:left;margin:0 0 8px}
.flow-register-frame .start-system-section .system-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 24px;max-width:none;margin:0;width:100%;align-items:stretch}
.flow-register-frame .start-system-section .system-row{grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);min-width:0}
.flow-register-frame .start-system-section .system-row .federation-value{display:flex;flex-wrap:wrap;gap:3px 8px;align-items:baseline;min-width:0}
.flow-register-frame .start-system-section .federation-retry{min-height:0;margin:0;padding:0;line-height:inherit;font-size:.8rem}
.flow-register-frame .start-health-section .health-ok,.flow-register-frame .start-health-section .health-warning,.flow-register-frame .start-health-section .health-error{font-size:1rem;margin:4px 0 8px}
.flow-register-frame .core-overview-grid,.flow-register-frame .core-overview-grid:has(#badgeware-update-slot:empty){grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:0 0 16px!important;align-items:start}
.flow-register-frame .core-overview-grid:has(#badgeware-update-slot:empty){grid-template-columns:1fr}
.flow-register-frame .core-overview-grid>section#core-status,.flow-register-frame .core-overview-grid #badgeware-update-slot>section{padding:12px!important;margin:0!important;border:1px solid var(--line)!important;background:transparent;border-radius:var(--silk-radius);min-width:0}
.flow-register-frame .core-overview-grid #core-status .system-row{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);padding:5px 0}
.flow-register-frame .core-overview-grid #core-status h2,.flow-register-frame .core-overview-grid #badgeware-update-slot h2{font-size:1.05rem!important;text-align:left;margin:0 0 8px!important}
.flow-register-frame .silk-release-disclosure{border:0;border-top:1px solid var(--line);margin:0;padding:6px 0;background:transparent}
.flow-register-frame .silk-release-disclosure>summary{font-size:1.05rem;font-weight:600}
.flow-register-frame .silk-release-disclosure .patchnotes{max-width:none;margin:8px 0;font-size:.85rem}
/* Disclosure rows use a single quiet surface and a consistent text scale. */
#integrations-page .integration-panel,#integrations-page .integration-panel[open]{background:transparent;border:1px solid var(--line)!important;padding:0!important}
#integrations-page .integration-panel>summary{font-size:.875rem;font-weight:550;min-height:32px;padding:7px 10px!important}
#integrations-page .integration-panel>summary:hover{background:var(--option-inner)}
#integrations-page .integration-body,#integrations-page .integration-body details{background:transparent!important}
.flow-register-frame .rc-rooms .silk-room-extra>summary{font-weight:550;min-height:30px;padding:5px 0}
.flow-register-frame .nfc-master-section .nfc-latest{border:0;border-bottom:1px solid var(--line);background:transparent;padding:4px 0;margin:6px 0 8px}
.flow-register-frame .nfc-master-section .nfc-retention-form .nfc-add{background:transparent;padding:0;margin:4px 0 8px}
.flow-register-frame .nfc-master-section .nfc-retention-form label{font-size:.82rem;font-weight:400}
.flow-register-frame .nfc-master-section .nfc-retention-form .hint{margin:6px 0;font-size:.8rem}
.flow-register-frame .nfc-master-section .nfc-save{margin-top:8px!important}
@media(max-width:820px){.flow-register-frame .start-system-section .system-list,.flow-register-frame .core-overview-grid{grid-template-columns:1fr}}
"""

SELECTION_CSS = r"""
/* rc28: compact native selection rows; no nested panels. */
.silk-selection-item{display:flex!important;align-items:center;justify-content:space-between;gap:12px;min-height:32px;padding:4px 8px!important;margin:0!important;font-size:14px!important;font-weight:400!important;line-height:1.35!important;min-width:0;cursor:pointer}
.silk-selection-item>span:first-child{min-width:0;overflow-wrap:anywhere;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.silk-selection-item input[type=checkbox]{width:15px!important;height:15px!important;min-width:15px!important;min-height:15px!important;flex:0 0 15px!important;margin:0!important;padding:0!important;accent-color:var(--ink,#0c0c0b)}
.silk-selection-item:has(input):hover{background:var(--option-inner,#eeeee8);border-radius:3px}
.silk-access-list,.silk-target-details,.silk-section-actions,.silk-access-note{width:100%;max-width:570px;min-width:0}
.silk-access-heading{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:3px 8px;color:var(--muted,#66665f);font-size:12px;border-bottom:1px solid var(--line,#cfcfc6)}
.silk-access-entry{border-bottom:1px solid var(--line,#cfcfc6)}
.silk-access-entry:last-child{border-bottom:0}
.silk-default-room{font-size:12px;color:var(--muted,#66665f);font-weight:400;white-space:normal}
.silk-default-room[hidden]{display:none!important}
.bw-settings .silk-access-note{margin:4px 0 8px!important}
.bw-settings details.silk-target-details{background:transparent!important;border:0!important;padding:0!important;margin:6px 0!important}
.bw-settings .silk-target-details>summary{font-size:13px;font-weight:400!important;color:var(--muted,#66665f);padding:5px 0;cursor:pointer}
.silk-target-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:8px;padding:5px 0;font-size:12px;overflow-wrap:anywhere;border-bottom:1px solid var(--line,#cfcfc6)}
.silk-section-actions{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin:8px 0 0;font-size:13px}
.silk-section-actions>button:last-child{margin-left:auto!important}
.silk-section-actions a,.silk-target-row a,.bw-source-status a{color:var(--ink,#0c0c0b);text-underline-offset:2px}
.bw-settings .bw-media-choices.silk-selection-grid{grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:2px 12px;max-width:760px}
.bw-settings .silk-selection-grid .silk-selection-item{border-bottom:1px solid var(--line,#cfcfc6)}
.silk-fixed-check{font-size:14px;color:var(--muted,#66665f);font-weight:400}
@media(max-width:480px){.silk-access-heading{font-size:11px}.silk-selection-item{min-height:36px}.silk-selection-item>span:first-child{gap:4px}.silk-target-row{grid-template-columns:1fr;gap:2px}.silk-section-actions{font-size:12px}}
"""
SURFACE_CSS += SELECTION_CSS

SURFACE_CSS += r"""
/* Explicit room output selection: labels and controls share an axis. */
.flow-register-frame .rc-rooms .silk-room-music form>label.silk-output-row{display:grid!important;grid-template-columns:minmax(0,170px) minmax(0,1fr);align-items:center;gap:12px;max-width:570px;margin:4px 0!important;font-size:13px;font-weight:400}
.flow-register-frame .rc-rooms .silk-room-music .silk-output-row select{min-width:0;width:100%!important;margin:0!important}
.flow-register-frame .rc-rooms .silk-room-music .silk-output-status{font-size:12px;color:var(--muted);max-width:570px;margin:3px 0 6px;padding-left:182px;overflow-wrap:anywhere}
@media(max-width:600px){.flow-register-frame .rc-rooms .silk-room-music form>label.silk-output-row{grid-template-columns:1fr;gap:3px}.flow-register-frame .rc-rooms .silk-room-music .silk-output-status{padding-left:0}}
"""

SURFACE_CSS += r"""
/* SILK: operational information, forms and disclosures are distinct component roles. */
.flow-register-frame .silk-discovery{margin:0 0 16px;padding:0 0 10px;border-bottom:1px solid var(--line);max-width:100%}
.flow-register-frame .silk-discovery h2{text-align:left;font-size:1.04rem;margin:0 0 8px}
.silk-discovery-row{display:grid;grid-template-columns:20px minmax(0,1fr) auto;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid var(--line);font-size:13px}
.silk-discovery-row strong{display:block;font-weight:550;overflow-wrap:anywhere}.silk-discovery-row small{display:block;font-size:12px;color:var(--muted);overflow-wrap:anywhere}.silk-discovery-row a{color:var(--ink);font-size:12px;text-underline-offset:2px}.silk-discovery-warning{color:var(--silk-warning);font-weight:750}.silk-discovery-found{color:var(--silk-success);font-weight:750}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room>summary{font-size:15px!important;font-weight:650!important;padding:8px 10px!important;min-height:34px!important;background:transparent!important}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room[open]>summary{border-bottom:1px solid var(--line);margin:0 0 6px!important}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room .silk-room-extra{margin:0 0 0 12px!important;border-top:0;border-bottom:1px solid var(--line);padding:0!important}
.flow-register-frame .rc-rooms .rc-room-shell>.rc-room .silk-room-extra>summary{font-size:13px!important;font-weight:500!important;min-height:30px!important;padding:5px 0!important}
.flow-register-frame .rc-rooms .silk-room-extra[open]>summary{color:var(--ink);margin-bottom:5px!important}.flow-register-frame .rc-rooms .silk-room-extra form{padding:3px 0 8px!important}
.flow-register-frame .rc-rooms .silk-room-music form>label.silk-output-row{font-size:13px!important;font-weight:400!important}
.flow-register-frame .raumfeld-results .raumfeld-device{display:grid!important;grid-template-columns:minmax(0,1fr) minmax(110px,.55fr) minmax(100px,.65fr);align-items:start;gap:8px;padding:7px 8px!important;margin:0!important;background:transparent!important;border-bottom:1px solid var(--line)}
.flow-register-frame .raumfeld-results .raumfeld-device>strong{font-size:13px;font-weight:550;overflow-wrap:anywhere}.flow-register-frame .raumfeld-results .raumfeld-device>.hint{font-size:12px;margin:0!important}.flow-register-frame .raumfeld-results .silk-audio-details{grid-column:3;padding:0!important;margin:0!important}.flow-register-frame .raumfeld-results .silk-audio-details[open]{grid-column:1/-1}.flow-register-frame .raumfeld-results .silk-audio-details summary{font-size:12px!important;font-weight:400!important;padding:0!important;min-height:0!important}
.bw-settings .bw-media-choices.silk-selection-grid{grid-template-columns:repeat(2,minmax(0,1fr));max-width:570px;gap:0 12px}.bw-settings .silk-selection-grid .silk-selection-item{padding-left:0!important;border-bottom:0;min-height:28px}.bw-settings .bw-source-status{max-width:570px;margin:4px 0}.bw-settings .bw-related-settings{padding-top:8px;border-top:1px solid var(--line)}
@media(max-width:600px){.flow-register-frame .rc-rooms .rc-room-shell>.rc-room .silk-room-extra{margin-left:7px!important}.flow-register-frame .raumfeld-results .raumfeld-device{grid-template-columns:minmax(0,1fr) auto}.flow-register-frame .raumfeld-results .silk-audio-details{grid-column:1/-1}.bw-settings .bw-media-choices.silk-selection-grid{grid-template-columns:1fr}}

/* SILK: everyday configuration is read as a list, not a gallery of cards. */
html.curnt-flow-ui .module-flow-map{display:block;margin:10px 0 20px}
html.curnt-flow-ui .module-flow-map>.module-group-heading{justify-content:flex-start;text-align:left;margin:16px 0 6px}
html.curnt-flow-ui .module-flow-map>.module-group-heading::before{display:none}
html.curnt-flow-ui .module-flow-map>.module-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto;grid-template-rows:auto;gap:8px 18px;min-height:54px;padding:8px 12px;margin:2px 0;align-items:center}
html.curnt-flow-ui .module-flow-map>.module-row .module-open{grid-column:1;grid-row:1;align-self:center;padding:2px 0}
html.curnt-flow-ui .module-flow-map>.module-row .module-row-actions{grid-column:2;grid-row:1;align-self:center}
html.curnt-flow-ui .module-flow-map>.module-row .module-switch{grid-column:3;grid-row:1;align-self:center}
html.curnt-flow-ui .module-flow-map>.module-row:nth-of-type(even){background:var(--option)}
html.curnt-flow-ui .module-flow-map>.module-row .module-copy small{font-size:.77rem;line-height:1.35}
@media(max-width:600px){html.curnt-flow-ui .module-flow-map>.module-row{grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto auto;gap:4px 10px;padding:8px 9px}html.curnt-flow-ui .module-flow-map>.module-row .module-open{grid-row:1/3;grid-column:1}html.curnt-flow-ui .module-flow-map>.module-row .module-switch{grid-column:2;grid-row:1;justify-self:end}html.curnt-flow-ui .module-flow-map>.module-row .module-row-actions{grid-column:2;grid-row:2;justify-self:end}}
#logical-speakers .silk-logical-device{padding:0;margin:3px 0}
#general .system-locale-grid,#general .system-runtime-grid{margin-top:8px}
.silk-speaker-page>h2{text-align:left;margin-bottom:8px}
.silk-speaker-page .speaker-toolbar form{margin:0;padding:0}
.silk-new-remote{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}
.silk-new-remote>label:first-child{max-width:220px}
.silk-new-remote>label:nth-child(2){max-width:340px}

/* Real buttons and link-buttons share legible foregrounds in all states. */
.flow-register-frame a.button:not(.danger),.flow-register-frame a.button:not(.danger):link,.flow-register-frame a.button:not(.danger):visited{color:#fff;background:var(--ink);font-weight:550}
.flow-register-frame a.button.secondary:not(.danger),.flow-register-frame a.button.secondary:not(.danger):link,.flow-register-frame a.button.secondary:not(.danger):visited{background:var(--silk-action);color:#fff}
.flow-register-frame a.button:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.flow-register-frame input[type=file]{font:inherit;font-size:.82rem;max-width:100%;padding:7px;border-radius:var(--silk-radius);background:var(--paper)}
.flow-register-frame input[type=file]::file-selector-button{font:inherit;color:var(--ink);background:var(--option);border:1px solid var(--line);border-radius:var(--silk-radius);padding:7px 10px;margin-right:8px;cursor:pointer}
.silk-power-policy-form{display:grid;gap:6px;margin:12px 0}
.silk-power-policy-form .silk-discovery-row{grid-template-columns:20px minmax(0,1fr) auto}
.silk-power-policy-form>button{justify-self:start}

.silk-power-device-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 12px;max-height:260px;overflow:auto}
.silk-power-device-list label{display:flex;align-items:center;gap:8px;min-height:36px;font-size:.82rem;margin:0}
@media(max-width:600px){.silk-power-device-list{grid-template-columns:1fr}}
"""
