from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from curnt.gen2.capabilities import NodeCapabilities
from curnt.version import NODE_PROTOCOL_VERSION, NODE_RUNTIME_SCHEMA_VERSION, VERSION


@dataclass(frozen=True)
class NodeCompatibility:
    platform: str
    protocol_version: int
    runtime_schema_max: int
    protocol_compatible: bool
    runtime_schema_compatible: bool
    software_update_required: bool

    @property
    def functionally_compatible(self) -> bool:
        return self.protocol_compatible and self.runtime_schema_compatible


def member_compatibility(member: Any) -> NodeCompatibility:
    capabilities = NodeCapabilities.from_raw(getattr(member, "capabilities", {}) or {})
    platform = capabilities.system.platform
    protocol_version = max(0, int(getattr(member, "protocol_version", 0) or 0))
    runtime_schema_max = max(0, int(getattr(member, "runtime_schema_max", 0) or 0))

    # A zero value means an older node did not advertise the field. Keep the
    # already established protocol-v3 compatibility contract instead of
    # inventing a firmware requirement from missing telemetry.
    protocol_compatible = protocol_version in {0, NODE_PROTOCOL_VERSION}
    runtime_schema_compatible = runtime_schema_max == 0 or runtime_schema_max >= NODE_RUNTIME_SCHEMA_VERSION

    if platform == "esp32":
        # ESP firmware has its own lifecycle. Firmware age is informational;
        # only an actually incompatible protocol/runtime capability requires it.
        software_update_required = not (protocol_compatible and runtime_schema_compatible)
    else:
        reported_version = str(getattr(member, "version", "") or "").strip()
        software_update_required = bool(reported_version and reported_version != VERSION)

    return NodeCompatibility(
        platform=platform,
        protocol_version=protocol_version,
        runtime_schema_max=runtime_schema_max,
        protocol_compatible=protocol_compatible,
        runtime_schema_compatible=runtime_schema_compatible,
        software_update_required=software_update_required,
    )
