# CURNT 0.7.5rc3 — Optional Tufty deep sleep

Release candidate, not stable.

- Per-device automatic deep sleep, disabled by default; configurable 1–1440 minutes.
- USB power, button use, new NFC tags, active music/timers/alarms/print jobs and unknown activity prevent sleep or reset the inactivity timer.
- Authenticated read-only power status; periodic checks only when enabled. Display standby still works, with brief Wi-Fi reconnects for power checks when enabled.
- Native Badgeware sleep; front-button wake. Optional boot hook restores the last app without replacing existing main.py.
- Release notes preview contains software changes only. Retains persistent language and music diagnostics.
