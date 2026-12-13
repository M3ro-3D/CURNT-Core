# CURNT 0.7.7rc3

Builds on 0.7.7rc2, retaining all performance fixes and the MeshCore suspension.

- Main / E-Paper: per-device optional gentle cover colour motion in the Music module, default off. Effective only for Spotify presentation in CURNT mode on addressable WS2812/SK6812 lighting.
- Existing cover colours are slowly interpolated by up to 10% in 28–40-second cycles; single-colour artwork dims by up to 4%. Mirrored frame mapping and the near-white cap are retained. The white progress segment is not animated by this effect.
- Motion is calculated locally in the existing timed-progress loop, with at most four scheduled updates per second outside the existing track transition. No animation traffic, E-Paper refresh, or new service. The final frame remains latched at track end pending new metadata.
- Node-owned brightness, current limiter and lighting priority remain authoritative. Existing five-second crossfade retained. Core and Tufty have no new user-facing functionality.
- Hardware visual acceptance pending. Nine new tests cover motion bounds, white cap, progress, stop, transport, configuration, local/remote gating and bilingual web option. A historical Tufty AST fixture lacks `sync_retained_music` (unchanged Tufty code).
