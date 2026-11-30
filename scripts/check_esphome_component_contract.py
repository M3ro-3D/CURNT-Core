#!/usr/bin/env python3
from pathlib import Path
import ast
import re
import sys

root = Path(__file__).resolve().parent.parent
release = "0.2"
version_file = root / "firmware/esphome/components/curnt_node/version.py"
node_init = root / "firmware/esphome/components/curnt_node/__init__.py"

namespace = {}
exec(compile(version_file.read_text(encoding="utf-8"), str(version_file), "exec"), namespace)
embedded = str(namespace.get("CURNT_FIRMWARE_VERSION", "")).strip()
if embedded != release:
    raise SystemExit(f"ESPHome embedded version mismatch: root={release!r}, embedded={embedded!r}")

source = node_init.read_text(encoding="utf-8")
ast.parse(source, filename=str(node_init))
for forbidden in ("parents[4]", "read_text(", ' / "VERSION"', " / 'VERSION'"):
    if forbidden in source:
        raise SystemExit(f"ESPHome component is not portable; forbidden source fragment: {forbidden}")
if "from .version import CURNT_FIRMWARE_VERSION" not in source:
    raise SystemExit("ESPHome component does not import its embedded release metadata")

components = root / "firmware/esphome/components"
for required in (
    components / "curnt_node/__init__.py",
    components / "curnt_node/version.py",
    components / "curnt_node/curnt_node.h",
    components / "curnt_core/__init__.py",
    components / "curnt_core/curnt_runtime.cpp",
):
    if not required.is_file():
        raise SystemExit(f"Missing ESPHome external-component file: {required.relative_to(root)}")

print(f"ESPHome component contract OK: {release}")
