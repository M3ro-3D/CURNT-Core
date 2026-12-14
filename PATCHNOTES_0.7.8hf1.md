# CURNT 0.7.8hf1 — Stable hotfix

2026-12-14

## Changes since 0.7.8

- Tufty Update: explicitly enable X2 anti-aliasing and use the same Sora/MonaSans fallback order as Music; restore German umlauts.
- Tufty Room: reserve vertical space for descenders in device labels, especially two-line cards; fit text inside its allocated row.
- Recognize stable `hf` release suffixes in Master and remote update version checks and public release history.
- No changes to the Sora file, Music UI, Presto UI, device credentials or OTA transaction protocol.

## Installation

Install the Master archive manually from 0.7.8; its previous GitHub update parser does not accept `hf` tags. Then replace the Tufty updater using the separate USB bootstrap ZIP and run CURNT UPDATE. The updater app is deliberately excluded from normal OTA. The initial Hub / device-specific web ZIP already includes it.

The font was hardware-tested in 0.7.8; the hotfix rendering changes still need hardware verification.
