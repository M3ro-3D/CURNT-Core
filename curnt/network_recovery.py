from __future__ import annotations

import configparser
import hashlib
import html
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from curnt.hardware.platform import supports_local_pi_hardware
from curnt.web_auth import LoginRateLimiter, load_auth, verify_password


LOG = logging.getLogger("curnt.network_recovery")
STATE_DIR = Path("/var/lib/curnt/network-recovery")
BACKUP_FILE = STATE_DIR / "primary.nmconnection"
BACKUP_META = STATE_DIR / "primary.json"
RECOVERY_FILE = STATE_DIR / "recovery.json"
NM_CONNECTION_DIR = Path("/etc/NetworkManager/system-connections")
RECOVERED_PROFILE = NM_CONNECTION_DIR / "curnt-recovered.nmconnection"
RECOVERY_CONNECTION = "CURNT Recovery"
RECOVERY_ADDRESS = "10.42.0.1"
AUTH_FILE = Path("/opt/curnt/private/web_auth.toml")
WAIT_INITIAL_SECONDS = 90
WAIT_RESTORE_SECONDS = 90


def _run(*args: str, check: bool = False, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        check=check,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, "LC_ALL": "C", "LANG": "C"},
    )


def _atomic_write(path: Path, content: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)


def _parse_keyfile(path: Path) -> configparser.ConfigParser | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        with path.open("r", encoding="utf-8") as handle:
            parser.read_file(handle)
    except (OSError, UnicodeError, configparser.Error):
        return None
    if not parser.has_section("connection") or not parser.has_section("wifi"):
        return None
    if parser.get("connection", "type", fallback="").strip() not in {"wifi", "802-11-wireless"}:
        return None
    if not parser.get("connection", "uuid", fallback="").strip():
        return None
    if not parser.get("wifi", "ssid", fallback="").strip():
        return None
    return parser


def _active_wifi() -> tuple[str, str] | None:
    result = _run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device", "status")
    if result.returncode:
        return None
    for line in result.stdout.splitlines():
        fields = line.split(":", 2)
        if len(fields) == 3 and fields[1] == "wifi" and fields[2] in {"connected", "connected (externally)"}:
            name_result = _run("nmcli", "-g", "GENERAL.CONNECTION", "device", "show", fields[0])
            if name_result.returncode == 0 and name_result.stdout.strip() == RECOVERY_CONNECTION:
                continue
            uuid_result = _run("nmcli", "-g", "GENERAL.CON-UUID", "device", "show", fields[0])
            uuid = uuid_result.stdout.strip()
            if uuid_result.returncode == 0 and uuid and uuid != "--":
                return fields[0], uuid
    return None


def _active_wired() -> bool:
    """Do not start Wi-Fi takeover recovery while wired networking works."""
    result = _run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "device", "status")
    if result.returncode:
        return False
    for line in result.stdout.splitlines():
        fields = line.split(":", 2)
        if len(fields) == 3 and fields[1] == "ethernet" and fields[2] in {"connected", "connected (externally)"}:
            return True
    return False


def _wait_for_wifi(seconds: int) -> tuple[str, str] | None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        active = _active_wifi()
        if active:
            return active
        time.sleep(3)
    return None


def _profile_for_uuid(uuid: str) -> Path | None:
    try:
        candidates = tuple(NM_CONNECTION_DIR.iterdir())
    except OSError:
        return None
    for candidate in candidates:
        if not candidate.is_file():
            continue
        parser = _parse_keyfile(candidate)
        if parser is not None and parser.get("connection", "uuid", fallback="").strip() == uuid:
            return candidate
    return None


def save_active_profile() -> bool:
    active = _active_wifi()
    if not active:
        return False
    _device, uuid = active
    source = _profile_for_uuid(uuid)
    if source is None:
        return False
    try:
        payload = source.read_bytes()
    except OSError:
        return False
    parser = _parse_keyfile(source)
    if parser is None or parser.get("wifi", "mode", fallback="infrastructure").strip() == "ap":
        return False
    digest = hashlib.sha256(payload).hexdigest()
    _atomic_write(BACKUP_FILE, payload)
    _atomic_write(
        BACKUP_META,
        (json.dumps({"sha256": digest, "uuid": uuid, "saved_at": int(time.time())}, indent=2) + "\n").encode(),
    )
    LOG.info("Aktives WLAN-Profil %s atomar gesichert.", uuid)
    return True


def _valid_backup() -> tuple[bytes, str] | None:
    try:
        payload = BACKUP_FILE.read_bytes()
        meta = json.loads(BACKUP_META.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not secrets.compare_digest(hashlib.sha256(payload).hexdigest(), str(meta.get("sha256", ""))):
        return None
    if _parse_keyfile(BACKUP_FILE) is None:
        return None
    return payload, str(meta.get("uuid", "")).strip()


def restore_profile() -> bool:
    backup = _valid_backup()
    if backup is None:
        LOG.warning("Keine gültige WLAN-Profilsicherung vorhanden.")
        return False
    payload, uuid = backup
    existing = _profile_for_uuid(uuid)
    if existing is not None and existing != RECOVERED_PROFILE:
        quarantine = STATE_DIR / f"quarantine-{int(time.time())}-{existing.name}"
        try:
            _atomic_write(quarantine, existing.read_bytes())
            existing.unlink()
            directory_fd = os.open(existing.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError as error:
            LOG.warning("Beschädigtes WLAN-Profil konnte nicht gesichert verschoben werden: %s", error)
            return False
    _atomic_write(RECOVERED_PROFILE, payload)
    os.chown(RECOVERED_PROFILE, 0, 0)
    _run("nmcli", "connection", "reload")
    result = _run("nmcli", "connection", "up", "uuid", uuid, timeout=60)
    if result.returncode:
        LOG.warning("Gesichertes WLAN-Profil konnte nicht aktiviert werden: %s", result.stderr.strip())
        return False
    LOG.info("Gesichertes WLAN-Profil %s wurde wiederhergestellt.", uuid)
    return True


def _device_suffix() -> str:
    for source in (Path("/opt/curnt/private/node.json"), Path("/etc/machine-id")):
        try:
            value = source.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        match = re.search(r"device-([a-fA-F0-9]{6,})", value)
        token = match.group(1) if match else re.sub(r"[^a-fA-F0-9]", "", value)
        if token:
            return token[-6:].upper()
    return "SETUP"


def _recovery_credentials() -> dict[str, str]:
    try:
        existing = json.loads(RECOVERY_FILE.read_text(encoding="utf-8"))
        if len(str(existing.get("password", ""))) >= 12:
            return {"ssid": str(existing["ssid"]), "password": str(existing["password"])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    value = {
        "ssid": f"CURNT-Recovery-{_device_suffix()}",
        "password": "".join(secrets.choice(alphabet) for _ in range(14)),
    }
    _atomic_write(RECOVERY_FILE, (json.dumps(value, indent=2) + "\n").encode())
    return value


def _start_hotspot(credentials: dict[str, str]) -> bool:
    _run("nmcli", "connection", "delete", RECOVERY_CONNECTION)
    result = _run(
        "nmcli", "device", "wifi", "hotspot", "ifname", "wlan0", "con-name", RECOVERY_CONNECTION,
        "ssid", credentials["ssid"], "password", credentials["password"], timeout=60,
    )
    if result.returncode:
        LOG.error("Recovery-Access-Point konnte nicht gestartet werden: %s", result.stderr.strip())
        return False
    _run(
        "nmcli", "connection", "modify", RECOVERY_CONNECTION,
        "connection.autoconnect", "no", "ipv4.method", "shared",
        "ipv4.addresses", f"{RECOVERY_ADDRESS}/24", "ipv6.method", "disabled",
    )
    result = _run("nmcli", "connection", "up", RECOVERY_CONNECTION, timeout=60)
    return result.returncode == 0


def _scan_networks() -> list[str]:
    result = _run("nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "--rescan", "yes", timeout=30)
    if result.returncode:
        return []
    values = {line.replace("\\:", ":").strip() for line in result.stdout.splitlines() if line.strip()}
    return sorted(values, key=str.casefold)


def _connect(ssid: str, password: str, hidden: bool) -> tuple[bool, str]:
    ssid = ssid.strip()
    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        return False, "Der WLAN-Name muss zwischen 1 und 32 Byte lang sein."
    if password and len(password) < 8:
        return False, "Das WLAN-Passwort muss mindestens 8 Zeichen lang sein."
    profile_name = f"CURNT WLAN {hashlib.sha256(ssid.encode()).hexdigest()[:8]}"
    _run("nmcli", "connection", "delete", profile_name)
    _run("nmcli", "connection", "down", RECOVERY_CONNECTION)
    add = _run(
        "nmcli", "connection", "add", "type", "wifi", "ifname", "wlan0",
        "con-name", profile_name, "ssid", ssid,
    )
    if add.returncode:
        _start_hotspot(_recovery_credentials())
        return False, "Das WLAN-Profil konnte nicht angelegt werden."
    modify = ["nmcli", "connection", "modify", profile_name, "connection.autoconnect", "yes", "connection.autoconnect-priority", "100"]
    if hidden:
        modify += ["802-11-wireless.hidden", "yes"]
    if password:
        modify += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]
    changed = _run(*modify)
    connected = _run("nmcli", "connection", "up", profile_name, timeout=75) if changed.returncode == 0 else changed
    if connected.returncode == 0 and _wait_for_wifi(20):
        save_active_profile()
        return True, "WLAN verbunden. CURNT startet jetzt wieder."
    _run("nmcli", "connection", "delete", profile_name)
    _start_hotspot(_recovery_credentials())
    return False, "Verbindung fehlgeschlagen. Bitte WLAN-Name und Passwort prüfen."


def _login_page(message: str = "") -> bytes:
    notice = f'<p class="notice error">{html.escape(message)}</p>' if message else ""
    return f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CURNT WLAN-Recovery</title><style>{_PAGE_STYLE}</style><main><h1>CURNT WLAN-Recovery</h1><p>Melde dich mit dem vorhandenen CURNT-Zugang an.</p>{notice}<form method="post" action="/login"><label for="username">Benutzername</label><input id="username" name="username" required autocomplete="username"><label for="password">CURNT-Passwort</label><input id="password" name="password" type="password" required autocomplete="current-password"><button type="submit">Anmelden</button></form></main></html>""".encode("utf-8")


_PAGE_STYLE = "body{font-family:system-ui,sans-serif;background:#f4f4f2;color:#111;margin:0}main{max-width:520px;margin:7vh auto;background:white;padding:28px;border-radius:18px;box-shadow:0 8px 30px #0002}h1{margin-top:0}label{display:block;font-weight:700;margin:18px 0 6px}input{box-sizing:border-box;width:100%;padding:13px;border:1px solid #999;border-radius:8px;font-size:16px}button{margin-top:22px;width:100%;padding:14px;background:#111;color:white;border:0;border-radius:8px;font-weight:700;font-size:16px}.notice{padding:12px;border-radius:8px}.error{background:#ffe8e5}.ok{background:#e3f6e8}small{display:block;margin-top:18px;color:#555}"


def _page(csrf_token: str, message: str = "", ok: bool = False) -> bytes:
    networks = _scan_networks()
    options = "".join(f'<option value="{html.escape(item, quote=True)}"></option>' for item in networks)
    notice = f'<p class="notice {"ok" if ok else "error"}">{html.escape(message)}</p>' if message else ""
    return f"""<!doctype html><html lang=\"de\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>CURNT WLAN-Recovery</title><style>{_PAGE_STYLE}</style><main><h1>CURNT WLAN-Recovery</h1><p>Wähle das normale WLAN dieses CURNT-Geräts. Die Eingabe bleibt lokal auf dem Gerät.</p>{notice}<form method=\"post\" action=\"/connect\"><input type=\"hidden\" name=\"csrf_token\" value=\"{html.escape(csrf_token, quote=True)}\"><label for=\"ssid\">WLAN-Name</label><input id=\"ssid\" name=\"ssid\" list=\"networks\" maxlength=\"32\" required autocomplete=\"off\"><datalist id=\"networks\">{options}</datalist><label for=\"password\">WLAN-Passwort</label><input id=\"password\" name=\"password\" type=\"password\" minlength=\"8\" autocomplete=\"new-password\"><label><input name=\"hidden\" type=\"checkbox\" value=\"1\" style=\"width:auto\"> Verstecktes WLAN</label><button type=\"submit\">Verbinden und prüfen</button></form><small>Nach erfolgreicher Verbindung wird der Recovery-Access-Point beendet und CURNT normal fortgesetzt.</small></main></html>""".encode("utf-8")


class RecoveryHandler(BaseHTTPRequestHandler):
    server_version = "CURNT-Recovery/1"
    sessions: dict[str, str] = {}
    limiter = LoginRateLimiter()

    def log_message(self, pattern: str, *args: object) -> None:
        LOG.info("Portal: " + pattern, *args)

    def _send(self, body: bytes, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _cookie(self) -> str:
        raw = self.headers.get("Cookie", "")
        for item in raw.split(";"):
            name, _, value = item.strip().partition("=")
            if name == "curnt_recovery_session":
                return value
        return ""

    def _session_csrf(self) -> str:
        return self.sessions.get(self._cookie(), "")

    def do_GET(self) -> None:  # noqa: N802
        csrf_token = self._session_csrf()
        self._send(_page(csrf_token) if csrf_token else _login_page())

    def do_POST(self) -> None:  # noqa: N802
        try:
            length = min(4096, int(self.headers.get("Content-Length", "0")))
        except ValueError:
            length = 0
        form = parse_qs(self.rfile.read(length).decode("utf-8", "replace"), keep_blank_values=True)
        if self.path == "/login":
            client_key = str(self.client_address[0] if self.client_address else "unknown")
            allowed, retry_after = self.limiter.allowed(client_key)
            if not allowed:
                self._send(_login_page(f"Zu viele fehlgeschlagene Anmeldungen. Bitte in {retry_after} Sekunden erneut versuchen."), HTTPStatus.TOO_MANY_REQUESTS)
                return
            auth = load_auth(AUTH_FILE)
            username = str(form.get("username", [""])[0])
            password = str(form.get("password", [""])[0])
            if not secrets.compare_digest(username, auth.get("username", "")) or not verify_password(password, auth.get("password_hash", "")):
                self.limiter.failed(client_key)
                self._send(_login_page("Benutzername oder Passwort ist falsch."), HTTPStatus.UNAUTHORIZED)
                return
            self.limiter.succeeded(client_key)
            session_id = secrets.token_urlsafe(32)
            csrf_token = secrets.token_urlsafe(24)
            self.sessions.clear()
            self.sessions[session_id] = csrf_token
            body = _page(csrf_token)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Set-Cookie", f"curnt_recovery_session={session_id}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        csrf_token = self._session_csrf()
        if self.path != "/connect" or not csrf_token:
            self._send(_login_page("Bitte zuerst anmelden."), HTTPStatus.UNAUTHORIZED)
            return
        submitted_csrf = str(form.get("csrf_token", [""])[0])
        if not secrets.compare_digest(submitted_csrf, csrf_token):
            self._send(_page(csrf_token, "Sicherheitsprüfung fehlgeschlagen. Bitte erneut versuchen."), HTTPStatus.FORBIDDEN)
            return
        success, message = _connect(
            str(form.get("ssid", [""])[0]), str(form.get("password", [""])[0]), bool(form.get("hidden")),
        )
        if success:
            self.server.recovered = True  # type: ignore[attr-defined]
        try:
            self._send(_page(csrf_token, message, success))
        except (BrokenPipeError, ConnectionResetError):
            pass


def _show_recovery_screen() -> None:
    from curnt.edition import is_core
    if is_core():
        _run("systemctl", "stop", "curnt.service", timeout=45)
        return
    _run("systemctl", "stop", "curnt.service", "curnt-multi-node.service", "curnt-splash.service", timeout=45)
    result = _run("/opt/curnt/venv/bin/python", "/opt/curnt/scripts/show_network_recovery_screen.py", timeout=120)
    if result.returncode:
        LOG.warning("Recovery-Hinweis konnte nicht angezeigt werden: %s", result.stderr.strip())


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not supports_local_pi_hardware() or shutil.which("nmcli") is None or not Path("/sys/class/net/wlan0").exists():
        LOG.info("Kein NetworkManager-WLAN vorhanden; Recovery-Dienst bleibt inaktiv.")
        return 0
    if _active_wired():
        LOG.info("Kabelgebundene Netzwerkverbindung ist aktiv; WLAN-Recovery bleibt inaktiv.")
        return 0
    active = _wait_for_wifi(WAIT_INITIAL_SECONDS)
    if active:
        save_active_profile()
        return 0
    if _active_wired():
        LOG.info("Kabelgebundene Netzwerkverbindung wurde aktiv; WLAN-Recovery bleibt inaktiv.")
        return 0
    LOG.warning("WLAN blieb nach dem Start offline; Profilsicherung wird versucht.")
    if restore_profile() and _wait_for_wifi(WAIT_RESTORE_SECONDS):
        save_active_profile()
        return 0
    if _active_wired():
        LOG.info("Kabelgebundene Netzwerkverbindung wurde aktiv; Recovery-AP wird nicht gestartet.")
        return 0
    credentials = _recovery_credentials()
    if not _start_hotspot(credentials):
        return 2
    _show_recovery_screen()
    LOG.warning("Recovery-AP %s aktiv; Portal unter http://%s/", credentials["ssid"], RECOVERY_ADDRESS)
    # Bind only to the isolated recovery subnet. The portal must never become
    # reachable through CURNT's normal LAN interface while WLAN is switching.
    server = HTTPServer((RECOVERY_ADDRESS, 80), RecoveryHandler)
    server.recovered = False  # type: ignore[attr-defined]
    server.timeout = 2
    while not server.recovered:  # type: ignore[attr-defined]
        server.handle_request()
    server.server_close()
    from curnt.edition import is_core
    if is_core():
        _run("systemctl", "start", "curnt.service", timeout=45)
    else:
        _run("systemctl", "start", "curnt-splash.service", "curnt-multi-node.service", "curnt.service", timeout=45)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
