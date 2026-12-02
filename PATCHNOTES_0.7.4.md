# CURNT 0.7.4 — Dock transition fix

- Music Remote no longer offers manual takeover while its own acknowledged automatic NFC dock transfer is awaiting confirmation. A neutral room-switching view is displayed until the target is confirmed or the existing seven-second command follow-up window ends. No extra playback commands or provider requests are introduced.
- Actual foreign playback remains eligible for manual takeover, including after an unconfirmed transfer. NFC retention, dock policies, HTTPS and existing configurations are unchanged.

## Upgrade

From 0.7.3, the Tufty Music Remote app alone can be updated; keep your device-specific shared configuration and secrets.py. Install the matching server release to obtain the updated app via the web interface. When upgrading from 0.7.2 or earlier, follow the HTTPS migration in [INSTALLATION.md](INSTALLATION.md).

Hardware verification of the new transition on a physical Tufty is pending.
