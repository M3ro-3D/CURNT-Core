# CURNT. — Core Edition

[Integrationsübersicht / Integration reference](INTEGRATIONS.md) · [English](INTEGRATIONS.en.md)


A self-hosted control center that makes everyday tasks more comfortable. Control music, your smart home, 3D printers and timers from your desktop or smartphone browser with **CURNT.REMOTE**, a five-button Pimoroni Tufty 2350, or a stationary Pimoroni Presto touchscreen. Mix and match remotes in the same home: dedicated remote hardware is entirely optional.

> **Trusted local network only.** CURNT uses a local HTTP web interface and a separate verified HTTPS device API. Do not expose it directly to the Internet. See [SECURITY.md](SECURITY.md).

## Choose your remote

| Remote | Best suited for | Requirements |
| --- | --- | --- |
| **CURNT.REMOTE** | Desktop, phone and tablet; touch or mouse/keyboard control | Browser on the trusted local network. No dedicated remote hardware or separate app installation. |
| **Pimoroni Tufty 2350** | Compact physical buttons, portable use and optional NFC room selection | Tufty with Badgeware firmware and the device app package. |
| **Pimoroni Presto** | Stationary touchscreen for a room | Presto with compatible firmware and device app package. |

All three use the same local master, rooms, account assignments and app permissions.


Stable releases and updates: [CURNT-Core on GitHub](https://github.com/M3ro-3D/CURNT-Core/releases). No GitHub token is required for Core updates.

## What's new in 0.8.1 · SILK

- Central My Home setup for rooms, logical speakers, integrations and remotes.
- Local browser remote for desktop and mobile, with visual action feedback.
- Spotify comfort features: bookmarks, audio drama series, sleep timer and radio discoveries.
- Native Android 0.1.0 is not publicly released; smartphone setup remains available in the master.

See [release notes](PATCHNOTES_0.8.1.md), [feature and setup guide](CURNT_0.8.1_GUIDE.md) and [Installation](INSTALLATION.md).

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
| **Timer** | Manual countdowns and named presets. Trigger Home Assistant actions, light sequences and optional audio alerts. Choose one-shot or acknowledgement mode. Timers run on the master, independently of the remote. |

**Seamless app switching:** CURNT Hub allows you to switch between all four applications without returning to the Badgeware launcher or re-establishing the Wi-Fi connection. This turns the Tufty into a multifunctional remote while keeping resource usage low.

Optional PN532 NFC readers allow docks to select rooms, Spotify playback targets and timer speakers. All NFC tags are managed centrally; no separate per-app tag database is needed. Optional, configurable NFC retention preserves a dock assignment across apps after removing the Tufty. The Hub switches between installed apps while retaining the Wi-Fi association. Automatic screen brightness and rear LED feedback can be configured per device.

## CURNT.REMOTE — browser remote

Use CURNT on your existing devices, without buying a Tufty or Presto. The responsive interface adapts to a desktop browser as well as a phone or tablet, with light/dark appearance and immediate visual feedback for pending actions.

- **Music:** room playback, search and libraries, source/media filters, radio, bookmarks, audio drama series and sleep timer (where supported).
- **Room:** approved smart-home controls, climate readings, lights, switches and scenes, depending on configured devices.
- **Timer:** start, stop, extend and acknowledge master-managed timers; supported presets and shared timers are configured on the master.
- **Print:** read-only monitoring of permitted printers, including available status and progress information. Direct printer commands are not available in CURNT.REMOTE.

**Get started:** In the master web interface, add a **Web Remote** device, enable its apps and allowed rooms, and set dedicated login credentials on its Device page. Open `http://<master-ip>:8080/remote` from your browser and sign in. On compatible mobile browsers, add the page to the home screen for quick access. The master must be reachable; this is not an offline app. See [browser setup](INSTALLATION.md#3-set-up-curntremote-browser) and [browser user guide](USER_GUIDE.md#curntremote-browser).

> CURNT.REMOTE is included in Core 0.8.1. The separate native Android app is not publicly released; its master-side setup remains visible. No APK is needed for browser use.

## CURNT FLOW — master administration

Configure remotes, shared rooms, logical speakers and integrations centrally through CURNT FLOW. This is the administrative interface, separate from the day-to-day CURNT.REMOTE controls.

| Music Remote | Room Control |
| --- | --- |
| [![Music Remote configuration](docs/screenshots/music-remote.webp)](docs/screenshots/music-remote.webp) | [![Room Control configuration](docs/screenshots/room-control.webp)](docs/screenshots/room-control.webp) |

[View the earlier CURNT FLOW screenshots](docs/screenshots/README.md), including Timer, device settings and the Core overview. These illustrate the administration interface, not the current CURNT.REMOTE or the revised SILK layout.

The Tufty apps follow the master web interface language automatically, using English only until the first valid master setting, then retaining the last language even offline and after a restart. Core Overview includes release notes for the last five published stable releases, starting with 0.7.5.

## Architecture and requirements

- **Master:** Debian or Raspberry Pi OS with Python 3, systemd, apt, and LAN connectivity. A Raspberry Pi is not required for the master. Raspberry Pi 3B and Debian x86-64 are supported development platforms; not all hardware/OS combinations have been physically validated. A headless machine is sufficient.
- **Browser remote (no additional hardware required):** a modern browser on a desktop, phone or tablet with access to the master over the local network.
- **Optional hardware remotes:** Pimoroni Tufty 2350 with Badgeware 3.1.1, or Pimoroni Presto with compatible Pimoroni MicroPython firmware; Wi-Fi. Optional PN532 I²C reader and compatible NFC tags for Tufty docks. Presto has a configurable default room.
- **Optional integrations:** Home Assistant (local URL and long-lived access token); Spotify via Home Assistant or the native Spotify Web API; PrusaLink or Home Assistant printer data; native Raumfeld UPnP or supported Home Assistant media players for timer audio. Availability and controls depend on provider capabilities. Spotify playback and native API access are subject to Spotify account, app and service restrictions.
- **Network:** master, browser devices and hardware remotes on a trusted LAN; the administration and browser remote use HTTP TCP 8080 (optional verified HTTPS for the remote); hardware device API requires verified HTTPS TCP 8443 (certificate validation tested on Badgeware 3.1.1). Internet access may be required for installation and external services. Local hosting does not make Spotify an offline service.

## Getting started

1. Download the Core release archive, transfer it to your Linux master and install it. See [Installation](INSTALLATION.md).
2. Open `http://<master-ip>:8080` and complete the setup wizard.
3. Under **My Home**, configure the integrations, rooms and logical speakers you need.
4. Add the remote of your choice: a **Web Remote** profile with its own login, or a Tufty/Presto profile with its matching app package and private configuration. Select enabled apps, allowed rooms and Spotify account where applicable.
5. For browser use, open `http://<master-ip>:8080/remote` and sign in. For hardware, follow the corresponding [installation instructions](INSTALLATION.md).

See the [user guide](USER_GUIDE.md) for browser operation, Tufty buttons, NFC docks and application controls. The [0.8.1 guide](CURNT_0.8.1_GUIDE.md) covers the new SILK configuration and listening features in German and English. For upgrades and backups, see [Installation](INSTALLATION.md). For audio output and multiroom compatibility, see [Known limitations](KNOWN_ISSUES.md).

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
