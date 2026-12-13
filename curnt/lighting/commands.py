from __future__ import annotations

from collections.abc import Mapping
from typing import Any


SUPPORTED_LIGHTING_COMMANDS = frozenset({
    "off",
    "effect",
    "solid",
    "temporary_solid",
    "timed_progress",
    "temporary_pulse",
    "temporary_peak",
})


def command_name(data: Mapping[str, Any]) -> str:
    return str(data.get("command", "")).strip().lower()


def apply_lighting_command(lighting: object, data: Mapping[str, Any]) -> object:
    """Apply one semantic lighting command to local physical lighting.

    The command vocabulary is shared by all node hardware dispatch paths so a
    command cannot be accepted by one layer and rejected by another. Hardware
    details such as RGBW order, current limiting, segment mapping and animation
    execution remain inside the local lighting implementation.
    """
    command = command_name(data)
    if command not in SUPPORTED_LIGHTING_COMMANDS:
        raise ValueError(f"Unbekanntes Lichtkommando: {command}")

    if command == "off":
        fade = max(0.0, min(5.0, float(data.get("fade_seconds", 0) or 0)))
        transition = getattr(lighting, "begin_presentation_transition", None)
        if fade and callable(transition):
            transition(fade)
        lighting.off()
        return None

    if command == "effect":
        set_brightness = getattr(lighting, "set_brightness", None)
        if callable(set_brightness):
            set_brightness(float(data.get("brightness", 40) or 40), apply=False)
        else:
            lighting.set(float(data.get("brightness", 40) or 40))
        effect = getattr(lighting, "effect", None)
        if not callable(effect):
            raise RuntimeError("LED-Effekte werden von dieser Hardware nicht unterstützt.")
        effect(str(data.get("name", "")).strip())
        return None

    if command == "solid":
        brightness = float(data.get("brightness", 0) or 0)
        solid = getattr(lighting, "solid", None)
        if callable(solid):
            default_color = [0, 0, 0, 255] if getattr(lighting, "kind", "") == "sk6812" else [255, 255, 255, 0]
            solid(
                brightness,
                tuple(data.get("color", default_color)),
                baseline_led_pattern=str(data.get("baseline_led_pattern", "all") or "all"),
            )
        elif brightness <= 0:
            lighting.off()
        else:
            lighting.set(brightness)
        return None

    if command == "temporary_solid":
        temporary = getattr(lighting, "temporary_solid", None)
        if not callable(temporary):
            raise RuntimeError("Temporäre Beleuchtung wird von dieser Hardware nicht unterstützt.")
        default_color = [0, 0, 0, 255] if getattr(lighting, "kind", "") == "sk6812" else [255, 255, 255, 0]
        temporary(
            duration_seconds=float(data.get("duration_seconds", 60) or 60),
            brightness=float(data.get("brightness", 60) or 60),
            color=tuple(data.get("color", default_color)),
        )
        return None

    if command == "temporary_peak":
        peak = getattr(lighting, "temporary_peak", None)
        if not callable(peak):
            return None
        default_color = [0, 0, 0, 255] if getattr(lighting, "kind", "") == "sk6812" else [255, 255, 255, 0]
        peak(
            duration_seconds=float(data.get("duration_seconds", 1.0) or 1.0),
            brightness=float(data.get("brightness", 80) or 80),
            color=tuple(data.get("color", default_color)),
            key=str(data.get("timeline_key", "") or ""),
        )
        return None

    if command == "temporary_pulse":
        pulse = getattr(lighting, "temporary_pulse", None)
        if not callable(pulse):
            return None
        default_color = [0, 0, 0, 255] if getattr(lighting, "kind", "") == "sk6812" else [255, 255, 255, 0]
        pulse(
            duration_seconds=float(data.get("duration_seconds", 60) or 60),
            min_brightness=float(data.get("min_brightness", 10) or 10),
            max_brightness=float(data.get("max_brightness", 80) or 80),
            color=tuple(data.get("color", default_color)),
            key=str(data.get("timeline_key", "") or ""),
        )
        return None

    if command == "timed_progress":
        set_brightness = getattr(lighting, "set_brightness", None)
        if callable(set_brightness):
            set_brightness(float(data.get("brightness", 40) or 40), apply=False)
        else:
            lighting.set(float(data.get("brightness", 40) or 40))
        timed_progress = getattr(lighting, "timed_progress", None)
        if not callable(timed_progress):
            raise RuntimeError("Zeitfortschritt wird von dieser Hardware nicht unterstützt.")
        default_progress = [0, 0, 0, 255] if getattr(lighting, "kind", "") == "sk6812" else [255, 255, 255, 0]
        timed_progress(
            float(data.get("duration_seconds", 0) or 0),
            float(data.get("position_seconds", 0) or 0),
            ambient_color=tuple(data.get("ambient_color", [255, 255, 255, 0])),
            ambient_palette=tuple(tuple(item) for item in data.get("ambient_palette", [])),
            ambient_segments=tuple(data.get("ambient_segments", ["right", "top", "left"])),
            progress_segment=str(data.get("progress_segment", "bottom")),
            progress_color=tuple(data.get("progress_color", default_progress)),
            progress_mode=str(data.get("progress_mode", "center_out")),
            brightness_steps=tuple(data.get("brightness_steps", [25, 50, 75, 100])),
            fade_in_seconds=float(data.get("fade_in_seconds", 0) or 0),
            fade_out_seconds=float(data.get("fade_out_seconds", 0) or 0),
            crossfade_seconds=float(data.get("crossfade_seconds", 0) or 0),
            ambient_drift=data.get("ambient_drift") is True,
            key=str(data.get("timeline_key", "")),
        )
        return None

    return None
