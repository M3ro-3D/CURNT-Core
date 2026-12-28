# Integrationsübersicht

Stand: CURNT 0.8.3ht1. Implementiert bedeutet nicht, dass jedes Gerät oder Konto getestet wurde. Experimentelle und indirekte Wege müssen individuell geprüft werden. Multiroom: Nur Raumfeld wurde an realer Hardware erprobt; ALLE anderen Multiroom-Systeme sind an realer Hardware UNGETESTET (auch über HA und MA).

| Dienst | Edition | Anbindung | Nutzung | Einrichtung und Grenzen |
| --- | --- | --- | --- | --- |
| Spotify | Main / Core | Nativ · Web API / Connect | Bibliothek, Suche, Wiedergabe und Steuerung; geräteabhängige Ansichten. | Spotify unter Integrationen autorisieren (Premium für Steuerung); Connect-Ziel dem Lautsprecher zuordnen. Für fehlende bekannte Raumfeld-/Teufel-Connect-Geräte kann je Konto die separate lokale Streaming-Freigabe aktiviert werden. Echo auch über Spotify Connect möglich, sofern steuerbar. |
| Spotify (Home Assistant) | Main / Core | Indirekt · HA-Mediaplayer | Alternative Spotify-Steuerung über die Spotify-Entität; Funktionsumfang abhängig von HA. | Spotify in HA einrichten, Spotify-Entität (nicht den Lautsprecher) in der gerätespezifischen Musikquelle wählen. Native Spotify-Anbindung bleibt bevorzugt. |
| Music Assistant | Main / Core | Direkte API · experimentell | Bibliothek, Android-Katalogsuche, Wiedergabe auf geeigneten Einzelplayern. | MA separat einrichten, Server-Adresse und MA-Token hinterlegen, Player zuordnen. Keine direkte MA-Gongausgabe; Multiroom ungetestet; keine dynamischen MA-Gruppen. |
| YouTube Music | Main / Core | Indirekt · Music Assistant | Katalog und Wiedergabe über den MA-Provider; Android-Suche. | Provider in MA einrichten und dort Wiedergabe testen. Authentifizierung und Streamzugriff liegen bei MA; keine native CURNT-Anbindung. |
| Amazon Alexa / Echo | Main / Core | Direkt · AlexaPy · experimentell | Geräteinventar, Titel/Interpret, Transport, Lautstärke; Suchphrasen im Web. | Optionales Modul, Amazon-Anmeldung, Echo dem Lautsprecher zuordnen. Android/Presto-Basissteuerung; Tufty, Gongs, Gruppen ungetestet, keine echte Hardwareprüfung. |
| Amazon Music | Main / Core | Indirekt · Alexa · experimentell | Musik per Suchphrase auf Echo anfordern; laufende Wiedergabe steuern. | Alexa-Anbindung nötig. Keine Katalog-/Bibliothekssuche; offizielle Web API unter Beobachtung. Raumfeld-Brücke siehe Anwendungsfall. |
| ESPHome / OpenInfrared | Main / Core | Indirekt · Home Assistant · experimentell | IR-Befehle in experimentellen CURNT.AV-Start- und Endsequenzen. | ESPHome-IR-Bridge konfigurieren, Geräteprofile separat aus OpenInfrared laden (GPL-2.0) Pronto-Hex manuell eingeben oder Originalfernbedienung mit passendem Empfänger anlernen. Keine Empfangsbestätigung. |
| Teufel Raumfeld / TuneIn | Main / Core | Nativ · lokale Schnittstelle | TuneIn-Favoriten, Steuerung, geeignete Gongziele; Multiroom in der Praxis erprobt (nicht alle Szenarien). | Raumfeld wird automatisch erkannt. Physische Audioausgabe und logisches Radioziel zuordnen; kein separater Multiroom-Schalter, Gruppenschutz bleibt. |
| Radio Browser | Main / Core | Nativ · Verzeichnis-API | Internetradio-Favoriten und direkte Stream-Wiedergabe. | Aktivieren, Sender wählen; kompatibles Raumfeld-, HA- oder DLNA-Ziel. Codec/Stream-Kompatibilität erforderlich. |
| ARD Sounds / Sportschau | Main / Core | Direkt · Audio-Katalog | Verfügbare Sportschau-Live-Audiostreams. | Aktivieren; kompatibles Raumfeld-, HA- oder DLNA-Ziel. Keine vollständige ARD-Audiothek-Integration. |
| DLNA / UPnP | Main / Core | Nativ · experimentell | Radio Browser/ARD auf geeigneten MediaRenderern; Stop/Lautstärke nach Fähigkeit. | Audioausgabe → DLNA suchen, Ziel zuordnen. Keine allgemeine Katalogintegration, Gongs oder Gruppen; reale Gerätekompatibilität und Multiroom ungetestet. |
| Sonos / SYMFONISK | Main / Core | Indirekt / Erkennung | Über geeignete HA-/MA-Player; HA-Webradio-Gruppen und Lautstärke im gemeinsamen Menü. | In HA oder MA einrichten, kompatiblen Player zuordnen. Kein nativer Sonos-Adapter oder Spotify-Gruppensteuerung; Multiroom an realer Hardware ungetestet. |
| sonoro / Frontier Silicon | Main / Core | Erkennung / DLNA · experimentell | Geeignete UPnP-Renderer als Radioausgabe; FSAPI-Nur-Lese-Diagnose. | DLNA-Kompatibilität prüfen. Kein nativer Amazon-Katalog, FSAPI-Quellenwechsel oder Multiroom; Multiroom ungetestet. |
| HEOS / WiiM / MusicCast / BluOS / Cast / AirPlay | Main / Core | Indirekt · Kandidaten | Nur über tatsächlich geeignete HA-/MA- oder DLNA-Ausgaben. | Im jeweiligen Dienst konfigurieren und Fähigkeit prüfen; keine dedizierten nativen Adapter oder zugesicherte Gruppen. Multiroom ungetestet. |
| Home Assistant | Main / Core | Direkte lokale API | Room Control, Sensoren, geeignete Medienausgaben; Daten für Anzeige-Module. | Server und Token hinterlegen, passende Entitäten/Raumfunktionen auswählen. Medien- und Gongfähigkeit pro Ziel erforderlich. |
| Philips Hue | Main / Core | Nativ · Bridge API | Coverfarben / Ambient; Main zusätzlich modulbezogene Lichteffekte. | Bridge koppeln und Hue-Raum/Zone bewusst zuordnen. Room Ambient auf unterstützten Geräten; kein HA nötig. |
| PrusaLink | Main / Core | Nativ · lokale API | Druckstatus, Modellvorschau und unterstützte direkte Aktionen. | Druckeradresse und Zugangsdaten einrichten. Bestätigung für kritische Aktionen; HA-Status als Alternative, nicht als direkter Steuerpfad. |
| RTSP / FFmpeg | Main / Core | Direkt · optional | Kamerastandbild im Print Monitor. | Kamera am Drucker konfigurieren; FFmpeg auf Master nötig. Kein Livevideo-Versprechen. |
| MusicBrainz / Cover Art Archive / TheAudioDB | Main / Core | Direkt · optional | Ergänzende Radio-Albumcover-Suche bei eindeutiger Übereinstimmung. | Albumcover-Suche aktivieren; abhängig von Metadaten und Treffer. Senderlogo als Fallback. |
| Wetter / Lüftung | Main / Core | Über HA-Entitäten | Wetterkopf für Android; Main zusätzlich Wetter-/Lüftungsanzeige. | Passende Wetter- und Sensorentitäten zuordnen; kein eigenständiger Wetterdienst in diesem Pfad. |
| NINA / Team Tracker / ÖPNV | Main | Über HA-Entitäten | E-Ink-Warnungen, Fußball und Abfahrten. | Jeweiligen Dienst in HA einrichten, passende Entitäten im Anzeige-Modul wählen. Keine direkten Katalog- oder Warn-APIs. |
| MeshCore | Main | Direkte optionale Funkanbindung | Nachrichten und Anzeige-/Benachrichtigungsregeln. | Passende Hardware und Modulkonfiguration erforderlich; nicht in Core freigegeben. |

## Amazon Music – Anwendungsfälle

### Echo mit integrierten oder angeschlossenen Lautsprechern

Alexa in CURNT optional einrichten; Echo einem logischen Lautsprecher zuordnen. Amazon Music im Alexa-Webbereich per Suchphrase starten. Android und Presto können die grundlegende Wiedergabe steuern. Die Anbindung ist experimentell, keine echte Amazon-Anmeldung oder Echo-Wiedergabe wurde im Release-Test bestätigt.

### Spotify auf Echo

Spotify in der Alexa-App verknüpfen, CURNT Spotify Web API autorisieren und ein steuerbares Spotify-Connect-Ziel zuordnen. Kein AlexaPy, Home Assistant oder Music Assistant erforderlich. Spotify Premium für API-Wiedergabesteuerung.

### Amazon Music auf Raumfeld über Echo

Ein Echo kann über seinen geeigneten Audioausgang (modellabhängig, z. B. Line-out oder Bluetooth) mit einem passenden Raumfeld-Eingang verbunden werden. Musik auf dem Echo starten und den Eingang am Raumfeld-Gerät manuell wählen. Bei geeigneten Raumfeld-Geräten kann Line-in über Multiroom verteilt werden. CURNT kann die Anbindungen getrennt steuern; automatische Eingangsumschaltung, kombinierter Wiedergabeweg und Multiroom-Brücke sind NICHT implementiert oder geprüft. Eine bloße Zuordnung beider Anbindungen ersetzt die physische Verbindung nicht.

### Anmeldung und Grenzen

Optional auf dem Master das Alexa-Modul installieren: sudo bash /opt/curnt/scripts/install_alexa.sh. Auf dem eigenen Rechner SSH-Tunnel öffnen: ssh -N -L 8081:127.0.0.1:8080 SSH_BENUTZER@MASTER_IP (Benutzer, Adresse und CURNT-Port anpassen). Im Browser http://127.0.0.1:8081 öffnen, bei CURNT anmelden, Amazon Alexa wählen, dann bei Amazon anmelden und einmal die Rückleitungsadresse übernehmen. Kein Cookie-Auslesen, kein Passwort in CURNT, keine öffentliche Portfreigabe. Die vollautomatische Rückleitung ist offen. Ohne Einrichtung bzw. bei Deaktivierung keine Alexa-Cloud-Abfragen. DLNA/UPnP liefert keinen Amazon-Music-Katalog; keine native Amazon-Music-Suche, Bibliothek oder DRM-Streamweitergabe. Offizieller API-Zugang ist Stufe 3 und wird beobachtet.

Details: [Experimentelle Alexa-Einrichtung](RC35_ALEXA_EXPERIMENTAL.md).
