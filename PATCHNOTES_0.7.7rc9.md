# CURNT 0.7.7rc9

- Main: local HA event lighting is reconciled independently of E-Paper rendering, Spotify artwork and remote lighting transport. When configured, the local baseline worker reads existing in-memory HA state every 500 ms without additional HA network requests. Local topology is refreshed every five seconds. Stable LED commands are deduplicated.
- Existing Overview refresh behaviour, CURNT Mode change-driven rendering, night schedule, manual baseline brightness, physical LED mapping and power limiting remain in place. Temporary and active presentation owners retain precedence, with night blackout authoritative. Local LED owner application is serialized with presentation transitions.
- Local addressable baseline hardware writes that fail are no longer cached as successfully applied; the next reconciliation retries. Logs report the configured sensor, state, night window, competing owner, HA availability and successful baseline changes.
- This motion-lighting path does not control HA household lights or publish a HA service command. Actual timing and the reported hallway-light issue require on-device verification.
- Core package version aligned; Core and Tufty functionality unchanged. Existing rc6 Tufty package remains compatible.
