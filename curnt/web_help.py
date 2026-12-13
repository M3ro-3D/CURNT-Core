from __future__ import annotations

import html

HELP_FUNCTIONS = r"""let helpReturnFocus=null;
function openHelp(topic,trigger){
  const drawer=document.getElementById('help-drawer');const backdrop=document.getElementById('help-backdrop');if(!drawer)return;
  const panel=drawer.querySelector('[data-help-panel="'+topic+'"]');if(!panel)return;
  helpReturnFocus=trigger||document.activeElement;drawer.querySelectorAll('[data-help-panel]').forEach(el=>el.hidden=el!==panel);
  const title=panel.dataset.helpTitle||'Hilfe';const heading=document.getElementById('help-drawer-title');if(heading)heading.textContent=title;
  drawer.hidden=false;if(backdrop)backdrop.hidden=false;document.body.classList.add('help-drawer-open');document.getElementById('help-close')?.focus();
}
function closeHelp(){
  const drawer=document.getElementById('help-drawer');const backdrop=document.getElementById('help-backdrop');if(drawer)drawer.hidden=true;if(backdrop)backdrop.hidden=true;document.body.classList.remove('help-drawer-open');
  if(helpReturnFocus&&typeof helpReturnFocus.focus==='function')helpReturnFocus.focus();helpReturnFocus=null;
}
function setupContextHelp(){
  document.querySelectorAll('[data-help-topic]').forEach(btn=>btn.addEventListener('click',()=>openHelp(btn.dataset.helpTopic,btn)));
  document.getElementById('help-close')?.addEventListener('click',closeHelp);document.getElementById('help-backdrop')?.addEventListener('click',closeHelp);
}
"""


def auxiliary_help_script() -> str:
    return "<script>(()=>{" + HELP_FUNCTIONS + "\nsetupContextHelp();document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.getElementById('help-drawer')?.hidden)closeHelp();});})();</script>"


def help_trigger(topic: str, label: str) -> str:
    """Render a context-help trigger that never navigates away from the current form."""
    return (
        '<span class="context-help-row">'
        f'<button type="button" class="context-help-link" data-help-topic="{html.escape(topic, quote=True)}" '
        f'aria-haspopup="dialog">ⓘ {html.escape(label)}</button>'
        '</span>'
    )


def render_help_drawer(notification_order: list[str] | tuple[str, ...] = (), *, language: str = "de") -> str:
    order = [str(item).strip() for item in notification_order if str(item).strip()]
    if order:
        order_html = '<ol class="help-order">' + ''.join(f'<li>{html.escape(item)}</li>' for item in order) + '</ol>'
    else:
        order_html = '<p>Aktuell ist kein weiterer Benachrichtigungskanal aktiviert.</p>'

    topics = {
        "meshcore-lighting": (
            "MeshCore – Beleuchtung",
            '<p>Die Beleuchtung ist pro Direktnachricht-Quelle beziehungsweise Channel konfigurierbar und startet erst, wenn die betreffende Nachricht auf diesem CURNT tatsächlich dargestellt wird – nicht schon beim Funkempfang.</p>'
            '<h4>Effekte</h4>'
            '<p><b>Pulsieren</b> pulsiert für die eingestellte Dauer. <b>Peak</b> startet sofort mit 80 % Helligkeit und fadet innerhalb genau einer Sekunde auf aus. Peak hat deshalb keine einstellbare Leuchtdauer.</p>'
            '<h4>Overview- und CURNT-Mode-Leuchtdauer</h4>'
            '<p>Bei Pulsieren bestimmt <b>Overview-Leuchtdauer</b>, wie lange der Rahmen pulsiert, wenn die Nachricht tatsächlich im Overview erscheint. <b>CURNT-Mode-Leuchtdauer</b> gilt entsprechend für die fokussierte CURNT-Mode-Nachrichtenansicht.</p>'
            '<h4>Priorität</h4>'
            '<p>Eine höhere Zahl gewinnt zwischen gleichzeitig aktiven MeshCore-Beleuchtungsregeln. Bei gleicher Priorität gewinnt die zuletzt tatsächlich dargestellte passende Nachricht. Diese Priorität verändert keine Modul- oder Nachrichtenpriorität.</p>'
            '<p>Farbe und Effekt werden nur auf Nodes mit passender Beleuchtungshardware ausgeführt; die Node-Hardware bleibt lokale Wahrheit.</p>'
        ),
        "notifications": (
            "Benachrichtigungen",
            '<p>Benachrichtigungen sind ein eigener Ausgabekanal. Ein Modul kann sie unabhängig von seiner normalen Overview- oder CURNT-Mode-Ansicht anbieten.</p>'
            '<h4>Welche Nachricht wird angezeigt?</h4>'
            '<p>Sind mehrere Benachrichtigungen gleichzeitig relevant, zeigt CURNT die zuletzt aktualisierte aktive Benachrichtigung. Die Modulreihenfolge entscheidet nur noch als technischer Fallback, falls eine Quelle keinen Zeitstempel liefert.</p>'
            '<p>Im Overview erscheint NINA im dafür vorgesehenen Warnbereich und nicht zusätzlich als allgemeine Modulbenachrichtigung.</p>'
            '<h4>Aktuell aktivierte Benachrichtigungskanäle</h4>' + order_html +
            '<p>Benachrichtigungen führen keine eigene zweite Prioritätslogik ein. Conditions, Relevanz und Trigger des jeweiligen Moduls bleiben unverändert.</p>'
        ),
        "display-preview": (
            "Anzeigevorschau",
            '<p>Die Vorschau rendert den Screen, den CURNT mit der aktuellen Konfiguration und dem zuletzt eingelesenen Home-Assistant-Datenstand jetzt für dieses Display erzeugen würde.</p>'
            '<p>Änderungen im Formular können neu gerendert werden. Eine gezielte Modulwahl in der CURNT-Mode-Vorschau verändert weder Standardanzeige noch Conditions, Trigger oder Reihenfolge.</p>'
            '<p>Das Senden an ein echtes E-Ink-Display ist getrennt davon und erfordert eine bewusste Bestätigung.</p>'
        ),
        "display-design": (
            "Overview und CURNT Mode",
            '<p><b>Overview Mode</b> kombiniert mehrere aktuell relevante Informationen auf einer Seite. <b>CURNT Mode</b> zeigt jeweils einen einzelnen Fokus-Screen.</p>'
            '<p>Das Design ändert die Darstellung und Auswahl innerhalb der vorhandenen Presentation-Logik. Modulbedingungen und Trigger bleiben davon unabhängig.</p>'
        ),
        "curnt-default": (
            "CURNT-Standardanzeige",
            '<p>Die Standardanzeige ist die Grundansicht des CURNT Mode. Sie wird verwendet, wenn aktuell kein anderer zulässiger Screen durch eine bestehende Presentation-Regel ausgewählt ist.</p>'
            '<p>Die Auswahl der Standardanzeige verändert keine Conditions, Trigger oder Modulreihenfolge.</p>'
        ),
        "module-order": (
            "Reihenfolge und Prioritäten",
            '<p>Die Reihenfolge bestimmt, welches von mehreren gleichzeitig zulässigen Modulen zuerst berücksichtigt wird. Im Overview können mehrere Module außerdem als Alternativen derselben Position zusammengefasst werden.</p>'
            '<p>Eine Reihenfolge macht ein Modul nicht automatisch relevant. Conditions, Modulrelevanz und die vorhandenen Presentation-Regeln gelten weiterhin.</p>'
            '<p>Sind mehrere Benachrichtigungen gleichzeitig aktiv, wird die zuletzt aktualisierte angezeigt. Die normale Modulreihenfolge bleibt davon unberührt.</p>'
        ),
        "refresh": (
            "Aktualisierung und Refresh",
            '<p>Der Master entscheidet, wann neuer Inhalt ausgegeben werden soll. Das jeweilige Display beziehungsweise der Node entscheidet, wie der physische Refresh ausgeführt wird und hält seine Hardware-Sicherheitsgrenzen ein.</p>'
            '<p>Zusätzliche Änderungsquellen beeinflussen nur den Zeitpunkt einer Neuauswertung. Sie verändern keine Conditions und machen ein Modul nicht relevant.</p>'
        ),
        "conditions": (
            "Anzeige-Bedingungen",
            '<p>Anzeige-Bedingungen entscheiden zusätzlich, ob ein Inhaltsmodul angeboten werden darf. Sie sind von Modulrelevanz, Reihenfolge und Refresh getrennt.</p>'
            '<p>UND/ODER-Verknüpfungen werden ausschließlich innerhalb der bestehenden CURNT-Bedingungslogik ausgewertet.</p>'
        ),
        "night-mode": (
            "Nachtmodus",
            '<p>Während des Nachtzeitfensters pausiert die normale Modulauswahl und CURNT zeigt den konfigurierten Nachtinhalt.</p>'
            '<p>Warnungen können weiterhin durchkommen. Identische Standardzeiten deaktivieren den Standard-Nachtmodus.</p><p>Für Freitag- und Samstagnacht können zwei abweichende Uhrzeiten eingetragen werden. Beide Felder leer bedeutet Standard für alle Nächte; nur ein Feld ausgefüllt kann nicht gespeichert werden. Ein Morgen nach Mitternacht gehört zur vorhergehenden Nacht: Samstagmorgen zur Freitagnacht, Sonntagmorgen zur Samstagnacht.</p>'
        ),
        "views": (
            "Overview-Ansichten",
            '<p>Morgenreport, Tagesansicht und Abendreport bestimmen die zeitliche Hülle des Overview. Module können unabhängig festlegen, in welchen dieser Ansichten sie berücksichtigt werden.</p>'
            '<p>Die Tagesansicht füllt die Zeit außerhalb der aktivierten Morgen- und Abendfenster.</p>'
        ),
        "hardware-local": (
            "Lokale Hardware",
            '<p>Jedes CURNT-Gerät verwaltet seine tatsächlich angeschlossene Hardware selbst. Dazu gehören Displaytyp, Beleuchtung, Tasten und die technischen Grenzen dieser Hardware.</p>'
            '<p>Der Master entscheidet zentral, welche Inhalte angezeigt werden und wann eine Anzeige aktualisiert werden soll. Die Hardwareeinstellungen eines Satelliten werden dabei nicht vom Master überschrieben.</p>'
            '<p>Deshalb werden Änderungen an Display, LEDs oder Tasten immer auf dem Gerät gespeichert, an dem diese Hardware angeschlossen ist.</p>'
        ),
        "buttons": (
            "Tasten und Aktionen",
            '<p>Kurzer Druck, Doppeldruck und Gedrückthalten können getrennte Aktionen auslösen. Welche Aktionen verfügbar sind, hängt von der lokalen Button-Hardware und dem aktuellen Anzeigemodus ab.</p>'
            '<p>Temporäre Screens laufen innerhalb der vorhandenen Presentation-Logik aus und ändern keine Modulbedingungen.</p>'
        ),
        "wifi-qr": (
            "WLAN-QR-Code",
            '<p>Der QR-Code wird lokal aus den gespeicherten WLAN-Daten erzeugt. Das gespeicherte Passwort wird nicht in das Webformular zurückgeschrieben.</p>'
            '<p>Nach Ablauf der Sichtbarkeitsdauer kehrt CURNT beim nächsten regulären Aktualisierungslauf zur normalen Anzeige zurück.</p>'
        ),
        "multi": (
            "CURNT-Verbund",
            '<p>Mehrere CURNT-Geräte können zu einem Verbund zusammengeschlossen werden. Der aktive Master verwaltet Home Assistant, Display-Konfigurationen, Module sowie Zeit-, Trigger- und Presentation-Logik zentral und verteilt die fertigen Anzeigen an die verbundenen Geräte.</p>'
            '<h4>Satellites</h4>'
            '<p>Ein Satellite ist ein zusätzliches Display im Verbund. Seine tatsächlich angeschlossene Hardware – zum Beispiel E-Paper, Beleuchtung und Tasten – verwaltet er lokal. Der Master überschreibt diese Hardwareeinstellungen nicht.</p>'
            '<h4>Standby- bzw. Backup-Master</h4>'
            '<p>Ein dafür geeignetes, bereits gekoppeltes CURNT kann als Standby-Master autorisiert werden. Es bleibt im normalen Betrieb ein passives Display, erhält aber ein Disaster-Recovery-Backup der masterseitigen CURNT-Daten. Kritische Änderungen werden möglichst unmittelbar gesichert; zusätzlich wird ein fälliges Backup regelmäßig übertragen.</p>'
            '<p>Es kann immer nur einen autorisierten Standby-Master geben. Für eine geplante Masterübergabe muss er erreichbar sein und ein aktuelles, bestätigtes Backup besitzen.</p>'
            '<h4>Geplante Masterübergabe</h4>'
            '<p>Bei einer normalen Übergabe übergibt der aktive Master seine Rolle ausdrücklich an den Standby. Der bisherige Master wird anschließend selbst zum Standby. CURNT erhöht dabei die Authority-Epoch, damit alle Geräte eindeutig erkennen können, welcher Master aktuell gültig ist.</p>'
            '<h4>Notfallübernahme</h4>'
            '<p>Ist der bisherige Master ausgeschaltet oder dauerhaft nicht erreichbar, kann der autorisierte Standby die Masterrolle manuell übernehmen. Diese Übernahme erfolgt niemals automatisch und muss ausdrücklich bestätigt werden. Voraussetzung ist ein gültiges, auf dem Standby bestätigtes Disaster-Recovery-Backup.</p>'
            '<p>Kommt der frühere Master später wieder online, erkennt er über die neuere Authority-Epoch, dass er nicht mehr der aktive Master ist. Dadurch sollen zwei gleichzeitig aktive Master verhindert werden.</p>'
            '<h4>Wichtig</h4>'
            '<p>Pairing, Masterwechsel und Notfallübernahme ändern nichts daran, dass die physische Hardware jedes Geräts lokal verwaltet wird.</p>'
        ),
        "access": (
            "Zugang und Home Assistant",
            '<p>CURNT speichert Zugangsdaten in der privaten Konfiguration. Gespeicherte Passwörter und Home-Assistant-Tokens werden nicht wieder im Browser angezeigt.</p>'
            '<p>Ein leer gelassenes Passwort- oder Tokenfeld behält den bereits gespeicherten Wert bei, sofern die jeweilige Einstellung dies ausdrücklich so beschreibt.</p>'
        ),
    }
    if language == "en":
        topics.update({
            "tufty-device": ("Tufty setup", '<p>All CURNT apps use one file, <code>/curnt_shared_config.py</code>. Generate and download it here, connect the Tufty by USB and double-tap RESET to open its drive. Copy the file to its root, not an app folder. When upgrading from 0.7.2 or earlier, download it again. Existing 0.7.3 HTTPS configurations remain valid. The device API requires HTTPS on port 8443 and the included public CA. Keep the token confidential and download the file only on a trusted network.</p><p>Enter the master IP if .local names fail. Wi-Fi remains in Badgeware secrets.py. Configure optional NFC once in the shared file. App-local config.py files are no longer used.</p><p>Download the enabled apps as a device-specific ZIP from the same page. Extract the ZIP to the Tufty drive root; it includes the apps and shared UI but no credentials, and it does not remove previously installed disabled apps.</p><p>Display and illumination settings are applied on the next status read. In CURNT Hub, HOME or holding A and C together for 1.5 seconds switches to the next app.</p>'),
            "tufty-music": ("Music Remote", '<p>Choose the Spotify entity in HA, not the speaker. Native Spotify requires authorization under System. Playlists are always available; C cycles enabled media categories. Recently played uses playback observed since master restart; unobserved items retain Spotify order. With HA, recent sorting is limited to liked songs and podcast episodes must be selected manually. Reauthorize Spotify if extra library permissions are missing.</p><p>NFC tags are named and assigned to rooms once under Master → System → NFC tags. An optional Spotify playback target can be assigned to each NFC tag (UID), independently of its room. Connect and enable the NFC reader first. Rear illumination is steady white during playback, pulses three times on track changes and turns off after three minutes paused; the display also turns off after three minutes. Podcast target-device playback is not yet verified.</p><p>When playback is active at another target, the start screen offers Select music and Take over music. Up/Down selects and B confirms. Opening or waking the app does not transfer playback.</p>'),
            "tufty-print": ("Print Monitor", '<p>Configure direct printers and optional cameras centrally under System → PrusaLink. The HA source provides status and model preview only. Direct control requires explicit confirmation for every action.</p>'),
            "tufty-room": ("Room Control", '<p>Rooms are stored centrally. Add a Home Assistant area or a manual room. Use the ↑/↓ buttons beside each room to set its order on the selected Tufty; changes are saved immediately and do not affect other Tuftys. Use the room-level checkbox to grant access to this Tufty; the app-level switch enables the application independently. Removing a room deletes it for all Tuftys.</p><p>Choose a primary device or group for each category, and optionally additional devices. For lights choose additional lamps under “Add more lights”, then assign each lamp a Tufty identifier colour (not its actual light colour). Hold B on the Tufty to select a specific lamp; its name and colour remain visible. Drag the handles to reorder enabled categories, or use the arrow keys on the handle. Room temperature can come from a separate sensor or the thermostat; humidity is optional. Manage NFC tags once under Master → System. The preview uses cached HA values and does not send commands. The first button press after the display turns off only wakes it.</p>')})
    else:
        topics.update({
            "tufty-device": ("Tufty einrichten", '<p>Alle CURNT-Apps verwenden gemeinsam <code>/curnt_shared_config.py</code>. Datei hier erstellen und herunterladen, Tufty per USB verbinden und zweimal RESET drücken. Die Datei ins Stammverzeichnis des Laufwerks kopieren, nicht in einen App-Ordner. Beim Update von 0.7.2 oder älter neu herunterladen. Bestehende HTTPS-Konfigurationen aus 0.7.3 bleiben gültig. Die Geräte-API benötigt HTTPS auf Port 8443 und das enthaltene öffentliche CA-Zertifikat. Token vertraulich behandeln und Datei nur im vertrauenswürdigen Netz herunterladen.</p><p>Bei Problemen mit .local-Namen die IP-Adresse des Masters eintragen. WLAN bleibt in Badgewares secrets.py. Optionales NFC einmalig in der gemeinsamen Datei konfigurieren. App-lokale config.py-Dateien werden nicht mehr verwendet.</p><p>Die aktivierten Apps lassen sich auf derselben Seite als gerätespezifisches ZIP herunterladen. Das ZIP ins Stammverzeichnis des Tufty-Laufwerks entpacken; es enthält die Apps und gemeinsame UI-Dateien, aber keine Zugangsdaten. Bereits installierte, später deaktivierte Apps werden nicht automatisch entfernt.</p><p>Display- und Beleuchtungseinstellungen werden bei der nächsten Statusabfrage übernommen. Im CURNT Hub wechselt HOME oder A und C gleichzeitig 1,5 Sekunden halten zur nächsten App.</p>'),
            "tufty-music": ("Music Remote", '<p>Bei Home Assistant die Spotify-Entität auswählen, nicht den Lautsprecher. Native Spotify-Nutzung erfordert die Autorisierung unter System. Playlists sind immer verfügbar; Taste C wechselt zwischen aktivierten Medienlisten. Zuletzt gehört nutzt den seit Master-Neustart beobachteten Wiedergabeverlauf. Nicht beobachtete Einträge behalten die Spotify-Reihenfolge. Bei HA ist die Sortierung nach zuletzt gehört auf Lieblingssongs beschränkt; Podcast-Folgen müssen manuell gewählt werden. Bei fehlenden Bibliotheksberechtigungen Spotify erneut autorisieren.</p><p>NFC-Tags werden unter Master → System einmalig benannt und einem Raum zugeordnet; ein optionales Spotify-Wiedergabeziel kann je Tag (UID) hinterlegt werden. NFC-Leser zuvor anschließen und aktivieren. Rückseitige Beleuchtung: weißes Dauerlicht während der Wiedergabe, drei Pulse beim Titelwechsel, Abschaltung nach drei Minuten Pause. Das Display schaltet sich ebenfalls nach drei Minuten ab. Podcast-Wiedergabe am Zielgerät ist noch nicht verifiziert.</p><p>Läuft Musik an einem anderen Wiedergabeziel, bietet der Startbildschirm Musik auswählen und Musik übernehmen an. Hoch/Runter wählt, B bestätigt. Beim Öffnen oder Aufwecken wird nichts automatisch übertragen.</p>'),
            "tufty-print": ("Print Monitor", '<p>Direkte Drucker und optionale Kameras zentral unter System → PrusaLink einrichten. Über Home Assistant stehen Status und Modellvorschau bereit, keine Steuerung. Bei direkter Steuerung ist jede Aktion ausdrücklich zu bestätigen.</p>'),
            "tufty-room": ("Room Control", '<p>Räume werden zentral gespeichert: HA-Raum übernehmen oder eigenen Raum anlegen. Mit ↑/↓ neben den Raumkarten wird deren Reihenfolge für diesen Tufty unmittelbar gespeichert; andere Tuftys behalten ihre eigene Reihenfolge. Die Freigabe für diesen Tufty befindet sich direkt beim Raum; der Anwendungsschalter aktiviert ROOM CONTROL unabhängig davon. Raum entfernen löscht den Raum für alle Tuftys.</p><p>Für die Hauptnavigation zwischen „Kategorien“ und „Eigene Gerätekacheln“ wählen. Kategorien: Hauptgerät oder Gruppe je Klasse auswählen, optionale weitere Lampen mit eigener Kennfarbe, B halten öffnet die Geräteauswahl. Eigene Gerätekacheln: je Kachel direkt Geräteklasse und HA-Gerät, Gruppe oder Szene auswählen – ohne doppelte Zuordnung in Kategorien. Die Kacheln lassen sich umsortieren; Kennfarben sind reine Tufty-Markierungen und verändern keine Lichtfarben. Isttemperatur wird bei zugewiesenem Thermostat automatisch angeboten; ein separater Temperatursensor und Luftfeuchtigkeit sind optional. NFC-Tags und ihre Raumzuordnung werden einmalig unter Master → System verwaltet und von allen Tuftys verwendet. Die Vorschau zeigt zwischengespeicherte HA-Werte und sendet keine Befehle. Die erste Taste bei ausgeschaltetem Display dient nur zum Aufwecken.</p>')})
    # The existing contextual help drawer is the single place for Tufty key maps.
    # Keep the setup explanation and the hardware button instructions together.
    controls = {
        'de': {
            'tufty-device': ('<h4>HUB-Bedienung</h4><p><b>HOME kurz drücken:</b> zur nächsten CURNT-App wechseln. Alternativ A und C gemeinsam halten. Das Zurücksetzen des Geräts erfolgt weiterhin über die physische RESET-Taste. Beim App-Wechsel bleibt die WLAN-Verbindung zunächst bestehen.</p><h4>Display</h4><p>Unter Gerät → Display und Beleuchtung lässt sich die automatische Helligkeit über den Tufty-Lichtsensor einschalten. Mindest- und Maximalhelligkeit gelten nur bei eingeschaltetem Display; während des Schlafens bleibt es aus.</p>'),
            'tufty-music': ('<h4>Bedienung auf dem Tufty</h4><p><b>Player – kurz:</b> A vorheriger Titel, B Play/Pause, C nächster Titel, Hoch/Runter öffnet die Medienauswahl. In Listen: Hoch/Runter navigieren, B auswählen, A zurück; C wechselt in der Bibliothek die Medienkategorie.</p><p><b>Player – lang:</b> A Wiederholung umschalten, B Wiedergabe an anderes Gerät übertragen, C Zufallswiedergabe umschalten, Hoch/Runter Lautstärkemenü öffnen (falls von der Datenquelle unterstützt). Im Lautstärkemenü: A leiser, C lauter, B bestätigen.</p>'),
            'tufty-room': ('<h4>Bedienung auf dem Tufty</h4><p><b>Kurz:</b> A/C vorherige/nächste Gerätekategorie, B im Normalbild nächster Raum (falls mehrere vorhanden und keine direkte Aktion ansteht), Hoch/Runter Licht ein/aus oder Sollwert verändern – abhängig vom gewählten Gerät. B bestätigt eine vorgemerkte Änderung beziehungsweise führt die angebotene direkte Aktion aus.</p><p><b>Lang:</b> A öffnet bei mehreren Räumen die Raumauswahl, B öffnet bei mehreren Geräten die Geräteauswahl der Kategorie, Hoch/Runter öffnet die Feinsteuerung. Dort ändern Hoch/Runter den Wert, B bestätigt; A/C verlassen die Ansicht.</p>'),
            'tufty-print': ('<h4>Bedienung auf dem Tufty</h4><p><b>Kurz:</b> Hoch/Runter wechselt den Drucker, B öffnet bei verfügbarer Direktsteuerung das Aktionsmenü, C zeigt die Vorschau bildschirmfüllend (sofern verfügbar). Im Aktionsmenü: Hoch/Runter auswählen, B ausführen; eine sicherheitsrelevante Aktion verlangt anschließend eine ausdrückliche B-Bestätigung. A führt zurück beziehungsweise bricht ab. In der Vollbildvorschau wechselt B zwischen Modell und Kamera (sofern vorhanden); A/C verlassen die Vorschau.</p><p><b>Lang:</b> Für PRINT MONITOR sind derzeit keine zusätzlichen Langdruckfunktionen festgelegt.</p>'),
            'tufty-timer': ('<h4>Bedienung auf dem Tufty</h4><p><b>Kurz:</b> A/C wechseln zwischen „Manuell“ und gespeicherten Timer-Vorlagen. Hoch/Runter ändert nur bei „Manuell“ die Dauer: einzeln um 30 Sekunden, bei schnellen Tastendrücken zunehmend um 1, 5 oder 15 Minuten. Eine Pause oder ein Richtungswechsel stellt 30 Sekunden wieder her. B startet den Timer, stoppt einen laufenden Countdown oder quittiert einen aktiven Alarm. Nach Ablauf: B kurz setzt den Timer auf die Zeiteinstellung zurück; B lang startet denselben Timer erneut. A/C bedeutet vorherige/nächste Vorlage.</p><p><b>Lang:</b> B lange drücken startet nach Ablauf denselben Timer erneut. Der Kurzdrück-Befehl wird dabei nicht zusätzlich ausgeführt.</p><p>Der Timer und seine Ablaufaktion laufen auf dem CURNT-Master weiter, auch wenn die App gewechselt oder das Tufty-Display abgeschaltet wird. Bei aktiviertem Gong wird die NFC-Lautsprecherzuordnung beim Start festgelegt; ohne Zuordnung bleibt der konfigurierte Lautsprecher der Vorlage oder des manuellen Timers aktiv. Ein ausgeschalteter Gong bleibt aus.</p><h4>Ablaufaktionen</h4><p>Gong, Lichtsequenz und Home-Assistant-Aktion können unabhängig voneinander aktiviert werden. Ohne Haken wird die jeweilige Aktion nicht ausgeführt. „Einmalig“ führt die Aktionen einmal aus; „Bis zur Quittierung“ bietet wiederholte Signale. Bei Home-Assistant-Ansagen stellt das Gerät seine Wiedergabe selbst wieder her. MP3 ohne Ansage werden nur bei freiem Lautsprecher abgespielt und setzen vorherige Musik nicht automatisch fort.</p>'),
        },
        'en': {
            'tufty-device': ('<h4>HUB controls</h4><p><b>Short HOME press:</b> switch to the next CURNT app. Alternatively hold A and C together. The physical RESET button remains available for restarting Badgeware. Wi-Fi is preserved during app switching.</p><h4>Display</h4><p>Device → Display and illumination offers automatic brightness using the Tufty ambient light sensor. Minimum and maximum limits apply only while the display is awake.</p>'),
            'tufty-music': ('<h4>Tufty controls</h4><p><b>Short press in player:</b> A previous track, B play/pause, C next track, Up/Down opens the media browser. In lists Up/Down navigates, B selects, A returns; C cycles media categories in the library.</p><p><b>Long press in player:</b> A cycles repeat, B opens playback transfer, C toggles shuffle, Up/Down opens volume controls if available. In volume controls A decreases, C increases and B confirms.</p>'),
            'tufty-room': ('<h4>Tufty controls</h4><p><b>Short press:</b> A/C cycles categories, B switches to the next room when available and no other action is pending, Up/Down adjusts or toggles the selected device. B applies a pending value or offered device action.</p><p><b>Long press:</b> A opens the room picker, B the device picker when multiple devices exist, and Up/Down opens fine adjustment. Up/Down adjusts, B confirms, A/C exits.</p>'),
            'tufty-print': ('<h4>Tufty controls</h4><p><b>Short press:</b> Up/Down selects printers, B opens direct printer actions where available, C opens fullscreen preview. In action menus, Up/Down selects and B confirms; critical actions require another explicit B confirmation. A returns or cancels. In fullscreen preview, B switches model/camera when available, A/C exits.</p><p><b>Long press:</b> No separate long-press commands are currently implemented.</p>'),
            'tufty-timer': ('<h4>Tufty controls</h4><p><b>Short press:</b> A/C cycles manual and saved presets; Up/Down changes the manual duration in 30-second steps; rapid taps increase the step to 1, 5 or 15 minutes. A pause or direction change restores 30-second steps. B starts, stops or acknowledges a triggered alarm. After completion a short B press resets the view; holding B restarts the same timer. A/C means previous/next preset.</p><p><b>Long press:</b> Hold B for two seconds after completion to restart; the short-press action is not also executed.</p><p>The master keeps timers running when the app or display is off. When a chime is enabled, its NFC speaker is selected at start; without a mapping, the configured preset or manual timer speaker is used. A disabled chime stays disabled.</p><h4>End actions</h4><p>Chime, light sequence and Home Assistant actions can be enabled independently. An unchecked action is not executed. “Once” runs actions once; “Until acknowledged” offers repeating signals. HA announcements rely on the device to restore playback. MP3 playback without announcement is used only on idle speakers and does not automatically resume music.</p>'),
        }
    }
    language_controls = controls['en' if language == 'en' else 'de']
    for key, text in language_controls.items():
        if key in topics:
            title, detail = topics[key]
            topics[key] = (title, text + detail)
        else:
            topics[key] = (('Timer' if language == 'en' else 'Timer – Bedienung'), text)
    topics["prusalink-setup"] = (
        ("PrusaLink credentials" if language == "en" else "PrusaLink-Zugangsdaten"),
        ('<p><b>CORE One / MK4S / MK3.9S:</b> On your printer open '
         '<b>Settings → Network → IPv4 address</b> and enter the IP as '
         '<code>http://&lt;printer IP&gt;</code> in CURNT. '
         'Open <b>Settings → Network → PrusaLink</b> for the username and password. '
         'Choose <b>Digest</b> authentication in CURNT, enter the username (often <code>maker</code>) '
         'and the password in the password/key field. You do not need a Prusa Connect account for this local connection.</p>'
         '<p><b>Other PrusaLink installations:</b> Only choose <b>API Key</b> if your printer or PrusaLink '
         'installation actually provides a PrusaLink API key. Credentials differ by model and version.</p>'
         '<p><b>Optional Buddy3D camera:</b> Enter '
         '<code>rtsp://&lt;camera IP&gt;/live</code> as the camera URL. '
         'This is the camera IP, not the printer IP. RTSP processing on the CURNT master needs FFmpeg.</p>'
         '<p><a href="https://help.prusa3d.com/article/network-connection-core-one-l-core-one-mk4s-mk3-9s_736892" target="_blank" rel="noopener">Prusa network setup</a>'
         ' · <a href="https://help.prusa3d.com/article/buddy3d-camera_821264" target="_blank" rel="noopener">Buddy3D camera</a></p>'
         if language == "en" else
         '<p><b>CORE One / MK4S / MK3.9S:</b> Am Drucker unter '
         '<b>Einstellungen → Netzwerk → IPv4-Adresse</b> die IP-Adresse ablesen und in CURNT als '
         '<code>http://&lt;Drucker-IP&gt;</code> eintragen. '
         'Benutzername und Passwort stehen unter '
         '<b>Einstellungen → Netzwerk → PrusaLink</b>. '
         'In CURNT <b>Digest</b> auswählen, Benutzernamen (häufig <code>maker</code>) '
         'und Passwort in das Feld „API-Key / Passwort“ eintragen. '
         'Für diese lokale Verbindung wird kein Prusa-Connect-Konto benötigt.</p>'
         '<p><b>Andere PrusaLink-Installationen:</b> „API Key“ nur wählen, wenn '
         'das jeweilige Gerät beziehungsweise PrusaLink ausdrücklich einen API-Schlüssel '
         'bereitstellt. Je nach Drucker und Version unterscheiden sich die Anmeldedaten.</p>'
         '<p><b>Buddy3D-Kamera (optional):</b> Als Kamera-URL '
         '<code>rtsp://&lt;Kamera-IP&gt;/live</code> eintragen. '
         'Hier die IP-Adresse der Kamera verwenden, nicht die des Druckers. '
         'Für RTSP benötigt der CURNT-Master FFmpeg.</p>'
         '<p><a href="https://help.prusa3d.com/de/article/netzwerkverbindung-core-one-l-core-one-mk4s-mk3-9s_736892" target="_blank" rel="noopener">Prusa-Anleitung: Netzwerk und Anmeldung</a>'
         ' · <a href="https://help.prusa3d.com/de/article/buddy3d-kamera_821264" target="_blank" rel="noopener">Buddy3D-Kamera</a></p>')
    )
    prerequisites = {
        'de': {
            'tufty-device': 'Tufty 2350 mit Badgeware und eingerichteter WLAN-Verbindung.',
            'tufty-music': 'Spotify Premium bei direkter Spotify-Web-API; alternativ die Spotify-Integration in Home Assistant. MUSIC REMOTE auf dem Tufty aktivieren.',
            'tufty-print': 'PrusaLink-Zugang zum Drucker oder konfigurierte PrusaLink-Integration in Home Assistant. Für eine Buddy3D-Kamera RTSP im lokalen Netzwerk aktivieren.',
            'tufty-room': 'Home Assistant mit mindestens einer steuerbaren Entität. HA-Räume sind hilfreich, aber nicht erforderlich.',
            'prusalink-setup': 'PrusaLink am Drucker aktivieren und lokale IP-/Zugangsdaten bereithalten. Für Kamera-Standbilder ist RTSP und FFmpeg auf dem CURNT-Master erforderlich.',
            'spotify-developer': 'Spotify Premium und eine eigene Spotify-Developer-App mit Web-API-Zugriff.',
            'module-nina': 'NINA-Integration in Home Assistant.',
            'buttons': 'Mindestens eine konfigurierte Taste oder ein Touchsensor.',
            'wifi-qr': 'Ein eingerichtetes WLAN und dessen Zugangsdaten.',
        },
        'en': {
            'tufty-device': 'Tufty 2350 with Badgeware and configured Wi-Fi.',
            'tufty-music': 'Spotify Premium for the direct Web API; alternatively the Spotify integration in Home Assistant. Enable MUSIC REMOTE on the Tufty.',
            'tufty-print': 'PrusaLink access or a configured PrusaLink integration in Home Assistant. Enable local RTSP streaming for an optional Buddy3D camera.',
            'tufty-room': 'Home Assistant with at least one controllable entity. HA areas are optional.',
            'prusalink-setup': 'Enable PrusaLink and have local printer access credentials. Camera snapshots need RTSP and FFmpeg on the CURNT master.',
            'spotify-developer': 'Spotify Premium and your own Spotify Developer App with Web API access.',
            'module-nina': 'NINA integration in Home Assistant.',
            'buttons': 'At least one configured button or touch sensor.',
            'wifi-qr': 'A configured Wi-Fi network and its credentials.',
        },
    }
    topics['module-nina']=(('NINA requirements' if language=='en' else 'NINA-Voraussetzungen'),
                           '<p>'+('Choose the NINA warning entity from Home Assistant.' if language=='en' else 'Wähle die NINA-Warnentität aus Home Assistant.')+'</p>')
    for topic, prerequisite in prerequisites['en' if language=='en' else 'de'].items():
        title, content = topics[topic] if topic!='spotify-developer' else spotify_help(language)
        heading = 'Functional prerequisite' if language=='en' else 'Funktionsvoraussetzung'
        content = '<p><b>'+heading+':</b> '+html.escape(prerequisite)+'</p>'+content
        topics[topic]=(title,content)
    if 'spotify-developer' not in topics:
        topics['spotify-developer'] = spotify_help(language)
    panels = ''.join(
        f'<article class="help-topic" data-help-panel="{html.escape(topic, quote=True)}" '
        f'data-help-title="{html.escape(title, quote=True)}" hidden>{body}</article>'
        for topic, (title, body) in topics.items()
    )
    return (
        '<div class="help-backdrop" id="help-backdrop" hidden></div>'
        '<div class="help-drawer" id="help-drawer" role="dialog" aria-modal="true" aria-labelledby="help-drawer-title" hidden>' +
        ('<div class="help-drawer-head"><div><span class="help-kicker">CURNT Help</span><h2 id="help-drawer-title">Help</h2></div>' if language == 'en' else '<div class="help-drawer-head"><div><span class="help-kicker">CURNT Hilfe</span><h2 id="help-drawer-title">Hilfe</h2></div>') +
        '<button type="button" class="help-close" id="help-close" aria-label="Hilfe schließen">×</button></div>'
        '<div class="help-drawer-body">' + panels + '</div></div>'
    )


def spotify_help(language: str = "de") -> tuple[str, str]:
    from curnt.services.spotify_direct import LOOPBACK_REDIRECT
    uri = html.escape(LOOPBACK_REDIRECT)
    dashboard = '<a href="https://developer.spotify.com/dashboard" target="_blank" rel="noopener noreferrer">Spotify Developer Dashboard</a>'
    docs = '<a href="https://developer.spotify.com/documentation/web-api/concepts/redirect_uri" target="_blank" rel="noopener noreferrer">Redirect URIs</a> · <a href="https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow" target="_blank" rel="noopener noreferrer">OAuth / PKCE</a>'
    if language == 'en':
        return "How do I create a Spotify developer token?", (
            '<p>CURNT uses the app Client ID to obtain and refresh the account tokens securely on the master. You do not need a Client Secret or a manually generated access token.</p>'
            '<h4>1. Create the developer app</h4><ol><li>Sign in to the '+dashboard+'.</li><li>Select Create app. Enter CURNT as App name and CURNT Music Integration as App description. Select Web API. The website field can remain empty.</li>'
            '<li>Enter the exact Redirect URI shown in CURNT (default: <code style="overflow-wrap:anywhere;word-break:break-word">'+uri+'</code>) and add it to the allowed list. Use the numeric loopback address, not localhost. Accept the terms and save.</li><li>Open the app Settings and copy the Client ID. If using a different account, allow it in Users Management first.</li></ol>'
            '<h4>2. Authorize CURNT</h4><ol><li>Return to System → Spotify Web API → Connect / change Spotify account. Paste the Client ID and keep the matching Redirect URI.</li><li>Click Spotify authorize. Sign in and grant the permissions in the new tab.</li><li>With the default loopback URI the browser may show a connection error after approval. Copy the entire address from that tab, including <code>?code=…&amp;state=…</code>.</li><li>Paste it into the Spotify callback URL field in CURNT and complete authorization within ten minutes.</li><li>Test the connection and refresh the device list if needed.</li></ol>'
            '<p>Never share the callback URL, Spotify tokens or the separate Badgeware API token. Authorize again if additional library permissions are needed. See: '+docs+'</p>')
    return "Wie erstelle ich einen Spotify Entwickler Token?", (
        '<p>CURNT verwendet die Client-ID der Entwickler-App, um die Spotify-Zugangstokens auf dem Master abzurufen und automatisch zu erneuern. Du musst weder einen Client Secret noch einen Access Token von Hand erzeugen.</p>'
        '<h4>1. Entwickler-App anlegen</h4><ol><li>Öffne das '+dashboard+' und melde dich an.</li><li>Klicke auf Create app. Trage als App name CURNT und als App description CURNT Music Integration ein. Wähle Web API. Das Website-Feld kann leer bleiben.</li>'
        '<li>Trage exakt die in CURNT angezeigte Redirect-URI ein (Standard: <code style="overflow-wrap:anywhere;word-break:break-word">'+uri+'</code>) und füge sie der Liste hinzu. Verwende die numerische Loopback-Adresse, nicht localhost. Akzeptiere die Bedingungen und speichere.</li><li>Öffne die Settings der App und kopiere die Client ID. Falls du ein anderes Spotify-Konto nutzen möchtest, gib dieses zuvor unter Users Management frei.</li></ol>'
        '<h4>2. CURNT autorisieren</h4><ol><li>Wechsle zurück zu System → Spotify Web API → Spotify-Konto verbinden / ändern. Füge die Client-ID ein und belasse die passende Redirect-URI.</li><li>Klicke auf Spotify autorisieren. Melde dich im neuen Tab an und bestätige die angeforderten Berechtigungen.</li><li>Mit der Standard-Loopback-Adresse kann der Browser nach der Freigabe einen Verbindungsfehler anzeigen. Das ist hier normal. Kopiere die vollständige Adresse aus der Adresszeile, inklusive <code>?code=…&amp;state=…</code>.</li><li>Füge sie in CURNT in das Feld Spotify-Rücksprungadresse ein und schließe die Autorisierung innerhalb von zehn Minuten ab.</li><li>Klicke auf Verbindung testen und aktualisiere bei Bedarf die Geräteliste.</li></ol>'
        '<p>Rücksprungadresse, Spotify-Tokens und den separaten Badgeware-API-Token vertraulich behandeln. Wenn weitere Bibliotheksberechtigungen benötigt werden, autorisiere das Konto erneut. Offizielle Dokumentation: '+docs+'</p>')
