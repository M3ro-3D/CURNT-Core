#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import platform
from pathlib import Path

SUPPORTED_ARCHITECTURES = {"aarch64", "armv7l", "armv6l", "x86_64", "amd64"}
SUPPORTED_OS_IDS = {"debian", "raspbian"}


def read_key_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"')
    return values


def raspberry_model() -> str:
    for path in (Path("/proc/device-tree/model"), Path("/sys/firmware/devicetree/base/model")):
        if path.exists():
            return path.read_bytes().rstrip(b"\x00").decode("utf-8", errors="replace")
    return "Unbekannt"


def inspect() -> dict[str, object]:
    os_release = read_key_values(Path("/etc/os-release"))
    architecture = platform.machine().lower()
    model = raspberry_model()
    is_raspberry_pi = "raspberry pi" in model.lower()
    is_x86_64 = architecture in {"x86_64", "amd64"}
    os_id = os_release.get("ID", "").lower()
    os_like = set(os_release.get("ID_LIKE", "").lower().split())
    supported_os = os_id in SUPPORTED_OS_IDS or bool(os_like & SUPPORTED_OS_IDS)
    supported_arch = architecture in SUPPORTED_ARCHITECTURES
    warnings: list[str] = []
    notes: list[str] = []
    errors: list[str] = []
    if os.geteuid() != 0:
        errors.append("Die Installation muss mit root-Rechten ausgeführt werden.")
    if not supported_os:
        warnings.append("Das Betriebssystem ist nicht als Debian/Raspberry Pi OS erkannt.")
    if not supported_arch:
        warnings.append(f"Die Architektur {architecture or 'unbekannt'} ist nicht freigegeben.")
    if is_x86_64 and not is_raspberry_pi:
        notes.append("Debian x86_64: headless CURNT-Master/Standby ohne lokale Pi-Hardware.")
    elif not is_raspberry_pi:
        warnings.append("Es wurde kein Raspberry-Pi-Modell erkannt; lokale Display-/GPIO-Hardware ist nicht freigegeben.")
    return {
        "os_id": os_id or "unbekannt",
        "os_name": os_release.get("PRETTY_NAME", "Unbekannt"),
        "architecture": architecture or "unbekannt",
        "raspberry_pi_model": model,
        "is_raspberry_pi": is_raspberry_pi,
        "is_x86_64": is_x86_64,
        "platform": "raspberry_pi" if is_raspberry_pi else ("debian_x86_64" if is_x86_64 else "unsupported"),
        "supported_os": supported_os,
        "supported_architecture": supported_arch,
        "local_pi_hardware_supported": is_raspberry_pi,
        "warnings": warnings,
        "notes": notes,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prüft die CURNT-Installationsplattform.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true", help="Warnungen als Fehler behandeln")
    args = parser.parse_args()
    report = inspect()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Betriebssystem: {report['os_name']}")
        print(f"Architektur:    {report['architecture']}")
        print(f"Plattform:      {report['platform']}")
        if report['is_raspberry_pi']:
            print(f"Raspberry Pi:   {report['raspberry_pi_model']}")
        for note in report["notes"]:
            print(f"[INFO] {note}")
        for warning in report["warnings"]:
            print(f"[WARNUNG] {warning}")
        for error in report["errors"]:
            print(f"[FEHLER] {error}")
    if report["errors"]:
        return 2
    if args.strict and report["warnings"]:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
