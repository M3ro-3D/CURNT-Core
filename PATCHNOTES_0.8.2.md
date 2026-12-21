# CURNT 0.8.2 · SILK — Stable

21 December 2026 · Core / Main, Tufty and Presto. Changes since 0.8.1.

## Deutsch

### CURNT.AV und Infrarot (Vorschau)
- Aktivitäten je Raum unter Mein Zuhause → AV konfigurieren. Je bis zu 16 geordnete Start- und Endaktionen mit Wartezeiten, vorhandenen HA-Skripten, Szenen, Steckdosen, Mediaplayer-Eingängen oder IR-Befehlen. Status am Master; keine unaufgeforderten Schaltvorgänge oder Wiederholung nach Fehlern.
- Web Remote und Presto nach Geräte- und Raumfreigabe. Presto behält das Vierer-Menürad: AV nutzt einen freien App-Platz oder, bei fünf freigegebenen Apps, die Mitte; ohne AV bleibt das Logo erhalten.
- ESPHome-Referenz für ESP32 + IR-Sender/Empfänger: OpenInfrared-Import (Datenbank separat), Pronto-Hex, zeitlich begrenztes Anlernen und Test; Bauplan, Stückliste und YAML unter [firmware/ir_bridge](firmware/ir_bridge/README.md). IR-/AV-Hardwaretests stehen aus.

### Music und Multiroom
- Einheitliches Lautsprechermenü: kompatible Räume hinzufügen/entfernen, bestätigte Einzel- und Gruppenlautstärke, ohne Raumwechsel. Geräteidentitäten über Raum-/Renderer-UDNs, frische Topologie- und Quellenprüfung vor Änderungen; sichere Rückkehr zu Spotify-Einzelraumwiedergabe. Keine blinden Wiederholungen und keine automatische Gruppierung unbekannter Ziele.
- Lautsprecher-Erkennung bereinigt unbenutzte veraltete Einträge; bestätigte Zuordnungen bleiben erhalten. Separater Spotify-Multiroom-Erlaubnisschalter entfällt. Native Raumfeld-/Spotify-Gruppierung ist im praktischen Einsatz erprobt, nicht jede Firmware oder jedes Szenario.
- **Alle anderen Multiroom-Systeme sind UNGETESTET an realer Hardware**: Sonos/SYMFONISK, HEOS, WiiM/LinkPlay, MusicCast, BluOS, Echo/Alexa, Cast/Nest, AirPlay/HomePod, Music Assistant sowie weitere HA-/DLNA-/UPnP-/Snapcast-Gruppen. Wo implementiert, wurden Pfade nur simuliert; keine zugesicherte Unterstützung. Kein universelles herstellerübergreifendes Multiroom. Details: [Integrationen](INTEGRATIONS.md), [Known limitations](KNOWN_ISSUES.md).
- Spotify-Hörspiel-Serien: bestätigten natürlichen Folgenabschluss besser erkennen, nächste Folge vorschlagen, keine automatische Wiedergabe. Sleep-Timer 45 Minuten, Restzeit und +15 Minuten bzw. Beenden; klare Neustart-Aktion. HTTP 429 mit Retry-After und Schutzpause.
- Sofortige sichtbare Bedienrückmeldung vor Netzwerkaufrufen; endgültiger Zustand erst bei Bestätigung. Lautstärke-/Slider-Änderungen werden bei unterstützten Clients 500 ms gesammelt. Web Remote: direkter Einstieg aus dem Master, Smarthome-/Musiksteuerung und Fehlerhinweise.

### Mein Zuhause / SILK
- Ein gemeinsamer Gerätebereich für Fernbedienungen, Lautsprecher, 3D-Drucker und IR-Bridges. Zentrale App-Matrix, direkte Verlinkungen aus den Geräteprofilen, Standardbibliothek, Raumimport und Zuordnungshilfen. Globale Einstellungssuche über die Kopfzeile (Strg/Cmd+K), ohne FLOW-Layout zu verschieben. Kompakte Karten, Speicherhinweise und konsistente Aktionen.
- Zuhause-Diagnose für HA, Hue und eindeutig zugeordnete Hubs mit beobachtetem Störungsverlauf, Batteriehinweisen und neutraler Einstufung stromloser Wandschalter-Leuchten. ROOM zeigt passende Fehlerhinweise; keine neue Steuerfreigabe.
- Hue-Albumcover-Licht optional direkt in ROOM ein-/ausschalten. Timer- und AV-Sequenz-Abbruchbedingungen verbessert; bestehende Freigaben bleiben erhalten.

### Android
Die native Android-App 0.1.1 bleibt privat und ist **nicht öffentlich veröffentlicht**. Eigene Geräteeinrichtung, QR-Kopplung und Freigaben bleiben im Master verfügbar. Das private Quellprojekt enthält MUSIC-Suche, Verlauf/Lesezeichen, Hörspiel-Erstellung, AV, Wetterkopf und Lautsprechermenü; kein Android-APK oder Android-Quellcode im öffentlichen Release.

## English

- **CURNT.AV preview:** room activities with ordered start/stop actions and delays, Home Assistant scripts, scenes, switches, media inputs and optional ESPHome IR learning/transmission. Web Remote and approved Presto profiles. Reference wiring, parts list and configuration included; IR hardware validation outstanding.
- **Music:** shared speaker menu, individual/group volume and live topology checks, improved Raumfeld Spotify single-room recovery, cleaner discovery without a separate multiroom permission switch. Improved listening-series completion, 45-minute sleep timer, remaining time and extension, Spotify 429 retry information, immediate pending feedback and debounced volume changes.
- **Multiroom hardware status:** Raumfeld has been exercised in real use; every other multiroom system is **UNTESTED on physical hardware**, including Sonos/SYMFONISK, HEOS, WiiM/LinkPlay, MusicCast, BluOS, Echo/Alexa, Cast/Nest, AirPlay/HomePod, Music Assistant and other HA/DLNA/UPnP/Snapcast groups. Simulated tests are not hardware validation. No universal cross-brand grouping. See [integration reference](INTEGRATIONS.en.md) and [known limitations](KNOWN_ISSUES.md).
- **SILK:** shared device tabs and app matrix, global settings search in the header, direct setup links, clearer configuration and home diagnostics (including wall-switched lights); optional Hue artwork lighting from ROOM. Improved timer/AV cancellation checks.
- **Android 0.1.1:** private, not publicly released; smartphone setup remains available in the master. No APK or Android source in public assets.

## Installation and verification

Final automated regression pass: 270 Python unittest cases passed; 24 older modules could not be loaded because pytest or BeautifulSoup was unavailable. The global search DOM contract passed in both languages and editions. Native Tufty/Presto archives passed integrity and OTA parser checks. Android Java syntax and four standalone JVM test groups passed; no full APK build.

[Setup and features (DE/EN)](CURNT_0.8.2_GUIDE.md) · [Installation](INSTALLATION.md) · [Testing](TESTING.md). Back up your existing configuration first. Update the master, then update the remotes with matching packages. Stable describes the release channel, not universal hardware validation. The isolated Core HTTP acceptance script was blocked at import by the missing websocket-client dependency in this build environment. No new flashing, live provider, live IR, real browser or Android SDK/Gradle device test was performed during final packaging.
