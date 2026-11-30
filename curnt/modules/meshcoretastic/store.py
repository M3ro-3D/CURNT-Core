from __future__ import annotations
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import json
import fcntl
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from curnt.atomic_io import atomic_write_json
from .models import MeshMessage
from .channels import channel_key

RETENTION_DAYS = {"week": 7, "month": 31, "3months": 93, "6months": 186, "year": 366}
DEFAULT_RETENTION = "3months"
SCHEMA_VERSION = 3

class MeshMessageStore:
    """SQLite-backed master-side MeshCore archive and outbox.

    The companion queue is transport, never history. A received message is
    synchronously committed here before the runtime publishes it to CURNT.
    Direct messages are never age-pruned; channel retention is configurable.
    """
    def __init__(self, private_dir: Path, limit: int | None = None):
        self.private_dir = Path(private_dir)
        self.path = self.private_dir / "meshcoretastic_messages.sqlite3"
        self.legacy_path = self.private_dir / "meshcoretastic_messages.json"
        self.settings_path = self.private_dir / "meshcoretastic_app.json"
        self.lock_path = self.private_dir / "meshcoretastic_messages.lock"
        self.private_dir.mkdir(parents=True, exist_ok=True)
        with self._lock():
            self._ensure_database()
            self._migrate_legacy_json()

    @contextmanager
    def _lock(self):
        self.private_dir.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=15.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=15000")
        return con

    def _ensure_database(self):
        with self._connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    type TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    text TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    received_at TEXT,
                    channel_id TEXT,
                    channel_name TEXT,
                    channel_index INTEGER,
                    snr REAL,
                    rssi REAL,
                    protocol_data TEXT NOT NULL DEFAULT '{}',
                    target_device_ids TEXT NOT NULL DEFAULT '[]',
                    direct_peer TEXT NOT NULL DEFAULT '',
                    outgoing INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_mesh_received ON messages(received_at, timestamp);
                CREATE INDEX IF NOT EXISTS idx_mesh_channel ON messages(type, channel_id, received_at, timestamp);
                CREATE INDEX IF NOT EXISTS idx_mesh_type ON messages(type, received_at, timestamp);
                CREATE INDEX IF NOT EXISTS idx_mesh_direct_peer ON messages(type, direct_peer, received_at, timestamp);
            """)
            columns={str(r["name"]) for r in con.execute("PRAGMA table_info(messages)")}
            if "channel_index" not in columns:
                con.execute("ALTER TABLE messages ADD COLUMN channel_index INTEGER")
            # One-time repair of the old slot-as-identity model. Only hashtag/Public
            # histories are safe to migrate by name; private legacy channels are
            # deliberately left untouched because equal display names are not identity.
            migrated=con.execute("SELECT value FROM meta WHERE key='channel_identity_v2'").fetchone()
            if migrated is None:
                rows=con.execute("SELECT message_id,channel_id,channel_name,protocol_data FROM messages WHERE type='channel'").fetchall()
                for row in rows:
                    name=str(row["channel_name"] or "").strip()
                    if not (name.startswith("#") or name.lstrip("#").casefold()=="public"):
                        continue
                    key=channel_key(name)
                    if not key:
                        continue
                    try: pdata=json.loads(row["protocol_data"] or "{}")
                    except Exception: pdata={}
                    old=str(row["channel_id"] or "")
                    idx=pdata.get("channel_index", pdata.get("channel_idx", old if old.isdigit() else None))
                    try: idx=int(idx) if idx is not None else None
                    except (TypeError,ValueError): idx=None
                    pdata["channel_key"]=key
                    if idx is not None: pdata["channel_index"]=idx
                    con.execute("UPDATE messages SET channel_id=?, channel_index=?, protocol_data=? WHERE message_id=?", (key,idx,json.dumps(pdata,ensure_ascii=False,separators=(",",":")),row["message_id"]))
                con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('channel_identity_v2','1')")
            # rc83 could classify a Companion slot named Public as private when
            # that slot exposed a non-hashtag secret. Public is one canonical
            # conversation regardless of its current slot/secret. Repair those
            # rows once and keep the transport slot separately.
            public_fixed=con.execute("SELECT value FROM meta WHERE key='channel_identity_v3_public'").fetchone()
            if public_fixed is None:
                rows=con.execute("SELECT message_id,protocol_data FROM messages WHERE type='channel' AND lower(ltrim(coalesce(channel_name,''),'#'))='public'").fetchall()
                for row in rows:
                    try: pdata=json.loads(row["protocol_data"] or "{}")
                    except Exception: pdata={}
                    pdata["channel_key"]='hashtag:public'
                    con.execute("UPDATE messages SET channel_id=?, protocol_data=? WHERE message_id=?", ('hashtag:public',json.dumps(pdata,ensure_ascii=False,separators=(",",":")),row["message_id"]))
                con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('channel_identity_v3_public','1')")
            con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    @staticmethod
    def _from_legacy(x: dict) -> MeshMessage:
        return MeshMessage(**{**x,
            "timestamp": datetime.fromisoformat(str(x["timestamp"])),
            "received_at": datetime.fromisoformat(str(x["received_at"])) if x.get("received_at") else None,
            "target_device_ids": tuple(x.get("target_device_ids", ())),
        })

    def _migrate_legacy_json(self):
        if not self.legacy_path.exists():
            return
        try:
            raw = json.loads(self.legacy_path.read_text(encoding="utf-8"))
            messages = [self._from_legacy(x) for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []
        except Exception:
            # Never destroy the only copy if the old archive cannot be parsed.
            return
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            for message in messages:
                self._insert(con, message)
            con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_json_migrated','1')")
            con.commit()
        # SQLite is now the single message truth. Remove the legacy archive only
        # after the transaction committed successfully.
        try:
            self.legacy_path.unlink()
        except FileNotFoundError:
            pass

    @staticmethod
    def _insert(con, message: MeshMessage):
        pdata = dict(message.protocol_data or {})
        outgoing = bool(pdata.get("outgoing", False))
        direct_peer = str(pdata.get("contact_prefix") or ("" if outgoing else pdata.get("pubkey_prefix", ""))).strip().lower() if message.type == "direct" else ""
        con.execute("""INSERT OR IGNORE INTO messages
            (message_id,source,type,sender,text,timestamp,received_at,channel_id,channel_name,channel_index,snr,rssi,protocol_data,target_device_ids,direct_peer,outgoing)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            message.message_id, message.source, message.type, message.sender, message.text,
            message.timestamp.isoformat(), message.received_at.isoformat() if message.received_at else None,
            message.channel_id, message.channel_name, message.channel_index, message.snr, message.rssi,
            json.dumps(dict(message.protocol_data or {}), ensure_ascii=False, separators=(",", ":")),
            json.dumps(list(message.target_device_ids or ()), ensure_ascii=False, separators=(",", ":")), direct_peer, 1 if outgoing else 0,
        ))

    @staticmethod
    def _row(row) -> MeshMessage:
        return MeshMessage(
            message_id=row["message_id"], source=row["source"], type=row["type"], sender=row["sender"], text=row["text"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            received_at=datetime.fromisoformat(row["received_at"]) if row["received_at"] else None,
            channel_id=row["channel_id"], channel_name=row["channel_name"], channel_index=row["channel_index"] if "channel_index" in row.keys() else None, snr=row["snr"], rssi=row["rssi"],
            protocol_data=json.loads(row["protocol_data"] or "{}"),
            target_device_ids=tuple(json.loads(row["target_device_ids"] or "[]")),
        )

    def app_settings(self) -> dict:
        try: raw = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError): raw = {}
        return dict(raw) if isinstance(raw, dict) else {}

    def _write_app_settings(self, raw: dict) -> None:
        atomic_write_json(self.settings_path, dict(raw), mode=0o600, preserve_owner=True)

    def retention(self) -> str:
        raw = self.app_settings()
        value = str(raw.get("channel_retention", DEFAULT_RETENTION))
        return value if value in RETENTION_DAYS else DEFAULT_RETENTION

    def set_retention(self, value: str) -> None:
        if value not in RETENTION_DAYS:
            raise ValueError("Ungültige Aufbewahrungsdauer.")
        with self._lock():
            raw = self.app_settings(); raw["channel_retention"] = value
            self._write_app_settings(raw)
            self._prune_locked()

    @staticmethod
    def _send_defaults(raw: dict) -> dict:
        scope = str(raw.get("scope", "") or "").strip().lower()
        try: size = int(raw.get("path_hash_size", 1) or 1)
        except (TypeError, ValueError): size = 1
        return {"scope": scope, "path_hash_size": size if size in {1, 2, 3} else 1}

    def global_send_defaults(self) -> dict:
        return self._send_defaults(dict(self.app_settings().get("send_defaults", {}) or {}))

    def set_global_send_defaults(self, scope: str, path_hash_size: int) -> None:
        size = int(path_hash_size)
        if size not in {1, 2, 3}: raise ValueError("Path-Hash-Größe muss 1, 2 oder 3 Byte sein.")
        with self._lock():
            raw=self.app_settings(); raw["send_defaults"]={"scope":str(scope or "").strip().lower(),"path_hash_size":size}
            self._write_app_settings(raw)

    def conversation_send_settings(self, kind: str, target: str) -> dict:
        raw=self.app_settings(); key=f"{str(kind)}:{str(target).lower()}"
        overrides=dict(dict(raw.get("send_overrides", {}) or {}).get(key, {}) or {})
        defaults=self.global_send_defaults()
        if not overrides.get("enabled", False): return {**defaults, "inherit": True}
        values=self._send_defaults(overrides)
        return {**values, "inherit": False}

    def set_conversation_send_settings(self, kind: str, target: str, *, inherit: bool, scope: str = "", path_hash_size: int = 1) -> None:
        if kind not in {"channel", "direct"} or not str(target).strip(): raise ValueError("Ungültiges MeshCore-Ziel.")
        size=int(path_hash_size)
        if size not in {1,2,3}: raise ValueError("Path-Hash-Größe muss 1, 2 oder 3 Byte sein.")
        key=f"{kind}:{str(target).strip().lower()}"
        with self._lock():
            raw=self.app_settings(); overrides=dict(raw.get("send_overrides", {}) or {})
            if inherit: overrides.pop(key, None)
            else: overrides[key]={"enabled":True,"scope":str(scope or "").strip().lower(),"path_hash_size":size}
            raw["send_overrides"]=overrides; self._write_app_settings(raw)

    def _cutoff(self, now: datetime | None = None) -> str:
        now = now or datetime.now(timezone.utc)
        return (now - timedelta(days=RETENTION_DAYS[self.retention()])).isoformat()

    def _prune_locked(self, now: datetime | None = None) -> int:
        cutoff = self._cutoff(now)
        with self._connect() as con:
            cur = con.execute("DELETE FROM messages WHERE type='channel' AND COALESCE(received_at,timestamp) < ?", (cutoff,))
            return max(0, int(cur.rowcount or 0))

    def load(self) -> list[MeshMessage]:
        cutoff = self._cutoff()
        with self._connect() as con:
            rows = con.execute("""SELECT * FROM messages
                WHERE type!='channel' OR COALESCE(received_at,timestamp) >= ?
                ORDER BY COALESCE(received_at,timestamp), message_id""", (cutoff,)).fetchall()
        return [self._row(row) for row in rows]

    def prune(self) -> int:
        with self._lock():
            return self._prune_locked()

    def delete_conversation(self, kind: str, target: str) -> int:
        """Delete only local message history for one chat.

        Contact/channel configuration and per-chat send/light settings are not
        message history and deliberately survive this operation.
        """
        kind = str(kind or "").strip().lower()
        target = str(target or "").strip().lower()
        if kind not in {"channel", "direct"} or not target:
            raise ValueError("Ungültiger MeshCore-Chat.")
        column = "channel_id" if kind == "channel" else "direct_peer"
        with self._lock(), self._connect() as con:
            cur = con.execute(f"DELETE FROM messages WHERE type=? AND {column}=?", (kind, target))
            con.commit()
            return max(0, int(cur.rowcount or 0))

    def append(self, message: MeshMessage) -> bool:
        with self._lock(), self._connect() as con:
            before = con.total_changes
            self._insert(con, message)
            con.commit()
            return con.total_changes > before

    def update_protocol(self, message_id: str, **values) -> bool:
        with self._lock(), self._connect() as con:
            row = con.execute("SELECT protocol_data FROM messages WHERE message_id=?", (message_id,)).fetchone()
            if row is None:
                return False
            try: pdata = json.loads(row["protocol_data"] or "{}")
            except Exception: pdata = {}
            pdata.update(values)
            cur = con.execute("UPDATE messages SET protocol_data=? WHERE message_id=?", (json.dumps(pdata, ensure_ascii=False, separators=(",", ":")), message_id))
            con.commit()
            return bool(cur.rowcount)

    def outgoing(self) -> list[MeshMessage]:
        with self._connect() as con:
            rows = con.execute("SELECT * FROM messages WHERE outgoing=1 ORDER BY COALESCE(received_at,timestamp),message_id").fetchall()
        return [self._row(row) for row in rows]

    def pending_outbox(self) -> list[MeshMessage]:
        # JSON1 is not assumed; decode the small outgoing set in Python.
        with self._connect() as con:
            rows = con.execute("SELECT * FROM messages WHERE outgoing=1 ORDER BY COALESCE(received_at,timestamp),message_id").fetchall()
        out = []
        for row in rows:
            item = self._row(row); pdata = dict(item.protocol_data or {})
            if bool(pdata.get("outgoing", False)) and str(pdata.get("delivery_status", "")) in {"pending", "waiting_contact"}:
                out.append(item)
        return out

    def page(self, kind: str, target: str, *, limit: int = 50, before: str = "") -> list[MeshMessage]:
        limit = max(1, min(100, int(limit)))
        cutoff = self._cutoff()
        clauses = ["(type!='channel' OR COALESCE(received_at,timestamp)>=?)"]
        params: list[object] = [cutoff]
        if kind == "channel":
            clauses += ["type='channel'", "channel_id=?"]
            params.append(str(target))
        elif kind == "direct":
            clauses += ["type='direct'", "direct_peer=?"]
            params.append(str(target).strip().lower())
        else:
            return []
        if before:
            clauses.append("COALESCE(received_at,timestamp) < ?")
            params.append(before)
        # Fetch backwards for efficient pagination, then restore chronological order.
        params.append(limit)
        with self._connect() as con:
            rows = con.execute("SELECT * FROM messages WHERE " + " AND ".join(clauses) + " ORDER BY COALESCE(received_at,timestamp) DESC, message_id DESC LIMIT ?", params).fetchall()
        items = [self._row(row) for row in rows]
        items.reverse()
        return items

    def latest_incoming_channel_heads(self) -> dict[str, dict[str, str]]:
        """Return the newest received (not locally sent) message per channel.

        Used by the web UI for lightweight unread markers. This is deliberately
        read-only presentation state; it does not create a second read/unread
        truth in the message archive.
        """
        cutoff = self._cutoff()
        with self._connect() as con:
            rows = con.execute("""
                SELECT channel_id, message_id, COALESCE(received_at,timestamp) AS stamp
                FROM messages m
                WHERE type='channel' AND outgoing=0
                  AND COALESCE(received_at,timestamp) >= ?
                  AND NOT EXISTS (
                    SELECT 1 FROM messages newer
                    WHERE newer.type='channel' AND newer.outgoing=0
                      AND newer.channel_id=m.channel_id
                      AND (COALESCE(newer.received_at,newer.timestamp) > COALESCE(m.received_at,m.timestamp)
                           OR (COALESCE(newer.received_at,newer.timestamp) = COALESCE(m.received_at,m.timestamp)
                               AND newer.message_id > m.message_id))
                  )
                ORDER BY channel_id
            """, (cutoff,)).fetchall()
        return {str(row["channel_id"]): {"id": str(row["message_id"]), "time": str(row["stamp"])} for row in rows if row["channel_id"] is not None}

    def since(self, kind: str, target: str, after: str, *, after_id: str = "", limit: int = 100) -> list[MeshMessage]:
        """Return newer messages for one chat, chronologically.

        This is intentionally conversation-scoped so the web chat can update
        incrementally without reloading unrelated MeshCore history.
        """
        limit = max(1, min(200, int(limit)))
        cutoff = self._cutoff()
        clauses = ["(type!='channel' OR COALESCE(received_at,timestamp)>=?)"]
        params: list[object] = [cutoff]
        if kind == "channel":
            clauses += ["type='channel'", "channel_id=?"]
            params.append(str(target))
        elif kind == "direct":
            clauses += ["type='direct'", "direct_peer=?"]
            params.append(str(target).strip().lower())
        else:
            return []
        if after:
            if after_id:
                clauses.append("(COALESCE(received_at,timestamp) > ? OR (COALESCE(received_at,timestamp) = ? AND message_id > ?))")
                params.extend([after, after, after_id])
            else:
                clauses.append("COALESCE(received_at,timestamp) > ?")
                params.append(after)
        params.append(limit)
        with self._connect() as con:
            rows = con.execute("SELECT * FROM messages WHERE " + " AND ".join(clauses) + " ORDER BY COALESCE(received_at,timestamp), message_id LIMIT ?", params).fetchall()
        return [self._row(row) for row in rows]
