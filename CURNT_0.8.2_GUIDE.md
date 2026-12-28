# CURNT 0.8.2 · SILK – Einrichtung und Funktionen / Setup and features

Historischer Leitfaden / historical guide. Aktuelle Änderungen / current changes: [0.8.3](CURNT_0.8.3_GUIDE.md). CURNT.AV remains experimental.

## Deutsch

### Zuhause, Räume und Geräte
- In **Mein Zuhause → Übersicht** werden erkannte Dienste und ausstehende Einrichtungen angeboten. Unter Integrationen nur benötigte Dienste einrichten. Home-Assistant-Räume können übernommen oder Räume manuell benannt werden.
- Unter **Mein Zuhause → Geräte → Lautsprecher** physische Lautsprecher als logische Geräte verwalten. Passende Spotify-, Raumfeld-, Home-Assistant-, Music-Assistant- oder DLNA-Identitäten zuordnen, sofern verfügbar. Identitäten nur zusammenführen, wenn die Zuordnung sicher ist. Bereits vergebene Endpunkte sollen nicht erneut einem anderen Lautsprecher zugewiesen werden. In der Raumkonfiguration einen logischen Lautsprecher auswählen; CURNT bestimmt den unterstützten Anbindungsweg.
- In **Räume** die benötigten Funktionen (Licht, Heizung, Rollläden usw.), Hauptgeräte, zusätzliche Geräte und optionale Temperatur-/Feuchtigkeitssensoren aus der tatsächlich verfügbaren Integration auswählen.
- Unter **Geräte** je Fernbedienung Apps, Standardraum, zusätzliche Raumfreigaben und Spotify-Konto einstellen. Bei Tufty und Presto Gerätepaket und private Konfiguration getrennt beziehen. Vor manuellem Geräteaustausch Konfiguration sichern und die gerätespezifische Installationsanleitung beachten.

### Web Remote
1. Eine **Web Remote** als Gerät hinzufügen und die benötigten Apps und Räume freigeben.
2. Unter Gerät → CURNT-Verbindung eigene Zugangsdaten speichern. Kein Master-Passwort wiederverwenden.
3. `http://<master>:8080/remote` öffnen und anmelden. „Angemeldet bleiben“ ist optional. Abmelden oder sämtliche Sitzungen im Geräteprofil widerrufen.
4. Über die App-Navigation Music, Room, Timer, Print oder AV öffnen; Raumwahl und App-Freigaben gelten weiter. Print in der Web Remote ist lesend. Auf iOS kann die Seite über „Zum Home-Bildschirm“ geöffnet werden (keine Offline-Funktion).
5. HTTP ist unverschlüsselt und nur für das vertrauenswürdige lokale Netz gedacht. Keine Portfreigabe. Optional HTTPS über den CURNT-TLS-Port mit vertrauenswürdig installierter lokaler CA und passendem Hostnamen; niemals Zertifikatswarnungen umgehen.

### Music
- Suche nach Quelle (Spotify, Music Assistant oder Alle, je Einrichtung) und Medientyp eingrenzen. Bibliothek, Radio und verfügbare Warteschlangenaktionen hängen von Anbieter, Konto und Ziel ab. Direkte Radioquellen sind unabhängig von der Spotify-Katalogsuche.
- Bei nativer Spotify-Albumwiedergabe über die Hörfunktionen ein Lesezeichen anlegen oder automatische Fortschrittssicherung für dieses Album aktivieren. Weiterhören und Neustart sind getrennte Aktionen. Optionaler Spotify-Abgleich benötigt erteilte Schreibrechte; CURNT verwaltet nur nachweislich eigene Markierungen. Lokale Kapitelpositionen bleiben erhalten.
- **Hörspiel-Serien:** unter Integrationen → Spotify pro Konto aktivieren oder ausblenden. Im Music-Bereich Serie hinzufügen, Interpret auswählen, vorgeschlagene Folgen prüfen und übernehmen. Folgen können auch einzeln mit Nummer hinzugefügt werden. In der Serienverwaltung aktuelle/nächste Folge sehen, fortsetzen, neu starten oder als gehört markieren. Eindeutiger bestätigter Abschluss schaltet zur nächsten Folge weiter, startet sie aber nicht automatisch. Bei unklarer Bestätigung manuell als gehört markieren. Maximal 30 Serien pro Konto, kein gemeinsames 500-Folgen-Limit. Löschen entfernt die zugehörigen Folgen, den Serienfortschritt und Serienauftrag; unabhängige Lesezeichen und Spotify-Inhalte bleiben bestehen.
- **Sleep-Timer:** in den Hörfunktionen des Music-Players, nicht mit dem normalen Timer-Gong verwechseln. 15/30/45/60 Minuten oder Album-/Podcast-Folgenende, optional sanftes Ausblenden und Lesezeichen. Nur bei eindeutig zugeordneter nativer Spotify-Wiedergabe; bei unsicherem Kontext oder Verbindungsverlust keine ungezielte Pause. Laufende Timer zeigen Restzeit und können um 15 Minuten verlängert oder beendet werden. Bei Folgenende wird „15 Minuten ab jetzt“ angeboten. Das Folgenende ist best effort, da Spotify kein atomares Stopp-am-Ende-Kommando anbietet. Ein Master-Neustart beendet diesen Timer.
- **Radiofund:** im Web-Player bzw. über das grüne Herz auf Presto den erkannten Interpret/Titel prüfen, gegebenenfalls korrigieren, in Spotify suchen und das bestätigte Ergebnis speichern. Lieblingssong oder explizit gewählte eigene Playlist; neue Spotify-Schreibrechte gegebenenfalls durch erneute Autorisierung erteilen. Senderwiedergabe wird nicht unterbrochen.
- Der Play-/Pause-Indikator zeigt einen angenommenen bzw. ausstehenden Auftrag bis zur Bestätigung oder zum Zeitlimit. Web Remote verwendet einen Ring, Presto und Tufty eine statische Sanduhr; das ist keine Garantie für hörbare Wiedergabe.

### Raumsteuerung, Timer, Drucker
Nur freigegebene Geräte und Funktionen werden angezeigt. Raumwerte stammen aus den ausgewählten Sensoren. Schalter reagieren auf gezielten Tap, nicht auf normales Scrollen. Timer mit Presets, Gong und Aktionen bleiben getrennt von Spotify-Sleep-Timern. Freigaben, kompatible Audiowege und die konfigurierte Druckeranbindung bestimmen den Umfang der Fernbedienung.

### Einschaltautomatik
Für direkte DLNA-Webradioausgabe kann am logischen Lautsprecher eine Home-Assistant-Steckdose und maximale Startzeit (5–120 Sekunden) konfiguriert werden. Erst ein konkreter Wiedergabeauftrag schaltet bei Bedarf ein und wartet auf verifizierte Bereitschaft. Bei Fehler keine blinde Wiederholung; CURNT schaltet die Steckdose nicht automatisch aus. Nur dafür geeignete Hardware einsetzen.

### Android
Die Smartphone-Geräteklasse, QR-Kopplung, Raum-/App-Freigaben und Spotify-Konfiguration bleiben Bestandteil des Masters. CURNT Android 0.1.1 ist ein **nicht öffentlich veröffentlichter** separater privater Stable-Quellstand; kein Android-Download oder Quellcode in der öffentlichen Core-Veröffentlichung.

## English

### My Home and devices
Use My Home → Overview to review discovered services. Configure only the integrations you need. Manage each physical speaker as one logical speaker and manually associate verified integration endpoints where necessary. Assign one logical speaker to a room; select supported room controls and optional environmental sensors from your actual integrations. Set each remote's enabled apps, default room, additional rooms and Spotify account in Devices. Keep your device-specific configuration separate from the public Tufty/Presto packages.

### Web Remote
Create a Web Remote device, permit apps and rooms, and set its own user name and password in Device → CURNT connection. Open `http://<master>:8080/remote`. Use a unique password and a trusted LAN only; plain HTTP is not encrypted. Never expose the port to the internet. Optional HTTPS requires a trusted local CA and matching hostname. On compatible mobile browsers, add the page to the home screen; offline playback and offline control are not provided. Music, Room, Timer, AV and read-only Print depend on profile permissions.

### Listening
- Search by provider and media type; available libraries, queues, radio sources and controls depend on provider and speaker support.
- Native Spotify album bookmarks store chapter position; auto-bookmarking is explicit per album. Optional Spotify library synchronization requires write permissions and preserves independently saved favourites. Resume and restart are distinct actions.
- **Audio drama series:** enable/disable per Spotify account in Integrations → Spotify. Create a series, choose an artist, verify numbered album candidates, import or add episodes individually. View the current/next episode, resume, restart or mark it listened. A confirmed completion advances the selection but never initiates playback automatically. If ambiguous, mark it listened manually. Up to 30 series per account, no aggregate 500-episode limit. Deleting a series also removes its episode data, progress and associated series job, not independent bookmarks or Spotify content.
- **Sleep timer:** Music player's listening functions offer 15/30/45/60 minutes or the end of the album/podcast episode, optional fade and bookmark. This is separate from the ordinary timer and its gong. Requires an unambiguous native Spotify playback target. The active timer shows remaining time and can be extended by 15 minutes or cancelled. Ending at the precise episode boundary is best effort; failures or uncertain context are not treated as consent to pause a different playback. A master restart ends the timer.
- **Radio discoveries:** open the song-saving menu (green outline heart on Presto), confirm the matched Spotify song and save it to liked songs or an explicitly selected owned playlist. Reauthorize Spotify if the required scopes are missing. Radio continues playing.
- Action feedback: a pending playback command shows a ring in Web Remote and a static hourglass on Presto/Tufty until confirmation or timeout. This indicates a pending request, not guaranteed audible playback.

### Room, Timer, Print and speaker power
Only approved controls and configured sensors are displayed. Ordinary touch scrolling should not toggle switches. Normal timers, presets and their configured audio/action routes are separate from the Spotify sleep timer. Print monitoring depends on the configured printer. For direct DLNA web radio, optionally assign an HA power switch and maximum startup time (5–120 s) to the logical speaker. A playback request can power it on and await verified readiness; errors stop the attempt and never automatically switch off the power. Use compatible hardware only.

### Android
Smartphone profiles, QR pairing and configuration remain in the master. Android 0.1.1 is **not publicly released**. Its separate private source package is not part of the public GitHub release.

### Compatibility / Kompatibilität
[Integration reference (EN)](INTEGRATIONS.en.md) · [Integrationsübersicht (DE)](INTEGRATIONS.md) · [Known limitations](KNOWN_ISSUES.md). Spotify, Music Assistant, HA, radio services, hardware and experimental Alexa capabilities are subject to their own availability and restrictions.

### Zuhause-Status

Unter **Mein Zuhause → Übersicht** zeigt CURNT den zuletzt beobachteten Zustand von Home Assistant und der direkt gekoppelten Hue Bridge. Ein Hub wird nur anhand einer expliziten HA-Gerätebeziehung zusammengefasst; mehrere nicht verfügbare Kinder ergeben einen Verdacht, kein Beweis für einen Netzwerkausfall. Batteriehinweise stammen aus gültigen HA-Batteriesensoren (bis 15 %) oder einem aktiven Batteriewarnsignal. Bei einem Ausfall von Home Assistant sind die Zustände seiner Geräte nicht belastbar. Ein fehlender Batteriewert oder ein schlafender Bewegungsmelder ist kein Beweis für eine leere Batterie. Im Störungsverlauf stehen beobachtete Beginn- und Endzeiten, nicht die tatsächlichen Ausfallzeitpunkte. In ROOM werden zugeordnete Entitäten und Sensoren im explizit verknüpften HA-Raum diagnostiziert; Steuerfreigaben ändern sich dadurch nicht. Befehle werden nicht automatisch wiederholt; bei fehlender Bestätigung bitte Verbindung und den tatsächlichen Gerätezustand prüfen.

Unter **Mein Zuhause → Übersicht → Leuchten mit Wandschalter** lassen sich ausdrücklich Leuchten zuordnen, die durch einen konventionellen Wandschalter stromlos werden. Die fehlende Erreichbarkeit solcher Leuchten wird neutral eingeordnet und nicht als Indiz für einen Hub-Ausfall gewertet. Eine bestätigte Störung der Bridge, ein Home-Assistant-Ausfall oder der Ausfall anderer Geräte bleibt sichtbar. Die Zuordnung kann wieder entfernt werden; sie ist Bestandteil des Master-Backups.

### MUSIC: Suche und Lautsprecher

Android: Suchbegriff, Medientyp und bei mehreren verfügbaren Quellen die Musikquelle direkt auf der MUSIC-Startseite auswählen. „Weiterhören & zuletzt gestartet“ führt gespeicherte Hörpositionen und lokale zuletzt gestartete Spotify-Inhalte zusammen. In Web Remote stehen Suche und Filter ebenfalls zusammen.

Bei aktiver nativer Raumfeld-Spotify-Wiedergabe am Lautsprechersymbol die kompatiblen Ziele öffnen. Hinzufügen/Entfernen wechselt nicht den ausgewählten Raum. Einzel- und Gruppenlautstärke erscheinen bei eindeutig identifizierten Zonen bzw. Mitgliedern; siehe Abschnitt native Lautsprechersteuerung. Auf Presto im Lautstärke-Menü „Lautsprecher“ wählen; auf Tufty Lautstärke mit langem Hoch/Runter öffnen und dort mit kurzem Hoch/Runter die Gruppe öffnen. Andere Anbieter werden nicht als kompatibel angenommen.

### Bedienrückmeldung und App-Zugriff

Ein Tastendruck bzw. eine serverseitige Aktion wird vor dem Netzwerkaufruf sichtbar quittiert. Der Donut in Web Remote/Android bzw. die Sanduhr auf Tufty/Presto signalisieren ausstehende Player-Aktionen; die endgültige Wiedergabeanzeige folgt dem bestätigten Zustand. Auch die Geräteseiten führen über **Apps verwalten** unmittelbar zur jeweiligen Zeile in der zentralen App-Matrix.
In der privaten Android-Version 0.1.1 erscheint bei vorhandenem Player zuerst die Wiedergabe, anschließend die Hörspiel-Empfehlung und Musikauswahl.

### Lautsprechergruppen

Bei nativen Raumfeld-/Spotify-Zielen das Lautsprecher-Symbol im Player verwenden. Dort stehen nach bestätigter Topologie die freigegebenen kompatiblen Räume zur Verfügung; Einzel- und Gruppenlautstärke auf Web Remote/Android nur für tatsächlich identifizierte physische Renderer. Aktionen laufen auf dem Master, die Anzeige unterscheidet ausstehend, bestätigt und nicht bestätigt. Keine automatische Wiederholung eines Befehls. Bei einem Fehler im Master-Journal die betroffene Phase prüfen: `sudo journalctl -u curnt-config.service -n 150 --no-pager`.

### Raumfeld: native Lautsprechersteuerung

Im Lautsprechermenü in CURNT.MUSIC können freigegebene kompatible Räume hinzugefügt bzw. entfernt werden. Nach Entfernen des vorletzten Spotify-Gruppenmitglieds stellt CURNT soweit sicher möglich den SingleRoom-Modus und den Wiedergabezustand des verbleibenden Raums wieder her. Eine pausierte native Einzelraum-Zone kann ein Beitrittskandidat sein: CURNT verifiziert den Leerlauf, löst sie kontrolliert auf und prüft erneut, bevor es den Raum hinzufügt. Andere aktive oder nicht bestätigbare Wiedergaben werden nicht unterbrochen.

Der Master liest die echten Raum-/Zonen-/Renderer-UDNs und das Geräteinventar (`getZones`, `listDevices`). Wo der Host eine Änderungs-ID bietet, werden bedingte Hintergrundabfragen verwendet; Schreibaktionen verwenden stets eine neue vollständige Topologieabfrage. Gebündelte Lautstärkebefehle benutzen den nativen RenderingControl-Dienst der Zone, wenn dessen Gerätebeschreibung und SCPD die get/set-Befehle bestätigen. Die Gesamtlautstärke entspricht der bestätigten Zonenlautstärke (beim älteren physischen Fallback dem lautesten Mitglied); die einzelnen Lautstärken bleiben relativ zueinander. Hardware-Fallback ist nur **vor** einer Schreibaktion erlaubt, nicht bei unklarer Zustellung.

Web Remote und private Android-App: individuelle Lautstärkeänderungen werden pro Raum zwischengespeichert und nacheinander übertragen. Native Raumfeld-Webradio-Gruppen werden bei entsprechender Raumfreigabe ebenfalls im Lautsprechermenü angeboten. Presto und Tufty nutzen die gleiche zentrale Gruppenlogik für ihre Hinzufügen-/Entfernen-Bedienung. Kein synchrones Gruppieren beliebiger DLNA-/HA-Ziele.

Read-only Diagnose auf dem Master, ohne Wiedergabe oder Konfiguration zu ändern:

```bash
sudo /opt/curnt/venv/bin/python /opt/curnt/scripts/check_raumfeld_spotify_zone.py --capabilities
```

Die Ausgabe zeigt den Raumfeld-Host, den Spotify-Modus, Raum-/Renderer-UDNs, den gemeldeten Energiezustand (sofern verfügbar), das Geräteinventar und die vom virtuellen Renderer angebotenen Lautstärke-/Mute-Aktionen. Der API-Support hängt von Gerätegeneration und Firmware ab. Ein ECO-Gerät ist nicht automatisch ein defektes Gerät; die Energieinformation allein gilt nicht als bestätigter Wiedergabestatus.

### Gemeinsames Lautsprechermenü
Das Lautsprechersymbol im Player öffnet auf Android/Web Remote und den unterstützten Badgeware-Geräten die verfügbaren Gruppenaktionen. Aktuelle Gruppenmitglieder erscheinen vor kompatiblen freien Lautsprechern. Bei bestätigten HA-Radiogruppen (Radio Browser oder ARD Sounds, z. B. Sonos/SYMFONISK) werden dieselben Aktionen über HA angeboten; Einzellautstärke und Gesamtlautstärke auf Web Remote/Android bei gemeldeter Fähigkeit. Keine separate Multiroom-Erlaubnis. Alle Mitglieder müssen auf dem Remote freigegeben sein. Der Gruppenleiter wird nicht automatisch abgetrennt. Sonos-Spotify- und Music-Assistant-Gruppensteuerung nicht unterstützt. Alle Nicht-Raumfeld-Multiroom-Systeme sind an realer Hardware ungetestet.
Unter Mein Zuhause → Geräte → Lautsprecher ist die Stromversorgung optional einklappbar. Bei der Auswahl einer eindeutig mit einem Radioziel verbundenen Audioanbindung kann das Radioziel direkt im sichtbaren Dropdown vorgeschlagen werden; Speichern bestätigt die Auswahl. Bestehende Zuordnungen werden nicht automatisch verändert.


## CURNT.AV / IR (experimentell / experimental)
Unter **Mein Zuhause → AV** einen Raum wählen und eine Aktivität konfigurieren. Je bis zu 16 Start- und Endaktionen mit Reihenfolge und expliziter Wartezeit (0–300 s je Schritt, maximal 900 s pro Sequenz). Vorhandene HA-Skripte, Szenen, Mediaplayer, Steckdosen und IR-Befehle nutzen. Eine Endsequenz wird nur ausdrücklich ausgeführt; keine automatische Steckdosenabschaltung. AV in der App-Matrix für Web Remote/Presto freigeben. Auf Presto nimmt AV einen freien Platz ein, nur bei fünf aktiven Apps die Mitte. Ohne Freigabe bleibt das Logo. IR-Bridge via ESPHome: [Bauplan, Teileliste und Referenzkonfiguration](firmware/ir_bridge/README.md). Datenbank separat laden; Code testen oder anlernen. Keine IR-Empfangsbestätigung; echte Hardwareprüfung offen.

In **My Home → AV**, select a room and configure an activity with up to 16 ordered start and stop steps (0–300 s delay per step, 900 s total per sequence). Reuse HA scripts/scenes, media players, switches or configured IR commands. Only explicitly configured stop commands are sent. Permit AV for Web Remote/Presto via the app matrix; Presto uses a free slot or the centre if all five apps are enabled. See [IR bridge wiring, parts and reference configuration](firmware/ir_bridge/README.md). IR learning, import and testing require a compatible bridge; hardware validation is outstanding.

## Einstellungen und Bedienung / Configuration and controls

- **Systemsuche:** Die globale Lupe bzw. Strg/Cmd+K öffnet die Einstellungssuche; Ergebnisse führen direkt zur jeweiligen Einstellung, Raum- oder Gerätekarte. Unter Geräte: Fernbedienungen, Lautsprecher, 3D-Drucker und IR-Bridges. Die App-Matrix ist über „Apps verwalten“ auch direkt von den Geräteseiten erreichbar. Ein bewusst konfigurierter HA-Drucker bleibt von nativer PrusaLink-Steuerung getrennt.
- **Room:** Hue-Raum/Zone explizit mit einem CURNT-Raum verknüpfen; Coverlicht danach in ROOM nach Wunsch aktivieren oder deaktivieren. HA und Hue bleiben getrennte Anbindungen.
- **Rückmeldung:** Der lokale Ladezustand erscheint vor dem Senden; Regler und Android-Lautstärkewippe sammeln die letzte Eingabe 500 ms (bei losgelassenen Reglern). Tufty bestätigt wie gewohnt mit B. Kein Erfolg ohne Statusbestätigung. Bei Spotify HTTP 429 die angezeigte Wartezeit abwarten; keine automatische Wiederholung.
- **Private Android-App:** Music → Bibliothek → Hörspiel-Serien → + Serie hinzufügen; angelegte Serie auswählen und über „Folgen hinzufügen“ nummerierte Alben gesammelt oder einzeln importieren. Auch leere Serienliste erlaubt Erstellung. Die App ist nicht öffentlich veröffentlicht.
- **Global settings search:** use the header search or Ctrl/Cmd+K; select the relevant settings path, room or device. Devices contains remotes, speakers, 3D printers and IR bridges. Device pages link directly to the shared app matrix.
- **Home diagnostics:** Review My Home → Overview for HA, Hue, device and battery hints, observed incident history and wall-switch-powered lamps. A powered-off wall-switched light does not imply a failed bridge. Configure the Hue room/zone explicitly to enable artwork lighting on demand in ROOM.
- **Feedback:** controls acknowledge the local action before sending; compatible sliders and Android volume keys debounce changes for 500 ms. Wait for the confirmed state. Spotify HTTP 429 shows retry time (or a labelled local backoff).
- **Testing scope:** Only native Raumfeld multiroom has real-world testing history. ALL other multiroom systems are **UNTESTED on physical hardware**, including Sonos, HEOS, WiiM, MusicCast, BluOS, Echo, Cast, AirPlay, MA and any other HA/DLNA/UPnP/Snapcast groups. Some paths are supported experimentally, others not implemented; see the [compatibility matrix](KNOWN_ISSUES.md). No arbitrary cross-brand sync.


### Optionale Design-Erweiterungen (ab 0.8.3rc3)
Unter Mein Zuhause → System → Design-Erweiterungen kann eine unterstützte
.curnt-Designdatei importiert oder entfernt werden. Die Daten bleiben im privaten
Verzeichnis des Masters bei Updates erhalten. Ohne Erweiterung bleibt das
bisherige Design. Presto: Geräteprofil → Display und Beleuchtung. WebRemote:
Sonne-/Mond-Symbol. Android: CURNT-Einstellungen → Design; nach Import oder
Entfernen gegebenenfalls Verbindung aktualisieren. Die Datei separat sichern.
