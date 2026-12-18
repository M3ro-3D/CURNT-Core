# CURNT 0.8.1 · SILK – Einrichtung und Funktionen / Setup and features

## Deutsch

### Zuhause, Räume und Geräte
- In **Mein Zuhause → Übersicht** werden erkannte Dienste und ausstehende Einrichtungen angeboten. Unter Integrationen nur benötigte Dienste einrichten. Home-Assistant-Räume können übernommen oder Räume manuell benannt werden.
- Unter **Lautsprecher** physische Lautsprecher als logische Geräte verwalten. Passende Spotify-, Raumfeld-, Home-Assistant-, Music-Assistant- oder DLNA-Identitäten zuordnen, sofern verfügbar. Identitäten nur zusammenführen, wenn die Zuordnung sicher ist. Bereits vergebene Endpunkte sollen nicht erneut einem anderen Lautsprecher zugewiesen werden. In der Raumkonfiguration einen logischen Lautsprecher auswählen; CURNT bestimmt den unterstützten Anbindungsweg.
- In **Räume** die benötigten Funktionen (Licht, Heizung, Rollläden usw.), Hauptgeräte, zusätzliche Geräte und optionale Temperatur-/Feuchtigkeitssensoren aus der tatsächlich verfügbaren Integration auswählen.
- Unter **Geräte** je Fernbedienung Apps, Standardraum, zusätzliche Raumfreigaben und Spotify-Konto einstellen. Bei Tufty und Presto Gerätepaket und private Konfiguration getrennt beziehen. Vor manuellem Geräteaustausch Konfiguration sichern und die gerätespezifische Installationsanleitung beachten.

### CURNT.REMOTE – Browser-Fernbedienung

Die Web Remote ist im Master enthalten. Desktop, Smartphone und Tablet benötigen lediglich einen Browser im vertrauenswürdigen lokalen Netz; Tufty, Presto und die native Android-App sind dafür nicht erforderlich. Der Funktionsumfang richtet sich nach Raum-, App- und Kontofreigaben. Die Oberfläche unterstützt Hell-/Dunkelmodus und zeigt ausstehende Aktionen direkt am Bedienelement an.

1. Eine **Web Remote** als Gerät hinzufügen und die benötigten Apps und Räume freigeben.
2. Unter Gerät → CURNT-Verbindung eigene Zugangsdaten speichern. Kein Master-Passwort wiederverwenden.
3. `http://<master>:8080/remote` öffnen und anmelden. „Angemeldet bleiben“ ist optional. Abmelden oder sämtliche Sitzungen im Geräteprofil widerrufen.
4. Über die App-Navigation Music, Room, Timer oder Print öffnen; Raumwahl und App-Freigaben gelten weiter. Print in der Web Remote ist lesend. Auf iOS kann die Seite über „Zum Home-Bildschirm“ geöffnet werden (keine Offline-Funktion).
5. HTTP ist unverschlüsselt und nur für das vertrauenswürdige lokale Netz gedacht. Keine Portfreigabe. Optional HTTPS über den CURNT-TLS-Port mit vertrauenswürdig installierter lokaler CA und passendem Hostnamen; niemals Zertifikatswarnungen umgehen.

### Music
- Suche nach Quelle (Spotify, Music Assistant oder Alle, je Einrichtung) und Medientyp eingrenzen. Bibliothek, Radio und verfügbare Warteschlangenaktionen hängen von Anbieter, Konto und Ziel ab. Direkte Radioquellen sind unabhängig von der Spotify-Katalogsuche.
- Bei nativer Spotify-Albumwiedergabe über die Hörfunktionen ein Lesezeichen anlegen oder automatische Fortschrittssicherung für dieses Album aktivieren. Weiterhören und Neustart sind getrennte Aktionen. Optionaler Spotify-Abgleich benötigt erteilte Schreibrechte; CURNT verwaltet nur nachweislich eigene Markierungen. Lokale Kapitelpositionen bleiben erhalten.
- **Hörspiel-Serien:** unter Integrationen → Spotify pro Konto aktivieren oder ausblenden. Im Music-Bereich Serie hinzufügen, Interpret auswählen, vorgeschlagene Folgen prüfen und übernehmen. Folgen können auch einzeln mit Nummer hinzugefügt werden. In der Serienverwaltung aktuelle/nächste Folge sehen, fortsetzen, neu starten oder als gehört markieren. Eindeutiger bestätigter Abschluss schaltet zur nächsten Folge weiter, startet sie aber nicht automatisch. Bei unklarer Bestätigung manuell als gehört markieren. Maximal 30 Serien pro Konto, kein gemeinsames 500-Folgen-Limit. Löschen entfernt die zugehörigen Folgen, den Serienfortschritt und Serienauftrag; unabhängige Lesezeichen und Spotify-Inhalte bleiben bestehen.
- **Sleep-Timer:** in den Hörfunktionen des Music-Players, nicht mit dem normalen Timer-Gong verwechseln. 15/30/60 Minuten oder Album-/Podcast-Folgenende, optional sanftes Ausblenden und Lesezeichen. Nur bei eindeutig zugeordneter nativer Spotify-Wiedergabe; bei unsicherem Kontext oder Verbindungsverlust keine ungezielte Pause. Das Folgenende ist best effort, da Spotify kein atomares Stopp-am-Ende-Kommando anbietet. Ein Master-Neustart beendet diesen Timer.
- **Radiofund:** im Web-Player bzw. über das grüne Herz auf Presto den erkannten Interpret/Titel prüfen, gegebenenfalls korrigieren, in Spotify suchen und das bestätigte Ergebnis speichern. Lieblingssong oder explizit gewählte eigene Playlist; neue Spotify-Schreibrechte gegebenenfalls durch erneute Autorisierung erteilen. Senderwiedergabe wird nicht unterbrochen.
- Der Play-/Pause-Indikator zeigt einen angenommenen bzw. ausstehenden Auftrag bis zur Bestätigung oder zum Zeitlimit. Web Remote verwendet einen Ring, Presto und Tufty eine statische Sanduhr; das ist keine Garantie für hörbare Wiedergabe.

### Raumsteuerung, Timer, Drucker
Nur freigegebene Geräte und Funktionen werden angezeigt. Raumwerte stammen aus den ausgewählten Sensoren. Schalter reagieren auf gezielten Tap, nicht auf normales Scrollen. Timer mit Presets, Gong und Aktionen bleiben getrennt von Spotify-Sleep-Timern. Freigaben, kompatible Audiowege und die konfigurierte Druckeranbindung bestimmen den Umfang der Fernbedienung.

### Einschaltautomatik
Für direkte DLNA-Webradioausgabe kann am logischen Lautsprecher eine Home-Assistant-Steckdose und maximale Startzeit (5–120 Sekunden) konfiguriert werden. Erst ein konkreter Wiedergabeauftrag schaltet bei Bedarf ein und wartet auf verifizierte Bereitschaft. Bei Fehler keine blinde Wiederholung; CURNT schaltet die Steckdose nicht automatisch aus. Nur dafür geeignete Hardware einsetzen.

### Android
Die Smartphone-Geräteklasse, QR-Kopplung, Raum-/App-Freigaben und Spotify-Konfiguration bleiben Bestandteil des Masters. CURNT Android 0.1.0 ist ein **nicht öffentlich veröffentlichter** separater Entwicklungs-/Privatbuild; kein Android-Download oder Quellcode in der öffentlichen Core-Veröffentlichung.

## English

### My Home and devices
Use My Home → Overview to review discovered services. Configure only the integrations you need. Manage each physical speaker as one logical speaker and manually associate verified integration endpoints where necessary. Assign one logical speaker to a room; select supported room controls and optional environmental sensors from your actual integrations. Set each remote's enabled apps, default room, additional rooms and Spotify account in Devices. Keep your device-specific configuration separate from the public Tufty/Presto packages.

### CURNT.REMOTE – browser remote

The web remote is included with the master. A desktop, phone or tablet browser on the trusted LAN is sufficient; Tufty, Presto and the unreleased native Android app are not required. Its responsive interface provides light/dark appearance, room/app permissions and feedback for pending actions.

Create a Web Remote device, permit apps and rooms, and set its own user name and password in Device → CURNT connection. Open `http://<master>:8080/remote`. Use a unique password and a trusted LAN only; plain HTTP is not encrypted. Never expose the port to the internet. Optional HTTPS requires a trusted local CA and matching hostname. On compatible mobile browsers, add the page to the home screen; offline playback and offline control are not provided. Music, Room, Timer and read-only Print depend on profile permissions.

### Listening
- Search by provider and media type; available libraries, queues, radio sources and controls depend on provider and speaker support.
- Native Spotify album bookmarks store chapter position; auto-bookmarking is explicit per album. Optional Spotify library synchronization requires write permissions and preserves independently saved favourites. Resume and restart are distinct actions.
- **Audio drama series:** enable/disable per Spotify account in Integrations → Spotify. Create a series, choose an artist, verify numbered album candidates, import or add episodes individually. View the current/next episode, resume, restart or mark it listened. A confirmed completion advances the selection but never initiates playback automatically. If ambiguous, mark it listened manually. Up to 30 series per account, no aggregate 500-episode limit. Deleting a series also removes its episode data, progress and associated series job, not independent bookmarks or Spotify content.
- **Sleep timer:** Music player's listening functions offer 15/30/60 minutes or the end of the album/podcast episode, optional fade and bookmark. This is separate from the ordinary timer and its gong. Requires an unambiguous native Spotify playback target. Ending at the precise episode boundary is best effort; failures or uncertain context are not treated as consent to pause a different playback. A master restart ends the timer.
- **Radio discoveries:** open the song-saving menu (green outline heart on Presto), confirm the matched Spotify song and save it to liked songs or an explicitly selected owned playlist. Reauthorize Spotify if the required scopes are missing. Radio continues playing.
- Action feedback: a pending playback command shows a ring in Web Remote and a static hourglass on Presto/Tufty until confirmation or timeout. This indicates a pending request, not guaranteed audible playback.

### Room, Timer, Print and speaker power
Only approved controls and configured sensors are displayed. Ordinary touch scrolling should not toggle switches. Normal timers, presets and their configured audio/action routes are separate from the Spotify sleep timer. Print monitoring depends on the configured printer. For direct DLNA web radio, optionally assign an HA power switch and maximum startup time (5–120 s) to the logical speaker. A playback request can power it on and await verified readiness; errors stop the attempt and never automatically switch off the power. Use compatible hardware only.

### Android
Smartphone profiles, QR pairing and configuration remain in the master. Android 0.1.0 is **not publicly released**. Its separate private source package is not part of the public GitHub release.

### Compatibility / Kompatibilität
[Integration reference (EN)](INTEGRATIONS.en.md) · [Integrationsübersicht (DE)](INTEGRATIONS.md) · [Known limitations](KNOWN_ISSUES.md). Spotify, Music Assistant, HA, radio services, hardware and experimental Alexa capabilities are subject to their own availability and restrictions.
