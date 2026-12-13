# CURNT 0.7.7rc7

- Main: existing Home Assistant event lighting now also works in CURNT Mode, using the same per-display sensor, enable flag, baseline dimmer, LED pattern and physical limits as Overview.
- In CURNT Mode, a lighting-only sensor event does not request an E-Paper refresh, even if an event-based Overview refresh mode was previously saved. Independent module dependencies retain their own triggers.
- Event lighting remains off in the active night window; the existing global LED blackout and presentation-light priorities remain in force. Periodic baseline updates no longer replace active local timed-progress or custom presentation effects.
- FLOW: shared Home Assistant event configuration is available under Display → Layout → Configuration in both modes. Overview refresh controls remain Overview-only. Existing settings need no migration.
- Core and Tufty functionality unchanged; existing rc6 Tufty package remains compatible.
