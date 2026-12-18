# Pflege der Integrationsübersicht / Maintaining the integration reference

Verbindliche Release-Anforderung für Main und Core: Bei jeder Änderung an einem Dienst, Geräteprovider, Anmeldeverfahren, Funktionsumfang oder an einer Einschränkung den betreffenden Eintrag in `curnt/integration_catalog.py` auf Basis des tatsächlichen Codes und der Testlage prüfen und aktualisieren. Neue Dienste ergänzen; entfernte oder nicht freigegebene Funktionen kenntlich machen. Reale Hardwaretests von Simulationen unterscheiden. Die Web-Hilfe nutzt dieselbe Quelle. Keine experimentelle Funktion als stabil beschreiben.

Vor jedem Release die Markdown-Dateien neu erzeugen:

```bash
python3 scripts/update_integration_docs.py
python3 scripts/update_integration_docs.py --check
```

Der Editions-Builder verweigert veraltete Markdown-Dateien. Die technische Prüfung stellt Gleichheit mit der Quelle sicher; die fachliche Vollständigkeit muss beim Release-Review bestätigt werden. Externe Dienste werden dadurch nicht automatisch live überwacht.

English: Review the central catalogue whenever an integration, prerequisite, login flow, capability or limitation changes. Regenerate both Markdown files before release; the builder rejects stale generated documentation. Verify claims against code and tests, distinguishing simulation from real-device validation. This is a release-review requirement, not live compatibility monitoring.
