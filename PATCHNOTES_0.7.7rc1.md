# CURNT 0.7.7rc1

Release candidate — not part of the published stable release history.

## Full / E-INK

- Spotify ambient lighting retains the last complete artwork palette across the estimated track end and incomplete artwork/timeline updates. The next valid palette crossfades locally over five seconds; the independent white progress segment continues to represent the active track.
- Actual playback stop releases the Spotify lighting owner. If no other lighting owner is active, the strip fades out. Night, temporary effects, explicit lighting ownership, segment mapping and current limiting are unchanged.
- Artwork colour selection prioritizes meaningful chromatic accents over pale, weakly saturated backgrounds; subtle saturation enhancement retains the artwork hue. Genuinely monochrome artwork stays monochrome.

Core and Tufty: no functional changes in this candidate. Older Raspberry lighting nodes can accept the existing timed-progress command without its new optional crossfade parameter; they require the updated Full runtime for the smooth transition. No ESP firmware change.
