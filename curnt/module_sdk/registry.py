from __future__ import annotations

import os
import shutil
import tempfile
import threading
import zipfile
from pathlib import Path, PurePosixPath

from .bundle import parse_text_bundle
from .models import DeclarativeModuleManifest, ModuleValidationResult
from .validator import validate_module_directory
from .remote_assets import bootstrap_remote_assets, asset_status
from curnt.atomic_io import sha256_file


class ModuleRegistry:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._list_cache_lock = threading.Lock()
        self._list_cache_stamp: tuple[tuple[str, int, int], ...] | None = None
        self._list_cache: tuple[DeclarativeModuleManifest, ...] = ()
        self._by_id_cache: dict[str, DeclarativeModuleManifest] = {}

    def _manifest_stamp(self) -> tuple[tuple[str, int, int], ...]:
        if not self.root.exists():
            return ()
        values: list[tuple[str, int, int]] = []
        for directory in sorted(self.root.iterdir()):
            if not directory.is_dir() or directory.name.startswith("."):
                continue
            manifest = directory / "module.toml"
            try:
                stat = manifest.stat()
                values.append((directory.name, int(stat.st_mtime_ns), int(stat.st_size)))
            except OSError:
                values.append((directory.name, -1, -1))
        return tuple(values)

    def _invalidate_list_cache(self) -> None:
        with self._list_cache_lock:
            self._list_cache_stamp = None
            self._list_cache = ()
            self._by_id_cache = {}

    def list(self) -> list[DeclarativeModuleManifest]:
        # Module manifests are immutable between install/update/uninstall
        # operations. Re-validating every installed module on every HA event or
        # frame selection adds filesystem/TOML work to the hottest runtime path.
        stamp = self._manifest_stamp()
        with self._list_cache_lock:
            if self._list_cache_stamp == stamp:
                return list(self._list_cache)
        modules: list[DeclarativeModuleManifest] = []
        if self.root.exists():
            for directory in sorted(self.root.iterdir()):
                if directory.is_dir() and not directory.name.startswith("."):
                    result = validate_module_directory(directory)
                    if result.valid and result.manifest:
                        modules.append(result.manifest)
        with self._list_cache_lock:
            self._list_cache_stamp = stamp
            self._list_cache = tuple(modules)
            self._by_id_cache = {item.id: item for item in modules}
        return list(modules)

    def list_cached(self) -> tuple[DeclarativeModuleManifest, ...]:
        """Return the in-memory manifest catalog for runtime hot paths.

        Install/update/uninstall explicitly invalidate the catalog.  Runtime HA
        events and frame selection therefore do not stat the module directory on
        every event.  ``list()`` remains the filesystem-aware management path.
        """
        with self._list_cache_lock:
            if self._list_cache_stamp is not None:
                return self._list_cache
        self.list()
        with self._list_cache_lock:
            return self._list_cache


    def get_cached(self, module_id: str) -> DeclarativeModuleManifest | None:
        """Return one runtime manifest without filesystem discovery/stat work."""
        module_id = str(module_id).strip()
        with self._list_cache_lock:
            ready = self._list_cache_stamp is not None
            if ready:
                return self._by_id_cache.get(module_id)
        self.list()
        with self._list_cache_lock:
            return self._by_id_cache.get(module_id)

    def get(self, module_id: str) -> DeclarativeModuleManifest | None:
        module_id = str(module_id).strip()
        return next((item for item in self.list() if item.id == module_id), None)



    def _carry_forward_remote_assets(self, destination: Path, staged: Path,
                                     old: DeclarativeModuleManifest | None,
                                     new: DeclarativeModuleManifest) -> None:
        """Reuse unchanged, hash-valid remote assets across a module update."""
        if old is None or not destination.is_dir():
            return
        old_by_target = {asset.target: asset for asset in old.remote_assets}
        for asset in new.remote_assets:
            previous = old_by_target.get(asset.target)
            if previous is None or previous.sha256.lower() != asset.sha256.lower():
                continue
            source = destination / "assets" / asset.target
            target = staged / "assets" / asset.target
            try:
                if not source.is_file() or sha256_file(source).lower() != asset.sha256.lower():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            except OSError:
                continue

    def _clean_obsolete_remote_assets(self, destination: Path, old: DeclarativeModuleManifest | None,
                                      new: DeclarativeModuleManifest) -> None:
        if old is None:
            return
        keep = {item.target for item in new.remote_assets}
        for asset in old.remote_assets:
            if asset.target in keep:
                continue
            assets_root = (destination / "assets").resolve()
            target = (assets_root / asset.target).resolve()
            if target.is_relative_to(assets_root):
                target.unlink(missing_ok=True)

    def _install_staged(self, staged: Path) -> ModuleValidationResult:
        from curnt.diagnostic_events import record_event

        result = validate_module_directory(staged)
        if not result.valid or not result.manifest:
            for issue in result.issues:
                if issue.severity == "error":
                    record_event(severity="error", component="module_import", message=issue.message,
                                 module_id=str(getattr(result.manifest, "id", "") or ""), details=issue.path)
            return result
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        destination = self.root / result.manifest.id
        previous_manifest = None
        if destination.is_dir():
            previous_result = validate_module_directory(destination)
            if previous_result.valid:
                previous_manifest = previous_result.manifest
        temporary = Path(tempfile.mkdtemp(prefix=f".{result.manifest.id}-", dir=self.root))
        shutil.rmtree(temporary)
        shutil.copytree(staged, temporary)
        self._carry_forward_remote_assets(destination, temporary, previous_manifest, result.manifest)
        for item in temporary.rglob("*"):
            if item.is_file():
                os.chmod(item, 0o600)
            elif item.is_dir():
                os.chmod(item, 0o700)
        backup = destination.with_name(destination.name + ".previous")
        if backup.exists():
            shutil.rmtree(backup)
        if destination.exists():
            destination.replace(backup)
        temporary.replace(destination)
        self._invalidate_list_cache()
        installed = validate_module_directory(destination)
        if not installed.valid or not installed.manifest:
            # Atomic update contract: failed replacement never destroys the last
            # valid installed module.
            shutil.rmtree(destination, ignore_errors=True)
            if backup.exists():
                backup.replace(destination)
            record_event(severity="error", component="module_update", module_id=result.manifest.id,
                         message="Modulupdate wurde verworfen; vorherige Version bleibt aktiv.")
            return installed
        if backup.exists():
            shutil.rmtree(backup)
        self._clean_obsolete_remote_assets(destination, previous_manifest, installed.manifest)
        if previous_manifest is not None:
            try:
                from .config_store import migrate_installed_module_configs
                changes = migrate_installed_module_configs(self.root.parent, installed.manifest)
                for device_id, removed in changes.items():
                    if removed:
                        record_event(
                            severity="info", component="module_update", module_id=installed.manifest.id, device_id=device_id,
                            message="Modulkonfiguration an neue Version angepasst.",
                            details="Entfernte nicht mehr deklarierte Felder: " + ", ".join(removed),
                        )
            except Exception as error:
                installed.add("config", f"Konfigurationsmigration konnte nicht vollständig ausgeführt werden: {error}", severity="warning")
                record_event(severity="warning", component="module_update", module_id=installed.manifest.id,
                             message="Konfigurationsmigration des Modulupdates konnte nicht vollständig ausgeführt werden.", details=str(error))
        for warning in bootstrap_remote_assets(installed.manifest):
            installed.add("assets.remote", warning, severity="warning")
        action = "aktualisiert" if previous_manifest is not None else "installiert"
        record_event(
            severity="info", component="module_update", module_id=installed.manifest.id,
            message=f"Modul {installed.manifest.name} {installed.manifest.version} wurde {action}.",
            details=(f"Vorher: {previous_manifest.version}" if previous_manifest is not None else "Neuinstallation"),
        )
        return installed

    def reload_remote_assets(self, module_id: str) -> tuple[DeclarativeModuleManifest, list[str], dict[str, int]]:
        manifest = self.get(module_id)
        if manifest is None:
            raise ValueError("Das Zusatzmodul ist nicht installiert.")
        warnings = bootstrap_remote_assets(manifest)
        status = asset_status(manifest)
        from curnt.diagnostic_events import record_event
        record_event(
            severity="warning" if warnings else "info", component="module_assets", module_id=manifest.id,
            message=(f"Externe Assets manuell geprüft: {status['valid']}/{status['total']} gültig, "
                     f"{status['missing']} fehlend, {status['invalid']} ungültig."),
            details="; ".join(warnings),
        )
        return manifest, warnings, status

    def asset_status(self, module_id: str) -> dict[str, int]:
        manifest = self.get(module_id)
        if manifest is None:
            return {"total": 0, "valid": 0, "missing": 0, "invalid": 0}
        return asset_status(manifest)

    def uninstall(self, module_id: str) -> bool:
        """Remove an installed declarative add-on module from this registry."""
        module_id = str(module_id).strip()
        if not module_id or module_id in {".", ".."} or "/" in module_id or "\\" in module_id:
            raise ValueError("Ungültige Modul-ID.")
        destination = self.root / module_id
        if not destination.is_dir():
            return False
        if destination.parent.resolve() != self.root.resolve():
            raise ValueError("Ungültiger Modulpfad.")
        shutil.rmtree(destination)
        self._invalidate_list_cache()
        from curnt.diagnostic_events import record_event
        record_event(severity="info", component="module_update", module_id=module_id,
                     message="Zusatzmodul und sein privater Assetbestand wurden entfernt.")
        return True

    def install_text(self, text: str) -> ModuleValidationResult:
        try:
            files = parse_text_bundle(text)
        except ValueError as error:
            result = ModuleValidationResult()
            result.add("bundle", str(error))
            return result
        with tempfile.TemporaryDirectory(prefix="curnt-module-") as temporary:
            root = Path(temporary)
            for name, content in files.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            return self._install_staged(root)

    def install_zip(self, content: bytes) -> ModuleValidationResult:
        with tempfile.TemporaryDirectory(prefix="curnt-module-") as temporary:
            root = Path(temporary)
            archive = root / "upload.zip"
            archive.write_bytes(content)
            extract = root / "module"
            extract.mkdir()
            try:
                with zipfile.ZipFile(archive) as handle:
                    if len(handle.infolist()) > 20:
                        raise ValueError("Archiv enthält zu viele Dateien.")
                    total = 0
                    for info in handle.infolist():
                        path = PurePosixPath(info.filename)
                        if path.is_absolute() or ".." in path.parts or len(path.parts) > 4:
                            raise ValueError("Archiv enthält einen unzulässigen Pfad.")
                        total += info.file_size
                        if total > 512_000:
                            raise ValueError("Archiv ist entpackt größer als 512 KB.")
                    handle.extractall(extract)
            except (zipfile.BadZipFile, ValueError) as error:
                result = ModuleValidationResult()
                result.add("archive", str(error))
                return result
            children = [p for p in extract.iterdir() if p.name != "__MACOSX"]
            staged = children[0] if len(children) == 1 and children[0].is_dir() else extract
            return self._install_staged(staged)
