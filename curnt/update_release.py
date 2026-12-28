from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from curnt.version import VERSION

FULL_REPOSITORY = "M3ro-3D/CURNT"
CORE_REPOSITORY = "M3ro-3D/CURNT-Core"


def repository() -> str:
    from curnt.edition import is_core
    return CORE_REPOSITORY if is_core() else FULL_REPOSITORY


def effective_token(token: str) -> str:
    # Core releases are public. Never send a legacy private-repo token.
    return "" if repository() == CORE_REPOSITORY else token


def api_base() -> str:
    return "https://api.github.com/repos/" + repository()

USER_AGENT = f"CURNT/{VERSION}"
TOKEN_FILENAME = "github_update_token"


def token_path(config_path: Path) -> Path:
    return Path(config_path).with_name(TOKEN_FILENAME)


def load_token(config_path: Path) -> str:
    path = token_path(config_path)
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _headers(token: str = "") -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT, "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _open(request: urllib.request.Request, *, timeout: float):
    try:
        # Never forward the private GitHub bearer token to a download CDN.
        class SafeRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                from urllib.parse import urlsplit
                if urlsplit(newurl).scheme != 'https':
                    raise ValueError('Unsichere GitHub-Weiterleitung.')
                result = super().redirect_request(req, fp, code, msg, headers, newurl)
                if result is not None and urlsplit(newurl).netloc != urlsplit(req.full_url).netloc:
                    result.remove_header('Authorization')
                return result
        return urllib.request.build_opener(SafeRedirect()).open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code in {401, 403}:
            if repository() == CORE_REPOSITORY:
                raise RuntimeError("Öffentlicher GitHub-Zugriff fehlgeschlagen (HTTP %s). Bitte später erneut versuchen." % error.code) from None
            raise RuntimeError("GitHub-Token ist ungültig oder hat keinen Lesezugriff auf M3ro-3D/CURNT.") from None
        if error.code == 404:
            raise RuntimeError("CURNT-Repository oder Stable-Release nicht erreichbar. Veröffentlichten Stable-Release und gegebenenfalls GitHub-Zugang prüfen.") from None
        raise RuntimeError(f"GitHub-Anfrage fehlgeschlagen (HTTP {error.code}).") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"GitHub ist momentan nicht erreichbar: {error.reason}") from None
_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:(rc|hf|ht)(\d+))?$")


def _version(value: str) -> tuple[int, int, int, int, int]:
    match = _VERSION_RE.fullmatch(str(value).strip())
    if not match:
        raise ValueError(f"Ungültige Stable-Version: {value!r}")
    major, minor, patch, kind, number = match.groups()
    return int(major), int(minor), int(patch), 0 if kind == "rc" else 1, int(number or 0)


def latest_release(timeout: float = 5.0, *, token: str = "") -> dict[str, str | bool]:
    base = api_base()
    request = urllib.request.Request(base + "/releases/latest", headers=_headers(effective_token(token)))
    with _open(request, timeout=timeout) as response:
        payload = json.load(response)
    tag = str(payload.get("tag_name", "")).strip()
    parsed = _version(tag)
    if not parsed[3] or bool(payload.get("draft")) or bool(payload.get("prerelease")):
        raise ValueError("GitHub meldet keinen Stable-Release.")
    from curnt.edition import is_core
    if is_core():
        name = 'curnt-core-' + tag.removeprefix('v') + '.tar.gz'
        matches = [a for a in payload.get('assets', []) if a.get('name') == name and a.get('state') == 'uploaded']
        if len(matches) != 1 or not re.fullmatch(re.escape(base) + r'/releases/assets/[0-9]+', str(matches[0].get('url',''))):
            raise ValueError('Kein passendes veröffentlichtes Core-Release-Paket verfügbar.')
        return {'tag':tag, 'version':tag.removeprefix('v'), 'tarball_url':matches[0]['url'], 'newer':_version(tag)>_version(VERSION), 'asset':True, 'repository': repository()}
    tarball_url = str(payload.get("tarball_url", "")).strip()
    if not tarball_url.startswith(base + "/tarball/"):
        raise ValueError("Unerwartete Release-Quelle.")
    return {"tag": tag, "version": tag.removeprefix("v"), "tarball_url": tarball_url, "newer": _version(tag) > _version(VERSION), "repository": repository()}


def _safe_extract(archive: Path, target: Path) -> Path:
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        roots = {Path(member.name).parts[0] for member in members if Path(member.name).parts}
        if len(roots) != 1:
            raise ValueError("Release-Archiv besitzt keine eindeutige Wurzel.")
        root = next(iter(roots))
        for member in members:
            parts = Path(member.name).parts
            if member.name.startswith("/") or ".." in parts or member.issym() or member.islnk():
                raise ValueError("Unsicherer Eintrag im Release-Archiv.")
        tar.extractall(target, filter="data")
    source = target / root
    if not (source / "scripts" / "install.sh").is_file() or not (source / "VERSION").is_file():
        raise ValueError("Release enthält keinen vollständigen CURNT-Installer.")
    return source


def install_latest(progress=None) -> str:
    from curnt.config import load_config
    config = load_config()
    from curnt.edition import is_core
    token = "" if is_core() else load_token(Path(str(config.path)))
    if not token and not is_core():
        raise RuntimeError("GitHub-Zugang ist nicht eingerichtet.")
    release = latest_release(timeout=10.0, token=token)
    if not release["newer"]:
        return f"CURNT {VERSION} ist bereits aktuell."
    if progress:
        progress("downloading", release["version"])
    with tempfile.TemporaryDirectory(prefix="curnt-update-") as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "release.tar.gz"
        headers = _headers(token)
        if release.get('asset'):
            headers['Accept'] = 'application/octet-stream'
        request = urllib.request.Request(str(release["tarball_url"]), headers=headers)
        with _open(request, timeout=30.0) as response, archive.open("wb") as output:
            shutil.copyfileobj(response, output)
        source = _safe_extract(archive, tmp_path / "source")
        from curnt.edition import edition_at, ROOT
        if edition_at(source) != edition_at(ROOT):
            raise ValueError('Falsche CURNT-Edition im Update-Paket.')
        packaged_version = (source / "VERSION").read_text(encoding="utf-8").strip()
        if packaged_version != release["version"]:
            raise ValueError(f"Release-Tag und VERSION stimmen nicht überein ({release['version']} != {packaged_version}).")
        if progress:
            progress("installing", release["version"])
        subprocess.run([str(source / "scripts" / "install.sh")], cwd=source, check=True,
                       env={**os.environ, "CURNT_MANAGED_UPDATE": "1"})
    return f"CURNT {release['version']} wurde installiert."


if __name__ == "__main__":
    print(install_latest(), flush=True)
