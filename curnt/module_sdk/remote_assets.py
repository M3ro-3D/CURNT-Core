from __future__ import annotations

import logging
import os
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import DeclarativeModuleManifest, RemoteAsset
from curnt.atomic_io import sha256_file

_LOGGER = logging.getLogger(__name__)
MAX_REMOTE_ASSET_BYTES = 256_000
DOWNLOAD_TIMEOUT_SECONDS = 15
MAX_DOWNLOAD_ATTEMPTS = 3
RETRY_DELAYS_SECONDS = (1.0, 3.0)
_ALLOWED_CONTENT_TYPES = {
    "image/png",
    "image/svg+xml",
    "text/xml",
    "application/xml",
    "application/octet-stream",
    "text/plain",
}


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        if urllib.parse.urlparse(resolved).scheme.lower() != "https":
            raise urllib.error.HTTPError(resolved, code, "Unsicherer Redirect blockiert", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _valid_payload(path: Path, suffix: str) -> bool:
    try:
        if suffix == ".png":
            with path.open("rb") as handle:
                return handle.read(8) == b"\x89PNG\r\n\x1a\n"
        if suffix == ".svg":
            root = ET.parse(path).getroot()
            return str(root.tag).split("}")[-1].lower() == "svg"
    except (OSError, ET.ParseError):
        return False
    return False


def _target_path(manifest: DeclarativeModuleManifest, asset: RemoteAsset) -> Path:
    assets_root = (manifest.path / "assets").resolve()
    target = (assets_root / asset.target).resolve()
    if not target.is_relative_to(assets_root):
        raise ValueError("Remote-Asset-Ziel verlässt assets/.")
    return target


def _download(asset: RemoteAsset, destination: Path) -> None:
    parsed = urllib.parse.urlparse(asset.url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("Remote-Asset-URL muss HTTPS verwenden.")
    opener = urllib.request.build_opener(
        _HttpsOnlyRedirectHandler(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )
    request = urllib.request.Request(
        asset.url,
        headers={"User-Agent": "CURNT-Remote-Asset-Bootstrap/2"},
        method="GET",
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(destination.parent, 0o700)
    fd, temporary_name = tempfile.mkstemp(prefix=".remote-asset-", dir=destination.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with opener.open(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, temporary.open("wb") as handle:
            final_url = response.geturl()
            if urllib.parse.urlparse(final_url).scheme.lower() != "https":
                raise ValueError("Remote-Asset-Redirect endete außerhalb von HTTPS.")
            content_type = str(response.headers.get_content_type() or "").lower()
            if content_type and content_type not in _ALLOWED_CONTENT_TYPES:
                raise ValueError(f"Nicht erlaubter Content-Type: {content_type}")
            total = 0
            while True:
                chunk = response.read(32 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_REMOTE_ASSET_BYTES:
                    raise ValueError("Remote-Asset ist größer als 256 KB.")
                handle.write(chunk)
        if sha256_file(temporary).lower() != asset.sha256.lower():
            raise ValueError("SHA-256-Prüfung fehlgeschlagen.")
        if not _valid_payload(temporary, destination.suffix.lower()):
            raise ValueError("Dateiinhalt entspricht nicht dem deklarierten SVG/PNG-Typ.")
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _retryable(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return 500 <= int(getattr(error, "code", 0) or 0) <= 599
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError))


def _download_with_retries(manifest: DeclarativeModuleManifest, asset: RemoteAsset, destination: Path) -> None:
    from curnt.diagnostic_events import record_event

    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        try:
            _download(asset, destination)
            if attempt > 1:
                record_event(
                    severity="info", component="module_assets", module_id=manifest.id,
                    message=f"Remote-Asset {asset.target} nach Versuch {attempt}/3 geladen.",
                )
            return
        except Exception as error:
            retry = attempt < MAX_DOWNLOAD_ATTEMPTS and _retryable(error)
            record_event(
                severity="warning" if retry else "error",
                component="module_assets", module_id=manifest.id,
                message=f"Remote-Asset {asset.target}: Versuch {attempt}/3 fehlgeschlagen.",
                details=str(error),
            )
            if not retry:
                raise
            time.sleep(RETRY_DELAYS_SECONDS[attempt - 1])


def asset_status(manifest: DeclarativeModuleManifest) -> dict[str, int]:
    total = len(manifest.remote_assets)
    valid = 0
    missing = 0
    invalid = 0
    for asset in manifest.remote_assets:
        try:
            destination = _target_path(manifest, asset)
            if not destination.is_file():
                missing += 1
            elif sha256_file(destination).lower() == asset.sha256.lower() and _valid_payload(destination, destination.suffix.lower()):
                valid += 1
            else:
                invalid += 1
        except Exception:
            invalid += 1
    return {"total": total, "valid": valid, "missing": missing, "invalid": invalid}


def bootstrap_remote_assets(manifest: DeclarativeModuleManifest) -> list[str]:
    """Materialize remote assets once for install/update/manual repair.

    Each temporary network failure gets at most three attempts. There is no
    startup polling or per-render retry path.
    """
    warnings: list[str] = []
    for asset in manifest.remote_assets:
        try:
            destination = _target_path(manifest, asset)
            if destination.is_file():
                if (sha256_file(destination).lower() == asset.sha256.lower()
                        and _valid_payload(destination, destination.suffix.lower())):
                    continue
                # Keep the previous file in place until a fully validated new
                # payload is ready. _download() replaces atomically on success.
            _download_with_retries(manifest, asset, destination)
            _LOGGER.info("Remote-Asset für %s geladen: %s", manifest.id, asset.target)
        except Exception as error:
            message = f"Remote-Asset {asset.id} konnte nach maximal 3 Versuchen nicht geladen werden: {error}"
            _LOGGER.warning("CURNT Modul %s: %s", manifest.id, message)
            warnings.append(message)
    return warnings
