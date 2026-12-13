from __future__ import annotations

"""Safe web-interface localization.

The previous implementation performed substring replacement on finished HTML.
That could mutate unrelated words (for example a short German token embedded
inside a longer word).  This module deliberately translates complete HTML text
nodes and selected human-facing attributes only.  The catalog therefore acts
like a small gettext message catalog: exact messages in, localized messages out.
"""

from html import escape
from html.parser import HTMLParser
import json
import re

from curnt.web_setup_assets import EN_REPLACEMENTS


# English is deliberately authored, not machine-generated.  Existing curated
# translations live in web_setup_assets; complete-message corrections
# and missing UI copy here without permitting substring translation.
EN_MESSAGES: dict[str, str] = dict(EN_REPLACEMENTS)
EN_MESSAGES["Entwickler"] = "Developer"
EN_MESSAGES["Name dieser CURNT-Instanz."] = "Name of this CURNT instance."
EN_MESSAGES["Timer-Konfiguration gespeichert."] = "Timer configuration saved."
EN_MESSAGES.update({
    "Wartungsmodus": "Maintenance mode",
    "Wartungsmodus aktivieren": "Enable maintenance mode",
    "Wartungsmodus beenden": "End maintenance mode",
    "Aktivieren ausstehend": "Enable pending",
    "Beenden ausstehend": "Disable pending",
    "Aktiv": "Active",
    "Inaktiv": "Inactive",
    "Hält diesen ESP für Diagnose, Kalibrierung und Firmware-Updates wach. Die Änderung wird beim nächsten regulären Kontakt übernommen; der Master weckt den Akku-Node nicht zusätzlich.": "Keeps this ESP awake for diagnostics, calibration, and firmware updates. The change takes effect on the next regular contact; the master does not wake the battery node separately.",
})

EN_MESSAGES.update({
    "Dieses CURNT": "This CURNT",
    "Name, Standort und Aufgabe dieses Geräts. Die Sprache gilt für Webinterface und E-Paper.": "Name, location and purpose of this device. The selected language applies to both the web interface and E-Paper.",
    "Wie soll dieses CURNT verwendet werden?": "How should this CURNT be used?",
    "Zentrales CURNT / Master": "Central CURNT / master",
    "Weiteres CURNT-Display / Satellite": "Additional CURNT display / satellite",
    "Das zentrale CURNT verwaltet Daten, Module und verbundene Displays. Ein weiteres CURNT-Display übernimmt diese Konfiguration später vom Master.": "The central CURNT manages data, modules and connected displays. An additional CURNT display receives this configuration from the master.",
    "Erscheint auch auf dem Splashscreen.": "Also appears on the splash screen.",
    "Raum oder Standort dieses CURNT.": "Room or location of this CURNT.",
    "Beschreibe nur die Hardware, die tatsächlich an diesem CURNT angeschlossen ist. Technische Feineinstellungen können später unter Gerät geändert werden.": "Select only the hardware physically connected to this CURNT. Technical details can be adjusted later under Device.",
    "Die Grundinstallation ist bereit. Overview ist der Standard; Anzeige, Regeln und Module können anschließend gezielt angepasst werden.": "Initial setup is ready. Overview is the default; display behavior, rules and modules can be adjusted afterwards.",
    "Overview wird als Standard eingerichtet.": "Overview will be configured as the default.",
    "Weitere Anzeige- und Moduloptionen bleiben bewusst außerhalb des Erstassistenten.": "Additional display and module options are intentionally kept out of initial setup.",
    "Als Nächstes mit dem Master koppeln.": "Next, pair this CURNT with the master.",
    "Die physische Hardware dieses CURNT bleibt lokal konfiguriert.": "The physical hardware of this CURNT remains locally configured.",
    "Grundinstallation abschließen": "Finish initial setup",
    "Kein bestehender CURNT-Master gefunden.": "No existing CURNT master found.",
    "Du kannst normal fortfahren. Falls Discovery im Netzwerk blockiert ist, bleibt die manuelle Verbindung später möglich.": "You can continue normally. If discovery is blocked on the network, manual pairing remains available later.",
    "Beleuchtung bei aktivem HA-Ereignis": "Lighting while the Home Assistant event is active",
    "Im aktiven Nachtmodus bleibt dieses Ereignislicht immer aus. Helligkeit, LED-Muster und Stromlimit stammen aus der bestehenden Beleuchtungskonfiguration.": "This event lighting always stays off during active night mode. Brightness, LED pattern and power limit come from the existing lighting configuration.",
})

EN_MESSAGES.update({
    "Spotify-Zugang zentral einrichten. Die Modulkonfiguration wählt anschließend nur die Datenquelle. Spotify benötigt eine eigene Developer-App und eine dort registrierte Redirect-URI. Bei HTTP ist nur eine Loopback-URI zulässig.": "Configure Spotify access centrally. Module configuration then selects only the data source. Spotify requires a separate developer app with a registered redirect URI. With HTTP, only a loopback URI is allowed.",
})

EN_MESSAGES.update({
    "Systemzeitzone": "System time zone",
    "Ändert bei diesem Gerät auch die Zeitzone des Betriebssystems; es gibt keine separate CURNT-Zeitzone.": "Also changes the operating system time zone on this device; CURNT does not maintain a separate time zone.",
    "Der gespeicherte Token wird niemals im Browser angezeigt. Einen neuen Token erstellst du in Home Assistant unter Benutzerprofil → Sicherheit → Long-Lived Access Tokens.": "The stored token is never shown in the browser. Create a new token in Home Assistant under User profile → Security → Long-Lived Access Tokens.",
    "Home-Assistant-Hilfe öffnen ↗": "Open Home Assistant help ↗",
})
EN_MESSAGES.update({
    "CURNT-Zugangsdaten": "CURNT credentials",
    "Benutzername oder Passwort ändern": "Change username or password",
    "Wo finde ich die PrusaLink-Zugangsdaten?": "Where do I find my PrusaLink credentials?",
    "Allgemeine Einstellungen": "General settings",
    "Tasten": "Buttons",
    "Display": "Display",
    "Beleuchtung": "Lighting",
    "Anzahl und Position der lokal angeschlossenen TTP223-Sensoren.": "Number and position of the TTP223 sensors connected to this device.",
    "Nur Einstellungen für die tatsächlich angeschlossene Front- oder Effektbeleuchtung.": "Settings for the front or effect lighting physically connected to this device.",
    "Optionale Front- oder Effektbeleuchtung dieses Geräts.": "Optional front or effect lighting connected to this device.",
    "Lokal angeschlossene TTP223-Sensoren und ihre GPIOs.": "TTP223 sensors connected to this device and their GPIOs.",
    "Ansichten": "Views",
    "Ansichten sind Container für Inhaltsmodule. Sie bestimmen nur wann, mit welcher Priorität und wie viele Module gemeinsam angezeigt werden.": "Views define when content is shown, its priority, and how many modules may appear together.",
    "Anzeige Design": "Display mode",
    "Standard: informationsreicher Aufbau mit mehreren relevanten Informationen.": "Shows several relevant pieces of information at once.",
    "Single Focus: große Sora-Typografie, starke Reduktion, keine Karten, Icons oder Rahmen.": "Single focus with large Sora typography and a deliberately minimal layout.",
    "Reguläres Refreshintervall": "Regular refresh interval",
    "Overview: festes Zeitraster, Standard 5 Minuten. Die kürzeste Auswahl richtet sich nach dem angeschlossenen Panel; ein unverändertes Bild wird nicht geschrieben. CURNT Mode bleibt triggergesteuert.": "Overview follows a fixed schedule (5 minutes by default). The shortest available interval depends on the connected panel, and unchanged frames are never written. CURNT Mode remains event-driven.",
    "Dieses CURNT": "This CURNT",
    "Name dieses CURNT": "CURNT name",
    "Raum": "Room",
    "Betriebsmodus": "Operating mode",
    "Lokale Hardware": "Local hardware",
    "Diese Angaben beschreiben ausschließlich die tatsächlich an diesem CURNT angeschlossene Hardware. Der Master kann sie nicht überschreiben; nach einer Änderung meldet der Node eine neue Capability-Revision.": "These settings describe only the hardware physically connected to this CURNT. The master cannot overwrite them; hardware changes are reported as a new capability revision.",
    "LED-GPIO": "LED GPIO",
    "LED-Anzahl": "LED count",
    "Rechte Seite – Start": "Right side – start",
    "Rechte Seite – Ende": "Right side – end",
    "Oben – Start": "Top – start",
    "Oben – Ende": "Top – end",
    "Linke Seite – Start": "Left side – start",
    "Linke Seite – Ende": "Left side – end",
    "Unten – Start": "Bottom – start",
    "Unten – Ende": "Bottom – end",
    "Physische LED-Nummer; 0/0 = keine LEDs auf dieser Seite.": "Physical LED number; 0/0 means there are no LEDs on this side.",
    "0/0 = keine LEDs auf dieser Seite.": "0/0 means there are no LEDs on this side.",
    "Start > Ende ist erlaubt und beschreibt die entgegengesetzte Verkabelungsrichtung.": "Start > end is allowed and represents the opposite wiring direction.",
    "Start > Ende kehrt die physische Richtung dieser Seite um.": "Start > end reverses the physical direction of this side.",
    "GPIO links": "Left GPIO",
    "GPIO rechts": "Right GPIO",
    "CURNT-Verbund": "CURNT cluster",
    "Master-Epoch": "Master epoch",
    "CURNT-Satellite entfernen": "Remove CURNT satellite",
    "Das Entfernen des CURNT-Satellites wurde nicht bestätigt.": "Removing the CURNT satellite was not confirmed.",
    "CURNT-Satellite wurde entfernt.": "CURNT satellite was removed.",
    "Master-Übergabe wartet auf ein bestätigtes aktuelles DR-Backup.": "Master handover is waiting for a confirmed current disaster-recovery backup.",
    "Home Assistant, DisplayConfig, Module, Prioritäten, Zeit-/Triggerlogik und Rendering werden zentral vom aktiven Master geführt. Die physische Hardware dieses Geräts bleibt lokal.": "Home Assistant, display configuration, modules, priorities, timing, triggers and rendering are managed by the active master. This device continues to own its physical hardware.",
    "Vom Master verwaltet": "Managed by the master",
    "Sprache": "Language",
    "Lokaler Webzugang": "Local web access",
    "System speichern": "Save system settings",
    "Webzugang speichern": "Save web access",
    "Änderungen speichern": "Save changes",
    "Ausfallsicherung": "Failover",
    "Notfallübernahme": "Emergency takeover",
    "Nur verwenden, wenn der bisherige Master ausgeschaltet oder dauerhaft nicht erreichbar ist. Durch die Übernahme wird dieses CURNT neuer Master des Verbunds.": "Use only when the current master is powered off or permanently unavailable. Taking over makes this CURNT the new master of the cluster.",
    "Ich bestätige, dass der bisherige Master nicht mehr aktiv sein soll.": "I confirm that the previous master must no longer remain active.",
    "MASTER IM NOTFALL ÜBERNEHMEN": "TAKE OVER AS MASTER",
    "Dieses CURNT ist als Standby autorisiert. Die Notfallübernahme wird erst angeboten, wenn ein gültiges Disaster-Recovery-Backup bestätigt gespeichert wurde.": "This CURNT is authorized as a standby. Emergency takeover becomes available only after a valid disaster-recovery backup has been confirmed.",
    "Verbindung reparieren": "Repair connection",
    "Nur verwenden, wenn dieser Satellite seinen Master noch kennt, der Master ihn aber nicht mehr anzeigt. Es wird nur die gesicherte Vertrauensbeziehung erneuert; die Display-Konfiguration bleibt erhalten.": "Use this only if the satellite still knows its master but no longer appears there. Only the trusted pairing is renewed; display configuration is preserved.",
    "Reparatur-Code erzeugen": "Generate repair code",
    "Pairing-Code für diesen Satellite": "Pairing code for this satellite",
    "Erzeuge den einmaligen Code hier und gib ihn anschließend am aktiven Master ein.": "Generate a one-time code here, then enter it on the active master.",
    "Verbindungs-Code erzeugen": "Generate pairing code",
    "CURNT-Geräte können sich nur während eines geöffneten Pairing-Fensters koppeln.": "CURNT devices can pair only while a pairing window is open.",
    "Gekoppelt – Master nicht erreichbar": "Paired — master unavailable",
    "Nicht gekoppelt": "Not paired",
    "Verbunden": "Connected",
    "Standby-Master": "Standby master",
    "Ein Standby wird nur über die ausdrücklich bestätigte Notfallübernahme zum Master.": "A standby becomes master only through an explicitly confirmed emergency takeover.",
    "Ein normaler Satellite kann sich nicht selbst zum Master machen.": "A regular satellite cannot promote itself to master.",
    "Name, Raum und physische Hardware gehören zu diesem Gerät und werden lokal verwaltet. Anzeige, Module, Regeln und Inhalte bleiben Master-Wahrheit.": "Name, room and physical hardware belong to this device and are managed locally. Display content, modules and rules remain master-owned.",
    "Hardware wird an diesem CURNT eingerichtet.": "Hardware is configured on this CURNT.",
    "Panel, Orientierung, GPIOs, Tasten und LED-Typ sind Node-Eigentum und hier nur lesbar. Das reguläre Prüfintervall bleibt Master-Konfiguration.": "Panel, orientation, GPIOs, buttons and LED type belong to the node and are read-only here. The regular refresh interval remains master-managed.",
    "Reguläres Prüfintervall": "Regular refresh interval",
    "Sie bearbeiten gerade das Gerät": "You are editing",
    "Anzeige, Module, Bedingungen, Zeiten und Refresh gehören zu diesem Display. Home-Assistant-Verbindung, Integrationen und Entitätsquellen bleiben verbundweit und werden nicht pro Display dupliziert.": "Display mode, modules, conditions, timing and refresh settings belong to this display. Home Assistant, integrations and entity sources are shared across the cluster.",
    "Nachtmodus": "Night mode",
    "CURNT Mode – Tasten": "CURNT Mode — buttons",
    "Linke Taste": "Left button",
    "Rechte Taste": "Right button",
    "Bedienung": "Controls",
    "Linke Taste": "Left button",
    "Rechte Taste": "Right button",
    "Signalart": "Signal type",
    "Aktiv bei HIGH": "Active HIGH",
    "Aktiv bei LOW": "Active LOW",
    "Entprellzeit": "Debounce time",
    "Doppeltipp-Zeitfenster": "Double-tap window",
    "Zwischenfeedback": "Hold feedback delay",
    "WLAN-QR-Code anzeigen": "Show Wi-Fi QR code",
    "QR-Code auf dem Display testen": "Test QR code on display",
    "Offenes WLAN": "Open network",
    "Leer lassen, um das gespeicherte Passwort zu behalten": "Leave blank to keep the saved password",
    "Das gespeicherte Passwort wird niemals im Browser angezeigt.": "The saved password is never shown in the browser.",
    "Optionaler Raum oder Standort. Mehrere CURNTs dürfen denselben Raum verwenden.": "Optional room or location. Multiple CURNTs may share the same room.",
    "Name dieser CURNT-Instanz; erscheint auch auf dem Splashscreen.": "Name of this CURNT; it also appears on the splash screen.",
    "Die Verbundrolle wird durch Pairing und Master-Authority bestimmt, nicht durch dieses Formular.": "Cluster role is determined by pairing and master authority, not by this form.",
    "Die Weboberfläche wechselt sofort. Das E-Paper übernimmt die Sprache beim nächsten regulären Update.": "The web interface switches immediately. The E-Paper uses the new language on its next regular update.",
    "Täglicher Neustart nach der Sleep-Phase": "Daily restart after the sleep period",
    "Empfohlen für 24/7-Betrieb. CURNT startet einmal täglich direkt nach Ende der Nachtpause neu.": "Recommended for 24/7 use. CURNT restarts once a day immediately after the night period ends.",
    "Alles läuft.": "Everything is running.",
    "Zickt.": "Acting up.",
    "Kaputt.": "Broken.",
    "KNOWN BUG": "KNOWN ISSUE",
    "Wert": "Value",
    "Unverändert lassen": "Leave unchanged",
    "Ziehen zum Sortieren": "Drag to reorder",
    "AN": "ON",
    "AUS": "OFF",
    "Nicht gemeldet": "Not reported",
    "Diese Tests betreffen ausschließlich die lokal angeschlossene Hardware dieses Satellites.": "These tests affect only the hardware physically connected to this satellite.",
    "Nur für Fehlersuche oder Support.": "For troubleshooting or support only.",
    "Morgenreport verwenden": "Use morning report",
    "Tagesansicht verwenden": "Use day view",
    "Abendreport verwenden": "Use evening report",
    "Vorschau": "Preview",
    "Konfigurieren": "Configure",
    "Anzeige-Bedingungen": "Display conditions",
    "Verbund": "Cluster",
    "Language / Sprache": "Language",
    "Sprache / Language": "Language",
    "Priorität & Aktualisierung": "Priority & refresh",
    "CURNT-Verbund & Sprache": "CURNT cluster & language",
    "Modul nimmt an Auswahl und Rendering teil": "Module participates in selection and rendering",
    "Waveshare 7.5\" V2 – 800×480; Treiber fehlt": "Waveshare 7.5\" V2 – 800×480; driver missing",
    "Beschreibe dein gewünschtes Modul. CURNT erzeugt daraus einen technischen Prompt, den du per Copy & Paste in eine KI geben kannst. Der Prompt enthält automatisch die CURNT-API, die aktuelle Hardwareklasse und ihre Grenzen.": "Describe the module you want. CURNT turns it into a technical prompt you can copy into an AI tool. The prompt automatically includes the CURNT API, current hardware class and its limits.",
    "Prüfen & fertig": "Review & finish",
    "CURNT einrichten": "Set up CURNT",
    "Ist dies eine neue Installation oder möchtest du eine vorhandene CURNT-Konfiguration wiederherstellen?": "Are you setting up a new CURNT or restoring an existing configuration?",
    "CURNT Schritt für Schritt neu einrichten.": "Set up a new CURNT step by step.",
    "CURNT-Backup-ZIP auswählen. Bei vollständigem Backup wird der restliche Assistent übersprungen.": "Choose a CURNT backup ZIP. A complete backup skips the remaining setup steps.",
    "CURNT hat direkt nach deiner Entscheidung für eine neue Installation im lokalen Netzwerk nach einem bestehenden Verbund gesucht.": "After you chose a new installation, CURNT searched the local network for an existing cluster.",
    "Kein bestehender CURNT-Master gefunden.": "No existing CURNT master found.",
    "Du kannst normal fortfahren. Falls Discovery im Netzwerk blockiert ist, bleibt die manuelle Verbindung später möglich.": "You can continue normally. If network discovery is blocked, you can still connect manually later.",
    "Nur Dinge, die CURNT nicht zuverlässig selbst erkennen kann. Raspberry-Pi-Modell, Architektur, Betriebssystem, Python, SPI und GPIO-Backend werden automatisch behandelt.": "Only settings CURNT cannot detect reliably are shown here. Raspberry Pi model, architecture, operating system, Python, SPI and the GPIO backend are handled automatically.",
    "Wird lokal gespeichert und bereits auf dem Splashscreen angezeigt, bevor Netzwerk verfügbar ist.": "Stored locally and shown on the splash screen even before the network is available.",
    "Optionaler Raum oder Standort dieses CURNT. Mehrere CURNTs dürfen denselben Raum verwenden.": "Optional room or location for this CURNT. Multiple CURNTs may share the same room.",
    "Ein Satellite gehört nach der Kopplung zum gewählten Verbund. Ein Masterwechsel erfolgt ausschließlich über einen zuvor autorisierten Standby und die bestätigte Notfallübernahme.": "After pairing, a satellite belongs to the selected cluster. Master changes happen only through a previously authorized standby and a confirmed emergency takeover.",
    "Beim Master optional. Ohne Haken arbeitet CURNT headless und steuert nur Remote-Displays.": "Optional on the master. When disabled, CURNT runs headless and controls remote displays only.",
    "Nur relevant, wenn an diesem Pi tatsächlich ein lokales E-Paper hängt.": "Relevant only when this Pi actually has a local E-Paper connected.",
    "Systemzeitzone automatisch erkannt:": "System time zone detected automatically:",
    "Home-Assistant-Adresse ändern": "Change Home Assistant address",
    "Wähle nur, was du verwenden möchtest. CURNT ordnet bekannte Home-Assistant-Integrationen und Entitäten später automatisch zu; keine Entity-IDs im Erstsetup.": "Choose only what you want to use. CURNT matches known Home Assistant integrations and entities later; no entity IDs are required during initial setup.",
    "nicht geprüft": "not checked",
    "Nur die grundlegende Designentscheidung. Zeitfenster, Prioritäten und weitere Moduldetails starten mit sinnvollen Defaults und können später geändert werden.": "Choose only the basic display mode here. Time windows, priorities and other module details start with sensible defaults and can be adjusted later.",
    "Sichere Refresh-Untergrenzen werden aus Display und Modul abgeleitet und hier nicht verändert.": "Safe refresh limits are derived from the display and module and are not changed here.",
    "Prüfen & fertig": "Review & finish",
    "CURNT hat alles automatisch übernommen, was zuverlässig aus dem System ermittelt werden konnte.": "CURNT has automatically applied everything it could reliably determine from the system.",
    "Danach zuerst die Module konfigurieren.": "Next, configure your modules.",
    "Bis mindestens ein Modul vollständig eingerichtet ist, zeigt das Display einen entsprechenden CURNT-Hinweis.": "Until at least one module is fully configured, the display shows a CURNT setup notice.",
    "keine Konflikte": "no conflicts",
    "Alle installierten Module mit den tatsächlich wirksamen gemeinsamen und modulspezifischen Regeln.": "All installed modules with the common and module-specific rules currently in effect.",
    "Modul wird nicht angezeigt": "Module is not shown",
    "keine": "none",
    "Position in der sichtbaren Modul-Playlist": "Position in the visible module playlist",
    "Begrenzt die Overview-Zeitfenster": "Limits the Overview time windows",
    "Mindestdauer einer gewählten Anzeige": "Minimum duration of a selected view",
    "Prüfintervall": "Evaluation interval",
    "Reguläres Daten-/Auswahlintervall": "Regular data/selection interval",
    "E-Paper schreibt nur bei sichtbarer Änderung": "E-Paper writes only when the visible frame changes",
    "Kann eine vorgezogene Modulprüfung auslösen": "Can trigger an early module evaluation",
    "Zusätzliche Home-Assistant-Bedingungen vor der Anzeige": "Additional Home Assistant conditions before display",
    "Warnungen besitzen feste Systempriorität": "Warnings have fixed system priority",
    "50–59 % startet kein neues Fenster": "50–59% does not start a new window",
    "50–59 % hält ein laufendes Fenster offen": "50–59% keeps an active window open",
    "Lüften": "Ventilation",
    "Draußen muss mindestens so viel kälter sein": "Outside must be at least this much cooler",
    "Darüber keine Lüftungsempfehlung": "No ventilation recommendation above this value",
    "Regen berücksichtigen": "Consider rain",
    "Regen hat keinen Einfluss auf die Lüftungsempfehlung": "Rain does not affect the ventilation recommendation",
    "Zeitraum für bis/ab-Empfehlungen": "Time horizon for until/from recommendations",
    "Am Horizont wird kein künstliches Ende erfunden": "No artificial end time is invented at the horizon",
    "Durchgehend kühler Forecast": "Consistently cool forecast",
    "Keine Lüftungsempfehlung": "No ventilation recommendation",
    "Nur wenn der vollständige Prognosezeitraum unter 19 °C bleibt": "Only when the complete forecast period stays below 19 °C",
    "Steuert die hervorgehobene Regenaussage": "Controls the highlighted rain statement",
    "Wind wird erst ab dieser Schwelle hervorgehoben": "Wind is highlighted only above this threshold",
    "Sichert CURNT-Konfiguration, Zugangsdaten, Display-/Node-Registry sowie alle über den Modulbaukasten hinzugefügten Module inklusive ihrer Konfiguration als private ZIP-Datei. Das Backup kann sensible Tokens und Pairing-Secrets enthalten.": "Creates a private ZIP containing CURNT configuration, access credentials, the display/node registry, and all modules added through Module Builder with their settings. The backup may contain sensitive tokens and pairing secrets.",
    "Backup hochladen und wiederherstellen": "Upload and restore backup",
    "Raspberry-Pi-Modell": "Raspberry Pi model",
    "Architektur": "Architecture",
    "Freier Speicher": "Free storage",
    "nicht aktiv": "not active",
    "Treiber fehlt": "driver missing",
    "WLAN-QR-Unterstützung": "Wi-Fi QR support",
    "installiert": "installed",
    "GPIO-Belegung": "GPIO assignment",
    "Modul als CURNT-Bundle oder ZIP auswählen bzw. den Bundle-Text einfügen.": "Choose a CURNT bundle or ZIP, or paste the bundle text.",
    "CURNT prüft Aufbau und erlaubte Funktionen vor der Installation.": "CURNT validates the bundle structure and allowed capabilities before installation.",
    "Nach der Installation das Modul aktivieren und die benötigten Home-Assistant-Sensoren/Felder zuordnen.": "After installation, enable the module and map the required Home Assistant sensors and fields.",
    "Optional bis zu zwei Refresh-Trigger aus den im Modul definierten Sensoren wählen. Das konfigurierte Modulintervall bleibt die maximale Aktualisierungsfrequenz.": "Optionally choose up to two refresh triggers from sensors defined by the module. The configured module interval remains the maximum update frequency.",
    "Das Modul über die Vorschau testen. CURNT Mode verwendet die CURNT-Darstellung, Overview Mode die Overview-Darstellung.": "Test the module in Preview. CURNT Mode uses the CURNT layout; Overview Mode uses the Overview layout.",
    "Modul mit KI erstellen": "Create module with AI",
    "Beschreibe dein gewünschtes Modul. CURNT erzeugt daraus einen technischen Prompt, den du per Copy & Paste in eine KI geben kannst. Der Prompt enthält automatisch die CURNT-API, die aktuelle Hardwareklasse und ihre Grenzen.": "Describe the module you want. CURNT turns it into a technical prompt you can copy into an AI tool. The prompt automatically includes the CURNT API, current hardware class and its limits.",
    "Was soll das Modul tun?": "What should the module do?",
    "Benötigte Sensoren / Entities": "Required sensors / entities",
    "Ausgabe der HA-Entities": "Home Assistant entity output",
    "Welche Daten sollen daraus angezeigt werden?": "Which data should be shown?",
    "Was soll auf dem E-Paper zu sehen sein?": "What should appear on the E-Paper?",
    "Darstellungen und Ansichten": "Layouts and views",
    "Fachliche Zustände / Fälle": "Functional states / cases",
    "Verhalten bei unknown / unavailable / fehlenden Attributen": "Behavior for unknown, unavailable or missing attributes",
    "Optional. Diese Bedingungen entscheiden, ob das Modul überhaupt als Anzeige-Kandidat auftreten darf. Maximal zwei Bedingungen gelten nur für dieses Modul.": "Optional. These conditions determine whether the module is eligible to be shown. Up to two conditions apply only to this module.",
    "Verknüpfung": "Condition logic",
    "UND": "AND",
    "ODER": "OR",
    "Wenn keine Bedingung angegeben wird, darf das Modul entsprechend Aktivierung, Ansicht und Priorität regulär erscheinen.": "Without a condition, the module may appear normally according to its enabled state, view and priority.",
    "Welche Änderungen sollen einen zeitnahen Refresh auslösen?": "Which changes should trigger a prompt refresh?",
    "Gewünschte Sichtbarkeitsdauer / Verhalten nach Trigger": "Desired visibility duration / behavior after trigger",
    "Formatierung und Abhängigkeiten": "Formatting and dependencies",
    "Zusätzliche Abhängigkeit / Dokumentation": "Additional dependency / documentation",
    "Kein LED-Effekt": "No LED effect",
    "LED-Effekt gewünscht": "Use an LED effect",
    "Gewünschter Effekt": "Desired effect",
    "Wann soll der Effekt laufen?": "When should the effect run?",
    "Ohne geeignete LED-Hardware": "Without suitable LED hardware",
    "Modul trotzdem ohne Effekt anzeigen": "Show the module without the effect",
    "Adressierbare LEDs als Voraussetzung markieren": "Require addressable LEDs",
    "CURNT erlaubt Zusatzmodulen keinen direkten GPIO-Zugriff. Die Ziel-KI darf ausschließlich die dokumentierte CURNT-LED-Abstraktion und freigegebene Effekte verwenden.": "CURNT does not allow add-on modules direct GPIO access. Generated modules may use only the documented CURNT LED abstraction and approved effects.",
    "Nur selbst hinzugefügte Module können hier wieder entfernt werden. Mitgelieferte CURNT-Module sind nicht löschbar.": "Only modules you added yourself can be removed here. Built-in CURNT modules cannot be deleted.",
    "Füge einen vollständigen Block im Format": "Paste a complete block in the format",
    "ein. Dieser Weg funktioniert auch bei begrenzten Datei-Uploads.": ". This method also works when file uploads are restricted.",
    "ZIP prüfen und installieren": "Validate and install ZIP",
    "ist der vollständige technische Vertrag hinter dem Formular. Er beschreibt API 2, Bedingungen, Refresh, LED-Effekte, Hardwaregrenzen, Datenschutz und Tests.": "is the complete technical contract behind this form. It covers API 2, conditions, refresh behavior, LED effects, hardware limits, privacy and tests.",
    "bleibt als importierbares Referenzmodul enthalten.": "remains included as an importable reference module.",
    "Was ist neu?": "What's new?",
    "Raspberry-Pi-Issue öffnen ↗": "Open Raspberry Pi issue ↗",
    "Kann insbesondere auf Pi Zero/W/WH den Systemstart deutlich verzögern. Das Problem liegt außerhalb von CURNT.": "Can significantly delay startup, especially on Pi Zero/W/WH. This issue is outside CURNT.",
    "CURNT benötigt cloud-init nicht. Auf einigen Raspberry-Pi-OS-Installationen kann der Dienst den Systemstart zusätzlich deutlich verzögern. Zum Deaktivieren:": "CURNT does not require cloud-init. On some Raspberry Pi OS installations it can add substantial startup delay. To disable it:",
    "Eigenständig": "Standalone",
    "Einzelgerät, Multi und headless Master verwenden jetzt dieselbe Displayarchitektur.": "Standalone, multi-display and headless-master setups now share the same display architecture.",
    "Displayauswahl und per-Display-Konfiguration funktionieren jetzt tatsächlich bis zur Runtime.": "Display selection and per-display configuration now carry through to the runtime.",
    "Remote-Displays werden individuell gerendert; unveränderte Frames werden nicht erneut übertragen.": "Remote displays are rendered individually, and unchanged frames are not sent again.",
    "DoubleheavenMono nutzt wieder die kanonische, für beide Heaven identische Strichgeometrie.": "DoubleheavenMono again uses the canonical stroke geometry shared by both Heaven symbols.",
    "Hardware, lokale Bedienung und die Displays im CURNT-Verbund.": "Hardware, local controls and displays in the CURNT cluster.",
    "Tasten, Aktionen und WLAN-QR-Code": "Buttons, actions and Wi-Fi QR code",
    "Pairing, Status und Standby-Notfallvorsorge": "Pairing, status and standby failover",
    "← Gerät": "← Device",
    "Deaktivieren, wenn dieses CURNT als headless Master ohne eigenes E-Paper arbeitet. Remote-Displays bleiben davon unberührt.": "Disable this when CURNT runs as a headless master without a local E-Paper. Remote displays are unaffected.",
    "Das Panel ist eine Hardwareeigenschaft dieses Displays; „kein lokales Display“ ist kein eigener Paneltyp mehr.": "The panel is a hardware property of this display; “no local display” is no longer represented as a panel type.",
    "Rev2.2 / älter": "Rev2.2 / older",
    "Rev2.3 verwendet BCM18 als separaten PWR-Pin.": "Rev2.3 uses BCM18 as a separate PWR pin.",
    "Querformat ist vorgesehen, aber noch nicht verfügbar.": "Landscape is planned but not available yet.",
    "Keine LEDs": "No LEDs",
    "WS2812 – RGB und Effekte": "WS2812 — RGB and effects",
    "SK6812 – RGBW/RGBWW und Effekte": "SK6812 — RGBW/RGBWW and effects",
    "Fortschritt läuft in Gegenrichtung, wenn die LED-Verkabelung dies erfordert.": "Reverse the progress direction when required by the LED wiring.",
    "Die Tagesansicht hat kein eigenes Zeitfenster und füllt die Zeit außerhalb von Morgen- und Abendreport.": "Day view has no time window of its own; it fills the time outside the morning and evening views.",
    "CURNT Mode verwendet intern einen immer verfügbaren Single-Focus-Container und benötigt keine dieser Ansichten.": "CURNT Mode uses its own always-available single-focus container and does not depend on these views.",
    "Aktiviere die Inhalte, die CURNT anzeigen darf. Bedingungen gehören ausschließlich zu Inhaltsmodulen.": "Enable the content CURNT may show. Conditions belong to content modules only.",
    "Zeigt Now-Playing-Daten aus Spotify oder Music Assistant.": "Shows now-playing information from Spotify or Music Assistant.",
    "Nur ändern, wenn du die Standardreihenfolge oder technische Aktualisierungsquellen bewusst anpassen möchtest. Die Sicherheitsgrenzen des Displays bleiben unverändert.": "Change these only when you intentionally want to adjust default ordering or technical update triggers. Display safety limits always remain in effect.",
    "Wie bei einer Playlist: nach oben ziehen = höhere Priorität.": "Like a playlist: move an item up to give it higher priority.",
    "Frühestens nach diesem Zeitraum darf das Modul regulär erneut geprüft werden. Ereignis-Trigger dürfen früher neu bewerten; die physische Hardwaregrenze und der finale Bildvergleich bleiben immer wirksam.": "This is the earliest regular re-evaluation interval. Event triggers may evaluate sooner, while the physical hardware limit and final framebuffer comparison always remain in effect.",
    "Keine zusätzliche Änderungsquelle": "No additional update trigger",
    "Keine zweite Änderungsquelle": "No second update trigger",
    "+ Eigenes Modul hinzufügen": "+ Add custom module",
    "Optional bis zu zwei Anzeige-Bedingungen wählen.": "Optionally define up to two display conditions.",
    "Das Modul hier in der Vorschau prüfen und bei Bedarf auf das E-Paper senden.": "Preview the module here and send it to the E-Paper when needed.",
    "Separater Sensor im Innenraum.": "Separate indoor sensor.",
    "Diese Einstellungen beeinflussen nur das Wettermodul im CURNT Mode.": "These settings affect only the weather module in CURNT Mode.",
    "km/h. Unterhalb des Werts bleibt die Ansicht ruhig.": "km/h. Below this value the view remains visually quiet.",
    "Regen bei der Lüftung berücksichtigen": "Consider rain for ventilation",
    "Optional. Ausgeschaltet beeinflusst Regen die Lüftungsempfehlung nicht.": "Optional. When disabled, rain does not affect the ventilation recommendation.",
    "Nach dem Laden der Home-Assistant-Daten erscheinen hier die erkannten Ziele.": "Detected destinations appear here after Home Assistant data has been loaded.",
    "Kein zweiter Verein": "No second team",
    "Warnentität auswählen": "Select warning entity",
    "+ Warnentität hinzufügen": "+ Add warning entity",
    "Bambu Lab Integration für Home Assistant (HACS)": "Bambu Lab integration for Home Assistant (HACS)",
    "Snapmaker U1 Integration für Home Assistant (HACS)": "Snapmaker U1 integration for Home Assistant (HACS)",
    "CURNT bildet die erkannten Druckerdaten auf ein gemeinsames Schema für Status, Fortschritt, Material, Rest-/Fertigstellungszeit sowie Düsen- und Betttemperatur ab.": "CURNT maps detected printer data to a common model for status, progress, material, remaining/finish time, nozzle temperature and bed temperature.",
    "CURNT liest Now-Playing-Daten aus der gewählten Home-Assistant-media_player-Entität.": "CURNT reads now-playing data from the selected Home Assistant media_player entity.",
    "CURNT erkennt passende Spotify- und Music-Assistant-media_player automatisch. Bei mehreren Treffern wählst du den gewünschten Player.": "CURNT automatically detects suitable Spotify and Music Assistant media players. If several are found, choose the player you want to use.",
    "Alle Räume": "All rooms",
    "Optional. Ohne Bedingung darf das Modul immer angeboten werden.": "Optional. Without a condition, the module is always eligible to be shown.",
    "Keine Bedingung": "No condition",
    "ist": "is",
    "ist nicht": "is not",
    "größer als": "greater than",
    "größer/gleich": "greater than or equal to",
    "kleiner als": "less than",
    "enthält": "contains",
    "Zusätzliche Bedingung": "Additional condition",
    "Keine zusätzliche Bedingung": "No additional condition",
    "UND – beide müssen erfüllt sein": "AND — both must match",
    "ODER – eine muss erfüllt sein": "OR — either may match",
    "Für ein Raum-/source-Feld ist": "For a room/source field,",
    "möglich und bedeutet: alle Räume.": "is valid and means all rooms.",
    "Datenstand der Modulerkennung: noch nicht eingelesen ·": "Module discovery data: not loaded yet ·",
    ". Anzeige, Module, Bedingungen, Zeiten und Refresh gehören zu diesem Display. Home-Assistant-Verbindung, Integrationen und Entitätsquellen bleiben verbundweit und werden nicht pro Display dupliziert.": ". Display mode, modules, conditions, timing and refresh settings belong to this display. Home Assistant, integrations and entity sources are shared across the cluster.",
    "SSID und Passwort bleiben in der privaten Konfiguration.": "SSID and password remain in the private configuration.",
    "Der sichtbare Name deines WLANs.": "The visible name of your Wi-Fi network.",
    "Nur aktivieren, wenn die SSID nicht ausgestrahlt wird.": "Enable this only when the SSID is not broadcast.",
    "Hier verwaltest du weitere CURNT-Geräte. Discovery findet Geräte; Erreichbarkeit stammt ausschließlich aus echter authentifizierter Kommunikation.": "Manage additional CURNT devices here. Discovery finds devices; online status comes only from real authenticated communication.",
    "Noch kein CURNT gekoppelt.": "No CURNT devices paired yet.",
    "Neue CURNT-Geräte suchen": "Find CURNT devices",
    "Nur als Fallback, wenn automatische Discovery im LAN nicht funktioniert.": "Use this only as a fallback when automatic LAN discovery does not work.",
    "Hostname oder IP": "Hostname or IP address",
    "Konfiguration übernehmen": "Copy configuration",
    "Ein Masterwechsel erfolgt in Generation 2 ausschließlich über den autorisierten Standby-/Notfallübernahme-Pfad, nicht über ein Rollen-Dropdown.": "In Generation 2, master changes happen only through the authorized standby/emergency-takeover path, never through a role drop-down.",
})

# 0.6.14rc2: general English audit.  These messages are shared by normal
# pages, actions and diagnostics, not only by the first-run wizard.
EN_MESSAGES.update({
    "Fehlermeldung schließen": "Close error message",
    "Schließen": "Close",
    "Zurück zur Oberfläche": "Back to the web interface",
    "Webzugang fehlt. Bitte die Konsolen-Ersteinrichtung ausführen.": "Web access is not configured. Please run initial setup from the local console.",
    "Die beiden neuen Passwörter stimmen nicht überein.": "The two new passwords do not match.",
    "Die Passwörter stimmen nicht überein.": "The passwords do not match.",
    "Bitte eine CURNT-Backup-ZIP auswählen.": "Please select a CURNT backup ZIP.",
    "Backup-Datei ist zu groß.": "The backup file is too large.",
    "Ungültige CURNT-Multi-Rolle.": "Invalid CURNT cluster role.",
    "Bitte das tatsächlich angeschlossene E-Ink-Panel auswählen.": "Please select the E-Ink panel that is actually connected.",
    "Die Systemzeitzone konnte nicht zuverlässig übernommen werden.": "The system time zone could not be applied reliably.",
    "nicht verbunden – später korrigierbar": "not connected – can be corrected later",
    "Änderungen gespeichert.": "Changes saved.",
    "Diagnose-Ereignisse wurden gelöscht.": "Diagnostic events were cleared.",
    "Für dieses CURNT ist keine Beleuchtung eingerichtet.": "Lighting is not configured for this CURNT.",
    "Das ausgewählte CURNT ist nicht erreichbar.": "The selected CURNT is not reachable.",
    "Home Assistant wird am aktiven Master geprüft und konfiguriert.": "Home Assistant is checked and configured on the active master.",
    "Home Assistant wird am Master geprüft und konfiguriert.": "Home Assistant is checked and configured on the master.",
    "Auf einem Satellite sind nur lokale Hardwaretests verfügbar.": "Only local hardware tests are available on a satellite.",
    "Ungültige Home-Assistant-Entity.": "Invalid Home Assistant entity.",
    "Querformat ist in dieser CURNT-Version noch nicht verfügbar.": "Landscape orientation is not available in this CURNT version yet.",
    "Ungültiger Beleuchtungstyp.": "Invalid lighting type.",
    "Ungültige Signalart für TTP223.": "Invalid TTP223 signal type.",
    "Dieses CURNT ist noch nicht vollständig eingerichtet.": "This CURNT has not been fully configured yet.",
    "Diese Aktion ist nur auf dem aktiven CURNT-Master verfügbar.": "This action is available only on the active CURNT master.",
    "Ungültige Geräteidentität beim Pairing.": "Invalid device identity during pairing.",
    "Bitte eine .bin-Firmwaredatei auswählen.": "Please select a .bin firmware file.",
    "Für dieses Firmwareprofil ist aktuell kein gekoppelter ESP32-Node bekannt.": "No paired ESP32 node is currently known for this firmware profile.",
    "Diese lokale Gerätekonfiguration ist nur auf einem Satellite verfügbar.": "This local device configuration is available only on a satellite.",
    "Dieses CURNT ist Master. Sein lokales Display wird direkt angesteuert und benötigt kein Pairing.": "This CURNT is the master. Its local display is controlled directly and does not require pairing.",
    "Unbekanntes CURNT-Gerät.": "Unknown CURNT device.",
    "Nur der aktive Master kann die Masterrolle übergeben.": "Only the active master can hand over the master role.",
    "Die Masterübergabe muss ausdrücklich bestätigt werden.": "Master handover must be explicitly confirmed.",
    "Die Notfallübernahme muss ausdrücklich bestätigt werden.": "Emergency takeover must be explicitly confirmed.",
    "CURNT wurde aus dem Verbund entfernt; das Gerät war nicht erreichbar.": "CURNT was removed from the cluster; the device was not reachable.",
    "Hardwaretest wurde nicht bestätigt.": "The hardware test was not confirmed.",
    "Der Lichttest wurde ohne bestätigte aktive Pixel zurückgemeldet.": "The lighting test returned without any confirmed active pixels.",
    "Der Display-Node hat den Vorschauauftrag nicht vollständig bestätigt.": "The display node did not fully confirm the preview request.",
    "Ungültiger Anzeigemodus.": "Invalid display mode.",
    "Import fehlgeschlagen: Bitte Bundle-Text einfügen oder eine lokale Bundle-Datei auswählen.": "Import failed: paste bundle text or select a local bundle file.",
    "Keine weiteren Gerätedetails gemeldet.": "No additional device details reported.",
    "Bitte unter Gerät → Hardware vervollständigen.": "Please complete this under Device → Hardware.",
    "Einträge": "Entries",
    "Nächster Wake": "Next wake",
    "Geändert": "Changed",
})

_TRANSLATABLE_ATTRS = {"placeholder", "title", "aria-label", "alt"}
_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def message(text: str, language: str) -> str:
    if language != "en":
        return re.sub(r"\bOverview\b", "Übersicht", text) if language == "de" else text
    match = re.fullmatch(r"Startet (.+) vollständig neu\. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar\.", text)
    if match:
        return f"Restarts {match.group(1)} completely. The device will briefly be unavailable."
    translated = EN_MESSAGES.get(text)
    if translated is not None:
        return translated
    match = re.fullmatch(r"Revision (\d+) bestätigt", text)
    if match:
        return f"Revision {match.group(1)} confirmed"
    match = re.fullmatch(r"(.+) in Vorschau anzeigen", text)
    if match:
        return f"Show {message(match.group(1), language)} in preview"
    match = re.fullmatch(r"(.+) konfigurieren", text)
    if match:
        return f"Configure {message(match.group(1), language)}"
    match = re.fullmatch(r"(.+) verschieben", text)
    if match:
        return f"Move {message(match.group(1), language)}"
    match = re.fullmatch(r"(.+) nach oben", text)
    if match:
        return f"Move {message(match.group(1), language)} up"
    match = re.fullmatch(r"(.+) nach unten", text)
    if match:
        return f"Move {message(match.group(1), language)} down"
    match = re.fullmatch(r"(\d+) Anzeige(?:n)? · alle online", text)
    if match:
        count = int(match.group(1))
        return f"{count} {'display' if count == 1 else 'displays'} · all online"
    match = re.fullmatch(r"Neustart für (.+) wurde angefordert\. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar\.", text)
    if match:
        return f"Restart requested for {match.group(1)}. The device will be temporarily unavailable while restarting."
    match = re.fullmatch(r"Wartungsmodus für (.+) vorgemerkt – wird beim nächsten Aufwachen aktiviert\.", text)
    if match:
        return f"Maintenance mode queued for {match.group(1)} – it will be enabled on the next wake."
    match = re.fullmatch(r"Wartungsmodus für (.+) wird beim nächsten Kontakt beendet\.", text)
    if match:
        return f"Maintenance mode for {match.group(1)} will end on the next contact."
    match = re.fullmatch(r"(.+) ist als Stable-Update verfügbar\.", text)
    if match:
        return f"{match.group(1)} is available as a stable update."
    match = re.fullmatch(r"Home Assistant verbunden\. (\d+) Entitäten erkannt\.", text)
    if match:
        return f"Home Assistant connected. {match.group(1)} entities detected."
    match = re.fullmatch(r"Home-Assistant-Verbindung fehlgeschlagen: (.+)", text)
    if match:
        return f"Home Assistant connection failed: {match.group(1)}"
    match = re.fullmatch(r"Home-Assistant-Verbindung nach 3 Versuchen fehlgeschlagen: (.+)", text)
    if match:
        return f"Home Assistant connection failed after 3 attempts: {match.group(1)}"
    match = re.fullmatch(r"Backup aus CURNT (.+) wurde wiederhergestellt\. CURNT übernimmt die Konfiguration neu\.", text)
    if match:
        return f"Backup from CURNT {match.group(1)} was restored. CURNT is reloading the configuration."
    match = re.fullmatch(r"Updateprüfung fehlgeschlagen: (.+)", text)
    if match:
        return f"Update check failed: {match.group(1)}"
    match = re.fullmatch(r"Backup konnte nicht wiederhergestellt werden: (.+)", text)
    if match:
        return f"Backup could not be restored: {match.group(1)}"
    match = re.fullmatch(r"GPIO-Konflikt in der lokalen Hardware: (.+)", text)
    if match:
        return f"GPIO conflict in local hardware: {match.group(1)}"
    match = re.fullmatch(r"Vorschau für (.+) wurde gerendert\.", text)
    if match:
        return f"Preview for {match.group(1)} was rendered."
    match = re.fullmatch(r"Konfiguration für (.+) wurde gespeichert\.", text)
    if match:
        return f"Configuration for {match.group(1)} was saved."
    return text


def _translate_json(value, language: str):
    if isinstance(value, dict):
        return {key: _translate_json(item, language) for key, item in value.items()}
    if isinstance(value, list):
        return [_translate_json(item, language) for item in value]
    if isinstance(value, str):
        # Translate complete diagnostic values, including a semicolon-separated
        # detail where each side is its own stable message.
        direct = message(value, language)
        if direct != value:
            return direct
        if "; " in value:
            return "; ".join(message(part, language) for part in value.split("; "))
        if " – " in value:
            left, right = value.rsplit(" – ", 1)
            translated_right = message(right, language)
            if translated_right != right:
                return left + " – " + translated_right
        return value
    return value


def _translate_text_node(data: str, language: str) -> str:
    if language != "en" or not data.strip():
        return data
    leading = data[: len(data) - len(data.lstrip())]
    trailing = data[len(data.rstrip()):]
    core = data.strip()
    return leading + message(core, language) + trailing


class _LocalizedHTMLParser(HTMLParser):
    def __init__(self, language: str):
        super().__init__(convert_charrefs=True)
        self.language = language
        self.parts: list[str] = []
        self.stack: list[str] = []

    def handle_decl(self, decl: str) -> None:
        self.parts.append(f"<!{decl}>")

    def handle_starttag(self, tag: str, attrs) -> None:
        rendered = []
        for key, value in attrs:
            if value is None:
                rendered.append(key)
                continue
            translated = message(value, self.language) if key in _TRANSLATABLE_ATTRS else value
            if tag == "html" and key == "lang" and self.language == "en":
                translated = "en"
            rendered.append(f'{key}="{escape(translated, quote=True)}"')
        suffix = (" " + " ".join(rendered)) if rendered else ""
        self.parts.append(f"<{tag}{suffix}>")
        if tag not in _VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs) -> None:
        rendered = []
        for key, value in attrs:
            if value is None:
                rendered.append(key)
                continue
            translated = message(value, self.language) if key in _TRANSLATABLE_ATTRS else value
            rendered.append(f'{key}="{escape(translated, quote=True)}"')
        suffix = (" " + " ".join(rendered)) if rendered else ""
        self.parts.append(f"<{tag}{suffix}/>")

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(f"</{tag}>")
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.stack and self.stack[-1] in {"style", "script"}:
            self.parts.append(data)
            return
        if self.language == "en" and self.stack and self.stack[-1] == "pre":
            stripped = data.strip()
            if stripped.startswith("{") or stripped.startswith("["):
                try:
                    payload = json.loads(stripped)
                except (TypeError, ValueError):
                    pass
                else:
                    leading = data[: len(data) - len(data.lstrip())]
                    trailing = data[len(data.rstrip()):]
                    rendered = json.dumps(_translate_json(payload, self.language), ensure_ascii=False, indent=2)
                    self.parts.append(leading + escape(rendered, quote=False) + trailing)
                    return
        self.parts.append(escape(_translate_text_node(data, self.language), quote=False))

    def handle_entityref(self, name: str) -> None:
        self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.parts.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.parts.append(f"<!--{data}-->")

    def handle_pi(self, data: str) -> None:
        self.parts.append(f"<?{data}>")

    def unknown_decl(self, data: str) -> None:
        self.parts.append(f"<![{data}]>")


# 0.6.14rc7: complete the English surface of Module Builder and diagnostics.
# Keep these as exact UI strings; do not introduce broad substring rewriting.
EN_MESSAGES.update({
    "Geräte": "Devices",
    "Anwendungen": "Applications",
    "← Zurück zu Anzeige": "← Back to Display",
    "← Zurück zu Module": "← Back to Modules",
    "Zurück zu den Modulen": "Back to modules",
    "Konfiguration schließen": "Close configuration",
    "Speichern und schließen": "Save and close",
    "Welche Daten soll das Modul verwenden?": "Which data should the module use?",
    "Welche Daten und Einstellungen benötigt das Modul?": "Which data and settings does the module need?",
    "Wo soll das Modul erscheinen?": "Where should the module appear?",
    "Wann soll das Modul erscheinen?": "When should the module appear?",
    "Details zum Modul": "Module details",
    "Sensoren werden beim ersten Speichern für alle Geräte verfügbar. Änderungen für dieses Gerät bleiben gerätespezifisch.": "Sources become available to all devices when first saved. Changes for this device remain device-specific.",
    "Eigene CURNT-Module erstellen und sicher importieren. Installierte Module konfigurierst du anschließend wie mitgelieferte Module unter Anwendungen → Module.": "Create and safely import custom CURNT modules. Configure installed modules like built-in modules under Applications → Modules.",
    "Anwendungen → Module → Eigene Module": "Applications → Modules → Custom modules",
    "Eigene CURNT-Module erstellen und sicher importieren. Installierte Module konfigurierst du anschließend wie mitgelieferte Module unter Anzeige → Module.": "Create and safely import custom CURNT modules. Configure installed modules like built-in modules under Display → Modules.",
    "Beschreiben": "Describe",
    "Formuliere Inhalt, HA-Daten, Darstellung und optionalen LED-Effekt.": "Describe the content, Home Assistant data, presentation and optional LED effect.",
    "Erzeugen & prüfen": "Generate & validate",
    "CURNT erstellt den API-2-Kontext; importierte Bundles werden vor der Installation validiert.": "CURNT creates the API 2 context; imported bundles are validated before installation.",
    "Nach der Installation erscheint das Modul unter Anzeige → Module und wird dort wie ein mitgeliefertes Modul eingerichtet.": "After installation, the module appears under Display → Modules and is configured there like a built-in module.",
    "Nach der Installation erscheint das Modul unter Anwendungen → Module und wird dort wie ein mitgeliefertes Modul eingerichtet.": "After installation, the module appears under Applications → Modules and is configured there like a built-in module.",
    "Modulname": "Module name",
    "Kurzer verständlicher Name": "Short descriptive name",
    "Home-Assistant-Integration": "Home Assistant integration",
    "Name der verwendeten Integration": "Name of the integration used",
    "Beschreibe Zweck und gewünschtes Verhalten in normalen Worten.": "Describe the purpose and desired behavior in plain language.",
    "Liste die benötigten Entities bzw. Sensoren auf. Noch keine privaten Werte als feste Defaults definieren.": "List the required entities or sensors. Do not define private values as fixed defaults.",
    "Hier State und relevante Attribute aus Home Assistant einfügen. Diese Daten dienen nur zum Verstehen der Struktur und dürfen nicht als feste Beispieldaten ins Modul übernommen werden.": "Paste the state and relevant Home Assistant attributes here. These values are only for understanding the structure and must not become fixed sample data in the module.",
    "Noch keine eigenen Module installiert.": "No custom modules installed yet.",
    "Lokaler Systemstatus": "Local system status",
    "Hardwaretests": "Hardware tests",
    "Fehler & Ereignisse": "Errors & events",
    "Keine Diagnose-Ereignisse gespeichert.": "No diagnostic events stored.",
    "Einträge löschen": "Clear entries",
    "Backup herunterladen": "Download backup",
    "Einträge anzeigen": "Show entries",
    "Verbindung und Entitätenerkennung nur hier bewusst erneut prüfen.": "Re-check the connection and entity detection here only when needed.",
    "Diese Angaben sind nur für Fehlersuche oder Support gedacht.": "These details are intended only for troubleshooting or support.",
    "Die Datei wird nur lokal im Browser gelesen und beim Import in das Textfeld übernommen.": "The file is read locally in the browser and copied into the text field for import.",
    "Oder lokale Text-/Bundle-Datei auswählen": "Or choose a local text/bundle file",
    "Praktisch, wenn du den CURNT-Modulvertrag einer externen KI separat übergeben möchtest.": "Useful when you want to provide the CURNT module contract separately to an external AI tool.",
    "Welche Änderungen soll das Modul selbst als Refresh-Ereignis melden?": "Which changes should the module itself report as refresh events?",
    "Ausführbarer Code wird auch in ZIP-Dateien abgelehnt.": "Executable code is rejected in ZIP files as well.",
    "Nur für Fehlersuche oder Support.": "For troubleshooting or support only.",
})

# 0.6.14rc8: final general UI/English audit.  These are still exact complete
# messages or deliberately narrow dynamic patterns; configuration semantics stay untouched.
EN_MESSAGES.update({
    "Display-Vorschau": "Display preview",
    "Keine Vorschau verfügbar – Home-Assistant-Daten neu einlesen.": "No preview available – reload Home Assistant data.",
    "Module sind für diese Ansicht aktiviert. Im Overview Mode werden nicht alle gleichzeitig sichtbar sein.": "Modules are enabled for this view. In Overview Mode, not all of them will necessarily be visible at the same time.",
    "Modul für diese Ansicht aktiviert.": "Module enabled for this view.",
    "Module für diese Ansicht aktiviert.": "Modules enabled for this view.",
    "Ungültige Serverantwort": "Invalid server response",
    "Aktuelle Display-Vorschau": "Current display preview",
    "Vorschau nicht verfügbar": "Preview unavailable",
    "Vorschau konnte nicht gerendert werden": "Preview could not be rendered",
    "Gilt für Morgenreport, Tagesansicht und Abendreport. CURNT Mode ist davon unabhängig.": "Applies to morning report, daytime view and evening report. CURNT Mode is independent of this.",
    "Keine neuen CURNT-Display-Nodes gefunden.": "No new CURNT display nodes found.",
    "Dieser Satellite gehört zu diesem CURNT-Verbund, aber die Master-Verbindung ist unvollständig. Reparatur-Code auf dem Satellite unter System → CURNT-Verbund erzeugen und hier eingeben.": "This satellite belongs to this CURNT cluster, but its master connection is incomplete. Generate a repair code on the satellite under System → CURNT cluster and enter it here.",
    "Reparatur fehlgeschlagen:": "Repair failed:",
    "Pairing fehlgeschlagen:": "Pairing failed:",
    "Update läuft": "Update in progress",
    "Verbindung gestört": "Connection interrupted",
    "Verbindungen gestört": "Connections interrupted",
    "Prüfe …": "Checking …",
    "Node-Suche fehlgeschlagen.": "Node discovery failed.",
    "Das Passwort muss mindestens 10 Zeichen lang sein.": "The password must be at least 10 characters long.",
    "Der Benutzername muss mindestens 3 Zeichen lang sein.": "The username must be at least 3 characters long.",
    "Der Benutzername darf keine Leerzeichen enthalten.": "The username must not contain spaces.",
    "Anfrage ist zu groß.": "Request is too large.",
    "Firmware-Upload ist zu groß oder leer.": "Firmware upload is too large or empty.",
    "Ungültiger Multipart-Upload.": "Invalid multipart upload.",
    "Ungültige oder abgelaufene Formularsitzung.": "Invalid or expired form session.",
    "Home Assistant ist noch nicht eingerichtet.": "Home Assistant has not been configured yet.",
    "Bitte ein E-Ink-Panel auswählen.": "Please select an E-Ink panel.",
    "Bitte erneut anmelden.": "Please sign in again.",
    "Die Aktion ist fehlgeschlagen.": "The action failed.",
    "Aktion fehlgeschlagen": "Action failed",
    "Anzeige-Design gespeichert.": "Display mode saved.",
    "Anzeige und Module werden am Master konfiguriert.": "Display and modules are configured on the master.",
    "ZIP-Datei ist größer als 512 KB.": "ZIP file is larger than 512 KB.",
    "ZIP-Datei konnte nicht gelesen werden.": "ZIP file could not be read.",
    "Das Zusatzmodul ist nicht installiert.": "The add-on module is not installed.",
    "Das Zusatzmodul konnte nicht gelöscht werden.": "The add-on module could not be deleted.",
    "Dieses Zusatzmodul deklariert keine externen Assets.": "This add-on module does not declare external assets.",
    "Das Modul ist nicht installiert.": "The module is not installed.",
    "Das Modul muss vor der Vorschau aktiviert werden.": "The module must be enabled before previewing it.",
    "Renderer lieferte kein Bild.": "Renderer returned no image.",
    "Browser-Vorschau konnte nicht gerendert werden.": "Browser preview could not be rendered.",
    "Die initiale Kontoanlage ist ausschließlich über die lokale Konsole erlaubt.": "The initial account can only be created from the local console.",
    "Benutzername oder Passwort ist falsch.": "Username or password is incorrect.",
    "Das dauerhafte Grundlicht wird am aktiven Master gesteuert.": "Persistent baseline lighting is controlled on the active master.",
    "Backup und Wiederherstellung werden am Master verwaltet.": "Backup and restore are managed on the master.",
    "Unbekannter Test.": "Unknown test.",
    "Diese Konfiguration wird am Master verwaltet.": "This configuration is managed on the master.",
    "Das aktuelle Webpasswort ist nicht korrekt.": "The current web password is incorrect.",
    "Lokale NodeHardware fehlt.": "Local NodeHardware is missing.",
    "GitHub-Zugang wurde entfernt.": "GitHub access was removed.",
    "Bitte einen GitHub-Token eingeben.": "Please enter a GitHub token.",
    "GitHub-Zugang ist nicht eingerichtet.": "GitHub access is not configured.",
    "CURNT-Updates werden am aktiven Master installiert.": "CURNT updates are installed on the active master.",
    "Der GitHub-Zugang wird am aktiven Master eingerichtet.": "GitHub access is configured on the active master.",
    "Nur der aktive Master kann ein anderes CURNT neu starten.": "Only the active master can restart another CURNT.",
    "Stable-Update wurde angefordert. CURNT installiert es im Hintergrund und startet die Dienste anschließend neu.": "Stable update requested. CURNT installs it in the background and then restarts the services.",
    "Manuelle E-Paper-Vorschau angefordert.": "Manual E-Paper preview requested.",
    "Manuelle Vorschau wird an Display-Node gesendet.": "Manual preview is being sent to the display node.",
    "Display-Node hat manuelle Vorschau angenommen.": "Display node accepted the manual preview.",
    "Vorschau wurde vom Display-Node angenommen und wird auf dem E-Paper angewendet. Die normale Anzeige kehrt beim nächsten planmäßigen Refresh zurück.": "The display node accepted the preview and is applying it to the E-Paper. The normal display returns at the next scheduled refresh.",
    "CURNT-Verbundzustand fehlt. cluster.json muss repariert oder aus einem Backup wiederhergestellt werden.": "CURNT cluster state is missing. cluster.json must be repaired or restored from a backup.",
    "CURNT-Adresse und Pairing-Code fehlen.": "CURNT address and pairing code are missing.",
})

class _GermanOverviewHTMLParser(HTMLParser):
    """Preserve markup byte-for-byte except visible Overview labels and accessible text."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts = []
        self.literal = []
    def handle_starttag(self, tag, attrs):
        raw = self.get_starttag_text()
        if tag in {"script", "style", "pre", "code", "textarea"}:
            self.literal.append(tag)
        if not self.literal:
            raw = re.sub(r'(?i)(\s(?:title|aria-label|placeholder|alt)\s*=\s*)(["\'])(.*?)\2',
                         lambda m: m[1]+m[2]+message(m[3], "de")+m[2], raw, flags=re.S)
        self.parts.append(raw)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.literal and self.literal[-1] == tag:
            self.literal.pop()
    def handle_endtag(self, tag):
        self.parts.append(f"</{tag}>")
        if self.literal and self.literal[-1] == tag:
            self.literal.pop()
    def handle_data(self, data):
        self.parts.append(data if self.literal else message(data, "de"))
    def handle_entityref(self, name): self.parts.append(f"&{name};")
    def handle_charref(self, name): self.parts.append(f"&#{name};")
    def handle_comment(self, data): self.parts.append(f"<!--{data}-->")
    def handle_decl(self, decl): self.parts.append(f"<!{decl}>")
    def handle_pi(self, data): self.parts.append(f"<?{data}>")


def translate_html(body: str, language: str) -> str:
    if language == "de" and "Overview" in body:
        parser = _GermanOverviewHTMLParser()
        parser.feed(body)
        parser.close()
        return "".join(parser.parts)
    if language != "en":
        return body
    parser = _LocalizedHTMLParser(language)
    parser.feed(body)
    parser.close()
    translated = "".join(parser.parts)
    # Keep the document language in sync with the localized visible UI.
    # Do not modify embedded scripts, form values or arbitrary attributes.
    return re.sub(r"(<html\b[^>]*\blang\s*=\s*[\"\'])de([\"\'])", r"\1en\2", translated, count=1, flags=re.IGNORECASE)

# 0.6.14rc3: user-facing module behavior language. The underlying condition
# engine remains unchanged; only presentation terminology is simplified.
EN_MESSAGES.update({
    "Verhalten": "Behavior",
    "Inhalt": "Content",
    "Datenquellen und modulspezifische Darstellung.": "Data sources and module-specific presentation.",
    "Wann das Modul erscheinen und wann es neu bewertet werden darf.": "When the module may appear and when it may be re-evaluated.",
    "Steuert Reihenfolge, automatische Anzeige und Aktualisierung. Die Inhalte der Module stellst du direkt im jeweiligen Modul ein.": "Controls ordering, automatic display and updates. Configure each module's content directly in that module.",
    "Aktualisierung": "Updates",
    "Modul anzeigen, wenn …": "Show module when …",
    "Bedingungen erfüllen": "Conditions to match",
    "Alle": "All",
    "Mindestens eine": "At least one",
})

# FLOW localization audit 2026-11-15: complete user-visible messages used
# in device-first navigation, module configuration and presentation controls.
# Exact-message mapping preserves the existing HTML and configuration values.
EN_MESSAGES.update({
    'Was soll dieses CURNT anzeigen?': 'What should this CURNT display?',
    'Wähle den gewünschten Inhalt. Mit „Konfigurieren“ gelangst du direkt zu den benötigten Einstellungen. Aktiviere den Inhalt anschließend und speichere deine Änderungen.': 'Choose the content you want. Select Configure to open its settings, then enable the module and save your changes.',
    'Als eigene Position anzeigen': 'Show as a separate position',
    'Welches Modul erhält Vorrang?': 'Which module takes priority?',
    'Legt fest, wann Module regulär neu geprüft werden. Ereignisse dürfen früher neu bewerten; Displaygrenzen und Bildvergleich bleiben wirksam.': 'Controls when modules are checked regularly. Events may trigger earlier evaluation; display limits and frame comparison still apply.',
    'Zweite Änderungsquelle': 'Second change source',
    'Darf bei erfüllten Anzeige-Bedingungen die CURNT-Standardanzeige verdrängen.': 'May replace the default CURNT screen when display conditions are met.',
    'Modulintervall': 'Module interval',
    'Optional bis zu zehn Anzeige-Bedingungen wählen.': 'Optionally choose up to ten display conditions.',
    'Das Modul über die zentrale Vorschau oben prüfen und bei Bedarf auf das E-Paper senden.': 'Check the module using the central preview above and send it to the E-Paper if needed.',
    'Modulbaukasten öffnen / Modul hinzufügen': 'Open module builder / add module',
    'Live-Modus aktivieren': 'Enable live mode',
    'Hält Akku-Displays während eines Live-Ereignisses wach, damit Änderungen ohne die normale Deep-Sleep-Verzögerung angezeigt werden können. Dies erhöht während des Live-Zeitraums den Stromverbrauch.': 'Keeps battery-powered displays awake during a live event so changes appear without the usual deep-sleep delay. This increases power consumption while live mode is active.',
    'Vorschau für': 'Preview for',
    'ⓘ Wie funktioniert die Vorschau?': 'ⓘ How does the preview work?',
    'Anzeigeeinstellungen gelten für dieses Display; gemeinsame Datenquellen bleiben verbundweit.': 'Display settings apply to this display; shared data sources remain available across the cluster.',
    'Lege fest, wann CURNT den Overview neu berechnet. Das Ereignis beeinflusst nur den Aktualisierungszeitpunkt; Conditions, Modulauswahl und Reihenfolge bleiben unverändert.': 'Choose when CURNT recalculates Overview. The event changes only the update timing; conditions, module selection and order remain unchanged.',
    '„Home-Assistant-Ereignis“ aktualisiert nur bei der unten gewählten Zustandsänderung. Normale Modulereignisse behalten ihre bisherigen Regeln.': 'Home Assistant events update only on the state change selected below. Normal module events retain their existing rules.',
    'Nur für die ereignisbasierten Modi erforderlich. Der Sensor wird nicht zur Anzeige-Condition.': 'Required only for event-based modes. This sensor does not become a display condition.',
    'jeder Zustandsänderung': 'any state change',
    'LEDs während Nachtmodus deaktivieren': 'Disable LEDs during night mode',
    'Maximal sichtbare Module': 'Maximum visible modules',
    'Uhrzeit anzeigen': 'Show time',
    'Dieses CURNT meldet keine Tasten. Sobald Tasten für dieses Gerät eingerichtet und gemeldet sind, erscheinen hier ihre Aktionen. Es werden keine Tasten anderer Geräte übernommen.': 'This CURNT reports no buttons. Their actions will appear here once buttons are configured and reported for this device. Buttons from other devices are not used.',
    'Dieses Gerät meldet keine konfigurierbaren Tasten.': 'This device reports no configurable buttons.',
    'Deine Änderungen sind noch nicht gespeichert.': 'Your changes have not been saved yet.',
    'Speichere zuerst die Änderungen; danach kann CURNT neu gestartet werden.': 'Save your changes before restarting CURNT.',
    'Nachrichten auswählen': 'Select messages',
    'Nachrichten an diesen MeshCore-Companion anzeigen.': 'Show messages addressed to this MeshCore companion.',
    'Nachrichten aus ausgewählten MeshCore-Channels anzeigen.': 'Show messages from selected MeshCore channels.',
})

# Additional complete-message translations from rendered UI audit (2026-11-15).
EN_MESSAGES.update({'Weitere CURNT-Geräte verwalten.': 'Manage additional CURNT devices.', 'Physische Eigenschaften dieses Geräts.': 'Physical properties of this device.', 'Kein Bluetooth-Adapter verfügbar': 'No Bluetooth adapter available', 'Bluetooth-Geräte suchen': 'Search for Bluetooth devices', 'Stromschutz für adressierbare LEDs': 'Power protection for addressable LEDs', 'Lichtsteuerung an Home Assistant übermitteln': 'Expose lighting control to Home Assistant', 'Lege Reihenfolge und Alternativen für die Standardansicht fest.': 'Set the order and alternatives for the default view.', 'ⓘ Wie funktionieren Reihenfolge und Prioritäten?': 'ⓘ How do ordering and priorities work?', 'BEDINGT VERFÜGBAR': 'CONDITIONALLY AVAILABLE', 'DIREKT VERFÜGBAR': 'DIRECTLY AVAILABLE', 'Standardmäßig wird neu bewertet, wenn sich ihr sichtbarer Inhalt ändert.': 'By default, this is re-evaluated when its visible content changes.', 'Sichtbarer Inhalt ändert sich': 'Visible content changes', 'Prüfintervall (Sekunden)': 'Check interval (seconds)', 'Grün': 'Green', 'Weiß': 'White', 'Türkis': 'Turquoise', 'Alle ausgewählten Channels gemeinsam': 'All selected channels together', 'Nachrichten für Kunst': 'Messages for artwork', 'Pool der letzten passenden Nachrichten für die Nachrichtenkunst.': 'Pool of recent matching messages for message artwork.', 'Ausführlich – 3 × 2 Zeilen + Uhrzeit': 'Detailed – 3 × 2 lines + time', 'Vorzeitig bestätigen': 'Confirm early', 'Geplante Masterübergabe': 'Planned master handover', 'Gerät neu starten': 'Restart device', 'Aktuell aktivierte Benachrichtigungskanäle': 'Currently enabled notification channels', 'Stündlicher Wetter-Forecast': 'Hourly weather forecast', 'Minimum des nächsten Tages Suche in Home Assistant oder trage die Entity-ID direkt ein.': "Next day's minimum. Search in Home Assistant or enter the entity ID directly.", 'Maximum des nächsten Tages Suche in Home Assistant oder trage die Entity-ID direkt ein.': "Next day's maximum. Search in Home Assistant or enter the entity ID directly.", 'Stündliche Niederschlagsmenge Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Hourly precipitation. Search in Home Assistant or enter the entity ID directly.', 'Stündliche Wahrscheinlichkeit in Prozent Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Hourly probability in percent. Search in Home Assistant or enter the entity ID directly.', 'Stündliche Windgeschwindigkeit Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Hourly wind speed. Search in Home Assistant or enter the entity ID directly.', 'Stündliche Böengeschwindigkeit Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Hourly gust speed. Search in Home Assistant or enter the entity ID directly.', 'Hier legst du fest, was die von diesem CURNT gemeldeten Tasten auslösen.': 'Choose what actions are triggered by the buttons reported by this CURNT.', 'Lokaler WLAN-QR-Code für temporäre Anzeige.': 'Local Wi-Fi QR code for temporary display.', 'Startet CURNT vollständig neu. Das Gerät ist während des Neustarts kurzzeitig nicht erreichbar.': 'Restarts CURNT completely. The device will briefly be unavailable during the restart.', 'Pausiert die normale Modulauswahl im gewählten Zeitfenster.': 'Pauses normal module selection during the selected time window.', 'Die Tagesansicht füllt die Zeit außerhalb der aktivierten Morgen- und Abendfenster.': 'The daytime view fills the time outside the enabled morning and evening windows.', 'Das Senden an ein echtes E-Ink-Display ist getrennt davon und erfordert eine bewusste Bestätigung.': 'Sending to a physical E-Ink display is a separate action that requires explicit confirmation.', 'Die Auswahl der Standardanzeige verändert keine Conditions, Trigger oder Modulreihenfolge.': 'Choosing the default screen does not change conditions, triggers, or module order.', 'Zusätzliche Änderungsquellen beeinflussen nur den Zeitpunkt einer Neuauswertung. Sie verändern keine Conditions und machen ein Modul nicht relevant.': 'Additional change sources affect only when re-evaluation happens. They do not alter conditions or make a module relevant.', 'Anzeige-Bedingungen entscheiden zusätzlich, ob ein Inhaltsmodul angeboten werden darf. Sie sind von Modulrelevanz, Reihenfolge und Refresh getrennt.': 'Display conditions additionally determine whether a content module may be offered. They are separate from module relevance, order, and refresh.', 'UND/ODER-Verknüpfungen werden ausschließlich innerhalb der bestehenden CURNT-Bedingungslogik ausgewertet.': 'AND/OR operators are evaluated exclusively by the existing CURNT condition logic.', 'Die Tagesansicht hat kein eigenes Zeitfenster und füllt die Zeit außerhalb von Morgen- und Abendreport. Das Datum bleibt immer sichtbar. Benachrichtigungen bleiben davon unabhängig.': 'The daytime view has no separate time window and fills the time outside the morning and evening reports. The date remains visible. Notifications are independent of this.', 'Die Tasten werden vom ausgewählten CURNT selbst gemeldet. CURNT konfiguriert nur ihre Aktionen; GPIO und elektrische Eigenschaften bleiben Node-Wahrheit.': 'The selected CURNT reports its own buttons. CURNT configures only their actions; GPIO and electrical properties remain owned by the node.', 'Das Design ändert die Darstellung und Auswahl innerhalb der vorhandenen Presentation-Logik. Modulbedingungen und Trigger bleiben davon unabhängig.': 'The design changes appearance and selection within the existing presentation logic. Module conditions and triggers remain independent.', 'Die Standardanzeige ist die Grundansicht des CURNT Mode. Sie wird verwendet, wenn aktuell kein anderer zulässiger Screen durch eine bestehende Presentation-Regel ausgewählt ist.': 'The default screen is the base view in CURNT Mode. It is used when no other eligible screen is selected by an existing presentation rule.', 'Die Reihenfolge bestimmt, welches von mehreren gleichzeitig zulässigen Modulen zuerst berücksichtigt wird. Im Overview können mehrere Module außerdem als Alternativen derselben Position zusammengefasst werden.': 'The order determines which of several simultaneously eligible modules is considered first. In Overview, multiple modules can also be grouped as alternatives for the same position.', 'Sind mehrere Benachrichtigungen gleichzeitig aktiv, wird die zuletzt aktualisierte angezeigt. Die normale Modulreihenfolge bleibt davon unberührt.': 'When multiple notifications are active, the most recently updated one is shown. The normal module order is unaffected.', 'Der Master entscheidet, wann neuer Inhalt ausgegeben werden soll. Das jeweilige Display beziehungsweise der Node entscheidet, wie der physische Refresh ausgeführt wird und hält seine Hardware-Sicherheitsgrenzen ein.': 'The master decides when new content should be displayed. Each display or node controls the physical refresh and enforces its hardware safety limits.', 'Während des Nachtzeitfensters pausiert die normale Modulauswahl und CURNT zeigt den konfigurierten Nachtinhalt.': 'During the night window, normal module selection is paused and CURNT shows the configured night content.', 'Warnungen können den Nachtmodus weiterhin übersteuern. Identische Start- und Endzeit deaktivieren den Nachtmodus.': 'Warnings may still override night mode. Identical start and end times disable night mode.', 'Morgenreport, Tagesansicht und Abendreport bestimmen die zeitliche Hülle des Overview. Module können unabhängig festlegen, in welchen dieser Ansichten sie berücksichtigt werden.': "Morning report, daytime view, and evening report define Overview's time periods. Modules can independently specify which views they appear in.", 'Jedes CURNT-Gerät verwaltet seine tatsächlich angeschlossene Hardware selbst. Dazu gehören Displaytyp, Beleuchtung, Tasten und die technischen Grenzen dieser Hardware.': 'Each CURNT device manages its own physically connected hardware, including display type, lighting, buttons, and hardware limits.', 'Der Master entscheidet zentral, welche Inhalte angezeigt werden und wann eine Anzeige aktualisiert werden soll. Die Hardwareeinstellungen eines Satelliten werden dabei nicht vom Master überschrieben.': "The master centrally decides what content to display and when to update it. The master does not override a satellite's hardware settings.", 'Deshalb werden Änderungen an Display, LEDs oder Tasten immer auf dem Gerät gespeichert, an dem diese Hardware angeschlossen ist.': 'Therefore, changes to the display, LEDs, or buttons are always saved on the device to which that hardware is connected.', 'Kurzer Druck, Doppeldruck und Gedrückthalten können getrennte Aktionen auslösen. Welche Aktionen verfügbar sind, hängt von der lokalen Button-Hardware und dem aktuellen Anzeigemodus ab.': 'Short press, double press, and long press can trigger separate actions. Available actions depend on local button hardware and the current display mode.', 'Temporäre Screens laufen innerhalb der vorhandenen Presentation-Logik aus und ändern keine Modulbedingungen.': 'Temporary screens expire within the existing presentation logic and do not change module conditions.', 'Der QR-Code wird lokal aus den gespeicherten WLAN-Daten erzeugt. Das gespeicherte Passwort wird nicht in das Webformular zurückgeschrieben.': 'The QR code is generated locally from saved Wi-Fi data. The saved password is not written back to the web form.', 'Nach Ablauf der Sichtbarkeitsdauer kehrt CURNT beim nächsten regulären Aktualisierungslauf zur normalen Anzeige zurück.': 'After the visibility period expires, CURNT returns to the normal screen on the next regular update.', 'Benachrichtigungen sind ein eigener Ausgabekanal. Ein Modul kann sie unabhängig von seiner normalen Overview- oder CURNT-Mode-Ansicht anbieten.': 'Notifications are a separate output channel. A module can offer them independently of its normal Overview or CURNT Mode view.', 'Benachrichtigungen führen keine eigene zweite Prioritätslogik ein. Conditions, Relevanz und Trigger des jeweiligen Moduls bleiben unverändert.': "Notifications do not introduce a second priority system. Each module's conditions, relevance, and triggers remain unchanged.", 'Die Vorschau rendert den Screen, den CURNT mit der aktuellen Konfiguration und dem zuletzt eingelesenen Home-Assistant-Datenstand jetzt für dieses Display erzeugen würde.': 'The preview renders the screen CURNT would produce for this display using the current configuration and the latest Home Assistant data.', 'Änderungen im Formular können neu gerendert werden. Eine gezielte Modulwahl in der CURNT-Mode-Vorschau verändert weder Standardanzeige noch Conditions, Trigger oder Reihenfolge.': 'Form changes can be rendered again. Selecting a module in the CURNT Mode preview does not change the default screen, conditions, triggers, or order.', 'Die Beleuchtung ist pro Direktnachricht-Quelle beziehungsweise Channel konfigurierbar und startet erst, wenn die betreffende Nachricht auf diesem CURNT tatsächlich dargestellt wird – nicht schon beim Funkempfang.': 'Lighting can be configured per direct-message source or channel and starts only when the message is actually displayed on this CURNT, not when it is received over radio.', 'Eine höhere Zahl gewinnt zwischen gleichzeitig aktiven MeshCore-Beleuchtungsregeln. Bei gleicher Priorität gewinnt die zuletzt tatsächlich dargestellte passende Nachricht. Diese Priorität verändert keine Modul- oder Nachrichtenpriorität.': 'A higher number wins among simultaneously active MeshCore lighting rules. At equal priority, the most recently displayed matching message wins. This does not change module or message priorities.', 'Farbe und Effekt werden nur auf Nodes mit passender Beleuchtungshardware ausgeführt; die Node-Hardware bleibt lokale Wahrheit.': 'Color and effect are applied only on nodes with compatible lighting hardware; the node remains the authority for its hardware.', 'Im Overview erscheint NINA im dafür vorgesehenen Warnbereich und nicht zusätzlich als allgemeine Modulbenachrichtigung.': 'In Overview, NINA appears in its dedicated warning area, not as an additional general module notification.', 'Die Dauer zählt ab dem Moment, in dem die Nachricht auf dem jeweiligen Display tatsächlich dargestellt wird.': 'The duration starts when the message is actually displayed on the respective display.', 'Peak startet sofort mit 80 % und fadet innerhalb einer Sekunde vollständig aus. Eine Leuchtdauer ist dafür nicht konfigurierbar.': 'Peak starts immediately at 80% and fades out completely within one second. Its duration is not configurable.', 'Lade die Channels direkt vom ausgewählten Companion. Ein Neustart ist dafür nicht nötig.': 'Load channels directly from the selected companion. No restart is needed.', 'Wähle oben deinen Companion aus und lade seine Channels.': 'Select your companion above and load its channels.', 'Dieser Screen wird verwendet, wenn MeshCoreTastic im CURNT Mode normal gewählt oder als Standardmodul gesetzt ist.': 'This screen is used when MeshCoreTastic is selected normally in CURNT Mode or set as the default module.', 'Neue Nachrichten erscheinen als Einzelnachricht und danach kehrt CURNT zum normalen Screen zurück.': 'New messages appear individually, after which CURNT returns to the normal screen.', 'Die manuelle Vorschau wird sofort an das gewählte E-Ink-Display gesendet und übersteuert dafür temporär die normale Refresh-Schutzlogik. Sie ist zum gezielten Testen gedacht; häufige manuelle Aktualisierungen können zusätzliche Refreshes und Ghosting verursachen.': 'The manual preview is sent immediately to the selected E-Ink display and temporarily overrides normal refresh protection. It is intended for targeted testing; frequent manual updates can cause extra refreshes and ghosting.', 'Wird bei „Zeitintervall“ und „Zeitintervall + Home-Assistant-Ereignis“ verwendet. Das physische Mindestintervall des Panels bleibt immer geschützt.': "Used for “Time interval” and “Time interval + Home Assistant event”. The panel's physical minimum interval remains protected.", 'Für Bewegungsmelder ist „Aktivierung“ die typische Einstellung: erst wenn jemand den Raum betritt, wird der aktuelle Overview geschrieben.': 'For motion sensors, “Activation” is the typical setting: the current Overview is written only when someone enters the room.', 'Morgen-, Tages-, Abend- und Nachtansicht werden bei ihrem Übergang unabhängig vom gewählten Refreshmodus sofort neu angefordert. CURNT rendert aus dem bereits aktuellen HA-Zustand im RAM; ein pixelidentisches Bild wird weiterhin nicht geschrieben und Node bzw. Panel behalten die Hoheit über das physische Refreshminimum.': 'Morning, daytime, evening, and night views are requested immediately at their transitions regardless of refresh mode. CURNT renders from the current Home Assistant state in memory; pixel-identical images are not written, and the node or panel retains control of the physical refresh minimum.', 'Schaltet die normale CURNT-Beleuchtung im Nachtmodus vollständig aus. Grundlicht, Spotify-/Modullicht und temporäres Touch-Licht bleiben bis zum Ende des Nachtmodus aus; Hardwaretests bleiben möglich.': 'Turns off normal CURNT lighting completely during night mode. Base lighting, Spotify/module lighting, and temporary touch lighting remain off until night mode ends; hardware tests remain available.', 'Schaltet während einer per Taste geöffneten 60-Sekunden-Ansicht weißes Licht mit 60 % Sollhelligkeit ein. Der lokale Stromlimiter bleibt aktiv.': 'Turns on white lighting at 60% target brightness during a 60-second view opened by a button. The local power limiter remains active.'})

# Additional hardware, modules, and cluster UI messages.
EN_MESSAGES.update({'Nur Hostname oder IP eingeben – ohne http:// oder https://, ohne Port und ohne abschließenden Slash. Beispiel: curnt-display.local; eine lokale IPv4-Adresse kann genauso direkt eingetragen werden': 'Enter '
                                                                                                                                                                                                        'only '
                                                                                                                                                                                                        'a '
                                                                                                                                                                                                        'hostname '
                                                                                                                                                                                                        'or '
                                                                                                                                                                                                        'IP '
                                                                                                                                                                                                        'address, '
                                                                                                                                                                                                        'without '
                                                                                                                                                                                                        'http:// '
                                                                                                                                                                                                        'or '
                                                                                                                                                                                                        'https://, '
                                                                                                                                                                                                        'a '
                                                                                                                                                                                                        'port, '
                                                                                                                                                                                                        'or '
                                                                                                                                                                                                        'a '
                                                                                                                                                                                                        'trailing '
                                                                                                                                                                                                        'slash. '
                                                                                                                                                                                                        'Example: '
                                                                                                                                                                                                        'curnt-display.local; '
                                                                                                                                                                                                        'a '
                                                                                                                                                                                                        'local '
                                                                                                                                                                                                        'IPv4 '
                                                                                                                                                                                                        'address '
                                                                                                                                                                                                        'can '
                                                                                                                                                                                                        'also '
                                                                                                                                                                                                        'be '
                                                                                                                                                                                                        'entered '
                                                                                                                                                                                                        'directly.',
 'Wähle das gewünschte CURNT zuerst als Standby-Master. Sobald es online und vorbereitet ist, kannst du den Master anschließend an dieses Gerät übergeben.': 'First '
                                                                                                                                                             'select '
                                                                                                                                                             'the '
                                                                                                                                                             'intended '
                                                                                                                                                             'CURNT '
                                                                                                                                                             'as '
                                                                                                                                                             'standby '
                                                                                                                                                             'master. '
                                                                                                                                                             'Once '
                                                                                                                                                             'it '
                                                                                                                                                             'is '
                                                                                                                                                             'online '
                                                                                                                                                             'and '
                                                                                                                                                             'prepared, '
                                                                                                                                                             'you '
                                                                                                                                                             'can '
                                                                                                                                                             'hand '
                                                                                                                                                             'over '
                                                                                                                                                             'the '
                                                                                                                                                             'master '
                                                                                                                                                             'role '
                                                                                                                                                             'to '
                                                                                                                                                             'it.',
 'Waveshare 7,5 Zoll B V1 · 640×384 · Schwarz/Weiß/Rot': 'Waveshare 7.5-inch B V1 · 640×384 · '
                                                         'Black/White/Red',
 'Waveshare 7,5 Zoll B V2 · Schwarz/Weiß/Rot': 'Waveshare 7.5-inch B V2 · Black/White/Red',
 'Bluetooth-Datenquellen dieses Masters. Die Suche startet ausschließlich per Knopfdruck; gekoppelte Geräte bleiben gespeichert und werden von Modulen nur bei Bedarf kurz verbunden.': 'Bluetooth '
                                                                                                                                                                                        'data '
                                                                                                                                                                                        'sources '
                                                                                                                                                                                        'for '
                                                                                                                                                                                        'this '
                                                                                                                                                                                        'master. '
                                                                                                                                                                                        'Scanning '
                                                                                                                                                                                        'starts '
                                                                                                                                                                                        'only '
                                                                                                                                                                                        'when '
                                                                                                                                                                                        'requested; '
                                                                                                                                                                                        'paired '
                                                                                                                                                                                        'devices '
                                                                                                                                                                                        'remain '
                                                                                                                                                                                        'saved '
                                                                                                                                                                                        'and '
                                                                                                                                                                                        'modules '
                                                                                                                                                                                        'connect '
                                                                                                                                                                                        'to '
                                                                                                                                                                                        'them '
                                                                                                                                                                                        'briefly '
                                                                                                                                                                                        'only '
                                                                                                                                                                                        'when '
                                                                                                                                                                                        'needed.',
 'Physische Eingaben, elektrische Parameter, Gestenerkennung und unmittelbares Bedienfeedback gehören zur lokalen Node-Hardware.': 'Physical '
                                                                                                                                   'inputs, '
                                                                                                                                   'electrical '
                                                                                                                                   'parameters, '
                                                                                                                                   'gesture '
                                                                                                                                   'detection, '
                                                                                                                                   'and '
                                                                                                                                   'immediate '
                                                                                                                                   'input '
                                                                                                                                   'feedback '
                                                                                                                                   'belong '
                                                                                                                                   'to '
                                                                                                                                   'the '
                                                                                                                                   'local '
                                                                                                                                   'node '
                                                                                                                                   'hardware.',
 'Bei Versorgung über den 5-V-Pin dieses Raspberry Pi begrenzt CURNT die LED-Ausgabe lokal auf 500 mA. Die Begrenzung passt sich an die tatsächlich ausgegebenen RGB/RGBW-Werte an.': 'When '
                                                                                                                                                                                      'powered '
                                                                                                                                                                                      'through '
                                                                                                                                                                                      'this '
                                                                                                                                                                                      'Raspberry '
                                                                                                                                                                                      "Pi's "
                                                                                                                                                                                      '5 '
                                                                                                                                                                                      'V '
                                                                                                                                                                                      'pin, '
                                                                                                                                                                                      'CURNT '
                                                                                                                                                                                      'locally '
                                                                                                                                                                                      'limits '
                                                                                                                                                                                      'LED '
                                                                                                                                                                                      'output '
                                                                                                                                                                                      'to '
                                                                                                                                                                                      '500 '
                                                                                                                                                                                      'mA. '
                                                                                                                                                                                      'The '
                                                                                                                                                                                      'limit '
                                                                                                                                                                                      'adjusts '
                                                                                                                                                                                      'to '
                                                                                                                                                                                      'the '
                                                                                                                                                                                      'actual '
                                                                                                                                                                                      'RGB/RGBW '
                                                                                                                                                                                      'output '
                                                                                                                                                                                      'values.',
 'Nur aktivieren, wenn die LED-Leistung nicht über den 5-V-Pin des Raspberry Pi bezogen wird.': 'Enable only '
                                                                                                'if the LEDs '
                                                                                                'are not '
                                                                                                'powered '
                                                                                                'through the '
                                                                                                'Raspberry '
                                                                                                "Pi's 5 V "
                                                                                                'pin.',
 'Stellt dieses CURNT-Licht in Home Assistant als dimmbares weißes Licht bereit. Home Assistant steuert nur das Grundlicht; CURNT-Funktionen wie Musikbeleuchtung und temporäres Feedback haben Vorrang. Benötigt eine eingerichtete MQTT-Integration in Home Assistant.': 'Exposes '
                                                                                                                                                                                                                                                                           'this '
                                                                                                                                                                                                                                                                           'CURNT '
                                                                                                                                                                                                                                                                           'light '
                                                                                                                                                                                                                                                                           'in '
                                                                                                                                                                                                                                                                           'Home '
                                                                                                                                                                                                                                                                           'Assistant '
                                                                                                                                                                                                                                                                           'as '
                                                                                                                                                                                                                                                                           'a '
                                                                                                                                                                                                                                                                           'dimmable '
                                                                                                                                                                                                                                                                           'white '
                                                                                                                                                                                                                                                                           'light. '
                                                                                                                                                                                                                                                                           'Home '
                                                                                                                                                                                                                                                                           'Assistant '
                                                                                                                                                                                                                                                                           'controls '
                                                                                                                                                                                                                                                                           'only '
                                                                                                                                                                                                                                                                           'base '
                                                                                                                                                                                                                                                                           'lighting; '
                                                                                                                                                                                                                                                                           'CURNT '
                                                                                                                                                                                                                                                                           'functions '
                                                                                                                                                                                                                                                                           'such '
                                                                                                                                                                                                                                                                           'as '
                                                                                                                                                                                                                                                                           'music '
                                                                                                                                                                                                                                                                           'lighting '
                                                                                                                                                                                                                                                                           'and '
                                                                                                                                                                                                                                                                           'temporary '
                                                                                                                                                                                                                                                                           'feedback '
                                                                                                                                                                                                                                                                           'take '
                                                                                                                                                                                                                                                                           'priority. '
                                                                                                                                                                                                                                                                           'Requires '
                                                                                                                                                                                                                                                                           'a '
                                                                                                                                                                                                                                                                           'configured '
                                                                                                                                                                                                                                                                           'MQTT '
                                                                                                                                                                                                                                                                           'integration '
                                                                                                                                                                                                                                                                           'in '
                                                                                                                                                                                                                                                                           'Home '
                                                                                                                                                                                                                                                                           'Assistant.',
 'CURNT erkennt zusammengehörige Wetterentitäten aus Home Assistant und füllt die Prognosefelder automatisch.': 'CURNT '
                                                                                                                'detects '
                                                                                                                'related '
                                                                                                                'weather '
                                                                                                                'entities '
                                                                                                                'from '
                                                                                                                'Home '
                                                                                                                'Assistant '
                                                                                                                'and '
                                                                                                                'fills '
                                                                                                                'in '
                                                                                                                'forecast '
                                                                                                                'fields '
                                                                                                                'automatically.',
 'Wähle bevorzugt deine vorhandene DWD-/Wetter-Instanz. CURNT nutzt deren stündliche Temperatur-Zeitreihe für Min/Max und Prognosen. Die aktuelle Außentemperatur kann unabhängig davon von einem genaueren lokalen Außensensor kommen.': 'Prefer '
                                                                                                                                                                                                                                          'your '
                                                                                                                                                                                                                                          'existing '
                                                                                                                                                                                                                                          'DWD/weather '
                                                                                                                                                                                                                                          'instance. '
                                                                                                                                                                                                                                          'CURNT '
                                                                                                                                                                                                                                          'uses '
                                                                                                                                                                                                                                          'its '
                                                                                                                                                                                                                                          'hourly '
                                                                                                                                                                                                                                          'temperature '
                                                                                                                                                                                                                                          'series '
                                                                                                                                                                                                                                          'for '
                                                                                                                                                                                                                                          'minimums, '
                                                                                                                                                                                                                                          'maximums, '
                                                                                                                                                                                                                                          'and '
                                                                                                                                                                                                                                          'forecasts. '
                                                                                                                                                                                                                                          'The '
                                                                                                                                                                                                                                          'current '
                                                                                                                                                                                                                                          'outdoor '
                                                                                                                                                                                                                                          'temperature '
                                                                                                                                                                                                                                          'may '
                                                                                                                                                                                                                                          'come '
                                                                                                                                                                                                                                          'from '
                                                                                                                                                                                                                                          'a '
                                                                                                                                                                                                                                          'more '
                                                                                                                                                                                                                                          'accurate '
                                                                                                                                                                                                                                          'local '
                                                                                                                                                                                                                                          'outdoor '
                                                                                                                                                                                                                                          'sensor '
                                                                                                                                                                                                                                          'independently.',
 'Optionaler lokaler Außensensor. Ohne Auswahl verwendet CURNT aus Kompatibilitätsgründen die aktuelle Temperatur der Wetter-Entity. Min/Max bleiben immer an der Prognose-Zeitreihe. Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Optional '
                                                                                                                                                                                                                                                     'local '
                                                                                                                                                                                                                                                     'outdoor '
                                                                                                                                                                                                                                                     'sensor. '
                                                                                                                                                                                                                                                     'If '
                                                                                                                                                                                                                                                     'none '
                                                                                                                                                                                                                                                     'is '
                                                                                                                                                                                                                                                     'selected, '
                                                                                                                                                                                                                                                     'CURNT '
                                                                                                                                                                                                                                                     'uses '
                                                                                                                                                                                                                                                     'the '
                                                                                                                                                                                                                                                     'weather '
                                                                                                                                                                                                                                                     "entity's "
                                                                                                                                                                                                                                                     'current '
                                                                                                                                                                                                                                                     'temperature '
                                                                                                                                                                                                                                                     'for '
                                                                                                                                                                                                                                                     'compatibility. '
                                                                                                                                                                                                                                                     'Minimums '
                                                                                                                                                                                                                                                     'and '
                                                                                                                                                                                                                                                     'maximums '
                                                                                                                                                                                                                                                     'always '
                                                                                                                                                                                                                                                     'use '
                                                                                                                                                                                                                                                     'the '
                                                                                                                                                                                                                                                     'forecast '
                                                                                                                                                                                                                                                     'series. '
                                                                                                                                                                                                                                                     'Search '
                                                                                                                                                                                                                                                     'Home '
                                                                                                                                                                                                                                                     'Assistant '
                                                                                                                                                                                                                                                     'or '
                                                                                                                                                                                                                                                     'enter '
                                                                                                                                                                                                                                                     'the '
                                                                                                                                                                                                                                                     'entity '
                                                                                                                                                                                                                                                     'ID '
                                                                                                                                                                                                                                                     'directly.',
 'Wetter-Entity mit stündlicher data-Zeitreihe für Min/Max und Prognose Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Weather '
                                                                                                                                       'entity '
                                                                                                                                       'with '
                                                                                                                                       'hourly '
                                                                                                                                       'data '
                                                                                                                                       'series '
                                                                                                                                       'for '
                                                                                                                                       'minimums, '
                                                                                                                                       'maximums, '
                                                                                                                                       'and '
                                                                                                                                       'forecasts. '
                                                                                                                                       'Search '
                                                                                                                                       'Home '
                                                                                                                                       'Assistant '
                                                                                                                                       'or '
                                                                                                                                       'enter '
                                                                                                                                       'the '
                                                                                                                                       'entity '
                                                                                                                                       'ID '
                                                                                                                                       'directly.',
 'Weather-Entity für den stündlichen Home-Assistant-Forecast; wird für Gewitterabschnitte genutzt Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Weather '
                                                                                                                                                                 'entity '
                                                                                                                                                                 'for '
                                                                                                                                                                 'the '
                                                                                                                                                                 'hourly '
                                                                                                                                                                 'Home '
                                                                                                                                                                 'Assistant '
                                                                                                                                                                 'forecast; '
                                                                                                                                                                 'used '
                                                                                                                                                                 'for '
                                                                                                                                                                 'thunderstorm '
                                                                                                                                                                 'periods. '
                                                                                                                                                                 'Search '
                                                                                                                                                                 'Home '
                                                                                                                                                                 'Assistant '
                                                                                                                                                                 'or '
                                                                                                                                                                 'enter '
                                                                                                                                                                 'the '
                                                                                                                                                                 'entity '
                                                                                                                                                                 'ID '
                                                                                                                                                                 'directly.',
 'Enthält ein bestehendes Regenfenster den stündlichen DWD-Wetterzustand': 'Include the hourly DWD weather '
                                                                           'condition in an existing rain '
                                                                           'window',
 'Wähle den Sensor deiner Haltestelle. Speichere die Auswahl und lade danach die Erkennung erneut. Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Select '
                                                                                                                                                                  'the '
                                                                                                                                                                  'sensor '
                                                                                                                                                                  'for '
                                                                                                                                                                  'your '
                                                                                                                                                                  'transit '
                                                                                                                                                                  'stop. '
                                                                                                                                                                  'Save '
                                                                                                                                                                  'the '
                                                                                                                                                                  'selection, '
                                                                                                                                                                  'then '
                                                                                                                                                                  'reload '
                                                                                                                                                                  'detection. '
                                                                                                                                                                  'Search '
                                                                                                                                                                  'Home '
                                                                                                                                                                  'Assistant '
                                                                                                                                                                  'or '
                                                                                                                                                                  'enter '
                                                                                                                                                                  'the '
                                                                                                                                                                  'entity '
                                                                                                                                                                  'ID '
                                                                                                                                                                  'directly.',
 'Der automatische CURNT-Fußball-Screen ist nur während eines laufenden Spiels aktiv. Nach Spielende kehrt CURNT sofort zum konfigurierten Default-Modul zurück; das Endergebnis bleibt im Overview sichtbar, solange Team Tracker POST meldet.': 'The '
                                                                                                                                                                                                                                                  'automatic '
                                                                                                                                                                                                                                                  'CURNT '
                                                                                                                                                                                                                                                  'football '
                                                                                                                                                                                                                                                  'screen '
                                                                                                                                                                                                                                                  'is '
                                                                                                                                                                                                                                                  'active '
                                                                                                                                                                                                                                                  'only '
                                                                                                                                                                                                                                                  'during '
                                                                                                                                                                                                                                                  'a '
                                                                                                                                                                                                                                                  'live '
                                                                                                                                                                                                                                                  'match. '
                                                                                                                                                                                                                                                  'After '
                                                                                                                                                                                                                                                  'the '
                                                                                                                                                                                                                                                  'match, '
                                                                                                                                                                                                                                                  'CURNT '
                                                                                                                                                                                                                                                  'immediately '
                                                                                                                                                                                                                                                  'returns '
                                                                                                                                                                                                                                                  'to '
                                                                                                                                                                                                                                                  'the '
                                                                                                                                                                                                                                                  'configured '
                                                                                                                                                                                                                                                  'default '
                                                                                                                                                                                                                                                  'module; '
                                                                                                                                                                                                                                                  'the '
                                                                                                                                                                                                                                                  'final '
                                                                                                                                                                                                                                                  'score '
                                                                                                                                                                                                                                                  'remains '
                                                                                                                                                                                                                                                  'visible '
                                                                                                                                                                                                                                                  'in '
                                                                                                                                                                                                                                                  'Overview '
                                                                                                                                                                                                                                                  'while '
                                                                                                                                                                                                                                                  'Team '
                                                                                                                                                                                                                                                  'Tracker '
                                                                                                                                                                                                                                                  'reports '
                                                                                                                                                                                                                                                  'POST.',
 'Benötigt die NINA-Integration von Home Assistant. CURNT schlägt passende Warnentitäten vor; bei Bedarf kannst du global suchen oder die Entity-ID direkt eintragen.': 'Requires '
                                                                                                                                                                        'the '
                                                                                                                                                                        'Home '
                                                                                                                                                                        'Assistant '
                                                                                                                                                                        'NINA '
                                                                                                                                                                        'integration. '
                                                                                                                                                                        'CURNT '
                                                                                                                                                                        'suggests '
                                                                                                                                                                        'matching '
                                                                                                                                                                        'warning '
                                                                                                                                                                        'entities; '
                                                                                                                                                                        'you '
                                                                                                                                                                        'can '
                                                                                                                                                                        'also '
                                                                                                                                                                        'search '
                                                                                                                                                                        'globally '
                                                                                                                                                                        'or '
                                                                                                                                                                        'enter '
                                                                                                                                                                        'the '
                                                                                                                                                                        'entity '
                                                                                                                                                                        'ID '
                                                                                                                                                                        'directly.',
 'Nur aktuell aktive NINA-Warnungen erzeugen eine Benachrichtigung. Im Overview erscheint sie im Warnbereich, im CURNT Mode als Fähnchen über dem aktuellen Modul.': 'Only '
                                                                                                                                                                     'currently '
                                                                                                                                                                     'active '
                                                                                                                                                                     'NINA '
                                                                                                                                                                     'warnings '
                                                                                                                                                                     'generate '
                                                                                                                                                                     'a '
                                                                                                                                                                     'notification. '
                                                                                                                                                                     'In '
                                                                                                                                                                     'Overview '
                                                                                                                                                                     'it '
                                                                                                                                                                     'appears '
                                                                                                                                                                     'in '
                                                                                                                                                                     'the '
                                                                                                                                                                     'warning '
                                                                                                                                                                     'area; '
                                                                                                                                                                     'in '
                                                                                                                                                                     'CURNT '
                                                                                                                                                                     'Mode '
                                                                                                                                                                     'it '
                                                                                                                                                                     'appears '
                                                                                                                                                                     'as '
                                                                                                                                                                     'a '
                                                                                                                                                                     'flag '
                                                                                                                                                                     'above '
                                                                                                                                                                     'the '
                                                                                                                                                                     'current '
                                                                                                                                                                     'module.',
 'Im Overview erscheint die Warnung oberhalb der normalen Inhaltsmodule und verbraucht keinen der konfigurierten Modulplätze.': 'In '
                                                                                                                                'Overview, '
                                                                                                                                'the '
                                                                                                                                'warning '
                                                                                                                                'appears '
                                                                                                                                'above '
                                                                                                                                'regular '
                                                                                                                                'content '
                                                                                                                                'modules '
                                                                                                                                'and '
                                                                                                                                'does '
                                                                                                                                'not '
                                                                                                                                'consume '
                                                                                                                                'a '
                                                                                                                                'configured '
                                                                                                                                'module '
                                                                                                                                'slot.',
 'Der kleine Benachrichtigungsbereich bleibt sichtbar, solange die Warnung aktiv ist. Die 5-Minuten-Grenze gilt nur für transiente Vollbild-Benachrichtigungen; eine unveränderte Warnung erzeugt keinen minütlichen Refresh nur wegen der laufenden Uhrzeit.': 'The '
                                                                                                                                                                                                                                                                'compact '
                                                                                                                                                                                                                                                                'notification '
                                                                                                                                                                                                                                                                'area '
                                                                                                                                                                                                                                                                'stays '
                                                                                                                                                                                                                                                                'visible '
                                                                                                                                                                                                                                                                'while '
                                                                                                                                                                                                                                                                'the '
                                                                                                                                                                                                                                                                'warning '
                                                                                                                                                                                                                                                                'is '
                                                                                                                                                                                                                                                                'active. '
                                                                                                                                                                                                                                                                'The '
                                                                                                                                                                                                                                                                'five-minute '
                                                                                                                                                                                                                                                                'limit '
                                                                                                                                                                                                                                                                'applies '
                                                                                                                                                                                                                                                                'only '
                                                                                                                                                                                                                                                                'to '
                                                                                                                                                                                                                                                                'transient '
                                                                                                                                                                                                                                                                'full-screen '
                                                                                                                                                                                                                                                                'notifications; '
                                                                                                                                                                                                                                                                'an '
                                                                                                                                                                                                                                                                'unchanged '
                                                                                                                                                                                                                                                                'warning '
                                                                                                                                                                                                                                                                'does '
                                                                                                                                                                                                                                                                'not '
                                                                                                                                                                                                                                                                'cause '
                                                                                                                                                                                                                                                                'a '
                                                                                                                                                                                                                                                                'refresh '
                                                                                                                                                                                                                                                                'every '
                                                                                                                                                                                                                                                                'minute '
                                                                                                                                                                                                                                                                'merely '
                                                                                                                                                                                                                                                                'because '
                                                                                                                                                                                                                                                                'the '
                                                                                                                                                                                                                                                                'clock '
                                                                                                                                                                                                                                                                'is '
                                                                                                                                                                                                                                                                'running.',
 'Bei Bambu speichert CURNT zusätzlich die erkannte AMS-/Spulenfamilie und wählt zur Laufzeit das aktive Material. Modellname und Seriennummer sind dafür nicht erforderlich.': 'For '
                                                                                                                                                                                'Bambu, '
                                                                                                                                                                                'CURNT '
                                                                                                                                                                                'also '
                                                                                                                                                                                'stores '
                                                                                                                                                                                'the '
                                                                                                                                                                                'detected '
                                                                                                                                                                                'AMS/spool '
                                                                                                                                                                                'family '
                                                                                                                                                                                'and '
                                                                                                                                                                                'selects '
                                                                                                                                                                                'the '
                                                                                                                                                                                'active '
                                                                                                                                                                                'material '
                                                                                                                                                                                'at '
                                                                                                                                                                                'runtime. '
                                                                                                                                                                                'Model '
                                                                                                                                                                                'name '
                                                                                                                                                                                'and '
                                                                                                                                                                                'serial '
                                                                                                                                                                                'number '
                                                                                                                                                                                'are '
                                                                                                                                                                                'not '
                                                                                                                                                                                'required.',
 'CURNT erkennt passende Spotify- und Music-Assistant-media_player automatisch. Bei mehreren Treffern wählst du den gewünschten Player. Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'CURNT '
                                                                                                                                                                                                       'automatically '
                                                                                                                                                                                                       'detects '
                                                                                                                                                                                                       'matching '
                                                                                                                                                                                                       'Spotify '
                                                                                                                                                                                                       'and '
                                                                                                                                                                                                       'Music '
                                                                                                                                                                                                       'Assistant '
                                                                                                                                                                                                       'media '
                                                                                                                                                                                                       'players. '
                                                                                                                                                                                                       'If '
                                                                                                                                                                                                       'multiple '
                                                                                                                                                                                                       'players '
                                                                                                                                                                                                       'match, '
                                                                                                                                                                                                       'choose '
                                                                                                                                                                                                       'the '
                                                                                                                                                                                                       'desired '
                                                                                                                                                                                                       'one. '
                                                                                                                                                                                                       'Search '
                                                                                                                                                                                                       'Home '
                                                                                                                                                                                                       'Assistant '
                                                                                                                                                                                                       'or '
                                                                                                                                                                                                       'enter '
                                                                                                                                                                                                       'the '
                                                                                                                                                                                                       'entity '
                                                                                                                                                                                                       'ID '
                                                                                                                                                                                                       'directly.',
 'CURNT hält keine dauerhafte Bluetooth-Verbindung. Es verbindet sich nur zum Abruf neuer Nachrichten, synchronisiert Direktnachrichten und Channels und trennt danach wieder.': 'CURNT '
                                                                                                                                                                                 'does '
                                                                                                                                                                                 'not '
                                                                                                                                                                                 'maintain '
                                                                                                                                                                                 'a '
                                                                                                                                                                                 'permanent '
                                                                                                                                                                                 'Bluetooth '
                                                                                                                                                                                 'connection. '
                                                                                                                                                                                 'It '
                                                                                                                                                                                 'connects '
                                                                                                                                                                                 'only '
                                                                                                                                                                                 'to '
                                                                                                                                                                                 'retrieve '
                                                                                                                                                                                 'new '
                                                                                                                                                                                 'messages, '
                                                                                                                                                                                 'synchronizes '
                                                                                                                                                                                 'direct '
                                                                                                                                                                                 'messages '
                                                                                                                                                                                 'and '
                                                                                                                                                                                 'channels, '
                                                                                                                                                                                 'and '
                                                                                                                                                                                 'disconnects '
                                                                                                                                                                                 'again.',
 'Kopplung erfolgt einmalig unter Gerät → Hardware → Bluetooth-Companions.': 'Pairing is performed once '
                                                                             'under Device → Hardware → '
                                                                             'Bluetooth companions.',
 'pulsiert für die eingestellte Dauer.': 'pulses for the configured duration.',
 ', wie lange der Rahmen pulsiert, wenn die Nachricht tatsächlich im Overview erscheint.': ', how long the '
                                                                                           'frame pulses '
                                                                                           'when the message '
                                                                                           'actually appears '
                                                                                           'in Overview.',
 'gilt entsprechend für die fokussierte CURNT-Mode-Nachrichtenansicht.': 'applies accordingly to the focused '
                                                                         'CURNT Mode message view.',
 'Mehrere CURNT-Geräte können zu einem Verbund zusammengeschlossen werden. Der aktive Master verwaltet Home Assistant, Display-Konfigurationen, Module sowie Zeit-, Trigger- und Presentation-Logik zentral und verteilt die fertigen Anzeigen an die verbundenen Geräte.': 'Multiple '
                                                                                                                                                                                                                                                                            'CURNT '
                                                                                                                                                                                                                                                                            'devices '
                                                                                                                                                                                                                                                                            'can '
                                                                                                                                                                                                                                                                            'form '
                                                                                                                                                                                                                                                                            'a '
                                                                                                                                                                                                                                                                            'cluster. '
                                                                                                                                                                                                                                                                            'The '
                                                                                                                                                                                                                                                                            'active '
                                                                                                                                                                                                                                                                            'master '
                                                                                                                                                                                                                                                                            'centrally '
                                                                                                                                                                                                                                                                            'manages '
                                                                                                                                                                                                                                                                            'Home '
                                                                                                                                                                                                                                                                            'Assistant, '
                                                                                                                                                                                                                                                                            'display '
                                                                                                                                                                                                                                                                            'configurations, '
                                                                                                                                                                                                                                                                            'modules, '
                                                                                                                                                                                                                                                                            'and '
                                                                                                                                                                                                                                                                            'timing, '
                                                                                                                                                                                                                                                                            'trigger, '
                                                                                                                                                                                                                                                                            'and '
                                                                                                                                                                                                                                                                            'presentation '
                                                                                                                                                                                                                                                                            'logic, '
                                                                                                                                                                                                                                                                            'and '
                                                                                                                                                                                                                                                                            'distributes '
                                                                                                                                                                                                                                                                            'completed '
                                                                                                                                                                                                                                                                            'screens '
                                                                                                                                                                                                                                                                            'to '
                                                                                                                                                                                                                                                                            'connected '
                                                                                                                                                                                                                                                                            'devices.',
 'Ein Satellite ist ein zusätzliches Display im Verbund. Seine tatsächlich angeschlossene Hardware – zum Beispiel E-Paper, Beleuchtung und Tasten – verwaltet er lokal. Der Master überschreibt diese Hardwareeinstellungen nicht.': 'A '
                                                                                                                                                                                                                                     'satellite '
                                                                                                                                                                                                                                     'is '
                                                                                                                                                                                                                                     'an '
                                                                                                                                                                                                                                     'additional '
                                                                                                                                                                                                                                     'display '
                                                                                                                                                                                                                                     'in '
                                                                                                                                                                                                                                     'the '
                                                                                                                                                                                                                                     'cluster. '
                                                                                                                                                                                                                                     'It '
                                                                                                                                                                                                                                     'manages '
                                                                                                                                                                                                                                     'its '
                                                                                                                                                                                                                                     'physically '
                                                                                                                                                                                                                                     'connected '
                                                                                                                                                                                                                                     'hardware, '
                                                                                                                                                                                                                                     'such '
                                                                                                                                                                                                                                     'as '
                                                                                                                                                                                                                                     'E-Paper, '
                                                                                                                                                                                                                                     'lighting, '
                                                                                                                                                                                                                                     'and '
                                                                                                                                                                                                                                     'buttons, '
                                                                                                                                                                                                                                     'locally. '
                                                                                                                                                                                                                                     'The '
                                                                                                                                                                                                                                     'master '
                                                                                                                                                                                                                                     'does '
                                                                                                                                                                                                                                     'not '
                                                                                                                                                                                                                                     'override '
                                                                                                                                                                                                                                     'these '
                                                                                                                                                                                                                                     'hardware '
                                                                                                                                                                                                                                     'settings.',
 'Es kann immer nur einen autorisierten Standby-Master geben. Für eine geplante Masterübergabe muss er erreichbar sein und ein aktuelles, bestätigtes Backup besitzen.': 'Only '
                                                                                                                                                                         'one '
                                                                                                                                                                         'standby '
                                                                                                                                                                         'master '
                                                                                                                                                                         'may '
                                                                                                                                                                         'be '
                                                                                                                                                                         'authorized '
                                                                                                                                                                         'at '
                                                                                                                                                                         'a '
                                                                                                                                                                         'time. '
                                                                                                                                                                         'A '
                                                                                                                                                                         'planned '
                                                                                                                                                                         'handover '
                                                                                                                                                                         'requires '
                                                                                                                                                                         'it '
                                                                                                                                                                         'to '
                                                                                                                                                                         'be '
                                                                                                                                                                         'reachable '
                                                                                                                                                                         'and '
                                                                                                                                                                         'have '
                                                                                                                                                                         'a '
                                                                                                                                                                         'current, '
                                                                                                                                                                         'confirmed '
                                                                                                                                                                         'backup.',
 'Pairing, Masterwechsel und Notfallübernahme ändern nichts daran, dass die physische Hardware jedes Geräts lokal verwaltet wird.': 'Pairing, '
                                                                                                                                    'master '
                                                                                                                                    'changes, '
                                                                                                                                    'and '
                                                                                                                                    'emergency '
                                                                                                                                    'takeover '
                                                                                                                                    'do '
                                                                                                                                    'not '
                                                                                                                                    'change '
                                                                                                                                    'the '
                                                                                                                                    'fact '
                                                                                                                                    'that '
                                                                                                                                    'each '
                                                                                                                                    'device '
                                                                                                                                    'manages '
                                                                                                                                    'its '
                                                                                                                                    'own '
                                                                                                                                    'physical '
                                                                                                                                    'hardware '
                                                                                                                                    'locally.',
 'CURNT speichert Zugangsdaten in der privaten Konfiguration. Gespeicherte Passwörter und Home-Assistant-Tokens werden nicht wieder im Browser angezeigt.': 'CURNT '
                                                                                                                                                            'stores '
                                                                                                                                                            'credentials '
                                                                                                                                                            'in '
                                                                                                                                                            'its '
                                                                                                                                                            'private '
                                                                                                                                                            'configuration. '
                                                                                                                                                            'Saved '
                                                                                                                                                            'passwords '
                                                                                                                                                            'and '
                                                                                                                                                            'Home '
                                                                                                                                                            'Assistant '
                                                                                                                                                            'tokens '
                                                                                                                                                            'are '
                                                                                                                                                            'not '
                                                                                                                                                            'shown '
                                                                                                                                                            'again '
                                                                                                                                                            'in '
                                                                                                                                                            'the '
                                                                                                                                                            'browser.',
 'Ein leer gelassenes Passwort- oder Tokenfeld behält den bereits gespeicherten Wert bei, sofern die jeweilige Einstellung dies ausdrücklich so beschreibt.': 'Leaving '
                                                                                                                                                              'a '
                                                                                                                                                              'password '
                                                                                                                                                              'or '
                                                                                                                                                              'token '
                                                                                                                                                              'field '
                                                                                                                                                              'empty '
                                                                                                                                                              'retains '
                                                                                                                                                              'the '
                                                                                                                                                              'saved '
                                                                                                                                                              'value '
                                                                                                                                                              'if '
                                                                                                                                                              'the '
                                                                                                                                                              'relevant '
                                                                                                                                                              'setting '
                                                                                                                                                              'explicitly '
                                                                                                                                                              'states '
                                                                                                                                                              'this '
                                                                                                                                                              'behavior.'})

# Remaining rendered static messages, including release notes and split help text.
EN_MESSAGES.update({'lädt': 'loading',
 'Bluetooth-Discovery folgt jetzt dem auf MoD verifizierten normalen BlueZ-Scanpfad; schwache Geräte werden vor Detailabfragen verworfen und MeshCore wird ausschließlich über den Companion-Service erkannt.': 'Bluetooth '
                                                                                                                                                                                                                'discovery '
                                                                                                                                                                                                                'now '
                                                                                                                                                                                                                'follows '
                                                                                                                                                                                                                'the '
                                                                                                                                                                                                                'normal '
                                                                                                                                                                                                                'BlueZ '
                                                                                                                                                                                                                'scan '
                                                                                                                                                                                                                'path '
                                                                                                                                                                                                                'verified '
                                                                                                                                                                                                                'on '
                                                                                                                                                                                                                'MoD; '
                                                                                                                                                                                                                'weak '
                                                                                                                                                                                                                'devices '
                                                                                                                                                                                                                'are '
                                                                                                                                                                                                                'rejected '
                                                                                                                                                                                                                'before '
                                                                                                                                                                                                                'detail '
                                                                                                                                                                                                                'queries, '
                                                                                                                                                                                                                'and '
                                                                                                                                                                                                                'MeshCore '
                                                                                                                                                                                                                'is '
                                                                                                                                                                                                                'identified '
                                                                                                                                                                                                                'exclusively '
                                                                                                                                                                                                                'through '
                                                                                                                                                                                                                'its '
                                                                                                                                                                                                                'companion '
                                                                                                                                                                                                                'service.',
 'Bluetooth-Discovery setzt den −80-dBm-Filter direkt in BlueZ und aktiviert DuplicateData, damit auch bereits bekannte Geräte bei einem neuen manuellen Scan wieder gemeldet werden.': 'Bluetooth '
                                                                                                                                                                                        'discovery '
                                                                                                                                                                                        'applies '
                                                                                                                                                                                        'the '
                                                                                                                                                                                        '−80 '
                                                                                                                                                                                        'dBm '
                                                                                                                                                                                        'filter '
                                                                                                                                                                                        'directly '
                                                                                                                                                                                        'in '
                                                                                                                                                                                        'BlueZ '
                                                                                                                                                                                        'and '
                                                                                                                                                                                        'enables '
                                                                                                                                                                                        'DuplicateData '
                                                                                                                                                                                        'so '
                                                                                                                                                                                        'previously '
                                                                                                                                                                                        'known '
                                                                                                                                                                                        'devices '
                                                                                                                                                                                        'are '
                                                                                                                                                                                        'reported '
                                                                                                                                                                                        'again '
                                                                                                                                                                                        'during '
                                                                                                                                                                                        'a '
                                                                                                                                                                                        'new '
                                                                                                                                                                                        'manual '
                                                                                                                                                                                        'scan.',
 'Bluetooth-Scan filtert schwache Geräte vor der Detailauflösung.': 'Bluetooth scanning filters out weak '
                                                                    'devices before resolving their details.',
 'Bluetooth-rfkill wird beim Boot systemseitig vorbereitet; der rc14-sudo-Helper wurde vollständig entfernt.': 'Bluetooth '
                                                                                                               'rfkill '
                                                                                                               'is '
                                                                                                               'prepared '
                                                                                                               'by '
                                                                                                               'the '
                                                                                                               'system '
                                                                                                               'at '
                                                                                                               'boot; '
                                                                                                               'the '
                                                                                                               'rc14 '
                                                                                                               'sudo '
                                                                                                               'helper '
                                                                                                               'has '
                                                                                                               'been '
                                                                                                               'removed '
                                                                                                               'completely.',
 'Recovery-/Effizienz-Hardening: sichererer Verbund-Setup-Default, geschützter Identity-Restore, weniger SD-Schreibverstärkung, Reboot-Loop-Schutz und kompakterer Abfahrts-Overview.': 'Recovery '
                                                                                                                                                                                        'and '
                                                                                                                                                                                        'efficiency '
                                                                                                                                                                                        'improvements: '
                                                                                                                                                                                        'safer '
                                                                                                                                                                                        'cluster '
                                                                                                                                                                                        'setup '
                                                                                                                                                                                        'defaults, '
                                                                                                                                                                                        'protected '
                                                                                                                                                                                        'identity '
                                                                                                                                                                                        'restore, '
                                                                                                                                                                                        'reduced '
                                                                                                                                                                                        'SD-card '
                                                                                                                                                                                        'writes, '
                                                                                                                                                                                        'reboot-loop '
                                                                                                                                                                                        'protection, '
                                                                                                                                                                                        'and '
                                                                                                                                                                                        'a '
                                                                                                                                                                                        'more '
                                                                                                                                                                                        'compact '
                                                                                                                                                                                        'departure '
                                                                                                                                                                                        'Overview.',
 'Meshtastic-Transport über den erkannten Bluetooth-Companion mit Channel-Synchronisierung.': 'Meshtastic '
                                                                                              'transport '
                                                                                              'through the '
                                                                                              'detected '
                                                                                              'Bluetooth '
                                                                                              'companion '
                                                                                              'with channel '
                                                                                              'synchronization.',
 'Bluetooth-Companions können beim ersten Koppeln eine PIN verwenden; MeshCore 123456 ist vorbelegt und wird nicht gespeichert.': 'Bluetooth '
                                                                                                                                  'companions '
                                                                                                                                  'can '
                                                                                                                                  'use '
                                                                                                                                  'a '
                                                                                                                                  'PIN '
                                                                                                                                  'for '
                                                                                                                                  'initial '
                                                                                                                                  'pairing; '
                                                                                                                                  'MeshCore '
                                                                                                                                  'defaults '
                                                                                                                                  'to '
                                                                                                                                  '123456, '
                                                                                                                                  'which '
                                                                                                                                  'is '
                                                                                                                                  'not '
                                                                                                                                  'saved.',
 'Akku-Kalibrierhistorie ignoriert isolierte A→B→A-Prozent-Ausreißer für die Wechsel-/Aktivitätsbasis; Rohmessungen bleiben unverändert erhalten.': 'Battery '
                                                                                                                                                    'calibration '
                                                                                                                                                    'history '
                                                                                                                                                    'ignores '
                                                                                                                                                    'isolated '
                                                                                                                                                    'A→B→A '
                                                                                                                                                    'percentage '
                                                                                                                                                    'outliers '
                                                                                                                                                    'when '
                                                                                                                                                    'determining '
                                                                                                                                                    'changes '
                                                                                                                                                    'and '
                                                                                                                                                    'activity; '
                                                                                                                                                    'raw '
                                                                                                                                                    'measurements '
                                                                                                                                                    'are '
                                                                                                                                                    'preserved.',
 'Verbundene Gerätezeile mit mittig einsortiertem Master, zentrierte Einzel-Vorschauauswahl und schärfere Akku-Prozenttypografie auf Pink.': 'Connected-device '
                                                                                                                                             'row '
                                                                                                                                             'with '
                                                                                                                                             'the '
                                                                                                                                             'master '
                                                                                                                                             'centered, '
                                                                                                                                             'centered '
                                                                                                                                             'individual '
                                                                                                                                             'preview '
                                                                                                                                             'selection, '
                                                                                                                                             'and '
                                                                                                                                             'sharper '
                                                                                                                                             'battery-percentage '
                                                                                                                                             'typography '
                                                                                                                                             'on '
                                                                                                                                             'Pink.',
 'Generische Tasten-Unterstützung verbindet TTP223- und physische Node-Tasten mit demselben CURNT-Eingabevertrag; EE04/Pink kann seine drei Board-Tasten als Capabilities melden.': 'Generic '
                                                                                                                                                                                    'button '
                                                                                                                                                                                    'support '
                                                                                                                                                                                    'unifies '
                                                                                                                                                                                    'TTP223 '
                                                                                                                                                                                    'and '
                                                                                                                                                                                    'physical '
                                                                                                                                                                                    'node '
                                                                                                                                                                                    'buttons '
                                                                                                                                                                                    'under '
                                                                                                                                                                                    'the '
                                                                                                                                                                                    'same '
                                                                                                                                                                                    'CURNT '
                                                                                                                                                                                    'input '
                                                                                                                                                                                    'contract; '
                                                                                                                                                                                    'EE04/Pink '
                                                                                                                                                                                    'can '
                                                                                                                                                                                    'report '
                                                                                                                                                                                    'its '
                                                                                                                                                                                    'three '
                                                                                                                                                                                    'onboard '
                                                                                                                                                                                    'buttons '
                                                                                                                                                                                    'as '
                                                                                                                                                                                    'capabilities.',
 'Die Webnavigation folgt den tatsächlichen Gerätefähigkeiten: Headless-Geräte zeigen keine Anzeige-Seite, Geräte ohne Eingabehardware keine Bedienungsseite.': 'Web '
                                                                                                                                                                'navigation '
                                                                                                                                                                'follows '
                                                                                                                                                                'actual '
                                                                                                                                                                'device '
                                                                                                                                                                'capabilities: '
                                                                                                                                                                'headless '
                                                                                                                                                                'devices '
                                                                                                                                                                'do '
                                                                                                                                                                'not '
                                                                                                                                                                'show '
                                                                                                                                                                'a '
                                                                                                                                                                'display '
                                                                                                                                                                'page, '
                                                                                                                                                                'and '
                                                                                                                                                                'devices '
                                                                                                                                                                'without '
                                                                                                                                                                'input '
                                                                                                                                                                'hardware '
                                                                                                                                                                'do '
                                                                                                                                                                'not '
                                                                                                                                                                'show '
                                                                                                                                                                'a '
                                                                                                                                                                'controls '
                                                                                                                                                                'page.',
 'Raspberry-Satellites zeigen ihre gemeldete lokale Hardware wieder vollständig in der Diagnose.': 'Raspberry '
                                                                                                   'satellites '
                                                                                                   'again '
                                                                                                   'show all '
                                                                                                   'reported '
                                                                                                   'local '
                                                                                                   'hardware '
                                                                                                   'in '
                                                                                                   'diagnostics.',
 'Stable-Updater, Wartungsmodus und persistente Sleep-Telemetrie für Akku-/Deep-Sleep-Nodes.': 'Stable '
                                                                                               'updater, '
                                                                                               'maintenance '
                                                                                               'mode, and '
                                                                                               'persistent '
                                                                                               'sleep '
                                                                                               'telemetry '
                                                                                               'for '
                                                                                               'battery/deep-sleep '
                                                                                               'nodes.',
 'Verkleinert das fertige CURNT-Bild proportional und zentriert es auf weißem Hintergrund. Für Rahmen oder Passepartouts. Volle Größe: 480 × 800 px; aktuell etwa 480 × 800 px.': 'Proportionally '
                                                                                                                                                                                  'scales '
                                                                                                                                                                                  'down '
                                                                                                                                                                                  'the '
                                                                                                                                                                                  'finished '
                                                                                                                                                                                  'CURNT '
                                                                                                                                                                                  'image '
                                                                                                                                                                                  'and '
                                                                                                                                                                                  'centers '
                                                                                                                                                                                  'it '
                                                                                                                                                                                  'on '
                                                                                                                                                                                  'a '
                                                                                                                                                                                  'white '
                                                                                                                                                                                  'background. '
                                                                                                                                                                                  'Suitable '
                                                                                                                                                                                  'for '
                                                                                                                                                                                  'frames '
                                                                                                                                                                                  'or '
                                                                                                                                                                                  'mats. '
                                                                                                                                                                                  'Full '
                                                                                                                                                                                  'size: '
                                                                                                                                                                                  '480 '
                                                                                                                                                                                  '× '
                                                                                                                                                                                  '800 '
                                                                                                                                                                                  'px; '
                                                                                                                                                                                  'currently '
                                                                                                                                                                                  'approximately '
                                                                                                                                                                                  '480 '
                                                                                                                                                                                  '× '
                                                                                                                                                                                  '800 '
                                                                                                                                                                                  'px.',
 'Beim ersten Verbinden kann der Companion eine Bluetooth-PIN verlangen. Für MeshCore ist': 'On the first '
                                                                                            'connection, the '
                                                                                            'companion may '
                                                                                            'request a '
                                                                                            'Bluetooth PIN. '
                                                                                            'For MeshCore,',
 'der übliche Standardwert; CURNT verwendet die PIN nur für diesen Kopplungsversuch und speichert sie nicht.': 'is '
                                                                                                               'the '
                                                                                                               'usual '
                                                                                                               'default; '
                                                                                                               'CURNT '
                                                                                                               'uses '
                                                                                                               'the '
                                                                                                               'PIN '
                                                                                                               'only '
                                                                                                               'for '
                                                                                                               'this '
                                                                                                               'pairing '
                                                                                                               'attempt '
                                                                                                               'and '
                                                                                                               'does '
                                                                                                               'not '
                                                                                                               'save '
                                                                                                               'it.',
 'CURNT liest den stündlichen Forecast der zugehörigen Home-Assistant-Weather-Entity über': 'CURNT reads the '
                                                                                            'hourly forecast '
                                                                                            'from the '
                                                                                            'corresponding '
                                                                                            'Home Assistant '
                                                                                            'weather entity '
                                                                                            'through',
 '. Ein zusätzlicher Wetterzustand-Sensor muss nicht aktiviert werden. Ist der stündliche Forecast nicht verfügbar, bleibt das normale Regenfenster vollständig erhalten; lediglich die zusätzliche Aufteilung in Gewitterabschnitte entfällt.': '. '
                                                                                                                                                                                                                                                 'No '
                                                                                                                                                                                                                                                 'additional '
                                                                                                                                                                                                                                                 'weather-condition '
                                                                                                                                                                                                                                                 'sensor '
                                                                                                                                                                                                                                                 'needs '
                                                                                                                                                                                                                                                 'to '
                                                                                                                                                                                                                                                 'be '
                                                                                                                                                                                                                                                 'enabled. '
                                                                                                                                                                                                                                                 'If '
                                                                                                                                                                                                                                                 'the '
                                                                                                                                                                                                                                                 'hourly '
                                                                                                                                                                                                                                                 'forecast '
                                                                                                                                                                                                                                                 'is '
                                                                                                                                                                                                                                                 'unavailable, '
                                                                                                                                                                                                                                                 'the '
                                                                                                                                                                                                                                                 'normal '
                                                                                                                                                                                                                                                 'rain '
                                                                                                                                                                                                                                                 'window '
                                                                                                                                                                                                                                                 'remains '
                                                                                                                                                                                                                                                 'fully '
                                                                                                                                                                                                                                                 'functional; '
                                                                                                                                                                                                                                                 'only '
                                                                                                                                                                                                                                                 'the '
                                                                                                                                                                                                                                                 'additional '
                                                                                                                                                                                                                                                 'separation '
                                                                                                                                                                                                                                                 'into '
                                                                                                                                                                                                                                                 'thunderstorm '
                                                                                                                                                                                                                                                 'periods '
                                                                                                                                                                                                                                                 'is '
                                                                                                                                                                                                                                                 'omitted.',
 'Ein dafür geeignetes, bereits gekoppeltes CURNT kann als Standby-Master autorisiert werden. Es bleibt im normalen Betrieb ein passives Display, erhält aber ein Disaster-Recovery-Backup der masterseitigen CURNT-Daten. Kritische Änderungen werden möglichst unmittelbar gesichert; zusätzlich wird ein fälliges Backup regelmäßig übertragen.': 'An '
                                                                                                                                                                                                                                                                                                                                                     'eligible, '
                                                                                                                                                                                                                                                                                                                                                     'already '
                                                                                                                                                                                                                                                                                                                                                     'paired '
                                                                                                                                                                                                                                                                                                                                                     'CURNT '
                                                                                                                                                                                                                                                                                                                                                     'can '
                                                                                                                                                                                                                                                                                                                                                     'be '
                                                                                                                                                                                                                                                                                                                                                     'authorized '
                                                                                                                                                                                                                                                                                                                                                     'as '
                                                                                                                                                                                                                                                                                                                                                     'standby '
                                                                                                                                                                                                                                                                                                                                                     'master. '
                                                                                                                                                                                                                                                                                                                                                     'During '
                                                                                                                                                                                                                                                                                                                                                     'normal '
                                                                                                                                                                                                                                                                                                                                                     'operation '
                                                                                                                                                                                                                                                                                                                                                     'it '
                                                                                                                                                                                                                                                                                                                                                     'remains '
                                                                                                                                                                                                                                                                                                                                                     'a '
                                                                                                                                                                                                                                                                                                                                                     'passive '
                                                                                                                                                                                                                                                                                                                                                     'display '
                                                                                                                                                                                                                                                                                                                                                     'but '
                                                                                                                                                                                                                                                                                                                                                     'receives '
                                                                                                                                                                                                                                                                                                                                                     'a '
                                                                                                                                                                                                                                                                                                                                                     'disaster-recovery '
                                                                                                                                                                                                                                                                                                                                                     'backup '
                                                                                                                                                                                                                                                                                                                                                     'of '
                                                                                                                                                                                                                                                                                                                                                     'the '
                                                                                                                                                                                                                                                                                                                                                     "master's "
                                                                                                                                                                                                                                                                                                                                                     'CURNT '
                                                                                                                                                                                                                                                                                                                                                     'data. '
                                                                                                                                                                                                                                                                                                                                                     'Critical '
                                                                                                                                                                                                                                                                                                                                                     'changes '
                                                                                                                                                                                                                                                                                                                                                     'are '
                                                                                                                                                                                                                                                                                                                                                     'backed '
                                                                                                                                                                                                                                                                                                                                                     'up '
                                                                                                                                                                                                                                                                                                                                                     'as '
                                                                                                                                                                                                                                                                                                                                                     'promptly '
                                                                                                                                                                                                                                                                                                                                                     'as '
                                                                                                                                                                                                                                                                                                                                                     'possible; '
                                                                                                                                                                                                                                                                                                                                                     'scheduled '
                                                                                                                                                                                                                                                                                                                                                     'backups '
                                                                                                                                                                                                                                                                                                                                                     'are '
                                                                                                                                                                                                                                                                                                                                                     'also '
                                                                                                                                                                                                                                                                                                                                                     'transferred '
                                                                                                                                                                                                                                                                                                                                                     'regularly.',
 'Bei einer normalen Übergabe übergibt der aktive Master seine Rolle ausdrücklich an den Standby. Der bisherige Master wird anschließend selbst zum Standby. CURNT erhöht dabei die Authority-Epoch, damit alle Geräte eindeutig erkennen können, welcher Master aktuell gültig ist.': 'During '
                                                                                                                                                                                                                                                                                       'a '
                                                                                                                                                                                                                                                                                       'planned '
                                                                                                                                                                                                                                                                                       'handover, '
                                                                                                                                                                                                                                                                                       'the '
                                                                                                                                                                                                                                                                                       'active '
                                                                                                                                                                                                                                                                                       'master '
                                                                                                                                                                                                                                                                                       'explicitly '
                                                                                                                                                                                                                                                                                       'transfers '
                                                                                                                                                                                                                                                                                       'its '
                                                                                                                                                                                                                                                                                       'role '
                                                                                                                                                                                                                                                                                       'to '
                                                                                                                                                                                                                                                                                       'the '
                                                                                                                                                                                                                                                                                       'standby. '
                                                                                                                                                                                                                                                                                       'The '
                                                                                                                                                                                                                                                                                       'former '
                                                                                                                                                                                                                                                                                       'master '
                                                                                                                                                                                                                                                                                       'then '
                                                                                                                                                                                                                                                                                       'becomes '
                                                                                                                                                                                                                                                                                       'the '
                                                                                                                                                                                                                                                                                       'standby. '
                                                                                                                                                                                                                                                                                       'CURNT '
                                                                                                                                                                                                                                                                                       'increments '
                                                                                                                                                                                                                                                                                       'the '
                                                                                                                                                                                                                                                                                       'authority '
                                                                                                                                                                                                                                                                                       'epoch '
                                                                                                                                                                                                                                                                                       'so '
                                                                                                                                                                                                                                                                                       'all '
                                                                                                                                                                                                                                                                                       'devices '
                                                                                                                                                                                                                                                                                       'can '
                                                                                                                                                                                                                                                                                       'identify '
                                                                                                                                                                                                                                                                                       'the '
                                                                                                                                                                                                                                                                                       'current '
                                                                                                                                                                                                                                                                                       'valid '
                                                                                                                                                                                                                                                                                       'master.',
 'Ist der bisherige Master ausgeschaltet oder dauerhaft nicht erreichbar, kann der autorisierte Standby die Masterrolle manuell übernehmen. Diese Übernahme erfolgt niemals automatisch und muss ausdrücklich bestätigt werden. Voraussetzung ist ein gültiges, auf dem Standby bestätigtes Disaster-Recovery-Backup.': 'If '
                                                                                                                                                                                                                                                                                                                        'the '
                                                                                                                                                                                                                                                                                                                        'former '
                                                                                                                                                                                                                                                                                                                        'master '
                                                                                                                                                                                                                                                                                                                        'is '
                                                                                                                                                                                                                                                                                                                        'powered '
                                                                                                                                                                                                                                                                                                                        'off '
                                                                                                                                                                                                                                                                                                                        'or '
                                                                                                                                                                                                                                                                                                                        'permanently '
                                                                                                                                                                                                                                                                                                                        'unreachable, '
                                                                                                                                                                                                                                                                                                                        'the '
                                                                                                                                                                                                                                                                                                                        'authorized '
                                                                                                                                                                                                                                                                                                                        'standby '
                                                                                                                                                                                                                                                                                                                        'can '
                                                                                                                                                                                                                                                                                                                        'manually '
                                                                                                                                                                                                                                                                                                                        'take '
                                                                                                                                                                                                                                                                                                                        'over '
                                                                                                                                                                                                                                                                                                                        'the '
                                                                                                                                                                                                                                                                                                                        'master '
                                                                                                                                                                                                                                                                                                                        'role. '
                                                                                                                                                                                                                                                                                                                        'This '
                                                                                                                                                                                                                                                                                                                        'never '
                                                                                                                                                                                                                                                                                                                        'happens '
                                                                                                                                                                                                                                                                                                                        'automatically '
                                                                                                                                                                                                                                                                                                                        'and '
                                                                                                                                                                                                                                                                                                                        'requires '
                                                                                                                                                                                                                                                                                                                        'explicit '
                                                                                                                                                                                                                                                                                                                        'confirmation '
                                                                                                                                                                                                                                                                                                                        'and '
                                                                                                                                                                                                                                                                                                                        'a '
                                                                                                                                                                                                                                                                                                                        'valid '
                                                                                                                                                                                                                                                                                                                        'disaster-recovery '
                                                                                                                                                                                                                                                                                                                        'backup '
                                                                                                                                                                                                                                                                                                                        'confirmed '
                                                                                                                                                                                                                                                                                                                        'on '
                                                                                                                                                                                                                                                                                                                        'the '
                                                                                                                                                                                                                                                                                                                        'standby.',
 'Kommt der frühere Master später wieder online, erkennt er über die neuere Authority-Epoch, dass er nicht mehr der aktive Master ist. Dadurch sollen zwei gleichzeitig aktive Master verhindert werden.': 'If '
                                                                                                                                                                                                           'the '
                                                                                                                                                                                                           'former '
                                                                                                                                                                                                           'master '
                                                                                                                                                                                                           'comes '
                                                                                                                                                                                                           'online '
                                                                                                                                                                                                           'again, '
                                                                                                                                                                                                           'the '
                                                                                                                                                                                                           'newer '
                                                                                                                                                                                                           'authority '
                                                                                                                                                                                                           'epoch '
                                                                                                                                                                                                           'tells '
                                                                                                                                                                                                           'it '
                                                                                                                                                                                                           'that '
                                                                                                                                                                                                           'it '
                                                                                                                                                                                                           'is '
                                                                                                                                                                                                           'no '
                                                                                                                                                                                                           'longer '
                                                                                                                                                                                                           'the '
                                                                                                                                                                                                           'active '
                                                                                                                                                                                                           'master. '
                                                                                                                                                                                                           'This '
                                                                                                                                                                                                           'is '
                                                                                                                                                                                                           'intended '
                                                                                                                                                                                                           'to '
                                                                                                                                                                                                           'prevent '
                                                                                                                                                                                                           'two '
                                                                                                                                                                                                           'active '
                                                                                                                                                                                                           'masters '
                                                                                                                                                                                                           'from '
                                                                                                                                                                                                           'operating '
                                                                                                                                                                                                           'simultaneously.'})
EN_MESSAGES.update({
    'Automatisch: Die am häufigsten bewusst gewählte Unterseite wird zur Startseite. Speichern, Neuladen und automatisches Öffnen zählen nicht als Auswahl.': 'Automatic: The subpage you explicitly select most often becomes the start page. Saving, reloading, and automatic opening do not count as selections.',
})

# Follow-up audit of actual rendered English text nodes.
EN_MESSAGES.update({'Nicht festgelegt': 'Not set',
 'MeshCoreTastic als effizienter Bluetooth-Pull: kurz verbinden, Nachrichten/Channels abrufen, wieder trennen; Bluetooth-Suche nur auf Knopfdruck.': 'MeshCoreTastic '
                                                                                                                                                     'uses '
                                                                                                                                                     'efficient '
                                                                                                                                                     'Bluetooth '
                                                                                                                                                     'polling: '
                                                                                                                                                     'connect '
                                                                                                                                                     'briefly, '
                                                                                                                                                     'retrieve '
                                                                                                                                                     'messages/channels, '
                                                                                                                                                     'then '
                                                                                                                                                     'disconnect; '
                                                                                                                                                     'Bluetooth '
                                                                                                                                                     'scanning '
                                                                                                                                                     'starts '
                                                                                                                                                     'only '
                                                                                                                                                     'on '
                                                                                                                                                     'request.',
 'Akku-/Deep-Sleep-Diagnose und Akkuhistorie wurden erweitert. Die CURNT-Mode-Akkuanzeige ist eine ruhige Kontur und erscheint nun auch sofort in der initialen Pink-Browser-Vorschau.': 'Battery/deep-sleep '
                                                                                                                                                                                         'diagnostics '
                                                                                                                                                                                         'and '
                                                                                                                                                                                         'battery '
                                                                                                                                                                                         'history '
                                                                                                                                                                                         'have '
                                                                                                                                                                                         'been '
                                                                                                                                                                                         'extended. '
                                                                                                                                                                                         'The '
                                                                                                                                                                                         'CURNT '
                                                                                                                                                                                         'Mode '
                                                                                                                                                                                         'battery '
                                                                                                                                                                                         'indicator '
                                                                                                                                                                                         'uses '
                                                                                                                                                                                         'a '
                                                                                                                                                                                         'subtle '
                                                                                                                                                                                         'outline '
                                                                                                                                                                                         'and '
                                                                                                                                                                                         'now '
                                                                                                                                                                                         'appears '
                                                                                                                                                                                         'immediately '
                                                                                                                                                                                         'in '
                                                                                                                                                                                         "Pink's "
                                                                                                                                                                                         'initial '
                                                                                                                                                                                         'browser '
                                                                                                                                                                                         'preview.',
 'Lokale Hardware und die Displays im CURNT-Verbund.': 'Local hardware and displays in the CURNT cluster.',
 'ⓘ Was wird lokal verwaltet?': 'ⓘ What is managed locally?',
 'ⓘ Wie funktioniert der CURNT-Verbund?': 'ⓘ How does the CURNT cluster work?',
 'ⓘ Warum ist Hardware lokal?': 'ⓘ Why is hardware managed locally?',
 'Limiter deaktivieren – nur bei externer 5-V-Stromversorgung': 'Disable limiter – only with external 5 V '
                                                                'power',
 'Ruft MeshCore-Nachrichten kurzzeitig per Bluetooth ab und zeigt sie auf CURNT.': 'Briefly retrieves '
                                                                                   'MeshCore messages over '
                                                                                   'Bluetooth and displays '
                                                                                   'them on CURNT.',
 'Wetter ist die Standardanzeige.': 'Weather is the default screen.',
 'Warnungen werden bei Bedarf immer zuerst angezeigt.': 'Warnings always appear first when applicable.',
 'Als Alternative zur Position davor': 'As an alternative to the preceding position',
 'Move Innerhalb der Position up': 'Move up within position',
 'Move Innerhalb der Position down': 'Move down within position',
 'Die Standardanzeige bleibt die Grundansicht.': 'The default screen remains the base view.',
 'ⓘ Wie funktioniert die technische Aktualisierung?': 'ⓘ How does technical refresh work?',
 'Aktualisieren bei': 'Refresh on',
 'Separater Sensor im Innenraum. Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Separate '
                                                                                                'indoor '
                                                                                                'sensor. '
                                                                                                'Search Home '
                                                                                                'Assistant '
                                                                                                'or enter '
                                                                                                'the entity '
                                                                                                'ID '
                                                                                                'directly.',
 'Minimum des aktuellen Tages Suche in Home Assistant oder trage die Entity-ID direkt ein.': "Current day's "
                                                                                             'minimum. '
                                                                                             'Search Home '
                                                                                             'Assistant or '
                                                                                             'enter the '
                                                                                             'entity ID '
                                                                                             'directly.',
 'Maximum des aktuellen Tages Suche in Home Assistant oder trage die Entity-ID direkt ein.': "Current day's "
                                                                                             'maximum. '
                                                                                             'Search Home '
                                                                                             'Assistant or '
                                                                                             'enter the '
                                                                                             'entity ID '
                                                                                             'directly.',
 ', wird dieser Abschnitt als eigenes Gewitterfenster dargestellt; Gewitter erzeugt niemals selbst ein Regenfenster.': ', '
                                                                                                                       'that '
                                                                                                                       'period '
                                                                                                                       'is '
                                                                                                                       'shown '
                                                                                                                       'as '
                                                                                                                       'a '
                                                                                                                       'separate '
                                                                                                                       'thunderstorm '
                                                                                                                       'window; '
                                                                                                                       'thunderstorms '
                                                                                                                       'never '
                                                                                                                       'create '
                                                                                                                       'a '
                                                                                                                       'rain '
                                                                                                                       'window '
                                                                                                                       'on '
                                                                                                                       'their '
                                                                                                                       'own.',
 'Suche in Home Assistant oder trage die Entity-ID direkt ein.': 'Search Home Assistant or enter the entity '
                                                                 'ID directly.',
 'NINA verwendet den gemeinsamen Benachrichtigungskanal von CURNT; es gibt keinen separaten Warnungs-Ausgabepfad.': 'NINA '
                                                                                                                    'uses '
                                                                                                                    "CURNT's "
                                                                                                                    'shared '
                                                                                                                    'notification '
                                                                                                                    'channel; '
                                                                                                                    'there '
                                                                                                                    'is '
                                                                                                                    'no '
                                                                                                                    'separate '
                                                                                                                    'warning '
                                                                                                                    'output '
                                                                                                                    'path.',
 'ⓘ Wie funktioniert die MeshCore-Beleuchtung?': 'ⓘ How does MeshCore lighting work?',
 'Peak – 80 % → aus': 'Peak – 80% → off',
 'Channel-Verlauf – bei neuer Nachricht wechseln': 'Channel history – switch on new message',
 'Bei neuer Nachricht': 'On new message',
 'Wenn Tasten oder Touchsensoren vorhanden sind, kann die Nachricht damit vor Ablauf der Anzeigedauer geschlossen werden.': 'If '
                                                                                                                            'buttons '
                                                                                                                            'or '
                                                                                                                            'touch '
                                                                                                                            'sensors '
                                                                                                                            'are '
                                                                                                                            'available, '
                                                                                                                            'they '
                                                                                                                            'can '
                                                                                                                            'dismiss '
                                                                                                                            'the '
                                                                                                                            'message '
                                                                                                                            'before '
                                                                                                                            'its '
                                                                                                                            'display '
                                                                                                                            'duration '
                                                                                                                            'expires.',
 'ⓘ Was unterscheidet Overview und CURNT Mode?': 'ⓘ What is the difference between Overview and CURNT Mode?',
 'ⓘ Wie funktioniert die Standardanzeige?': 'ⓘ How does the default screen work?',
 'ⓘ Wie funktioniert der Nachtmodus?': 'ⓘ How does night mode work?',
 'ⓘ Wie funktionieren die Overview-Ansichten?': 'ⓘ How do Overview views work?',
 'ⓘ Wie funktioniert der WLAN-QR-Code?': 'ⓘ How does the Wi-Fi QR code work?',
 'startet sofort mit 80 % Helligkeit und fadet innerhalb genau einer Sekunde auf aus. Peak hat deshalb keine einstellbare Leuchtdauer.': 'starts '
                                                                                                                                         'immediately '
                                                                                                                                         'at '
                                                                                                                                         '80% '
                                                                                                                                         'brightness '
                                                                                                                                         'and '
                                                                                                                                         'fades '
                                                                                                                                         'to '
                                                                                                                                         'off '
                                                                                                                                         'in '
                                                                                                                                         'exactly '
                                                                                                                                         'one '
                                                                                                                                         'second. '
                                                                                                                                         'Peak '
                                                                                                                                         'therefore '
                                                                                                                                         'has '
                                                                                                                                         'no '
                                                                                                                                         'adjustable '
                                                                                                                                         'duration.',
 'Overview- und CURNT-Mode-Leuchtdauer': 'Overview and CURNT Mode lighting duration',
 'Bei Pulsieren bestimmt': 'For pulsing, determines',
 'Welche Nachricht wird angezeigt?': 'Which message is shown?',
 'Sind mehrere Benachrichtigungen gleichzeitig relevant, zeigt CURNT die zuletzt aktualisierte aktive Benachrichtigung. Die Modulreihenfolge entscheidet nur noch als technischer Fallback, falls eine Quelle keinen Zeitstempel liefert.': 'If '
                                                                                                                                                                                                                                            'several '
                                                                                                                                                                                                                                            'notifications '
                                                                                                                                                                                                                                            'are '
                                                                                                                                                                                                                                            'relevant '
                                                                                                                                                                                                                                            'at '
                                                                                                                                                                                                                                            'once, '
                                                                                                                                                                                                                                            'CURNT '
                                                                                                                                                                                                                                            'shows '
                                                                                                                                                                                                                                            'the '
                                                                                                                                                                                                                                            'most '
                                                                                                                                                                                                                                            'recently '
                                                                                                                                                                                                                                            'updated '
                                                                                                                                                                                                                                            'active '
                                                                                                                                                                                                                                            'notification. '
                                                                                                                                                                                                                                            'Module '
                                                                                                                                                                                                                                            'order '
                                                                                                                                                                                                                                            'is '
                                                                                                                                                                                                                                            'only '
                                                                                                                                                                                                                                            'a '
                                                                                                                                                                                                                                            'technical '
                                                                                                                                                                                                                                            'fallback '
                                                                                                                                                                                                                                            'when '
                                                                                                                                                                                                                                            'a '
                                                                                                                                                                                                                                            'source '
                                                                                                                                                                                                                                            'has '
                                                                                                                                                                                                                                            'no '
                                                                                                                                                                                                                                            'timestamp.',
 'kombiniert mehrere aktuell relevante Informationen auf einer Seite.': 'combines multiple currently '
                                                                        'relevant pieces of information on '
                                                                        'one page.',
 'zeigt jeweils einen einzelnen Fokus-Screen.': 'shows one focused screen at a time.',
 'Eine Reihenfolge macht ein Modul nicht automatisch relevant. Conditions, Modulrelevanz und die vorhandenen Presentation-Regeln gelten weiterhin.': 'Ordering '
                                                                                                                                                     'does '
                                                                                                                                                     'not '
                                                                                                                                                     'automatically '
                                                                                                                                                     'make '
                                                                                                                                                     'a '
                                                                                                                                                     'module '
                                                                                                                                                     'relevant. '
                                                                                                                                                     'Conditions, '
                                                                                                                                                     'module '
                                                                                                                                                     'relevance, '
                                                                                                                                                     'and '
                                                                                                                                                     'existing '
                                                                                                                                                     'presentation '
                                                                                                                                                     'rules '
                                                                                                                                                     'still '
                                                                                                                                                     'apply.'})
EN_MESSAGES.update({'Innerhalb der Position': 'within position'})
EN_MESSAGES.update({'Startseite speichern': 'Save start page'})

# Module builder is a separate page: translate its entry, workflow and import
# controls with the same catalog used by the main device-first interface.
EN_MESSAGES.update({
    'Zurück zu Anzeige': 'Back to Display',
    'Modulbaukasten': 'Module builder',
    'So funktioniert der Modulbaukasten': 'How the module builder works',
    'Beschreiben': 'Describe',
    'Erzeugen & prüfen': 'Generate & validate',
    'Konfigurieren': 'Configure',
    'Modul mit KI erstellen': 'Create module with AI',
    'Installierte eigene Module': 'Installed custom modules',
    'Noch keine eigenen Module installiert.': 'No custom modules installed yet.',
    'Modul aus Text importieren': 'Import module from text',
    'ZIP-Modul importieren': 'Import ZIP module',
    'KI-Kontext': 'AI context',
    'KI-Prompt erzeugen': 'Generate AI prompt',
    'Prompt kopieren': 'Copy prompt',
    'Hier erscheint der vollständige Prompt.': 'The complete prompt will appear here.',
    'Oder lokale Text-/Bundle-Datei auswählen': 'Or select a local text/bundle file',
    'Prüfen und installieren': 'Validate and install',
    'ZIP prüfen und installieren': 'Validate and install ZIP',
    'Aktuellen KI-Modulvertrag herunterladen': 'Download current AI module contract',
    'Ausführbarer Code wird auch in ZIP-Dateien abgelehnt.': 'Executable code is rejected in ZIP files as well.',
    'Die Datei wird nur lokal im Browser gelesen und beim Import in das Textfeld übernommen.': 'The file is read locally in the browser and copied into the text field for import.',
    'Eigene CURNT-Module erstellen und sicher importieren. Installierte Module konfigurierst du anschließend wie mitgelieferte Module unter Anzeige → Module.': 'Create and safely import custom CURNT modules. Configure installed modules like built-in modules under Display → Modules.',
    'Formuliere Inhalt, HA-Daten, Darstellung und optionalen LED-Effekt.': 'Describe content, Home Assistant data, layout and optional LED effect.',
    'CURNT erstellt den API-2-Kontext; importierte Bundles werden vor der Installation validiert.': 'CURNT provides the API 2 context; imported bundles are validated before installation.',
    'Nach der Installation erscheint das Modul unter Anzeige → Module und wird dort wie ein mitgeliefertes Modul eingerichtet.': 'After installation, the module appears under Display → Modules and can be configured like a built-in module.',
    'Nach der Installation erscheint das Modul unter Anwendungen → Module und wird dort wie ein mitgeliefertes Modul eingerichtet.': 'After installation, the module appears under Applications → Modules and can be configured like a built-in module.',
})

# Module builder: remaining visible labels, help and input placeholders (2026-11-15).
EN_MESSAGES.update({
    'Zum Beispiel: welcher State/Attributwert ist Status, Hauptwert, Einheit, Titel oder Zusatzinformation?': 'For example: which state or attribute represents the status, main value, unit, title or additional information?',
    'Beschreibe Inhalt, Hierarchie und was bewusst nicht angezeigt werden soll.': 'Describe the content, visual hierarchy and what should intentionally be omitted.',
    '„Anzeigen in“ wird nach der Installation vom Nutzer wie bei Standardmodulen konfiguriert. Der Modulbaukasten beschränkt Morgenreport, Tagesansicht und Abendreport nicht vorab.': 'After installation, the user configures “Show in” just as for built-in modules. The module builder does not restrict morning, daytime or evening reports in advance.',
    'Zum Beispiel aktiv, fertig, Fehler, keine Daten. Beschreibe, was jeweils angezeigt werden soll.': 'For example: active, completed, error or no data. Describe what should be displayed in each case.',
    'Leer lassen = defensiver CURNT-Standard ohne Absturz.': 'Leave blank to use CURNT’s safe fallback behavior.',
    'Optional. Das Modul nutzt CURNTs gemeinsamen Notification-Vertrag: im Overview im gemeinsamen Inhaltsbereich, im CURNT Mode als kompaktes Overlay-Fähnchen. Es gibt dafür keine zweite Notification-Logik.': 'Optional. The module uses CURNT’s shared notification contract: in the shared content area in Overview and as a compact overlay in CURNT Mode. There is no separate notification engine.',
    'Notification verwenden': 'Use notification',
    'Absender / Quelle': 'Sender / source',
    'z. B. Statusdienst oder NINA': 'e.g. a status service or NINA',
    'Kurzer Notification-Text / Datenquelle': 'Short notification text / data source',
    'z. B. Bitte prüfen. Oder beschreibe, aus welchem HA-State/Attribut der kurze Text kommen soll.': 'e.g. Please check. Or describe which Home Assistant state or attribute should provide the short text.',
    'Die Notification führt keine eigene Bedingungs-, Trigger- oder Prioritätslogik ein. Ob das Modul relevant ist, bestimmen weiterhin die bestehenden Modulbedingungen, Relevanz- und Presentation-Regeln.': 'Notifications do not introduce separate condition, trigger or priority logic. Existing module conditions, relevance and presentation rules still determine eligibility.',
    'Modul-Relevanz / Mehrquellenvergleich': 'Module relevance / multi-source comparison',
    'Optional. Rein deklarative fachliche Relevanz des Moduls; getrennt von den zentral konfigurierbaren Anzeige-Bedingungen.': 'Optional. Declarative module relevance, separate from centrally configured display conditions.',
    'Vergleichsregeln': 'Comparison rules',
    'Zum Beispiel: mehrere Quellen; relevant wenn irgendein Status exakt attention ist. Quellen, Operatoren und Vergleichswerte beschreiben.': 'For example: multiple sources; relevant if any status equals attention. Describe sources, operators and comparison values.',
    'Mehrere Regeln mit ANY / ODER zusammenfassen': 'Combine multiple rules using ANY / OR',
    'Für API 2 kann die KI dafür [[relevance.any]] bzw. designbezogene Varianten verwenden. Keine eigene Conditions-, Scheduler- oder Triggerengine erzeugen.': 'For API 2, the AI may use [[relevance.any]] or its view-specific variants. Do not create a separate conditions, scheduling or trigger engine.',
    'Bedingung 1': 'Condition 1',
    'Bedingung 2': 'Condition 2',
    'Entity/Attribut, Vergleich und Zustand beschreiben, z. B. Status ist ein bestimmter Wert.': 'Describe the entity or attribute, comparison and state, e.g. status equals a specified value.',
    'Optional zweite Bedingung.': 'Optional second condition.',
    'Zum Beispiel Statuswechsel, geänderter Messwert, neuer Titel oder Scoreänderung. Nicht mit Anzeige-Bedingungen verwechseln.': 'For example: a status change, updated reading, new title or score change. Do not confuse refresh events with display conditions.',
    'Welche Ereignisse sollen das Modul im CURNT Mode in den Vordergrund holen?': 'Which events should bring the module to the foreground in CURNT Mode?',
    'Optional. Zum Beispiel Rennrunde, eingehender Anruf oder gestartete Session. Getrennt vom reinen Refresh.': 'Optional. For example: a race lap, incoming call or started session. Separate from refresh events.',
    'Optionale modulinterne Cadence in Minuten': 'Optional module cadence in minutes',
    'Einheiten / Rundung / Format': 'Units / rounding / format',
    'Optional, z. B. erforderliche HACS-Integration': 'Optional, e.g. a required HACS integration',
    'LED-Effekt': 'LED effect',
    'Farbe/Farbwirkung, Bewegung, Richtung, Geschwindigkeit, Helligkeit und Dauer beschreiben.': 'Describe color, appearance, motion, direction, speed, brightness and duration.',
    'Zum Beispiel nur bei einem bestimmten Modulzustand': 'For example, only during a specific module state',
    'Diese Module erscheinen unter': 'These modules appear under',
    'Anzeige → Module → Eigene Module': 'Display → Modules → Custom modules',
    '. Dort werden sie konfiguriert und können über': '. Configure them there or use',
    'Modul entfernen': 'Remove module',
    'wieder gelöscht werden.': 'to delete them.',
    'wähle eine lokale Text-/Bundle-Datei aus. V2 kann lokale Binärassets wie PNG über': 'select a local text or bundle file. V2 can include local binary assets such as PNG files using',
    'vollständig mittransportieren.': 'without losing their contents.',
    'Für Module mit mehreren lokalen Grafiken ist ZIP der bevorzugte Transportweg;': 'ZIP is the preferred format for modules with multiple local graphics;',
    ', README und': ', README and',
    'bleiben dabei gemeinsam im Bundle sichtbar.': 'remain together in the bundle.',
})

EN_MESSAGES.update({"Typ": "Type", "Nachricht": "Message", "Warnung": "Warning", "oder": "or"})

# Adaptive device start page controls, rendered independently of the display form.
EN_MESSAGES.update({
    "Startseite dieses CURNT": "Start page for this CURNT",
    "Startseitenmodus": "Start page mode",
    "Automatisch": "Automatic",
    "Feste Startseite": "Fixed start page",
    "Startseite speichern": "Save start page",
})

EN_MESSAGES.update({
    "Spotify Web API (ohne Home Assistant)": "Spotify Web API (without Home Assistant)",
    "Spotify über Home Assistant": "Spotify via Home Assistant",
    "Music Assistant über Home Assistant": "Music Assistant via Home Assistant",
    "Mit Spotify verbunden.": "Connected to Spotify.",
    "Spotify ist noch nicht autorisiert.": "Spotify has not been authorized yet.",
    "Spotify-Verbindung wird geprüft.": "Checking Spotify connection.",
    "Spotify begrenzt momentan die API-Abfragen.": "Spotify is currently rate-limiting API requests.",
    "Die Spotify-Autorisierung muss geprüft werden.": "Check Spotify authorization.",
    "Spotify ist momentan nicht erreichbar.": "Spotify is currently unavailable.",
    "Spotify-Verbindung nicht verfügbar.": "Spotify connection unavailable.",
    "Ein Spotify-Konto wird einmal am Master verbunden. Alle CURNT-Geräte können diese Datenquelle anschließend verwenden.": "Connect a Spotify account once on the master. All CURNT devices can then use this data source.",
    "Spotify-Zugang am Master einrichten": "Set up Spotify access on the master",
    "Wähle das Spotify-Wiedergabegerät für dieses CURNT oder ausdrücklich alle Räume. Music Assistant verwendet den gewählten Player selbst als Ziel.": "Select the Spotify playback device for this CURNT or explicitly choose all rooms. Music Assistant uses the selected player as its target.",
    "Bei Spotify muss zusätzlich die für dieses Display gewählte Wiedergabequelle passen; „Alle Räume“ hebt diese Einschränkung bewusst auf.": "With Spotify, the playback source selected for this display must also match; “All rooms” explicitly removes this constraint.",
    "Diese Datenquelle gilt für den gesamten CURNT-Verbund. Benötigt eine eigene Spotify-Developer-App und Spotify Premium.": "This data source is shared by the CURNT cluster. Requires your own Spotify developer app and Spotify Premium.",
    "Spotify-Konto verbinden / ändern": "Connect / change Spotify account",
    "1. Öffne das": "1. Open the",
    ", erstelle eine App für die Web API und hinterlege diese Redirect-URI exakt wie unten angegeben.": ", create a Web API app and register the redirect URI exactly as shown below.",
    "Für den normalen HTTP-Betrieb die numerische Loopback-Adresse verwenden.": "Use the numeric loopback address for normal HTTP installations.",
    "2. Spotify autorisieren": "2. Authorize Spotify",
    "Spotify-Autorisierung läuft. Füge die Rücksprungadresse aus dem geöffneten Spotify-Tab ein.": "Spotify authorization is in progress. Paste the callback URL from the Spotify tab.",
    "Spotify-Geräteliste aktualisieren": "Refresh Spotify device list",
    "Spotify-Geräteliste wird bei der nächsten regulären Abfrage aktualisiert.": "The Spotify device list will be refreshed on the next regular poll.",
    "Spotify-API-Kontingent ausgeschöpft.": "Spotify API quota exceeded.",
    "3. Autorisierung abschließen": "3. Complete authorization",
    "Die Spotify-Anmeldung öffnet einen neuen Tab. Nach der Freigabe kann der Browser „Verbindung fehlgeschlagen“ anzeigen. Das ist bei der Loopback-Adresse normal. Kopiere die vollständige Adresse aus der Adresszeile des neuen Tabs und füge sie hier ein. Sie enthält einen einmaligen Code; nicht weitergeben. Der Vorgang ist zehn Minuten gültig.": "Spotify sign-in opens a new tab. After approval, your browser may show a connection error. This is expected with a loopback address. Copy the full URL from the new tab and paste it here. It contains a one-time code; do not share it. This authorization is valid for ten minutes.",
})

# CURNT rc92: system-page section labels.
EN_MESSAGES.update({
    "Zugangsdaten & Integrationen": "Credentials & integrations",
})

# rc156: Core setup, system and action feedback.
EN_MESSAGES.update({'Aktion fehlgeschlagen: Ungültige oder abgelaufene Formularsitzung.': 'Action failed: Invalid or expired form session.', 'Badgeware-Gerät hinzugefügt.': 'Badgeware device added.', 'Geräteeinstellungen gespeichert.': 'Device settings saved.', 'Raum hinzugefügt.': 'Room added.', 'Badgeware-Gerät entfernt.': 'Badgeware device removed.', 'Aktuell ist kein weiterer Benachrichtigungskanal aktiviert.': 'No additional notification channel is enabled.', 'Alle hier eingerichteten Integrationen stehen dem gesamten CURNT-Verbund zur Verfügung.': 'Integrations configured here are available to CURNT devices.', 'Bitte die vorherigen Einrichtungsschritte abschließen.': 'Complete the previous setup steps first.', 'CURNT Schritt für Schritt neu einrichten.': 'Set up CURNT step by step.', 'CURNT ändert damit die Zeitzone des Betriebssystems. Die Uhrzeit selbst bleibt über die System-Zeitsynchronisation synchronisiert.': 'CURNT changes the operating system time zone. The clock remains synchronized by the system time service.', 'CURNT-Backup-ZIP auswählen. Bei vollständigem Backup wird der restliche Assistent übersprungen.': 'Select a CURNT backup ZIP. A complete backup skips the remaining setup steps.', 'Danach unter System Spotify autorisieren und im CURNT-Verbund Badgeware hinzufügen.': 'Then authorize Spotify under System and add Badgeware under Devices.', 'Fine-grained Personal Access Token mit ausschließlich Lesezugriff auf dieses Repository. Der Token bleibt lokal auf dem Master und wird weder an Nodes verteilt noch im Browser zurückgegeben.': 'Fine-grained personal access token with read-only access to this repository. The token stays on the master and is not returned to the browser or distributed to nodes.', 'Für Freitag- und Samstagnacht können zwei abweichende Uhrzeiten eingetragen werden. Beide Felder leer bedeutet Standard für alle Nächte; nur ein Feld ausgefüllt kann nicht gespeichert werden. Ein Morgen nach Mitternacht gehört zur vorhergehenden Nacht: Samstagmorgen zur Freitagnacht, Sonntagmorgen zur Samstagnacht.': 'Optional separate times for Friday and Saturday nights. Leave both fields empty to use the standard schedule. Both times must be provided together. After midnight, Saturday morning belongs to Friday night and Sunday morning to Saturday night.', 'GitHub-Zugang nicht eingerichtet': 'GitHub access not configured', 'Grundinstallation abschließen': 'Finish initial setup', 'Home Assistant hinzufügen': 'Add Home Assistant', 'Home Assistant kann später unter System hinzugefügt werden.': 'Home Assistant can be added later under System.', 'Ist dies eine neue Installation oder möchtest du eine vorhandene CURNT-Konfiguration wiederherstellen?': 'Is this a new installation or would you like to restore an existing CURNT configuration?', 'Optional. Home Assistant kann jederzeit hinzugefügt werden.': 'Optional. Home Assistant can be added at any time.', 'Optional. Täglich um 00:00 Uhr.': 'Optional. Daily at midnight.', 'Optionaler Raum oder Standort.': 'Optional room or location.', 'Prüfen & fertig': 'Review & finish', 'Prüft ausschließlich den neuesten Stable-Release im privaten offiziellen CURNT-GitHub-Repository. Ein Update wird erst nach deiner Bestätigung installiert; anschließend verteilt der Master es wie gewohnt an seine CURNT-Nodes.': 'Checks the latest stable release in the configured CURNT GitHub repository. Installation requires your confirmation; the master then distributes updates to its CURNT nodes where applicable.', 'Spotify-Rücksprungadresse': 'Spotify redirect URI', 'Täglicher Neustart': 'Daily restart', 'Verbindung': 'Connection', 'Verbindung testen': 'Test connection', 'Verbindung trennen': 'Disconnect', 'Warnungen können weiterhin durchkommen. Identische Standardzeiten deaktivieren den Standard-Nachtmodus.': 'Warnings may still appear. Identical standard times disable standard night mode.', 'Zurück': 'Back', 'lädt': 'loading', 'nicht verwendet': 'not used'})

EN_MESSAGES.update({'Prüft den neuesten öffentlichen Core-Stable-Release. Für öffentliche Releases ist kein GitHub-Token erforderlich. Ein Update wird erst nach deiner Bestätigung installiert.': 'Checks the latest public Core stable release. Public releases do not require a GitHub token. Installation requires your confirmation.', 'Kein GitHub-Token (öffentlicher Zugriff)': 'No GitHub token (public access)', 'CURNT Core Edition · zentraler Master für Badgeware.': 'CURNT Core Edition · central master for Badgeware.', 'Sprache des Webinterfaces.': 'Web interface language.', 'Spotify ohne Home Assistant.': 'Spotify without Home Assistant.', 'Spotify ohne Home Assistant': 'Spotify without Home Assistant', 'Fertig': 'Done', 'Ungültige oder abgelaufene Formularsitzung.': 'Invalid or expired form session.', 'Datenquellen': 'Data sources', 'Neue Installation': 'New installation', 'Backup wiederherstellen': 'Restore backup', 'CURNT einrichten': 'Set up CURNT', 'Anmeldung': 'Sign in', 'Weiter': 'Next', 'GitHub-Zugang wurde entfernt.': 'GitHub token removed.', 'GitHub-Zugang wurde gespeichert. Der Token wird nicht wieder angezeigt.': 'GitHub token saved. It will not be displayed again.'})

EN_MESSAGES.update({"Feste offizielle Updatequelle.": "Fixed official update source.", "Für öffentliche Core-Releases ist kein GitHub-Token erforderlich.": "Public Core releases do not require a GitHub token."})

EN_MESSAGES.update({
    "Home-Assistant-Ereignis": "Home Assistant event",
    "Overview: Aktualisierung und Beleuchtung wie bisher bei gewähltem Ereignis-Refreshmodus. CURNT Mode: nur Beleuchtung, unabhängig vom Overview-Refreshmodus.": "Overview: refresh and lighting as before when an event refresh mode is selected. CURNT Mode: lighting only, independent of the Overview refresh mode.",
})
