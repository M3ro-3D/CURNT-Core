# CURNT 0.8.2ht1 — Stable-Hotfix / Stable hotfix
22. Dezember 2026 · Basis / base: 0.8.2 SILK

## Deutsch
- **Master-Stabilität:** Jeder mDNS-Suchlauf beendet seine ServiceBrowser explizit, auch bei Fehlern. Verhindert den auf Overwatch reproduzierten Zuwachs von sechs Browser-Threads pro Scan.
- **Raumfeld / Spotify:** Nach dem Wechsel in MultiRoom können alte Spotify-Zonen wieder als „active“ erscheinen, obwohl nichts läuft. Vor einer Bereinigung wird der tatsächliche Transportstatus über den exakten virtuellen Renderer geprüft. Nur bestätigte inaktive, freigegebene Gruppen werden aufgelöst. Die gewünschte Gruppe bleibt erhalten. Bei laufendem oder unbekanntem Transportzustand wird nicht automatisch aufgelöst; keine blinden Wiederholungen.
- **Neuer Musikstart:** Eine unabhängige Spotify-Wiedergabe in einem anderen Raum wird blockiert, wenn dort bereits im Raumfeld-Verbund Spotify spielt. Beitreten bzw. bewusstes Übernehmen bleiben möglich. Inaktive Spotify-Gruppen werden vor einem neuen Start bereinigt, sofern die Prüfung erfolgreich ist.
- **Fehlermeldung:** Der Master liefert eine konkrete, lokalisierte Diagnose bei bereits laufender Spotify-Wiedergabe; Tufty zeigt einen kompakten Hinweis. Android 0.1.1 bleibt unverändert.
- **Versionskennung:** Die gewählte Kennung ht1 wird in den neuen Versionsprüfungen als Stable-Hotfix erkannt. Bestehende 0.8.2-Installationen bitte einmalig manuell aktualisieren.
- Keine Änderung an gespeicherten Raum-/Lautsprecherzuordnungen oder Avahi-Netzwerkeinstellungen. Die Umbenennung zu Overwatch-2.local war separat beobachtet; die Ursache des Namenskonflikts ist noch nicht belegt.
- Raumfeld-Hotfix durch reproduzierte API-Antworten getestet; die erneute Bestätigung an realen Lautsprechern steht aus. Alle anderen Multiroom-Systeme an realer Hardware weiterhin ungetestet.

## English
- Local discovery explicitly cancels every mDNS ServiceBrowser after each scan, including partial failures; fixes the thread leak reproduced on Overwatch.
- Raumfeld Spotify: validate actual transport state via exact virtual renderer identity before cleaning up resurrected idle Spotify groups. Protect playing, unknown and unauthorized groups; preserve the intended group. No blind write retries.
- Independent playback starts in another Raumfeld room are rejected while Spotify is playing. Explicit join and takeover remain available. Confirmed idle Spotify groups can be released before a new start.
- Localized master rejection; compact Tufty message. Android 0.1.1 is unchanged.
- ht1 is treated as a stable hotfix by the updated version checks; install once manually from 0.8.2.
- No changes to speaker assignments or Avahi network configuration. The cause of the separate hostname conflict remains unverified.
- Simulated regression tests passed; verification on physical Raumfeld hardware is pending. Other multiroom systems remain untested on physical hardware.
