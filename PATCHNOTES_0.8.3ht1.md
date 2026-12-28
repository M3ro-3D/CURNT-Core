# CURNT Core 0.8.3ht1 — Stable-Hotfix

28 December 2026 · Master updater

## Deutsch

- Nach „Update installieren“ erscheint eine eigenständige Statusansicht mit tatsächlichen Phasen für Download, Installation und Wiederverbindung. Keine geschätzten Prozentwerte.
- Ein erfolgreiches Online-Update löst einen vollständigen Neustart des Masters aus. Die Ansicht bleibt während der Unterbrechung sichtbar. Nach bestätigtem Neustart, passender Version und aktivem CURNT-Dienst kehrt sie automatisch zu System zurück.
- Die Sitzung des auslösenden Browsers kann für diesen Vorgang einmalig fortgesetzt werden, sofern sie noch gültig ist und die Zugangsdaten unverändert sind. Bei Zeitüberschreitung ist eine normale Anmeldung erforderlich.
- Bei Installationsfehlern erfolgt kein automatischer Reboot. Die Diagnose bleibt im systemd-Journal und im lokalen Update-Ergebnis erhalten. Nach einem Fehler während der Installation wird versucht, ausschließlich die Konfigurationsoberfläche wieder zu starten.
- Für den Übergang von älteren Online-Updatern enthält das Installationspaket eine Kompatibilitätsbrücke für den automatischen Neustart. Die neue Statusseite steht erst ab diesem Hotfix zur Verfügung. Manuelle Installation per SSH erfordert weiterhin `sudo reboot`.
- Presto und Tufty: nur synchronisierte Versionsidentität; keine Änderungen an der Bedienung. RACK und VELVET bleiben enthalten. CURNT.AV bleibt experimentell. Android bleibt privat.

## English

- Dedicated update view showing real download, installation and reconnection stages. No estimated progress percentages.
- Successful online updates automatically reboot the master. The view stays visible while offline and returns to System only after the new version and active CURNT service have been confirmed after reboot.
- A single, still-valid initiating browser session can be resumed once if credentials remain unchanged. Expired sessions require a normal login.
- Installation failures do not reboot the host. Results and persistent journal remain available. On a failure after installation starts, the updater attempts to restore only the configuration web service.
- Compatibility bridge for older online updaters: the reboot is automatic, but the new progress view is available only after installing this hotfix. Manual SSH installation still requires `sudo reboot`.
- Presto and Tufty have synchronized release identities only; no control changes. RACK and VELVET remain included. CURNT.AV remains experimental. Android remains private.
