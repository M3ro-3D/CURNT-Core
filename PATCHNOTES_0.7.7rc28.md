# 0.7.7rc28 – Presto

- Restore circular Orbital menu. Home tap is consumed until release; intentional home drag remains available. Empty menu space cannot reopen the previous application.
- Contextual header in all four apps; media lists and categories begin directly below the header. No outlined category cards; fixed footer; fast AA during list movement, best AA on release.
- Room overview uses two aligned sensor readings, quiet neutral device cards, device icons and clearer status values; device title moves to header in detail; thermometer digits use fixed cells and one decimal without C. Switch is a pill control.
- Music playback controls float without frames; primary play/pause stays prominent; outline speaker and curved waves; existing touch regions and local player feedback retained. Full-cover logo drawn from transparent vector paths. Existing cover caching and volume-command logic unchanged.
- Startup: 17 pre-rendered morph and hub-transition frames, 11 pre-rendered round-menu frames per enable mask. Baseline JPEG playback via native decoder, packed RAM path and direct-file fallback for all-enabled launcher; fallback legacy morph/live reveal when native JPEG is unavailable or mask-specific packed decoding fails. No firmware or bootstrap change. Sequential frames, full updates and timing logs; physical speed remains unverified.
- Print action labels localized; print and timer headers contextual. No Tufty changes.
- Tests: desktop drawing adapter (approximate Sora metrics), actual touch-loop simulation, 16 animation mask playback simulations, existing volume/player behavior, OTA parse. Hardware acceptance remains open.
