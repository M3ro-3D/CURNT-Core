# CURNT. — Core Edition

[Integrationsübersicht / Integration reference](INTEGRATIONS.md) · [English](INTEGRATIONS.en.md)


A self-hosted control center for the Pimoroni Tufty 2350 and Pimoroni Presto. Control music, your smart home, 3D printers, timers and optional experimental AV activities from a five-button Tufty remote or a stationary Presto touchscreen. Use one remote or several, including the local Web Remote in a desktop/mobile browser.

> **Trusted local network only.** CURNT uses a local HTTP web interface and a separate verified HTTPS device API. Do not expose it directly to the Internet. See [SECURITY.md](SECURITY.md).

![Tufty controls](docs/core/controls.svg)


Stable releases and updates: [CURNT-Core on GitHub](https://github.com/M3ro-3D/CURNT-Core/releases). No GitHub token is required for Core updates.

## What's new in 0.8.3ht1

- Master update progress view, automatic reboot and return to System after confirmed service start.
- **RACK and VELVET:** two built-in, hardware-inspired designs for Presto, Tufty and Web Remote. RACK uses a silver modular instrument fascia; VELVET has an integrated matte black finish and selectable violet-white, red or blue status LEDs.
- Direct feedback in the music player while playback starts; optional activation of eligible temporarily missing Raumfeld/Teufel Connect speakers.
- Home diagnostics can account for devices that are intentionally unavailable from time to time, regardless of type.
- Refined native Presto layouts, consistent LED geometry and instrument text; improved OTA package selection.
- **CURNT.AV remains experimental.** IR hardware validation and universal compatibility are outstanding.
- **Multiroom hardware testing: Raumfeld only. ALL other multiroom systems are UNTESTED on physical hardware.** See [known limitations](KNOWN_ISSUES.md).
- Native Android 0.1.2 remains private and is not publicly released; smartphone setup stays available in the master.

See [release notes](PATCHNOTES_0.8.3ht1.md), [feature and setup guide](CURNT_0.8.3_GUIDE.md) and [Installation](INSTALLATION.md).

## The Story Behind CURNT.

CURNT. started in the summer of 2026 as a personal project to make everyday life a little more comfortable, reduce unnecessary screen time and make information available exactly when and where it is needed.

What began as an intelligent E-INK information system eventually led to the development of CURNT Core, inspired by the [Printables Pimoroni Badgeware Cyberdecks Contest](https://www.printables.com/contest/536-pimoroni-badgeware-cyberdecks) and the possibilities offered by the Pimoroni Tufty 2350.

If you're interested in the ideas, design decisions and personal motivations behind this project, read [The Story Behind CURNT.](STORY.md).

## What can you do with CURNT?

| Application | Features |
| --- | --- |
| **Music Remote** | Play internet radio or browse playlists and optional albums, artists, liked songs and podcasts; play/pause, skip, adjust volume, shuffle and repeat when supported; multiple music layouts; select playback rooms and optionally take over active playback from another room. |
| **Room Control** | Control Home Assistant devices and scenes, including lights, dimmers, thermostats, blinds and fans. Arrange rooms, categories or individual device tiles. Display temperature and humidity where configured. |
| **Print Monitor** | Monitor configured PrusaLink printers or supported Home Assistant printer entities. Model preview and optional camera snapshots. Explicitly confirmed printer actions when direct control is enabled. |
| **CURNT.AV (experimental)** | Ordered start and stop activities with delays, compatible HA scripts, media inputs and optional IR. Web Remote and Presto, not Tufty. |
| **Timer** | Manual countdowns and named presets. Trigger Home Assistant actions, light sequences and optional audio alerts. Choose one-shot or acknowledgement mode. Timers run on the master, independently of the remote. |

**Seamless app switching:** CURNT Hub allows you to switch between all four applications without returning to the Badgeware launcher or re-establishing the Wi-Fi connection. This turns the Tufty into a multifunctional remote while keeping resource usage low.

Optional PN532 NFC readers allow docks to select rooms, Spotify playback targets and timer speakers. All NFC tags are managed centrally; no separate per-app tag database is needed. Optional, configurable NFC retention preserves a dock assignment across apps after removing the Tufty. The Hub switches between installed apps while retaining the Wi-Fi association. Automatic screen brightness and rear LED feedback can be configured per device.

## Web interface

Configure your remotes and integrations centrally through CURNT FLOW.

| Music Remote | Room Control |
| --- | --- |
| [![Music Remote configuration](docs/screenshots/music-remote.webp)](docs/screenshots/music-remote.webp) | [![Room Control configuration](docs/screenshots/room-control.webp)](docs/screenshots/room-control.webp) |

[View all five web interface screenshots](docs/screenshots/README.md), including Timer, device settings and the Core overview.

The Tufty apps follow the master web interface language automatically, using English only until the first valid master setting, then retaining the last language even offline and after a restart. Core Overview includes release notes for the last five published stable releases, starting with 0.7.5.

## Architecture and requirements

- **Master:** Debian or Raspberry Pi OS with Python 3, systemd, apt, and LAN connectivity. A Raspberry Pi is not required for the master. Raspberry Pi 3B and Debian x86-64 are supported development platforms; not all hardware/OS combinations have been physically validated. A headless machine is sufficient.
- **Remotes:** Pimoroni Tufty 2350 with Badgeware 3.1.1, or Pimoroni Presto with compatible Pimoroni MicroPython firmware; Wi-Fi. Optional PN532 I²C reader and compatible NFC tags for Tufty docks. Presto uses a fixed room.
- **Optional integrations:** Home Assistant (local URL and long-lived access token); Spotify via Home Assistant or the native Spotify Web API; PrusaLink or Home Assistant printer data; native Raumfeld UPnP or supported Home Assistant media players for timer audio. Availability and controls depend on provider capabilities. Spotify playback and native API access are subject to Spotify account, app and service restrictions.
- **Network:** master and Tuftys on a trusted LAN; web interface uses HTTP TCP 8080; Tufty API requires verified HTTPS TCP 8443 (certificate validation tested on Badgeware 3.1.1). Internet access may be required for installation and external services. Local hosting does not make Spotify an offline service.

## Getting started

1. Download the Core release archive, transfer it to your Linux master and install it. See [Installation](INSTALLATION.md).
2. Open `http://<master-ip>:8080` and complete the setup wizard.
3. Configure the integrations you need under **Integrations**. Add your Tufty under **Devices**, enable the required apps in its Content pages, and download the app package and separate device configuration.
4. Copy the files to the Tufty USB drive, configure Wi-Fi in Badgeware, and start an app or CURNT Hub. For Presto, register a Presto device and follow the installation guide in the Presto ZIP.

See the [illustrated Tufty user guide](USER_GUIDE.md) for all buttons, NFC docks and the four applications. For upgrades and backups, see [Installation](INSTALLATION.md). For audio output and multiroom compatibility, see [Known limitations](KNOWN_ISSUES.md).

## Project status

CURNT Core is under active development. Hardware, external services and device capabilities vary; automated checks do not replace physical testing. See [TESTING.md](TESTING.md). Please never include access tokens, Wi-Fi passwords or backups when reporting issues.

## License

**CURNT. is source-available, not OSI-approved open-source software.** Private non-commercial use is permitted. Business, commercial and internal organizational use requires prior explicit permission from the copyright holder. See [LICENSE](LICENSE) for the applicable terms. M3ro retains exclusive rights to M3ro logos and branding. Third-party components remain subject to their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## A Note on AI-Assisted Development

**CURNT. is vibe-coded software.** Let's be upfront about that.

The author has ideas, a sense for practical software, and a passion for simple, useful interfaces. What he doesn't have is extensive programming experience, particularly in the languages used to build this project.

That's where AI comes in.

The author sees AI-assisted programming as using a tool, much like an image editor, a 3D modeling application, or a sound generator. The ideas, requirements, design decisions, and overall direction come from a human. AI helps turn them into working code.

**Knowing how to design something and knowing what makes a good design are not quite the same thing.**

AI has access to an enormous amount of theoretical knowledge about design principles, user experience, and interface development. But knowing the rules doesn't necessarily mean having the human intuition for aesthetics, simplicity, and what actually feels right to use.

An interface can follow every design guideline and still feel cluttered, confusing, or unnecessarily complicated. Recognizing that difference requires human judgment, taste, and real-world experience.

In CURNT., AI helps with implementation, but the final decisions about appearance, usability, and whether something is genuinely useful remain firmly in human hands.

**And there's a lot more to building software than generating code.**

Testing, troubleshooting, refining features, and making everything work reliably in the real world still require considerable time and effort. AI can help with these tasks, but it has limited access to actual hardware, real-world environments, and the countless little things that can go wrong outside a development environment.

CURNT. has gone through numerous iterations, tests, failures, fixes, and releases to get where it is today. And that process continues.

It's not a matter of telling an AI, *"Build me a remote control tool,"* waiting five minutes, and walking away with a finished product. If only it were that simple.

None of this means the software is automatically good or bad. Nor does it mean that AI-generated code is free from bugs, security vulnerabilities, or questionable design decisions.

**The point of this disclaimer isn't to make excuses. It's to be transparent about how this software was created and the work that goes into it.**

Evaluate CURNT. based on what it does, how well it works, and whether it meets your needs.

Use it if you find it useful. Don't use it if you don't — whether because it doesn't meet your needs or because you're simply not comfortable using AI-generated software. That's a perfectly reasonable choice.

**Either way, I wanted you to know how CURNT. came to be, what went into making it, and who's behind the decisions. The rest is up to you. Make your own judgment.**

## ☕ Powered by Coffee

Some projects run on electricity. Mine run on coffee. ☕

Coffee is my fuel, and quite a few cups have already gone into building CURNT.

If you enjoy this project and would like to keep the caffeine flowing, I'd be happy about a little contribution to my coffee fund.

[![Buy Me a Coffee](https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png)](https://buymeacoffee.com/m3ro)

*No pressure, just coffee. ❤️*
