# CURNT Core 0.8.3 — Stable

28 December 2026 · Master, Presto and Tufty · Changes since 0.8.2ht2

## Deutsch

### Zwei neue Designs: RACK und VELVET
- **RACK**: klassische Hi-Fi-Instrumente mit modularen silbernen Frontplatten, eingelassenen Anzeigen, bernsteinfarbenen Segmenten und erkennbaren Zustandstasten.
- **VELVET**: integrierte matte schwarze Gerätefront, dezente Funktionsgruppen, eingelassene Anzeigen und LED-Tasten. LED-Farbe zentral wählbar: Weißviolett, Rot oder Blau. Auch ausgeschaltete Linsen sind sichtbar.
- Beide Designs sind regulär in Core enthalten und ohne separaten Download auf Presto, Tufty und Web Remote wählbar. Die Standarddarstellung bleibt verfügbar. Der Punkt in CURNT. dient bei den neuen Designs als Verbindungsanzeige; Warnhinweise bei fehlender Verbindung bleiben erhalten.
- Presto: VELVET mit Full-Cover-Player und kompaktem Bedienelementblock, überarbeitete Raumwahl, Schaltflächen, Druckfortschrittsanzeigen und Timer mit einem gemeinsamen Slider und Zeiteinheitstasten. Gleichmäßige LED- und Beschriftungspositionen; begrenzte Textbreiten. Verbesserte Teilaktualisierung und Glyphendarstellung.
- Web Remote: konsistente Bedienfelder, LED-Zustandsanzeigen, Auswahlfelder und gleich große Druckfortschrittsanzeigen. Tufty nutzt die physische Tastensteuerung weiterhin unverändert.

### Music
- Beim Start von Musik, Radio, Podcasts und Hörspielen (soweit der Client die jeweilige Quelle unterstützt) wechselt die Oberfläche direkt zur Player-Ansicht und zeigt die ausstehende Wiedergabe. Erst der passende bestätigte Wiedergabestatus ersetzt die Warteanzeige; ein Fehler wird sichtbar gemeldet.
- Bekannte vorübergehend fehlende Raumfeld-/Teufel-Spotify-Connect-Einzelraumgeräte können bei einer ausdrücklichen Wiedergabeanforderung lokal erneut angemeldet werden, sofern alle Identitäts- und Statusprüfungen erfolgreich sind. Die zusätzliche Streaming-Freigabe je Spotify-Konto ist optional und muss bewusst erteilt werden. Laufende und unklare Sitzungen bleiben geschützt. Keine automatische Wiedergabe bei der täglichen Inventur.
- Die zusätzliche Freigabe ist getrennt von der normalen Web-API-Freigabe und wird nicht in Backups übernommen. Ein kurzlebiger Streaming-Token wird bei Bedarf über lokales HTTP ausschließlich an das verifizierte Zielgerät übertragen; nur in vertrauenswürdigen lokalen Netzwerken verwenden.

### Zuhause und Updates
- Die Zuhause-Diagnose erlaubt Ausnahmen für **zeitweise nicht verfügbare Geräte** unabhängig vom Gerätetyp, einschließlich ausgeschalteter Fernseher und stromloser Lampen. Zugehörige Entitäten können gemeinsam berücksichtigt werden. Echte Störungen, niedrige Batteriestände und fehlgeschlagene Befehle bleiben sichtbar.
- Presto-OTA bevorzugt das neuere mitgelieferte Update gegenüber einem älteren manuell hochgeladenen Paket, ohne dieses zu löschen. Bereits laufende Downloads bleiben an ihr ursprüngliches Manifest gebunden. Die installierte Version wird vom Gerät gemeldet.

### Entwicklungsstatus
- **CURNT.AV bleibt experimentell.** Das betrifft Aktivitäten, Start-/Endsequenzen und IR-Anbindung. Die Funktion ist optional und keine allgemein validierte Universalfernbedienung. Nur geeignete Hardware und einzeln geprüfte Aktionen verwenden.
- **Multiroom-Hardwaretests: nur Raumfeld.** Alle anderen Multiroom-Systeme sind an realer Hardware ungetestet; implementierte und simulierte Funktionen sind keine Kompatibilitätszusage.
- Native Android-App 0.1.2 bleibt privat und ist nicht öffentlich veröffentlicht. Kein APK oder Android-Quellcode in den öffentlichen Core-Release-Dateien.

## English

- **New built-in designs — RACK and VELVET:** silver modular instrument panels and amber readouts, or an integrated matte-black fascia with inset displays and tactile-style LED controls. VELVET LED colour is selectable (violet-white, red or blue). Both are included for Presto, Tufty and Web Remote; the standard design is retained. The CURNT. dot indicates connection status in the new designs.
- **Presto:** VELVET full-cover player, aligned transport/navigation controls and readable track times; refined room selection, switch lenses, print readouts, and a single timer display with slider and unit keys. Improved partial updates and text rasterisation. **Web Remote:** consistent themed controls and equal-sized print readouts. Tufty retains physical-button operation.
- **Music:** immediate pending-player feedback for supported media starts, followed by confirmed playback or an explicit error. Optional per-account streaming permission can reactivate eligible previously known Raumfeld/Teufel single-room Connect speakers after verified identity and idle-state checks. The extra grant is separate, not included in backups, and uses a short-lived streaming token over local HTTP to the verified speaker only. Trusted LAN only.
- **Home diagnostics:** device-level exceptions for devices that are normally unavailable from time to time, not just lamps. Genuine upstream outages, battery warnings and command failures remain visible.
- **Presto OTA:** newer bundled updates take precedence over obsolete uploaded archives; the archive remains stored and in-progress downloads retain their manifest.
- **CURNT.AV remains experimental**, including activities and IR. **Only Raumfeld multiroom has real-hardware testing history. All other multiroom systems are untested on physical hardware.** Android 0.1.2 remains private and is not included in the public release.

## Installation and verification

Back up your existing configuration before updating. Install the matching Core archive first; then update the remotes and verify the installed device version. See [installation](INSTALLATION.md), [features and setup](CURNT_0.8.3_GUIDE.md), [known limitations](KNOWN_ISSUES.md) and [testing scope](TESTING.md). Stable refers to the release channel, not certification for every device or service.
