#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENVIRONMENT="${1:-waveshare_7in5_v2}"
case "$ENVIRONMENT" in
  waveshare_7in5_v2|waveshare_7in5b_v1|waveshare_7in5b_v2|waveshare_7in5b_v3_bwr|gooddisplay_gdey075t7) ;;
  *) echo "Unbekanntes ESP32-Profil: $ENVIRONMENT" >&2; exit 2 ;;
esac
if ! command -v pio >/dev/null 2>&1; then
  echo "PlatformIO (pio) ist nicht installiert." >&2
  echo "Installiere PlatformIO auf dem Entwicklungsrechner und starte dieses Skript erneut." >&2
  exit 3
fi
cd "$ROOT/firmware/esp32_node"
pio run -e "$ENVIRONMENT"
VERSION="$(tr -d '\r\n' < "$ROOT/VERSION")"
mkdir -p dist
cp ".pio/build/${ENVIRONMENT}/firmware.bin" "dist/curnt-esp32-${ENVIRONMENT}-${VERSION}.bin"
echo "Firmware: firmware/esp32_node/dist/curnt-esp32-${ENVIRONMENT}-${VERSION}.bin"
