# 0.7.7rc26 (Presto)

- Sichtbare Spotify-Kategorien; konfigurierte Kategorien bleiben maßgeblich; vertikal scrollbare Listen mit lokalem begrenztem Cache und priorisierten Benutzerabfragen.
- Einfarbige Rahmen mit kleinen symmetrischen Rundungen; gemeinsames 16-Pixel-Raster für Kopfzeile, Music-Bedienleiste und Room-Kacheln.
- Room: drei Geräte im 2+1-Layout; lange Namen, große Werte, zentrierter Zurück-Button.
- Full-Cover: weicher Cover-Verlauf statt deckendem Balken; kleiner Artwork-Ausschnitt für lokale Zeitupdates.
- LED-Appsignal sofort vor Bildschirmzeichnung; 180ms Einblendung, 420ms Haltezeit, 680ms Ausblendung, Music-Ambient getrennt.
- Weniger vollständige Zeichnungen bei Button-/Menüfeedback und Statusabfragen; Cache für Textmetriken und statische Geometrie, binäre Textkürzung.
- Strudel: zeitgesteuerte RGB565-Frames nur bei erfolgreicher Speicherprüfung; PNG-Fallback. Reveal nur beim Start, keine Wiederholung bei Home.
- Desktop-Zeichenadapter und synthetische Layoutfixtures; keine Hardware-Zeitmessung.
- Keine Firmware-, Tufty- oder OTA-Bootstrap-Änderung.
- Music-Lautstärke: lokale Zielanzeige bis zur bestätigten Rückmeldung, neuester Wunsch bei schnellen Folgeeingaben, begrenzte Bestätigungsphase und sichtbarer Fehler; Master prüft das feste Ziel nur einmal und sendet ausschließlich den Lautstärkebefehl.
- Unveränderte periodische Einstellungsantworten erzwingen keine vollständige Neuzeichnung.
