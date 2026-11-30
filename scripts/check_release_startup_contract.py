#!/usr/bin/env python3
from __future__ import annotations

import importlib
import pathlib

root = pathlib.Path(__file__).resolve().parents[1]
version_file = (root / "VERSION").read_text(encoding="utf-8").strip()

from curnt.version import (
    VERSION,
    NODE_PROTOCOL_VERSION,
    NODE_RUNTIME_SCHEMA_VERSION,
    NODE_RUNTIME_RELEASE,
)

assert VERSION == version_file, (VERSION, version_file)
assert NODE_PROTOCOL_VERSION == 3
assert NODE_RUNTIME_SCHEMA_VERSION >= 1
assert NODE_RUNTIME_RELEASE >= 1

# These imports traverse the same dependency chains used by the two systemd
# services. They intentionally run as imports only: no hardware/network side
# effects, but missing release-contract symbols fail immediately.
for module_name in (
    "curnt.gen2.compatibility",
    "curnt.gen2.node_server",
    "curnt.web_multi",
    "curnt.web_setup_view_impl",
    "curnt.web_setup_server",
    "curnt.main",
):
    importlib.import_module(module_name)

print(f"release startup/import contract: OK ({VERSION})")
