# CURNT 0.7.5rc1 — Music dock diagnostics

Diagnostic candidate based on 0.7.4; not a stable release. No change to playback, NFC detection, retries, TLS verification, timeouts, or polling intervals.

- Master journal (`curnt-config.service`): `MUSIC_DIAG` traces request receipt, NFC mapping/transfer plan, provider response and timing, selected target, actual source, playback state and response write. Request IDs correlate with Tufty output. The HA select-source HTTP response is an acknowledgement, not proof of actual playback.
- Music Remote: `MUSIC_DIAG` serial output includes NFC observations, command result and status samples. The next successful state request also carries the previous command's locally observed acknowledgement outcome and elapsed time (no extra requests). A missing report is not evidence that the device rejected the command.
- Logs omit credentials, music titles and full NFC UIDs. Room/source names are local diagnostic information. Review logs before sharing.
- Existing HTTPS shared configuration and `secrets.py` remain valid. Update master and Music Remote (or entire Hub).

Collect live traces with `sudo journalctl -u curnt-config.service -f -o short-precise | grep --line-buffered MUSIC_DIAG`. Note the time of each physical dock change and when playback and the screen change. Logs cannot prove audible playback; compare with the observed speaker.
