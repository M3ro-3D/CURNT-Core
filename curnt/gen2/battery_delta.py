"""Authenticated append-only battery history replication, without CSV regeneration.

A full DR snapshot establishes the baseline. Deltas carry byte offsets and a
SHA-256 prefix proof; the standby refuses any non-prefix history.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import tempfile
from pathlib import Path

from curnt.gen2.disaster_recovery import DisasterRecoveryError, _sync_directory

MAX_DELTA_BYTES = 1_000_000
# Bound each transport request, not the accumulated backlog.
MAX_DELTA_PAYLOAD = 1_500_000
CURSOR_NAME = "battery_delta_cursor.json"


def mark_battery_dirty(store) -> int:
    identity = store.node_identity()
    cluster = store.load_cluster()
    if not identity or not cluster or cluster.active_master_id != identity.device_id:
        return 0
    def mutate(current):
        current.backup_revision += 1
        # Preserve a pending configuration change: only battery-only revisions
        # can use the lightweight path.
        if (current.battery_only_revision == current.backup_revision - 1 or
                current.backup_revision - 1 == current.standby_confirmed_backup_revision):
            current.battery_only_revision = current.backup_revision
        return current.backup_revision
    _, revision = store.mutate_cluster(mutate)
    return int(revision)


def _files(root: Path):
    base = root / "battery_history"
    return sorted(p for p in base.glob("*.jsonl") if p.is_file() and not p.is_symlink()) if base.is_dir() else []


def _digest(path: Path, size: int) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        left = size
        while left:
            data = f.read(min(left, 1024 * 1024))
            if not data:
                raise DisasterRecoveryError("Akkudatei wurde während der Übertragung verkürzt.")
            h.update(data)
            left -= len(data)
    return h.hexdigest()


def save_cursor(root: Path) -> None:
    """Call after a successfully acknowledged full snapshot, never before."""
    root = Path(root)
    rows = {p.name: {"size": p.stat().st_size, "hash": _digest(p, p.stat().st_size)} for p in _files(root)}
    target = root / CURSOR_NAME
    fd, temp = tempfile.mkstemp(prefix=".battery-cursor-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rows, f)
            f.flush(); os.fsync(f.fileno())
        os.replace(temp, target)
        _sync_directory(root)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def create_delta(root: Path, *, revision: int) -> bytes:
    """Build one bounded, newline-aligned chunk from an arbitrarily large backlog.

    A successful acknowledgement advances the durable cursor; subsequent calls
    continue at that exact byte offset. A chunk may contain only one file.
    """
    root = Path(root)
    cursor_path = root / CURSOR_NAME
    if not cursor_path.is_file():
        raise DisasterRecoveryError("Kein bestätigter Batterie-Basisstand für inkrementelle Sicherung.")
    cursor = json.loads(cursor_path.read_text(encoding="utf-8"))
    for path in _files(root):
        old = cursor.get(path.name, {"size": 0, "hash": hashlib.sha256(b"").hexdigest()})
        start = int(old["size"])
        size = path.stat().st_size
        if size < start or _digest(path, start) != old["hash"]:
            raise DisasterRecoveryError("Batteriehistorie wurde verändert; Differenzabgleich verweigert.")
        if size == start:
            continue
        with path.open("rb") as f:
            f.seek(start)
            data = f.read(min(size - start, MAX_DELTA_BYTES))
            # Only commit complete JSONL records, never a partial last line.
            last_newline = data.rfind(b"\n")
            if last_newline < 0:
                raise DisasterRecoveryError("Ein einzelner Batterie-Messpunkt überschreitet das Differenzlimit.")
            data = data[:last_newline + 1]
        end = start + len(data)
        # Recheck the prefix after reading the chunk to catch concurrent edits.
        if _digest(path, start) != old["hash"]:
            raise DisasterRecoveryError("Batteriehistorie wurde während des Abgleichs verändert.")
        end_hash = _digest(path, end)
        row = {"name": path.name, "offset": start, "prefix_sha256": old["hash"],
               "end_sha256": end_hash, "data": base64.b64encode(data).decode("ascii")}
        payload = json.dumps({"format": 1, "revision": int(revision), "files": [row]}, separators=(",", ":")).encode()
        if len(payload) > MAX_DELTA_PAYLOAD:
            raise DisasterRecoveryError("Batterie-Differenz überschreitet das Übertragungslimit.")
        return payload
    return json.dumps({"format": 1, "revision": int(revision), "files": []}, separators=(",", ":")).encode()


def delta_has_pending(root: Path) -> bool:
    root = Path(root)
    cursor_path = root / CURSOR_NAME
    if not cursor_path.is_file():
        return True
    cursor = json.loads(cursor_path.read_text(encoding="utf-8"))
    for path in _files(root):
        if path.stat().st_size != int(cursor.get(path.name, {}).get("size", 0)):
            return True
    return False


def apply_delta(root: Path, payload: bytes, *, revision: int, received_revision: int) -> int:
    if not payload or len(payload) > 2_000_000:
        raise DisasterRecoveryError("Ungültige Batterie-Differenzgröße.")
    doc = json.loads(payload)
    if doc.get("format") != 1 or int(doc.get("revision", 0)) != int(revision):
        raise DisasterRecoveryError("Ungültige Batterie-Differenzrevision.")
    if int(revision) < int(received_revision):
        raise DisasterRecoveryError("Veraltete Batterie-Differenz.")
    base = Path(root) / "battery_history"
    base.mkdir(parents=True, exist_ok=True)
    pending = []
    seen = set()
    for row in doc.get("files", []):
        name = row["name"]
        if not isinstance(name, str) or not name.endswith(".jsonl") or name in {".", ".."} or Path(name).name != name or name in seen:
            raise DisasterRecoveryError("Ungültiger Batterie-Dateiname.")
        seen.add(name)
        data = base64.b64decode(row["data"], validate=True)
        if len(data) > MAX_DELTA_BYTES or not data.endswith(b"\n"):
            raise DisasterRecoveryError("Ungültige Batterie-Differenzdaten.")
        start = int(row["offset"])
        end = start + len(data)
        target = base / name
        local_size = target.stat().st_size if target.exists() else 0
        if local_size >= end and _digest(target, end) == row["end_sha256"]:
            continue  # retry after lost ACK; never truncate newer data
        if local_size != start or (start and not target.exists()) or (target.exists() and _digest(target, start) != row["prefix_sha256"]):
            raise DisasterRecoveryError("Standby-Batteriehistorie weicht vom Master ab.")
        if hashlib.sha256((target.read_bytes() if target.exists() else b"") + data).hexdigest() != row["end_sha256"]:
            raise DisasterRecoveryError("Batterie-Differenz-Prüfsumme ungültig.")
        pending.append((target, data))
    # All conflicts are checked before the first file is replaced.
    for target, data in pending:
        fd, temp = tempfile.mkstemp(prefix=".battery-delta-", dir=base)
        try:
            with os.fdopen(fd, "wb") as f:
                if target.exists():
                    with target.open("rb") as source:
                        while chunk := source.read(1024 * 1024):
                            f.write(chunk)
                f.write(data)
                f.flush(); os.fsync(f.fileno())
            os.chmod(temp, 0o600)
            os.replace(temp, target)
            _sync_directory(base)
        finally:
            if os.path.exists(temp): os.unlink(temp)
    return int(revision)


def save_confirmed_cursor(root: Path, rows: dict) -> None:
    """Persist exactly the acknowledged bytes, never the potentially newer live files."""
    root = Path(root)
    fd, temp = tempfile.mkstemp(prefix=".battery-cursor-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rows, f)
            f.flush(); os.fsync(f.fileno())
        os.replace(temp, root / CURSOR_NAME)
        _sync_directory(root)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def cursor_from_snapshot(snapshot: bytes) -> dict:
    import io
    import zipfile
    rows = {}
    with zipfile.ZipFile(io.BytesIO(snapshot)) as z:
        for name in z.namelist():
            if name.startswith("battery_history/") and name.endswith(".jsonl"):
                data = z.read(name)
                rows[Path(name).name] = {"size": len(data), "hash": hashlib.sha256(data).hexdigest()}
    return rows


def cursor_after_delta(root: Path, payload: bytes) -> dict:
    cursor = json.loads((Path(root) / CURSOR_NAME).read_text(encoding="utf-8"))
    for item in json.loads(payload)["files"]:
        data = base64.b64decode(item["data"], validate=True)
        cursor[item["name"]] = {"size": int(item["offset"]) + len(data), "hash": item["end_sha256"]}
    return cursor
