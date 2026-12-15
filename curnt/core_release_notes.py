"""Bundled Core release history: explicit stable entries, no online requests.

At publication, prepend the approved stable entry (version, ISO date, DE/EN
bullet tuples) to HISTORY and keep the latest five. Never enter an RC here.
"""
from datetime import date
import html
import re

# Starts with the first published 0.7.5 stable release, not older releases.
HISTORY = (('0.7.9',
  '2026-12-15',
  ('Internetradio mit Radio Browser und optionalen nativen Raumfeld-/TuneIn-Favoriten; globale Senderliste und '
   'Audioausgabe über kompatible Raumfeld- oder HA-Mediaplayer. Spotify bleibt Standard.',
   'Optionale Albumcover-Suche mit zwei Datenquellen, Senderlogo-Fallback und begrenzten Wiederholungsversuchen; '
   'raumbezogene Music-Entities.',
   'Presto: schnellere Radiometadaten, zuverlässigere Wiedergabebestätigung und quellenabhängige Live-Anzeige.',
   'Webinterface: thematisch gegliederte Integrationen mit Status, kompakte Listen, Flächenhierarchie und kleinere '
   'Aktionsbuttons.'),
  ('Internet radio with Radio Browser and optional native Raumfeld/TuneIn favourites; global station list and '
   'compatible Raumfeld or HA media player output. Spotify remains the default.',
   'Optional album artwork lookup with two providers, station-logo fallback and bounded retries; room-based Music '
   'entities.',
   'Presto: faster radio metadata, improved playback confirmation and source-aware live label.',
   'Web interface: grouped integrations with status, compact lists, neutral surface hierarchy and smaller action '
   'buttons.')),
 ('0.7.8hf1',
  '2026-12-14',
  ('Tufty: Kantenglättung und Schrifteinbindung im Updater korrigiert; Room-Kacheln erhalten ausreichend Platz für '
   'Unterlängen.',
   'Stable-Hotfix-Versionen werden in der Updateprüfung erkannt. Für den Updater ist einmalig USB nötig.'),
  ('Tufty: explicit anti-aliasing and consistent font loading in the updater; Room tiles reserve space for descenders.',
   'Stable hotfix versions are recognized by update checks. The updater itself requires a one-time USB replacement.')),
 ('0.7.8',
  '2026-12-14',
  ('Tufty: neu konvertierte Sora-Medium-Schrift und korrigierter USB-Installationspfad bei unverändertem '
   'OTA-Protokoll.',
   'Geräteupdates automatisch verfügbar; Tufty-OTA mit USB oder gemessenem Akkustand über 50 %.',
   'Presto: Room-Kacheln mit direkten Schaltern und horizontaler Seitennavigation, getrennte Raumwahl und '
   'Timer-Audioausgabe, verbesserte Music-Bedienung.',
   'Presto: Rückkehr zum Hauptmenü nach bestätigter Inaktivität; native Full-Cover-Ambientbeleuchtung. Kompaktere '
   'Weboberfläche und gerätespezifische Hilfe.',
   'Raumfeld: aktive Wiedergabe von pausierten Sitzungen unterscheiden, veraltete Renderer-Adressen neu ermitteln.'),
  ('Tufty: regenerated Sora Medium and corrected USB installation path with unchanged OTA protocol.',
   'Automatic device update provisioning; Tufty OTA with USB or verified battery above 50%.',
   'Presto: Room tiles with direct switches and horizontal paging, independent room selectors and timer audio output, '
   'improved Music controls.',
   'Presto: return to home after confirmed inactivity; native Full-Cover ambient lighting. More compact web UI and '
   'device-specific help.',
   'Raumfeld: distinguish active playback from paused sessions and rediscover stale renderer addresses.')),
 ('0.7.7',
  '2026-12-13',
  ('Presto: Touch-Fernbedienung mit Music, Room, Print und Timer, Orbital-Menü, überarbeiteter Darstellung und '
   'Full-Cover als Standard; gespeicherte Layouts bleiben erhalten.',
   'Music Remote: optionale Raumfeld-Multiroom-Erkennung und experimentelles Beitreten/Verlassen von Wiedergaben auf '
   'Tufty und Presto.',
   'Tufty: experimentelle App-Updates über WLAN mit einmaligem USB-Bootstrap; erster vollständiger OTA-Test '
   'erfolgreich.',
   'Hue Room Ambient mit Coverfarben und kompakterer Konfiguration; zahlreiche UI-, Sprach- und '
   'Bedienungsverbesserungen.'),
  ('Presto: touch remote with Music, Room, Print and Timer, orbital menu, refined layouts and Full-Cover by default; '
   'saved layouts are preserved.',
   'Music Remote: optional Raumfeld multiroom recognition and experimental join/leave playback on Tufty and Presto.',
   'Tufty: experimental Wi-Fi application updates after a one-time USB bootstrap; first complete OTA test successful.',
   'Hue Room Ambient with cover colours and more compact configuration; numerous UI, localization and usability '
   'improvements.')),
 ('0.7.6',
  '2026-12-05',
  ('Timer: fester Lautsprecher oder NFC-Lautsprecher mit optionalem Fallback für manuelle Timer und Presets.',
   'Tiefschlaf: Druckaufträge sperren nur im Print Monitor; nach Aktivität beginnt die vollständige Inaktivitätszeit '
   'erneut, auch nach kurzen Timern und Gong-Ausgabe.',
   'Tufty-Apps unterscheiden fehlende Konfiguration von einem nicht erreichbaren Master.',
   'Englische und deutsche Texte in allen Tufty-Apps korrigiert, einschließlich der Room-Control-Webvorschau und '
   'dynamischer Statusmeldungen.'),
  ('Timer: fixed or NFC-priority chime output with an optional fallback for manual timers and presets.',
   'Deep sleep: print jobs block sleep only in Print Monitor; the full inactivity period restarts after activity, '
   'including short timers and chime playback.',
   'Tufty apps distinguish missing configuration from an unreachable master.',
   'Corrected English and German localization across Tufty apps, including the Room Control web preview and dynamic '
   'status messages.')))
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
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:hf[0-9]+)?", version):
        raise ValueError("Core history accepts stable versions only")
    base, _, hotfix = version.partition('hf')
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
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:hf[0-9]+)?", version) and _version_key(version) >= (0, 7, 5, 0):
        if not HISTORY or latest()[0][0] != version:
            raise ValueError("Add the current approved stable Core release notes before packaging")


def render(language, version, history=None):
    en = language == 'en'
    esc = html.escape
    entries = latest(history)
    title = 'Release notes' if en else 'Versionshinweise'
    out = ['<section id="core-release-notes"><h2>'+title+'</h2>']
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
    return ''.join(out)+'</section>'
