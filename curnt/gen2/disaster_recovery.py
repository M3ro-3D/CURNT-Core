from __future__ import annotations

import io
import hashlib
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

from curnt.gen2.state import ClusterState, Generation2Store

DR_FORMAT = 1
DR_FILES = {"config.toml", "cluster.json", "ha_light_state.json", "module_defaults.json"}
DR_DIRS = {"displays", "archived_displays", "modules", "battery_history", "node_diagnostics"}
STAT_FILES = {"battery_alerts.json", "device_start_preferences.json"}
DR_FILES |= STAT_FILES
MAX_DR_BYTES = 64 * 1024 * 1024


class DisasterRecoveryError(ValueError):
    pass


def _safe(name: str) -> bool:
    """Accept only exact master-owned files or descendants of allowed folders."""
    if not name or "\\" in name or "\x00" in name or name.startswith("/"):
        return False
    path = Path(name)
    parts = path.parts
    if path.is_absolute() or any(part in (".", "..") for part in name.split("/")):
        return False
    if len(parts) == 1:
        return name in DR_FILES or name == "dr.json"
    if parts[0] == "node_diagnostics":
        return len(parts) == 2 and parts[1].endswith(".json") and not parts[1].startswith(".")
    return len(parts) >= 2 and parts[0] in DR_DIRS


def _battery_fingerprint(private_dir: Path) -> dict[str, tuple[int, int, int, str]]:
    """Detect battery files changing while a snapshot is being assembled.

    This is a fail-closed guard, not a transactional snapshot of concurrent writes.
    """
    base = private_dir / "battery_history"
    if not base.exists():
        return {}
    result = {}
    for path in base.rglob("*"):
        if path.is_file() and not path.is_symlink():
            st = path.stat()
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            result[path.relative_to(base).as_posix()] = (st.st_size, st.st_mtime_ns, st.st_ino, digest)
    return result


def handover_statistics_fingerprint(private_dir: Path):
    store = Generation2Store(private_dir)
    cluster = store.load_cluster()
    files = {name: (private_dir / name) for name in STAT_FILES}
    files.update({f"node_diagnostics/{f.name}": f for f in (private_dir / "node_diagnostics").glob("*.json") if not f.name.startswith(".")})
    stats = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items() if path.is_file()}
    members = {key: (m.battery_stats, m.power_mode, m.sleep_reason, m.sleeping_since, m.next_wake_at, m.last_frame_revision) for key,m in cluster.members.items()} if cluster else {}
    return _battery_fingerprint(private_dir), stats, members


def create_snapshot(private_dir: Path, *, revision: int, version: str, cluster_override: dict[str, Any] | None = None, include_statistics: bool = True) -> bytes:
    """Create master state for a standby without copying standby-owned node.json/web auth."""
    private_dir = Path(private_dir)
    battery_before = _battery_fingerprint(private_dir)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("dr.json", json.dumps({
            "format": DR_FORMAT, "revision": int(revision), "version": str(version), "created_unix": int(time.time())
        }, ensure_ascii=False, separators=(",", ":")))
        for name in sorted(DR_FILES if include_statistics else DR_FILES - STAT_FILES):
            path = private_dir / name
            if name == "cluster.json" and cluster_override is not None:
                archive.writestr(name, json.dumps(cluster_override, ensure_ascii=False, separators=(",", ":")))
            elif path.is_file(): archive.write(path, name)
        for dirname in sorted(DR_DIRS if include_statistics else DR_DIRS - {"node_diagnostics"}):
            base = private_dir / dirname
            if not base.is_dir(): continue
            for path in sorted(base.rglob("*")):
                if path.is_file() and not path.is_symlink() and _safe(path.relative_to(private_dir).as_posix()): archive.write(path, path.relative_to(private_dir).as_posix())
    if battery_before != _battery_fingerprint(private_dir):
        raise DisasterRecoveryError("Akkumessdaten haben sich während der Sicherung geändert; erneuter Versuch erforderlich.")
    payload = out.getvalue()
    if len(payload) > MAX_DR_BYTES: raise DisasterRecoveryError("Standby-Backup ist unerwartet groß.")
    return payload


def inspect_snapshot(payload: bytes) -> dict[str, Any]:
    if not payload or len(payload) > MAX_DR_BYTES: raise DisasterRecoveryError("Standby-Backup fehlt oder ist zu groß.")
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            names = archive.namelist()
            if "dr.json" not in names or "config.toml" not in names or "cluster.json" not in names:
                raise DisasterRecoveryError("Standby-Backup ist unvollständig.")
            total_uncompressed = 0
            seen_names: set[str] = set()
            for info in archive.infolist():
                if info.filename in seen_names:
                    raise DisasterRecoveryError("Standby-Backup enthält doppelte Dateipfade.")
                seen_names.add(info.filename)
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_DR_BYTES * 4:
                    raise DisasterRecoveryError("Standby-Backup enthält zu viele unkomprimierte Daten.")
                if not _safe(info.filename): raise DisasterRecoveryError(f"Unzulässiger Pfad: {info.filename}")
                if info.file_size > MAX_DR_BYTES: raise DisasterRecoveryError("Standby-Backup enthält eine zu große Datei.")
            meta = json.loads(archive.read("dr.json").decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise DisasterRecoveryError("Standby-Backup ist beschädigt.") from error
    if int(meta.get("format", 0) or 0) != DR_FORMAT: raise DisasterRecoveryError("Unbekanntes Standby-Backupformat.")
    return meta


def require_monotonic_backup_revision(incoming_revision: int, received_revision: int) -> None:
    """Never roll back a standby's master configuration with an older snapshot."""
    if int(incoming_revision) < int(received_revision):
        raise DisasterRecoveryError("Älteres Standby-Backup abgewiesen; vorhandener Datenstand bleibt erhalten.")


def _sync_directory(path: Path) -> None:
    """Persist atomic renames across a sudden power loss on Linux."""
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def restore_snapshot(payload: bytes, private_dir: Path, *, local_device_id: str) -> dict[str, Any]:
    """Restore master-owned state while preserving this Pi's Identity/Hardware/WebAuth."""
    meta = inspect_snapshot(payload)
    private_dir = Path(private_dir); private_dir.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".dr-", dir=private_dir))
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            for info in archive.infolist():
                if info.filename == "dr.json" or info.is_dir(): continue
                target = staging / info.filename; target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info.filename)); os.chmod(target, 0o600)
        cluster_raw = json.loads((staging / "cluster.json").read_text(encoding="utf-8"))
        cluster = ClusterState.from_mapping(cluster_raw)
        if cluster.standby_master_id != str(local_device_id):
            raise DisasterRecoveryError("Backup ist nicht für diesen autorisierten Standby bestimmt.")
        # A standby receives a new snapshot after every battery measurement.
        # Histories are append-only: accept an extension, retain a longer local
        # history, and reject any divergence before touching live configuration.
        staged_battery = staging / "battery_history"
        existing_battery = private_dir / "battery_history"
        if existing_battery.exists() and not staged_battery.is_dir():
            raise DisasterRecoveryError("Akkudaten fehlen im Backup; vorhandene Messdaten bleiben erhalten.")
        if existing_battery.exists() and staged_battery.is_dir():
            for existing in existing_battery.rglob("*"):
                if not existing.is_file():
                    continue
                relative = existing.relative_to(existing_battery)
                source = staged_battery / relative
                if not source.is_file():
                    raise DisasterRecoveryError("Backup würde vorhandene Akkumessdaten entfernen.")
                local_bytes = existing.read_bytes()
                incoming_bytes = source.read_bytes()
                if not (incoming_bytes.startswith(local_bytes) or local_bytes.startswith(incoming_bytes)):
                    raise DisasterRecoveryError("Abweichende Akkumessreihen auf dem Standby; Restore abgebrochen.")
                if len(local_bytes) > len(incoming_bytes):
                    # The local file contains additional valid measurements.
                    # Never replace it with an older snapshot.
                    source.write_bytes(local_bytes)
        # Commit battery files first and individually with atomic same-filesystem
        # renames. Never delete the live history directory: a power loss during
        # restore must not erase measurements already present on the standby.
        if staged_battery.is_dir():
            for source in sorted(staged_battery.rglob("*")):
                if not source.is_file():
                    continue
                target = existing_battery / source.relative_to(staged_battery)
                target.parent.mkdir(parents=True, exist_ok=True)
                # Flush the staged file before publishing it, then flush the
                # parent directory so the rename itself survives a power loss.
                with source.open("rb") as handle:
                    os.fsync(handle.fileno())
                os.replace(source, target)
                os.chmod(target, 0o600)
                _sync_directory(target.parent)
        for name in DR_FILES:
            staged = staging / name
            if staged.is_file():
                if name in STAT_FILES:
                    with staged.open("rb") as stream:
                        os.fsync(stream.fileno())
                os.replace(staged, private_dir / name)
                os.chmod(private_dir / name, 0o600)
                if name in STAT_FILES:
                    _sync_directory(private_dir)
        staged_diagnostics = staging / "node_diagnostics"
        if staged_diagnostics.is_dir():
            target = private_dir / "node_diagnostics"
            target.mkdir(exist_ok=True)
            for source in staged_diagnostics.glob("*.json"):
                with source.open("rb") as stream:
                    os.fsync(stream.fileno())
                os.replace(source, target / source.name)
                _sync_directory(target)
        for dirname in sorted(DR_DIRS - {"battery_history", "node_diagnostics"}):
            staged = staging / dirname
            target = private_dir / dirname
            if not staged.is_dir():
                continue
            if target.exists(): shutil.rmtree(target)
            shutil.move(str(staged), str(target))
            for path in target.rglob("*"):
                if path.is_file(): os.chmod(path, 0o600)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return meta


def mark_backup_dirty(store: Generation2Store) -> int:
    cluster = store.load_cluster()
    identity = store.node_identity()
    if cluster is None or identity is None or cluster.active_master_id != identity.device_id:
        return 0
    def mutate(current: ClusterState) -> int:
        current.backup_revision += 1
        current.battery_only_revision = 0
        return current.backup_revision
    _, revision = store.mutate_cluster(mutate)
    return int(revision)
