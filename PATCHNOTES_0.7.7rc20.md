# CURNT 0.7.7rc20 – Presto UI refinement (RC)

- Presto: distinct function icons in the radial hub; original CURNT logos retained in the header.
- Sora metrics validation, centred text, higher-quality antialiasing at rest; fast mode during dragging. Arc coordinates retain subpixel precision when supported, with a compatibility fallback.
- Darker inactive arcs, adjusted header and footer, clearer empty states; no simulated brightness/volume shown as live data.
- Automatic read-only refresh on app entry and every 10–15 seconds while idle and online. Local previews are not overwritten by background reads. Manual refresh exits preview.
- The rc19 OTA bootstrap, TLS transport, wire manifest and rollback are unchanged. Master accepts independently versioned Presto ZIPs via the device page, stores them in private state, validates paths, sizes, Python syntax, version and bootstrap compatibility, and requires separate update approval. Packages are shared across Presto devices and cannot be replaced during pending updates. The static splash remains until measured animation performance can be resolved. Tufty OTA remains disabled.
- Network requests are still synchronous; UI rendering and actual display quality require hardware confirmation. Cover, active control, camera and ambient-light functionality are not part of this test.
