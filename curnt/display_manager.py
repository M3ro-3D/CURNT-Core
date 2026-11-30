from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from curnt.gen2.context import build_display_context
from curnt.gen2.state import ClusterMember, Generation2Store, NodeHardware
from curnt.presentation_runtime import regular_view


from curnt.gen2.config_partition import global_config_only


@dataclass(frozen=True)
class DisplayTarget:
    device_id: str
    kind: str  # local | remote
    name: str
    room: str
    config: dict[str, Any]
    capabilities: dict[str, Any]
    member: ClusterMember | None = None


class DisplayManager:
    """Generation-2 view of display topology.

    This class owns no persistent topology.  `Generation2Store` owns cluster,
    node and per-device DisplayConfig; this object only builds runtime contexts.
    """

    def __init__(self, store: Generation2Store, base_config: dict[str, Any]):
        self.store = store
        self.base_config = base_config
        identity, hardware, _, _ = store.require_node()
        self.identity = identity
        self.hardware = hardware
        # A master runtime may never synthesize presentation truth from
        # GlobalConfig. Fresh setup creates this DisplayConfig explicitly.
        store.require_display_config(identity.device_id)

    def _global_config(self) -> dict[str, Any]:
        # GlobalConfig must not contain a hidden fallback copy of per-display
        # truth. Copy only surviving global roots; per-display/physical roots
        # are discarded by the canonical Gen-2 partition helper.
        return global_config_only(self.base_config)

    def _target(
        self,
        device_id: str,
        *,
        kind: str,
        member: ClusterMember | None,
        hardware: NodeHardware | None = None,
        display_cfg: dict[str, Any] | None = None,
        global_config: dict[str, Any] | None = None,
        module_defaults: dict[str, Any] | None = None,
    ) -> DisplayTarget:
        if display_cfg is None:
            display_cfg = self.store.require_display_config(device_id)
        if global_config is None:
            global_config = self._global_config()
        capabilities = hardware.capabilities() if hardware is not None else dict(member.capabilities if member else {})
        context = build_display_context(
            device_id=device_id,
            global_config=global_config,
            display_config=display_cfg,
            capabilities=capabilities,
            module_defaults=(self.store.load_module_defaults() if hasattr(self.store, "load_module_defaults") else {}) if module_defaults is None else module_defaults,
        )
        if kind == "local":
            name, room = self.identity.name, self.identity.room
        else:
            name = member.name if member else "CURNT"
            room = member.room if member else ""
        return DisplayTarget(device_id, kind, name, room, context.config, capabilities, member)

    def targets(self, *, include_unreachable: bool = False) -> list[DisplayTarget]:
        # One topology pass owns one GlobalConfig partition and one ClusterState
        # read. This method sits on HA-event/runtime hot paths, so do not repeat
        # disk reads or deep-copy discarded config roots for each target.
        cluster = self.store.load_cluster()
        role = self.store.local_role(cluster=cluster)
        global_config = self._global_config()
        module_defaults = self.store.load_module_defaults() if hasattr(self.store, "load_module_defaults") else {}
        targets: list[DisplayTarget] = []
        local_display_cfg = self.store.require_display_config(self.identity.device_id)
        local_enabled = bool(dict(local_display_cfg.get("display", {})).get("enabled", True))
        if role not in {"satellite", "standby"} and local_enabled:
            targets.append(self._target(
                self.identity.device_id, kind="local", member=None, hardware=self.hardware,
                display_cfg=local_display_cfg, global_config=global_config, module_defaults=module_defaults,
            ))

        if cluster is None or cluster.active_master_id != self.identity.device_id:
            return targets
        for device_id, member in cluster.members.items():
            # A passive standby is still a normal display node until takeover.
            # Only the active master itself is excluded from remote targets.
            if device_id == self.identity.device_id or member.role == "active":
                continue
            if (member.reachable == "unreachable" and not include_unreachable) or not member.secret:
                continue
            targets.append(self._target(
                device_id, kind="remote", member=member, global_config=global_config, module_defaults=module_defaults,
            ))
        return targets

    def local_target(self) -> DisplayTarget | None:
        return next((item for item in self.targets() if item.kind == "local"), None)

    def remote_targets(self, *, include_unreachable: bool = False) -> list[DisplayTarget]:
        return [item for item in self.targets(include_unreachable=include_unreachable) if item.kind == "remote"]

    @staticmethod
    def view_for(target: DisplayTarget, now: datetime) -> str:
        return regular_view(target.config, now)

    @property
    def is_headless(self) -> bool:
        return self.local_target() is None
