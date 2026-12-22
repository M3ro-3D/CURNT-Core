# CURNT 0.8.2ht2 — Stable-Hotfix / Stable hotfix
22. Dezember 2026 · Basis / base: 0.8.2ht1 SILK

## Deutsch
- **Raumfeld / Spotify:** Der periodische Zonenstatus wird vollständig abgefragt, ohne bedingten Long-Poll. Nach einem Wiedergabestart werden zuvor gespeicherte Zoneninformationen verworfen. Die native Raumfeld-Abfrage bleibt die Grundlage für Befehle; bestehende Sicherheitsprüfungen vor Gruppierungsbefehlen bleiben erhalten.
- **Lautsprechermenü:** Freigegebene Räume verschwinden bei vorübergehend unklarem Zonenstatus nicht mehr. Nicht bestätigte Aktionen sind gesperrt; nach einer fehlgeschlagenen Controller-Abfrage kann der Master früher erneut prüfen. Keine Wiederholung von Schreibbefehlen.
- **Hörspiel-Serien:** Das Erkennungsfenster am letzten Kapitel berücksichtigt den normalen Spotify-Abfrageabstand. Gültige Leerlaufzustände mit erhaltenem Wiedergabegerät und Rücksetzungen nach dem Folgenende werden berücksichtigt. Bei manueller Pause, unbestätigtem Status oder längeren Unterbrechungen wird nicht blind weitergeschaltet. Die nächste Folge wird angeboten, nicht automatisch gestartet; die Abschlussentscheidung wird lokal protokolliert.
- **Android 0.1.1ht1 (privat):** Aktualisierung anhand tatsächlich dargestellter Lautsprecherzeilen; verständlichere Zustandsinformationen. Abgebrochene Lautstärkeaktionen blockieren nicht mehr die Ansicht.
- Keine Änderung an gespeicherten Zuordnungen oder Anmeldedaten. Alle Multiroom-Systeme außer Raumfeld an realer Hardware ungetestet.
- **Prüfstatus:** 104 relevante Python-Regressionstests sowie der neue Java-Einzeltest erfolgreich. Die Messung auf Overwatch zeigte wechselnde API-Kandidaten bei unveränderter Raumfeld-Topologie. Verifikation des Hotfixes an realen Lautsprechern und Android-Gradle-Build noch ausstehend; der vollständige historische Testsatz ist wegen fehlender Testabhängigkeiten und bestehender Altfehler nicht vollständig grün.

## English
- Raumfeld Spotify: use unconditional full zone snapshots for regular updates; invalidate topology after playback starts. Existing pre-command verification remains.
- Speaker panel: authorized rooms remain visible during temporary uncertainty, with unconfirmed operations disabled. Retry known controller reads sooner, never blindly retry writes.
- Audio drama series: end detection accounts for regular Spotify polling, valid empty player states retaining the device, and playhead resets after the expected episode end. Manual pauses and unconfirmed ends do not advance the series. Offer the next episode without autoplay; record the local completion decision.
- Android 0.1.1ht1 (private): compare fresh speaker state to the actual rendered rows; improve availability feedback and clear abandoned volume drafts.
- No changes to room assignments or credentials. All multiroom systems other than Raumfeld remain untested on physical hardware.
- 104 targeted Python regression tests and the new JVM unit test passed. Physical verification and the Android Gradle build remain pending. The complete historical test suite is not green because of missing test dependencies and pre-existing failures.
