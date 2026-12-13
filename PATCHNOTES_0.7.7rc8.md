# CURNT 0.7.7rc8

- Main: local TTP223 input now executes direct per-button module bindings (departures, music, weather, printer and football) for all configured gestures, using the existing 60-second temporary-view lifecycle.
- Explicit module bindings and explicit no-action bindings take precedence over the old left/right fallback. The fallback remains available for legacy context actions. Remote left/right inputs also no longer replace explicit module/no-action mappings with legacy assignments.
- Existing WLAN QR, temporary lighting, notification acknowledgement, night feedback and panel safety gates are retained. The rc7 motion-lighting fix is included.
- Core functionality and Tufty firmware unchanged; the existing rc6 Tufty package remains compatible.
