# CURNT 0.7.7rc18 — Presto UI / Animation validation

- Native 480×480 PicoVector UI using the existing Sora asset, app-specific original logos, radial menu, smooth touch ring and partial ring updates.
- Separate Music text/volume, Room device, Print progress and Timer views; edge-swipe navigation; only read access and explicitly labeled local previews. Existing TLS and device authentication unchanged.
- Approved one-way 25-frame animation packaged as DEFLATE-compressed RGB565; runtime byte-order check, per-stage timing, static end-logo fallback. No skipped frames; actual duration/framerate to be measured on Presto.
- No changes to Tufty firmware, Node protocol, Hue behavior or existing master APIs. New Presto package can also be installed against rc17. Hardware UI and frame timings unverified.
