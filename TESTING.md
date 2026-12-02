# Testing Core

From the extracted Core archive (with the required Python dependencies installed):

```bash
PYTHONPATH=. python3 scripts/check_core_http.py
PYTHONPATH=. python3 scripts/check_tufty_tls.py
PYTHONPATH=. python3 scripts/check_tufty_tls_lifecycle.py
PYTHONPATH=. python3 scripts/check_master_update_contract.py
python3 scripts/check_release_identity.py .
python3 scripts/check_rc8_release_preflight.py .
```

HTTP/HTTPS tests use isolated temporary configuration, real local TLS connections and simulated providers. A physical Badgeware 3.1.1 test during development of 0.7.3 confirmed successful connections using the correct CA and certificate name and rejection of both a foreign CA and an incorrect certificate name. The coloured splash screens and faster Room Control response were also confirmed on the Tufty. Test again on your own hardware when appropriate. They check setup, device tokens, selected API paths and backup/restore. They do not prove compatibility with every physical remote, speaker, printer, operating system or provider. Before relying on an installation, test English/German screens, all app controls, NFC with actual tags, timers and audio output, and a real upgrade/backup. Native Spotify library and playback availability depend on account and service restrictions. Test direct printer actions only when safe.

Developer-only music tracing is off in stable builds. For targeted diagnosis, use the existing diagnostic candidate or explicitly enable `_MUSIC_DIAG` in Music Remote and `CURNT_MUSIC_DIAG=1` in the master web service environment. The intermittent delayed acknowledgement/status issue has not been conclusively isolated.
