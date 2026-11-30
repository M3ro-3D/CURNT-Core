from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping
from curnt.models import OverviewNotification
from curnt.modules.base import ModuleSettings
from .store import MeshMessageStore

SYNTHETIC_STATE_ID = "curnt.meshcoretastic_new_message"

class MeshCoreTasticModule:
    id="meshcoretastic"; entity_keys=(); entity_prefixes=(); default_visibility_seconds=60
    supports_overview=True; supports_curnt=True; supports_notification=True
    conditional_display=True
    def settings(self, config: Mapping[str,object]) -> ModuleSettings:
        values=dict(config); values.setdefault("enabled",False); values.setdefault("visibility_seconds",self.default_visibility_seconds); values.setdefault("interrupts",True)
        return ModuleSettings.from_mapping(values)
    def intrinsic_conditions(self, config):
        return ({"entity_id": SYNTHETIC_STATE_ID, "attribute":"state", "operator":"eq", "value":"on"},)
    @staticmethod
    def _matching(msg, cfg):
        if msg.type=="direct": return bool(cfg.get("receive_direct",True))
        if msg.type!="channel" or not bool(cfg.get("receive_channels",True)): return False
        selected={str(x) for x in cfg.get("channel_ids",[]) if str(x)}
        return not selected or str(msg.channel_id) in selected or (msg.channel_index is not None and str(msg.channel_index) in selected)
    def _recent(self, data, now):
        raw=dict(data or {}); private=raw.get("_private_dir")
        if not private: return []
        cfg=dict(dict(raw.get("modules",{})).get(self.id,{}))
        seconds=max(30,min(3600,int(cfg.get("overview_message_seconds",300) or 300)))
        now_utc=now.astimezone(timezone.utc) if getattr(now,"tzinfo",None) else now.replace(tzinfo=timezone.utc)
        out=[]
        for msg in MeshMessageStore(Path(str(private))).load():
            # Old inbox entries deliberately have no received_at and must not
            # become "new" merely because CURNT was upgraded/restarted.
            stamp=msg.received_at
            if stamp is None:
                continue
            stamp=stamp.astimezone(timezone.utc) if getattr(stamp,"tzinfo",None) else stamp.replace(tzinfo=timezone.utc)
            if 0 <= (now_utc-stamp).total_seconds() <= seconds and self._matching(msg,cfg): out.append(msg)
        out.sort(key=lambda item: item.received_at or item.timestamp, reverse=True)
        layout = str(cfg.get("overview_message_layout", "compact")).strip().lower()
        limit = 3 if layout == "detailed" else 5
        return out[:limit]
    def overview_has_content(self, states, entities, *, view, now, render_context=None):
        data = getattr(render_context, "runtime_data", None) if render_context is not None else None
        return bool(self._recent(data, now))
    def overview_entries(self, data, now):
        raw=dict(data or {})
        cfg=dict(dict(raw.get("modules",{})).get(self.id,{}))
        layout=str(cfg.get("overview_message_layout", "compact")).strip().lower()
        if layout not in {"compact", "detailed"}: layout="compact"
        entries=[]
        for msg in self._recent(data, now):
            source=("#"+msg.channel_name.lstrip("#")) if msg.type=="channel" else (msg.sender or "Direkt")
            text=" ".join(str(msg.text or "").split())
            if msg.type == "channel" and msg.sender and text.startswith(str(msg.sender) + ":"):
                text=text[len(str(msg.sender))+1:].strip()
            stamp=msg.received_at or msg.timestamp
            local_time=stamp.astimezone(now.tzinfo).strftime("%H:%M") if getattr(now,"tzinfo",None) and getattr(stamp,"tzinfo",None) else stamp.strftime("%H:%M")
            entries.append({"source": source, "text": text, "time": local_time, "layout": layout})
        return tuple(entries[:3] if layout == "detailed" else entries[:5])
    def overview_lines(self, data, now):
        # Compatibility surface for older renderers/tests. Detailed rendering uses
        # overview_entries so source/time and message can own separate lines.
        entries=self.overview_entries(data, now)
        if entries and entries[0].get("layout") == "detailed":
            return tuple(f"{item['time']} {item['source']} · {item['text']}" for item in entries[:3])
        return tuple(f"{item['source']} · {item['text']}".strip() for item in entries[:5])
    def notification(self, states, entities, now, *, data=None, design="overview", view="day"):
        items=self._recent(data,now)
        if not items: return None
        lines=[]
        for msg in items:
            source=("#"+msg.channel_name.lstrip("#")) if msg.type=="channel" else (msg.sender or "Direkt")
            text=" ".join(str(msg.text or "").split())
            lines.append(f"{source}  {text}".strip())
        return OverviewNotification(kind="message",source="MeshCore",text=lines[0][:180],lines=tuple(lines[:5]))
    def notification_updated_at(self, states, entities, now, *, data=None):
        state = states.get(SYNTHETIC_STATE_ID) if hasattr(states, "get") else None
        raw = str(getattr(state, "attributes", {}).get("latest_received_at", "") or "") if state is not None else ""
        if raw:
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                pass
        items=self._recent(data, now) if data is not None else []
        return (items[0].received_at or items[0].timestamp) if items else None
