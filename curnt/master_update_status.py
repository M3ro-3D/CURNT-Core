"""Persistent, request-scoped master update lifecycle. No update secrets in status responses."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

from curnt.atomic_io import atomic_write_json, atomic_write_text

LOCK = threading.Lock()
ACTIVE = {"queued", "downloading", "installing", "rebooting"}
STATE = "update_status.json"


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def auth_stamp(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(private: Path) -> dict:
    try:
        value = json.loads((private / STATE).read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write(private: Path, state: dict) -> None:
    atomic_write_json(private / STATE, state, mode=0o600, preserve_owner=True)


def worker_phase(private: Path, state: dict, phase: str, target: str = "") -> None:
    state["phase"] = phase
    if target:
        state["target"] = target
    state["changed"] = time.time()
    write(private, state)


def queue(private: Path, *, cookie: str, session, auth_path: Path, device: str) -> str:
    if not cookie:
        raise PermissionError("Ungültige Formularsitzung.")
    with LOCK:
        old = read(private)
        if (private / "update_request").exists() or (
            old.get("phase") in ACTIVE and old.get("boot") == boot_id()
            and time.time() - old.get("changed", 0) < 7200
        ):
            if owns(old, old.get("request", ""), cookie) and old.get("phase") in ACTIVE:
                return old["request"]
            raise ValueError("Ein CURNT-Update läuft bereits.")
        state = {
            "request": secrets.token_hex(24), "phase": "queued", "boot": boot_id(),
            "cookie_hash": fingerprint(cookie), "auth_hash": auth_stamp(auth_path),
            "username": session.username, "resume_until": min(session.expires_at, time.time() + 1800),
            "session_expires": session.expires_at,
            "device": device, "created": time.time(), "changed": time.time(),
        }
        write(private, state)
        atomic_write_text(private / "update_result", "pending\nUpdate wird vorbereitet.\n", mode=0o644, preserve_owner=True)
        # Publish state before waking systemd; the marker only contains the request ID.
        atomic_write_text(private / "update_request", state["request"] + "\n", mode=0o600)
        return state["request"]


def owns(state: dict, request: str, cookie: str | None) -> bool:
    return bool(cookie and request and state.get("request")
                and hmac.compare_digest(str(state["request"]), request)
                and hmac.compare_digest(str(state.get("cookie_hash", "")), fingerprint(cookie))
                and time.time() - state.get("created", 0) < 7200)


def main_active() -> bool:
    try:
        return subprocess.run(["/bin/systemctl", "is-active", "--quiet", "curnt.service"],
                              timeout=3, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def public_status(state: dict, installed_version: str) -> dict:
    phase = state.get("phase", "error")
    # The old web process must never declare completion just because /health responds.
    if state.get("boot") != boot_id():
        if phase == "rebooting" and state.get("target") == installed_version:
            phase = "complete" if main_active() else "starting"
        elif phase in ACTIVE:
            phase = "error"
    return {"phase": phase, "version": state.get("target", "")}


def target_url(state: dict) -> str:
    params = {"page": "system"}
    if state.get("device"):
        params["device"] = state["device"]
    return "/?" + urlencode(params) + "#update"


def revoke_resume(private: Path, cookie: str | None) -> None:
    with LOCK:
        state = read(private)
        if owns(state, state.get("request", ""), cookie):
            atomic_write_text(private / "update_resume_revoked", state["request"], mode=0o600)


def revoked(private: Path, request: str) -> bool:
    try:
        return (private / "update_resume_revoked").read_text() == request
    except FileNotFoundError:
        return False


def resume_session(private: Path, *, request: str, cookie: str | None, auth_path: Path,
                   installed_version: str, sessions):
    """One-use continuation of the initiating, still-valid session after a controlled reboot."""
    with LOCK:
        state = read(private)
        if not owns(state, request, cookie):
            return None
        if public_status(state, installed_version)["phase"] != "complete":
            return None
        if state.get("resumed") or revoked(private, request) or time.time() >= state.get("resume_until", 0):
            return None
        if not hmac.compare_digest(state.get("auth_hash", ""), auth_stamp(auth_path)):
            return None
        state["resumed"] = True
        write(private, state)
        # Fresh cookie and CSRF, never the pre-reboot session ID. Do not extend its original expiry.
        sid, session = sessions.create(state["username"])
        session.expires_at = min(session.expires_at, state["session_expires"])
        return sid
