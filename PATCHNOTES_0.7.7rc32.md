# CURNT 0.7.7rc32 — experimental Tufty application OTA

- Per-device bundled Tufty OTA using existing authenticated HTTPS endpoint, explicit approval, 16 KiB chunks, SHA-256 validation, USB power, timer gate and recovery journal.
- Stable Tufty updater and early launcher hook must be installed via USB once. No firmware or credentials are updated. Existing Presto updater remains independent.
- Raumfeld Spotify group mutation is still unverified. A read-only diagnostic and tested orchestration work are provided; no live grouping action is advertised.
