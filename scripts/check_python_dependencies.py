#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.metadata as metadata
import sys
from pathlib import Path

try:
    from packaging.requirements import Requirement
except ImportError:
    from pip._vendor.packaging.requirements import Requirement  # type: ignore


def satisfied(requirement_text: str) -> tuple[bool, str]:
    requirement = Requirement(requirement_text)
    if requirement.marker is not None and not requirement.marker.evaluate():
        return True, "marker not active"
    try:
        installed = metadata.version(requirement.name)
    except metadata.PackageNotFoundError:
        return False, "not installed"
    if requirement.specifier and installed not in requirement.specifier:
        return False, f"{installed} not in {requirement.specifier}"
    return True, installed


def main() -> int:
    parser = argparse.ArgumentParser(description="Prüft die Python-Abhängigkeiten für die gewählte CURNT-Plattform.")
    parser.add_argument("--platform", choices=("raspberry_pi", "debian_x86_64"), required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    requirements = []
    for raw in (root / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            requirements.append(line)
    if args.platform == "raspberry_pi" and not ((root / "EDITION").is_file() and (root / "EDITION").read_text().strip() == "core"):
        requirements.append("RPi.GPIO")

    missing = []
    for item in requirements:
        ok, detail = satisfied(item)
        if not ok:
            missing.append(f"{item}: {detail}")
    if missing:
        print("Python-Abhängigkeiten müssen installiert/angepasst werden:")
        for item in missing:
            print(" -", item)
        return 1
    print("✓ Python-Abhängigkeiten bereits kompatibel – Installation wird übersprungen")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
