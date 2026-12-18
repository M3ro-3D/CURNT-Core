# CURNT 0.8.1rc35 — Amazon Alexa (experimentell)

## Umfang
- Optionales AlexaPy 1.40.2 in separater Python-Umgebung; kein Bestandteil der Standardinstallation.
- Ohne Konfiguration oder bei deaktivierter Integration keine Alexa-Cloud-Abfragen, keine Alexa-Python-Prozesse. Die bestehende LAN-Inventarisierung kann ein explizit als Amazon Echo identifiziertes SSDP-Gerät als unverbindlichen Fund melden; dies ist keine zuverlässige Echo-Erkennung.
- Nach erfolgreicher Anmeldung Inventar geeigneter einzelner Echo-Musikplayer; logische Lautsprecher behalten ihre IDs. Keine Namenszusammenführung. Vorhandene Spotify-Connect-Zuordnungen bleiben unabhängig nutzbar.
- Web-Steuerung: Status, Play/Pause, vorheriger/nächster Titel, Lautstärke, Amazon Music/TuneIn über Suchphrase. Keine Katalogsuche. Native App-Anbindung: Android und Presto können nach Auswahl von Alexa als Musikdienst über den vorhandenen Master-Vertrag Status und grundlegende Transportbefehle anfordern. Keine neue Android-APK.
- Bestätigte Zustände und übermittelte, aber nicht bestätigte Aufträge bleiben getrennt. Keine automatische Wiederholung von Wiedergabebefehlen. Keine automatische Gruppensteuerung oder Timer-Gongs über Alexa; keine Routinen oder Sprachausgaben freigegeben. Keine Cover-/Fortschrittszusage. Tufty bleibt unverändert.
- Kontoabfragen nach Bedarf und Inventaraktualisierung in separatem, begrenztem Hintergrundprozess (mindestens 10 Minuten zwischen automatischen Bestandsaktualisierungen; sichtbare Statusabfragen höchstens alle 20 Sekunden pro Ziel). Keine zusätzliche Cloud-Abfrage bei Seitenrendering. Bei Fehlern Hinweis auf der Startseite. Nach Deaktivierung bleibt die Zuordnung gespeichert.

## Einrichtung (Experiment)
1. CURNT rc35 normal installieren. Nur wenn Alexa gewünscht ist, auf dem Master ausführen: `sudo bash /opt/curnt/scripts/install_alexa.sh`. Der Installer lädt AlexaPy und seine Abhängigkeiten über pip. Python >= 3.11 erforderlich.
2. Auf dem eigenen Rechner einen lokalen SSH-Tunnel öffnen: `ssh -N -L 8081:127.0.0.1:8080 SSH_BENUTZER@MASTER_IP`. Benutzer/IP und ggf. CURNT-Port anpassen. Browser `http://127.0.0.1:8081` öffnen und bei CURNT anmelden. Keine öffentlichen Portfreigaben.
3. Mein Zuhause → Integrationen → Amazon Alexa. Land und Amazon-Konto auswählen/eingeben. Mit Amazon verbinden. Amazon im neuen Tab öffnen, dort anmelden und ggf. MFA bestätigen. Die vollständige Amazon-Rückleitungsadresse aus der Browser-Adresszeile einmal in den CURNT-Dialog einfügen. Kein Passwort oder Cookie in CURNT eingeben. Die Anmeldung ist nur über den lokalen SSH-Tunnel zugelassen; kein Passwort-Proxy.
4. Nach erfolgreicher API-Anmeldung werden die geeigneten Echo-Player eingelesen. Unter Integrationen → Audioausgabe & Lautsprecher den vorhandenen logischen Lautsprecher bearbeiten oder einen anlegen und die Alexa-Anbindung auswählen. Zugeordnete Player können nicht erneut zugeordnet werden.
5. Zuerst Status und Wiedergabe im Alexa-Integrationsbereich testen. Android/Presto: Raumlautsprecher zuweisen, Amazon Alexa (experimentell) als Musikdienst wählen. Native Radiozuordnung bleibt unabhängig.
6. Deaktivieren stoppt weitere automatische Cloud-Abfragen. Trennen löscht die lokale Anmeldung und versucht, die Amazon-Geräteregistrierung aufzuheben. Bei fehlgeschlagener Abmeldung kann sie im Amazon-Konto entfernt werden. Alexa-Anmeldeinformationen sind nicht Teil des bisherigen CURNT-Backupformats; nach Wiederherstellung ggf. neu anmelden.

## Validierung und Grenzen
- 120 ausgewählte Tests in Main, 120 in Core erfolgreich; neue Alexa-Tests arbeiten mit simuliertem AlexaPy und simulierten API-Antworten. Browserprüfung des Alexa-Auswahlfelds, bestehende Radio-, Music-Assistant-, Such- und OTA-Regressionstests eingeschlossen.
- AlexaPy konnte in der Testumgebung nicht installiert werden (Paketserver nicht erreichbar). Weder reale Amazon-Anmeldung, Token-Erneuerung, tatsächliche Echo-Steuerung, noch Android/Presto-Gerätebetrieb wurden verifiziert. Die Integration ist ein experimenteller Entwicklungsstand, keine vollständige Freigabe von Stufe 2.
- Die automatische Browserrückleitung ohne manuelle Übernahme der URL ist nicht umgesetzt. Die dokumentierte EnrollmentFlow-Schnittstelle verwendet eine Amazon-Rückleitungsadresse; kein ungeprüfter Passwort-Proxy.
- Offizielle Amazon Music Web API (Stufe 3) nicht eingebaut. GitHub unverändert.

Referenz: https://alexapy.readthedocs.io/en/latest/api/data-models.html ; https://alexapy.readthedocs.io/en/latest/api/alexalogin.html ; https://alexapy.readthedocs.io/en/latest/api/alexaapi/playback.html

## Anwendungsfälle

Die aktuelle [Integrationsübersicht](INTEGRATIONS.md) beschreibt Amazon Music auf Echo und die physische Echo-Raumfeld-Brücke einschließlich ihrer Grenzen.
