from pathlib import Path
p=Path(__file__).resolve().parents[1]/'curnt'/'web_setup_view_impl.py'
s=p.read_text(encoding='utf-8')
checks={
 'chat inherit summary': 'data-mesh-inherited-summary' in s,
 'chat override container': 'data-mesh-send-fields' in s,
 'inherit hides override': 'fields.hidden=box.checked' in s and 'summary.hidden=!box.checked' in s,
 'compact apply': '>Übernehmen</button>' in s,
 'lighting enabled immediate': 'details.hidden=!enabled' in s,
 'peak hides duration immediate': "el.hidden=peak" in s,
 'peak/pulse hint switch': 'ph.hidden=!peak' in s and 'uh.hidden=peak' in s,
 'global options remains': 'data-mesh-global-options>Optionen</button>' in s,
}
failed=[k for k,v in checks.items() if not v]
for k,v in checks.items(): print(('OK   ' if v else 'FAIL ')+k)
raise SystemExit(1 if failed else 0)
