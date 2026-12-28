# CURNT Core 0.8.3 – Einrichtung und Funktionen / Setup and features

## Deutsch

### Das passende Design auswählen

RACK und VELVET sind direkt eingebaut. Ein zusätzliches Designpaket ist für beide nicht erforderlich.

| Design | Darstellung |
|---|---|
| Standard | Bestehende Standardansichten |
| **RACK** | Silberne modulare Hi-Fi-Frontplatten, dunkle Anzeigen, bernsteinfarbene Segmente |
| **VELVET** | Zusammenhängende matte schwarze Front, versenkte Anzeigen, runde Status-LEDs und LED-Skalen |

- **Presto und Tufty:** Mein Zuhause → Geräte → jeweilige Fernbedienung → Display und Beleuchtung. Design auswählen und speichern.
- **Web Remote:** Designwahl über die Darstellungssteuerung der Fernbedienung.
- **VELVET-Farbe:** Mein Zuhause → System → Design-Erweiterungen → VELVET · LED-Farbe. Weißviolett, Rot oder Blau. Die Einstellung gilt für die unterstützten verbundenen Geräte dieses Masters; Beschriftungen bleiben neutral.
- **Presto Music:** Im Geräteprofil den Full-Cover-Anzeigemodus auswählen. Beim VELVET-Player bleiben die Tasten und Zeitangaben am unteren Rand bedienbar.

In RACK und VELVET zeigt der Punkt von CURNT. die Verbindung. Wichtige Warnhinweise werden weiterhin angezeigt. Leuchtende LEDs zeigen aktive Zustände; ausgeschaltete Linsen bleiben sichtbar. Eine ausstehende Aktion wird nicht als bestätigter Zustand ausgegeben.

### Wiedergabe
Musik, Radio, Podcast oder Hörspiel auswählen. Bei einem neuen Start erscheint die Player-Ansicht mit „Wiedergabe wird gestartet“, bis der zur Anforderung passende Status vorliegt. Nicht erneut drücken, während die Wiedergabe noch angefordert wird; bei fehlender Bestätigung den Fehlerhinweis beachten und bei Bedarf ausdrücklich erneut versuchen.

**Spotify Connect:** Integrationen → Spotify-Konten → Automatische Lautsprecher-Aktivierung. Pro Konto kann die zusätzliche optionale Streaming-Freigabe ausdrücklich erteilt oder entfernt werden. Sie ergänzt die bestehende Web-API-Autorisierung, ist an das Konto gebunden und nicht Teil des Backups. Nach erneuter Autorisierung des Kontos kann eine neue separate Freigabe erforderlich sein. Die Reaktivierung erfolgt nur für eindeutig bekannte kompatible Raumfeld-/Teufel-Einzelraumgeräte bei einem ausdrücklichen Start, wenn Identität, lokale Erreichbarkeit und Wiedergabestatus sicher bestätigt wurden. Keine Gruppen oder fremde aktive Sitzungen. Bei Fehlschlag in der offiziellen Spotify-App verbinden. Der kurzlebige Streaming-Token wird per HTTP nur an das live verifizierte Gerät geschickt; dafür ist ein vertrauenswürdiges lokales Netzwerk erforderlich.

### Zuhause
Unter Mein Zuhause → Übersicht → Zeitweise nicht verfügbare Geräte können Geräte wie stromlos geschaltete Leuchten, ausgeschaltete Fernseher oder andere absichtlich zeitweise nicht erreichbare Geräte eingetragen werden. Die zugehörigen Entitäten werden bei eindeutiger Gerätezuordnung berücksichtigt. Bei fehlender Geräteidentität lassen sich Entitäten einzeln auswählen. Dies unterdrückt nur entsprechende Verfügbarkeitshinweise; tatsächliche Störungen von Integrationen, Batteriehinweise und fehlgeschlagene Befehle bleiben sichtbar.

### CURNT.AV – experimentell
AV bleibt eine optionale experimentelle Funktion. Aktivitäten und Start-/Endsequenzen lassen sich unter Mein Zuhause → AV pro Raum konfigurieren und über geeignete freigegebene Remote-Profile bedienen. Kompatible HA-Skripte, Szenen, Eingänge, Steckdosen und optionale IR-Befehle sind mögliche Schritte. Teste jeden Schritt einzeln, berücksichtige Herunterfahrzeiten und kontrolliere reale Gerätezustände; ein gesendeter Befehl ist keine garantierte physische Bestätigung. IR-Hardware und allgemeine Gerätekompatibilität sind nicht validiert.

### Aktualisieren
Master zuerst aktualisieren. Presto auf HOME bzw. im Hauptmenü lassen und die auf der Geräteseite gemeldete installierte Version kontrollieren. Bei Tufty die bestehende Update-Anwendung beziehungsweise die USB-Anleitung verwenden. Gerätekonfiguration und Zugangsdaten nicht durch generische Vorlagen überschreiben.

## English

### Built-in designs
**RACK** (silver modular fascia, dark readouts and amber segments) and **VELVET** (integrated matte black fascia, inset displays and round LED controls) are included for Presto, Tufty and Web Remote. No separate theme file is required. The existing standard view remains available. Choose the remote's theme under its device display/illumination settings, or through Web Remote's appearance control. Set VELVET's violet-white, red or blue LED colour centrally under **My Home → System → Theme extensions**. The CURNT. punctuation indicates connection status; warnings remain visible. In the Presto device profile, select the full-cover music display for large artwork and the lower control bank.

### Playback
A supported media start opens the player immediately with a pending indication, until matching playback is confirmed or an error is reported. The optional Spotify speaker activation grant is separate per account (Integrations → Spotify accounts → Automatic speaker activation). It can reactivate eligible known Raumfeld/Teufel single-room devices after identity and idle-state checks. It is not part of backups; the short-lived streaming token is sent over local HTTP only to the verified speaker. Use a trusted LAN; if activation fails, connect with the official Spotify app.

### Home diagnostics
Use **My Home → Overview → Temporarily unavailable devices** to identify devices that are intentionally powered off or unavailable at times, regardless of type. This does not suppress genuine integration outages, low battery warnings or failed commands.

### CURNT.AV — experimental
Optional room activities, start/stop sequences and IR remain experimental. Test each configured step and use suitable hardware. Commands sent are not proof that the physical appliance reached the desired state. Hardware validation and universal compatibility remain outstanding.

### Updates and other features
Update the master first, then the remotes; verify the reported installed device version. Preserve existing configuration and credentials. See [the existing 0.8.2 feature guide](CURNT_0.8.2_GUIDE.md) for logical speakers, room setup, listening series, sleep timers and other established functions, and [the integration reference](INTEGRATIONS.en.md) for current provider capabilities and limitations.

The private native Android app (0.1.2) is not part of the public release. Only Raumfeld multiroom has been tested on physical hardware; all other multiroom systems remain untested.

## Online-Update ab 0.8.3ht1 / Online updates from 0.8.3ht1

Nach „Update installieren“ bleibt die Statusseite bis zum bestätigten Neustart geöffnet; anschließend kehrt CURNT automatisch zu System zurück. Bei einer fehlgeschlagenen Installation wird nicht automatisch neu gestartet. Details: [Installation](INSTALLATION.md).

After selecting Install update, the status view stays open until the reboot and service start are confirmed, then returns to System. Failed installation does not trigger a reboot. See [Installation](INSTALLATION.md).
