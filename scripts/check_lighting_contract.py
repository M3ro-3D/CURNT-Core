#!/usr/bin/env python3
"""Fail installation if a configured lighting adapter cannot be constructed."""

from __future__ import annotations

import inspect

from curnt.lighting.none import NoLighting
from curnt.lighting.sk6812 import Sk6812Lighting
from curnt.lighting.ws2812 import Ws2812Lighting


def main() -> int:
    invalid = [cls.__name__ for cls in (NoLighting, Ws2812Lighting, Sk6812Lighting) if inspect.isabstract(cls)]
    if invalid:
        raise SystemExit("Abstrakter Lichttreiber nicht instanziierbar: " + ", ".join(invalid))
    print("✓ Lichttreiber-Vertrag ist instanziierbar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
