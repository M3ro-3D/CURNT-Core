from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

TLS_IDENTITY = "tufty_tls/identity.json"
BACKUP_FORMAT = 2
MAX_BACKUP_BYTES = 8 * 1024 * 1024

# Files under CURNT's private directory that are configuration/state worth restoring.
ROOT_FILES = {
    "config.toml",
    "web_auth.toml",
    "cluster.json",
    "node.json",
    "ha_light_state.json",
    "agenda.json", "tufty_music.json", "radio_browser.json", "ard_sounds.json", "music_assistant.json", "ha_audio_group_domains.json", "dlna_audio_outputs.json",
    "spotify_direct_tokens.json", "spotify_bookmarks.json", "spotify_radio_finds.json", "spotify_series.json", "spotify_series_settings.json",
    "hue_ambient.json",
    "tufty_raumfeld_speakers.json",
    "tufty_ha_audio_speakers.json",
    "meshcoretastic_messages.sqlite3",
    "meshcoretastic_app.json",
    "meshcoretastic_state.json",
}
DIRECTORIES = {"modules", "displays", "archived_displays", "timer_sounds"}
# Core never needs display artwork, hardware states, MeshCore or module directories.
CORE_ROOT_FILES = {"config.toml", "web_auth.toml", "cluster.json", "node.json",
                   "agenda.json", "tufty_music.json", "radio_browser.json", "ard_sounds.json", "music_assistant.json", "ha_audio_group_domains.json", "dlna_audio_outputs.json", "spotify_direct_tokens.json", "spotify_bookmarks.json", "spotify_radio_finds.json", "spotify_series.json", "spotify_series_settings.json", "hue_ambient.json", "tufty_raumfeld_speakers.json",
                   "tufty_ha_audio_speakers.json"}
CORE_DIRECTORIES = {"timer_sounds"}
# Explicit second account files only, not runtime caches or token locks.
SPOTIFY_SLOT_FILES = {
    "spotify-accounts/second/spotify_direct_tokens.json",
    "spotify-accounts/second/spotify_bookmarks.json",
    "spotify-accounts/second/spotify_radio_finds.json",
    "spotify-accounts/second/spotify_series.json", "spotify-accounts/second/spotify_series_settings.json",
}


class BackupError(ValueError):
    pass


def _safe_member(name: str) -> bool:
    path = Path(name)
    return (
        bool(name)
        and not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in name
        and (name == TLS_IDENTITY or name in SPOTIFY_SLOT_FILES or path.parts[0] in ROOT_FILES or path.parts[0] in DIRECTORIES or path.parts[0] == "backup.json")
    )


def create_backup(private_dir: Path, version: str) -> bytes:
    private_dir = Path(private_dir)
    output = io.BytesIO()
    from curnt.edition import is_core
    manifest = {
        "edition": "core" if is_core() else "full",
        "format": BACKUP_FORMAT,
        "curnt_version": str(version),
        "created_unix": int(time.time()),
    }
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("backup.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name in sorted((CORE_ROOT_FILES if is_core() else ROOT_FILES) | SPOTIFY_SLOT_FILES):
            path = private_dir / name
            if path.is_file():
                archive.write(path, name)
        identity = private_dir / TLS_IDENTITY
        if identity.is_file() and not identity.is_symlink():
            # Single atomic bundle, never the derived PEM or lock file.
            archive.writestr(TLS_IDENTITY, identity.read_bytes())
        for dirname in sorted(CORE_DIRECTORIES if is_core() else DIRECTORIES):
            base = private_dir / dirname
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*")):
                if path.is_file() and not path.is_symlink():
                    relative = path.relative_to(private_dir).as_posix()
                    archive.write(path, relative)
    payload = output.getvalue()
    if len(payload) > MAX_BACKUP_BYTES:
        raise BackupError("Das CURNT-Backup ist unerwartet groß.")
    return payload


def inspect_backup(payload: bytes) -> dict:
    if not payload or len(payload) > MAX_BACKUP_BYTES:
        raise BackupError("Backup-Datei fehlt oder ist zu groß.")
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            names = archive.namelist()
            if "backup.json" not in names:
                raise BackupError("Keine gültige CURNT-Backup-Datei.")
            if len(names) > 500:
                raise BackupError("Backup enthält zu viele Dateien.")
            total_uncompressed = sum(info.file_size for info in archive.infolist())
            if total_uncompressed > MAX_BACKUP_BYTES * 4:
                raise BackupError("Backup enthält unerwartet viele Daten.")
            for info in archive.infolist():
                if not _safe_member(info.filename):
                    raise BackupError(f"Unzulässiger Pfad im Backup: {info.filename}")
                if info.file_size > MAX_BACKUP_BYTES:
                    raise BackupError("Eine Datei im Backup ist zu groß.")
            if names.count(TLS_IDENTITY)>1:
                raise BackupError("Duplicate Tufty TLS identity")
            if TLS_IDENTITY in names:
                from curnt.tufty_tls import validate_identity
                try:
                    validate_identity(json.loads(archive.read(TLS_IDENTITY)))
                except Exception as error:
                    raise BackupError("Invalid Tufty TLS identity in backup") from error
            manifest = json.loads(archive.read("backup.json").decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BackupError("Backup-ZIP ist beschädigt oder ungültig.") from error
    if int(manifest.get("format", 0) or 0) != BACKUP_FORMAT:
        raise BackupError("Diese Backupformat-Version wird nicht unterstützt.")
    if "config.toml" not in names or "web_auth.toml" not in names:
        raise BackupError("Backup enthält nicht die vollständige CURNT-Konfiguration und Zugangsdaten.")
    return manifest


def restore_backup(payload: bytes, private_dir: Path, *, replace_local_identity: bool = False) -> dict:
    manifest = inspect_backup(payload)
    from curnt.edition import is_core
    if manifest.get('edition', 'full') != ('core' if is_core() else 'full'):
        raise BackupError('Backup gehört zu einer anderen CURNT-Edition.')
    if is_core():
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            try:
                node = json.loads(archive.read('node.json'))
                cluster = json.loads(archive.read('cluster.json'))
                members = cluster.get('members') or {}
                if isinstance(members,list):
                    members = {m.get('device_id'):m for m in members}
                if len(members) != 1 or cluster.get('standby_master_id') or set(members) != {node.get("identity",{}).get("device_id")} or cluster.get("active_master_id") not in members:
                    raise ValueError('unsupported cluster')
            except (KeyError, ValueError, TypeError) as error:
                raise BackupError('Core-Backup benötigt einen einzelnen Master ohne Display-Nodes.') from error
    private_dir = Path(private_dir)
    private_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(private_dir, 0o700)

    staging = Path(tempfile.mkdtemp(prefix=".restore-", dir=private_dir))
    try:
        with zipfile.ZipFile(io.BytesIO(payload), "r") as archive:
            for info in archive.infolist():
                if info.filename == "backup.json" or info.is_dir():
                    continue
                target = staging / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info.filename))
                os.chmod(target, 0o600)

        # A complete backup restores the matching Tufty tokens and CA.
        # Old backups without a TLS identity leave the local CA untouched.
        tls_bundle=staging / TLS_IDENTITY
        if tls_bundle.is_file():
            from curnt.tufty_tls import restore_identity
            restore_identity(private_dir,json.loads(tls_bundle.read_text()))

        # node.json and cluster.json are not ordinary preferences. On an
        # already initialized device they define local identity/trust and must
        # never be overwritten by a routine configuration restore. A deliberate
        # disaster-replacement flow can opt in explicitly. Fresh, uninitialized
        # installs may still restore a complete master backup.
        initialized_identity = (private_dir / "node.json").is_file() or (private_dir / "cluster.json").is_file()
        protected_identity = {"node.json", "cluster.json"} if initialized_identity and not replace_local_identity else set()
        for name in ((CORE_ROOT_FILES if is_core() else ROOT_FILES) | SPOTIFY_SLOT_FILES):
            if name in protected_identity:
                continue
            staged = staging / name
            target = private_dir / name
            if staged.is_file():
                target.parent.mkdir(parents=True,exist_ok=True)
                os.replace(staged, target)
                os.chmod(target, 0o600)

        for dirname in (CORE_DIRECTORIES if is_core() else DIRECTORIES):
            staged = staging / dirname
            target = private_dir / dirname
            if staged.is_dir():
                replacement = private_dir / f".{dirname}-restored"
                if replacement.exists():
                    shutil.rmtree(replacement)
                shutil.move(str(staged), str(replacement))
                if target.exists():
                    shutil.rmtree(target)
                os.replace(replacement, target)
                for path in target.rglob("*"):
                    if path.is_file():
                        os.chmod(path, 0o600)
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    return manifest
