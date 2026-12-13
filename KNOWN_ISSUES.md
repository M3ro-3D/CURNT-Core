# Known limitations

- The first press may wake a sleeping Tufty without sending a command.
- Passive NFC scanning is periodic; removing and replacing a tag between samples can be missed.
- Provider capabilities vary. Spotify podcast playback and speaker restoration after an audio alert may not work on every target. Home Assistant printer mode is read-only.
- The complete Hub package is intended for the four-app cycle; a subset of enabled apps can be launched individually.
- Long operating system boot times can originate in cloud-init or network services; CURNT does not disable these automatically.
- A real hardware and provider test is required after updates. See [TESTING.md](TESTING.md).

- Tufty application OTA and Raumfeld group control remain experimental. See [0.7.7 release notes](PATCHNOTES_0.7.7.md) for hardware verification limits.
