# Third-party software and assets — CURNT Core

The CURNT project license applies to CURNT's own work, not to independent third-party material. The following licenses remain in effect. External dependencies are installed through their normal package managers; their license texts and transitive dependencies remain available in installed package metadata or `/usr/share/doc/`. CURNT does not include their package binaries in its source archive.

| Component | Use | License / upstream |
| --- | --- | --- |
| Pillow | Image handling | [MIT-CMU](https://github.com/python-pillow/Pillow/blob/main/LICENSE) |
| CairoSVG | SVG rendering | [LGPL-3.0-or-later](https://github.com/Kozea/CairoSVG/blob/main/LICENSE) |
| websocket-client | Home Assistant connection | [Apache-2.0](https://github.com/websocket-client/websocket-client) |
| qrcode | QR code generation | [BSD-3-Clause](https://github.com/lincolnloop/python-qrcode) |
| cryptography | Security helpers | [Apache-2.0 OR BSD-3-Clause](https://github.com/pyca/cryptography) |
| tomli | TOML on older Python | [MIT](https://github.com/hukkin/tomli) |
| FFmpeg | Optional camera snapshots | [LGPL/GPL according to installed build](https://ffmpeg.org/legal.html) (external Debian package) |
| Sora | Web typography and converted Tufty font | [SIL OFL 1.1](https://github.com/sora-xor/sora-font/blob/master/OFL.txt); see `tufty_badgeware/licenses/Sora-OFL.txt` |
| Lucide | Bundled battery SVG | [ISC / Feather-derived icons MIT](https://github.com/lucide-icons/lucide/blob/main/LICENSE), see `assets/icons/lucide/LICENSE` |
| Font Awesome Free 6.7.2 | Room category icon geometry | [CC BY 4.0](https://fontawesome.com/license/free); see `tufty_badgeware/ICON-LICENSE.txt` for authorship and modifications |

Sora copyright 2019 The Sora Project Authors. The master downloads unmodified TTF files and their OFL notice; the Tufty package contains `CURNT-Sora-Medium.af`, a converted/subset font, distributed under the OFL rather than the CURNT license. Conversion tooling is not bundled. Badgeware and its fallback fonts are provided by the device firmware, not redistributed here. The original OFL remains in both the Tufty archive and downloadable device packages. The Font Awesome icon geometry is modified as stated in the attribution notice; its CC BY license is independent of CURNT.

The m3ro logo and CURNT-specific graphics are project branding. Spotify, Home Assistant, Pimoroni, Prusa, Raumfeld and other service or product names and marks identify compatibility; no endorsement or affiliation is implied. Provider data, artwork and media are not licensed by CURNT and are subject to provider terms. Users are responsible for rights to uploaded audio. The Buy Me a Coffee button in the README is a linked external asset, not a bundled file. The installer uses externally provided Debian fonts, Cairo and other system packages.

This inventory is a technical release review, not a legal opinion or a comprehensive certification of all transitive package licenses or trademark uses.
