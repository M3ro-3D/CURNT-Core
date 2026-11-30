#!/usr/bin/env python3
from curnt.web_i18n import message, translate_html
pairs = {
    'Änderungen gespeichert.': 'Changes saved.',
    'Das ausgewählte CURNT ist nicht erreichbar.': 'The selected CURNT is not reachable.',
    'Fehlermeldung schließen': 'Close error message',
    'Neustart für J.A.R.V.I.S. wurde angefordert. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar.': 'Restart requested for J.A.R.V.I.S.. The device will be temporarily unavailable while restarting.',
    'Wartungsmodus für Romeo vorgemerkt – wird beim nächsten Aufwachen aktiviert.': 'Maintenance mode queued for Romeo – it will be enabled on the next wake.',
}
for source, expected in pairs.items():
    got = message(source, 'en')
    assert got == expected, (source, got, expected)
html = '<html lang="de"><body><button aria-label="Fehlermeldung schließen" title="Schließen">Änderungen gespeichert.</button></body></html>'
out = translate_html(html, 'en')
assert 'lang="en"' in out
assert 'aria-label="Close error message"' in out
assert 'title="Close"' in out
assert '>Changes saved.<' in out
print('0.6.14rc2 i18n contract: OK')
