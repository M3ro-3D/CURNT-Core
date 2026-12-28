# Testing Core

From the extracted Core archive (with the required Python dependencies installed):

```bash
PYTHONPATH=. python3 scripts/check_core_http.py
PYTHONPATH=. python3 scripts/check_tufty_tls.py
PYTHONPATH=. python3 scripts/check_tufty_tls_lifecycle.py
PYTHONPATH=. python3 scripts/check_master_update_contract.py
PYTHONPATH=. python3 scripts/check_master_update_lifecycle.py
python3 scripts/check_release_identity.py .
python3 scripts/check_rc8_release_preflight.py .
```

HTTP/HTTPS tests use isolated temporary configuration, real local TLS connections and simulated providers. A physical Badgeware 3.1.1 test during development of 0.7.3 confirmed successful connections using the correct CA and certificate name and rejection of both a foreign CA and an incorrect certificate name. The coloured splash screens and faster Room Control response were also confirmed on the Tufty. Test again on your own hardware when appropriate. They check setup, device tokens, selected API paths and backup/restore. They do not prove compatibility with every physical remote, speaker, printer, operating system or provider. Before relying on an installation, test English/German screens, all app controls, NFC with actual tags, timers and audio output, and a real upgrade/backup. Native Spotify library and playback availability depend on account and service restrictions. Test direct printer actions only when safe.

Developer-only music tracing is off in stable builds. For targeted diagnosis, use the existing diagnostic candidate or explicitly enable `_MUSIC_DIAG` in Music Remote and `CURNT_MUSIC_DIAG=1` in the master web service environment. The intermittent delayed acknowledgement/status issue has not been conclusively isolated.

## 0.8.1 stable release preparation

85 selected Python regression tests passed (including isolated local HTTP requests, account/room scope, listening features, SILK configuration and simulated native display geometry). Both JavaScript DOM/feedback contract tests passed; the main Python trees and remote JS were syntax-checked. Both native device ZIPs were checked for integrity, release identity and absence of separately provisioned credentials. Physical Presto/Tufty rendering and OTA, actual master installation, live provider playback and Android SDK compilation were not performed during this final packaging pass. Some older pytest-based tests are not executable in this environment because pytest is unavailable. The private Android source package is not part of this public release.

## 0.8.2 stable release preparation

The final stable package is based on the rc21 Master/Tufty/Presto implementation. Native Raumfeld has real-world testing history; **all other multiroom systems are UNTESTED on physical hardware**, regardless of simulated results. No physical speaker, IR, device OTA or Android SDK/Gradle test was available during final packaging. The Android source package is private. See the release notes for test scope.

270 automated Python unittest cases passed; 24 additional modules blocked by missing pytest/BeautifulSoup. Global search DOM tests passed for German/English Core/Main. Tufty/Presto public archives and OTA parsers verified. Private Android Java syntax and JVM helper tests passed, not an APK build. Browser render acceptance remains open.

The isolated Core HTTP acceptance script could not run because websocket-client is not installed in the packaging environment. This is separate from the successful isolated HTTP tests within the unittest suite.

## 0.8.3 stable release preparation

Prepared from the final rc38 code with synchronized stable device versions. The host checks exercise actual production drawing functions with a desktop display adapter, not the physical LCD. Targeted coverage includes RACK/VELVET geometry, full-cover/player, timer and print local/full paint parity; bundled-versus-uploaded Presto update selection; and remote UI contracts. See the latest release notes. The native Android source is private; no APK or public Android source is shipped. CURNT.AV remains experimental, as does unverified device support. Physical display acceptance, live providers, IR hardware and full Android SDK build are not represented by these host tests.

Final host checks: 64 selected Python unittest cases, five targeted OTA regression functions, 11 master-update contract tests, Presto render and full-cover checks, Web Remote theme DOM/sleep control contracts, and JavaScript syntax checks passed. Browser visual acceptance could not run because the Chromium executable was unavailable.

The extracted Core HTTP acceptance check could not start because the local test environment lacks the websocket-client dependency. Core release identity verification passed. This does not replace a real master installation test.

## 0.8.3ht1 master updater

The targeted offline lifecycle tests exercise the real HTTP POST/status/return routes with isolated credentials, as well as successful, current and failed update worker paths with a simulated installer and systemd. The update page script is syntax-checked and its state transitions and return are exercised with mocked network responses. Physical host reboot, actual GitHub download and installation require a real master; this packaging check does not claim to perform them.
