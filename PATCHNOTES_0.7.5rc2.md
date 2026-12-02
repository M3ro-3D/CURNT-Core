# CURNT 0.7.5rc2 — Central Tufty language

Diagnostic candidate, not a stable release. Retains the music diagnostics from 0.7.5rc1.

- All four Tufty apps follow the current master web interface language via existing authenticated state/registry responses. English is used only before the first valid master setting. The last valid language is persisted locally and retained offline, across app switches, reboots and app updates. Invalid values do not change it.
- Existing shared config LANGUAGE entries are ignored; new downloads omit them. No new requests, no changes to TLS, NFC, or polling intervals. Update the master and all Tufty apps/shared UI; keep device-specific credentials and Wi-Fi secrets.
- Core documentation retains the five web interface screenshots and links to the Printables contest.
- User-defined names and external provider messages are not translated. Menus that suspend normal polling receive new language settings when their next normal status response arrives.
- Core Overview has a bilingual, bundled release notes section (last five published stable versions, starting at 0.7.5). This RC shows a clearly labelled preview, not a published release.
