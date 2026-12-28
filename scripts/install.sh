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
  echo "[FEHLER] Bitte mit sudo oder als root ausführen." >&2
  exit 2
fi

EDITION="$(python3 "${SOURCE_DIR}/scripts/check_edition_install.py" "${SOURCE_DIR}" "${INSTALL_DIR}")" || exit $?
IS_CORE=0
[[ "${EDITION}" != core ]] || IS_CORE=1

# Reject incomplete release archives before apt, user creation, or service stops.
python3 "${SOURCE_DIR}/scripts/check_release_identity.py" "${SOURCE_DIR}" || exit $?
python3 "${SOURCE_DIR}/scripts/check_rc8_release_preflight.py" "${SOURCE_DIR}" || exit $?

python3 "${SOURCE_DIR}/scripts/check_platform.py" || exit $?

# Read-only smoke path: execute the real release/platform checks and stop
# before apt, user/group changes, service stops or filesystem writes.
if [[ "${CURNT_PREFLIGHT_ONLY:-0}" == "1" ]]; then
  echo "[OK] CURNT-Installationsvorprüfung bestanden; keine Systemänderungen durchgeführt."
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive
PLATFORM_JSON="$(python3 "${SOURCE_DIR}/scripts/check_platform.py" --json)"
IS_RASPBERRY_PI="$(python3 -c 'import json,sys; print("1" if json.load(sys.stdin).get("is_raspberry_pi") else "0")' <<<"${PLATFORM_JSON}")"
IS_X86_64="$(python3 -c 'import json,sys; print("1" if json.load(sys.stdin).get("is_x86_64") else "0")' <<<"${PLATFORM_JSON}")"
PLATFORM_ID="$(python3 -c 'import json,sys; print(json.load(sys.stdin).get("platform", "unsupported"))' <<<"${PLATFORM_JSON}")"

REQUIRED_APT_PACKAGES=(
  python3 python3-venv python3-pip python3-pil python3-numpy
  fonts-dejavu-core fonts-liberation2 fonts-noto-color-emoji fontconfig curl git rsync ca-certificates
  build-essential python3-dev python3-cryptography libcairo2 ffmpeg
)
if [[ "${IS_CORE}" == "0" ]]; then
  REQUIRED_APT_PACKAGES+=(bluez rfkill python3-dbus python3-gi)
fi
if [[ "${IS_CORE}" == "0" && "${IS_RASPBERRY_PI}" == "1" ]]; then
  REQUIRED_APT_PACKAGES+=(python3-spidev raspi-config python3-lgpio)
fi
MISSING_APT_PACKAGES=()
for package in "${REQUIRED_APT_PACKAGES[@]}"; do
  if ! dpkg-query -W -f='${Status}' "${package}" 2>/dev/null | grep -q '^install ok installed$'; then
    MISSING_APT_PACKAGES+=("${package}")
  fi
done
if [[ "${#MISSING_APT_PACKAGES[@]}" -gt 0 ]]; then
  echo "Fehlende Systempakete: ${MISSING_APT_PACKAGES[*]}"
  apt-get update
  apt-get install -y --no-install-recommends "${MISSING_APT_PACKAGES[@]}"
else
  echo "✓ Alle benötigten Systempakete sind bereits installiert."
fi

SPI_WAS_ENABLED=1
if [[ "${IS_CORE}" == "0" && "${IS_RASPBERRY_PI}" == "1" && ! -e /dev/spidev0.0 && ! -e /dev/spidev0.1 ]]; then
  SPI_WAS_ENABLED=0
  echo "SPI ist nicht aktiv. CURNT aktiviert SPI jetzt über raspi-config."
  if command -v raspi-config >/dev/null 2>&1; then
    raspi-config nonint do_spi 0
  else
    echo "[FEHLER] raspi-config fehlt; SPI konnte nicht automatisch aktiviert werden." >&2
    exit 4
  fi
fi

# Die Systemgruppen bleiben auch auf x86 vorhanden, damit dieselben gehärteten
# systemd-Units verwendet werden können. Auf x86 erhalten sie keine Geräte.
if [[ "${IS_CORE}" == "1" ]]; then
  if ! id "${SERVICE_USER}" >/dev/null 2>&1; then
    useradd --system --home-dir "${INSTALL_DIR}" --shell /usr/sbin/nologin "${SERVICE_USER}"
  fi
else
if ! getent group spi >/dev/null; then groupadd --system spi; fi
if ! getent group gpio >/dev/null; then groupadd --system gpio; fi
if ! id "${SERVICE_USER}" >/dev/null 2>&1; then
  useradd --system --home-dir "${INSTALL_DIR}" --shell /usr/sbin/nologin \
    --groups spi,gpio "${SERVICE_USER}"
else
  usermod -a -G spi,gpio "${SERVICE_USER}"
fi

fi

# During an upgrade an already active curnt-config.path can observe config/file
# changes and indirectly start curnt.service again via curnt-restart.service.
# Stop *all* CURNT activation paths before touching the installation. They are
# enabled below for the next boot, but deliberately not started by the installer.
systemctl stop curnt-config.path curnt-restart.service curnt-maintenance.timer curnt-reboot.path curnt-reboot.service curnt-update.path \
  curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-multi-node.service curnt-satellite-update.path curnt-network-recovery.service curnt-network-watchdog.service 2>/dev/null || true
systemctl reset-failed curnt.service curnt-config.service curnt-restart.service 2>/dev/null || true

mkdir -p "${INSTALL_DIR}"
if [[ "${SOURCE_DIR}" != "${INSTALL_DIR}" ]]; then
  # Release archives use reproducible mtimes.  Size+mtime comparison can leave
  # same-sized files from an older RC installed, so content checks are mandatory.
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
    exit 5
  fi
fi
cd "${INSTALL_DIR}"

# Migrate only narrowly identified, already-installed private module contracts.
[[ "${IS_CORE}" == "1" ]] || PYTHONPATH="${INSTALL_DIR}" python3 scripts/migrate_installed_module_contracts.py

if [[ ! -x venv/bin/python ]]; then
  echo "Python-Umgebung fehlt oder ist unvollständig – sie wird angelegt."
  rm -rf venv
  python3 -m venv --system-site-packages venv
else
  echo "✓ Vorhandene Python-Umgebung wird weiterverwendet."
fi

if ! venv/bin/python scripts/check_python_dependencies.py --platform "${PLATFORM_ID}"; then
  echo "Installiere nur fehlende oder für CURNT inkompatible Python-Abhängigkeiten."
  venv/bin/pip install --disable-pip-version-check -r requirements.txt
  if [[ "${IS_CORE}" == "0" && "${IS_RASPBERRY_PI}" == "1" ]]; then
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
fi
if [[ "${IS_CORE}" == "0" ]]; then
# MeshCoreTastic uses the official MeshCore client for short-lived BLE pull sessions.
PYTHONPATH="${INSTALL_DIR}" venv/bin/python scripts/check_lighting_contract.py
PYTHONPATH="${INSTALL_DIR}" venv/bin/python scripts/check_lighting_intent_contract.py

if [[ "${IS_RASPBERRY_PI}" == "1" ]]; then
  bash scripts/install_waveshare_driver.sh
else
  echo "✓ Headless Debian x86_64: Raspberry-Pi Display-/GPIO-Treiber werden nicht installiert."
fi
fi
bash scripts/install_sora_font.sh

# assets/fonts is intentionally preserved by rsync so Sora does not have to be
# regenerated on every update. Keep only the five CURNT Sora instances and
# their license/readme.
if [[ -d assets/fonts ]]; then
  find assets/fonts -maxdepth 1 -type f \
    ! -name 'Sora-Regular.ttf' \
    ! -name 'Sora-Medium.ttf' \
    ! -name 'Sora-SemiBold.ttf' \
    ! -name 'Sora-Bold.ttf' \
    ! -name 'Sora-ExtraBold.ttf' \
    ! -name 'OFL.txt' \
    ! -name 'README.md' \
    -print -delete
fi

install -d -o "${SERVICE_USER}" -g "${SERVICE_USER}" -m 0700 private
python3 - <<PYPLATFORM
import json
from pathlib import Path
path = Path("private/platform.json")
path.write_text(json.dumps({"platform": "raspberry_pi" if "${IS_RASPBERRY_PI}" == "1" else "debian_x86_64"}, indent=2) + "\n", encoding="utf-8")
PYPLATFORM
chown "${SERVICE_USER}:${SERVICE_USER}" private/platform.json
chmod 0600 private/platform.json

# Current CURNT installations are Generation 2 only. The marker is an
# invariant used by the lean in-place updater; fresh installs simply create it.
GEN2_MARKER="private/schema_generation_2"
if [[ ! -f "${GEN2_MARKER}" ]]; then
  : > "${GEN2_MARKER}"
  chown "${SERVICE_USER}:${SERVICE_USER}" "${GEN2_MARKER}"
  chmod 0600 "${GEN2_MARKER}"
fi

install -d -o "${SERVICE_USER}" -g "${SERVICE_USER}" -m 0750 cache preview logs
# Every runtime-private object belongs to the service account.
PYTHONPATH="${INSTALL_DIR}" python3 scripts/migrate_spotify_credentials.py private
chown -R "${SERVICE_USER}:${SERVICE_USER}" private
find private -type d -exec chmod 0750 {} +
find private -type f -exec chmod 0600 {} +
chown -R root:root "${INSTALL_DIR}/curnt" "${INSTALL_DIR}/scripts" "${INSTALL_DIR}/systemd"
chmod -R a+rX "${INSTALL_DIR}/curnt"
# Public client sources are needed by the unprivileged web service.
chmod -R a+rX "${INSTALL_DIR}/tufty_badgeware"
chmod +x scripts/*.sh scripts/*.py
chown root:root EDITION
chmod 0644 EDITION

if [[ "${IS_CORE}" == "0" ]]; then
# CURNT's authenticated web UI may initiate one explicitly targeted BlueZ
# pairing attempt.  The temporary PIN agent is restricted in code to the
# selected device and exists only for that request.
install -d -o root -g root -m 0755 /etc/dbus-1/system.d
cat > /etc/dbus-1/system.d/curnt-bluetooth.conf <<EOF
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <policy user="${SERVICE_USER}">
    <allow send_destination="org.bluez"/>
    <allow send_interface="org.bluez.Agent1"/>
    <allow send_interface="org.bluez.AgentManager1"/>
  </policy>
</busconfig>
EOF
# dbus-daemon reloads policy without dropping existing connections.
systemctl reload dbus.service 2>/dev/null || true

# rc14 briefly used a sudo helper for rfkill. NoNewPrivileges=true correctly
# prevents that design, so remove all remnants on upgrades. Bluetooth rfkill is
# now handled once at boot by a root-owned systemd oneshot; CURNT itself stays
# unprivileged and talks to BlueZ only.
rm -f /usr/local/libexec/curnt-bluetooth-unblock /etc/sudoers.d/curnt-bluetooth

fi

# Keep a small persistent system journal so crashes/network hangs remain
# diagnosable after a real reboot or power cycle. The cap limits SD-card use.
install -d -o root -g root -m 0755 /etc/systemd/journald.conf.d
install -m 0644 systemd/curnt-journald.conf /etc/systemd/journald.conf.d/curnt.conf
mkdir -p /var/log/journal
systemd-tmpfiles --create --prefix /var/log/journal 2>/dev/null || true
install -m 0644 systemd/curnt-spotify-tmpfiles.conf /etc/tmpfiles.d/curnt-spotify.conf
systemd-tmpfiles --create /etc/tmpfiles.d/curnt-spotify.conf
# Old private playback snapshot contained only derived runtime data.
rm -f "${INSTALL_DIR}/private/spotify_direct_state.json"

UNITS_CHANGED=0
for unit in curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-config.path curnt-restart.service curnt-reboot.path curnt-reboot.service curnt-update.path curnt-update.service curnt-timezone.path curnt-timezone.service curnt-maintenance.service curnt-maintenance.timer curnt-multi-node.service curnt-satellite-update.path curnt-satellite-update.service curnt-network-recovery.service curnt-network-watchdog.service curnt-bluetooth-prepare.service; do
  target="/etc/systemd/system/${unit}"
  if [[ "${IS_CORE}" == "1" ]]; then
    case "$unit" in curnt-splash.service|curnt-lighting.service|curnt-bluetooth-prepare.service|curnt-multi-node.service|curnt-satellite-update.path|curnt-satellite-update.service) continue;; esac
  fi
  if [[ ! -f "${target}" ]] || ! cmp -s "systemd/${unit}" "${target}"; then
    install -m 0644 "systemd/${unit}" "${target}"
    UNITS_CHANGED=1
  fi
done
if [[ "${UNITS_CHANGED}" -eq 1 ]]; then
  systemctl daemon-reload
  echo "Systemd-Units wurden aktualisiert."
else
  echo "✓ Systemd-Units sind unverändert."
fi
systemctl enable curnt.service
if [[ "${IS_CORE}" == "0" ]]; then
systemctl enable curnt-splash.service curnt-bluetooth-prepare.service
systemctl enable curnt-lighting.service
# Keep Raspberry Pi PWM audio from competing with local WS2812/SK6812 output.
# The helper is node-aware and removes only CURNT's own blacklist when no
# addressable lighting is configured.
if [[ "${IS_RASPBERRY_PI}" == "1" ]]; then
  python3 scripts/configure_addressable_led_system.py
fi
fi
install -d -o root -g root -m 0755 /var/lib/curnt
systemctl enable curnt-config.service curnt-config.path curnt-reboot.path curnt-update.path curnt-timezone.path curnt-maintenance.timer
if [[ "${IS_CORE}" == "0" ]]; then systemctl enable curnt-multi-node.service curnt-satellite-update.path; fi
if [[ "${IS_RASPBERRY_PI}" == "1" ]] && command -v nmcli >/dev/null 2>&1; then
  install -d -o root -g root -m 0700 /var/lib/curnt/network-recovery
  venv/bin/python -c 'from curnt.network_recovery import save_active_profile; save_active_profile()' || \
    echo "[HINWEIS] Aktives WLAN-Profil wird nach dem nächsten erfolgreichen Start gesichert." >&2
  systemctl enable curnt-network-recovery.service curnt-network-watchdog.service
fi

# Generation 2 never infers setup completion from the presence of partial files.
# Only a successfully completed web wizard is allowed to create setup_complete.
[[ "${IS_CORE}" == "1" ]] || PYTHONPATH="${INSTALL_DIR}" python3 scripts/remove_legacy_light_timers.py private
if [[ -f private/config.toml ]]; then
  chown "${SERVICE_USER}:${SERVICE_USER}" private/config.toml
  chmod 0600 private/config.toml
  # Bestehende Installationen besitzen bereits eine Hardwarekonfiguration.
  # Frische Installationen erhalten hardware_ready erst beim Abschluss des Web-Wizards.
  if runuser -u "${SERVICE_USER}" -- python3 - <<'PYCFG'
import tomllib
from pathlib import Path
p=Path('private/config.toml')
try:
    data=tomllib.loads(p.read_text())
except Exception:
    raise SystemExit(1)
display=data.get('display') if isinstance(data,dict) else None
raise SystemExit(0 if isinstance(display,dict) and str(display.get('panel','')).strip() else 1)
PYCFG
  then
    touch private/hardware_ready
    chown "${SERVICE_USER}:${SERVICE_USER}" private/hardware_ready
    chmod 0600 private/hardware_ready
  fi
fi
# Core has no display satellites and must not manufacture/retain a Pi
# master distribution bundle as private/releases/curnt-<version>.tar.gz.
# Full's existing satellite and archive/rollback path remains unchanged.
if [[ "${IS_CORE}" == "0" ]]; then
# Das exakt installierte Release wird für CURNT-Multi auf dem Master lokal
# bereitgehalten. Satellites erhalten dieses Archiv authentifiziert direkt vom
# Master; sie benötigen keinen eigenen Internet-/Download-Zugang.
RELEASE_VERSION="$(tr -d '\r\n' < VERSION)"
install -d -o "${SERVICE_USER}" -g "${SERVICE_USER}" -m 0700 private/releases
tar \
  --exclude='./private' \
  --exclude='./cache' \
  --exclude='./preview' \
  --exclude='./logs' \
  --exclude='./venv' \
  --exclude='./.venv' \
  --exclude='./.git' \
  --exclude='./tests' \
  --exclude='./.pytest_cache' \
  --exclude='./privacy_scan.py' \
  --exclude='./scripts/release_audit.py' \
  --exclude='./scripts/build_public_archive.sh' \
  --exclude='./scripts/concept_audit_gen2.py' \
  --exclude='./scripts/feature_completeness_audit.py' \
  --exclude='./scripts/legacy_scan.py' \
  --exclude='./scripts/prepare_repository.sh' \
  --exclude='./scripts/rc*_browser_e2e.py' \
  --exclude='*/__pycache__' \
  --exclude='*.pyc' \
  --exclude='*.pyo' \
  -czf "private/releases/curnt-${RELEASE_VERSION}.tar.gz" --transform "s,^\./,curnt-${RELEASE_VERSION}/," .
chown "${SERVICE_USER}:${SERVICE_USER}" "private/releases/curnt-${RELEASE_VERSION}.tar.gz"
chmod 0600 "private/releases/curnt-${RELEASE_VERSION}.tar.gz"

# Keep the current Pi release plus exactly one previous Pi release for rollback.
# Only CURNT-owned Pi archives in private/releases are touched; ESP artifacts
# and unrelated files are left alone.
mapfile -t OLD_PI_RELEASES < <(
  find private/releases -maxdepth 1 -type f -name 'curnt-*.tar.gz' \
    ! -name "curnt-${RELEASE_VERSION}.tar.gz" -printf '%T@ %p\n' \
    | sort -nr | awk 'NR>1 {sub(/^[^ ]+ /, ""); print}'
)
for old_release in "${OLD_PI_RELEASES[@]}"; do
  rm -f -- "${old_release}"
done

# If this installer is run from a normal unpacked release in /home/<user>,
# keep that user's release staging directory tidy as well. This deliberately
# operates only on strict CURNT release names and never on CURNT/, work trees,
# curnt_rc* directories or unrelated files. The current release and exactly
# one previous version are retained for a convenient local rollback.
USER_RELEASE_HOME=""
# Public hotfix packages may carry a packaging-only suffix (for example -v2)
# while the installed CURNT runtime version intentionally stays unchanged.
# Accept that staging-directory form as well, so /home cleanup still works.
if [[ "${SOURCE_DIR}" =~ ^(/home/[^/]+)/curnt-${RELEASE_VERSION}(-v[0-9]+)?$ ]]; then
  USER_RELEASE_HOME="${BASH_REMATCH[1]}"
fi
if [[ -n "${USER_RELEASE_HOME}" && -d "${USER_RELEASE_HOME}" ]]; then
  PREVIOUS_HOME_RELEASE=""
  PREVIOUS_HOME_MTIME=0
  for candidate in "${USER_RELEASE_HOME}"/curnt-*; do
    [[ -e "${candidate}" ]] || continue
    candidate_name="$(basename "${candidate}")"
    candidate_base="${candidate_name%.tar.gz}"
    if [[ ! "${candidate_base}" =~ ^curnt-([0-9]+\.[0-9]+\.[0-9]+((rc|hf|ht)[0-9]+)?)$ ]]; then
      continue
    fi
    candidate_version="${BASH_REMATCH[1]}"
    [[ "${candidate_version}" == "${RELEASE_VERSION}" ]] && continue
    candidate_mtime="$(stat -c %Y -- "${candidate}" 2>/dev/null || printf '0')"
    if [[ "${candidate_mtime}" =~ ^[0-9]+$ ]] && (( candidate_mtime > PREVIOUS_HOME_MTIME )); then
      PREVIOUS_HOME_MTIME="${candidate_mtime}"
      PREVIOUS_HOME_RELEASE="${candidate_version}"
    fi
  done
  for candidate in "${USER_RELEASE_HOME}"/curnt-*; do
    [[ -e "${candidate}" ]] || continue
    candidate_name="$(basename "${candidate}")"
    candidate_base="${candidate_name%.tar.gz}"
    if [[ ! "${candidate_base}" =~ ^curnt-([0-9]+\.[0-9]+\.[0-9]+((rc|hf|ht)[0-9]+)?)$ ]]; then
      continue
    fi
    candidate_version="${BASH_REMATCH[1]}"
    if [[ "${candidate_version}" == "${RELEASE_VERSION}" || ( -n "${PREVIOUS_HOME_RELEASE}" && "${candidate_version}" == "${PREVIOUS_HOME_RELEASE}" ) ]]; then
      continue
    fi
    if [[ -d "${candidate}" ]]; then
      rm -rf -- "${candidate}"
    elif [[ -f "${candidate}" && "${candidate_name}" == *.tar.gz ]]; then
      rm -f -- "${candidate}"
    fi
  done
fi
# Optional prebuilt ESP32 artifacts from the same release are staged beside the
# Pi tarball. The master selects them only for nodes that explicitly advertise
# system.platform=esp32 and the matching panel profile.
if compgen -G "firmware/esp32_node/dist/curnt-esp32-*-${RELEASE_VERSION}.bin" >/dev/null; then
  for firmware_bin in firmware/esp32_node/dist/curnt-esp32-*-${RELEASE_VERSION}.bin; do
    install -o "${SERVICE_USER}" -g "${SERVICE_USER}" -m 0600 "${firmware_bin}" "private/releases/$(basename "${firmware_bin}")"
  done
fi

fi  # Full-only local satellite release cache

# Dienste werden absichtlich nicht gestartet: Der Installer endet mit einem
# verpflichtenden Reboot. Wichtig bei Upgrades: auch ein zuvor aktiver Path/Timer
# darf bis dahin keinen indirekten Neustart auslösen.
systemctl stop curnt-config.path curnt-restart.service curnt-maintenance.timer curnt-reboot.path curnt-reboot.service curnt-update.path \
  curnt-splash.service curnt-lighting.service curnt.service curnt-config.service curnt-multi-node.service curnt-satellite-update.path curnt-network-recovery.service curnt-network-watchdog.service 2>/dev/null || true
if [[ -d .git ]]; then bash scripts/install_git_guard.sh; fi

IP_ADDRESS="$(hostname -I 2>/dev/null | awk '{print $1}')"
HOST_NAME="$(hostname 2>/dev/null || echo curnt)"
echo
echo "============================================================"
echo "CURNT wurde erfolgreich installiert oder aktualisiert."
echo "============================================================"
if [[ -n "${IP_ADDRESS}" ]]; then
  echo ""
  echo "Weboberfläche (empfohlen):"
  echo ""
  echo "    http://${IP_ADDRESS}:8080"
  echo ""
  echo "Bitte diese Adresse jetzt kopieren oder notieren."
fi
echo ""
echo "Lokaler Name (Komfortfunktion, falls mDNS im Netzwerk funktioniert):"
echo ""
echo "    http://${HOST_NAME}.local:8080"
echo ""
echo "Bei mehreren CURNT-Geräten muss jedes CURNT einen eindeutigen Hostnamen"
echo "haben. Die oben angezeigte IP-Adresse funktioniert unabhängig davon."
echo ""
if [[ "${IS_RASPBERRY_PI}" == "1" && "${SPI_WAS_ENABLED}" -eq 0 ]]; then
  echo "SPI wurde während der Installation aktiviert. Ein Neustart ist erforderlich."
elif [[ "${IS_CORE}" == "1" ]]; then
  echo "CURNT Core Edition: keine E-Paper-Hardware installiert. Bitte neu starten."
elif [[ "${IS_X86_64}" == "1" ]]; then
  echo "Debian x86_64 wurde erkannt. CURNT läuft hier headless als Master/Standby ohne lokale Pi-Hardware."
else
  echo "CURNT sollte nach der Installation einmal vollständig neu gestartet werden."
fi
echo ""
echo "Jetzt neu starten mit:"
echo ""
echo "    sudo reboot"
echo ""
echo "Nach dem Neustart die oben notierte Webadresse im Browser öffnen."
echo "============================================================"
echo "Plattformtest:  sudo ${INSTALL_DIR}/scripts/check_platform.py"
echo "Diagnose:       sudo -u ${SERVICE_USER} ${INSTALL_DIR}/venv/bin/python -m curnt.diagnostics"
echo "Komponenten:    sudo -u ${SERVICE_USER} ${INSTALL_DIR}/venv/bin/python ${INSTALL_DIR}/scripts/component_status.py"
echo "Konfiguration:  systemctl status curnt-config.service"
echo "Laufzeit:       systemctl status curnt.service"
echo "WLAN-Rettung:   systemctl status curnt-network-recovery.service curnt-network-watchdog.service"
echo "Protokoll:      journalctl -u curnt.service -f"
echo "============================================================"

# Compatibility bridge: the already-running pre-hotfix updater cannot reboot
# itself. Only a systemd master-update invocation lacking the new worker flag
# gets a delayed, independent reboot, and only after every install step succeeded.
# Manual terminal installs still end with the explicit sudo reboot instruction.
if [[ "${CURNT_MANAGED_UPDATE:-0}" != "1" ]] && grep -Eq '(^|/)curnt-update\.service(/|$)' /proc/self/cgroup; then
  echo "Online-Update erfolgreich. Automatischer Neustart folgt."
  systemd-run --quiet --unit=curnt-update-legacy-reboot --on-active=10s /bin/systemctl --no-block reboot
fi
