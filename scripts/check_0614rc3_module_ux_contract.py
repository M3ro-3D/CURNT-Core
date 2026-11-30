#!/usr/bin/env python3
from pathlib import Path
root=Path(__file__).resolve().parents[1]
view=(root/'curnt/web_setup_view_impl.py').read_text()
i18n=(root/'curnt/web_i18n.py').read_text()
for needle in ('<summary>Verhalten</summary>','Modul anzeigen, wenn …','Bedingungen erfüllen','<option value="and">Alle</option>','<option value="or">Mindestens eine</option>'):
    assert needle in view, needle
# Persistence contract remains the existing condition/foreground fields.
for needle in ('module_auto_foreground_present_','module_auto_foreground_','data-condition-logic','data-condition-operator','data-condition-value'):
    assert needle in view, needle
for needle in ('"Verhalten": "Behavior"','"Modul anzeigen, wenn …": "Show module when …"','"Alle": "All"','"Mindestens eine": "At least one"'):
    assert needle in i18n, needle
print('0.6.14rc3 module UX contract: OK')
