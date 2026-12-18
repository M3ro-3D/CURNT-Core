# Installing CURNT Core

You can run CURNT Core with **only the master and a browser**. Dedicated Tufty or Presto hardware is optional. Configure the master once, then add as many supported remote profiles as needed.

## 1. Install the master

Use a Debian/Raspberry Pi OS computer with systemd, network connectivity and sudo/root access. The installer installs dependencies with apt and pip and downloads the Sora fonts if necessary. Keep a backup before updating an existing installation. No GitHub account is needed for installation from an archive.

Copy `curnt-core-0.8.1.tar.gz` to the master, then run:

```bash
tar -xzf curnt-core-0.8.1.tar.gz
cd curnt-core-0.8.1
sudo ./scripts/install.sh
sudo reboot
```

For later releases, substitute the actual filename and directory. Once a public stable release with the matching Core archive is published on [GitHub Releases](https://github.com/M3ro-3D/CURNT-Core/releases), the web update check can be used without a GitHub token. Use `hostname -I` to find the master IP; open `http://<master-ip>:8080` from another device on the LAN. Follow the setup wizard, select the language, choose the installation profile, set credentials and time zone, then finish setup. Restore a compatible Core backup in the wizard if appropriate.

## 2. Configure integrations

In **My Home → Integrations**, configure only the services you intend to use. Under My Home → Rooms configure the rooms, smart-home functions and readings; under Speakers assign verified connection endpoints to logical speakers and assign one logical speaker per room. See [0.8.1 setup guide](CURNT_0.8.1_GUIDE.md).

- **Home Assistant:** enter the local URL (for example `http://homeassistant.local:8123`) and a long-lived access token from the Home Assistant user profile → Security. Test the connection. For music using HA choose its Spotify entity on the Music Remote page, not an arbitrary speaker entity.
- **Native Spotify:** configure a Spotify developer application and the exact redirect URI shown by CURNT, then authorize the account. Developer access and playback features are subject to Spotify's requirements. Home Assistant is an alternative, not a requirement for native Spotify.
- **PrusaLink:** enter the printer URL and credentials in the Integrations section. Optional camera configuration is separate. Home Assistant printer mode is read-only. Only enable direct control if desired.
- **Audio:** discover native Raumfeld speakers or use compatible Home Assistant media players. Select timer audio targets and sounds in the Timer settings.

## 3. Set up CURNT.REMOTE (browser)

1. Complete the master setup at `http://<master-ip>:8080`.
2. Under **My Home → Devices**, add a **Web Remote**. Give the profile a descriptive name. Enable the required apps and choose the default room, additional allowed rooms and Spotify account if used.
3. In the remote's **Device** page, open the connection/access section and set a unique user name and password. Do not reuse the master administrator password.
4. Open `http://<master-ip>:8080/remote` on your desktop, phone or tablet. Sign in with the new profile's credentials. Use the optional stay-signed-in setting on a trusted personal device.
5. The app navigation and room selector show the permitted choices. Music, Room, Timer and read-only Print use the existing configured master integrations. On compatible mobile browsers, add the page to the home screen for quicker access. No native app, hardware remote ZIP or device-token download is required.
6. To revoke access, sign out, invalidate the browser sessions in the device profile or remove the profile as appropriate.

Plain HTTP is unencrypted and intended only for a trusted local network. Optional HTTPS requires the master's trusted local CA and a hostname matching its certificate. Never expose the master directly to the internet or ignore a certificate warning. See [Security](SECURITY.md).

The native Android app is separate, not publicly released in 0.8.1; the master-side smartphone setup remains available.

## 4. Optional hardware remotes — Tufty and Presto

### Pimoroni Tufty 2350

1. Prepare the Tufty 2350 with [Pimoroni Badgeware](https://github.com/pimoroni/badgeware), version 3.1.1. Configure Wi-Fi using Badgeware's `secrets.py` on the device. Never put this file in Git.
2. Under **Devices**, add a Pimoroni Badgeware device. In its Content pages enable/configure the applications needed. Give every Tufty its own device entry and token.
3. Open its **Device** page. Download the enabled apps ZIP. Create and download `curnt_shared_config.py` separately. Use `https://MASTER:8443` for the actual LAN IP or hostname. The generated configuration includes the installation-specific public CA. Download it on a trusted network; the browser interface is still HTTP. Install matching apps and replace the old `curnt_shared_config.py` once for this upgrade (keep Wi-Fi secrets). The Tufty RTC must have a valid date. A new Tufty uses English until it first receives the master web interface language with an existing status response.
4. Connect the Tufty by USB and double-press RESET to expose its drive. Extract the app ZIP to the root (not into a nested ZIP folder); copy the device-specific configuration to `/curnt_shared_config.py`.
5. Eject the drive safely and restart. Launch an individual application from Badgeware. For all four apps together use the complete HUB package and start CURNT HUB. The Hub cycles Music, Room, Print and Timer. A device-specific subset may not contain every app required by the Hub; use the complete package for the four-app cycle. Deactivated app directories are not automatically deleted by copying a ZIP.

**Updating:** preserve `secrets.py`. When upgrading from 0.7.2 or earlier, replace `curnt_shared_config.py` with a newly generated HTTPS configuration. If you already use the matching HTTPS configuration from 0.7.3 (including rc1–rc4), keep it. The blank template in the app ZIP must not overwrite your device-specific configuration. Replace the app and common UI files with the matching release. To change the Tufty language, select English or German in the master web interface. All apps adopt it on their next normal state/registry response; the last valid language is saved locally and retained during connection loss, Hub app switching and power cycles. Preserve `curnt_language.dat` (and its `.tmp` recovery file, if present) during app updates. Existing LANGUAGE entries are ignored. No restart or new device configuration is required. Do not share the configuration file or device token.

### Why use CURNT Hub?

CURNT applications can be launched individually from the standard Badgeware launcher. However, if you want to use your Tufty as a multifunctional remote, CURNT Hub provides a more seamless experience.

The main advantage is that the Wi-Fi connection is maintained when switching between applications. Instead of returning to the Badgeware launcher and reconnecting to Wi-Fi every time, you can switch directly between Music Remote, Room Control, Print Monitor and Timer.

Only one application runs at a time. The previous application is unloaded to free memory, keeping resource usage low.

- **HOME:** Switch to the next application.
- **A + C (hold for 1.5 seconds):** Alternative app switching, particularly useful when the Tufty is installed in a wall mount.
- **RESET:** Return to the standard Badgeware launcher.

To conserve battery power, Wi-Fi still disconnects when the display goes to sleep and reconnects when the device wakes.

If you only intend to use a single CURNT application, the Hub is entirely optional.

### Tufty Wi-Fi application updates (experimental)

Install the Bootstrap 2 files from the matching USB package once, even if an older bootstrap is already installed. Follow the early boot hook instructions in the Tufty HUB ZIP. The supported firmware build is `bw-1.29.0-gc` dated 2026-09-23. With USB power connected or battery above 50%, check Overview for available updates, open CURNT UPDATE in Badgeware and press B. The first complete OTA update was verified on hardware during rc34; power-loss recovery remains unverified. Keep the existing launcher, credentials and CA.

### Pimoroni Presto

Register a separate Presto under Devices. Configure its fixed room, music target and enabled apps. For initial installation use the matching Presto ZIP and its INSTALLATION.md, with Wi-Fi and device-specific HTTPS configuration. For later app updates, update the Master and leave Presto powered on at the main menu. The device page shows version status. Full-Cover is the default music layout; a saved layout takes precedence. Presto does not require NFC.

## 5. Optional NFC reader

Connect a compatible PN532 in I²C mode to the Tufty's Qw/ST connector using a correctly wired cable; check the board labels and voltage requirements. Enable the reader on the Device page and regenerate the shared config. If using Room Control passive docks, enable that option in its Content settings. Scan a tag with an app open, refresh Last NFC scan on the device page, then add its UID under System → NFC tags. Assign a name, room, optional Spotify target and optional timer speaker per UID.

For handheld use after removing the Tufty from its dock, optionally enable **Keep dock assignment after removal** under **System → NFC tags → NFC options** and enter a retention time between 1 and 1440 minutes. The setting is shared by all Tuftys, but each Tufty tracks its own last scanned tag and expiry locally. Install all updated Tufty apps and shared assets to use this feature.

## 6. Updates and recovery

Download the new **Core** archive from [CURNT-Core Releases](https://github.com/M3ro-3D/CURNT-Core/releases), extract it, run the same installer and reboot. Make a backup in System before updating. Backups made with 0.7.3 include the TLS identity and private keys; keep them secure. Restoring a backup from the same installation preserves Tufty trust. Older backups without TLS identity retain the current CA. Restoring a different installation’s CA requires matching Tufty configurations. The server certificate is automatically renewed within 30 days of expiry; CA expiry requires explicit re-provisioning. See [SECURITY.md](SECURITY.md). Keep runtime data in `/opt/curnt/private/`; do not copy it to GitHub. Program files are installed in `/opt/curnt`. Do not replace the source archive with a copy of the running installation when publishing.

For a basic service check:

```bash
sudo systemctl status curnt.service
sudo journalctl -u curnt.service -n 100 --no-pager
```

If the interface cannot be reached, check LAN connectivity and the installation output. The installer is not a substitute for a full device backup. Do not forward the interface port to the Internet. The [user guide](USER_GUIDE.md) explains browser and hardware remote controls. Updating the master also updates CURNT.REMOTE; there is no separate browser remote installer.

## Optional automatic deep sleep (experimental)

Enable under the Tufty Device page, Power management; set 1–1440 minutes. Disabled by default. USB power, active playback, running/firing timers, unacknowledged alarms, active/paused print jobs, unknown activity and button use prevent sleep. Only this device's configured music/print services and its timers are checked. While enabled, the device performs authenticated activity checks approximately every 15 seconds; in display standby it briefly reconnects Wi-Fi as needed. NFC is not polled during existing display standby or deep sleep. A new detected NFC tag resets inactivity. Press a front button to wake; NFC, charging and network activity do not automatically wake a sleeping Tufty. Hardware wake and current consumption still require testing.

To automatically resume after a deep-sleep wake, back up your existing Tufty `main.py` and insert this block before its ordinary launcher code (keep all existing lines):

```python
import sys
if "/system" not in sys.path: sys.path.append("/system")
import curnt_power_boot
curnt_power_boot.resume()
```

The package does not overwrite your launcher. Without this optional hook, normal Badgeware boot behavior applies. A Hub launched after a button wake can also restore its previous view. Preserve `curnt_language.dat`, your device configuration, and `secrets.py`.
