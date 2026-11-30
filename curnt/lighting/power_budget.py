from __future__ import annotations

from typing import Any, Iterable

PI_POWER_BUDGET_MA = 500.0
CHANNEL_MA = 20.0


def clamp_channel(value: Any) -> int:
    return max(0, min(255, int(value or 0)))


def normalize_pixels(pixels: Iterable[tuple[int, int, int, int]], kind: str) -> tuple[list[tuple[int, int, int, int]], float]:
    """Normalize a frame and return its conservative unlimited current estimate."""
    channels = 4 if str(kind).lower() == "sk6812" else 3
    normalized: list[tuple[int, int, int, int]] = []
    estimated_ma = 0.0
    for item in pixels:
        values = tuple(clamp_channel(v) for v in (tuple(item) + (0, 0, 0, 0))[:4])
        normalized.append(values)
        estimated_ma += sum(values[:channels]) / 255.0 * CHANNEL_MA
    return normalized, estimated_ma


def scale_pixels(pixels: Iterable[tuple[int, int, int, int]], scale: float) -> list[tuple[int, int, int, int]]:
    factor = max(0.0, min(1.0, float(scale)))
    return [tuple(int(round(clamp_channel(v) * factor)) for v in tuple(item)[:4]) for item in pixels]


def limit_pixels(
    pixels: Iterable[tuple[int, int, int, int]],
    kind: str,
    *,
    external_power: bool,
    budget_ma: float = PI_POWER_BUDGET_MA,
) -> tuple[list[tuple[int, int, int, int]], float, float]:
    """Apply the node-local current ceiling to one finished frame."""
    normalized, estimated_ma = normalize_pixels(pixels, kind)
    if external_power or estimated_ma <= budget_ma or estimated_ma <= 0:
        return normalized, 1.0, estimated_ma
    scale = float(budget_ma) / estimated_ma
    return scale_pixels(normalized, scale), scale, estimated_ma
