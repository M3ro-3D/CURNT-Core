#!/usr/bin/env python3
"""Non-invasive startup smoke for the real CURNT web and application entrypoints.

This does not start systemd, connect hardware, or alter installed state.
"""
from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def run(args: list[str]) -> None:
    result = subprocess.run([sys.executable, *args], cwd=ROOT, env=ENV,
                            capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise RuntimeError(f"{args!r}: exit={result.returncode}\n{result.stdout}\n{result.stderr}")


def main() -> int:
    run(["scripts/check_web_setup_smoke.py"])
    # The service's Python module must resolve, including its imports, without
    # entering the persistent service loop. --help is supported by the entrypoint.
    run(["-m", "curnt.main", "--help"])
    print("[OK] CURNT web renderer and application entrypoint import/startup smoke")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
