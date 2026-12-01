# CURNT 0.7.3 — Stable

## Changes since public release 0.7.1

- **Verified HTTPS device API:** all Tufty apps use port 8443, an installation-specific CA, mandatory certificate and name verification, and individual device tokens. No HTTP fallback. Browser UI and speaker chime streams remain HTTP on port 8080. Trusted LAN only.
- Automatic server certificate renewal and live TLS context reload. Backups include the TLS identity and private keys; protect them. The CA is never silently replaced.
- Optional centrally configurable NFC dock retention (1–1440 minutes, disabled by default), shared across apps in the Hub. New tags replace retained assignments; app switching and standby do not extend expiry. Manual selection takes precedence; no automatic Spotify takeover from retained assignments.
- App-specific startup colours: green, blue, orange and dark red; four vertical stripes for the Hub. Original logos preserved. Red C on the Timer icon.
- Room Control checks confirmed Home Assistant state more frequently after a command, without optimistic states or repeat commands.
- Project story, installation, user guide and security documentation updated.

## Upgrade from 0.7.1 or 0.7.2

Back up the master. Install the matching server archive and update all Tufty apps/shared files. Download a new device-specific `curnt_shared_config.py` from the master, preserving `secrets.py`. TCP 8443 must be reachable on the trusted LAN; the Tufty clock must be correct. Older HTTP-only clients cannot connect to the new device API. Do not overwrite an existing device configuration with the blank template in the ZIP. Existing 0.7.3rc1–rc4 HTTPS configurations can be retained.

## Validation and limitations

On Badgeware 3.1.1, the developer's physical Tufty accepted the correct CA and certificate name and rejected a foreign CA and incorrect name. Coloured splash screens and faster Room Control response were confirmed in use. Certificate lifecycle and backup/restore have isolated automated checks; test recovery on your own installation. No independent security audit. CA expiry requires explicit re-provisioning. See SECURITY.md and TESTING.md in Core.
