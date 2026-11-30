# Testing Core

From the extracted Core archive (with the required Python dependencies installed):

```bash
PYTHONPATH=. python3 scripts/check_core_http.py
python3 scripts/check_release_identity.py .
python3 scripts/check_rc8_release_preflight.py .
```

HTTP tests use isolated temporary configuration and simulated providers. They check setup, device tokens, selected API paths and backup/restore. They do not prove compatibility with every physical remote, speaker, printer, operating system or provider. Before relying on an installation, test English/German screens, all app controls, NFC with actual tags, timers and audio output, and a real upgrade/backup. Native Spotify library and playback availability depend on account and service restrictions. Test direct printer actions only when safe.
