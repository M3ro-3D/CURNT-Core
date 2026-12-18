# Using CURNT Core

[Integrationsübersicht / Integration reference](INTEGRATIONS.md) · [English](INTEGRATIONS.en.md)


## CURNT.REMOTE (browser)

CURNT.REMOTE is the daily control interface for desktop, phone and tablet. It is included in the master and does not require a separate native app or dedicated hardware. To create a profile and sign in, follow [browser setup](INSTALLATION.md#3-set-up-curntremote-browser).

- **Navigation:** select Music, Room, Timer or Print (only enabled apps appear). Use the room selector to switch between allowed rooms. The appearance toggle switches between light and dark.
- **Music:** the player shows the selected room's playback state. On phones the player appears above the catalogue; on wide displays it sits alongside it. Search and library categories depend on the enabled services and account. Use bookmarks, resume listening and audio drama series with native Spotify where available. The optional sleep timer is in the music player's listening controls, not the ordinary Timer app. Radio discoveries can be searched and saved to Spotify if authorized.
- **Room:** control the available lights, climate, blinds, switches, scenes and other configured devices. Temperature and humidity are shown when sensors are assigned. Tap only the intended control; ordinary scrolling should not toggle switches.
- **Timer:** choose a preset or manual duration; start, extend, stop or acknowledge as available. Running timers remain on the master if the browser closes. Other shared timers depend on available permissions and configuration.
- **Print:** check the state and progress of permitted printers. This browser view is read-only, even if a hardware remote can issue approved direct printer commands.
- **Feedback:** an activity ring indicates a pending user action; the displayed state is confirmed by the master/provider, not assumed solely from a click. A timeout or error is not proof of success.
- **Session:** sign out when using a shared device. Optional stay-signed-in and home-screen shortcuts do not provide offline operation.

For a detailed list of Spotify features, setup and limitations, see [SILK feature guide](CURNT_0.8.1_GUIDE.md). Browser NFC pairing and system-level native app features are not included. Native Android remains unreleased.

## Pimoroni Tufty 2350

The five front buttons control all four applications. The diagrams are schematic line drawings, not screenshots. On a sleeping display the first button press may only wake the display. Ordinary long presses take **2 seconds**; available actions depend on the active screen and configured integration.

![Front buttons and Hub navigation](docs/core/controls.svg)

If rear lighting is enabled, supported long-press actions ramp from 10% to 80% and return to normal on release/activation. NFC reads have their own light sequence.

## CURNT Hub

CURNT Hub combines the four individual applications into a single remote control experience. It maintains the Wi-Fi connection when switching between applications, reducing loading times and avoiding unnecessary reconnections.

- **HOME:** Switch to the next application.
- **A + C (hold for 1.5 seconds):** Switch to the next application without using the HOME button, particularly useful in a wall mount.
- **RESET:** Return to the standard Badgeware launcher.

The applications are cycled in the following order:

**Music Remote → Room Control → Print Monitor → Timer → Music Remote**

To conserve battery power, Wi-Fi is disconnected when the display goes to sleep and reconnected when the device wakes.

The Hub is optional if you only intend to use a single application. Each app has a branded startup screen: green for Music, blue for Room, orange for Print and dark red for Timer. The Hub uses all four colours as vertical stripes. No artificial startup delay is added.

## Music Remote

![Music Remote schematic](docs/core/music.svg)

| Button | Short press in player | Hold (2 s) |
| --- | --- | --- |
| A | Previous track | Cycle repeat |
| B | Play/pause (or resume selected episode) | Open playback room transfer |
| C | Next track | Toggle shuffle |
| Up / Down | Open music library | Open volume controls |

In a library, use Up/Down to navigate, B to select, A to go back and C to switch enabled media categories. Select a playback room when requested. In volume controls A decreases by 2 percentage points, C increases, and B confirms or closes if unchanged. Actions are shown only as supported by the provider.

When music is playing elsewhere, the start screen shows **Choose music** and **Take over music**. Up/Down selects and B confirms. Choose music is the default. No playback is transferred merely by opening or waking an app in an occupied dock. If nothing is playing elsewhere the normal start screen is used. Physical NFC docking behavior is configured separately. During an acknowledged automatic dock transfer, a short room-switching view replaces the takeover menu until confirmation or the bounded follow-up window expires. Spotify generally permits one active playback per account, not simultaneous independent streams on that account.

## Room Control

![Room Control schematic](docs/core/room.svg)

| Button | Short press | Hold (2 s) |
| --- | --- | --- |
| A / C | Previous / next category or device tile | A opens room list when available |
| B | Next room if offered; otherwise confirm staged value or shown action | Select device within current category if multiple |
| Up / Down | Switch light on/off or change target value, depending on device | Open dimmer/fine control when supported |

In lists Up/Down navigates, B selects, A returns. In fine control Up/Down changes the value, B applies, A/C exits. Room and device choices are configured centrally in the web interface. When multiple lights are configured their identifying colors are UI markers, not commanded light colors. After a successful command, Room Control briefly checks for a confirmed state change more frequently. The displayed state remains based on Home Assistant, not an assumed result.

## Print Monitor

![Print Monitor schematic](docs/core/print.svg)

A or Up/Down switches between configured printers (Up goes backward). B opens available direct actions; C opens a full-screen model/camera preview when available. In menus navigate with Up/Down and choose with B. A returns. A safety-sensitive action requires a separate B confirmation; release the first press before confirming. A/C cancels. In full-screen preview B changes image source; A/C returns. There are no separate long-press actions. Home Assistant monitoring does not provide direct printer control in CURNT.

## Timer

![Timer schematic](docs/core/timer.svg)

| Button | Action |
| --- | --- |
| A / C | Previous / next timer preset (including manual) |
| Up / Down | Adjust manual duration by 30 seconds |
| B short | Start, stop or acknowledge; after completion reset to time setting |
| B hold (2 s) | Restart the completed timer |

Timers are owned by the master and continue while the remote sleeps or another app is open. Configure named presets, one-shot or acknowledgement behavior, optional light sequences, HA actions and audio in the web interface. An NFC tag's optional speaker is selected when the timer starts; a later dock change does not redirect that timer. Without a tag speaker the configured default is used. A disabled gong remains disabled. Audio interruption/restoration depends on provider capabilities; do not rely on the timer for safety-critical alarms.

## NFC docks

Each tag can have a room, an independent Spotify playback target and an optional timer speaker. Multiple tags may refer to the same room. Opening an app at a stationary dock does not itself transfer Spotify playback; manual takeover is available when appropriate. NFC polling is periodic, so very brief removal/reinsertion may not be detected. NFC options and mappings are stored centrally on the master, while scanning and feedback are local to the Tufty.

Optional **NFC retention** under System → NFC tags → NFC options keeps the last dock assignment for the selected number of minutes after removal (1–1440; disabled by default). A new tag replaces it. The Hub shares the same local assignment and expiry across apps, including Print Monitor while enabled. Manual room/target selection takes precedence until a new tag or expiry. Standby and switching do not extend the retention time; if removal occurs while the reader is suspended, the last actual observation is used conservatively. No automatic Spotify transfer is triggered by restoring a retained assignment. A running timer retains its originally selected speaker. Update all Tufty apps and shared assets together.

## Interface language

All four apps follow the master web interface language. English is used only until the first valid master response. The last valid language is saved locally and retained during disconnection, Hub app switches, restarts and ordinary app updates. No restart or device configuration change is needed.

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

### Audio output setup (0.8.1)

For native Raumfeld, retain the existing configuration. For other speakers, add the device to Home Assistant first. In CURNT open **Integrations → Audio & music → Audio outputs & speakers** and select **Load HA media players**. This uses the shared output list for radio, ARD Sounds and existing timer audio. Assign the eligible connection to a logical speaker, then select that speaker in Rooms. Existing legacy mappings remain effective until migrated.

Enable Radio Browser or ARD Sounds as required, then select the shared target on the remote. Web Remote, Android and Presto use the selected room speaker; Tufty retains its existing NFC music-target logic. Select the radio-only music source if Spotify is not used. Supported group actions appear based on the current state and capabilities. A fresh speaker scan may be necessary after an update. See [audio compatibility and known limitations](KNOWN_ISSUES.md#audio-and-multiroom-compatibility-081) before testing new hardware.

### Optional Music Assistant (experimental)

1. Configure your music services and individual players in Music Assistant. Make player names unique.
2. In Music Assistant, create a long-lived access token under Settings → Profile. Use a user with only the permissions needed for the selected players and library.
3. In CURNT, open Integrations → Audio & music → Music Assistant. Enter the server origin (e.g. `http://192.168.1.10:8095`), enter the token, enable and test/save. Prefer HTTPS with a trusted certificate. HTTP is for a trusted local network only. The token is stored on the master, not the remote.
4. Select Music Assistant under the individual device Music Remote settings (or the combined source on Android). Under Integrations → Audio outputs & speakers, assign the detected MA player to a logical speaker, then select the speaker in Rooms for Presto/Android. Tufty retains its existing player/NFC selection. The connection form shows the last detected eligible players.
5. Choose an item in the Music Remote library. Playback requires the actual service and player to support the selected item. See KNOWN_ISSUES.md for the current limits. Native Raumfeld radio is independent of the selected music source.

Official API documentation: https://www.music-assistant.io/api/

## Experimental native DLNA / Frontier Silicon

In Integrations → Audio & music → Audio outputs & speakers, select **Discover DLNA**. The separate opt-in scan registers local MediaRenderers (not the native Raumfeld family); assign the eligible radio target to a logical speaker, then select that speaker in Rooms. Radio Browser favourites and ARD live audio use direct URL playback, no audio proxy or HA required. The source must be enabled. Stop and volume depend on reported/verified state; no success is claimed before the expected stream is observed playing. Remove DLNA results to disable this path. Existing Raumfeld and HA names take priority; rename ambiguous devices or use a different backend. Discovery requires IPv4 and SSDP multicast in the local network; rescan after an IP change.

This path was tested with simulated renderers, not sonoro hardware. MP3/HTTPS compatibility, live title/artist, playback restoration, generic DLNA timer chimes, handoff, grouping, and Music Assistant interoperability are not verified or not implemented. Only CURNT-started streams are identified. The Frontier Silicon probe (`python3 curnt/services/dlna_audio.py --ip DEVICE_IP --fsapi`) reads the local FSAPI nodes and UPnP services without creating a session, changing sources, volume, groups, or playing anything. Enter the network PIN locally (never publish it). Devices requiring a session may return an error; source/preset/group commands are not implemented. Do not infer native multiroom support from the UNDOK label alone.

## Amazon Alexa and Amazon Music (experimental)

See the [integration reference and Amazon Music use cases](INTEGRATIONS.en.md) and [technical setup](RC35_ALEXA_EXPERIMENTAL.md). No native Amazon Music catalogue or automatic Echo-to-Raumfeld bridge is included.
