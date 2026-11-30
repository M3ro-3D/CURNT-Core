from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from curnt.gen2.config_partition import global_config_only
from curnt.gen2.context import build_display_context
from curnt.gen2.state import Generation2Store


@dataclass(frozen=True)
class WebDevice:
    device_id: str
    name: str
    room: str
    role: str
    local: bool
    reachable: str
    capabilities: dict[str, Any]


def display_label(device: WebDevice) -> str:
    """One KISS label contract for every web display selector."""
    name = str(getattr(device, "name", "") or "CURNT").strip() or "CURNT"
    room = str(getattr(device, "room", "") or "").strip()
    return f"{name} · {room}" if room else name


def store_for(config_path: Path) -> Generation2Store:
    return Generation2Store(Path(config_path).parent)


def ensure_local(store: Generation2Store, base_data: dict[str, Any]):
    # Historical name retained for internal callers; this is now a strict read.
    # Post-setup web code must never reconstruct node/display truth.
    return store.require_node()


def devices(config_path: Path, base_data: dict[str, Any]) -> list[WebDevice]:
    store = store_for(config_path)
    identity, hardware, _, _ = ensure_local(store, base_data)
    role = store.local_role()
    result = [WebDevice(
        identity.device_id, identity.name, identity.room, role, True, "reachable", hardware.capabilities()
    )]
    if role == "satellite":
        return result
    cluster = store.load_cluster()
    if cluster is None or cluster.active_master_id != identity.device_id:
        return result
    for device_id, member in cluster.members.items():
        if device_id == identity.device_id or member.role == "active":
            continue
        result.append(WebDevice(
            member.device_id, member.name or "CURNT", member.room, member.role,
            False, member.reachable, dict(member.capabilities),
        ))
    return result


def device_context(config_path: Path, base_data: dict[str, Any], current_device_id: str | None = None) -> tuple[WebDevice, dict[str, Any]]:
    store = store_for(config_path)
    identity, hardware, _, _ = ensure_local(store, base_data)
    available = {item.device_id: item for item in devices(config_path, base_data)}
    requested = str(current_device_id or "").strip()
    if not requested:
        requested = identity.device_id
    if requested not in available:
        raise KeyError(f"Unbekanntes CURNT: {requested}")
    selected = available[requested]
    role = store.local_role()
    if selected.local and role in {"satellite", "standby"}:
        # Satellite/Standby owns no master DisplayConfig locally. System pages
        # still need local hardware/global context, without creating one.
        display_cfg = {}
    else:
        display_cfg = store.require_display_config(requested)
    if selected.local:
        caps = hardware.capabilities()
    else:
        caps = selected.capabilities
    context = build_display_context(
        device_id=requested,
        global_config=global_config_only(base_data),
        display_config=display_cfg,
        capabilities=caps,
        module_defaults=store.load_module_defaults(),
    )
    return selected, context.config


def save_display_config(config_path: Path, base_data: dict[str, Any], current_device_id: str, display_config: dict[str, Any]) -> dict[str, Any]:
    store = store_for(config_path)
    available = {item.device_id: item for item in devices(config_path, base_data)}
    device_id = str(current_device_id).strip()
    if device_id not in available:
        raise KeyError(f"Unbekanntes CURNT: {device_id}")
    previous = store.display_config(device_id)
    selected = available[device_id]
    if not selected.local:
        from curnt.gen2.capabilities import NodeCapabilities
        caps = NodeCapabilities.from_raw(selected.capabilities)
        has_display = bool(caps.display.panel or (caps.display.width > 0 and caps.display.height > 0))
        display_config = dict(display_config)
        display_config["display"] = dict(display_config.get("display", {}))
        display_config["display"]["enabled"] = has_display
    # Cluster-wide module/entity defaults are learned exactly once from the
    # first display that explicitly configures them. Per-display differences
    # remain overrides; values equal to the inherited default need not be stored.
    from curnt.module_defaults import learn_module_defaults, compact_display_overrides
    from curnt.module_sdk.registry import ModuleRegistry
    manifests = ModuleRegistry(Path(config_path).parent / "modules").list()
    before_defaults = store.load_module_defaults()
    def _learn_defaults(current):
        updated = learn_module_defaults(current, display_config, manifests)
        current.clear(); current.update(updated)
    learned, _ = store.mutate_module_defaults(_learn_defaults)
    display_config = compact_display_overrides(display_config, learned, manifests)
    store.save_display(device_id, display_config)

    # DisplayConfig is persisted immediately, but the running master keeps one
    # immutable effective local configuration for the lifetime of curnt.service.
    # Never let saved UI truth and runtime truth silently diverge: every actual
    # DisplayConfig change is therefore marked as waiting for Apply. The existing
    # root-owned apply path restarts curnt.service and rebuilds all cached module,
    # presentation, entity, input and lighting state from the saved owners.
    if previous != display_config or before_defaults != learned:
        marker = Path(config_path).with_name("restart_required")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("pending\n", encoding="utf-8")
        marker.chmod(0o600)

    # A normal DisplayConfig change also marks the DR snapshot dirty. It does
    # not create extra network traffic immediately; the next backup window (or
    # Standby HELLO) carries the newest master-owned state.
    try:
        from curnt.gen2.standby import note_master_change
        note_master_change(store, critical=False)
    except Exception:
        pass
    return display_config
