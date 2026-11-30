from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping

def section(raw: Mapping[str, Any] | None, name: str) -> dict[str, Any]:
    payload = raw if isinstance(raw, Mapping) else {}
    value = payload.get(name, {})
    return dict(value) if isinstance(value, Mapping) else {}

@dataclass(frozen=True)
class DisplayCapabilities:
    raw: dict[str, Any]
    panel: str=""
    orientation: str=""
    width: int=0
    height: int=0
    minimum_refresh_seconds: int=0
    @classmethod
    def from_raw(cls, raw: Mapping[str,Any] | None):
        v=section(raw,"display")
        return cls(v, str(v.get("panel","") or ""),str(v.get("orientation","") or ""),
                   max(0,int(v.get("width",0) or 0)),max(0,int(v.get("height",0) or 0)),
                   max(0,int(v.get("minimum_refresh_seconds",0) or 0)))

@dataclass(frozen=True)
class SystemCapabilities:
    raw: dict[str, Any]
    platform: str="raspberry_pi"
    update_transport: str="curnt"
    @classmethod
    def from_raw(cls, raw: Mapping[str,Any] | None):
        v=section(raw,"system")
        return cls(v, str(v.get("platform","raspberry_pi") or "raspberry_pi").strip().lower(),
                   str(v.get("update_transport","curnt") or "curnt").strip().lower())

@dataclass(frozen=True)
class LightingCapabilities:
    raw: dict[str, Any]
    present: bool=False
    type: str=""
    addressable: bool=False
    @classmethod
    def from_raw(cls, raw: Mapping[str,Any] | None):
        v=section(raw,"lighting")
        return cls(v, bool(v.get("present",False)), str(v.get("type","") or "").strip().lower(),
                   bool(v.get("addressable",False)))

@dataclass(frozen=True)
class InputCapabilities:
    raw: dict[str, Any]
    buttons: int = 0
    actions: tuple[str, ...] = ()
    wake_actions: tuple[str, ...] = ()
    @classmethod
    def from_raw(cls, raw: Mapping[str,Any] | None):
        value = section(raw,"input")
        def normalized(name: str) -> tuple[str, ...]:
            items = value.get(name, ())
            if not isinstance(items, (list, tuple, set)):
                return ()
            allowed = {"previous", "next", "select", "back", "context_action"}
            return tuple(dict.fromkeys(str(item).strip().lower() for item in items if str(item).strip().lower() in allowed))
        return cls(value, max(0, int(value.get("buttons", 0) or 0)), normalized("actions"), normalized("wake_actions"))

@dataclass(frozen=True)
class NodeCapabilities:
    raw: dict[str, Any]
    display: DisplayCapabilities
    system: SystemCapabilities
    lighting: LightingCapabilities
    input: InputCapabilities
    @classmethod
    def from_raw(cls, raw: Mapping[str,Any] | None):
        payload=dict(raw) if isinstance(raw,Mapping) else {}
        return cls(payload, DisplayCapabilities.from_raw(payload), SystemCapabilities.from_raw(payload),
                   LightingCapabilities.from_raw(payload), InputCapabilities.from_raw(payload))
