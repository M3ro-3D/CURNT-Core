# CURNT 0.7.7rc16 (release candidate)

- Full: Hue connection stays on Master → System. Spotify and compatible custom modules configure their own Hue outputs per stationary CURNT. The accepted focus module in CURNT Mode controls Hue; Overview does not assign a single owner. No separate lighting priority.
- Same-device module handoff with the same lamp selection and on-policy preserves the original light snapshot and updates the existing scene. Different lamp sets may require scene recreation. Existing manual-override protection and connectivity backoff remain.
- Module SDK API 2: optional independent `[hue]` / `[hue.state]` solid-colour effect with release fallback; no direct access to bridge credentials.
- Legacy Hue rooms migrate only for unambiguous exact music source matches; other room settings are retained for review. Core retains its headless Spotify ambient configuration under Content. No Tufty firmware update.
- Preserves Presto device registration and icon preparation. Presto hardware client is not yet available.
