# CURNT 0.7.9 — Stable

2026-12-15

## Changes since 0.7.8hf1

- Internet radio with Radio Browser and optional native Raumfeld/TuneIn favourites; global station list and compatible Raumfeld or HA media player output. Spotify remains the default.
- Optional album artwork lookup with two providers, station-logo fallback and bounded retries; room-based Music entities.
- Presto: faster radio metadata, improved playback confirmation and source-aware live label.
- Web interface: grouped integrations with status, compact lists, neutral surface hierarchy and smaller action buttons.
- Manual additional Spotify playlist entries; improved transient empty-list handling.

## Installation and limitations

Update the Master, then update Presto and Tufty using the existing OTA workflow (or USB). Existing configuration is retained. Radio Browser requires a compatible output; song metadata and logos depend on the stream and player. Optional artwork lookup sends artist/title to external providers. TheAudioDB uses its documented free development access; verify the terms before public distribution: https://www.theaudiodb.com/docs_terms_of_use.php. Artwork availability and third-party rights vary. No additional audio stream or background service.
