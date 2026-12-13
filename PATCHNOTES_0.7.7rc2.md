# CURNT 0.7.7rc2

Release candidate — not part of the published stable release history.

- Temporarily suspend MeshCore integration, including runtime, module evaluation and configuration routes. Preserve existing message data and module settings for later review.
- Decouple routine lighting reconciliation from HA state listeners; coalesce pending work while retaining wake, warning and control events. Avoid redundant remote target selection and presentation evaluation.
- Reuse bounded Spotify artwork palette results; do not load artwork for the text-only CURNT display.
- Restrict optional hourly forecast retrieval to relevant presentations and refresh the cache asynchronously instead of waiting for HA network requests during rendering.
- Retain rc1 ambient crossfades and chromatic palette weighting, independent of E-INK refresh timing.

Node refresh gates, transport protocol, hardware timing and power limits remain unchanged. No Tufty app or ESP firmware changes.
