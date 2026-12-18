# CURNT 0.8.1 – Stable · SILK · 18 December 2026

## Deutsch

- **SILK:** überarbeitete zentrale FLOW-Navigation mit „Mein Zuhause“, Geräteprofilen, kompakterer Raum- und Integrationskonfiguration, einheitlicheren Aktionen und konsistenten Statusanzeigen.
- **CURNT.REMOTE:** eigenständige lokale Browser-Fernbedienung für Desktop und Smartphone mit persönlichen Zugangsdaten, Raum-/App-Freigaben, Hell-/Dunkelmodus, Music, Room, Timer und Print. Auf kleinen Displays erscheint der Music-Player vor der Bibliothek. Auf dem Startbildschirm lässt sich die Web-App als Verknüpfung ablegen.
- **Audio:** zentrale logische Lautsprecher mit zugeordneten Integrations-Endpunkten, Erkennung lokaler Dienste, raumbezogene Audioausgabe, quellen- und medientypbezogene Suche, native Radioquellen einschließlich ARD Sounds und Radio Browser; optionale Music-Assistant-Anbindung. Direkte DLNA-Webradioausgabe unterstützt eine ausdrücklich konfigurierte Einschaltautomatik über Home Assistant.
- **Spotify-Komfort:** kontobezogene Lesezeichen mit optionalem Spotify-Abgleich, Weiterhören, Hörspiel-Serien mit Folgenfortschritt und numerischer Albumübernahme, Sleep-Timer, Radiofunde als Lieblingssongs oder in einer ausgewählten Playlist. Hörspiel-Serien sind pro Spotify-Konto abschaltbar. Das gemeinsame 500-Folgen-Limit entfällt.
- **Bedienung:** unmittelbare Rückmeldung bei asynchronen Aktionen in der Web Remote, auch bei ausstehender Wiedergabebestätigung. Presto und Tufty zeigen stattdessen eine zentrierte Sanduhr im Play-/Pause-Knopf; auf Presto führt ein neu gezeichnetes grünes Konturherz zum Radiofund-Menü. Zurück führt direkt zum Player. Kein zusätzlicher Polling-Takt für die Anzeige.
- **Android:** native Geräteklasse und Verbindungskonfiguration bleiben sichtbar. Die private App trägt Version 0.1.0; sie ist **nicht öffentlich veröffentlicht** und nicht Bestandteil dieses GitHub-Releases.
- **Kompatibilität:** aktualisierte Gerätepakete und OTA-Identität 0.8.1; bestehende Profile und Konfigurationen werden über den bestehenden Installationsweg übernommen. Live-Dienste und Hardware können die tatsächlich verfügbaren Funktionen einschränken.
- **Experimentell:** Alexa und weitere optionale Integrationen entsprechend ihrer dokumentierten Grenzen; keine automatische Gleichsetzung verschiedener Anbieter oder Ausstattung.

[Funktions- und Einrichtungsleitfaden](CURNT_0.8.1_GUIDE.md) · [Integrationen](INTEGRATIONS.md)

## English

- **SILK:** refined device-first FLOW navigation, a central My Home entry, more compact room and integration configuration, consistent action styling and status indicators.
- **CURNT.REMOTE:** local desktop and mobile browser remote with separate credentials, per-profile room and app permissions, light/dark appearance, Music, Room, Timer and Print. Mobile Music places the player above the library. Home-screen web-app shortcut supported.
- **Audio:** central logical speakers with assigned integration endpoints, local service discovery, room-based audio routing, source and media-type search, native radio including ARD Sounds and Radio Browser, optional Music Assistant. Direct DLNA web radio can use an explicitly configured Home Assistant power-on switch.
- **Spotify comfort:** account-specific bookmarks with optional Spotify synchronization, resume listening, audio drama series with episode tracking and numeric album import, sleep timer, and radio discoveries saved to liked songs or a selected playlist. Series can be disabled per account; the aggregate 500-episode limit has been removed.
- **Interaction feedback:** immediate visual acknowledgement of asynchronous web actions while confirmation is pending. Presto and Tufty use a centered hourglass instead of the play/pause glyph during pending playback actions. Presto has a redrawn green outline heart for the radio discovery menu, with direct return to the player. No extra polling cadence for the feedback.
- **Android:** native device class and configuration remain available in the master. Private app version 0.1.0 is **not publicly released** and is not included in this GitHub release.
- **Compatibility:** device packages and OTA identity updated to 0.8.1; existing configuration is retained through the established installer. Device and provider capabilities govern available controls.
- **Experimental:** Alexa and other optional integrations retain their documented limits; capabilities are not assumed interchangeable.

[Feature and setup guide](CURNT_0.8.1_GUIDE.md) · [Integrations](INTEGRATIONS.en.md)
