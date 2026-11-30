from __future__ import annotations
from datetime import datetime
from pathlib import Path
from typing import Mapping
from .store import MeshMessageStore

COLORS = {
    "red": [255,0,0,0], "green": [0,255,0,0], "blue": [0,0,255,0],
    "yellow": [255,180,0,0], "white": [0,0,0,255], "purple": [180,0,255,0],
    "cyan": [0,220,255,0],
}

def _rules(cfg: Mapping[str, object]) -> list[dict]:
    raw=cfg.get("lighting_rules", [])
    return [dict(x) for x in raw if isinstance(x, Mapping)] if isinstance(raw, list) else []

def enabled_rules(cfg: Mapping[str, object]) -> list[dict]:
    """Return only explicitly enabled MeshCore lighting rules.

    Fail closed: missing, malformed and disabled entries can never create a
    lighting intent.
    """
    return [rule for rule in _rules(cfg) if rule.get("enabled") is True]

def lighting_enabled(cfg: Mapping[str, object]) -> bool:
    return bool(enabled_rules(cfg))

def rule_for_message(cfg: Mapping[str, object], msg) -> dict | None:
    key = "direct" if msg.type == "direct" else f"channel:{msg.channel_id}"
    legacy = None if msg.type == "direct" or msg.channel_index is None else f"channel:{msg.channel_index}"
    for rule in enabled_rules(cfg):
        if str(rule.get("source", "")) in ({key, legacy} if legacy else {key}):
            color=str(rule.get("color", "white")).lower()
            if color not in COLORS: color="white"
            return {**rule, "color": color}
    return None

def select_for_overview(data: Mapping[str, object], now: datetime):
    from .module import MeshCoreTasticModule
    cfg=dict(dict(data.get("modules",{})).get("meshcoretastic",{}))
    items=MeshCoreTasticModule()._recent(data, now)
    candidates=[]
    for msg in items:
        rule=rule_for_message(cfg,msg)
        if rule:
            candidates.append((int(rule.get("priority",0) or 0), msg.received_at or msg.timestamp, msg, rule))
    if not candidates: return None
    _,_,msg,rule=max(candidates,key=lambda x:(x[0],x[1]))
    return msg,rule

def command_for(msg, rule: Mapping[str, object], *, mode: str) -> dict:
    effect=str(rule.get("effect", "pulse") or "pulse").strip().lower()
    source=("direct" if msg.type == "direct" else f"channel:{msg.channel_id}")
    if effect == "peak":
        return {
            "command":"temporary_peak", "color":COLORS[str(rule.get("color","white"))],
            "brightness":80, "duration_seconds":1.0,
            "timeline_key":f"meshcore:{msg.message_id}:{mode}:peak", "meshcore_source":source,
        }
    seconds_key="curnt_seconds" if mode=="curnt" else "overview_seconds"
    seconds=max(1,min(3600,int(rule.get(seconds_key,60) or 60)))
    return {
        "command":"temporary_pulse", "color":COLORS[str(rule.get("color","white"))],
        "min_brightness":10, "max_brightness":80, "duration_seconds":seconds,
        "timeline_key":f"meshcore:{msg.message_id}:{mode}:pulse", "meshcore_source":source,
    }
