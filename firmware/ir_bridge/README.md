# CURNT.AV · IR-Bridge (Entwicklungsvorschau)

Eine IR-Bridge kann vorhandene Fernbedienungen ersetzen und ihre Befehle
anlernen. CURNT koordiniert die Aktivitäten; Home Assistant und ESPHome
übernehmen die Gerätekommunikation.

## Hardware

Referenz: klassischer ESP32 DevKit (ESP32-WROOM-32, esp32dev) + M5Stack Unit IR
U002 (32 × 24 × 8 mm, Sender und Empfänger). Laut Hersteller bis ca. 5 m bei
Sichtverbindung, keine Reichweitengarantie.

| Anzahl | Bauteil | Verwendung |
|---:|---|---|
| 1 | ESP32 DevKit, ESP32-WROOM-32 | WLAN und ESPHome |
| 1 | M5Stack Unit IR U002 inkl. Grove-Kabel | IR-Sender und -Empfänger |
| 1 | BSS138-Logikpegelwandler 3,3 V ↔ 5 V, z. B. 4-Kanal-Modul | Schützt den ESP32-Empfang GPIO27 |
| 1 | USB-Netzteil 5 V / mindestens 1 A und passendes USB-Kabel | Stromversorgung des DevKit |
| nach Bedarf | Steck-/Jumperkabel, Lochrasterplatine, Gehäuse | Mechanischer Aufbau |

Der U002-Empfangsausgang ist auf 5 V hochgezogen. **Nicht direkt an einen
ESP32-GPIO anschließen.** Pinout des eigenen Moduls und DevKit vor Anschluss
prüfen. Bei vom Referenzaufbau abweichender Hardware die Pegel und Pinbelegung
prüfen und ggf. anpassen. Nur die USB-Versorgung benutzen; keine zweite
5-V-Versorgung parallel einspeisen.

| U002 (Hersteller-Pinout) | Verbindung |
|---|---|
| Schwarz GND | gemeinsame Masse ESP32, Wandler, U002 |
| Rot 5V | 5-V-Ausgang des USB-versorgten DevKit, auch HV am Wandler |
| Gelb IR_TX | GPIO23, direkter 3,3-V-Steuerausgang des ESP32 |
| Weiß IR_RX | HV1 des Pegelwandlers; LV1 → GPIO27 |
| — | 3V3 des ESP32 → LV des Wandlers |

```text
ESP32 DevKit              BSS138-Wandler            M5Stack U002
  5V -------------------- HV --------------------- VCC (rot)
  3V3 ------------------- LV
  GND ------------------- GND -------------------- GND (schwarz)
  GPIO23 ----------------------------------------- TX  (gelb)
  GPIO27 ---------------- LV1   <-->   HV1 -------- RX  (weiß)
```

Herstellerdokumentation inkl. Schaltbild: https://docs.m5stack.com/en/unit/Unit_IR

## Einrichtung

1. ESPHome Device Builder in Home Assistant öffnen. YAML übernehmen und
   die benötigten Geheimnisse (siehe `secrets.example.yaml`) einrichten.
   Für jede weitere Bridge einen eindeutigen `device_name` und eigene Schlüssel verwenden.
2. ESP32 per USB flashen und in Home Assistant als ESPHome-Gerät hinzufügen.
   Verschlüsselte ESPHome-API verwenden. Vorhandene Sender-Bridges können
   nach Montage des Empfangspfads mit der aktuellen YAML aktualisiert werden.
3. Für das Anlernen in der ESPHome-Integration des betreffenden Geräts
   **„Gerät darf Home-Assistant-Aktionen ausführen“** bzw.
   **„Allow the device to perform Home Assistant actions“** aktivieren.
   Das ist nötig, damit ESPHome das erkannte Signal als Ereignis an HA zurückgeben
   darf. Nur für eigene vertrauenswürdige Geräte aktivieren.
4. Im Master unter **Mein Zuhause → AV → Raum → Infrarot · Geräte und Befehle**
   eine der folgenden Möglichkeiten nutzen.

### Originalfernbedienung anlernen

- IR-Bridge wählen. Beim Anlernen zunächst 38 kHz (Standard) verwenden.
- „Anlernen starten“ drücken; auf die Anzeige „Jetzt die Taste … drücken“ warten.
- Fernbedienung auf den Empfänger richten, genau eine Taste kurz drücken.
- Das Signal wird angezeigt. Bei Bedarf Gerät und Befehlsname eintragen,
  z. B. „Denon AVR“ / „HDMI 1“. „Testen“ sendet das erkannte Signal tatsächlich.
- Reaktion überprüfen und „IR-Befehl speichern“ wählen. Gespeicherte Codes
  können umbenannt oder einer anderen Bridge zugeordnet werden.
- Unter „Befehl anlegen / ersetzen“ einen vorhandenen Befehl wählen, um ihn
  erneut anzulernen. Die ID und damit alle verwendenden AV-Sequenzen bleiben
  erhalten. Bei einem falschen Signal erneut anlernen oder abbrechen.

Der Master beendet das Warten nach 25 Sekunden; die Firmware gibt den Lernmodus
nach spätestens rund 30 Sekunden frei. Es werden nur ausdrücklich angeforderte
Signale verarbeitet. Abgebrochene Lernaufnahmen werden nicht dauerhaft gespeichert.
Während des Lernens sind Sendevorgänge über dieselbe Bridge gesperrt.

### Datenbank oder manuelle Codes

OpenInfrared-Datenbank laden, Modell/Befehl auswählen oder einen eigenen
modulierten Pronto-Hex-Code anlegen. Bridge, Gerätename und Befehlsname
speichern. „Gespeicherten Befehl testen“ sendet den zuletzt gespeicherten
Code, nicht ungespeicherte Formularänderungen.

Die OpenInfrared-Datenbank (GPL-2.0) wird separat beim Nutzer von
https://github.com/openinfrared/database geladen, inklusive Original-Lizenz.
Nicht jeder IR-Code ist kompatibel. Kein Cloud-Dienst für den laufenden Betrieb.

### Aktivitäten

Eine Aktivität anlegen; gespeicherte IR-Befehle als Schritte wählen. Dabei
lassen sich Home-Assistant-Skripte, Szenen, Mediageräte, Steckdosen und
IR-Befehle mischen. Die Wartezeit gilt vor jedem Schritt. Zum Ausschalten
explizite Endaktionen einrichten; bei Projektoren Abkühlzeiten berücksichtigen.
Für robuste Abläufe möglichst diskrete Power-On-/Power-Off- und HDMI-Befehle
statt Toggle nutzen. Verwendete IR-Befehle lassen sich nicht versehentlich löschen.

## Grenzen

- Der demodulierende Empfänger liefert Impulszeiten, keine gemessene
  Trägerfrequenz. 38 kHz ist eine Annahme. 36/40 kHz können ausgewählt werden;
  zuverlässiger Empfang hängt vom realen Empfänger ab.
- Kurze Einzelframes werden unterstützt. Spezielle Protokolle mit Toggle-Bits,
  langen Wiederholungssequenzen oder langen Klimaanlagen-Telegrammen können
  beim erneuten Senden scheitern. Keine automatische Wiederholung.
- IR ist unidirektional: erfolgreich gesendet bedeutet nicht, dass das Zielgerät
  reagiert hat. Sichtverbindung und Platzierung sind wichtig.
- Firmware-Konfiguration und Master-Vertrag wurden syntaktisch bzw. simuliert
  geprüft. Kein ESPHome-Kompilat oder Hardwaretest in dieser RC.

https://esphome.io/components/remote_receiver/
https://esphome.io/components/remote_transmitter/
https://esphome.io/components/api/
https://developers.home-assistant.io/docs/api/websocket/
