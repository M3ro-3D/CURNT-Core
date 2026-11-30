from __future__ import annotations

from dataclasses import dataclass
import json
import secrets
import socket
import time

DISCOVERY_PORT = 47771
MAGIC_REQUEST = "CURNT_DISCOVER_V2"
MAGIC_RESPONSE = "CURNT_DEVICE_V2"


@dataclass(frozen=True)
class DiscoveredDevice:
    device_id: str
    name: str
    room: str
    host: str
    port: int
    role: str
    version: str


def discover_devices(timeout: float = 1.2, port: int = DISCOVERY_PORT) -> list[DiscoveredDevice]:
    """Discover devices only; pairability/trust is confirmed over /api/v2."""
    nonce = secrets.token_hex(8)
    request = json.dumps({"type": MAGIC_REQUEST, "nonce": nonce}, separators=(",", ":")).encode("utf-8")
    found: dict[str, DiscoveredDevice] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.15)
        sock.bind(("", 0))
        deadline = time.monotonic() + max(0.1, float(timeout))
        next_broadcast = 0.0
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now >= next_broadcast:
                sock.sendto(request, ("<broadcast>", int(port)))
                next_broadcast = now + 0.6
            try:
                payload, address = sock.recvfrom(4096)
            except socket.timeout:
                continue
            try:
                data = json.loads(payload.decode("utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict) or data.get("type") != MAGIC_RESPONSE or data.get("nonce") != nonce:
                continue
            device_id = str(data.get("device_id", "")).strip()
            if not device_id:
                continue
            found[device_id] = DiscoveredDevice(
                device_id=device_id,
                name=str(data.get("name", "CURNT")).strip() or "CURNT",
                room=str(data.get("room", "")).strip(),
                host=str(address[0]),
                port=max(1, min(65535, int(data.get("port", 47772) or 47772))),
                role=str(data.get("role", "unconfigured")).strip().lower() or "unconfigured",
                version=str(data.get("version", "")).strip(),
            )
    finally:
        sock.close()
    return sorted(found.values(), key=lambda item: (item.name.casefold(), item.device_id))
