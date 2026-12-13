# CURNT Presto 0.7.7

Install the matching 0.7.7 Core or Main Master first. In its web interface open Devices, select your Presto and configure its fixed room and exact music playback target; enable desired applications. Full-Cover is the default music layout; explicitly saved layouts are retained. Set display brightness and inactivity timeout there (default 3 minutes, 0 disables standby). Presto stays connected while the display is off; the first touch only wakes it. Active music and timer prevent standby, and a print prevents standby within Print Monitor.

In Software update select the bundled package or upload the trusted 0.7.7 Presto ZIP and approve the update separately. Leave the Presto on its main menu with Wi-Fi active. Do not disconnect power. Reload the page after reboot. No firmware or USB update required from rc20/rc21. If an update trial hangs, reset to trigger rollback.

For fresh installation: transfer the .py files and curnt_presto_assets directory with main.py last, provision secrets.py and curnt_shared_config.py using the Master device page. Preserve existing credentials and CA. From rc18 install the OTA bootstrap before using WLAN updates.

Hardware acceptance has progressed through the rc series; full layout, live command and gesture regression coverage remains open. Normal API requests use cooperative TLS; DNS, NTP and OTA may still block. Extended room views and animated swipe transitions remain incomplete. Tufty Timer now supports accelerated repeated taps; no other Tufty app changes.
