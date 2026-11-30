#!/usr/bin/env bash
set -euo pipefail

REPOSITORY_URL="${CURNT_REPOSITORY_URL:-}"
BRANCH="${CURNT_BRANCH:-main}"
INSTALL_DIR="${CURNT_INSTALL_DIR:-/opt/curnt}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "[FEHLER] Bitte mit sudo oder als root ausführen." >&2
  exit 2
fi
if [[ -z "${REPOSITORY_URL}" ]]; then
  echo "[FEHLER] Noch kein endgültiges öffentliches Repository festgelegt." >&2
  echo "Vor Veröffentlichung zuerst Projektname und Repository freigeben." >&2
  echo "Danach: CURNT_REPOSITORY_URL=https://... sudo -E ./install_from_git.sh" >&2
  exit 3
fi

apt-get update
apt-get install -y --no-install-recommends git ca-certificates rsync
if [[ -d "${INSTALL_DIR}/.git" ]]; then
  git -C "${INSTALL_DIR}" fetch --prune origin
  git -C "${INSTALL_DIR}" checkout "${BRANCH}"
  git -C "${INSTALL_DIR}" pull --ff-only origin "${BRANCH}"
elif [[ -e "${INSTALL_DIR}" && -n "$(find "${INSTALL_DIR}" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  echo "[FEHLER] ${INSTALL_DIR} ist nicht leer und kein Git-Checkout." >&2
  exit 4
else
  rm -rf "${INSTALL_DIR}"
  git clone --branch "${BRANCH}" --single-branch "${REPOSITORY_URL}" "${INSTALL_DIR}"
fi
exec "${INSTALL_DIR}/scripts/install.sh"
