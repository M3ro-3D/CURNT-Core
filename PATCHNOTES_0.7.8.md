# CURNT 0.7.8

- Tufty: regenerated Sora Medium and corrected USB installation path with unchanged OTA protocol.
- Automatic device update provisioning; Tufty OTA with USB or verified battery above 50%.
- Presto: Room tiles with direct switches and horizontal paging, independent room selectors and timer audio output, improved Music controls.
- Presto: return to home after confirmed inactivity; native Full-Cover ambient lighting. More compact web UI and device-specific help.
- Raumfeld: distinguish active playback from paused sessions and rediscover stale renderer addresses.

## Compatibility and known limitations

- Tufty: the new font was tested on hardware in four sizes and with German umlauts, ß and the degree symbol. Both USB and OTA install it at `/system/assets/fonts/CURNT-Sora-Medium.af`. No automatic deletion of existing files.
- Tufty OTA requires Bootstrap 2 and the tested Badgeware build `bw-1.29.0-gc` dated 2026-09-23. Existing Bootstrap 2 installations can update the application payload; the revised rc9/0.7.8 bootstrap must be copied via USB once to enable battery-powered updates. Preserve the boot hook and device configuration. Battery-powered OTA and power-loss recovery are not hardware-verified.
- Presto native ambient lighting uses firmware-controlled brightness; 0% disables it. Physical acceptance of the new Room tiles, touch latency and automatic idle return is incomplete. The Presto font is unchanged from 0.7.7.
- Raumfeld integrated grouping and failure recovery still require full hardware acceptance. No automatic return to SingleRoom; on failure playback may remain paused.
