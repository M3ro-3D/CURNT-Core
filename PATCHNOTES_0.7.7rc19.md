# CURNT 0.7.7rc19 — Presto OTA test
- Presto: opt-in HTTPS application update via device page; pinned manifest, SHA-256, streaming, staged files, boot trial and rollback before UI confirmation.
- Presto: connect WLAN at startup, retry on disconnect; menu status and update progress. Temporarily static splash; UI layout otherwise unchanged.
- No firmware updates, no credential changes, no Tufty/Satellite updater changes. First OTA bootloader and TLS transport installed via USB; both protected from OTA.
- Trial checks UI initialization and one touch poll, not full functional health. Manual reset required for a hung trial. Power-loss resilience on the actual device not verified. Menu polling uses synchronous TLS, so it may block on network errors. No auto update without a web request.
