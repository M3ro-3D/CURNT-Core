#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${CURNT_INSTALL_DIR:-/opt/curnt}"
TARGET_DIR="${INSTALL_DIR}/waveshare_epd"
REPOSITORY="https://github.com/waveshareteam/e-Paper.git"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT

if [[ -f "${TARGET_DIR}/epd7in5_V2.py" && -f "${TARGET_DIR}/epdconfig.py" ]]; then
  echo "Waveshare-Treiber bereits vorhanden."
  exit 0
fi

if ! command -v git >/dev/null 2>&1; then
  echo "[FEHLER] git fehlt; Waveshare-Treiber kann nicht geladen werden." >&2
  exit 2
fi

echo "Lade offiziellen Waveshare-e-Paper-Treiber ..."
git clone --depth 1 --filter=blob:none --sparse "${REPOSITORY}" "${WORK_DIR}/e-Paper"
git -C "${WORK_DIR}/e-Paper" sparse-checkout set RaspberryPi_JetsonNano/python/lib/waveshare_epd

SOURCE="${WORK_DIR}/e-Paper/RaspberryPi_JetsonNano/python/lib/waveshare_epd"
if [[ ! -f "${SOURCE}/epd7in5_V2.py" || ! -f "${SOURCE}/epdconfig.py" ]]; then
  echo "[FEHLER] Erwarteter Waveshare-Treiber wurde im offiziellen Repository nicht gefunden." >&2
  exit 3
fi

rm -rf "${TARGET_DIR}"
install -d -m 0755 "${TARGET_DIR}"
cp -a "${SOURCE}/." "${TARGET_DIR}/"
find "${TARGET_DIR}" -type f -exec chmod 0644 {} +
find "${TARGET_DIR}" -type d -exec chmod 0755 {} +

cat > "${TARGET_DIR}/CURNT_UPSTREAM_NOTICE.txt" <<'NOTICE'
This directory contains driver files downloaded from the official Waveshare
e-Paper repository (waveshareteam/e-Paper). The upstream Python driver files
carry their original copyright and permissive permission notice in the source
headers. CURNT does not remove or replace those notices.
NOTICE
chmod 0644 "${TARGET_DIR}/CURNT_UPSTREAM_NOTICE.txt"

echo "Waveshare-Treiber installiert: ${TARGET_DIR}"
