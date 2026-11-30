"""Shared navigation contract for adaptive per-device landing pages."""
from __future__ import annotations
import re
import urllib.parse
from pathlib import Path
from curnt.device_start_preferences import PAGES, DEFAULT_PAGE, landing, load


def preference_path(config_path: Path) -> Path:
    return config_path.parent / 'device_start_preferences.json'


def available_from_html(document: str) -> set[str]:
    """Use the actual rendered navigation; never invent capability-dependent tabs."""
    match = re.search(r'<nav class="primary-nav"[^>]*>(.*?)</nav>', document, re.S)
    if not match:
        return set()
    result = set()
    for href in re.findall(r'\bhref="([^"]+)"', match.group(1)):
        parsed = urllib.parse.urlparse(href)
        if parsed.path == '/diagnostics':
            result.add('diagnostics')
        elif parsed.path == '/':
            page = urllib.parse.parse_qs(parsed.query).get('page', [''])[0]
            if page in PAGES:
                result.add(page)
    # Diagnostics is a child of the System tab. Its link is rendered only
    # while System is active, but it remains reachable from any device page.
    # Derive it only when this device actually exposes the System tab.
    if 'system' in result:
        result.add('diagnostics')
    return result


def destination(device_id: str, page: str) -> str:
    device = urllib.parse.quote(device_id, safe='')
    if page == 'diagnostics':
        return f'/diagnostics?device={device}'
    return f'/?page={urllib.parse.quote(page, safe="")}&device={device}'


def selected_destination(path: Path, device_id: str, available: set[str]) -> str:
    return destination(device_id, landing(load(path), device_id, available, DEFAULT_PAGE))


def settings_html(path: Path, device_id: str, available: set[str], csrf_token: str) -> str:
    """Independent device-page form; never mutates the display configuration."""
    import html
    data = load(path)['devices'].get(device_id, {})
    mode = data.get('mode', 'auto')
    fixed = data.get('fixed', DEFAULT_PAGE)
    labels = {'start': 'Overview', 'display': 'Anzeige', 'modules': 'Inhalt', 'buttons': 'Bedienung',
              'apps': 'Apps', 'device': 'Gerät', 'system': 'System', 'diagnostics': 'Diagnose'}
    options = ''.join(f'<option value="{page}"{" selected" if page == fixed else ""}>{labels[page]}</option>'
                      for page in sorted(_allowed(available)))
    return (f'<section id="device-start-preferences" class="page-section page-active" data-page="device">'
            '<h2>Startseite dieses CURNT</h2>'
            '<p class="hint">Automatisch: Die am häufigsten bewusst gewählte Unterseite wird zur Startseite. '
            'Speichern, Neuladen und automatisches Öffnen zählen nicht als Auswahl.</p>'
            '<form method="post" action="/device-nav/configure">'
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="device" value="{html.escape(device_id, quote=True)}">'
            '<label>Startseitenmodus<select name="mode" id="device-start-mode">'
            f'<option value="auto"{" selected" if mode == "auto" else ""}>Automatisch</option>'
            f'<option value="fixed"{" selected" if mode == "fixed" else ""}>Feste Startseite</option>'
            '</select></label>'
            f'<label id="device-start-fixed-label"{" hidden" if mode == "auto" else ""}>Feste Startseite<select name="fixed" id="device-start-fixed">'
            f'{options}</select></label><button type="submit">Startseite speichern</button></form>'
            '<script>(function(){const mode=document.getElementById("device-start-mode");'
            'const label=document.getElementById("device-start-fixed-label");'
            'if(!mode||!label)return;function sync(){label.hidden=mode.value!=="fixed";}'
            'mode.addEventListener("change",sync);sync();})();</script></section>')


def _allowed(available: set[str]) -> set[str]:
    return PAGES.intersection(available)
