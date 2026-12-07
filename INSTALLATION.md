# Installing CURNT Core

This guide takes you from a Linux computer and a Pimoroni Tufty 2350 to a working CURNT remote. No CURNT experience, GitHub account, Git checkout or programming is required.

## 1. What you need

CURNT consists of two parts:

- **Master:** a Linux computer running CURNT Core. It stores your settings, connects to your services and runs timers. Leave it running while using CURNT.
- **Remote:** a Pimoroni Tufty 2350 running the CURNT apps. It connects to the master via Wi-Fi.

You need a 64-bit Debian or Raspberry Pi OS computer with systemd, a user with sudo access, and an Internet connection for installation. Debian 13 is the development baseline. A Raspberry Pi is not mandatory; see [Debian x86-64](DEBIAN_X86_64.md). You also need a computer with a browser, a USB data cable and a trusted local network. The browser computer can be the master itself.

If your Raspberry Pi has no operating system yet, use [Raspberry Pi Imager](https://www.raspberrypi.com/software/) to install Raspberry Pi OS (64-bit), create a username and password and configure networking. Enable SSH during imaging if you will operate the Pi without a monitor or keyboard. Boot the Pi and log in before continuing.

Home Assistant, Spotify, a 3D printer and NFC hardware are optional. You can install CURNT and test a basic timer without them.

## 2. Download the installation packages

Open **[Download the latest stable CURNT Core release](https://github.com/M3ro-3D/CURNT-Core/releases/latest)**. Scroll down to **Assets** and expand it if necessary.

| Package | Where it goes |
| --- | --- |
| `curnt-core-<version>.tar.gz` | Linux master |
| `CURNT-Tufty-<version>-Hub.zip` | Tufty (all four apps and Hub) |

For example, the 0.7.6 release contains these two files:

- [Download CURNT Core 0.7.6 — master](https://github.com/M3ro-3D/CURNT-Core/releases/download/v0.7.6/curnt-core-0.7.6.tar.gz)
- [Download CURNT Tufty HUB 0.7.6 — remote](https://github.com/M3ro-3D/CURNT-Core/releases/download/v0.7.6/CURNT-Tufty-0.7.6-Hub.zip)

For newer versions, download the matching archives from the latest release. Do **not** download the automatically generated “Source code (zip)” or “Source code (tar.gz)” archives. If you only want selected apps, you can skip the HUB ZIP and download a custom app package from your master in step 7.

## 3. Install the master software

**Where: a terminal on the Linux computer that will run CURNT.** Not GitHub or the Tufty.

If your master has no monitor or keyboard, connect to it via SSH from your PC using `ssh YOUR_USER@MASTER_IP`. Replace YOUR_USER with the Linux username and MASTER_IP with the computer's local IP address. You can find the IP address in your router's connected-device list. If the master has a desktop, open its terminal directly.

Transfer the Core archive to your Linux user's home directory. If you downloaded it on a separate PC, open a terminal in the PC's download folder and run (example for 0.7.6):

```bash
scp curnt-core-0.7.6.tar.gz YOUR_USER@MASTER_IP:~/
```

Replace both placeholders. Alternatively use an SFTP client. If you downloaded directly on the master, move the archive to your home directory using the file manager.

In the master terminal, run `cd ~` and `ls -lh curnt-core-*.tar.gz` to check the file is present. Then run these four commands in order:

```bash
tar -xzf curnt-core-0.7.6.tar.gz
cd curnt-core-0.7.6
sudo ./scripts/install.sh
sudo reboot
```

Replace the version in the first two commands if you downloaded a newer release. Stop if a command reports an error. The installer uses apt and pip, downloads fonts if needed, installs the services and places CURNT in `/opt/curnt`. If sudo asks for a password, use your Linux user's password.

The last command restarts the master and disconnects SSH. Reconnect after it boots.

## 4. Set up CURNT in your browser

**Where: first the master terminal, then the browser on your PC or phone.**

On the master, run:

```bash
hostname -I
```

Find its local LAN IPv4 address, for example `192.168.1.50`. On a computer or phone connected to the same network, open a browser and type the following into the address bar, replacing the example IP with your master's IP:

```text
http://192.168.1.50:8080
```

Keep `http://` and port `8080`. This is the **CURNT web interface**. It is not a website on the Internet. Do not forward ports 8080 or 8443 to the Internet.

On a fresh installation the setup wizard opens:

1. Choose **New installation** (Neue Installation).
2. Select your language, give the master a name, optionally enter its location and select the data-source profile: Home Assistant + Spotify, or Spotify without Home Assistant. You do not need to authorize Spotify to test a basic timer.
3. Follow **Next** through the wizard, configure your CURNT web login credentials and time zone. Configure Home Assistant if offered and desired, or skip it.
4. Click **Finish initial setup**. Sign in with the CURNT credentials you just created, not your Linux or GitHub credentials.

You should now see the Core Overview page.

### Understanding the navigation

All CURNT configuration in the remaining steps takes place in this browser interface unless stated otherwise. Use the device tabs at the top to switch between the master and individual Tuftys. The available menus change with the selected device.

| Selected device | English menu | German menu |
| --- | --- | --- |
| Master | Overview / Devices / System | Übersicht / Geräte / System |
| Master → Devices | CURNT cluster | CURNT-Verbund |
| Registered Tufty | Content / Device | Inhalt / Gerät |

**Master → System** manages shared integrations and NFC tags. **Tufty → Content** configures the apps for that particular remote. **Tufty → Device** provides connection files, app downloads and hardware settings. For screenshots, see the [web interface gallery](docs/screenshots/README.md).

## 5. Optional: connect external services

**Where: CURNT web interface → select the master → System.** Skip this section if you only want to test the timer. Set up only the services you intend to use.

- **Home Assistant:** In a separate browser tab, open your existing Home Assistant installation, open your user profile → Security → Long-lived access tokens and create a token for CURNT. Return to the CURNT tab, enter your HA URL (e.g. `http://homeassistant.local:8123`) and the token, test the connection and save.
- **Spotify via Home Assistant:** Set up the [Spotify integration](https://www.home-assistant.io/integrations/spotify/) in Home Assistant first. In step 6 select the resulting Spotify media_player entity, not an arbitrary speaker entity.
- **Native Spotify:** In CURNT System, locate the Spotify Web API settings. Create an app in the [Spotify developer dashboard](https://developer.spotify.com/dashboard), register the exact redirect URI shown by CURNT, enter the app credentials in CURNT and follow its authorization process. See the [Spotify Web API documentation](https://developer.spotify.com/documentation/web-api) for current account and app restrictions. Spotify Premium is required for playback control. Home Assistant is not required for native Spotify.
- **PrusaLink:** In CURNT System, add the printer with its local URL and PrusaLink credentials from the printer. The camera URL is optional. Alternatively configure a supported printer integration in Home Assistant. Home Assistant printer mode is read-only.
- **Audio:** In CURNT System, discover compatible native Raumfeld or Home Assistant media players if you want audible timer alerts. Select the actual sound and output in the remote's Timer settings.

## 6. Register your Tufty and configure its apps

**Where: CURNT web interface on your PC or phone.** The Tufty does not need to be connected by USB yet.

1. Select the master in the device selector at the top.
2. Open **Devices (Geräte) → CURNT cluster (CURNT-Verbund)**.
3. Click **Add Pimoroni Badgeware (Pimoroni Badgeware hinzufügen)**.
4. Enter a recognizable name, such as Kitchen Tufty, then click Add (Hinzufügen).
5. Your Tufty now appears as a separate device tab/entry. Select it and open **Content (Inhalt)**. Choose the app tab; on a small screen use the app selector.

Each physical Tufty needs its own device entry and configuration file. Do not reuse another remote's file.

For a first installation, we recommend enabling Timer so you can test the connection without any other service. You can enable the remaining apps now or later:

| Content tab | Setup |
| --- | --- |
| Timer | Check **Enable timer**. Set the manual default duration to one minute and leave optional actions/audio disabled for your first test. Click **Save all changes**. |
| Music Remote | Choose Spotify Web API or Spotify via Home Assistant. For HA, select the Spotify entity from step 5. Click **Set up application**, adjust options and click **Save music settings**. |
| Room Control | Check **Enable application**, click **Save device settings**. Under Rooms click **Add room**, select a Home Assistant area or enter a manual name, then click Add. Open the room, select the devices/categories or tiles to control, grant this Tufty access and save the room. |
| Print Monitor | Check **Enable Print Monitor**, select the printer source and configured printer, then save. Enable direct printer control only if desired. |

Copying an app onto the remote alone does not configure or enable its integration. The master stores these settings.

## 7. Download the files for your Tufty

**Where: CURNT web interface → select your newly registered Tufty → Device (Gerät).** This is not the master's Devices page.

In the **CURNT connection** section:

1. Click **Create configuration file**.
2. In **Master address**, enter your master's real address using HTTPS and port 8443. For the example in step 4, use `https://192.168.1.50:8443`. A stable LAN IP or resolvable local hostname is recommended.
3. Click **Download curnt_shared_config.py** and save the file on the PC you will connect the Tufty to.
4. Choose one app package: use the complete HUB ZIP from step 2 for the full four-app experience, or click **Download enabled apps (.zip)** on this page to install only the configured apps. If this button is disabled, return to Content and enable/save at least one app.

You should now have an app ZIP and `curnt_shared_config.py`. The latter contains this device's individual token and the public CA certificate used to verify the master. It is not a Wi-Fi configuration. Keep it private and download it only on a trusted network.

## 8. Prepare the Tufty firmware and Wi-Fi

**Where: your PC and the physical Tufty, not the CURNT web interface.**

CURNT was tested with Badgeware firmware 3.1.1 for Tufty 2350. If that firmware is already installed, skip the firmware flashing instructions.

### Install firmware if needed

1. Open [Pimoroni Tufty 2350 firmware 3.1.1](https://github.com/pimoroni/tufty2350/releases/tag/v3.1.1) → Assets. Download `tufty-v3.1.1-micropython-with-filesystem.uf2` for a fresh factory filesystem. **This replaces all existing apps and files.** Back up the Tufty first if you already use it. The `tufty-v3.1.1-micropython.uf2` variant replaces only the firmware.
2. Connect the Tufty to your PC with a USB data cable. Turn the device over, hold the rear BOOT button and briefly tap RESET. Release BOOT.
3. A drive named RP2350 appears. Copy the UF2 onto that drive. The Tufty updates and reboots into its menu.

See the [official Pimoroni instructions](https://github.com/pimoroni/tufty2350/tree/v3.1.1#help) for further help. Do not use Tufty 2040 firmware.

### Configure Wi-Fi

1. With the Tufty connected via USB, double-tap the rear RESET button. A drive named **Tufty2350** appears in your PC's file manager. This is normal file-storage mode, not the RP2350 firmware drive.
2. Open `secrets.py` on that drive with a plain-text editor. Enter your own Wi-Fi network name (SSID) and password in the existing fields; keep the Python formatting. Use a 2.4 GHz network that can reach the master.
3. Save as `secrets.py`, not `secrets.py.txt`. Keep the drive open for the next step. Never share this file.

## 9. Copy the CURNT apps onto the Tufty

**Where: the Tufty2350 USB drive in your PC's file manager.**

1. Extract the app ZIP from step 7 on your PC.
2. Copy its contents into the **root of the Tufty drive**. Merge the `apps` and `system` directories with the existing ones; do not delete the original Badgeware files. Do not copy the ZIP itself or an enclosing extraction folder.
3. Copy the separate device-specific `curnt_shared_config.py` from step 7 into the root of the drive **after** copying the app files. Replace the blank template if present.
4. Confirm that your edited `secrets.py` is still present. Do not replace `main.py` or erase the drive for a normal CURNT installation.

With all four apps installed, the resulting drive layout includes the following (other supplied files and original Badgeware files are omitted from this example):

```text
Tufty2350/
├── secrets.py
├── curnt_shared_config.py
├── curnt_tufty_ui.py
├── curnt_tls_client.py
├── apps/
│   ├── curnt_hub/
│   ├── curnt_music/
│   ├── curnt_room/
│   ├── curnt_print/
│   └── curnt_timer/
└── system/
    └── assets/
```

Keep all other files supplied in the archive. Safely eject/unmount the Tufty drive. It should restart into the normal Badgeware menu.

## 10. Start CURNT and test the connection

**Where: on the physical Tufty.**

Open CURNT Timer in the Badgeware launcher. Allow it to connect to Wi-Fi and the master. Choose a manual duration with the Up/Down buttons (30-second steps), then press the middle button B to start. Check that the countdown runs and completes. No external service or speaker is required for this test.

If you installed and enabled all four apps, launch **CURNT HUB** for seamless app switching. It keeps Wi-Fi connected when switching applications rather than returning to the Badgeware launcher and reconnecting each time. Only one app runs at a time.

- HOME: switch to the next app.
- A + C held together for 1.5 seconds: alternative app switching, useful in a wall mount.
- RESET: return to the Badgeware launcher.

The Hub is optional if you use individual apps. Use the complete HUB package for the four-app cycle. During display standby, Wi-Fi may disconnect to save power and reconnect on wake. A new Tufty initially uses English, then stores the first valid master language locally and retains it offline.

Once Timer works, open the other apps you configured in step 6 and test them. See the [illustrated user guide](USER_GUIDE.md) for all controls.

**Your first CURNT remote is installed.** Repeat steps 6–10 for additional Tuftys.

## 11. Optional: NFC docks

NFC hardware is not required for ordinary remote operation. Connect a compatible PN532 reader in I²C mode to the Tufty's Qw/ST connector using a correctly wired cable. Check the specific board's pinout and voltage requirements before connecting power.

1. In the CURNT browser interface select your Tufty → Device, enable the NFC reader and save. Regenerate and install its shared configuration as described in steps 7 and 9.
2. For passive Room Control docks, enable **Passive NFC docks (5 s)** under Tufty → Content → Room Control and save device settings.
3. Open an NFC-capable CURNT app on the Tufty and scan a tag.
4. In the browser select Tufty → Device → **Last NFC scan**, click Refresh and note the UID.
5. Select the master → System → **NFC tags**. Register the UID, assign a name and room, and optionally select a Spotify playback target and a timer speaker. Save.
6. Scan the tag again to test it. Configure Music Remote dock behavior under Tufty → Content → Music Remote → NFC options if desired.

Tags are managed centrally, once per UID. Optional retention is under Master → System → NFC tags → NFC options → **Keep dock assignment after removal** (1–1440 minutes). It applies across apps; a new tag replaces the previous assignment. A running timer retains its originally selected speaker.

## 12. Updating and backing up an existing installation

In the CURNT browser interface select Master → System → **Backup & restore → Download backup** before updating. Store the ZIP privately; it contains credentials and the TLS identity/private keys. CURNT Core restores only Core backups. Restoring a different installation's CA requires matching Tufty configuration files.

Use the master System page's update check for stable releases (no GitHub token required), or download the new Core archive from [GitHub Releases](https://github.com/M3ro-3D/CURNT-Core/releases/latest) and repeat step 3. The installer is designed to preserve existing settings.

Update the Tufty apps to match the master using steps 7 and 9. Before copying, back up `secrets.py`, the device-specific `curnt_shared_config.py`, `main.py`, `curnt_language.dat` and its `.tmp` recovery file if present. Restore these files after copying if necessary; never use the blank config template. When updating from 0.7.2 or earlier, generate a fresh device configuration for HTTPS instead. Existing 0.7.3 or later HTTPS configurations remain valid for the same master/TLS identity. Copying an archive does not remove previously installed disabled apps.

Server certificates are automatically renewed within 30 days of expiry. CA expiry requires explicit re-provisioning. See [SECURITY.md](SECURITY.md). Keep runtime data in `/opt/curnt/private/`; never publish this directory.

## 13. Troubleshooting

| Problem | Check |
| --- | --- |
| Browser cannot open CURNT | Confirm the master is running, both devices share a reachable LAN, and the URL uses HTTP port 8080. See the service commands below. |
| Tufty drive does not appear | Use a USB data cable and double-press RESET. RP2350 is firmware mode; Tufty2350 is storage mode. |
| App download button disabled | Enable and save at least one app under the selected Tufty's Content pages. |
| App missing from launcher | Ensure its directory is directly under `apps/`, not nested inside the extraction folder. |
| Tufty cannot reach master | Check Wi-Fi in secrets.py, the actual master HTTPS address and port 8443, and the matching device config/CA/token. The Tufty clock must have a valid date. Never disable certificate validation or substitute HTTP. If a local hostname fails, try the LAN IP with a freshly generated config. |
| Music, room devices or printer missing | Verify the corresponding master System integration and selected Tufty's Content settings. |
| Language does not match immediately | Connect to the master and allow its normal status update. The last valid language remains saved offline. |

For master-side diagnosis, open a terminal on the Linux master:

```bash
sudo systemctl status curnt-config.service curnt.service --no-pager
sudo journalctl -u curnt-config.service -n 100 --no-pager
sudo journalctl -u curnt.service -n 100 --no-pager
```

Never include access tokens, private backups, device configs or Wi-Fi credentials when reporting an issue.

## 14. Optional: automatic deep sleep (experimental)

In the CURNT browser interface select Tufty → Device → **Power management**. Enable Automatic deep sleep and set the inactivity timeout (1–1440 minutes). Disabled by default.

USB power, active playback, running/firing timers, unacknowledged alarms, active/paused print jobs (only in Print Monitor), unknown relevant activity and button use prevent sleep. While enabled, authenticated activity checks occur approximately every 15 seconds; in display standby the remote briefly reconnects Wi-Fi if required. The full inactivity timeout restarts after blocking activity ends. NFC is not polled during display standby or deep sleep. A new detected tag resets inactivity. Press a front button to wake; music, timers, NFC and network events cannot automatically wake the sleeping device. Hardware wake and current consumption still require testing.

For automatic resume after deep-sleep wake, back up your existing Tufty `main.py` and insert this block before its ordinary launcher code (keep all existing lines):

```python
import sys
if "/system" not in sys.path: sys.path.append("/system")
import curnt_power_boot
curnt_power_boot.resume()
```

This optional hook is not needed for normal use. Without it, normal Badgeware boot behavior applies. A Hub launched after a button wake can also restore its previous view.
