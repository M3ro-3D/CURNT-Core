# Known limitations

- The first press may wake a sleeping Tufty without sending a command.
- Passive NFC scanning is periodic; removing and replacing a tag between samples can be missed.
- Provider capabilities vary. Spotify podcast playback and speaker restoration after an audio alert may not work on every target. Home Assistant printer mode is read-only.
- The complete Hub package is intended for the four-app cycle; a subset of enabled apps can be launched individually.
- Long operating system boot times can originate in cloud-init or network services; CURNT does not disable these automatically.
- A real hardware and provider test is required after updates. See [TESTING.md](TESTING.md).

- Tufty application OTA and Raumfeld group control remain experimental. See [0.7.7 release notes](PATCHNOTES_0.7.7.md) for hardware verification limits.

## Audio and multiroom compatibility (0.8.1)

The native Teufel Raumfeld adapter stays independent of Home Assistant. The existing Spotify Connect and timer paths are unchanged. Radio and Sportschau/ARD Sounds can also use Home Assistant's discovered media players. A reported feature is not a hardware compatibility guarantee.

| System | Radio / ARD MP3 | Dynamic radio join / leave | Status |
|---|---|---|---|
| Teufel Raumfeld | Native | Native | Existing adapter; radio group operations and ARD live audio still need device tests |
| Sonos / IKEA SYMFONISK | HA candidate | HA candidate | New paths tested with simulated HA, not physical hardware |
| Denon / Marantz HEOS | HA candidate | HA candidate | Same integration only; physical test pending |
| WiiM / LinkPlay | HA candidate | HA candidate | Same integration only; physical test pending |
| Yamaha MusicCast / BluOS | HA candidate | HA candidate | Only if the integration reports grouping and consistent membership; physical test pending |
| Music Assistant | HA candidate | HA candidate | Optional HA integration; provider support varies, physical test pending |
| Google Cast / Nest | HA candidate | No dynamic join in CURNT | Existing HA group may be selected as one output |
| AirPlay / HomePod | Only through an already configured compatible HA output | No native AirPlay grouping | Not validated |
| Alexa / Echo | Not validated | Not implemented | No native Alexa skill or cloud adapter |
| DLNA / UPnP / Snapcast | HA candidate if a compatible media player exists | No generic dynamic group implementation | Not validated |

- Play, pause/stop and volume depend on the actual HA features and stream format. A device may accept a service call but fail to play the stream. Exact media identity is required for confirmation, status and control; integrations that rewrite or omit stream IDs may not work. HTTPS MP3 is the ARD format in this release; HLS is not implemented.
- Takeover between HA outputs starts the selected stream on an idle standalone target and confirms it before stopping the original standalone source. No native-to-HA handoff yet. An unknown or changed source is never stopped automatically.
- Grouping uses `media_player.join` / `unjoin` only when both targets are identified as the same supported HA integration and expose the grouping feature and verifiable membership. No arbitrary cross-brand sync and no second independent stream as a substitute. The group leader cannot be detached through this adapter. An unconfirmed group change is not automatically repeated or rolled back. Existing group members that do not report the same stream identity may not be controllable.
- A new ARD report must have a fresh catalogue entry and valid broadcast window. HA recognition is bound to the CURNT-started report ID and stream, not just a reusable URL. Starting a new report from a group member rather than its leader is not supported.
- Dynamic Spotify groups are still Raumfeld-specific. Spotify library and Connect transfer remain as before; no new native Sonos, Cast, AirPlay or Alexa adapter. TuneIn is still native Raumfeld. Timer announcements/restoration depend on the existing output capabilities.
- Run a fresh HA speaker scan after changes to HA integrations. If integration identity cannot be retrieved with the configured HA token, direct audio remains available but dynamic grouping is hidden. No additional continuous HA requests.
- The new HA stream/group operations have automated simulated tests only. Report hardware model, HA integration/version, firmware, expected operation and redacted entity-state attributes (`supported_features`, `group_members`, `media_content_id`) when filing an issue. Do not share access tokens or private configuration.

References: [HA media player](https://www.home-assistant.io/integrations/media_player/), [HEOS grouping](https://www.home-assistant.io/integrations/heos/), [LinkPlay](https://www.home-assistant.io/integrations/linkplay/), [Sonos](https://www.home-assistant.io/integrations/sonos/).

### Music Assistant (experimental)

- A separately installed, token-authenticated Music Assistant server with the HTTP `/api` interface is required. The adapter has only been tested against simulated responses; no actual server/provider/player compatibility has been verified.
- Only uniquely named, available, independent players with their own queue are eligible. Group members, group controllers, and external sources are intentionally excluded. Queue transfer and group join/leave are not implemented.
- Music Remote can browse up to the first 500 library items per supported category (playlists, artists, albums, tracks). Podcasts, provider-specific browsing, recently-played sorting, artwork and artwork-based ambient lighting are not supported.
- NFC remembers the selected player only. Automatic playback transfer and removal pause are not supported. Changing the selected player does not move the playback.
- The new per-device source is exclusive in this release; Radio Browser, TuneIn and ARD Sounds remain available through the existing native/HA modes, not through the direct MA mode. Direct MA timer output and E-Ink rendering are not implemented. Existing native Spotify and Raumfeld modes remain unchanged.
- Music service subscriptions, provider authentication, and player compatibility are managed in Music Assistant. No provider-specific compatibility is claimed by CURNT.

## Experimental native DLNA / Frontier Silicon

In Integrations → Audio & music → Audio outputs & speakers, select **Discover DLNA**. The separate opt-in scan registers local MediaRenderers (not the native Raumfeld family); choose a unique saved name as the music target for Presto or an NFC tag. Radio Browser favourites and ARD live audio use direct URL playback, no audio proxy or HA required. The source must be enabled. Stop and volume depend on reported/verified state; no success is claimed before the expected stream is observed playing. Remove DLNA results to disable this path. Existing Raumfeld and HA names take priority; rename ambiguous devices or use a different backend. Discovery requires IPv4 and SSDP multicast in the local network; rescan after an IP change.

This path was tested with simulated renderers, not sonoro hardware. MP3/HTTPS compatibility, live title/artist, playback restoration, generic DLNA timer chimes, handoff, grouping, and Music Assistant interoperability are not verified or not implemented. Only CURNT-started streams are identified. The Frontier Silicon probe (`python3 curnt/services/dlna_audio.py --ip DEVICE_IP --fsapi`) reads the local FSAPI nodes and UPnP services without creating a session, changing sources, volume, groups, or playing anything. Enter the network PIN locally (never publish it). Devices requiring a session may return an error; source/preset/group commands are not implemented. Do not infer native multiroom support from the UNDOK label alone.

## 0.8.1 SILK
- Playback confirmation depends on provider/network response; a pending indicator is not evidence that sound is already playing.
- Web Remote's HTTP connection is intended for a trusted LAN only; never expose it publicly. See the [0.8.1 guide](CURNT_0.8.1_GUIDE.md).
- Spotify sleep timer at album/episode end is best effort. Ambiguous or stale state cannot safely confirm completion, and unsupported targets are not controlled.
- The private native Android app is not publicly released. Its setup controls remain in the master.
- Intermittent master failures have not been conclusively isolated. This release does not claim that those failures or all real-world latency issues are resolved.
