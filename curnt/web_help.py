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
    from curnt.web_remote_help import remote_topics, master_topics_en
    if language == 'en':
        topics.update(master_topics_en(order_html if order else '<p>No additional notification channel is currently enabled.</p>'))
    topics.update(remote_topics(language))
    topics['device-room-scope'] = ('Room Control – device settings',
        '<p>Set up devices once under My home → Rooms. Each remote inherits the room controls unless you explicitly select a smaller set.</p><p><b>Use room configuration:</b> the controls follow future changes automatically. <b>Selected controls only:</b> choose the devices you want to operate. New controls will not appear until selected. Return to inheritance at any time.</p><p>Room access is separate. For Tufty, assign and order rooms here. For touch devices, use Device to manage shared room access. Read-only room readings remain available. A group can still operate its physical members.</p><p>Link a native Hue room in My home → Rooms → Ambient lighting to toggle artwork lighting directly in ROOM. The switch is the saved enable state; the effect may wait for music. Individually restricted devices need the separate control selected.</p>') if language == 'en' else ('Room Control – Geräteeinstellungen',
        '<p>Richte die Komponenten einmal unter Mein Zuhause → Räume ein. Jede Fernbedienung übernimmt die Raumfunktionen, solange du keinen eigenen Bedienumfang auswählst.</p><p><b>Raumkonfiguration übernehmen:</b> Änderungen werden automatisch übernommen. <b>Nur ausgewählte Elemente:</b> Wähle die Geräte, die du bedienen möchtest. Neue Raumfunktionen erscheinen erst nach Auswahl. Du kannst jederzeit zur Übernahme zurückkehren.</p><p>Raumfreigaben sind davon getrennt. Beim Tufty kannst du Räume hier freigeben und sortieren. Bei Touch-Geräten erfolgt die gemeinsame Raumfreigabe unter Gerät. Raumwerte bleiben verfügbar. Gruppen können weiterhin ihre physischen Mitglieder steuern.</p><p>Verknüpfe eine Hue-Zone unter Mein Zuhause → Räume → Ambient-Beleuchtung mit dem CURNT-Raum. Der Schalter in ROOM aktiviert die Albumcover-Automatik, die gegebenenfalls auf Musik wartet. Bei individuell eingeschränkten Geräten die Funktion ausdrücklich freigeben.</p>')
    from curnt import integration_catalog as catalog
    from curnt.edition import is_core
    topics['integration-catalog'] = (catalog.title(language), catalog.matrix_html(language, 'core' if is_core() else 'full'))
    topics['alexa-use-cases'] = (catalog.AMAZON['en' if language=='en' else 'de'][0], catalog.amazon_html(language))
    topics['music-assistant'] = (
        'Music Assistant – setup and limitations' if language=='en' else 'Music Assistant – Einrichtung und Einschränkungen',
        ('<p>Set up your music services and individual speakers on a separate Music Assistant server. Create a long-lived access token under Settings → Profile. Enter its server URL and token here, enable it, then test and save. Prefer HTTPS; HTTP only on a trusted LAN.</p>'
         '<p>Choose Music Assistant as the Music Remote source under the individual device. Under My Home → Devices → Speakers assign the detected MA player to a logical speaker, then select that speaker in Rooms. CURNT stores the player ID. Tufty selects a player or remembers an NFC target. Set the player names uniquely in MA. Only independent available players with an own queue and no external source are supported.</p>'
         '<p>Experimental: playlists, albums, artists, tracks from the MA library (first 500 per category), local player metadata, play/pause, skip, volume and queue shuffle/repeat where reported. No physical MA server or speaker tests yet. Grouped players, queue transfer, automatic NFC transfer/removal pause, podcasts, covers/ambient, timer output via direct MA and E-Ink MA rendering are not implemented. On Android, the combined Spotify and MA search is available when both sources are enabled. Native Raumfeld radio remains independent of the selected music source.</p>'
         if language=='en' else
         '<p>Musikdienste und Einzellautsprecher auf einem separaten Music-Assistant-Server einrichten. Unter Einstellungen → Profil einen langlebigen Zugriffstoken erstellen. Server-Adresse und Token hier eintragen, aktivieren, Verbindung prüfen und speichern. HTTPS bevorzugen; HTTP nur im vertrauenswürdigen LAN.</p>'
         '<p>Music Assistant beim jeweiligen Gerät als Music-Remote-Datenquelle wählen. Unter Mein Zuhause → Geräte → Lautsprecher den erkannten MA-Player einem logischen Lautsprecher zuordnen und diesen unter Räume auswählen. CURNT speichert die Player-ID. Tufty wählt den Player oder merkt ein NFC-Ziel. Playernamen in MA eindeutig vergeben. Unterstützt sind nur verfügbare Einzelplayer mit eigener Queue ohne fremde Quelle.</p>'
         '<p>Experimentell: Playlists, Alben, Künstler und Titel aus der MA-Bibliothek (bis zu 500 pro Kategorie), lokaler Wiedergabestatus, Play/Pause, Skip, Lautstärke und Shuffle/Repeat bei gemeldeter Unterstützung. Keine Tests an einem echten MA-Server oder Lautsprecher. Gruppen, Queue-Übernahme, automatischer NFC-Transfer/Pause beim Entfernen, Podcasts, Cover/Ambient, direkte MA-Timerausgabe und E-Ink-MA-Anzeige fehlen. Android bietet die kombinierte Spotify-/MA-Suche bei beiden aktivierten Quellen. Natives Raumfeld-Radio bleibt unabhängig von der gewählten Musikquelle.</p>')
    )
    topics['audio-compatibility'] = (
        'Audio output & multiroom compatibility' if language == 'en' else 'Audioausgabe & Multiroom-Kompatibilität',
        ('<p><b>Setup:</b> Add the speaker to Home Assistant, then find speakers under Devices → Speakers. Assign the appropriate connection to a logical speaker, then select that speaker in Rooms. A tag may use a compatible separate chime target. Existing legacy mappings remain effective until migrated.</p>'
         '<p><b>Radio Browser / ARD Sounds:</b> MP3 playback and volume require the corresponding player capabilities. Takeover requires an idle target and verified playback before stopping the old player. Join/leave are experimental for players of the same identified integration with grouping and verifiable membership. Rescan HA players if group options are absent. The group leader cannot be detached; choose another member.</p>'
         '<p><b>Native DLNA (experimental):</b> Use Discover DLNA under Audio outputs, then assign the eligible radio target to a logical speaker. Supports direct Radio Browser and ARD Sounds playback, stop and volume when reported by the renderer. No Home Assistant needed. HTTPS, MP3 and playback confirmation depend on the firmware. No generic DLNA timer chimes, takeover or grouping yet. Optional power-on: choose a Home Assistant switch and maximum startup time in the logical speaker editor. First discover the powered renderer; CURNT waits for its verified DLNA transport only when playback is requested. No automatic power-off. For Frontier Silicon, use the read-only compatibility probe; FSAPI source, preset and group commands are not enabled.</p>'
         '<p><b>Multiroom hardware status:</b> Only native Raumfeld has been exercised in real use. Every other multiroom system is UNTESTED on physical hardware (including Echo, Cast, AirPlay and all HA/MA paths).</p>'
         '<p><b>Candidate systems:</b> Sonos/SYMFONISK, HEOS, WiiM/LinkPlay, MusicCast, BluOS and Music Assistant (via HA). No physical tests of these new paths yet. Cast and AirPlay may work as preconfigured outputs; dynamic grouping is not implemented. Alexa multiroom and arbitrary stream playback are not validated or natively supported.</p>'
         '<p>Spotify Connect and Timer audio keep their existing independent support. Dynamic Spotify grouping is still native Raumfeld only. Cross-provider synchronized groups, HLS and standalone Sonos/AirPlay adapters are not included. TuneIn remains native Raumfeld. Some devices hide or rewrite stream IDs; in that case CURNT cannot confirm playback or safely offer handoff. No automatic retries or simulated grouping with two independent streams.</p>'
         '<p>Native Raumfeld continues to take precedence for existing named Raumfeld outputs; no Home Assistant requirement. See the repository known limitations for details.</p>'
         if language=='en' else
         '<p><b>Einrichtung:</b> Lautsprecher in Home Assistant hinzufügen, dann unter Geräte → Lautsprecher die Lautsprecher suchen. Die passende Anbindung einem logischen Lautsprecher zuordnen, dann diesen unter Räume auswählen. Ein NFC-Tag kann ein geeignetes abweichendes Gongziel verwenden. Bisherige Zuordnungen bleiben bis zur Umstellung wirksam.</p>'
         '<p><b>Radio Browser / ARD Sounds:</b> MP3-Wiedergabe und Lautstärke benötigen die entsprechenden Gerätefähigkeiten. Übernahme nur bei freiem Ziel und bestätigter Wiedergabe, bevor die alte Wiedergabe gestoppt wird. Beitreten/Verlassen sind experimentell für Geräte derselben erkannten Integration mit Gruppenfunktion und überprüfbarer Mitgliedschaft. Bei fehlender Gruppenoption HA-Mediaplayer erneut laden. Der Gruppenleiter kann nicht abgetrennt werden.</p>'
         '<p><b>Natives DLNA (experimentell):</b> Unter Geräte → Lautsprecher → Erweiterte Geräteerkennung DLNA suchen, dann das geeignete Radioziel einem logischen Lautsprecher zuordnen. Direkte Radio-Browser- und ARD-Sounds-Wiedergabe, Stoppen und Lautstärke bei entsprechender Gerätefunktion. Kein HA erforderlich. HTTPS, MP3 und Wiedergabebestätigung sind firmwareabhängig. Noch keine DLNA-Gongs, Übernahme oder Gruppensteuerung. Optional einschalten: Beim logischen Lautsprecher eine Home-Assistant-Steckdose und maximale Startzeit wählen. Receiver zunächst eingeschaltet per DLNA suchen; erst bei einem Wiedergabeauftrag wartet CURNT auf den bestätigten DLNA-Transport. Kein automatisches Ausschalten. Für Frontier Silicon steht eine Nur-Lese-Diagnose bereit; FSAPI-Quellenwechsel, Favoriten und Gruppenbefehle sind noch nicht freigegeben.</p>'
         '<p><b>Multiroom-Prüfstand:</b> Nur natives Raumfeld wurde in der Praxis erprobt. Alle anderen Multiroom-Systeme sind an realer Hardware UNGETESTET (auch Echo, Cast, AirPlay und sämtliche HA-/MA-Pfade).</p>'
         '<p><b>Kandidaten:</b> Sonos/SYMFONISK, HEOS, WiiM/LinkPlay, MusicCast, BluOS und Music Assistant (über HA). Die neuen Pfade sind noch nicht auf diesen Geräten getestet. Cast und AirPlay kommen als vorkonfigurierte Ausgabeziele infrage; keine dynamische Gruppierung. Alexa-Multiroom und beliebige Audiostreams sind nicht verifiziert oder nativ angebunden.</p>'
         '<p>Spotify Connect und Timer-Gong behalten ihre bisherige Unterstützung. Dynamische Spotify-Gruppierung weiterhin nur nativ bei Raumfeld. Keine herstellerübergreifenden synchronen Gruppen, HLS oder eigenen Sonos-/AirPlay-Adapter. TuneIn bleibt Raumfeld-nativ. Manche Geräte melden keine unveränderte Stream-ID; CURNT kann dann Wiedergabe und Übernahme nicht sicher bestätigen. Keine automatischen Wiederholungen oder vorgetäuschten Gruppen mit zwei Streams.</p>'
         '<p>Native Raumfeld-Ziele haben weiterhin Vorrang; Home Assistant bleibt optional. Details stehen in den bekannten Einschränkungen im Repository.</p>')
    )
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
            'prusalink-setup': 'PrusaLink am Drucker aktivieren und lokale IP-/Zugangsdaten bereithalten. Für Kamera-Standbilder ist RTSP und FFmpeg auf dem CURNT-Master erforderlich.',
            'spotify-developer': 'Spotify Premium und eine eigene Spotify-Developer-App mit Web-API-Zugriff.',
            'module-nina': 'NINA-Integration in Home Assistant.',
            'buttons': 'Mindestens eine konfigurierte Taste oder ein Touchsensor.',
            'wifi-qr': 'Ein eingerichtetes WLAN und dessen Zugangsdaten.',
        },
        'en': {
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
        ('<button type="button" class="help-close" id="help-close" aria-label="Close help">×</button></div>' if language == 'en' else '<button type="button" class="help-close" id="help-close" aria-label="Hilfe schließen">×</button></div>') +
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
            '<h4>2. Authorize CURNT</h4><ol><li>Return to Integrations → Spotify Web API → Connect / change Spotify account. Paste the Client ID and keep the matching Redirect URI.</li><li>Click Spotify authorize. Sign in and grant the permissions in the new tab.</li><li>With the default loopback URI the browser may show a connection error after approval. Copy the entire address from that tab, including <code>?code=…&amp;state=…</code>.</li><li>Paste it into the Spotify callback URL field in CURNT and complete authorization within ten minutes.</li><li>Test the connection and refresh the device list if needed.</li></ol>'
            '<p>Never share the callback URL, Spotify tokens or the separate Badgeware API token. Authorize again if additional library permissions are needed. See: '+docs+'</p>')
    return "Wie erstelle ich einen Spotify Entwickler Token?", (
        '<p>CURNT verwendet die Client-ID der Entwickler-App, um die Spotify-Zugangstokens auf dem Master abzurufen und automatisch zu erneuern. Du musst weder einen Client Secret noch einen Access Token von Hand erzeugen.</p>'
        '<h4>1. Entwickler-App anlegen</h4><ol><li>Öffne das '+dashboard+' und melde dich an.</li><li>Klicke auf Create app. Trage als App name CURNT und als App description CURNT Music Integration ein. Wähle Web API. Das Website-Feld kann leer bleiben.</li>'
        '<li>Trage exakt die in CURNT angezeigte Redirect-URI ein (Standard: <code style="overflow-wrap:anywhere;word-break:break-word">'+uri+'</code>) und füge sie der Liste hinzu. Verwende die numerische Loopback-Adresse, nicht localhost. Akzeptiere die Bedingungen und speichere.</li><li>Öffne die Settings der App und kopiere die Client ID. Falls du ein anderes Spotify-Konto nutzen möchtest, gib dieses zuvor unter Users Management frei.</li></ol>'
        '<h4>2. CURNT autorisieren</h4><ol><li>Wechsle zurück zu Integrationen → Spotify Web API → Spotify-Konto verbinden / ändern. Füge die Client-ID ein und belasse die passende Redirect-URI.</li><li>Klicke auf Spotify autorisieren. Melde dich im neuen Tab an und bestätige die angeforderten Berechtigungen.</li><li>Mit der Standard-Loopback-Adresse kann der Browser nach der Freigabe einen Verbindungsfehler anzeigen. Das ist hier normal. Kopiere die vollständige Adresse aus der Adresszeile, inklusive <code>?code=…&amp;state=…</code>.</li><li>Füge sie in CURNT in das Feld Spotify-Rücksprungadresse ein und schließe die Autorisierung innerhalb von zehn Minuten ab.</li><li>Klicke auf Verbindung testen und aktualisiere bei Bedarf die Geräteliste.</li></ol>'
        '<p>Rücksprungadresse, Spotify-Tokens und den separaten Badgeware-API-Token vertraulich behandeln. Wenn weitere Bibliotheksberechtigungen benötigt werden, autorisiere das Konto erneut. Offizielle Dokumentation: '+docs+'</p>')
