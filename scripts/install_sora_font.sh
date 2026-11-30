#!/usr/bin/env bash
set -euo pipefail
ROOT="${CURNT_INSTALL_DIR:-/opt/curnt}"
TARGET="${ROOT}/assets/fonts"
BASE_URL='https://raw.githubusercontent.com/sora-xor/sora-font/master/fonts/ttf/v2.1beta'
LICENSE_URL='https://raw.githubusercontent.com/sora-xor/sora-font/master/OFL.txt'
required_fonts=(Sora-Regular.ttf Sora-Medium.ttf Sora-SemiBold.ttf Sora-Bold.ttf Sora-ExtraBold.ttf)
mkdir -p "${TARGET}"
missing_fonts=()
for font in "${required_fonts[@]}"; do
  if [[ ! -s "${TARGET}/${font}" ]] || [[ $(stat -c%s "${TARGET}/${font}" 2>/dev/null || echo 0) -lt 10240 ]]; then missing_fonts+=("${font}"); fi
done
if [[ ${#missing_fonts[@]} -gt 0 ]]; then
  echo "Installiere statische Sora-Schnitte direkt aus dem offiziellen Repository: ${missing_fonts[*]}"
  for font in "${missing_fonts[@]}"; do
    curl --fail --silent --show-error --location --retry 3 "${BASE_URL}/${font}" -o "${TARGET}/${font}.tmp"
    [[ $(stat -c%s "${TARGET}/${font}.tmp" 2>/dev/null || echo 0) -ge 10240 ]] || { echo "[FEHLER] Ungültige Sora-Datei: ${font}" >&2; exit 5; }
    mv "${TARGET}/${font}.tmp" "${TARGET}/${font}"
  done
else
  echo "✓ Sora bereits installiert – Font-Erzeugung wird übersprungen (statische Schnitte)."
fi
if [[ ! -s "${TARGET}/OFL.txt" ]]; then
  curl --fail --silent --show-error --location --retry 3 "${LICENSE_URL}" -o "${TARGET}/OFL.txt.tmp"
  mv "${TARGET}/OFL.txt.tmp" "${TARGET}/OFL.txt"
fi
chmod 0644 "${TARGET}"/*.ttf "${TARGET}/OFL.txt"
install -d -m 0755 /usr/local/share/fonts/curnt
install -m 0644 "${TARGET}"/Sora-Regular.ttf "${TARGET}"/Sora-Medium.ttf "${TARGET}"/Sora-SemiBold.ttf "${TARGET}"/Sora-Bold.ttf "${TARGET}"/Sora-ExtraBold.ttf /usr/local/share/fonts/curnt/
install -m 0644 "${TARGET}/OFL.txt" /usr/local/share/fonts/curnt/OFL.txt
command -v fc-cache >/dev/null 2>&1 && fc-cache -f >/dev/null || true
echo "Sora wurde erfolgreich installiert (statische Original-Schnitte; keine lokale Font-Erzeugung)."
