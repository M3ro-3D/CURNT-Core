#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

NODE_PATH = Path(os.environ.get("CURNT_NODE_STATE", "/opt/curnt/private/node.json"))
BLACKLIST_PATH = Path("/etc/modprobe.d/curnt-addressable-led.conf")
AUDIO_MODULE = "snd_bcm2835"


def _addressable_enabled() -> bool:
    try:
        raw = json.loads(NODE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    hardware = raw.get("hardware", {}) if isinstance(raw, dict) else {}
    lighting = hardware.get("lighting", {}) if isinstance(hardware, dict) else {}
    kind = str(lighting.get("type", "none")).strip().lower() if isinstance(lighting, dict) else "none"
    return kind in {"sk6812", "ws2812"}


def _audio_loaded() -> bool:
    return Path("/sys/module/" + AUDIO_MODULE).exists()


def _unload_audio() -> None:
    if not _audio_loaded():
        return
    modprobe = shutil.which("modprobe")
    if not modprobe:
        raise RuntimeError("modprobe fehlt; Raspberry-Pi-Onboard-Audio kann nicht für PWM-LEDs deaktiviert werden.")
    result = subprocess.run(
        [modprobe, "-r", AUDIO_MODULE],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0 or _audio_loaded():
        detail = (result.stderr or result.stdout or "").strip()
        suffix = f": {detail}" if detail else ""
        raise RuntimeError(
            "Raspberry-Pi-Onboard-Audio belegt den PWM-Block für GPIO12/13/18/19"
            + suffix
        )


def _ensure_blacklist_for_curnt_lighting() -> None:
    """Own persistent audio policy only while CURNT owns addressable PWM LEDs.

    A headless/no-lighting CURNT must not remove an existing policy. The same
    Raspberry Pi may intentionally reserve PWM0/PWM1 for another application;
    absence of CURNT lighting is therefore not authority to re-enable audio.
    """
    BLACKLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "# Managed by CURNT while local WS2812/SK6812 hardware uses PWM.\n"
        "blacklist snd_bcm2835\n"
    )
    temporary = BLACKLIST_PATH.with_suffix(".tmp")
    temporary.write_text(content, encoding="utf-8")
    os.chmod(temporary, 0o644)
    os.replace(temporary, BLACKLIST_PATH)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--runtime",
        action="store_true",
        help="Prepare only the running kernel; do not change persistent module policy.",
    )
    args = parser.parse_args()

    enabled = _addressable_enabled()
    if not enabled:
        # No local CURNT PWM hardware means no ownership of host audio/PWM
        # policy. In particular, never remove a setting another application may
        # rely on merely because CURNT itself is headless.
        return 0
    if not args.runtime:
        _ensure_blacklist_for_curnt_lighting()
    _unload_audio()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
