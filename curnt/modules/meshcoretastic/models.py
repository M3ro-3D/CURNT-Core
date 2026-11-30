from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

@dataclass(frozen=True)
class MeshMessage:
    message_id: str
    source: str                 # meshcore-ble
    type: str                   # channel | direct
    sender: str
    text: str
    timestamp: datetime
    channel_id: str = ""
    channel_name: str = ""
    channel_index: int | None = None
    snr: float | None = None
    rssi: int | None = None
    protocol_data: dict[str, Any] = field(default_factory=dict)
    target_device_ids: tuple[str, ...] = ()
    # Local receipt time drives CURNT's "new message" window. The protocol
    # timestamp remains the original sender timestamp for display/history.
    received_at: datetime | None = None
