# CURNT Tufty HUB — 0.7.8hf1

Requires Pimoroni Badgeware 3.1.1. On the master, add a separate device for each Tufty, enable/configure apps and download `curnt_shared_config.py` from its Device page. Double-press RESET while connected via USB, extract this ZIP to the drive root and copy the device-specific config. Preserve existing `secrets.py`. Extract to the mounted system drive root: `apps/`, shared Python files and `assets/fonts/CURNT-Sora-Medium.af` are siblings on that drive (runtime path `/system/assets/fonts/CURNT-Sora-Medium.af`). Do not create another `system/` directory. Existing extra files are not deleted. When updating from 0.7.2 or earlier, download a new `curnt_shared_config.py` containing SERVER_URL (https://MASTER:8443), TLS_CA_DER_B64 and API_TOKEN from the trusted master. Set the device RTC correctly if needed. No HTTP fallback. Certificate validation was confirmed on Badgeware 3.1.1 in the rc3 hardware test. The ZIP's blank template is not your device configuration. Eject safely and launch CURNT HUB for the complete four-app cycle, or launch individual apps. HOME or A+C held together for 1.5 seconds switches apps in the Hub. Normal long presses take 2 seconds. A new Tufty starts in English until it receives the master web interface language (English/German) with an existing state response. The last valid setting is saved in `/curnt_language.dat` (and a recoverable `.tmp` during writes) and survives loss of Wi-Fi, app switches, reboots and normal app updates. Preserve these files if present. Old LANGUAGE entries are ignored; no configuration download is needed for this change.

Music: A/B/C previous/play-pause/next, Up/Down library, hold A/B/C repeat/transfer/shuffle, hold Up/Down volume. Room: A/C category, B next room or confirm, Up/Down change device setting; hold A room list, B device list, Up/Down fine control if available. Print: A or Up/Down printer, B actions, C preview; confirm sensitive actions separately with B. Timer: A/C presets, Up/Down manual time ±30 s, B start/stop/acknowledge/reset, hold B to restart completed timer.

Enable NFC reader under Device and regenerate config. PN532 must use I²C. Central tag mapping under System → NFC tags. Timer selects speaker at start. Audio and provider functionality require physical testing. Font and icon rights: see LICENSE, ICON-LICENSE.txt and licenses/Sora-OFL.txt.

Optional **NFC retention** under System → NFC tags → NFC options keeps the last dock assignment for the selected number of minutes after removal (1–1440; disabled by default). A new tag replaces it. The Hub shares the same local assignment and expiry across apps, including Print Monitor while enabled. Manual room/target selection takes precedence until a new tag or expiry. Standby and switching do not extend the retention time; if removal occurs while the reader is suspended, the last actual observation is used conservatively. No automatic Spotify transfer is triggered by restoring a retained assignment. A running timer retains its originally selected speaker. Update all Tufty apps and shared assets together.

When updating from 0.7.3 (including rc1–rc4), keep your existing device-specific HTTPS configuration and secrets.py. Copy the entire HUB package (all app entry points and the shared UI); the approved logos are embedded and no separate splash asset directory is required.

## Optional automatic deep sleep (experimental)

Enable under the Tufty Device page, Power management; set 1–1440 minutes. Disabled by default. USB power, active playback, running/firing timers, unacknowledged alarms, active/paused print jobs (only in Print Monitor), unknown activity and button use prevent sleep. Only this device's configured music/print services and its timers are checked. While enabled, the device performs authenticated activity checks approximately every 15 seconds; in display standby it briefly reconnects Wi-Fi as needed. NFC is not polled during existing display standby or deep sleep. A new detected NFC tag resets inactivity. The full inactivity timeout restarts after all blocking activity ends. The timer chime output can be fixed or prefer the NFC tag speaker with an optional fallback. Press a front button to wake; NFC, charging and network activity do not automatically wake a sleeping Tufty. Hardware wake and current consumption still require testing.

To automatically resume after a deep-sleep wake, back up your existing Tufty `main.py` and insert this block before its ordinary launcher code (keep all existing lines):

```python
import sys
if "/system" not in sys.path: sys.path.append("/system")
import curnt_power_boot
curnt_power_boot.resume()
```

The package does not overwrite your launcher. Without this optional hook, normal Badgeware boot behavior applies. A Hub launched after a button wake can also restore its previous view. Preserve `curnt_language.dat`, your device configuration, and `secrets.py`.

Developer-only music tracing is off in stable builds. For targeted diagnosis, use the existing diagnostic candidate or explicitly enable `_MUSIC_DIAG` in Music Remote and `CURNT_MUSIC_DIAG=1` in the master web service environment. The intermittent delayed acknowledgement/status issue has not been conclusively isolated.

## Tufty application OTA (experimental)

Install the generated ZIP by USB once. Back up your existing `main.py` first. In the actual Badgeware startup script, before any CURNT launcher or deep-sleep resume hook, add:

```python
import sys
if '/system' not in sys.path: sys.path.append('/system')
import curnt_tufty_ota
curnt_tufty_ota.boot()
```

Keep all your existing launcher code. This hook is required for recovery after a reset during installation. Do not copy a replacement `main.py`. The updater is a separate launcher app, not an additional Hub view. If the hook did not run, OTA is refused. Use USB power (normal boot, not mass storage) or a verified battery level above 50%; the Master automatically offers a newer bundled version; check Overview, open CURNT UPDATE in the firmware launcher and press B. The active timer must be idle. After installation, the Tufty reboots. Reopen the updater to report the result if Wi-Fi was lost at the end. A trusted test ZIP can still be uploaded under Device and prepared manually. Application files are downloaded in 16 KiB blocks, verified against SHA-256, staged and committed with backups. No firmware, launcher, TLS bootstrap, Wi-Fi secrets, pairing config or local state is changed. Disabled app folders are not removed. Only the enabled applications and shared CURNT files are offered. The early boot hook rolls back interrupted commits; it does not yet test application runtime health. The revised bootstrap with battery support must be copied once by USB; Bootstrap 2 must be installed if not already installed (including upgrades from rc32 or rc33). Only the tested bw-1.29.0-gc build of 2026-09-23 is accepted. Temporary write access, restoration of read-only mode and the first complete OTA update were verified on hardware in rc34. Power-loss recovery remains unverified on hardware.
