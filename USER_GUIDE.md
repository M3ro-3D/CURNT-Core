# Using CURNT on the Tufty 2350

The five front buttons control all four applications. The diagrams are schematic line drawings, not screenshots. On a sleeping display the first button press may only wake the display. Ordinary long presses take **2 seconds**; available actions depend on the active screen and configured integration.

![Front buttons and Hub navigation](docs/core/controls.svg)

**Hub:** press HOME, or hold A + C together for **1.5 seconds**, to switch to the next app. This also works in a wall mount where HOME is inaccessible. RESET returns to Badgeware. The Hub retains Wi-Fi during app switching. If rear lighting is enabled, supported long-press actions ramp from 10% to 80% and return to normal on release/activation. NFC reads have their own light sequence.

## Music Remote

![Music Remote schematic](docs/core/music.svg)

| Button | Short press in player | Hold (2 s) |
| --- | --- | --- |
| A | Previous track | Cycle repeat |
| B | Play/pause (or resume selected episode) | Open playback room transfer |
| C | Next track | Toggle shuffle |
| Up / Down | Open music library | Open volume controls |

In a library, use Up/Down to navigate, B to select, A to go back and C to switch enabled media categories. Select a playback room when requested. In volume controls A decreases by 2 percentage points, C increases, and B confirms or closes if unchanged. Actions are shown only as supported by the provider.

When music is playing elsewhere, the start screen shows **Choose music** and **Take over music**. Up/Down selects and B confirms. Choose music is the default. No playback is transferred merely by opening or waking an app in an occupied dock. If nothing is playing elsewhere the normal start screen is used. Physical NFC docking behavior is configured separately. Spotify generally permits one active playback per account, not simultaneous independent streams on that account.

## Room Control

![Room Control schematic](docs/core/room.svg)

| Button | Short press | Hold (2 s) |
| --- | --- | --- |
| A / C | Previous / next category or device tile | A opens room list when available |
| B | Next room if offered; otherwise confirm staged value or shown action | Select device within current category if multiple |
| Up / Down | Switch light on/off or change target value, depending on device | Open dimmer/fine control when supported |

In lists Up/Down navigates, B selects, A returns. In fine control Up/Down changes the value, B applies, A/C exits. Room and device choices are configured centrally in the web interface. When multiple lights are configured their identifying colors are UI markers, not commanded light colors.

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
