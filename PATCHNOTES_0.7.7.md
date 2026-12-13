# CURNT 0.7.7

- Presto: touch remote with Music, Room, Print and Timer, orbital menu, refined layouts and Full-Cover by default; saved layouts are preserved.
- Music Remote: optional Raumfeld multiroom recognition and experimental join/leave playback on Tufty and Presto.
- Tufty: experimental Wi-Fi application updates after a one-time USB bootstrap; first complete OTA test successful.
- Hue Room Ambient with cover colours and more compact configuration; numerous UI, localization and usability improvements.

## Compatibility and known limitations

- Tufty OTA requires Bootstrap 2 and the tested Badgeware build `bw-1.29.0-gc` dated 2026-09-23. Install the bootstrap via USB once and retain the early boot hook. No firmware or credentials are updated. The first complete OTA update was confirmed on hardware in rc34; power-loss recovery is not hardware-verified.
- Presto uses the existing USB-installed OTA bootstrap and trusted HTTPS configuration. Existing selected player layouts remain unchanged.
- Raumfeld direct join/leave of an active Multiroom zone was confirmed on hardware via the native API. The integrated SingleRoom-to-Multiroom sequence and two-to-one leave still require hardware acceptance. No automatic return to SingleRoom; on failure playback may remain paused. Opt-in only.
- Presto physical UI and provider compatibility have not received complete regression coverage.

