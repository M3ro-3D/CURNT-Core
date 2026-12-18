"""Single source for the versioned integration reference (DE/EN).
Update capabilities, prerequisites and limitations when integrations change.
No network access or runtime configuration is needed to render this reference.
"""
from html import escape
from curnt.version import VERSION

# id, name, edition, DE (route, use, setup/limits), EN (same)
ROWS = (
('spotify','Spotify','both',('Nativ · Web API / Connect','Bibliothek, Suche, Wiedergabe und Steuerung; geräteabhängige Ansichten.','Spotify unter Integrationen autorisieren (Premium für Steuerung); Connect-Ziel dem Lautsprecher zuordnen. Echo auch über Spotify Connect möglich, sofern steuerbar.'),('Native · Web API / Connect','Library, search, playback and controls; device-specific views.','Authorize Spotify in Integrations (Premium for controls); assign a Connect target to the speaker. Echo also works via Spotify Connect if controllable.')),
('spotify-ha','Spotify (Home Assistant)','both',('Indirekt · HA-Mediaplayer','Alternative Spotify-Steuerung über die Spotify-Entität; Funktionsumfang abhängig von HA.','Spotify in HA einrichten, Spotify-Entität (nicht den Lautsprecher) in der gerätespezifischen Musikquelle wählen. Native Spotify-Anbindung bleibt bevorzugt.'),('Indirect · HA media player','Alternative Spotify controls via the Spotify entity; capabilities depend on HA.','Configure Spotify in HA and select the Spotify entity (not the speaker) as the device music source. Native Spotify remains preferred.')),
('ma','Music Assistant','both',('Direkte API · experimentell','Bibliothek, Android-Katalogsuche, Wiedergabe auf geeigneten Einzelplayern.','MA separat einrichten, Server-Adresse und MA-Token hinterlegen, Player zuordnen. Keine direkte MA-Gongausgabe; Gruppen eingeschränkt.'),('Direct API · experimental','Library, Android catalogue search, playback on eligible individual players.','Set up MA separately, enter server URL and MA token, assign player. No direct MA chimes; grouping limited.')),
('yt','YouTube Music','both',('Indirekt · Music Assistant','Katalog und Wiedergabe über den MA-Provider; Android-Suche.','Provider in MA einrichten und dort Wiedergabe testen. Authentifizierung und Streamzugriff liegen bei MA; keine native CURNT-Anbindung.'),('Indirect · Music Assistant','Catalogue and playback via the MA provider; Android search.','Configure the provider in MA and test playback there. Authentication and stream access are managed by MA; no native CURNT adapter.')),
('alexa','Amazon Alexa / Echo','both',('Direkt · AlexaPy · experimentell','Geräteinventar, Titel/Interpret, Transport, Lautstärke; Suchphrasen im Web.','Optionales Modul, Amazon-Anmeldung, Echo dem Lautsprecher zuordnen. Android/Presto-Basissteuerung; Tufty, Gongs, Gruppen und echte Hardwareprüfung offen.'),('Direct · AlexaPy · experimental','Device inventory, title/artist, transport, volume; search phrases on web.','Optional module, Amazon sign-in, assign Echo to speaker. Basic Android/Presto controls; Tufty, chimes, groups and real hardware validation outstanding.')),
('amazon','Amazon Music','both',('Indirekt · Alexa · experimentell','Musik per Suchphrase auf Echo anfordern; laufende Wiedergabe steuern.','Alexa-Anbindung nötig. Keine Katalog-/Bibliothekssuche; offizielle Web API unter Beobachtung. Raumfeld-Brücke siehe Anwendungsfall.'),('Indirect · Alexa · experimental','Request music by phrase on Echo; control current playback.','Requires Alexa integration. No catalogue/library search; official Web API monitored. See use case for Raumfeld bridge.')),
('raumfeld','Teufel Raumfeld / TuneIn','both',('Nativ · lokale Schnittstelle','TuneIn-Favoriten, Steuerung, geeignete Gongziele; experimentelles Multiroom.','Raumfeld erkennen, physische Audioausgabe und logisches Radioziel zuordnen. Kein HA nötig. Gruppenschutz beachten.'),('Native · local interface','TuneIn favourites, controls, eligible chime targets; experimental multiroom.','Discover Raumfeld, assign physical audio output and logical radio target. No HA needed. Group safeguards apply.')),
('rb','Radio Browser','both',('Nativ · Verzeichnis-API','Internetradio-Favoriten und direkte Stream-Wiedergabe.','Aktivieren, Sender wählen; kompatibles Raumfeld-, HA- oder DLNA-Ziel. Codec/Stream-Kompatibilität erforderlich.'),('Native · directory API','Internet radio favourites and direct stream playback.','Enable, select stations; compatible Raumfeld, HA or DLNA target. Codec/stream compatibility required.')),
('ard','ARD Sounds / Sportschau','both',('Direkt · Audio-Katalog','Verfügbare Sportschau-Live-Audiostreams.','Aktivieren; kompatibles Raumfeld-, HA- oder DLNA-Ziel. Keine vollständige ARD-Audiothek-Integration.'),('Direct · audio catalogue','Available Sportschau live audio streams.','Enable; compatible Raumfeld, HA or DLNA target. Not a complete ARD audio library integration.')),
('dlna','DLNA / UPnP','both',('Nativ · experimentell','Radio Browser/ARD auf geeigneten MediaRenderern; Stop/Lautstärke nach Fähigkeit.','Audioausgabe → DLNA suchen, Ziel zuordnen. Keine allgemeine Katalogintegration, Gongs oder Gruppen; reale Gerätekompatibilität offen.'),('Native · experimental','Radio Browser/ARD on eligible media renderers; stop/volume by capability.','Audio outputs → discover DLNA, assign target. No generic catalogue, chimes or groups; real device compatibility unverified.')),
('sonos','Sonos / SYMFONISK','both',('Indirekt / Erkennung','Über geeignete HA-/MA-Player; Netzwerkfund allein ist keine Steuerbarkeit.','In HA oder MA einrichten, kompatiblen Player zuordnen. Kein nativer Sonos-Adapter, Hardwaretest offen.'),('Indirect / discovery','Via eligible HA/MA players; discovery alone does not establish control.','Set up in HA or MA, assign compatible player. No native Sonos adapter; hardware tests outstanding.')),
('sonoro','sonoro / Frontier Silicon','both',('Erkennung / DLNA · experimentell','Geeignete UPnP-Renderer als Radioausgabe; FSAPI-Nur-Lese-Diagnose.','DLNA-Kompatibilität prüfen. Kein nativer Amazon-Katalog, FSAPI-Quellenwechsel oder Multiroom.'),('Discovery / DLNA · experimental','Eligible UPnP renderers for radio; read-only FSAPI probe.','Check DLNA compatibility. No native Amazon catalogue, FSAPI source switching or multiroom.')),
('otheraudio','HEOS / WiiM / MusicCast / BluOS / Cast / AirPlay','both',('Indirekt · Kandidaten','Nur über tatsächlich geeignete HA-/MA- oder DLNA-Ausgaben.','Im jeweiligen Dienst konfigurieren und Fähigkeit prüfen; keine dedizierten nativen Adapter oder zugesicherte Gruppen.'),('Indirect · candidates','Only via genuinely eligible HA/MA or DLNA outputs.','Configure in the respective service and verify capabilities; no dedicated native adapters or guaranteed grouping.')),
('ha','Home Assistant','both',('Direkte lokale API','Room Control, Sensoren, geeignete Medienausgaben; Daten für Anzeige-Module.','Server und Token hinterlegen, passende Entitäten/Raumfunktionen auswählen. Medien- und Gongfähigkeit pro Ziel erforderlich.'),('Direct local API','Room Control, sensors, eligible media outputs; data for display modules.','Enter server and token, select eligible entities/room functions. Media and chime capability required per target.')),
('hue','Philips Hue','both',('Nativ · Bridge API','Coverfarben / Ambient; Main zusätzlich modulbezogene Lichteffekte.','Bridge koppeln und Hue-Raum/Zone bewusst zuordnen. Room Ambient auf unterstützten Geräten; kein HA nötig.'),('Native · bridge API','Cover colours / ambient; Main additionally supports module lighting effects.','Pair bridge and explicitly assign Hue room/zone. Room Ambient on supported devices; no HA required.')),
('prusa','PrusaLink','both',('Nativ · lokale API','Druckstatus, Modellvorschau und unterstützte direkte Aktionen.','Druckeradresse und Zugangsdaten einrichten. Bestätigung für kritische Aktionen; HA-Status als Alternative, nicht als direkter Steuerpfad.'),('Native · local API','Print status, model preview and supported direct actions.','Configure printer address and credentials. Confirm critical actions; HA status is an alternative, not a direct control path.')),
('rtsp','RTSP / FFmpeg','both',('Direkt · optional','Kamerastandbild im Print Monitor.','Kamera am Drucker konfigurieren; FFmpeg auf Master nötig. Kein Livevideo-Versprechen.'),('Direct · optional','Camera snapshot in Print Monitor.','Configure printer camera; FFmpeg required on master. No live video guarantee.')),
('cover','MusicBrainz / Cover Art Archive / TheAudioDB','both',('Direkt · optional','Ergänzende Radio-Albumcover-Suche bei eindeutiger Übereinstimmung.','Albumcover-Suche aktivieren; abhängig von Metadaten und Treffer. Senderlogo als Fallback.'),('Direct · optional','Supplemental radio album artwork lookup on exact matches.','Enable artwork lookup; depends on metadata and matches. Station logo fallback.')),
('weather','Wetter / Lüftung','both',('Über HA-Entitäten','Wetterkopf für Android; Main zusätzlich Wetter-/Lüftungsanzeige.','Passende Wetter- und Sensorentitäten zuordnen; kein eigenständiger Wetterdienst in diesem Pfad.'),('Via HA entities','Android weather header; Main additionally weather/ventilation display.','Assign eligible weather and sensor entities; no standalone weather provider on this path.')),
('display','NINA / Team Tracker / ÖPNV','main',('Über HA-Entitäten','E-Ink-Warnungen, Fußball und Abfahrten.','Jeweiligen Dienst in HA einrichten, passende Entitäten im Anzeige-Modul wählen. Keine direkten Katalog- oder Warn-APIs.'),('Via HA entities','E-Ink alerts, football and departures.','Configure the respective service in HA, select eligible entities in the display module. No direct catalogue or warning APIs.')),
('mesh','MeshCore','main',('Direkte optionale Funkanbindung','Nachrichten und Anzeige-/Benachrichtigungsregeln.','Passende Hardware und Modulkonfiguration erforderlich; nicht in Core freigegeben.'),('Direct optional radio integration','Messages and display/notification rules.','Requires suitable hardware and module configuration; not released in Core.')),
)

AMAZON = {
'de': ('Amazon Music – Anwendungsfälle', (
('Echo mit integrierten oder angeschlossenen Lautsprechern', 'Alexa in CURNT optional einrichten; Echo einem logischen Lautsprecher zuordnen. Amazon Music im Alexa-Webbereich per Suchphrase starten. Android und Presto können die grundlegende Wiedergabe steuern. Die Anbindung ist experimentell, keine echte Amazon-Anmeldung oder Echo-Wiedergabe wurde im Release-Test bestätigt.'),
('Spotify auf Echo', 'Spotify in der Alexa-App verknüpfen, CURNT Spotify Web API autorisieren und ein steuerbares Spotify-Connect-Ziel zuordnen. Kein AlexaPy, Home Assistant oder Music Assistant erforderlich. Spotify Premium für API-Wiedergabesteuerung.'),
('Amazon Music auf Raumfeld über Echo', 'Ein Echo kann über seinen geeigneten Audioausgang (modellabhängig, z. B. Line-out oder Bluetooth) mit einem passenden Raumfeld-Eingang verbunden werden. Musik auf dem Echo starten und den Eingang am Raumfeld-Gerät manuell wählen. Bei geeigneten Raumfeld-Geräten kann Line-in über Multiroom verteilt werden. CURNT kann die Anbindungen getrennt steuern; automatische Eingangsumschaltung, kombinierter Wiedergabeweg und Multiroom-Brücke sind NICHT implementiert oder geprüft. Eine bloße Zuordnung beider Anbindungen ersetzt die physische Verbindung nicht.'),
('Anmeldung und Grenzen', 'Optional auf dem Master das Alexa-Modul installieren: sudo bash /opt/curnt/scripts/install_alexa.sh. Auf dem eigenen Rechner SSH-Tunnel öffnen: ssh -N -L 8081:127.0.0.1:8080 SSH_BENUTZER@MASTER_IP (Benutzer, Adresse und CURNT-Port anpassen). Im Browser http://127.0.0.1:8081 öffnen, bei CURNT anmelden, Amazon Alexa wählen, dann bei Amazon anmelden und einmal die Rückleitungsadresse übernehmen. Kein Cookie-Auslesen, kein Passwort in CURNT, keine öffentliche Portfreigabe. Die vollautomatische Rückleitung ist offen. Ohne Einrichtung bzw. bei Deaktivierung keine Alexa-Cloud-Abfragen. DLNA/UPnP liefert keinen Amazon-Music-Katalog; keine native Amazon-Music-Suche, Bibliothek oder DRM-Streamweitergabe. Offizieller API-Zugang ist Stufe 3 und wird beobachtet.'),
)),
'en': ('Amazon Music – use cases', (
('Echo with built-in or connected speakers', 'Set up optional Alexa in CURNT; assign the Echo to a logical speaker. Request Amazon Music using a phrase in the Alexa web panel. Android and Presto can request basic playback controls. Experimental: real Amazon sign-in and Echo playback were not verified in release tests.'),
('Spotify on Echo', 'Link Spotify in the Alexa app, authorize the CURNT Spotify Web API and assign a controllable Spotify Connect target. No AlexaPy, Home Assistant or Music Assistant required. Spotify Premium for API playback controls.'),
('Amazon Music on Raumfeld via Echo', 'Connect an Echo with suitable audio output (model dependent, e.g. line-out or Bluetooth) to a compatible Raumfeld input. Start playback on Echo and manually select the input on Raumfeld. Suitable Raumfeld devices can distribute line-in via multiroom. CURNT can control the separate connections; automatic input switching, coordinated playback routing and the multiroom bridge are NOT implemented or tested. Assigning both connections does not replace the physical connection.'),
('Sign-in and limitations', 'Install the optional Alexa module on the master: sudo bash /opt/curnt/scripts/install_alexa.sh. On your own computer, open an SSH tunnel: ssh -N -L 8081:127.0.0.1:8080 SSH_USER@MASTER_IP (adjust user, address and CURNT port). Open http://127.0.0.1:8081 in your browser, sign in to CURNT, choose Amazon Alexa, then sign in at Amazon and copy the redirect URL once. No cookie extraction, no password in CURNT, no public port forwarding. Fully automatic redirection is outstanding. No Alexa cloud requests when unconfigured or disabled. DLNA/UPnP does not expose the Amazon Music catalogue; no native catalogue search, library or DRM stream forwarding. Official API access is phase 3 and is monitored.'),
))}


def rows(language='de', edition=None):
    return [(('Weather / ventilation' if key=='weather' and language=='en' else 'NINA / Team Tracker / public transport' if key=='display' and language=='en' else name), ('Main / Core' if scope=='both' else 'Main'), *entry[language=='en']) for key,name,scope,*entry in ROWS if edition!='core' or scope=='both']


def title(language):
    return 'Integrations overview' if language=='en' else 'Integrationsübersicht'


def headers(language):
    return ('Service','Edition','Integration','Use','Setup and limits') if language=='en' else ('Dienst','Edition','Anbindung','Nutzung','Einrichtung und Grenzen')


def intro(language):
    return (f'Status: CURNT {VERSION}. Implemented does not mean every device or account has been tested. Experimental and indirect paths require individual verification.' if language=='en' else f'Stand: CURNT {VERSION}. Implementiert bedeutet nicht, dass jedes Gerät oder Konto getestet wurde. Experimentelle und indirekte Wege müssen individuell geprüft werden.')


def amazon_html(language='de'):
    heading, sections=AMAZON['en' if language=='en' else 'de']
    return ''.join(f'<h4>{escape(h)}</h4><p>{escape(p)}</p>' for h,p in sections)


def matrix_html(language='de', edition=None):
    # Stacked entries fit the existing narrow help drawer; same rows as Markdown.
    return '<p>'+escape(intro(language))+'</p>'+''.join('<h4>'+escape(n)+' · '+escape(ed)+'</h4><p><b>'+escape(route)+'</b><br>'+escape(use)+'<br>'+escape(setup)+'</p>' for n,ed,route,use,setup in rows(language,edition))


def markdown(language='de'):
    heading, sections=AMAZON['en' if language=='en' else 'de']
    table=lambda cells:'| '+' | '.join(str(c).replace('|','\\|') for c in cells)+' |\n'
    text='# '+title(language)+'\n\n'+intro(language)+'\n\n'
    text+=table(headers(language))+table(['---']*5)+''.join(table(r) for r in rows(language))
    text+='\n## '+heading+'\n\n'+''.join('### '+h+'\n\n'+p+'\n\n' for h,p in sections)
    text+=('Details: [Alexa experimental setup](RC35_ALEXA_EXPERIMENTAL.md).\n' if language=='en' else 'Details: [Experimentelle Alexa-Einrichtung](RC35_ALEXA_EXPERIMENTAL.md).\n')
    return text
