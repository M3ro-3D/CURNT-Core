from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

PBKDF2_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_WINDOW_SECONDS = 5 * 60
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 60


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str, *, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    if len(password) < 10:
        raise ValueError("Das Passwort muss mindestens 10 Zeichen lang sein.")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _unb64(salt), int(iterations))
        return hmac.compare_digest(actual, _unb64(expected))
    except (TypeError, ValueError):
        return False


def load_auth(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    with path.open("rb") as handle:
        data = tomllib.load(handle)
    return {"username": str(data.get("username", "")), "password_hash": str(data.get("password_hash", ""))}


def write_auth(path: Path, username: str, password: str) -> None:
    username = username.strip()
    if len(username) < 3:
        raise ValueError("Der Benutzername muss mindestens 3 Zeichen lang sein.")
    if any(ch.isspace() for ch in username):
        raise ValueError("Der Benutzername darf keine Leerzeichen enthalten.")
    encoded = hash_password(password)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(f'username = "{username.replace(chr(34), "")}\"\npassword_hash = "{encoded}"\n', encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


@dataclass
class Session:
    username: str
    csrf_token: str
    expires_at: float


class SessionStore:
    def __init__(self, ttl_seconds: int = SESSION_TTL_SECONDS):
        self.ttl_seconds = ttl_seconds
        self._sessions: dict[str, Session] = {}
        self._flashes: dict[str, tuple[str, str]] = {}

    def create(self, username: str) -> tuple[str, Session]:
        session_id = secrets.token_urlsafe(32)
        session = Session(username=username, csrf_token=secrets.token_urlsafe(24), expires_at=time.time() + self.ttl_seconds)
        self._sessions[session_id] = session
        return session_id, session

    def get(self, session_id: str | None) -> Session | None:
        if not session_id:
            return None
        session = self._sessions.get(session_id)
        if not session or session.expires_at <= time.time():
            self._sessions.pop(session_id, None)
            return None
        return session

    def set_flash(self, session_id: str | None, message: str, kind: str = "info") -> None:
        """Store one short-lived UI result for the next rendered GET page."""
        if session_id and session_id in self._sessions:
            self._flashes[session_id] = (str(message), str(kind or "info"))

    def pop_flash(self, session_id: str | None) -> tuple[str, str] | None:
        if not session_id:
            return None
        return self._flashes.pop(session_id, None)

    def delete(self, session_id: str | None) -> None:
        if session_id:
            self._sessions.pop(session_id, None)
            self._flashes.pop(session_id, None)


class LoginRateLimiter:
    """Small in-memory limiter shared by the normal and recovery logins."""

    def __init__(self, *, max_failures: int = LOGIN_MAX_FAILURES, window_seconds: int = LOGIN_WINDOW_SECONDS, lock_seconds: int = LOGIN_LOCK_SECONDS):
        self.max_failures = max(1, int(max_failures))
        self.window_seconds = max(1, int(window_seconds))
        self.lock_seconds = max(1, int(lock_seconds))
        self._failures: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}

    def allowed(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        until = self._locked_until.get(key, 0.0)
        if until > now:
            return False, max(1, int(until - now + 0.999))
        self._locked_until.pop(key, None)
        cutoff = now - self.window_seconds
        self._failures[key] = [value for value in self._failures.get(key, []) if value >= cutoff]
        return True, 0

    def failed(self, key: str) -> None:
        now = time.monotonic()
        allowed, _ = self.allowed(key)
        if not allowed:
            return
        failures = self._failures.setdefault(key, [])
        failures.append(now)
        if len(failures) >= self.max_failures:
            self._locked_until[key] = now + self.lock_seconds
            self._failures[key] = []

    def succeeded(self, key: str) -> None:
        self._failures.pop(key, None)
        self._locked_until.pop(key, None)
