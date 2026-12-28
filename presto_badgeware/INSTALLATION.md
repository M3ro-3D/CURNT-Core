# CURNT Presto 0.8.3rc16

Install the matching 0.8.3rc16 Core or Main Master first. In its web interface open Devices, select your Presto and configure its fixed room and exact music playback target; enable desired applications. Full-Cover is the default music layout; explicitly saved layouts are retained. Set display brightness and inactivity timeout there (default 3 minutes, 0 disables standby). Presto stays connected while the display is off; the first touch only wakes it. Active music and timer prevent standby, and a print prevents standby within Print Monitor.

After updating the Master, the bundled Presto update is offered automatically. Enable at least one app under Content before downloading the initial device ZIP. The device page shows installed and available versions. Leave the Presto on its main menu with Wi-Fi active. After 15 minutes without touch input, music, active prints or timers, Presto also returns to its main menu automatically if the master confirms inactivity. This is independent of display standby. Do not disconnect power. Reload the page after reboot. If the OTA bootstrap is already installed, use the bundled update; otherwise follow the USB installation instructions. If an update trial hangs, reset to trigger rollback.

For fresh installation: transfer the .py files and curnt_presto_assets directory with main.py last, provision secrets.py and curnt_shared_config.py using the Master device page. Preserve existing credentials and CA. Install the OTA bootstrap before using WLAN updates.

Hardware acceptance has progressed through the rc series; full layout, live command and gesture regression coverage remains open. Normal API requests use cooperative TLS; DNS, NTP and OTA may still block. Extended room views and animated swipe transitions remain incomplete. 

### Optionale Design-Erweiterung
Ist auf dem Master eine kompatible .curnt-Datei importiert, erscheint im
Presto-Profil unter Gerät → Display und Beleuchtung die Design-Auswahl.
Die rückseitige Beleuchtung bleibt unabhängig.

Das Konsolenlayout benötigt einen Master und Presto ab 0.8.3rc5.

Das überarbeitete Konsolenlayout nutzt den Rahmen auf dem 480 × 480 Display und blendet nicht freigegebene Apps im Konsolenmenü aus. Die Standardansicht bleibt unverändert.
