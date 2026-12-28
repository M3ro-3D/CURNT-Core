"""Bundled Core release history: explicit stable entries, no online requests.

At publication, prepend the approved stable entry (version, ISO date, DE/EN
bullet tuples) to HISTORY and keep the latest five. Never enter an RC here.
"""
from datetime import date
import html
import re

# Starts with the first published 0.7.5 stable release, not older releases.
HISTORY = (('0.8.3',
  '2026-12-28',
  ('RACK und VELVET: integrierte Designs für Presto, Tufty und Web Remote. VELVET mit wählbarer LED-Farbe; '
   'Presto mit überarbeiteten Player-, Raum-, Drucker- und Timer-Ansichten.',
   'MUSIC: direkte Rückmeldung im Player bei neuen Wiedergabeanforderungen, bis der passende Wiedergabestatus '
   'bestätigt ist.',
   'Spotify Connect: optionale separate Streaming-Freigabe pro Konto zur lokalen Reaktivierung geeigneter '
   'bekannter Raumfeld-/Teufel-Einzelraumgeräte.',
   'Zuhause-Diagnose: zeitweise nicht verfügbare Geräte unabhängig vom Gerätetyp konfigurierbar; echte '
   'Störungen bleiben sichtbar.',
   'CURNT.AV bleibt experimentell. Android 0.1.2 bleibt privat, nicht öffentlich veröffentlicht. '
   'Nicht-Raumfeld-Multiroom weiterhin an realer Hardware ungetestet.'),
  ('RACK and VELVET: built-in designs for Presto, Tufty and Web Remote. Selectable VELVET LED colour; refined '
   'Presto player, room, printer and timer layouts.',
   'MUSIC: immediate pending-player feedback for new playback requests until the matching playback status is '
   'confirmed.',
   'Spotify Connect: optional separate streaming grant per account to locally reactivate eligible known '
   'Raumfeld/Teufel single-room devices.',
   'Home diagnostics: configurable temporarily unavailable devices regardless of type; genuine incidents '
   'remain visible.',
   'CURNT.AV remains experimental. Android 0.1.2 remains private, not publicly released. Non-Raumfeld '
   'multiroom remains untested on physical hardware.')),
 ('0.8.2ht2',
  '2026-12-22',
  ('Raumfeld: periodische Aktualisierung mit vollständigem Zonenstatus statt bedingtem Long-Poll; Lautsprecher '
   'bleiben bei vorübergehend unklarem Status sichtbar.',
   'Spotify-Hörspielserien: tolerantere, weiterhin bestätigte Erkennung des natürlichen Folgenendes und '
   'Diagnose der Abschlussentscheidung.',
   'Android 0.1.1ht1 (privat): sichtbare Lautsprecherliste wird zuverlässig aktualisiert.'),
  ('Raumfeld: periodic updates use full zone snapshots instead of conditional long polling; speakers remain '
   'visible when their status is temporarily uncertain.',
   'Spotify audio drama series: improved, still confirmed natural episode-end detection and diagnostic '
   'logging.',
   'Android 0.1.1ht1 (private): refresh the actually displayed speaker list.')),
 ('0.8.2ht1',
  '2026-12-22',
  ('Lokale Diensterkennung: mDNS-Browser werden nach jedem Scan beendet.',
   'Raumfeld: inaktive Spotify-Gruppen werden anhand des echten Wiedergabestatus erkannt; laufende und '
   'unbestätigte Wiedergaben bleiben geschützt.',
   'Unabhängige Spotify-Wiedergabe in einem anderen Raum wird bei laufender Wiedergabe abgelehnt.'),
  ('Local discovery: mDNS browsers are stopped after each scan.',
   'Raumfeld: idle Spotify groups are identified via verified transport status; playing and unknown sessions '
   'remain protected.',
   'Independent Spotify playback in another room is rejected while playback is running.')),
 ('0.8.2',
  '2026-12-21',
  ('CURNT.AV (experimentell): Aktivitäten mit Start-/Endsequenzen, Home Assistant und IR-Bridge als Vorschau.',
   'Music: verbessertes Raumfeld-Multiroom, Einzelraumwechsel, Lautsprechermenü und Sleep-Timer. Alle anderen '
   'Multiroom-Systeme an realer Hardware ungetestet.',
   'SILK: zentrale Geräteverwaltung, App-Matrix und globale Einstellungssuche. Zuhause-Diagnose und '
   'Hue-Coverlicht in ROOM.',
   'Sofortige Bedienrückmeldung, Spotify-Limit-Hinweise und verbesserte Serienfortsetzung. Android 0.1.1 nicht '
   'öffentlich veröffentlicht.'),
  ('CURNT.AV (experimental): activities, start/stop sequences, Home Assistant and IR bridge preview.',
   'Music: improved Raumfeld multiroom, single-room switching, speaker menu and sleep timer. All other '
   'multiroom systems untested on physical hardware.',
   'SILK: central device management, app matrix and global settings search. Home diagnostics and Hue artwork '
   'lighting in ROOM.',
   'Immediate action feedback, Spotify rate-limit hints and improved series resume. Android 0.1.1 not publicly '
   'released.')),
 ('0.8.1',
  '2026-12-18',
  ('SILK: zentrale Verwaltung über Mein Zuhause, Raumkonfiguration, Geräte und Integrationen; konsistente '
   'Web-Oberflächen.',
   'Web Remote für Desktop und Smartphone mit eigenen Zugangsdaten, Raumfreigaben und Music, Room, Timer und '
   'Print.',
   'Logische Lautsprecher, lokale Diensterkennung, native Radioquellen und optional Music Assistant; '
   'DLNA-Einschaltautomatik.',
   'Spotify: Lesezeichen, Hörspiel-Serien, Sleep-Timer und Radiofunde; kontoabhängige Freigaben.',
   'Aktionen mit optischer Rückmeldung; Presto und Tufty zeigen eine Sanduhr, Presto ein neues Konturherz. '
   'Android 0.1.0 nicht öffentlich veröffentlicht.'),
  ('SILK: central My Home management, room configuration, devices and integrations; consistent web UI.',
   'Desktop and mobile Web Remote with separate credentials, room permissions and Music, Room, Timer and '
   'Print.',
   'Logical speakers, local discovery, native radio and optional Music Assistant; DLNA power-on automation.',
   'Spotify bookmarks, audio drama series, sleep timer and radio discoveries with account-specific '
   'permissions.',
   'Visual action feedback; Presto and Tufty show an hourglass, Presto a redrawn outline heart. Android 0.1.0 '
   'not publicly released.')))
DRAFT = ("0.7.5", (
    "Tufty übernimmt die Sprache des Masters und behält sie auch offline und nach Neustarts.",
    "Die Übersicht zeigt die letzten fünf Stable-Releases.",
    "Optionaler automatischer Tiefschlaf bei Inaktivität; USB-Strom und aktive Dienste verhindern ihn.",
), (
    "Tufty follows the master language and retains it offline and after restarts.",
    "Overview shows the last five stable releases.",
    "Optional automatic deep sleep after inactivity; USB power and active services prevent it.",
))


def _version_key(version):
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:(?:hf|ht)[0-9]+)?", version):
        raise ValueError("Core history accepts stable versions only")
    base, _, hotfix = version.replace('ht','hf').partition('hf')
    return (*map(int, base.split('.')), int(hotfix or 0))


def latest(history=None):
    entries = HISTORY if history is None else history
    return sorted(entries, key=lambda row: _version_key(row[0]), reverse=True)[:5]


def validate_history(version):
    seen = set()
    if len(HISTORY) > 5:
        raise ValueError("Retain only the last five Core stable releases")
    for tag, published, de, en in HISTORY:
        if _version_key(tag) < (0, 7, 5, 0) or tag in seen:
            raise ValueError("Invalid or duplicate Core release history entry")
        seen.add(tag)
        date.fromisoformat(published)
        if not de or not en or not all(isinstance(line, str) and line.strip() for line in (*de, *en)):
            raise ValueError("Core release notes need German and English text")
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:(?:hf|ht)[0-9]+)?", version) and _version_key(version) >= (0, 7, 5, 0):
        if not HISTORY or latest()[0][0] != version:
            raise ValueError("Add the current approved stable Core release notes before packaging")


def render(language, version, history=None):
    en = language == 'en'
    esc = html.escape
    entries = latest(history)
    title = 'Release notes' if en else 'Versionshinweise'
    out = ['<section id="core-release-notes"><details class="silk-release-disclosure"><summary>'+title+'</summary>']
    if not entries:
        out.append('<p class="hint">'+('Stable release history starts with 0.7.5.' if en else 'Die Stable-Historie beginnt mit 0.7.5.')+'</p>')
    # The candidate preview is clearly separate from the published history,
    # has no invented publication date and does not count towards five releases.
    if not entries and version.startswith(DRAFT[0]+'rc'):
        out.append('<div data-release-preview="true"><h3>'+esc(DRAFT[0])+(' · Preview (not released)' if en else ' · Vorschau (noch nicht veröffentlicht)')+'</h3><ul class="patchnotes">'+''.join('<li>'+esc(line)+'</li>' for line in DRAFT[2 if en else 1])+'</ul></div>')
    for tag, published, de, eng in entries:
        day = date.fromisoformat(published)
        label = day.isoformat() if en else day.strftime('%d.%m.%Y')
        out.append('<div data-stable-release="'+esc(tag, quote=True)+'"><h3>'+esc(tag)+' · <small>'+esc(label)+'</small></h3><ul class="patchnotes">'+''.join('<li>'+esc(line)+'</li>' for line in (eng if en else de))+'</ul></div>')
    return ''.join(out)+'</details></section>'
