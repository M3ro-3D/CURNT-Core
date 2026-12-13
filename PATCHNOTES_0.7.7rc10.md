# CURNT 0.7.7rc10

- CURNT Mode: night entry/exit requests a current frame independently of module cadence; normal panel safety limits remain in force. Remote desired presentation follows the same boundary.
- Daily maintenance uses the actual weekday/weekend night end, retains the existing enable switch and does not consume a failed reboot request. Core midnight maintenance unchanged.
- Weather fingerprints align rounded temperature values with the displayed precision; forecast/ventilation decisions retain raw inputs.
- Identical panel bitmaps remain suppressed; physical refresh logs report changed pixels and bounding box, and local render logs include reason. Exact-boundary refresh gate no longer schedules the already-consumed slot.
- No Tufty changes.
