from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import time
import secrets
import contextlib
import fcntl
from typing import Any, Iterable, Callable

from curnt.atomic_io import atomic_write_json
from curnt.display.refresh import panel_minimum_refresh_seconds


from curnt.configuration.schema import SCHEMA_GENERATION
CONFIG_VERSION = 4
NODE_EXPIRY_DAYS = 90

GOODDISPLAY_PANEL = "gooddisplay_gdey075t7"
FULL_REFRESH_DRIVERS = ("waveshare", "gooddisplay", "gxepd2")


def normalize_full_refresh_driver(panel: str, value: Any) -> str:
    return value if panel == GOODDISPLAY_PANEL and value in FULL_REFRESH_DRIVERS else "waveshare"

def normalize_refresh_policy(panel: str, value: Any) -> str:
    return "full_only" if panel == GOODDISPLAY_PANEL and value == "full_only" else "mixed"


LED_SEGMENT_NAMES = ("right", "top", "left", "bottom")


NODE_STATE_KEYS = frozenset({
    "applied_actions",
    "authenticated_master_name",
    "authenticated_master_version",
    "boot_id",
    "current_frame_boot_id",
    "current_frame_id",
    "current_frame_action_id",
    "applying_frame_id",
    "applying_frame_action_id",
    "failed_frame_id",
    "failed_frame_action_id",
    "failed_frame_error",
    "last_applied_at",
    "last_applied_display_mode",
    "last_authenticated_contact",
    "last_hello_reason",
    "last_master_success",
    "master_contact_boot_id",
    "metadata_revision",
    "pending_frame_action_id",
    "pending_frame_id",
    "pending_frame_received_at",
    "pending_input_events",
    "pending_node_events",
    "pending_update_sha256",
    "pending_update_source",
    "pending_update_version",
    "standby_received_at",
    "standby_received_revision",
    "standby_received_snapshot_sha256",
})

def _canonical_node_state(raw: Any) -> dict[str, Any]:
    source = dict(raw) if isinstance(raw, dict) else {}
    return {key: value for key, value in source.items() if key in NODE_STATE_KEYS}

def normalize_lighting_segments(raw: Any, led_count: int, *, require_complete: bool = False) -> dict[str, dict[str, int]]:
    """Validate the node-owned physical LED perimeter map.

    LED numbers are stored 1-based to match the physical strip labels.  start > end
    deliberately represents the opposite wiring direction.  0/0 means that the
    respective side has no LEDs.
    """
    count = max(0, int(led_count or 0))
    source = dict(raw) if isinstance(raw, dict) else {}
    result: dict[str, dict[str, int]] = {}
    used: set[int] = set()
    for name in LED_SEGMENT_NAMES:
        item = source.get(name, {})
        item = dict(item) if isinstance(item, dict) else {}
        start = int(item.get("start", 0) or 0)
        end = int(item.get("end", 0) or 0)
        if start == 0 and end == 0:
            result[name] = {"start": 0, "end": 0}
            continue
        if start == 0 or end == 0:
            raise ValueError(f"LED-Segment {name}: Start und Ende müssen beide gesetzt sein.")
        if count <= 0 or not (1 <= start <= count and 1 <= end <= count):
            raise ValueError(f"LED-Segment {name}: LED-Nummern müssen zwischen 1 und {count} liegen.")
        step = 1 if end >= start else -1
        indices = list(range(start, end + step, step))
        overlap = used.intersection(indices)
        if overlap:
            raise ValueError(f"LED-Segmente überschneiden sich bei LED {min(overlap)}.")
        used.update(indices)
        result[name] = {"start": start, "end": end}
    if require_complete and count > 0:
        expected = set(range(1, count + 1))
        missing = sorted(expected - used)
        if missing:
            preview = ", ".join(str(value) for value in missing[:8])
            suffix = " …" if len(missing) > 8 else ""
            raise ValueError(f"LED-Segmentierung ist unvollständig. Nicht zugeordnet: {preview}{suffix}")
    return result

def segment_led_indices(segments: Any, name: str, led_count: int) -> list[int]:
    """Return zero-based physical indices for one validated segment."""
    normalized = normalize_lighting_segments(segments, led_count, require_complete=False)
    item = normalized.get(name, {"start": 0, "end": 0})
    start, end = int(item["start"]), int(item["end"])
    if start == 0 and end == 0:
        return []
    step = 1 if end >= start else -1
    return [value - 1 for value in range(start, end + step, step)]


def _atomic_json(path: Path, payload: dict[str, Any], mode: int = 0o600) -> None:
    atomic_write_json(path, payload, mode=mode, preserve_owner=True)



@contextlib.contextmanager
def _exclusive_lock(path: Path):
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}



def new_device_id() -> str:
    return "device-" + secrets.token_hex(8)

def stable_action_id(kind: str, payload: Any) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True, default=str).encode("utf-8")
    return f"{kind}:{hashlib.sha256(encoded).hexdigest()[:24]}"


@dataclass
class DeviceIdentity:
    device_id: str
    name: str = "CURNT"
    room: str = ""

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "DeviceIdentity":
        device_id = str(raw.get("device_id", "")).strip()
        if not device_id:
            raise ValueError("device_id fehlt")
        return cls(device_id=device_id, name=str(raw.get("name", "CURNT")).strip() or "CURNT", room=str(raw.get("room", "")).strip())


def normalize_node_lighting(raw: Any) -> dict[str, Any]:
    """Canonicalize only physical lighting facts owned by NodeHardware."""
    source = dict(raw) if isinstance(raw, dict) else {}
    allowed = {"type", "gpio", "led_count", "pixel_order", "segments", "effects", "external_power"}
    lighting = {key: value for key, value in source.items() if key in allowed}
    light_type = str(lighting.get("type", "none")).strip().lower() or "none"
    if light_type == "none":
        return {"type": "none"}
    if light_type in {"ws2812", "sk6812"}:
        led_count = max(0, int(lighting.get("led_count", 0) or 0))
        lighting["segments"] = normalize_lighting_segments(
            lighting.get("segments", {}), led_count, require_complete=False
        )
    else:
        lighting.pop("segments", None)
        lighting.pop("external_power", None)
    return lighting


def hardware_from_config(data: dict[str, Any]) -> "NodeHardware":
    display = dict(data.get("display", {})) if isinstance(data.get("display", {}), dict) else {}
    backlight = dict(data.get("backlight", {})) if isinstance(data.get("backlight", {}), dict) else {}
    input_cfg = dict(data.get("input", {})) if isinstance(data.get("input", {}), dict) else {}
    power_cfg = dict(data.get("power", {})) if isinstance(data.get("power", {}), dict) else {}
    inputs: list[dict[str, Any]] = []
    allowed_input = {
        "id", "type", "enabled", "gpio", "active_state", "debounce_ms",
        "double_tap_ms", "hold_enabled", "hold_ms", "hold_feedback_ms", "feedback",
    }
    for item in input_cfg.get("touch_sensors", []) if isinstance(input_cfg.get("touch_sensors", []), list) else []:
        if isinstance(item, dict):
            inputs.append({key: value for key, value in item.items() if key in allowed_input})
    return NodeHardware(
        panel=str(display.get("panel", "waveshare_7in5_v2")),
        orientation=str(display.get("orientation", "portrait")),
        adapter=str(display.get("adapter", "waveshare_universal_raw_panel_hat")),
        hat_revision=str(display.get("hat_revision", "2.3")).strip() or "2.3",
        lighting=normalize_node_lighting(backlight),
        inputs=inputs,
        power={"battery_operation": bool(power_cfg.get("battery_operation", False))},
        revision=1,
        refresh_policy=normalize_refresh_policy(str(display.get("panel", "waveshare_7in5_v2")), display.get("refresh_policy")),
        full_refresh_driver=normalize_full_refresh_driver(str(display.get("panel", "waveshare_7in5_v2")), display.get("full_refresh_driver")),
    )

@dataclass
class NodeHardware:
    panel: str
    orientation: str = "portrait"
    adapter: str = "waveshare_universal_raw_panel_hat"
    hat_revision: str = "2.3"
    lighting: dict[str, Any] = field(default_factory=dict)
    inputs: list[dict[str, Any]] = field(default_factory=list)
    power: dict[str, Any] = field(default_factory=dict)
    revision: int = 1
    refresh_policy: str = "mixed"
    full_refresh_driver: str = "waveshare"

    @property
    def full_refresh_only(self) -> bool:
        return normalize_refresh_policy(self.panel, self.refresh_policy) == "full_only"

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "NodeHardware":
        return cls(
            panel=str(raw.get("panel", "waveshare_7in5_v2")).strip() or "waveshare_7in5_v2",
            orientation=str(raw.get("orientation", "portrait")).strip() or "portrait",
            adapter=str(raw.get("adapter", "waveshare_universal_raw_panel_hat")).strip() or "waveshare_universal_raw_panel_hat",
            hat_revision=str(raw.get("hat_revision", "2.3")).strip() or "2.3",
            lighting=normalize_node_lighting(raw.get("lighting", {})),
            inputs=[dict(item) for item in raw.get("inputs", []) if isinstance(item, dict)],
            power={"battery_operation": bool(dict(raw.get("power", {})).get("battery_operation", False))} if isinstance(raw.get("power", {}), dict) else {"battery_operation": False},
            revision=max(1, int(raw.get("revision", 1) or 1)),
            refresh_policy=normalize_refresh_policy(str(raw.get("panel", "waveshare_7in5_v2")).strip() or "waveshare_7in5_v2", raw.get("refresh_policy")),
            full_refresh_driver=normalize_full_refresh_driver(str(raw.get("panel", "waveshare_7in5_v2")).strip() or "waveshare_7in5_v2", raw.get("full_refresh_driver")),
        )

    def capabilities(self) -> dict[str, Any]:
        from curnt.edition import is_core
        if is_core():
            from curnt.hardware.platform import platform_id
            return {"revision": self.revision, "system": {"platform": platform_id(), "edition": "core", "standby_capable": False, "local_pi_hardware": False}, "display": {}, "lighting": {}, "input": {}}
        from curnt.display import resolve_display_profile
        profile = resolve_display_profile({"panel": self.panel, "orientation": self.orientation})
        width, height = int(profile.native_width), int(profile.native_height)
        if self.orientation == "portrait" and width > height:
            width, height = height, width
        elif self.orientation == "landscape" and height > width:
            width, height = height, width
        light_type = str(self.lighting.get("type", "none")).strip().lower() or "none"
        addressable = light_type in {"ws2812", "sk6812"}
        segments = dict(self.lighting.get("segments", {})) if isinstance(self.lighting.get("segments", {}), dict) else {}
        from curnt.hardware.platform import platform_id, supports_local_pi_hardware
        local_pi_hardware = supports_local_pi_hardware()
        return {
            "revision": self.revision,
            "system": {
                "platform": platform_id(),
                "standby_capable": True,
                "local_pi_hardware": local_pi_hardware,
            },
            "display": {
                "panel": self.panel,
                "orientation": self.orientation,
                "adapter": self.adapter,
                "hat_revision": self.hat_revision,
                **({"refresh_policy": normalize_refresh_policy(self.panel, self.refresh_policy), "full_refresh_driver": normalize_full_refresh_driver(self.panel, self.full_refresh_driver)} if self.panel == GOODDISPLAY_PANEL else {}),
                "width": width,
                "height": height,
                "colors": list(getattr(profile, "colors", ()) or ["black", "white"]),
                "minimum_refresh_seconds": panel_minimum_refresh_seconds(self.panel),
            },
            "lighting": {
                "present": light_type != "none",
                "type": light_type,
                "addressable": addressable,
                "gpio": int(self.lighting.get("gpio", 12 if addressable else 13)) if light_type != "none" else 0,
                "led_count": int(self.lighting.get("led_count", 0) or 0) if addressable else 0,
                "pixel_order": str(self.lighting.get("pixel_order", "")) if addressable else "",
                "segments": segments if addressable else {},
                "effects": [str(value) for value in self.lighting.get("effects", []) if str(value).strip()] if addressable else [],
                "external_power": bool(self.lighting.get("external_power", False)) if addressable else False,
            },
            "power": {
                "battery_operation": bool(self.power.get("battery_operation", False)),
                "battery_level_available": False,
            },
            "input": {
                "present": bool(self.inputs),
                "count": len(self.inputs),
                "inputs": [
                    {
                        "id": str(item.get("id", index + 1)),
                        "type": str(item.get("type", "button")),
                        "enabled": bool(item.get("enabled", True)),
                        "gpio": int(item.get("gpio", 0) or 0),
                        "active_state": str(item.get("active_state", "high")),
                        "debounce_ms": int(item.get("debounce_ms", 80) or 80),
                        "double_tap_ms": int(item.get("double_tap_ms", 450) or 450),
                        "hold_enabled": bool(item.get("hold_enabled", True)),
                        "hold_ms": int(item.get("hold_ms", 1500) or 1500),
                        "hold_feedback_ms": int(item.get("hold_feedback_ms", 1000) or 1000),
                        "feedback": {
                            "enabled": bool(dict(item.get("feedback", {})).get("enabled", True)),
                            "duration_ms": max(50, int(dict(item.get("feedback", {})).get("duration_ms", 300) or 300)),
                        },
                    }
                    for index, item in enumerate(self.inputs)
                ],
            },
        }


@dataclass
class ClusterMember:
    device_id: str
    name: str = "CURNT"
    room: str = ""
    role: str = "satellite"  # satellite | standby | active
    host: str = ""
    port: int = 47772
    secret: str = ""
    capabilities_revision: int = 0
    capabilities: dict[str, Any] = field(default_factory=dict)
    metadata_revision: int = 0
    last_authenticated_contact: float = 0.0
    reachable: str = "unknown"  # unknown | reachable | unreachable
    boot_id: str = ""
    version: str = ""
    protocol_version: int = 0
    runtime_release: int = 0
    runtime_schema_max: int = 0
    standby_authorized_id: str = ""
    power_mode: str = ""
    sleep_reason: str = ""
    sleeping_since: float = 0.0
    next_wake_at: float = 0.0
    last_frame_revision: str = ""
    maintenance_active: bool = False
    live_active: bool = False
    live_module: str = ""
    battery_stats: dict[str, Any] = field(default_factory=dict)

    @property
    def capability_view(self):
        from curnt.gen2.capabilities import NodeCapabilities
        return NodeCapabilities.from_raw(self.capabilities)

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "ClusterMember":
        return cls(
            device_id=str(raw.get("device_id", "")).strip(),
            name=str(raw.get("name", "CURNT")).strip() or "CURNT",
            room=str(raw.get("room", "")).strip(),
            role=str(raw.get("role", "satellite")).strip().lower() or "satellite",
            host=str(raw.get("host", "")).strip(),
            port=max(1, min(65535, int(raw.get("port", 47772) or 47772))),
            secret=str(raw.get("secret", "")).strip(),
            capabilities_revision=max(0, int(raw.get("capabilities_revision", 0) or 0)),
            capabilities=dict(raw.get("capabilities", {})) if isinstance(raw.get("capabilities", {}), dict) else {},
            metadata_revision=max(0, int(raw.get("metadata_revision", 0) or 0)),
            last_authenticated_contact=float(raw.get("last_authenticated_contact", 0) or 0),
            reachable=str(raw.get("reachable", "unknown")).strip().lower() or "unknown",
            boot_id=str(raw.get("boot_id", "")).strip(),
            version=str(raw.get("version", "")).strip(),
            protocol_version=max(0, int(raw.get("protocol_version", 0) or 0)),
            runtime_release=max(0, int(raw.get("runtime_release", 0) or 0)),
            runtime_schema_max=max(0, int(raw.get("runtime_schema_max", 0) or 0)),
            standby_authorized_id=str(raw.get("standby_authorized_id", "")).strip(),
            power_mode=str(raw.get("power_mode", "")).strip(),
            sleep_reason=str(raw.get("sleep_reason", "")).strip(),
            sleeping_since=float(raw.get("sleeping_since", 0.0) or 0.0),
            next_wake_at=float(raw.get("next_wake_at", 0.0) or 0.0),
            last_frame_revision=str(raw.get("last_frame_revision", "")).strip(),
            maintenance_active=bool(raw.get("maintenance_active", False)),
            live_active=bool(raw.get("live_active", False)),
            live_module=str(raw.get("live_module", "")).strip(),
            battery_stats=dict(raw.get("battery_stats", {})) if isinstance(raw.get("battery_stats", {}), dict) else {},
        )


@dataclass
class ClusterState:
    cluster_id: str
    active_master_id: str
    standby_master_id: str = ""
    master_epoch: int = 1
    members: dict[str, ClusterMember] = field(default_factory=dict)
    backup_revision: int = 0
    standby_confirmed_backup_revision: int = 0
    standby_backup_time: float = 0.0
    battery_only_revision: int = 0
    authority_secret: str = ""

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "ClusterState":
        members: dict[str, ClusterMember] = {}
        for item in raw.get("members", []):
            if not isinstance(item, dict):
                continue
            member = ClusterMember.from_mapping(item)
            if member.device_id:
                members[member.device_id] = member
        return cls(
            cluster_id=str(raw.get("cluster_id", "")).strip(),
            active_master_id=str(raw.get("active_master_id", "")).strip(),
            standby_master_id=str(raw.get("standby_master_id", "")).strip(),
            master_epoch=max(1, int(raw.get("master_epoch", 1) or 1)),
            members=members,
            backup_revision=max(0, int(raw.get("backup_revision", 0) or 0)),
            standby_confirmed_backup_revision=max(0, int(raw.get("standby_confirmed_backup_revision", 0) or 0)),
            standby_backup_time=float(raw.get("standby_backup_time", 0) or 0),
            battery_only_revision=max(0, int(raw.get("battery_only_revision", 0) or 0)),
            authority_secret=str(raw.get("authority_secret", "")).strip(),
        )

    def to_mapping(self) -> dict[str, Any]:
        return {
            "schema_generation": SCHEMA_GENERATION,
            "cluster_id": self.cluster_id,
            "active_master_id": self.active_master_id,
            "standby_master_id": self.standby_master_id,
            "master_epoch": self.master_epoch,
            "backup_revision": self.backup_revision,
            "standby_confirmed_backup_revision": self.standby_confirmed_backup_revision,
            "standby_backup_time": self.standby_backup_time,
            "battery_only_revision": self.battery_only_revision,
            "authority_secret": self.authority_secret,
            "members": [asdict(self.members[key]) for key in sorted(self.members)],
        }

    def record_authenticated_contact(
        self,
        device_id: str,
        *,
        now: float | None = None,
        boot_id: str | None = None,
        version: str | None = None,
    ) -> ClusterMember:
        member = self.members[device_id]
        member.last_authenticated_contact = float(time.time() if now is None else now)
        member.reachable = "reachable"
        if boot_id is not None:
            member.boot_id = str(boot_id)
        if version is not None:
            member.version = str(version)
        return member

    def mark_unreachable(self, device_id: str) -> None:
        if device_id in self.members:
            self.members[device_id].reachable = "unreachable"

    def mark_stale_unreachable(self, *, now: float, threshold_seconds: float, threshold_for_member=None) -> list[str]:
        """Mark non-active members offline when authenticated contact became stale.

        ``threshold_for_member`` may return a hardware-specific grace period;
        omitting it preserves the normal Generation-2 threshold.
        """
        stale: list[str] = []
        default_threshold = max(1.0, float(threshold_seconds))
        for device_id, member in self.members.items():
            if device_id == self.active_master_id:
                continue
            threshold = default_threshold
            if threshold_for_member is not None:
                try:
                    threshold = max(1.0, float(threshold_for_member(member)))
                except Exception:
                    threshold = default_threshold
            last = float(member.last_authenticated_contact or 0.0)
            if member.secret and last > 0 and float(now) - last > threshold and member.reachable != "unreachable":
                member.reachable = "unreachable"
                stale.append(device_id)
        return stale

    def apply_capabilities(self, device_id: str, revision: int, capabilities: dict[str, Any]) -> bool:
        member = self.members[device_id]
        revision = max(1, int(revision))
        if revision <= member.capabilities_revision:
            return False
        member.capabilities_revision = revision
        member.capabilities = dict(capabilities)
        return True

    def expire_normal_nodes(self, *, now: float | None = None, days: int = NODE_EXPIRY_DAYS) -> list[str]:
        current = float(time.time() if now is None else now)
        cutoff = current - max(1, int(days)) * 86400
        protected = {self.active_master_id, self.standby_master_id}
        expired: list[str] = []
        for device_id, member in list(self.members.items()):
            if device_id in protected or member.role in {"active", "standby"}:
                continue
            if member.last_authenticated_contact and member.last_authenticated_contact <= cutoff:
                expired.append(device_id)
                del self.members[device_id]
        return expired

    def takeover(self, standby_device_id: str) -> tuple[str, str, int]:
        standby_device_id = str(standby_device_id).strip()
        if not standby_device_id or standby_device_id != self.standby_master_id:
            raise ValueError("Notfallübernahme ist nur durch den autorisierten Standby möglich.")
        if standby_device_id not in self.members:
            raise ValueError("Der Standby ist kein gültiges Verbundmitglied.")
        old_active = self.active_master_id
        self.master_epoch += 1
        self.active_master_id = standby_device_id
        self.standby_master_id = old_active
        if standby_device_id in self.members:
            self.members[standby_device_id].role = "active"
        if old_active in self.members:
            self.members[old_active].role = "standby"
        return old_active, standby_device_id, self.master_epoch

    def accept_authority(self, *, active_master_id: str, standby_master_id: str, epoch: int) -> bool:
        epoch = int(epoch)
        if epoch <= self.master_epoch:
            return False
        allowed = {self.active_master_id, self.standby_master_id}
        if active_master_id not in allowed:
            return False
        if standby_master_id not in allowed:
            return False
        self.master_epoch = epoch
        self.active_master_id = str(active_master_id)
        self.standby_master_id = str(standby_master_id)
        for device_id, member in self.members.items():
            if device_id == self.active_master_id:
                member.role = "active"
            elif device_id == self.standby_master_id:
                member.role = "standby"
            elif member.role in {"active", "standby"}:
                member.role = "satellite"
        return True


class Generation2Store:
    """Persistence boundary for Generation 2.

    Each datum has one owner: cluster membership/trust lives in cluster.json,
    master display configuration in displays/<device_id>.json, and local node
    identity/hardware/trust in node.json. Effective/display contexts are never
    written here.
    """

    def __init__(self, private_dir: Path):
        self.private_dir = Path(private_dir)
        self.cluster_path = self.private_dir / "cluster.json"
        self.displays_dir = self.private_dir / "displays"
        self.node_path = self.private_dir / "node.json"
        self.module_defaults_path = self.private_dir / "module_defaults.json"

    def load_module_defaults(self) -> dict[str, Any]:
        raw = _read_json(self.module_defaults_path)
        value = raw.get("defaults", {}) if isinstance(raw, dict) else {}
        return dict(value) if isinstance(value, dict) else {}

    def save_module_defaults(self, defaults: dict[str, Any]) -> None:
        payload = {"schema_generation": SCHEMA_GENERATION, "defaults": dict(defaults)}
        with _exclusive_lock(self.module_defaults_path):
            _atomic_json(self.module_defaults_path, payload)

    def mutate_module_defaults(self, callback: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
        with _exclusive_lock(self.module_defaults_path):
            raw = _read_json(self.module_defaults_path)
            value = raw.get("defaults", {}) if isinstance(raw, dict) else {}
            defaults = dict(value) if isinstance(value, dict) else {}
            result = callback(defaults)
            _atomic_json(self.module_defaults_path, {"schema_generation": SCHEMA_GENERATION, "defaults": defaults})
            return defaults, result

    def load_cluster(self) -> ClusterState | None:
        raw = _read_json(self.cluster_path)
        if not raw:
            return None
        return ClusterState.from_mapping(raw)

    def save_cluster(self, cluster: ClusterState) -> None:
        with _exclusive_lock(self.cluster_path):
            _atomic_json(self.cluster_path, cluster.to_mapping())

    def mutate_cluster(self, callback: Callable[[ClusterState], Any]) -> tuple[ClusterState, Any]:
        with _exclusive_lock(self.cluster_path):
            raw = _read_json(self.cluster_path)
            if not raw:
                raise ValueError("CURNT-Verbund ist noch nicht eingerichtet.")
            cluster = ClusterState.from_mapping(raw)
            result = callback(cluster)
            _atomic_json(self.cluster_path, cluster.to_mapping())
            return cluster, result

    def load_display(self, device_id: str) -> dict[str, Any]:
        return _read_json(self.displays_dir / f"{device_id}.json")

    def save_display(self, device_id: str, config: dict[str, Any]) -> Path:
        device_id = str(device_id).strip()
        if not device_id:
            raise ValueError("device_id fehlt")
        path = self.displays_dir / f"{device_id}.json"
        payload = {"schema_generation": SCHEMA_GENERATION, "device_id": device_id, "config": config}
        _atomic_json(path, payload)
        return path

    def display_config(self, device_id: str) -> dict[str, Any]:
        raw = self.load_display(device_id)
        config = raw.get("config", {})
        return dict(config) if isinstance(config, dict) else {}

    def archive_display(self, device_id: str) -> Path | None:
        source = self.displays_dir / f"{device_id}.json"
        if not source.is_file():
            return None
        archive = self.private_dir / "archived_displays"
        archive.mkdir(parents=True, exist_ok=True)
        os.chmod(archive, 0o700)
        target = archive / source.name
        os.replace(source, target)
        return target

    def load_node(self) -> dict[str, Any]:
        return _read_json(self.node_path)

    def save_node(
        self,
        identity: DeviceIdentity,
        hardware: NodeHardware,
        trust: dict[str, Any],
        *,
        state: dict[str, Any] | None = None,
    ) -> None:
        current = self.load_node()
        payload = {
            "schema_generation": SCHEMA_GENERATION,
            "identity": asdict(identity),
            "hardware": asdict(hardware),
            "trust": dict(trust),
            "state": _canonical_node_state(state if state is not None else current.get("state", {})),
        }
        _atomic_json(self.node_path, payload)

    def require_node(self) -> tuple[DeviceIdentity, NodeHardware, dict[str, Any], dict[str, Any]]:
        """Load existing node-owned truth without inventing missing facts.

        Runtime/post-setup readers must use this method. `ensure_node()` is only
        for explicit first-setup/bootstrap creation. A missing or incomplete
        node.json is an error because silently defaulting hardware/identity would
        create a plausible but false local device state.
        """
        if not self.node_path.exists():
            raise RuntimeError("Lokale CURNT-Node-Wahrheit fehlt (node.json).")
        try:
            raw_value = json.loads(self.node_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as error:
            raise RuntimeError("node.json ist vorhanden, aber nicht zuverlässig lesbar") from error
        if not isinstance(raw_value, dict):
            raise RuntimeError("node.json enthält keine gültige CURNT-Node-Wahrheit")
        identity_raw = raw_value.get("identity", {}) if isinstance(raw_value.get("identity", {}), dict) else {}
        if not str(identity_raw.get("device_id", "")).strip():
            raise RuntimeError("node.json ist vorhanden, aber device_id fehlt")
        hardware_raw = raw_value.get("hardware", {}) if isinstance(raw_value.get("hardware", {}), dict) else {}
        if not hardware_raw or not str(hardware_raw.get("panel", "")).strip():
            raise RuntimeError("node.json enthält keine vollständig konfigurierte Display-Hardware")
        identity = DeviceIdentity.from_mapping(identity_raw)
        hardware = NodeHardware.from_mapping(hardware_raw)
        trust = dict(raw_value.get("trust", {})) if isinstance(raw_value.get("trust", {}), dict) else {}
        state = _canonical_node_state(raw_value.get("state", {}))
        return identity, hardware, trust, state

    def require_display_config(self, device_id: str) -> dict[str, Any]:
        """Return an existing master-owned DisplayConfig, never a synthesized default."""
        device_id = str(device_id).strip()
        if not device_id:
            raise RuntimeError("device_id für DisplayConfig fehlt")
        raw = self.load_display(device_id)
        if not raw:
            raise RuntimeError(f"DisplayConfig für {device_id} fehlt.")
        config = raw.get("config")
        if not isinstance(config, dict):
            raise RuntimeError(f"DisplayConfig für {device_id} ist ungültig.")
        return dict(config)

    def ensure_node(
        self,
        *,
        name: str = "CURNT",
        room: str = "",
        hardware: NodeHardware | None = None,
    ) -> tuple[DeviceIdentity, NodeHardware, dict[str, Any], dict[str, Any]]:
        # device_id is immutable local truth. Creation must be serialized because
        # web, runtime and node-server can start at nearly the same time on a
        # fresh installation. Never interpret an unreadable/corrupt existing
        # node.json as "no identity": that would silently mint a new CURNT.
        with _exclusive_lock(self.node_path):
            if self.node_path.exists():
                try:
                    raw_value = json.loads(self.node_path.read_text(encoding="utf-8"))
                except (OSError, ValueError, TypeError) as error:
                    raise RuntimeError("node.json ist vorhanden, aber nicht zuverlässig lesbar") from error
                if not isinstance(raw_value, dict):
                    raise RuntimeError("node.json enthält keine gültige CURNT-Identität")
                raw = raw_value
                identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
                if not str(identity_raw.get("device_id", "")).strip():
                    raise RuntimeError("node.json ist vorhanden, aber device_id fehlt")
            else:
                raw = {}
                identity_raw = {"device_id": new_device_id(), "name": str(name or "CURNT"), "room": str(room or "")}

            identity = DeviceIdentity.from_mapping(identity_raw)
            hardware_raw = raw.get("hardware", {}) if isinstance(raw.get("hardware", {}), dict) else {}
            resolved_hardware = NodeHardware.from_mapping(hardware_raw) if hardware_raw else (hardware or NodeHardware(panel="waveshare_7in5_v2"))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))

            if not self.node_path.exists():
                _atomic_json(self.node_path, {
                    "schema_generation": SCHEMA_GENERATION,
                    "identity": asdict(identity),
                    "hardware": asdict(resolved_hardware),
                    "trust": trust,
                    "state": state,
                })
            return identity, resolved_hardware, trust, state

    def update_node_identity(self, *, name: str | None = None, room: str | None = None) -> DeviceIdentity:
        with _exclusive_lock(self.node_path):
            raw = _read_json(self.node_path)
            identity = DeviceIdentity.from_mapping(raw.get("identity", {}))
            hardware = NodeHardware.from_mapping(raw.get("hardware", {}))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))
            before = (identity.name, identity.room)
            if name is not None:
                identity.name = str(name).strip() or "CURNT"
            if room is not None:
                identity.room = str(room).strip()
            if (identity.name, identity.room) != before:
                state["metadata_revision"] = max(1, int(state.get("metadata_revision", 1) or 1)) + 1
            else:
                state.setdefault("metadata_revision", 1)
            _atomic_json(self.node_path, {"schema_generation": SCHEMA_GENERATION, "identity": asdict(identity), "hardware": asdict(hardware), "trust": trust, "state": state})
            return identity

    def update_node_hardware(self, hardware: NodeHardware) -> NodeHardware:
        """Persist locally owned physical hardware and advance its revision on change."""
        with _exclusive_lock(self.node_path):
            raw = _read_json(self.node_path)
            identity = DeviceIdentity.from_mapping(raw.get("identity", {}))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))
            previous = NodeHardware.from_mapping(raw.get("hardware", {})) if isinstance(raw.get("hardware", {}), dict) and raw.get("hardware") else None
            resolved = NodeHardware.from_mapping(asdict(hardware))
            if previous is not None:
                before = asdict(previous); after = asdict(resolved)
                before.pop("revision", None); after.pop("revision", None)
                resolved.revision = previous.revision + 1 if before != after else previous.revision
            _atomic_json(
                self.node_path,
                {
                    "schema_generation": SCHEMA_GENERATION,
                    "identity": asdict(identity),
                    "hardware": asdict(resolved),
                    "trust": trust,
                    "state": state,
                },
            )
            return resolved

    def update_node_trust(self, **updates: Any) -> dict[str, Any]:
        with _exclusive_lock(self.node_path):
            raw = _read_json(self.node_path)
            identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
            identity = DeviceIdentity.from_mapping(identity_raw)
            hardware = NodeHardware.from_mapping(raw.get("hardware", {}))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))
            trust.update(updates)
            _atomic_json(self.node_path, {"schema_generation": SCHEMA_GENERATION, "identity": asdict(identity), "hardware": asdict(hardware), "trust": trust, "state": state})
            return trust

    def update_node_state(self, **updates: Any) -> dict[str, Any]:
        with _exclusive_lock(self.node_path):
            raw = _read_json(self.node_path)
            identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
            identity = DeviceIdentity.from_mapping(identity_raw)
            hardware = NodeHardware.from_mapping(raw.get("hardware", {}))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))
            state.update(updates)
            state = _canonical_node_state(state)
            _atomic_json(self.node_path, {"schema_generation": SCHEMA_GENERATION, "identity": asdict(identity), "hardware": asdict(hardware), "trust": trust, "state": state})
            return state

    def mutate_node_state(self, callback: Callable[[dict[str, Any]], Any]) -> tuple[dict[str, Any], Any]:
        with _exclusive_lock(self.node_path):
            raw = _read_json(self.node_path)
            identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
            identity = DeviceIdentity.from_mapping(identity_raw)
            hardware = NodeHardware.from_mapping(raw.get("hardware", {}))
            trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
            state = _canonical_node_state(raw.get("state", {}))
            result = callback(state)
            state = _canonical_node_state(state)
            _atomic_json(self.node_path, {"schema_generation": SCHEMA_GENERATION, "identity": asdict(identity), "hardware": asdict(hardware), "trust": trust, "state": state})
            return state, result

    def node_identity(self) -> DeviceIdentity | None:
        raw = self.load_node()
        identity = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
        if not identity:
            return None
        try:
            return DeviceIdentity.from_mapping(identity)
        except ValueError:
            return None

    def node_hardware(self) -> NodeHardware | None:
        raw = self.load_node()
        hardware = raw.get("hardware", {}) if isinstance(raw.get("hardware", {}), dict) else {}
        return NodeHardware.from_mapping(hardware) if hardware else None

    def local_role(self, *, cluster: ClusterState | None = None) -> str:
        """Resolve the local role from one node read and, optionally, a caller-owned cluster read.

        Display topology is evaluated on HA-event/runtime hot paths.  Accepting
        the already loaded ClusterState prevents a second cluster.json read in
        the same topology pass, while preserving immediate file-backed truth.
        """
        raw = self.load_node()
        identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
        if not identity_raw:
            return "unconfigured"
        try:
            identity = DeviceIdentity.from_mapping(identity_raw)
        except ValueError:
            return "unconfigured"
        trust = raw.get("trust", {}) if isinstance(raw.get("trust", {}), dict) else {}
        # A confirmed revocation takes precedence over a stale DR cluster.json.
        # Otherwise the old standby could still offer disaster takeover.
        revoked_id = str(trust.get("standby_revoked_id", "")).strip()
        if revoked_id and str(trust.get("standby_master_id", "")).strip() != revoked_id:
            return "satellite"
        if cluster is None:
            cluster = self.load_cluster()
        if cluster is not None:
            if cluster.active_master_id == identity.device_id:
                return "active"
            if cluster.standby_master_id == identity.device_id:
                return "standby"
        trust = raw.get("trust", {})
        if isinstance(trust, dict):
            configured_role = str(trust.get("role", "")).strip().lower()
            # A freshly configured Satellite must boot the thin runtime even
            # before it has completed pairing. The role is local setup state;
            # cluster_id becomes the authenticated trust only after pairing.
            if configured_role == "satellite":
                return "satellite"
            if str(trust.get("cluster_id", "")).strip():
                return configured_role or "satellite"
        return "standalone"


class AppliedLedger:
    """Small bounded in-memory/persistable record of already applied actions."""

    def __init__(self, entries: Iterable[str] = (), *, limit: int = 128):
        self.limit = max(8, int(limit))
        self._entries: list[str] = []
        for entry in entries:
            self.remember(str(entry))

    def contains(self, action_id: str) -> bool:
        return str(action_id) in self._entries

    def remember(self, action_id: str) -> None:
        action_id = str(action_id)
        if not action_id:
            return
        if action_id in self._entries:
            self._entries.remove(action_id)
        self._entries.append(action_id)
        del self._entries[:-self.limit]

    def apply_once(self, action_id: str, callback) -> bool:
        if self.contains(action_id):
            return False
        callback()
        self.remember(action_id)
        return True

    def entries(self) -> list[str]:
        return list(self._entries)
