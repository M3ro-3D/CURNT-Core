# CURNT 0.7.5

- Central Tufty language selection follows the master; English is used only before the first valid setting. The last valid language persists across app switches, offline operation and restarts.
- Optional automatic deep sleep after configurable inactivity (1–1440 minutes, disabled by default, experimental). USB power, active playback, active timers or alarms, running/paused prints and unknown activity prevent sleep. Front-button wake; NFC and network events cannot wake a sleeping device. The optional boot hook resumes the last app.
- Music Remote suppresses the premature takeover menu during its own automatic NFC dock transfer (includes the 0.7.4 correction).
- Core Overview displays the latest five stable releases in the selected web interface language, starting with 0.7.5.
