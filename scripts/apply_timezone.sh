#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
REQUEST=/opt/curnt/private/timezone_request
[[ -f "$REQUEST" ]] || exit 0
TZ_NAME="$(head -n 1 "$REQUEST" | tr -d '\r\n')"
if [[ -z "$TZ_NAME" ]] || ! timedatectl list-timezones | grep -Fxq -- "$TZ_NAME"; then
  echo "CURNT: ungültige Systemzeitzone abgelehnt: $TZ_NAME" >&2
  rm -f "$REQUEST"
  exit 1
fi
timedatectl set-timezone "$TZ_NAME"
rm -f "$REQUEST"
