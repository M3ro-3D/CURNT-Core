from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import time
import json
import os
import secrets
from typing import Any

from curnt.gen2.capabilities import NodeCapabilities
from curnt.gen2.compatibility import member_compatibility
from curnt.gen2.discovery import discover_devices
from curnt.gen2.state import ClusterMember, ClusterState, Generation2Store
from curnt.gen2.liveness import member_ui_reachability
from curnt.gen2.transport import Authority, MasterNodeClient, pair_node as pair_remote
from curnt.version import VERSION, NODE_PROTOCOL_VERSION


@dataclass(frozen=True)
class PairedDevice:
    device_id: str
    name: str
    room: str
    host: str
    port: int
    version: str
    capabilities: dict[str, Any]

    def public_dict(self) -> dict[str, Any]:
        return asdict(self)


def _private_dir(cluster_path: Path) -> Path:
    return Path(cluster_path).parent


def open_pairing_window(private_dir: Path, seconds: int = 300) -> str:
    """Open the local physical pairing window used by the Gen-2 node API."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(12))
    path = Path(private_dir) / "pairing_window.json"
    payload = {"code": code, "expires_unix": int(time.time()) + max(30, int(seconds)), "pairing_nonce": secrets.token_hex(16)}
    path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return code


def active_pairing_window(private_dir: Path, *, now: float | None = None) -> dict[str, Any] | None:
    """Return only a currently valid local pairing code for authenticated UI."""
    path = Path(private_dir) / "pairing_window.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    code = str(raw.get("code", "")).strip()
    expires_unix = int(raw.get("expires_unix", 0) or 0)
    current = time.time() if now is None else float(now)
    if not code or expires_unix <= current:
        return None
    return {"code": code, "expires_unix": expires_unix}


def ensure_active_master(store: Generation2Store) -> tuple[Any, ClusterState]:
    """Return the configured active master without recreating node-owned state.

    Generation 2 keeps identity/hardware in node.json and authority in
    cluster.json. config.toml is GlobalConfig only and must never be used to
    reconstruct physical node facts.
    """
    identity = store.node_identity()
    hardware = store.node_hardware()
    if identity is None or hardware is None:
        raise ValueError("Dieses CURNT ist noch nicht vollständig eingerichtet.")
    cluster = store.load_cluster()
    if cluster is None:
        raise ValueError("CURNT-Verbundzustand fehlt. cluster.json muss repariert oder aus einem Backup wiederhergestellt werden.")
    if cluster.active_master_id != identity.device_id:
        raise ValueError("Diese Aktion ist nur auf dem aktiven CURNT-Master verfügbar.")
    return identity, cluster

def discovery_payload(cluster_path: Path) -> dict[str, Any]:
    store = Generation2Store(_private_dir(cluster_path))
    identity, cluster = ensure_active_master(store)
    known = set(cluster.members)
    nodes = []
    for item in discover_devices(timeout=1.2):
        # Discovery is transport-level observation, not a second topology.
        # A device_id already present in the authenticated cluster is an
        # existing member and can never simultaneously be a pairing candidate.
        if item.device_id == identity.device_id or item.device_id in known:
            continue
        nodes.append({
            "device_id": item.device_id,
            "name": item.name,
            "room": item.room,
            "host": item.host,
            "port": item.port,
            "role": item.role,
            "version": item.version,
        })
    return {"nodes": nodes, "pairing_available": True}


def status_payload(cluster_path: Path) -> dict[str, Any]:
    store = Generation2Store(_private_dir(cluster_path))
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None:
        return {"role": "unconfigured", "nodes": []}
    if cluster is None:
        return {"role": store.local_role(), "nodes": [], "active_master_id": "", "master_epoch": 0}
    nodes = []
    for device_id, member in cluster.members.items():
        if device_id == identity.device_id:
            continue
        reported_version = str(member.version).strip()
        # A different reported version is merely pending. "updating" is only
        # valid while a real update transaction is known to be in progress.
        compatibility = member_compatibility(member)
        platform = compatibility.platform
        protocol_version = compatibility.protocol_version
        update_state = "pending" if compatibility.software_update_required else "current"
        ui_reachability = member_ui_reachability(member)
        nodes.append({
            "device_id": member.device_id,
            "name": member.name,
            "room": member.room,
            "role": member.role,
            "reachable": ui_reachability,
            "online": ui_reachability == "reachable",
            "version": member.version,
            "firmware_version": member.version if platform == "esp32" else "",
            "protocol_version": protocol_version,
            "master_protocol_version": NODE_PROTOCOL_VERSION,
            "runtime_release": int(getattr(member, "runtime_release", 0) or 0),
            "runtime_schema_max": int(getattr(member, "runtime_schema_max", 0) or 0),
            "master_version": VERSION,
            "update_state": update_state,
            "last_authenticated_contact": member.last_authenticated_contact,
        })
    local_cfg = store.display_config(identity.device_id)
    local_display_enabled = bool(dict(local_cfg.get("display", {})).get("enabled", True))
    display_total = 1 if local_display_enabled else 0
    display_online = display_total
    for member in cluster.members.values():
        if member.device_id == identity.device_id or member.role == "active":
            continue
        caps = NodeCapabilities.from_raw(member.capabilities)
        if not bool(caps.display.panel or (caps.display.width > 0 and caps.display.height > 0)):
            continue
        display_total += 1
        if member_ui_reachability(member) == "reachable":
            display_online += 1
    update_counts = {
        "current": sum(1 for node in nodes if node.get("update_state") == "current"),
        "updating": sum(1 for node in nodes if node.get("update_state") == "updating"),
        "pending": sum(1 for node in nodes if node.get("update_state") == "pending"),
    }
    return {
        "update_counts": update_counts,
        "cluster_id": cluster.cluster_id,
        "active_master_id": cluster.active_master_id,
        "standby_master_id": cluster.standby_master_id,
        "master_epoch": cluster.master_epoch,
        "display_total": display_total,
        "display_online": display_online,
        "broken_names": [],
        "nodes": nodes,
    }


def probe_devices(cluster_path: Path) -> dict[str, Any]:
    """Explicit user-requested connection test; never called by background maintenance."""
    store = Generation2Store(_private_dir(cluster_path))
    identity, cluster = ensure_active_master(store)
    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    results: dict[str, str] = {}
    for device_id, member in list(cluster.members.items()):
        if device_id == identity.device_id or member.role in {"active", "standby"} or not member.secret:
            continue
        try:
            MasterNodeClient(authority, timeout=2.0).probe(member)
            store.mutate_cluster(lambda current, did=device_id: current.record_authenticated_contact(did) or None)
            results[device_id] = "reachable"
        except Exception:
            # This endpoint is an explicit authenticated liveness check. A TCP/HTTP
            # response without a valid authenticated probe acknowledgement is not
            # sufficient to call the CURNT online.
            store.mutate_cluster(lambda current, did=device_id: current.mark_unreachable(did) or None)
            results[device_id] = "unreachable"
    return {"ok": True, "results": results, "status": status_payload(cluster_path)}


def pair_node(cluster_path: Path, values: dict[str, str]) -> PairedDevice:
    store = Generation2Store(_private_dir(cluster_path))
    identity, cluster = ensure_active_master(store)
    host = str(values.get("host", "")).strip()
    port = max(1, min(65535, int(values.get("port", "47772") or 47772)))
    code = str(values.get("pairing_code", "")).strip()
    if not host or not code:
        raise ValueError("CURNT-Adresse und Pairing-Code fehlen.")
    if "://" not in host:
        host = "http://" + host
    node_url = host.rstrip("/")
    # A manually entered host may already include a port.
    tail = node_url.rsplit("/", 1)[-1]
    if ":" not in tail:
        node_url += f":{port}"
    result = pair_remote(
        node_url=node_url, pairing_code=code, cluster_id=cluster.cluster_id,
        active_master_id=identity.device_id, master_epoch=cluster.master_epoch,
        timeout=5.0,
    )
    device_id = str(result.get("device_id", "")).strip()
    if not device_id or device_id == identity.device_id:
        raise ValueError("Ungültige Geräteidentität beim Pairing.")
    member = ClusterMember(
        device_id=device_id,
        name=str(result.get("name", "CURNT")).strip() or "CURNT",
        room=str(result.get("room", "")).strip(),
        role="satellite", host=node_url.replace("http://", "").replace("https://", "").split(":", 1)[0], port=port,
        secret=str(result.get("secret", "")).strip(),
        capabilities_revision=max(0, int(result.get("capabilities_revision", 0) or 0)),
        capabilities=dict(result.get("capabilities", {})) if isinstance(result.get("capabilities", {}), dict) else {},
        metadata_revision=max(1, int(result.get("metadata_revision", 1) or 1)),
        last_authenticated_contact=time.time(), reachable="reachable", version=str(result.get("version", "")).strip(),
    )
    def add(current: ClusterState) -> None:
        current.members[device_id] = member
    store.mutate_cluster(add)
    source = str(values.get("copy_from_device", "")).strip()
    from curnt.module_defaults import portable_display_profile, learn_module_defaults
    from curnt.module_sdk.registry import ModuleRegistry
    manifests = ModuleRegistry(store.private_dir / "modules").list()
    if source and store.load_display(source):
        source_cfg = store.display_config(source)
    else:
        local_cfg = store.display_config(identity.device_id)
        source_cfg = local_cfg if local_cfg else {"display_design": {"mode": "overview"}, "modules": {}}
    def _learn_defaults(current):
        updated = learn_module_defaults(current, source_cfg, manifests)
        current.clear(); current.update(updated)
    store.mutate_module_defaults(_learn_defaults)
    # A profile is presentation, never source hardware or source-specific
    # sensor/entity overrides. The target node remains hardware authority and
    # receives sensor defaults through the cluster-owned inheritance layer.
    display_cfg = portable_display_profile(source_cfg, manifests)
    caps = NodeCapabilities.from_raw(member.capabilities)
    has_display = bool(caps.display.panel or (caps.display.width > 0 and caps.display.height > 0))
    display_cfg["display"] = dict(display_cfg.get("display", {}))
    display_cfg["display"]["enabled"] = has_display
    store.save_display(device_id, display_cfg)
    # A newly paired node must learn the pre-authorized Standby as part of its
    # first real cluster conversation. Failure is not a half-pairing: the
    # desired trust remains on the master and is delivered on the next HELLO.
    cluster = store.load_cluster() or cluster
    if cluster.standby_master_id:
        standby = cluster.members.get(cluster.standby_master_id)
        if standby is not None:
            from curnt.gen2.standby import member_url
            standby_url = member_url(standby)
            if standby_url:
                try:
                    MasterNodeClient(Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch), timeout=4.0).authorize_standby(
                        member, cluster.standby_master_id, standby_url
                    )
                    def confirmed(current: ClusterState) -> None:
                        current.record_authenticated_contact(device_id)
                        current.members[device_id].standby_authorized_id = current.standby_master_id
                    store.mutate_cluster(confirmed)
                except Exception:
                    pass
    try:
        from curnt.gen2.standby import note_master_change
        note_master_change(store, critical=True)
    except Exception:
        pass
    return PairedDevice(device_id, member.name, member.room, member.host, member.port, member.version, member.capabilities)


def remove_node(cluster_path: Path, device_id: str) -> tuple[bool, bool]:
    store = Generation2Store(_private_dir(cluster_path))
    identity, cluster = ensure_active_master(store)
    device_id = str(device_id).strip()
    member = cluster.members.get(device_id)
    if member is None or device_id in {cluster.active_master_id, cluster.standby_master_id}:
        return False, False
    remote_unpaired = False
    if member.secret and member.reachable != "unreachable":
        try:
            MasterNodeClient(Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch), timeout=3.0).unpair(member)
            remote_unpaired = True
        except Exception:
            remote_unpaired = False
    store.mutate_cluster(lambda current: current.members.pop(device_id, None))
    store.archive_display(device_id)
    try:
        from curnt.gen2.standby import note_master_change
        note_master_change(store, critical=True)
    except Exception:
        pass
    return True, remote_unpaired
