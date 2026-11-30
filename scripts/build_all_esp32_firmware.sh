#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
profiles=(waveshare_7in5_v2 waveshare_7in5b_v1 waveshare_7in5b_v2 waveshare_7in5b_v3_bwr gooddisplay_gdey075t7)
for profile in "${profiles[@]}"; do
  "$ROOT/scripts/build_esp32_firmware.sh" "$profile"
done
printf 'Alle offiziellen ESP32-Firmwareprofile wurden für CURNT %s gebaut.\n' "$(tr -d '\r\n' < "$ROOT/VERSION")"
