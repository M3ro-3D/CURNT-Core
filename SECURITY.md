# Security

CURNT is intended for trusted local networks. The web interface and Tufty API use HTTP; credentials and access tokens are not protected against an observer on the LAN by TLS. Do not expose port 8080 directly to the Internet. Use a trusted network and restrict access at the network level. Do not use shared or untrusted Wi-Fi. If you require remote access, use a separately secured access solution.

Each Tufty should have its own access token. Keep `curnt_shared_config.py`, `secrets.py`, Home Assistant tokens, Spotify credentials, printer credentials, GitHub tokens and backups private. Never publish `/opt/curnt/private`, configuration, logs, caches or actual device data. Remove/re-add a compromised Tufty to revoke its old token. Secure the master OS, apply updates, and use strong credentials. A local HTTP setup does not guarantee confidentiality or security against all attacks. Provider services have independent security boundaries.

Before sharing source, stage a clean Core release archive, inspect the files and Git history for secrets, and publish only that snapshot. Do not publish the installed runtime directory. Report issues without credentials or personal data. This software has not undergone an independent security audit.
