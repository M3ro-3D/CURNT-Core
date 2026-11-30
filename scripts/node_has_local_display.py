#!/usr/bin/env python3
from __future__ import annotations

import os
import tomllib
from pathlib import Path

from curnt.hardware.platform import supports_local_pi_hardware

CONFIG_PATH = Path(os.environ.get('CURNT_PRIVATE_CONFIG', '/opt/curnt/private/config.toml'))


def main() -> int:
    if not supports_local_pi_hardware():
        return 1
    try:
        data = tomllib.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return 1
    display = data.get('display', {}) if isinstance(data, dict) else {}
    return 0 if isinstance(display, dict) and bool(display.get('enabled', True)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
