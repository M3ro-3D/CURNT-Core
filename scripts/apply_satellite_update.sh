#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${CURNT_INSTALL_DIR:-/opt/curnt}"
PRIVATE_DIR="${INSTALL_DIR}/private"
ARCHIVE="${PRIVATE_DIR}/satellite_update.tar.gz"
META="${PRIVATE_DIR}/satellite_update.json"
MARKER="${PRIVATE_DIR}/satellite_update_request"
WORK="/var/lib/curnt/satellite-update"

cleanup() {
  rm -f "${MARKER}"
}
trap cleanup EXIT

[[ -f "${ARCHIVE}" && -f "${META}" ]] || { echo "CURNT Satellite-Update unvollständig" >&2; exit 2; }
EXPECTED_VERSION="$(python3 - <<'PY' "${META}"
import json,sys
print(str(json.load(open(sys.argv[1])).get('version','')).strip())
PY
)"
EXPECTED_SHA="$(python3 - <<'PY' "${META}"
import json,sys
print(str(json.load(open(sys.argv[1])).get('sha256','')).strip())
PY
)"
ACTUAL_SHA="$(sha256sum "${ARCHIVE}" | awk '{print $1}')"
[[ -n "${EXPECTED_VERSION}" && "${ACTUAL_SHA}" == "${EXPECTED_SHA}" ]] || { echo "CURNT Satellite-Update Prüfsumme ungültig" >&2; exit 3; }

rm -rf "${WORK}"
mkdir -p "${WORK}"
tar -xzf "${ARCHIVE}" -C "${WORK}"
ROOT="$(find "${WORK}" -mindepth 1 -maxdepth 1 -type d | head -n1)"
[[ -n "${ROOT}" && -f "${ROOT}/VERSION" && -x "${ROOT}/scripts/upgrade_existing.sh" ]] || { echo "CURNT Satellite-Update Struktur ungültig" >&2; exit 4; }
[[ "$(tr -d '\r\n' < "${ROOT}/VERSION")" == "${EXPECTED_VERSION}" ]] || { echo "CURNT Satellite-Update Version stimmt nicht" >&2; exit 5; }

ROLE="$(python3 - <<'PY' "${PRIVATE_DIR}/node.json"
import json,sys
try:
    data=json.load(open(sys.argv[1]))
except Exception:
    print("")
else:
    print(str(data.get("trust",{}).get("role","")).strip().lower())
PY
)"

echo "CURNT Satellite-Update ${EXPECTED_VERSION}: schlankes In-Place-Upgrade startet."
bash "${ROOT}/scripts/upgrade_existing.sh"

# A standby may need the exact release after a later disaster takeover. Keep the
# authenticated archive it just received instead of spending CPU/SD-I/O to
# recreate an equivalent tarball. Ordinary satellites do not retain it.
if [[ "${ROLE}" == "standby" ]]; then
  install -d -o curnt -g curnt -m 0700 "${PRIVATE_DIR}/releases"
  install -o curnt -g curnt -m 0600 "${ARCHIVE}" "${PRIVATE_DIR}/releases/curnt-${EXPECTED_VERSION}.tar.gz"
  echo "Standby bewahrt das empfangene Originalrelease für Disaster Recovery auf."
fi

rm -f "${ARCHIVE}" "${META}" "${MARKER}"
rm -rf "${WORK}"
sync
echo "CURNT Satellite-Update ${EXPECTED_VERSION}: Upgrade abgeschlossen, Neustart."
systemctl reboot
