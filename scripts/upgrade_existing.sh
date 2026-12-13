#!/usr/bin/env bash
set -euo pipefail

# Root shells reached through sudo/SSH can have a reduced PATH on minimal Debian.
# CURNT relies on standard administrative tools from /usr/sbin and /sbin, so
# establish a deterministic system PATH instead of depending on the caller.
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

INSTALL_DIR="${CURNT_INSTALL_DIR:-/opt/curnt}"
SERVICE_USER="${CURNT_SERVICE_USER:-curnt}"
SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[FEHLER] CURNT-Upgrade muss als root laufen." >&2
  exit 2
fi

EDITION="$(python3 "${SOURCE_DIR}/scripts/check_edition_install.py" "${SOURCE_DIR}" "${INSTALL_DIR}")" || exit $?
[[ "$EDITION" == full ]] || { echo "Core: bitte install.sh zur Aktualisierung verwenden." >&2; exit 14; }

# This path is deliberately only for an already installed Generation-2 node.
# A broken/incomplete install must never be silently converted into a fresh
# installation because that could overwrite local node ownership/trust.
[[ -x "${INSTALL_DIR}/venv/bin/python" ]] || { echo "[FEHLER] Bestehende CURNT-Python-Umgebung fehlt." >&2; exit 10; }
[[ -f "${INSTALL_DIR}/private/node.json" ]] || { echo "[FEHLER] Lokale Generation-2-Node-Wahrheit fehlt." >&2; exit 11; }
[[ -f "${INSTALL_DIR}/private/schema_generation_2" ]] || { echo "[FEHLER] Generation-2-Marker fehlt." >&2; exit 12; }
[[ -f "${SOURCE_DIR}/VERSION" ]] || { echo "[FEHLER] Release-Version fehlt." >&2; exit 13; }

PLATFORM_JSON="$(python3 "${SOURCE_DIR}/scripts/check_platform.py" --json)"
IS_RASPBERRY_PI="$(python3 -c 'import json,sys; print("1" if json.load(sys.stdin).get("is_raspberry_pi") else "0")' <<<"${PLATFORM_JSON}")"
PLATFORM_ID="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("platform", "unsupported"))' <<<"${PLATFORM_JSON}")"

OLD_REQUIREMENTS="$(sha256sum "${INSTALL_DIR}/requirements.txt" 2>/dev/null | awk '{print $1}' || true)"
NEW_REQUIREMENTS="$(sha256sum "${SOURCE_DIR}/requirements.txt" 2>/dev/null | awk '{print $1}' || true)"

# Stop only runtime/activation units that can touch the installation or local
# hardware. The update service itself keeps running until this script returns.
systemctl stop curnt-config.path curnt-restart.service curnt-maintenance.timer curnt-reboot.path curnt-reboot.service \
  curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-multi-node.service curnt-network-recovery.service curnt-network-watchdog.service 2>/dev/null || true
systemctl reset-failed curnt.service curnt-config.service curnt-restart.service 2>/dev/null || true

# Explain the otherwise silent E-Ink pause before replacing program files.
# Failure to draw this optional local system view must never block an update.
PYTHONPATH="${SOURCE_DIR}" "${INSTALL_DIR}/venv/bin/python" "${SOURCE_DIR}/scripts/show_update_screen.py" || \
  echo "[HINWEIS] Lokale Update-Anzeige konnte nicht dargestellt werden; Upgrade läuft weiter." >&2

# Deterministic release mtimes make rsync's normal size+mtime shortcut unsafe
# across equal-length edits. Compare file contents for every in-place upgrade.
rsync -a --checksum --delete \
  --exclude private --exclude cache --exclude preview --exclude logs \
  --exclude /assets/fonts --exclude waveshare_epd --exclude venv --exclude .venv --exclude .git \
  "${SOURCE_DIR}/" "${INSTALL_DIR}/"
UNSYNCED="$(rsync -a --checksum --delete --dry-run --itemize-changes \
  --exclude private --exclude cache --exclude preview --exclude logs \
  --exclude /assets/fonts --exclude waveshare_epd --exclude venv --exclude .venv --exclude .git \
  "${SOURCE_DIR}/" "${INSTALL_DIR}/")"
if [[ -n "${UNSYNCED}" ]]; then
  echo "[FEHLER] Programmdateien wurden nicht vollständig nach ${INSTALL_DIR} übertragen:" >&2
  echo "${UNSYNCED}" >&2
  exit 14
fi
cd "${INSTALL_DIR}"
python3 - <<PYPLATFORM
import json
from pathlib import Path
path = Path("private/platform.json")
path.write_text(json.dumps({"platform": "raspberry_pi" if "${IS_RASPBERRY_PI}" == "1" else "debian_x86_64"}, indent=2) + "\n", encoding="utf-8")
PYPLATFORM
chown "${SERVICE_USER}:${SERVICE_USER}" private/platform.json
chmod 0600 private/platform.json

# Python packages are only touched when the declared dependency set changed or
# the existing environment no longer satisfies it.
if [[ "${OLD_REQUIREMENTS}" != "${NEW_REQUIREMENTS}" ]] || ! venv/bin/python scripts/check_python_dependencies.py --platform "${PLATFORM_ID}"; then
  echo "Python-Abhängigkeiten haben sich geändert oder sind unvollständig; aktualisiere nur erforderliche Pakete."
  venv/bin/pip install --disable-pip-version-check -r requirements.txt
  if [[ "${IS_RASPBERRY_PI}" == "1" ]]; then
    if ! venv/bin/python - <<'PYDEP'
import importlib.metadata as m
try:
    m.version("RPi.GPIO")
except m.PackageNotFoundError:
    raise SystemExit(1)
PYDEP
    then
      venv/bin/pip install --disable-pip-version-check RPi.GPIO
    fi
  fi
else
  echo "✓ Python-Abhängigkeiten unverändert."
fi
PYTHONPATH="${INSTALL_DIR}" venv/bin/python scripts/check_lighting_contract.py
PYTHONPATH="${INSTALL_DIR}" venv/bin/python scripts/check_lighting_intent_contract.py

# External assets are preserved by rsync. Only repair them if actually absent.
if [[ "${IS_RASPBERRY_PI}" == "1" ]]; then
  if [[ ! -f waveshare_epd/epd7in5_V2.py || ! -f waveshare_epd/epdconfig.py ]]; then
    bash scripts/install_waveshare_driver.sh
  else
    echo "✓ Waveshare-Basistreiber vorhanden."
  fi
else
  echo "✓ Headless Debian x86_64: keine Waveshare-/GPIO-Treiber erforderlich."
fi
if [[ ! -s assets/fonts/Sora-Regular.ttf || ! -s assets/fonts/Sora-Bold.ttf ]]; then
  bash scripts/install_sora_font.sh
else
  echo "✓ Sora-Fonts vorhanden."
fi

# Preserve local/private truth and repair only ownership/modes. No setup,
# package, SPI, user/group or first-install work belongs in this path.
PYTHONPATH="${INSTALL_DIR}" python3 scripts/migrate_spotify_credentials.py private
chown -R "${SERVICE_USER}:${SERVICE_USER}" private
find private -type d -exec chmod 0750 {} +
find private -type f -exec chmod 0600 {} +
chown -R root:root "${INSTALL_DIR}/curnt" "${INSTALL_DIR}/scripts" "${INSTALL_DIR}/systemd"
chmod -R a+rX "${INSTALL_DIR}/curnt"
# Public client sources are needed by the unprivileged web service.
chmod -R a+rX "${INSTALL_DIR}/tufty_badgeware"
chmod +x scripts/*.sh scripts/*.py
PYTHONPATH="${INSTALL_DIR}" python3 scripts/remove_legacy_light_timers.py private

# Persist a bounded journal on existing installations as well. The mandatory
# post-upgrade reboot makes the new journald policy effective cleanly.
install -d -o root -g root -m 0755 /etc/systemd/journald.conf.d
install -m 0644 systemd/curnt-journald.conf /etc/systemd/journald.conf.d/curnt.conf
mkdir -p /var/log/journal
systemd-tmpfiles --create --prefix /var/log/journal 2>/dev/null || true
install -m 0644 systemd/curnt-spotify-tmpfiles.conf /etc/tmpfiles.d/curnt-spotify.conf
systemd-tmpfiles --create /etc/tmpfiles.d/curnt-spotify.conf
# Old private playback snapshot contained only derived runtime data.
rm -f "${INSTALL_DIR}/private/spotify_direct_state.json"

UNITS_CHANGED=0
for unit in curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-config.path curnt-restart.service curnt-reboot.path curnt-reboot.service curnt-timezone.path curnt-timezone.service curnt-maintenance.service curnt-maintenance.timer curnt-multi-node.service curnt-satellite-update.path curnt-satellite-update.service curnt-network-recovery.service curnt-network-watchdog.service; do
  target="/etc/systemd/system/${unit}"
  if [[ ! -f "${target}" ]] || ! cmp -s "systemd/${unit}" "${target}"; then
    install -m 0644 "systemd/${unit}" "${target}"
    UNITS_CHANGED=1
  fi
done
if [[ "${UNITS_CHANGED}" -eq 1 ]]; then
  systemctl daemon-reload
  echo "Systemd-Units wurden aktualisiert."
else
  echo "✓ Systemd-Units unverändert."
fi

# Existing installations are already enabled. Enable only to cover a newly
# introduced unit; this does not start any runtime before the required reboot.
systemctl enable curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-config.path \
  curnt-reboot.path curnt-timezone.path curnt-maintenance.timer curnt-multi-node.service curnt-satellite-update.path >/dev/null
install -d -o root -g root -m 0700 /var/lib/curnt/network-recovery
if [[ "${IS_RASPBERRY_PI}" == "1" ]] && command -v nmcli >/dev/null 2>&1; then
  systemctl enable curnt-network-recovery.service curnt-network-watchdog.service >/dev/null
  venv/bin/python -c 'from curnt.network_recovery import save_active_profile; save_active_profile()' || \
    echo "[HINWEIS] Aktives WLAN-Profil wird nach dem nächsten erfolgreichen Start gesichert." >&2
fi

# Keep all activation paths quiet until apply_satellite_update.sh reboots.
systemctl stop curnt-config.path curnt-restart.service curnt-maintenance.timer curnt-reboot.path curnt-reboot.service \
  curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-multi-node.service curnt-network-recovery.service curnt-network-watchdog.service 2>/dev/null || true

echo "CURNT bestehende Installation erfolgreich aktualisiert: $(tr -d '\r\n' < VERSION)"
