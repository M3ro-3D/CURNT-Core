from curnt.web_i18n import message, translate_html

checks = {
    'Display-Vorschau': 'Display preview',
    'Das Passwort muss mindestens 10 Zeichen lang sein.': 'The password must be at least 10 characters long.',
    'Home Assistant verbunden. 42 Entitäten erkannt.': 'Home Assistant connected. 42 entities detected.',
    'Updateprüfung fehlgeschlagen: timeout': 'Update check failed: timeout',
    'Vorschau für Wetter wurde gerendert.': 'Preview for Wetter was rendered.',
}
for source, expected in checks.items():
    got = message(source, 'en')
    assert got == expected, (source, got, expected)
html = translate_html('<html lang="de"><body><button title="Schließen">Display-Vorschau</button></body></html>', 'en')
assert 'lang="en"' in html
assert 'title="Close"' in html
assert '>Display preview<' in html
print('0.6.14rc8 final i18n contract: OK')
