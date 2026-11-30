#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from curnt.module_sdk.registry import ModuleRegistry
from curnt.module_sdk.validator import validate_module_directory, validate_module_text_bundle


def print_result(result) -> int:
    payload = {
        "valid": result.valid,
        "module": None if not result.manifest else {
            "id": result.manifest.id,
            "name": result.manifest.name,
            "version": result.manifest.version,
            "stage": result.manifest.stage,
        },
        "issues": [issue.__dict__ for issue in result.issues],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if result.valid else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="CURNT Modulwerkzeug")
    parser.add_argument("--registry", default="/opt/curnt/private/modules")
    sub = parser.add_subparsers(dest="command", required=True)
    p_validate = sub.add_parser("validate")
    p_validate.add_argument("path")
    p_text = sub.add_parser("validate-text")
    p_text.add_argument("path")
    p_install_text = sub.add_parser("install-text")
    p_install_text.add_argument("path")
    p_install_zip = sub.add_parser("install-zip")
    p_install_zip.add_argument("path")
    sub.add_parser("list")
    args = parser.parse_args()
    registry = ModuleRegistry(Path(args.registry))
    if args.command == "validate":
        return print_result(validate_module_directory(Path(args.path)))
    if args.command == "validate-text":
        return print_result(validate_module_text_bundle(Path(args.path).read_text(encoding="utf-8")))
    if args.command == "install-text":
        return print_result(registry.install_text(Path(args.path).read_text(encoding="utf-8")))
    if args.command == "install-zip":
        return print_result(registry.install_zip(Path(args.path).read_bytes()))
    print(json.dumps([{"id": m.id, "name": m.name, "version": m.version} for m in registry.list()], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
