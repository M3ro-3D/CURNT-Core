# Integrations overview

Status: CURNT 0.8.3ht1. Implemented does not mean every device or account has been tested. Experimental and indirect paths require individual verification. Multiroom: only Raumfeld has been exercised on real hardware; ALL other multiroom systems are UNTESTED on physical hardware (including HA and MA paths).

| Service | Edition | Integration | Use | Setup and limits |
| --- | --- | --- | --- | --- |
| Spotify | Main / Core | Native · Web API / Connect | Library, search, playback and controls; device-specific views. | Authorize Spotify in Integrations (Premium for controls); assign a Connect target to the speaker. For missing known Raumfeld/Teufel Connect devices, an optional separate local streaming grant is available per account. Echo also works via Spotify Connect if controllable. |
| Spotify (Home Assistant) | Main / Core | Indirect · HA media player | Alternative Spotify controls via the Spotify entity; capabilities depend on HA. | Configure Spotify in HA and select the Spotify entity (not the speaker) as the device music source. Native Spotify remains preferred. |
| Music Assistant | Main / Core | Direct API · experimental | Library, Android catalogue search, playback on eligible individual players. | Set up MA separately, enter server URL and MA token, assign player. No direct MA chimes; multiroom untested; no dynamic MA groups. |
| YouTube Music | Main / Core | Indirect · Music Assistant | Catalogue and playback via the MA provider; Android search. | Configure the provider in MA and test playback there. Authentication and stream access are managed by MA; no native CURNT adapter. |
| Amazon Alexa / Echo | Main / Core | Direct · AlexaPy · experimental | Device inventory, title/artist, transport, volume; search phrases on web. | Optional module, Amazon sign-in, assign Echo to speaker. Basic Android/Presto controls; Tufty, chimes, groups untested; no real hardware validation. |
| Amazon Music | Main / Core | Indirect · Alexa · experimental | Request music by phrase on Echo; control current playback. | Requires Alexa integration. No catalogue/library search; official Web API monitored. See use case for Raumfeld bridge. |
| ESPHome / OpenInfrared | Main / Core | Indirect · Home Assistant · experimental | IR commands in experimental CURNT.AV start and stop sequences. | Configure ESPHome IR bridge, separately import OpenInfrared device profiles (GPL-2.0) enter Pronto Hex manually or learn commands from the original remote with a suitable receiver. No device acknowledgement. |
| Teufel Raumfeld / TuneIn | Main / Core | Native · local interface | TuneIn favourites, controls, eligible chime targets; multiroom exercised in real use (not all scenarios). | Raumfeld is detected automatically. Assign physical audio output and logical radio target; no separate multiroom permission, group safeguards remain. |
| Radio Browser | Main / Core | Native · directory API | Internet radio favourites and direct stream playback. | Enable, select stations; compatible Raumfeld, HA or DLNA target. Codec/stream compatibility required. |
| ARD Sounds / Sportschau | Main / Core | Direct · audio catalogue | Available Sportschau live audio streams. | Enable; compatible Raumfeld, HA or DLNA target. Not a complete ARD audio library integration. |
| DLNA / UPnP | Main / Core | Native · experimental | Radio Browser/ARD on eligible media renderers; stop/volume by capability. | Audio outputs → discover DLNA, assign target. No generic catalogue, chimes or groups; real device compatibility and multiroom untested. |
| Sonos / SYMFONISK | Main / Core | Indirect / discovery | Via eligible HA/MA players; HA web-radio groups and volume in the shared menu. | Set up in HA or MA, assign compatible player. No native Sonos adapter or Spotify grouping; Multiroom untested on physical hardware. |
| sonoro / Frontier Silicon | Main / Core | Discovery / DLNA · experimental | Eligible UPnP renderers for radio; read-only FSAPI probe. | Check DLNA compatibility. No native Amazon catalogue, FSAPI source switching or multiroom; multiroom untested. |
| HEOS / WiiM / MusicCast / BluOS / Cast / AirPlay | Main / Core | Indirect · candidates | Only via genuinely eligible HA/MA or DLNA outputs. | Configure in the respective service and verify capabilities; no dedicated native adapters or guaranteed grouping. Multiroom untested. |
| Home Assistant | Main / Core | Direct local API | Room Control, sensors, eligible media outputs; data for display modules. | Enter server and token, select eligible entities/room functions. Media and chime capability required per target. |
| Philips Hue | Main / Core | Native · bridge API | Cover colours / ambient; Main additionally supports module lighting effects. | Pair bridge and explicitly assign Hue room/zone. Room Ambient on supported devices; no HA required. |
| PrusaLink | Main / Core | Native · local API | Print status, model preview and supported direct actions. | Configure printer address and credentials. Confirm critical actions; HA status is an alternative, not a direct control path. |
| RTSP / FFmpeg | Main / Core | Direct · optional | Camera snapshot in Print Monitor. | Configure printer camera; FFmpeg required on master. No live video guarantee. |
| MusicBrainz / Cover Art Archive / TheAudioDB | Main / Core | Direct · optional | Supplemental radio album artwork lookup on exact matches. | Enable artwork lookup; depends on metadata and matches. Station logo fallback. |
| Weather / ventilation | Main / Core | Via HA entities | Android weather header; Main additionally weather/ventilation display. | Assign eligible weather and sensor entities; no standalone weather provider on this path. |
| NINA / Team Tracker / public transport | Main | Via HA entities | E-Ink alerts, football and departures. | Configure the respective service in HA, select eligible entities in the display module. No direct catalogue or warning APIs. |
| MeshCore | Main | Direct optional radio integration | Messages and display/notification rules. | Requires suitable hardware and module configuration; not released in Core. |

## Amazon Music – use cases

### Echo with built-in or connected speakers

Set up optional Alexa in CURNT; assign the Echo to a logical speaker. Request Amazon Music using a phrase in the Alexa web panel. Android and Presto can request basic playback controls. Experimental: real Amazon sign-in and Echo playback were not verified in release tests.

### Spotify on Echo

Link Spotify in the Alexa app, authorize the CURNT Spotify Web API and assign a controllable Spotify Connect target. No AlexaPy, Home Assistant or Music Assistant required. Spotify Premium for API playback controls.

### Amazon Music on Raumfeld via Echo

Connect an Echo with suitable audio output (model dependent, e.g. line-out or Bluetooth) to a compatible Raumfeld input. Start playback on Echo and manually select the input on Raumfeld. Suitable Raumfeld devices can distribute line-in via multiroom. CURNT can control the separate connections; automatic input switching, coordinated playback routing and the multiroom bridge are NOT implemented or tested. Assigning both connections does not replace the physical connection.

### Sign-in and limitations

Install the optional Alexa module on the master: sudo bash /opt/curnt/scripts/install_alexa.sh. On your own computer, open an SSH tunnel: ssh -N -L 8081:127.0.0.1:8080 SSH_USER@MASTER_IP (adjust user, address and CURNT port). Open http://127.0.0.1:8081 in your browser, sign in to CURNT, choose Amazon Alexa, then sign in at Amazon and copy the redirect URL once. No cookie extraction, no password in CURNT, no public port forwarding. Fully automatic redirection is outstanding. No Alexa cloud requests when unconfigured or disabled. DLNA/UPnP does not expose the Amazon Music catalogue; no native catalogue search, library or DRM stream forwarding. Official API access is phase 3 and is monitored.

Details: [Alexa experimental setup](RC35_ALEXA_EXPERIMENTAL.md).
