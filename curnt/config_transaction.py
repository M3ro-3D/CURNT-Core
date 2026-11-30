"""Rollback support for multi-owner configuration commits.

This is a filesystem primitive, not a transaction across external effects.
Callers must validate candidates before entering and defer external effects.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

import os
import tempfile
import threading
import fcntl

_COMMIT_LOCK = threading.RLock()


@contextmanager
def rollback_files(paths: Iterable[Path]) -> Iterator[None]:
    """Restore file contents and permissions if a grouped commit raises.

    Only appropriate for exclusively-owned local files. A crash or concurrent
    writer requires a stronger protocol; this helper does not claim ACID.
    """
    # Serialize cooperating commit writers across threads and processes.
    # This does not protect candidates prepared before acquiring the lock.
    candidates = tuple(Path(p) for p in paths)
    with _COMMIT_LOCK:
        with _file_lock(candidates):
            with _rollback_snapshot(candidates):
                yield


@contextmanager
def _file_lock(paths: Iterable[Path]) -> Iterator[None]:
    candidates = [Path(p) for p in paths]
    if not candidates:
        yield
        return
    # All /save commits include config.toml, so share one stable lock file.
    lock_path = candidates[0].parent / ".curnt-config-commit.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


@contextmanager
def _rollback_snapshot(paths: Iterable[Path]) -> Iterator[None]:
    snapshots: dict[Path, tuple[bytes, int] | None] = {}
    for candidate in paths:
        path = Path(candidate)
        if path in snapshots:
            continue
        snapshots[path] = (path.read_bytes(), path.stat().st_mode & 0o777) if path.exists() else None
    try:
        yield
    except Exception as original:
        failures = []
        for path, old in reversed(list(snapshots.items())):
            try:
                # A failed save may touch only one of many tracked files.
                # Avoid replacing unaffected files (inode, mtime, and watchers).
                if old is None:
                    if not path.exists():
                        continue
                    path.unlink()
                else:
                    payload, mode = old
                    if (path.is_file() and path.read_bytes() == payload
                            and (path.stat().st_mode & 0o777) == mode):
                        continue
                    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-rollback-")
                    try:
                        with os.fdopen(fd, "wb") as handle:
                            handle.write(payload)
                            handle.flush()
                            os.fsync(handle.fileno())
                        os.chmod(tmp, mode)
                        os.replace(tmp, path)
                    finally:
                        if os.path.exists(tmp):
                            os.unlink(tmp)
                # Persist the restored directory entry as well as file contents.
                directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except Exception as exc:
                failures.append(f"{path}: {exc}")
        if failures:
            raise RuntimeError("Rollback unvollständig: " + "; ".join(failures)) from original
        raise


def snapshot_versions(paths: Iterable[Path]) -> dict[Path, bytes | None]:
    """Capture file contents before constructing a save candidate.

    A later verification under the commit lock rejects stale candidates rather
    than silently overwriting a different cooperating commit. This is not a
    substitute for locking readers or for crash-safe multi-file transactions.
    """
    return {Path(path): Path(path).read_bytes() if Path(path).exists() else None
            for path in paths}


def assert_versions_unchanged(versions: dict[Path, bytes | None]) -> None:
    """Must be called while holding the same lock used for the commit."""
    for path, expected in versions.items():
        actual = path.read_bytes() if path.exists() else None
        if actual != expected:
            raise RuntimeError(
                "Konfiguration wurde zwischen Laden und Speichern verändert; "
                "bitte Seite neu laden und Änderungen erneut vornehmen. "
                f"Betroffene Datei: {path.name}"
            )
