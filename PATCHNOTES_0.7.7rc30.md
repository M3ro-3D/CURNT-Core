# CURNT 0.7.7rc30

- Optional central Raumfeld Multiroom recognition: exact comma-separated speaker names, existing room assignments, actual group target for commands. Default off. Hue, Spotify module and Music Remote use the shared matching rules.
- Presto: remove the previous startup frame sequence; small native logo effect and one final menu draw. Old installed assets are not deleted by OTA.
- Orbital: increase spacing from inner circle and improve house icon geometry. Room: redistribute status and device cards vertically.
- Music selection: immediate pending playback feedback; wait for fresh playback confirmation, report timeout after 35 seconds, retain library cache. Confirmation uses available playback state rather than a guaranteed playlist identity.
- Preserve Tufty files, Presto volume behavior, timer behavior, firmware and OTA bootstrap. Live provider and device timing tests remain outstanding.
- Presto room selection: tap a room name in the header when multiple rooms are allowed. The previous fixed room is the default after a restart. Manual selection is local to the current session, retained across app switches and standby; the master validates permitted rooms and optional per-room Spotify targets. The existing timer output configuration and printer selection are unchanged. Room access is not widened automatically.
