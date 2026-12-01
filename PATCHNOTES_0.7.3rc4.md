# CURNT 0.7.3rc4

- Timer icon: red C, unchanged remaining artwork.
- Automatic server certificate renewal at startup and hourly, with live TLS context reload. Existing CA remains unchanged.
- Backup and restore of the validated installation TLS identity. Older backups preserve the existing CA. Backup ZIP contains private keys; keep it private.
- CA expiration still requires explicit re-provisioning; no silent trust-anchor rollover.
- Badgeware 3.1.1 hardware test for rc3 confirmed correct CA and name accepted, wrong CN and foreign CA rejected.
