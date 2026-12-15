"""Shared warm neutral surface hierarchy; keep controls and navigation affordances."""
SURFACE_CSS = r"""
:root{--option:#E2E2DB;--option-open:#DDDDD5;--option-inner:#EEEEE8;--option-action:#D0D0C7;--option-hover:#D6D6CD}
.flow-register-frame section{border-top:0}
.flow-register-frame .system-list>.system-row,.flow-register-frame .module-card,.flow-register-frame .direction-card{border:0}
.flow-register-frame .system-list>.system-row{padding:9px 10px}
.flow-register-frame .system-list>.system-row:nth-child(even){background:var(--option-inner)}
.flow-register-frame .system-list>.system-row:hover{background:var(--option)}
.flow-register-frame .device-card,.flow-register-frame .multi-node-card,.flow-register-frame .module-flow-map>.module-row,.flow-register-frame .module-flow-step{border:0;background:var(--option-inner)}
.flow-register-frame .design-card{border-color:transparent;background:var(--option-inner)}
.flow-register-frame .design-card:has(input:checked){background:var(--option-open);outline:1px solid var(--muted)}
.flow-register-frame .module-config>details:not(.entity-suggestions):not(.entity-suggestions-more){border:0;background:var(--option-inner);padding:0 10px}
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
"""
