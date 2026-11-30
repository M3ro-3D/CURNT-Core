from __future__ import annotations

"""Canonical master-side desired-frame model.

A desired frame is product state, not a transport event.  The master builds one
canonical identity/lifecycle envelope from the rendered bitmap.  Push nodes and
battery/pull nodes consume the same envelope; only the final delivery adapter
differs.
"""

from dataclasses import dataclass
import base64
import hashlib
import time
from datetime import datetime
from typing import Any

from PIL import Image

from curnt.atomic_io import atomic_write_json
from curnt.gen2.state import stable_action_id
from curnt.time_windows import night_window_status


@dataclass(frozen=True)
class AcceptedFrameSignature:
    """The fields that historically define a transport-relevant frame change.

    Keep this deliberately narrow.  Pixel identity, transient lifetime/generation
    and input availability were the pre-cleanup de-duplication contract; cleanup
    must not silently invent new refresh semantics.
    """

    frame_id: str
    transient_seconds: int
    transient_generation: str
    input_enabled: bool


@dataclass(frozen=True)
class DesiredFrame:
    """One authoritative rendered frame plus its wire/lifecycle metadata."""

    image: Image.Image
    frame_id: str
    action_id: str
    wire_bytes: bytes
    transient_seconds: int
    transient_generation: str
    hardware_override: bool
    frame_priority: str
    input_enabled: bool
    display_mode: str
    night_start: str
    night_end: str
    night_mode_active: bool
    seconds_until_night_end: int
    timezone_offset_seconds: int
    updated_at: float

    @classmethod
    def build(
        cls,
        image: Image.Image,
        *,
        target_config: dict[str, Any],
        now: datetime,
        transient_seconds: int = 0,
        transient_generation: str = "",
        hardware_override: bool = False,
        frame_priority: str = "normal",
        input_enabled: bool = False,
        display_mode: str = "overview",
    ) -> "DesiredFrame":
        converted = image.convert("1")
        # Node wire format represents black pixels as set bits. PIL mode "1"
        # stores white as set bits, therefore the byte inversion is canonical.
        wire_bytes = bytes((~value) & 0xFF for value in converted.tobytes())
        frame_id = hashlib.sha256(wire_bytes).hexdigest()
        transient_seconds = max(0, int(transient_seconds or 0))
        transient_generation = str(transient_generation or "")
        frame_priority = str(frame_priority or "normal")
        display_mode = str(display_mode or "overview")
        input_enabled = bool(input_enabled)
        hardware_override = bool(hardware_override)
        action_id = stable_action_id(
            "frame",
            {
                "frame_id": frame_id,
                "transient_seconds": transient_seconds,
                "transient_generation": transient_generation,
                "hardware_override": hardware_override,
                "force_apply": False,
                "frame_priority": frame_priority,
                "input_enabled": input_enabled,
                "display_mode": display_mode,
            },
        )
        night = night_window_status(target_config, now)
        offset = now.utcoffset()
        return cls(
            image=converted,
            frame_id=frame_id,
            action_id=action_id,
            wire_bytes=wire_bytes,
            transient_seconds=transient_seconds,
            transient_generation=transient_generation,
            hardware_override=hardware_override,
            frame_priority=frame_priority,
            input_enabled=input_enabled,
            display_mode=display_mode,
            night_start=night.start_text,
            night_end=night.end_text,
            night_mode_active=bool(night.active),
            seconds_until_night_end=int(night.seconds_until_end),
            timezone_offset_seconds=int(offset.total_seconds()) if offset is not None else 0,
            updated_at=time.time(),
        )

    @property
    def accepted_signature(self) -> AcceptedFrameSignature:
        return AcceptedFrameSignature(
            frame_id=self.frame_id,
            transient_seconds=self.transient_seconds,
            transient_generation=self.transient_generation,
            input_enabled=self.input_enabled,
        )

    def cache_payload(self) -> dict[str, Any]:
        return {
            "frame_id": self.frame_id,
            "action_id": self.action_id,
            "width": int(self.image.size[0]),
            "height": int(self.image.size[1]),
            "format": "1bpp-black-msb",
            "transient_seconds": self.transient_seconds,
            "transient_generation": self.transient_generation,
            "hardware_override": self.hardware_override,
            "force_apply": False,
            "frame_priority": self.frame_priority,
            "input_enabled": self.input_enabled,
            "display_mode": self.display_mode,
            "frame_b64": base64.b64encode(self.wire_bytes).decode("ascii"),
            "updated_at": self.updated_at,
            "night_start": self.night_start,
            "night_end": self.night_end,
            "night_mode_active": self.night_mode_active,
            "seconds_until_night_end": self.seconds_until_night_end,
            "timezone_offset_seconds": self.timezone_offset_seconds,
        }

    def cache(self, store: Any, device_id: str) -> None:
        path = store.private_dir / "desired_frames" / f"{device_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, self.cache_payload(), mode=0o600, preserve_owner=True)


class RemoteDesiredFrameState:
    """Single volatile accepted-frame truth per remote device."""

    def __init__(self) -> None:
        self._accepted: dict[str, AcceptedFrameSignature] = {}

    def matches(self, device_id: str, desired: DesiredFrame) -> bool:
        return self._accepted.get(str(device_id)) == desired.accepted_signature

    def commit(self, device_id: str, desired: DesiredFrame) -> None:
        self._accepted[str(device_id)] = desired.accepted_signature

    def discard(self, device_id: str) -> None:
        self._accepted.pop(str(device_id), None)
