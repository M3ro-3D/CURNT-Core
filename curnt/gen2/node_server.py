from __future__ import annotations

import base64
import hashlib
import hmac
import fcntl
import json
import logging
import os
import socketserver
import threading
from pathlib import Path
import secrets
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


from curnt.gen2.replay import ReplayWindow
from curnt.gen2.discovery import DISCOVERY_PORT, MAGIC_REQUEST, MAGIC_RESPONSE
from curnt.gen2.security import PURPOSE_BACKUP, PURPOSE_FRAME, PURPOSE_UPDATE, authority_state_proof, open_sealed, pairing_proof, seal, seal_pairing_secret, verify_signature
from curnt.gen2.state import ClusterMember, DeviceIdentity, Generation2Store, NodeHardware, hardware_from_config
from curnt.gen2.disaster_recovery import restore_snapshot
from curnt.version import VERSION, NODE_PROTOCOL_VERSION, NODE_RUNTIME_SCHEMA_VERSION, NODE_RUNTIME_RELEASE
from curnt.gen2.compatibility import member_compatibility
from curnt.gen2.capabilities import NodeCapabilities


LOG = logging.getLogger(__name__)

DEFAULT_PORT = 47772
REPLAY = ReplayWindow()



def _master_callback_from_peer(peer_host: str, port: int = 47772) -> str:
    """Return a routable node->master callback from the actual pairing TCP peer."""
    host = str(peer_host).strip()
    if not host:
        return ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{int(port)}"


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _append_event(path: Path, payload: dict[str, Any]) -> None:
    """Durably append a node→master event without racing queue compaction."""
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _wait_json(path: Path, key: str, expected: str, timeout: float) -> dict[str, Any]:
    deadline = time.monotonic() + max(0.1, float(timeout))
    while time.monotonic() < deadline:
        data = _read_json(path)
        if str(data.get(key, "")) == str(expected):
            return data
        time.sleep(0.1)
    return {}


def _initial_node(store: Generation2Store) -> tuple[DeviceIdentity, NodeHardware, dict[str, Any], dict[str, Any]]:
    raw = store.load_node()
    if raw:
        identity_raw = raw.get("identity", {}) if isinstance(raw.get("identity", {}), dict) else {}
        hardware_raw = raw.get("hardware", {}) if isinstance(raw.get("hardware", {}), dict) else {}
        if not str(identity_raw.get("device_id", "")).strip():
            raise RuntimeError("node.json ist vorhanden, aber device_id fehlt")
        if not hardware_raw or not str(hardware_raw.get("panel", "")).strip():
            raise RuntimeError("node.json enthält keine vollständig konfigurierte Display-Hardware")
        identity = DeviceIdentity.from_mapping(identity_raw)
        hardware = NodeHardware.from_mapping(hardware_raw)
        trust = dict(raw.get("trust", {})) if isinstance(raw.get("trust", {}), dict) else {}
        state = dict(raw.get("state", {})) if isinstance(raw.get("state", {}), dict) else {}
        return identity, hardware, trust, state
    # On the real store distinguish a missing file from a corrupt/unreadable one.
    node_path = getattr(store, "node_path", None)
    if node_path is not None and node_path.exists():
        return store.require_node()
    private_dir = getattr(store, "private_dir", None)
    if private_dir is not None and ((private_dir / "setup_complete").exists() or (private_dir / "hardware_ready").exists()):
        raise RuntimeError("CURNT ist als eingerichtet markiert, aber node.json fehlt. Keine Ersatzidentität/-hardware wird erzeugt.")
    # Before initial setup only, the node API needs a stable discovery identity.
    # The wizard later replaces the provisional hardware with explicitly chosen
    # local NodeHardware before setup_complete/hardware_ready are written.
    data: dict[str, Any] = {}
    config_path = store.private_dir / "config.toml"
    try:
        import tomllib
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)
    except Exception:
        pass
    device = dict(data.get("device", {})) if isinstance(data.get("device", {}), dict) else {}
    return store.ensure_node(
        name=str(device.get("name", "CURNT")),
        room=str(device.get("room", "")),
        hardware=hardware_from_config(data),
    )


def stage_satellite_update(
    private_dir: Path,
    store: Generation2Store,
    *,
    secret: str,
    body: bytes,
    version: str,
    expected_sha: str,
    update_source: str,
) -> dict[str, Any]:
    """Decrypt, verify and atomically stage one authorized Satellite release."""
    if update_source not in {"local", "git"}:
        raise ValueError("Unbekannte Updatequelle.")
    if not version or len(expected_sha) != 64:
        raise ValueError("Update-Metadaten fehlen.")

    marker = private_dir / "satellite_update_request"
    meta_path = private_dir / "satellite_update.json"
    archive_path = private_dir / "satellite_update.tar.gz"

    plain = open_sealed(secret, PURPOSE_UPDATE, body, b"/api/v2/update")
    actual_sha = hashlib.sha256(plain).hexdigest()
    if not hmac.compare_digest(actual_sha, expected_sha):
        raise ValueError("Update-Prüfsumme stimmt nicht.")

    if marker.exists() and meta_path.exists():
        try:
            staged = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            staged = {}
        if (
            str(staged.get("version", "")) == version
            and str(staged.get("sha256", "")).lower() == actual_sha
            and str(staged.get("source", "local")).lower() == update_source
        ):
            return {"accepted_version": version, "deduplicated": True}

    tmp = archive_path.with_suffix(".tmp")
    tmp.write_bytes(plain)
    os.chmod(tmp, 0o600)
    os.replace(tmp, archive_path)
    _atomic_json(meta_path, {"version": version, "sha256": actual_sha, "source": update_source})
    os.chmod(meta_path, 0o600)
    marker.write_text(version + "\n", encoding="utf-8")
    os.chmod(marker, 0o600)
    store.update_node_state(
        pending_update_version=version,
        pending_update_sha256=actual_sha,
        pending_update_source=update_source,
    )
    return {"accepted_version": version, "deduplicated": False}


class Generation2Handler(BaseHTTPRequestHandler):
    server_version = "CURNT-Gen2"
    protocol_version = "HTTP/1.1"

    @property
    def private_dir(self) -> Path:
        return Path(getattr(self.server, "private_dir"))

    @property
    def store(self) -> Generation2Store:
        return Generation2Store(self.private_dir)

    def log_message(self, fmt: str, *args) -> None:
        print('[curnt-g2] ' + (fmt % args), flush=True)

    def _night_schedule(self, device_id: str) -> dict[str, Any]:
        """Return master-owned night boundaries for one display node.

        The node receives the schedule itself, not a precomputed sleep duration.
        This lets battery nodes cap normal sleep at the next boundary and wake
        exactly at night end while keeping the configured display schedule as
        the master's single source of truth.
        """
        from curnt.time_windows import DEFAULT_NIGHT_START, DEFAULT_NIGHT_END, parse_hhmm
        global_data: dict[str, Any] = {}
        try:
            import tomllib
            with (self.private_dir / "config.toml").open("rb") as handle:
                global_data = tomllib.load(handle)
        except Exception:
            global_data = {}
        try:
            display_cfg = self.store.require_display_config(device_id)
        except Exception:
            display_cfg = {}
        display = dict(display_cfg.get("display", {})) if isinstance(display_cfg, dict) else {}
        start = str(display.get("night_start", DEFAULT_NIGHT_START) or DEFAULT_NIGHT_START).strip()
        end = str(display.get("night_end", DEFAULT_NIGHT_END) or DEFAULT_NIGHT_END).strip()
        # Normalize invalid legacy values through the same parser used by presentation.
        start_t = parse_hhmm(start, DEFAULT_NIGHT_START)
        end_t = parse_hhmm(end, DEFAULT_NIGHT_END)
        start = f"{start_t.hour:02d}:{start_t.minute:02d}"
        end = f"{end_t.hour:02d}:{end_t.minute:02d}"
        local = dict(global_data.get("local", {})) if isinstance(global_data.get("local", {}), dict) else {}
        timezone = str(local.get("timezone", "Europe/Berlin") or "Europe/Berlin").strip()
        weekend_start = str(display.get("night_weekend_start", "") or "").strip()
        weekend_end = str(display.get("night_weekend_end", "") or "").strip()
        weekend_configured = bool(weekend_start and weekend_end)
        # Legacy ESP battery schedulers understand only one daily window.
        # Preserve their existing standard schedule rather than disabling all
        # night protection when weekend overrides are set on the master.
        # Firmware must gain weekend awareness before it can match overrides.
        return {
            "enabled": start != end,
            "start": start,
            "end": end,
            "timezone": timezone,
            "weekend_start": weekend_start,
            "weekend_end": weekend_end,
        }

    def _body(self, limit: int = 2_000_000) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            length = 0
        if length < 0 or length > limit:
            raise ValueError("Request zu groß.")
        return self.rfile.read(length)

    def _json(self, payload: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"ok": False, "error": str(message)[:300]}, status)

    def _pairing_window(self) -> dict[str, Any]:
        path = self.private_dir / "pairing_window.json"
        data = _read_json(path)
        if int(data.get("expires_unix", 0) or 0) <= int(time.time()):
            return {}
        if not str(data.get("pairing_nonce", "")).strip():
            data["pairing_nonce"] = secrets.token_hex(16)
            _atomic_json(path, data)
        return data

    def _verify_master(self, path: str, body: bytes) -> tuple[DeviceIdentity, NodeHardware, dict[str, Any], dict[str, Any]] | None:
        identity, hardware, trust, state = _initial_node(self.store)
        secret = str(trust.get("secret", ""))
        cluster_id = str(trust.get("cluster_id", ""))
        active_master = str(trust.get("active_master_id", ""))
        epoch = int(trust.get("master_epoch", 0) or 0)
        if not secret or not cluster_id or not active_master or epoch <= 0:
            self._error("CURNT ist nicht gekoppelt.", 401)
            return None
        if str(self.headers.get("X-CURNT-Cluster-ID", "")) != cluster_id:
            self._error("Falscher CURNT-Verbund.", 409); return None
        if str(self.headers.get("X-CURNT-Master-ID", "")) != active_master:
            self._error("Nicht autorisierter Master.", 409); return None
        try:
            sent_epoch = int(self.headers.get("X-CURNT-Master-Epoch", "0") or 0)
        except ValueError:
            sent_epoch = 0
        if sent_epoch != epoch:
            self._error("Veraltete oder unbekannte Master-Epoch.", 409); return None
        nonce = str(self.headers.get("X-CURNT-Nonce", ""))
        if not REPLAY.accept(nonce):
            self._error("Request wurde bereits verwendet.", 409); return None
        if not verify_signature(
            secret, "POST", path, body,
            timestamp=str(self.headers.get("X-CURNT-Timestamp", "")),
            nonce=nonce,
            signature=str(self.headers.get("X-CURNT-Signature", "")),
        ):
            self._error("Authentifizierung fehlgeschlagen.", 401); return None
        state = self.store.update_node_state(last_authenticated_contact=time.time())
        return identity, hardware, trust, state

    def _verify_member(self, path: str, body: bytes) -> tuple[Any, ClusterMember] | None:
        identity = self.store.node_identity()
        cluster = self.store.load_cluster()
        if identity is None or cluster is None or cluster.active_master_id != identity.device_id:
            self._error("Dieses CURNT ist nicht der aktive Master.", 409)
            return None
        device_id = str(self.headers.get("X-CURNT-Device-ID", ""))
        member = cluster.members.get(device_id)
        if member is None or not member.secret:
            self._error("CURNT ist kein Verbundmitglied.", 401)
            return None
        nonce = str(self.headers.get("X-CURNT-Nonce", ""))
        if not REPLAY.accept(nonce):
            self._error("Request wurde bereits verwendet.", 409); return None
        if not verify_signature(
            member.secret, "POST", path, body,
            timestamp=str(self.headers.get("X-CURNT-Timestamp", "")),
            nonce=nonce,
            signature=str(self.headers.get("X-CURNT-Signature", "")),
        ):
            self._error("Authentifizierung fehlgeschlagen.", 401); return None
        return cluster, member

    def _peer_hello(self, body: bytes) -> None:
        cluster = self.store.load_cluster()
        identity = self.store.node_identity()
        if cluster is None or identity is None or not cluster.authority_secret:
            self._error("Kein autorisierter Master-Peer eingerichtet.", 401); return
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            self._error("Ungültige JSON-Daten."); return
        if str(payload.get("cluster_id", "")) != cluster.cluster_id:
            self._error("Falscher CURNT-Verbund.", 409); return
        peer_id = str(self.headers.get("X-CURNT-Peer-ID", ""))
        if peer_id not in {cluster.active_master_id, cluster.standby_master_id} or peer_id == identity.device_id:
            self._error("Nicht autorisierter Master-Peer.", 403); return
        nonce = str(self.headers.get("X-CURNT-Nonce", ""))
        if not REPLAY.accept(nonce):
            self._error("Request wurde bereits verwendet.", 409); return
        if not verify_signature(
            cluster.authority_secret, "POST", "/api/v2/peer-hello", body,
            timestamp=str(self.headers.get("X-CURNT-Timestamp", "")), nonce=nonce,
            signature=str(self.headers.get("X-CURNT-Signature", "")),
        ):
            self._error("Peer-Authentifizierung fehlgeschlagen.", 401); return
        self._json({
            "ok": True, "cluster_id": cluster.cluster_id,
            "active_master_id": cluster.active_master_id, "standby_master_id": cluster.standby_master_id,
            "master_epoch": cluster.master_epoch, "backup_revision": cluster.backup_revision,
            "authority_proof": authority_state_proof(
                cluster.authority_secret, cluster.cluster_id, cluster.active_master_id, cluster.standby_master_id, cluster.master_epoch
            ),
        })

    def _peer_takeover(self, body: bytes) -> None:
        cluster = self.store.load_cluster()
        identity = self.store.node_identity()
        if cluster is None or identity is None or not cluster.authority_secret:
            self._error("Kein autorisierter Master-Peer eingerichtet.", 401); return
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            self._error("Ungültige JSON-Daten."); return
        if str(payload.get("cluster_id", "")) != cluster.cluster_id:
            self._error("Falscher CURNT-Verbund.", 409); return
        peer_id = str(self.headers.get("X-CURNT-Peer-ID", ""))
        # Only the already-authorized standby may demote the current active
        # master, and only by the exact Active<->Standby swap with Epoch +1.
        if identity.device_id != cluster.active_master_id or peer_id != cluster.standby_master_id:
            self._error("Nicht autorisierter Standby-Peer.", 403); return
        nonce = str(self.headers.get("X-CURNT-Nonce", ""))
        if not REPLAY.accept(nonce):
            self._error("Request wurde bereits verwendet.", 409); return
        if not verify_signature(
            cluster.authority_secret, "POST", "/api/v2/peer-takeover", body,
            timestamp=str(self.headers.get("X-CURNT-Timestamp", "")), nonce=nonce,
            signature=str(self.headers.get("X-CURNT-Signature", "")),
        ):
            self._error("Peer-Authentifizierung fehlgeschlagen.", 401); return
        old_active = str(payload.get("old_active_master_id", ""))
        new_active = str(payload.get("new_active_master_id", ""))
        new_standby = str(payload.get("new_standby_master_id", ""))
        try:
            new_epoch = int(payload.get("master_epoch", 0) or 0)
        except Exception:
            new_epoch = 0
        if (old_active, new_active, new_standby, new_epoch) != (
            cluster.active_master_id, cluster.standby_master_id, cluster.active_master_id, cluster.master_epoch + 1
        ):
            self._error("Takeover entspricht nicht dem autorisierten Standby-Wechsel.", 409); return
        if not cluster.accept_authority(active_master_id=new_active, standby_master_id=new_standby, epoch=new_epoch):
            self._error("Takeover-Epoch wurde abgelehnt.", 409); return
        self.store.save_cluster(cluster)
        self.store.update_node_trust(
            role="standby", cluster_id=cluster.cluster_id, active_master_id=new_active,
            standby_master_id=new_standby, master_epoch=new_epoch,
        )
        marker = self.private_dir / "apply_request"
        marker.write_text(f"peer-takeover:{new_epoch}\n", encoding="utf-8")
        marker.chmod(0o600)
        self._json({"ok": True, "applied_epoch": new_epoch})


    def _peer_handover(self, body: bytes) -> None:
        """Accept a planned handover only from the currently authorized active master."""
        identity = self.store.node_identity()
        cluster = self.store.load_cluster()
        if identity is None or cluster is None or not cluster.authority_secret:
            self._error("Master-Peer-Verbundzustand fehlt.", 409); return
        peer_id = str(self.headers.get("X-CURNT-Peer-ID", "")).strip()
        if identity.device_id != cluster.standby_master_id or peer_id != cluster.active_master_id:
            self._error("Nicht autorisierter Active-Master-Peer.", 403); return
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            self._error("Ungültige Handover-Daten."); return
        if str(payload.get("cluster_id", "")) != cluster.cluster_id:
            self._error("Falscher CURNT-Verbund.", 409); return
        nonce = str(self.headers.get("X-CURNT-Nonce", ""))
        if not REPLAY.accept(nonce):
            self._error("Request wurde bereits verwendet.", 409); return
        if not verify_signature(
            cluster.authority_secret, "POST", "/api/v2/peer-handover", body,
            timestamp=str(self.headers.get("X-CURNT-Timestamp", "")), nonce=nonce,
            signature=str(self.headers.get("X-CURNT-Signature", "")),
        ):
            self._error("Peer-Authentifizierung fehlgeschlagen.", 401); return
        try:
            old_active = str(payload.get("old_active_master_id", ""))
            new_active = str(payload.get("new_active_master_id", ""))
            new_standby = str(payload.get("new_standby_master_id", ""))
            new_epoch = int(payload.get("master_epoch", 0) or 0)
        except Exception:
            self._error("Ungültige Handover-Daten."); return
        if (old_active, new_active, new_standby, new_epoch) != (
            cluster.active_master_id, identity.device_id, cluster.active_master_id, cluster.master_epoch + 1
        ):
            self._error("Handover entspricht nicht dem autorisierten Active/Standby-Wechsel.", 409); return
        node_state = self.store.load_node().get("state", {})
        received_revision = int(node_state.get("standby_received_revision", 0) or 0) if isinstance(node_state, dict) else 0
        required_revision = max(1, int(cluster.backup_revision or 0))
        expected_digest = str(payload.get("snapshot_sha256", ""))
        if expected_digest and (received_revision != int(payload.get("backup_revision", 0)) or node_state.get("standby_received_snapshot_sha256") != expected_digest):
            self._error("Finale Übergabesicherung nicht bestätigt.", 409); return
        if received_revision < required_revision:
            self._error("Das aktuelle Disaster-Recovery-Backup ist auf diesem Standby nicht bestätigt.", 409); return
        if not cluster.accept_authority(
            active_master_id=new_active, standby_master_id=new_standby, epoch=new_epoch
        ):
            self._error("Handover-Epoch wurde abgelehnt.", 409); return
        from curnt.gen2.standby import _normalize_authority_metadata
        _normalize_authority_metadata(cluster)
        cluster.standby_confirmed_backup_revision = 0
        cluster.standby_backup_time = 0
        cluster.battery_only_revision = 0
        self.store.save_cluster(cluster)
        self.store.update_node_trust(
            role="active", cluster_id=cluster.cluster_id,
            active_master_id=new_active, standby_master_id=new_standby,
            master_epoch=new_epoch,
        )
        marker = self.private_dir / "apply_request"
        marker.write_text(f"peer-handover:{new_epoch}\\n", encoding="utf-8")
        marker.chmod(0o600)
        self._json({"ok": True, "applied_epoch": new_epoch})


    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path != "/api/v2/pair-info":
            self._error("Nicht gefunden.", 404); return
        window = self._pairing_window()
        if not window:
            self._error("Pairing ist lokal nicht freigegeben.", 403); return
        identity, hardware, trust, state = _initial_node(self.store)
        if self.store.local_role() in {"active", "standby"}:
            self._error("Ein Master/Standby kann nicht als Satellite gekoppelt werden.", 409); return
        self._json({
            "ok": True,
            "device_id": identity.device_id,
            "name": identity.name,
            "room": identity.room,
            "pairing_nonce": str(window.get("pairing_nonce", "")),
            "capabilities_revision": hardware.revision,
            "capabilities": hardware.capabilities(),
            "metadata_revision": max(1, int(state.get("metadata_revision", 1) or 1)),
            "version": VERSION,
        })

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            body = self._body((64 * 1024 * 1024 + 128) if path == "/api/v2/standby-backup" else (64 * 1024 * 1024 if path == "/api/v2/update" else 2_000_000))
        except ValueError as error:
            self._error(str(error), 413); return

        from curnt.gen2.handover_guard import guard
        if path in {"/api/v2/hello", "/api/v2/input", "/api/v2/event", "/api/v2/frame-pull", "/api/v2/authority-status", "/api/v2/standby-backup", "/api/v2/battery-delta", "/api/v2/peer-handover"}:
            with guard(self.private_dir, "authority", path in {"/api/v2/standby-backup", "/api/v2/battery-delta", "/api/v2/peer-handover"}):
                self._post_impl(path, body)
        else:
            self._post_impl(path, body)

    def _post_impl(self, path, body):
        if path == "/api/v2/peer-hello":
            self._peer_hello(body); return
        if path == "/api/v2/peer-takeover":
            self._peer_takeover(body); return
        if path == "/api/v2/peer-handover":
            self._peer_handover(body); return
        if path == "/api/v2/pair":
            self._pair(body); return
        if path in {"/api/v2/hello", "/api/v2/input", "/api/v2/event", "/api/v2/authority-status", "/api/v2/frame-pull"}:
            checked = self._verify_member(path, body)
            if checked is None: return
            cluster, member = checked
            try:
                payload = json.loads(body.decode("utf-8"))
            except Exception:
                self._error("Ungültige JSON-Daten."); return
            if path == "/api/v2/authority-status":
                identity = self.store.node_identity()
                if identity is None:
                    self._error("Lokale Identität fehlt.", 409); return
                local_identity = self.store.node_identity()
                self._json({
                    "ok": True,
                    "cluster_id": cluster.cluster_id,
                    "active_master_id": cluster.active_master_id,
                    "master_name": local_identity.name if local_identity is not None else "CURNT",
                    "master_version": VERSION,
                    "standby_master_id": cluster.standby_master_id,
                    "master_epoch": cluster.master_epoch,
                    "receiver_device_id": identity.device_id,
                    "authority_proof": authority_state_proof(
                        member.secret, cluster.cluster_id, cluster.active_master_id,
                        cluster.standby_master_id, cluster.master_epoch,
                    ),
                })
                return
            if path == "/api/v2/frame-pull":
                current_frame_id = str(payload.get("current_frame_id", "")).strip()
                desired_path = self.private_dir / "desired_frames" / f"{member.device_id}.json"
                desired = _read_json(desired_path)
                desired_id = str(desired.get("frame_id", "")).strip()
                # An actionable battery-node HELLO must not consume the frame
                # cached before that wake. HELLO writes a tiny per-node wake-sync
                # barrier; the ordinary authoritative render clears it implicitly
                # by committing a desired frame newer than requested_at.
                barrier_path = self.private_dir / "frame_barriers" / f"{member.device_id}.json"
                barrier = _read_json(barrier_path)
                barrier_at = float(barrier.get("requested_at", 0.0) or 0.0)
                desired_at = float(desired.get("updated_at", 0.0) or 0.0)
                if barrier_at > 0.0 and desired_at < barrier_at:
                    LOG.info(
                        "ESP-WAKE %s boot=%s barrier_wait age=%.3fs desired_age=%.3fs current=%s desired=%s",
                        member.device_id, str(barrier.get("boot_id", "")), max(0.0, time.time() - barrier_at),
                        desired_at - barrier_at, current_frame_id, desired_id,
                    )
                    from curnt.node_diagnostics import record_event as record_node_diagnostic
                    record_node_diagnostic(self.private_dir, member.device_id, "pull", "response", "wake_render_pending", current_frame_id=current_frame_id, desired_frame_id=desired_id, ready=False, changed=False, payload_bytes=0, http_status=200, wake_reason=str(barrier.get("wake_reason", "")))
                    self._json({"ok": True, "ready": False, "changed": False, "frame_id": desired_id, "render_pending": True, "wake_reason": str(barrier.get("wake_reason", "")), "blocking_reason": str(barrier.get("blocking_reason", "waiting_for_desired_commit")), "barrier_age_ms": int(max(0.0, time.time() - barrier_at) * 1000)})
                    return
                if barrier_at > 0.0 and desired_at >= barrier_at:
                    LOG.info(
                        "ESP-WAKE %s boot=%s barrier_satisfied age=%.3fs commit_after=%.3fs desired=%s",
                        member.device_id, str(barrier.get("boot_id", "")), max(0.0, time.time() - barrier_at),
                        desired_at - barrier_at, desired_id,
                    )
                    try:
                        barrier_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                # ``updated_at`` is cache metadata, never a validity boundary.
                # Battery nodes set min_updated_at from the HELLO response, while
                # the authoritative render is intentionally queued asynchronously
                # after HELLO. Comparing those timestamps creates a permanent race:
                # every wake can reject the previous authoritative desired frame as
                # "too old" before the newly queued render has committed. The next
                # wake then advances the boundary again and starves the node forever.
                #
                # A cached desired frame remains the master's current product truth
                # until a newer evaluation atomically replaces it. Pixel identity is
                # already handled by current_frame_id below, so old ESP firmware may
                # continue sending min_updated_at but it is deliberately ignored.
                self.store.mutate_cluster(lambda current: current.record_authenticated_contact(member.device_id))
                from curnt.node_diagnostics import record_event as record_node_diagnostic
                if not desired_id:
                    record_node_diagnostic(self.private_dir, member.device_id, "pull", "response", "not_ready", current_frame_id=current_frame_id, desired_frame_id="", ready=False, changed=False, payload_bytes=0, http_status=200)
                    self._json({"ok": True, "ready": False, "changed": False, "frame_id": ""})
                    return
                if desired_id == current_frame_id:
                    record_node_diagnostic(self.private_dir, member.device_id, "pull", "response", "unchanged", current_frame_id=current_frame_id, desired_frame_id=desired_id, ready=True, changed=False, payload_bytes=0, http_status=200)
                    self._json({"ok": True, "ready": True, "changed": False, "frame_id": desired_id})
                    return
                try:
                    plaintext = base64.b64decode(str(desired.get("frame_b64", "")), validate=True)
                except Exception:
                    self._error("Gespeicherter Sollframe ist ungültig.", 409); return
                if hashlib.sha256(plaintext).hexdigest() != desired_id:
                    self._error("Gespeicherter Sollframe ist beschädigt.", 409); return
                sealed = seal(member.secret, PURPOSE_FRAME, plaintext, b"/api/v2/frame-pull")
                response = {key: desired.get(key) for key in (
                    "frame_id", "action_id", "width", "height", "format", "transient_seconds",
                    "transient_generation", "hardware_override", "force_apply",
                    "frame_priority", "input_enabled", "display_mode", "night_start", "night_end",
                    "night_mode_active", "seconds_until_night_end", "timezone_offset_seconds",
                )}
                response.update({
                    "ok": True, "ready": True, "changed": True,
                    "sealed_frame_b64": base64.b64encode(sealed).decode("ascii"),
                    "master_time": int(time.time()),
                })
                record_node_diagnostic(self.private_dir, member.device_id, "pull", "response", "changed", current_frame_id=current_frame_id, desired_frame_id=desired_id, ready=True, changed=True, payload_bytes=len(plaintext), sealed_bytes=len(sealed), http_status=200)
                self._json(response)
                return
            if path == "/api/v2/hello":
                revision = max(0, int(payload.get("capabilities_revision", 0) or 0))
                metadata_revision = max(0, int(payload.get("metadata_revision", 0) or 0))
                caps = payload.get("capabilities")
                metadata = payload.get("metadata")
                resync_requested = bool(payload.get("resync_requested", False))
                resync_id = str(payload.get("resync_id", "")).strip()
                # A resync request must be uniquely identifiable. This keeps
                # periodic HELLOs as pure liveness while allowing a node that
                # deliberately invalidated its local frame to request current truth.
                valid_resync = bool(resync_requested and resync_id)
                wake_reason = str(payload.get("wake_reason", "")).strip().lower()
                boundary_wake = wake_reason in {"night_start", "night_end"}
                input_wake = wake_reason == "input"
                input_action = str(payload.get("input_action", "")).strip().lower() if input_wake else ""
                if input_action not in {"previous", "next", "select", "back", "context_action"}:
                    input_action = ""
                input_id = str(payload.get("input_id", "")).strip()[:64] if input_action else ""
                def apply_hello(current):
                    current_member = current.members[member.device_id]
                    incoming_boot = str(payload.get("boot_id", ""))
                    incoming_version = str(payload.get("firmware_version", payload.get("version", "")))
                    incoming_protocol = int(payload.get("protocol_version", 0) or 0)
                    boot_changed = bool(incoming_boot and incoming_boot != current_member.boot_id)
                    was_unreachable = current_member.reachable == "unreachable"
                    protocol_mismatch = bool(incoming_protocol and incoming_protocol != NODE_PROTOCOL_VERSION)
                    need_caps = revision > current_member.capabilities_revision
                    need_meta = metadata_revision > current_member.metadata_revision
                    # A HELLO that actually contains capabilities is authoritative.
                    # Firmware updates may add capability keys without changing the
                    # hardware revision (e.g. ota_transport=stream-v1). Do not drop
                    # those fields merely because the numeric revision is unchanged.
                    if isinstance(caps, dict):
                        current_member.capabilities = dict(caps)
                        current_member.capabilities_revision = max(current_member.capabilities_revision, revision)
                    if isinstance(metadata, dict) and need_meta:
                        current_member.name = str(metadata.get("name", current_member.name)).strip() or "CURNT"
                        current_member.room = str(metadata.get("room", current_member.room)).strip()
                        current_member.metadata_revision = metadata_revision
                    current.record_authenticated_contact(
                        member.device_id,
                        boot_id=incoming_boot,
                        version=incoming_version,
                    )
                    current_member.protocol_version = incoming_protocol
                    current_member.runtime_release = max(0, int(payload.get("runtime_release", 0) or 0))
                    current_member.runtime_schema_max = max(0, int(payload.get("runtime_schema_max", 0) or 0))
                    power = payload.get("power", {}) if isinstance(payload.get("power", {}), dict) else {}
                    current_member.power_mode = str(payload.get("power_mode", power.get("mode", current_member.power_mode or ""))).strip()
                    current_member.maintenance_active = bool(power.get("maintenance_active", payload.get("maintenance_active", False)))
                    current_member.live_active = bool(power.get("live_active", payload.get("live_active", False)))
                    current_member.live_module = str(power.get("live_module", payload.get("live_module", "")) or "").strip()
                    stats = payload.get("battery_stats", {})
                    calibration_changed = False
                    # Battery telemetry is last-known node state, not a per-wake
                    # sample. Missing/empty telemetry must never erase the last
                    # trustworthy value. esp50 may intentionally reuse its RTC
                    # measurement with measured_this_wake=false.
                    if isinstance(stats, dict) and stats:
                        from curnt.battery_calibration import merge_node_battery_stats, node_full_voltage
                        merged_stats, calibration_changed = merge_node_battery_stats(current_member.battery_stats, stats)
                        current_member.battery_stats = merged_stats
                    current_member.sleep_reason = ""
                    current_member.sleeping_since = 0.0
                    current_member.next_wake_at = 0.0
                    compatibility = member_compatibility(current_member)
                    version_mismatch = bool(incoming_version and incoming_version != VERSION)
                    update_required = compatibility.software_update_required
                    # ESP firmware is profile-scoped and has an independent lifecycle.
                    # A staged catalog target becomes actionable only when that ESP
                    # actually wakes and HELLOs; sleeping nodes are never polled.
                    if compatibility.platform == "esp32":
                        from curnt.esp_firmware_catalog import target_for, versions_match, firmware_target_key
                        firmware_target = firmware_target_key(current_member.capabilities, incoming_version)
                        target = target_for(self.private_dir, firmware_target) if firmware_target else None
                        if target is not None and incoming_version and not versions_match(incoming_version, str(target.get("version", ""))):
                            update_required = True
                    actionable = boot_changed or was_unreachable or protocol_mismatch or need_caps or need_meta or valid_resync or boundary_wake or bool(input_action)
                    return (
                        need_caps and not isinstance(caps, dict),
                        need_meta and not isinstance(metadata, dict),
                        actionable,
                        protocol_mismatch,
                        update_required,
                        was_unreachable,
                        calibration_changed,
                    )
                cluster, needs = self.store.mutate_cluster(apply_hello)
                need_capabilities, need_metadata, actionable, protocol_mismatch, update_required, was_unreachable, calibration_changed = needs
                if calibration_changed:
                    from curnt.battery_calibration import node_full_voltage
                    LOG.info("Node %s: 100%%-Akku-Referenz vom Node übernommen: %.3f V",
                             member.device_id, node_full_voltage(cluster.members[member.device_id].battery_stats))
                # ESP/deep-sleep diagnostics are HELLO top-level data, deliberately
                # separate from physical capabilities. Preserve them for support.
                incoming_diagnostics = payload.get("diagnostics")
                if not isinstance(incoming_diagnostics, dict):
                    incoming_diagnostics = payload.get("pull_diagnostics")
                    if isinstance(incoming_diagnostics, dict):
                        incoming_diagnostics = {"schema": 1, "pull": incoming_diagnostics}
                if isinstance(incoming_diagnostics, dict):
                    from curnt.node_diagnostics import ingest as ingest_node_diagnostics
                    ingest_node_diagnostics(self.private_dir, member.device_id, incoming_diagnostics, firmware_version=str(payload.get("firmware_version", payload.get("version", ""))), boot_id=str(payload.get("boot_id", "")))
                stats_for_diag = payload.get("battery_stats", {})
                if isinstance(stats_for_diag, dict) and stats_for_diag:
                    from curnt.node_diagnostics import ingest_battery as ingest_node_battery
                    ingest_node_battery(self.private_dir, member.device_id, stats_for_diag)
                    # Calibration history records only real ADC measurements.
                    # Cached last-known telemetry (measured_this_wake=false) is not a sample.
                    from curnt.battery_history import append_measurement as append_battery_measurement
                    recorded = append_battery_measurement(
                        self.private_dir, member.device_id, stats_for_diag,
                        firmware_version=str(payload.get("version", "") or ""),
                    )
                    if recorded:
                        # Each new durable sample invalidates the standby snapshot.
                        # The normal housekeeping loop batches delivery at most once/minute.
                        from curnt.gen2.battery_delta import mark_battery_dirty
                        mark_battery_dirty(self.store)
                if calibration_changed:
                    # Calibration is part of cluster.json, not the append-only
                    # battery_history delta. A *full* standby snapshot is mandatory,
                    # even when this HELLO had no fresh ADC sample.
                    from curnt.gen2.disaster_recovery import mark_backup_dirty
                    mark_backup_dirty(self.store)
                # Battery telemetry is node-owned measurement/estimation. Threshold,
                # hysteresis and notification policy remain entirely master-owned.
                # Calculate from the durable, merged node state: calibration is
                # only sent on some firmware HELLOs and must survive later
                # packets that omit the full-voltage reference.
                from curnt.battery_calibration import display_estimate, reported_percent
                persisted_member = cluster.members[member.device_id]
                stats = dict(persisted_member.battery_stats or {})
                display_pct, display_curve = display_estimate(stats)
                estimate = display_pct
                persisted_caps = dict(persisted_member.capabilities or {})
                power_caps = dict(persisted_caps.get("power", {})) if isinstance(persisted_caps.get("power", {}), dict) else {}
                if estimate is not None and bool(power_caps.get("battery_operation", False)):
                    try:
                        estimate_value = float(estimate)
                    except (TypeError, ValueError):
                        estimate_value = -1.0
                    if 0.0 <= estimate_value <= 100.0:
                        _append_event(self.private_dir / "master_events.jsonl", {
                            "type": "battery_telemetry", "device_id": member.device_id,
                            "estimated_battery_percent": estimate_value,
                            "node_estimated_battery_percent": reported_percent(stats),
                            "reference_curve": display_curve,
                            "event_id": f"battery:{member.device_id}:{int(time.time() * 1000)}",
                            "timestamp": int(time.time()),
                        })
                persisted_after_hello = cluster.members[member.device_id]
                compatibility = member_compatibility(persisted_after_hello)
                power_caps = dict(persisted_after_hello.capabilities.get("power", {})) if isinstance(persisted_after_hello.capabilities, dict) and isinstance(persisted_after_hello.capabilities.get("power", {}), dict) else {}
                battery_pull_mode = bool(power_caps.get("battery_operation", False)) and bool(power_caps.get("deep_sleep_enabled", False))
                # Wake-sync barrier: an actionable HELLO from a sleeping pull node
                # queues an authoritative render asynchronously. Never let /frame-pull
                # return a desired frame committed before this HELLO. The existing
                # render_pending protocol keeps the ESP awake until the render commit
                # advances desired.updated_at past requested_at. This generalizes the
                # proven night-boundary barrier to every actionable battery wake.
                wake_sync_required = bool(actionable and battery_pull_mode)
                if wake_sync_required:
                    _barrier_requested_at = time.time()
                    _barrier_boot_id = str(payload.get("boot_id", ""))
                    _atomic_json(
                        self.private_dir / "frame_barriers" / f"{member.device_id}.json",
                        {
                            "device_id": member.device_id,
                            "wake_reason": wake_reason or "wake",
                            "boot_id": _barrier_boot_id,
                            "requested_at": _barrier_requested_at,
                            "blocking_reason": "waiting_for_runtime_consumer",
                            "phases": {"hello_received": {"at": _barrier_requested_at}},
                        },
                    )
                    LOG.info(
                        "ESP-WAKE %s boot=%s barrier_created reason=%s at=%.6f",
                        member.device_id, _barrier_boot_id, wake_reason or "wake", _barrier_requested_at,
                    )
                if compatibility.platform == "esp32" and not compatibility.functionally_compatible:
                    from curnt.diagnostic_events import record_event
                    reason = (
                        f"Protokoll v{compatibility.protocol_version} statt v{NODE_PROTOCOL_VERSION}"
                        if not compatibility.protocol_compatible else
                        f"Runtime-Schema ≤{compatibility.runtime_schema_max} statt mindestens v{NODE_RUNTIME_SCHEMA_VERSION}"
                    )
                    record_event(
                        severity="error", component="node_compatibility", device_id=member.device_id,
                        message=f"ESP-Node {member.name or member.device_id} benötigt ein Firmware-Update.",
                        details=reason, dedupe_key=f"node-compatibility:{member.device_id}",
                    )
                if was_unreachable:
                    from curnt.diagnostic_events import record_event
                    record_event(
                        severity="info", component="node_connection", device_id=member.device_id,
                        message=f"{member.name or member.device_id} ist wieder erreichbar.",
                        dedupe_key=f"node-connection:{member.device_id}",
                    )
                # Software delivery is its own HELLO concern. A Raspberry node on
                # an older CURNT release must reach the updater even when this
                # otherwise routine HELLO needs no content render. Keep it out of
                # `actionable` so version drift alone cannot create a frame barrier
                # or force a display refresh.
                if actionable or update_required:
                    _append_event(self.private_dir / "master_events.jsonl", {
                        "type": "hello", "device_id": member.device_id,
                        "boot_id": str(payload.get("boot_id", "")),
                        "satellite_version": str(payload.get("firmware_version", payload.get("version", ""))),
                        "master_version": VERSION,
                        "update_required": bool(update_required),
                        "update_only": bool(update_required and not actionable),
                        "protocol_mismatch": bool(protocol_mismatch),
                        "protocol_version": int(payload.get("protocol_version", 0) or 0),
                        "runtime_schema_max": int(payload.get("runtime_schema_max", 0) or 0),
                        "current_frame_id": str(payload.get("current_frame_id", "")),
                        "resync_requested": bool(valid_resync),
                        "resync_id": resync_id if valid_resync else "",
                        "wake_reason": wake_reason if (boundary_wake or input_wake) else "",
                        "input_action": input_action,
                        "input_id": input_id,
                        "timestamp": int(time.time()),
                    })
                local_identity = self.store.node_identity()
                # Profile-scoped ESP firmware delivery is pull-triggered by HELLO,
                # but the binary transfer itself is still an authenticated Master->Node
                # stream. Tell a battery node synchronously that it must remain awake
                # before the durable HELLO event is consumed by the runtime updater.
                ota_pending = False
                ota_target_version = ""
                ota_hold_seconds = 0
                persisted_for_ota = (self.store.load_cluster() or cluster).members[member.device_id]
                ota_compat = member_compatibility(persisted_for_ota)
                if ota_compat.platform == "esp32":
                    from curnt.esp_firmware_catalog import target_for, versions_match, firmware_target_key
                    ota_reported = str(payload.get("firmware_version", payload.get("version", ""))).strip()
                    ota_firmware_target = firmware_target_key(persisted_for_ota.capabilities, ota_reported)
                    ota_target = target_for(self.private_dir, ota_firmware_target) if ota_firmware_target else None
                    if ota_target is not None:
                        ota_target_version = str(ota_target.get("version", "")).strip()
                        from curnt.esp_ota_state import delivered_for_target
                        already_delivered = delivered_for_target(self.private_dir, member.device_id, ota_target)
                        ota_pending = bool(ota_target_version and ota_reported and not versions_match(ota_reported, ota_target_version) and not already_delivered)
                        if ota_pending:
                            ota_hold_seconds = 120
                self._json({
                    "ok": True,
                    "cluster_id": cluster.cluster_id,
                    "active_master_id": cluster.active_master_id,
                    "master_name": local_identity.name if local_identity is not None else "CURNT",
                    "master_version": VERSION,
                    "standby_master_id": cluster.standby_master_id,
                    "master_epoch": cluster.master_epoch,
                    "need_capabilities": bool(need_capabilities),
                    "need_metadata": bool(need_metadata),
                    "desired_state": "render_pending" if wake_sync_required else "current",
                    "render_pending": bool(wake_sync_required),
                    "wake_reason": wake_reason if (boundary_wake or input_wake) else "",
                    "input_action_accepted": bool(input_action),
                    "resync_accepted": bool(valid_resync),
                    "master_time": time.time(),
                    "power_control": {
                        **__import__("curnt.gen2.power_control", fromlist=["response"]).response(self.store.private_dir, member.device_id),
                        "night": self._night_schedule(member.device_id),
                    },
                    "ota_pending": ota_pending,
                    "ota_target_version": ota_target_version if ota_pending else "",
                    "ota_hold_seconds": ota_hold_seconds,
                    "runtime_contract": {
                        "schema": NODE_RUNTIME_SCHEMA_VERSION,
                        "release": NODE_RUNTIME_RELEASE,
                        "hello_interval_seconds": 60,
                        "hello_retry_base_seconds": 5,
                        "hello_retry_max_seconds": 60,
                    },
                })
                return
            event_id = str(payload.get("event_id", "")).strip()
            if not event_id:
                self._error("event_id fehlt."); return
            # Events are never collapsed like state. They enter the durable local
            # master queue and are ACKed only after that write succeeded.
            if path == "/api/v2/input":
                queued = {
                    "type": "input", "device_id": member.device_id,
                    "event_id": event_id, "input": str(payload.get("input", "")),
                    "gesture": str(payload.get("gesture", "")), "timestamp": int(time.time()),
                }
            else:
                event_type = str(payload.get("event_type", "")).strip()
                if event_type not in {"frame_expired", "power_sleep"}:
                    self._error("Unbekanntes Node-Lifecycle-Ereignis."); return
                queued = {
                    "type": event_type, "device_id": member.device_id,
                    "event_id": event_id, "frame_id": str(payload.get("frame_id", "")).strip(),
                    "generation": str(payload.get("generation", "")).strip(),
                    "reason": str(payload.get("reason", "")).strip(),
                    "sleep_seconds": max(0, int(payload.get("sleep_seconds", 0) or 0)),
                    "sleeping_at": float(payload.get("sleeping_at", 0) or 0),
                    "next_wake_at": float(payload.get("next_wake_at", 0) or 0),
                    # Optional esp60+ diagnostic payload. It is persisted only
                    # after schema/type validation below; older nodes omit it.
                    "wake_timing": payload.get("wake_timing"),
                    "timestamp": int(time.time()),
                }
            _append_event(self.private_dir / "master_events.jsonl", queued)
            def mark_contact(current):
                current.record_authenticated_contact(member.device_id)
                if queued.get("type") == "power_sleep":
                    m = current.members[member.device_id]
                    m.power_mode = "battery_deep_sleep"
                    m.sleep_reason = str(queued.get("reason", ""))
                    m.sleeping_since = float(queued.get("sleeping_at", 0) or time.time())
                    m.next_wake_at = float(queued.get("next_wake_at", 0) or 0)
                    m.last_frame_revision = str(queued.get("frame_id", ""))
            self.store.mutate_cluster(mark_contact)
            if queued.get("type") == "power_sleep":
                # The sleep event is the node's authoritative transition back to
                # Deep Sleep. Persist it in the same durable diagnostic surface
                # used by HELLO/PULL so maintenance -> normal is visible even
                # while the node is physically offline.
                from curnt.node_diagnostics import ingest as ingest_node_diagnostics, record_event as record_node_diagnostic
                ingest_node_diagnostics(
                    self.private_dir, member.device_id,
                    {
                        "schema": 1,
                        "power": {
                            "sleep_reason": str(queued.get("reason", "")),
                            "sleeping_at": float(queued.get("sleeping_at", 0) or time.time()),
                            "next_wake_at": float(queued.get("next_wake_at", 0) or 0),
                            "sleep_seconds": int(queued.get("sleep_seconds", 0) or 0),
                        },
                    },
                )
                record_node_diagnostic(
                    self.private_dir, member.device_id, "power", "sleep", "scheduled",
                    sleep_reason=str(queued.get("reason", "")),
                    sleep_seconds=int(queued.get("sleep_seconds", 0) or 0),
                    next_wake_at=float(queued.get("next_wake_at", 0) or 0),
                )
                from curnt.node_diagnostics import record_wake_timing
                record_wake_timing(
                    self.private_dir, member.device_id, queued.get("wake_timing"),
                    reason=str(queued.get("reason", "")),
                    sleep_seconds=int(queued.get("sleep_seconds", 0) or 0),
                    frame_id=str(queued.get("frame_id", "")),
                    timestamp=float(queued.get("timestamp", time.time()) or time.time()),
                )
            self._json({"ok": True, "accepted_event_id": event_id})
            return

        if path not in {"/api/v2/probe", "/api/v2/frame", "/api/v2/frame-status", "/api/v2/action", "/api/v2/unpair", "/api/v2/standby-backup", "/api/v2/battery-delta", "/api/v2/authority", "/api/v2/update"}:
            self._error("Nicht gefunden.", 404); return
        verified = self._verify_master(path, body)
        if verified is None: return
        identity, hardware, trust, state = verified

        if path == "/api/v2/probe":
            try: payload = json.loads(body.decode("utf-8"))
            except Exception: self._error("Ungültige JSON-Daten."); return
            action_id = str(payload.get("action_id", ""))
            self._json({"ok": True, "applied_id": action_id, "device_id": identity.device_id, "boot_id": str(state.get("boot_id", "")), "version": VERSION})
            return

        if path == "/api/v2/update":
            if self.store.local_role() not in {"satellite", "standby"}:
                self._error("Updates über den Master sind nur für Satellite/Standby zulässig.", 409); return
            version = str(self.headers.get("X-CURNT-Update-Version", "")).strip()
            expected_sha = str(self.headers.get("X-CURNT-Update-SHA256", "")).strip().lower()
            update_source = str(self.headers.get("X-CURNT-Update-Source", "local")).strip().lower() or "local"
            try:
                staged = stage_satellite_update(
                    self.private_dir,
                    self.store,
                    secret=str(trust.get("secret", "")),
                    body=body,
                    version=version,
                    expected_sha=expected_sha,
                    update_source=update_source,
                )
            except Exception as error:
                self._error(str(error), 400); return
            self._json({
                "ok": True,
                "accepted_version": str(staged["accepted_version"]),
                "deduplicated": bool(staged.get("deduplicated", False)),
            })
            return

        if path == "/api/v2/battery-delta":
            if str(trust.get("standby_master_id", "")) != identity.device_id:
                self._error("Dieses CURNT ist nicht als Standby autorisiert.", 403); return
            try:
                from curnt.gen2.battery_delta import apply_delta
                plain = open_sealed(str(trust.get("secret", "")), PURPOSE_BACKUP, body, b"/api/v2/battery-delta")
                revision = int(self.headers.get("X-CURNT-Backup-Revision", "0") or 0)
                current_node = self.store.load_node()
                current_state = current_node.get("state", {}) if isinstance(current_node, dict) else {}
                received = int(current_state.get("standby_received_revision", 0) or 0)
                applied = apply_delta(self.private_dir, plain, revision=revision, received_revision=received)
                # Keep standby's restored cluster revision aligned for a later
                # planned handover; do not change any other master configuration.
                def update_revision(cluster):
                    cluster.backup_revision = max(cluster.backup_revision, applied)
                if self.store.load_cluster() is not None:
                    self.store.mutate_cluster(update_revision)
                self.store.update_node_state(standby_received_revision=applied, standby_received_at=time.time(), standby_received_snapshot_sha256="")
            except Exception as error:
                self._error(str(error), 409); return
            self._json({"ok": True, "applied_revision": applied}); return

        if path == "/api/v2/standby-backup":
            if str(trust.get("standby_master_id", "")) != identity.device_id:
                self._error("Dieses CURNT ist nicht als Standby autorisiert.", 403); return
            try:
                revision = max(1, int(self.headers.get("X-CURNT-Backup-Revision", "0") or 0))
                plain = open_sealed(str(trust.get("secret", "")), PURPOSE_BACKUP, body, b"/api/v2/standby-backup")
                from curnt.gen2.disaster_recovery import inspect_snapshot
                checked_meta = inspect_snapshot(plain)
                if int(checked_meta.get("revision", 0) or 0) != revision:
                    raise ValueError("Backup-Revision stimmt nicht.")
                from curnt.gen2.disaster_recovery import require_monotonic_backup_revision
                current_node = self.store.load_node()
                current_state = current_node.get("state", {}) if isinstance(current_node, dict) else {}
                received = int(current_state.get("standby_received_revision", 0) or 0) if isinstance(current_state, dict) else 0
                require_monotonic_backup_revision(revision, received)
                meta = restore_snapshot(plain, self.private_dir, local_device_id=identity.device_id)
                if int(meta.get("revision", 0) or 0) != revision:
                    raise ValueError("Backup-Revision stimmt nicht.")
                self.store.update_node_trust(
                    role="standby", standby_master_id=identity.device_id,
                    cluster_id=str(trust.get("cluster_id", "")), active_master_id=str(trust.get("active_master_id", "")),
                    master_epoch=int(trust.get("master_epoch", 0) or 0), secret=str(trust.get("secret", "")),
                    master_callback_url=str(trust.get("master_callback_url", "")),
                )
                self.store.update_node_state(
                    standby_received_revision=revision,
                    standby_received_at=time.time(),
                    standby_received_snapshot_sha256=hashlib.sha256(plain).hexdigest(),
                )
            except Exception as error:
                self._error(str(error), 400); return
            self._json({"ok": True, "applied_revision": revision, "snapshot_sha256": __import__("hashlib").sha256(plain).hexdigest()}); return

        if path == "/api/v2/authority":
            try:
                payload = json.loads(body.decode("utf-8"))
                new_active = str(payload.get("active_master_id", "")); new_standby = str(payload.get("standby_master_id", ""))
                new_epoch = int(payload.get("master_epoch", 0) or 0)
            except Exception:
                self._error("Ungültige Authority-Daten."); return
            old_active = str(trust.get("active_master_id", "")); authorized_standby = str(trust.get("standby_master_id", ""))
            old_epoch = int(trust.get("master_epoch", 0) or 0)
            if not authorized_standby or (new_active, new_standby, new_epoch) != (authorized_standby, old_active, old_epoch + 1):
                self._error("Authority-Wechsel ist nicht autorisiert.", 409); return
            self.store.update_node_trust(active_master_id=new_active, standby_master_id=new_standby, master_epoch=new_epoch)
            self._json({"ok": True, "applied_epoch": new_epoch}); return

        if path == "/api/v2/frame-status":
            frame_id = str(payload.get("frame_id", "")).strip()
            action_id = str(payload.get("action_id", "")).strip()
            if not frame_id:
                raise ValueError("Frame-ID fehlt.")
            if not action_id:
                raise ValueError("Action-ID fehlt.")
            current_action = str(state.get("current_frame_action_id", "")).strip()
            applying_action = str(state.get("applying_frame_action_id", "")).strip()
            failed_action = str(state.get("failed_frame_action_id", "")).strip()
            pending_action = str(state.get("pending_frame_action_id", "")).strip()
            if failed_action == action_id:
                frame_state = "failed"
            elif applying_action == action_id:
                frame_state = "applying"
            elif current_action == action_id:
                frame_state = "applied"
            elif pending_action == action_id:
                frame_state = "pending"
            else:
                frame_state = "unknown"
            result = {"ok": True, "frame_id": frame_id, "action_id": action_id, "state": frame_state}
            if frame_state == "failed":
                result["error"] = str(state.get("failed_frame_error", "")).strip()
            self._json(result)
            return

        if path == "/api/v2/frame":
            self._frame(identity, hardware, trust, state, body)
            return
        if path == "/api/v2/action":
            self._action(identity, hardware, trust, state, body); return
        if path == "/api/v2/unpair":
            try: payload = json.loads(body.decode("utf-8"))
            except Exception: self._error("Ungültige JSON-Daten."); return
            action_id = str(payload.get("action_id", ""))
            self.store.save_node(identity, hardware, {}, state={})
            self._json({"ok": True, "applied_id": action_id})
            return

    def _pair(self, body: bytes) -> None:
        window = self._pairing_window()
        if not window:
            self._error("Pairing ist lokal nicht freigegeben.", 403); return
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            self._error("Ungültige JSON-Daten."); return
        identity, hardware, trust, state = _initial_node(self.store)
        if self.store.local_role() in {"active", "standby"}:
            self._error("Ein Master/Standby kann nicht als Satellite gekoppelt werden.", 409); return
        cluster_id = str(payload.get("cluster_id", ""))
        active_master_id = str(payload.get("active_master_id", ""))
        peer_host = str(self.client_address[0]).strip()
        callback = _master_callback_from_peer(peer_host)
        try: epoch = int(payload.get("master_epoch", 0) or 0)
        except ValueError: epoch = 0
        nonce = str(window.get("pairing_nonce", ""))
        code = str(window.get("code", ""))
        expected = pairing_proof(code, cluster_id, nonce, identity.device_id)
        import hmac
        if not cluster_id or not active_master_id or epoch <= 0 or not callback or not hmac.compare_digest(expected, str(payload.get("proof", ""))):
            self._error("Pairing-Code oder Verbunddaten sind ungültig.", 401); return
        secret = secrets.token_urlsafe(32)
        trust = {
            "role": "satellite",
            "cluster_id": cluster_id,
            "active_master_id": active_master_id,
            "master_epoch": epoch,
            "master_callback_url": callback,
            "secret": secret,
        }
        self.store.save_node(identity, hardware, trust, state=state)
        (self.private_dir / "pairing_window.json").unlink(missing_ok=True)
        self._json({
            "ok": True,
            "device_id": identity.device_id,
            "name": identity.name,
            "room": identity.room,
            "version": VERSION,
            "capabilities_revision": hardware.revision,
            "capabilities": hardware.capabilities(),
            "metadata_revision": max(1, int(state.get("metadata_revision", 1) or 1)),
            "sealed_secret": seal_pairing_secret(code, nonce, cluster_id, identity.device_id, secret),
        })

    def _frame(self, identity: DeviceIdentity, hardware: NodeHardware, trust: dict[str, Any], state: dict[str, Any], body: bytes) -> None:
        action_id = str(self.headers.get("X-CURNT-Action-ID", "")).strip()
        frame_id = str(self.headers.get("X-CURNT-Frame-ID", "")).strip()
        if not action_id or not frame_id:
            self._error("Frame-ID/Aktions-ID fehlt."); return

        # A framebuffer is desired STATE, not an imperative action. It must never
        # be suppressed merely because the same pixels/action were shown earlier
        # in this boot: another frame may be visible now. Every authenticated
        # request therefore replaces the one pending desired-state slot.
        current_boot = str(state.get("boot_id", "")).strip()

        try:
            plaintext = open_sealed(str(trust.get("secret", "")), PURPOSE_FRAME, body, b"/api/v2/frame")
            width = int(self.headers.get("X-CURNT-Width", "0") or 0)
            height = int(self.headers.get("X-CURNT-Height", "0") or 0)
            if width <= 0 or height <= 0 or len(plaintext) != ((width + 7) // 8) * height:
                raise ValueError("Framegröße ist ungültig.")
            if hashlib.sha256(plaintext).hexdigest() != frame_id:
                raise ValueError("Frame-Hash stimmt nicht.")
            display_mode = str(self.headers.get("X-CURNT-Display-Mode", "overview")).strip().lower()
            if display_mode not in {"overview", "curnt"}:
                raise ValueError("Ungültiger Display-Modus im Sollframe.")
            frame_priority = str(self.headers.get("X-CURNT-Frame-Priority", "normal")).strip().lower() or "normal"
            if frame_priority not in {"normal", "temporary", "urgent"}:
                raise ValueError("Ungültige Frame-Priorität.")
            import base64
            pending = {
                "action": "node_frame",
                "frame_id": frame_id,
                "transfer_id": action_id,
                "width": width,
                "height": height,
                "pillow_bits_b64": base64.b64encode(bytes((~value) & 0xFF for value in plaintext)).decode("ascii"),
                "resync": str(self.headers.get("X-CURNT-Resync", "0")) == "1",
                "transient_seconds": max(0, int(self.headers.get("X-CURNT-Transient-Seconds", "0") or 0)),
                "transient_generation": str(self.headers.get("X-CURNT-Transient-Generation", "")).strip(),
                "hardware_override": str(self.headers.get("X-CURNT-Hardware-Override", "0")) == "1",
                "force_apply": str(self.headers.get("X-CURNT-Force-Apply", "0")) == "1",
                "frame_priority": frame_priority,
                "input_enabled": str(self.headers.get("X-CURNT-Input-Enabled", "0")) == "1",
                "display_mode": display_mode,
                "node_boot_id": current_boot,
                "cluster_id": str(trust.get("cluster_id", "")),
                "active_master_id": str(trust.get("active_master_id", "")),
                "master_epoch": int(trust.get("master_epoch", 0) or 0),
                "accepted_at": time.time(),
            }
            # Exactly one desired framebuffer exists on the node. Atomic replace
            # gives strict latest-wins semantics without a frame queue.
            _atomic_json(self.private_dir / "node_frame_pending.json", pending)
        except Exception as error:
            self._error(str(error), 400); return

        self.store.mutate_node_state(lambda current: current.update({
            "pending_frame_id": frame_id,
            "pending_frame_action_id": action_id,
            "pending_frame_received_at": time.time(),
        }))
        self._json({
            "ok": True,
            "accepted_id": action_id,
            "frame_id": frame_id,
            "pending": True,
            "hardware_override": str(self.headers.get("X-CURNT-Hardware-Override", "0")) == "1",
            "force_apply": str(self.headers.get("X-CURNT-Force-Apply", "0")) == "1",
            "frame_priority": frame_priority,
        })

    def _action(self, identity: DeviceIdentity, hardware: NodeHardware, trust: dict[str, Any], state: dict[str, Any], body: bytes) -> None:
        try: payload = json.loads(body.decode("utf-8"))
        except Exception: self._error("Ungültige JSON-Daten."); return
        action_id = str(payload.get("action_id", "")).strip()
        kind = str(payload.get("kind", "")).strip()
        action = dict(payload.get("payload", {})) if isinstance(payload.get("payload", {}), dict) else {}
        action_result: dict[str, Any] = {}
        applied = [str(item) for item in state.get("applied_actions", []) if str(item)] if isinstance(state.get("applied_actions", []), list) else []
        # A cached action acknowledgement is not evidence that a standby grant
        # still exists. Revocation must win over delayed/replayed grants.
        if kind == "authorize_standby":
            requested = str(action.get("standby_master_id", "")).strip()
            if requested and str(trust.get("standby_revoked_id", "")).strip() == requested:
                self._error("Standby-Autorisierung wurde entzogen; erneute Vergabe erfordert einen neuen kontrollierten Vorgang.", 409); return
            if action_id in applied and str(trust.get("standby_master_id", "")).strip() != requested:
                self._error("Veraltete Standby-Bestätigung passt nicht zum aktuellen Vertrauenszustand.", 409); return
        if kind == "revoke_standby":
            expected = str(action.get("expected_standby_master_id", "")).strip()
            current = str(trust.get("standby_master_id", "")).strip()
            revoked = str(trust.get("standby_revoked_id", "")).strip()
            # A lost acknowledgement must be safely retryable, including after
            # the new standby was granted. Never treat a cached response as
            # proof of revocation while the old grant is still active.
            if not expected or (current != expected and revoked != expected):
                self._error("Standby-Entzug abgelehnt: erwartete Autorisierung stimmt nicht überein.", 409); return
            if current and current != expected and revoked == expected:
                self._json({"ok": True, "applied_id": action_id, "deduplicated": True}); return
            if not current and revoked == expected:
                self._json({"ok": True, "applied_id": action_id, "deduplicated": True}); return
        if action_id in applied and not (kind == "revoke_standby" and str(trust.get("standby_master_id", "")).strip() == str(action.get("expected_standby_master_id", "")).strip()):
            self._json({"ok": True, "applied_id": action_id, "deduplicated": True}); return
        if kind == "authorize_standby":
            standby_id = str(action.get("standby_master_id", "")).strip()
            standby_callback = str(action.get("standby_callback_url", "")).strip()
            if not standby_id or not standby_callback:
                self._error("Standby-Identität oder Adresse fehlt."); return
            self.store.update_node_trust(
                standby_master_id=standby_id,
                standby_callback_url=standby_callback,
                # Preserve the revoked identity across authorization of a
                # different standby: an old delayed grant must stay invalid.
                standby_revoked_id=str(trust.get("standby_revoked_id", "")),
            )
        elif kind == "revoke_standby":
            expected = str(action.get("expected_standby_master_id", "")).strip()
            current = str(trust.get("standby_master_id", "")).strip()
            if not expected or current != expected:
                self._error("Standby-Entzug abgelehnt: erwartete Autorisierung stimmt nicht überein.", 409); return
            # Keep pairing, active-master trust, device identity and hardware intact.
            self.store.update_node_trust(standby_master_id="", standby_callback_url="", role="satellite", standby_revoked_id=expected)
        elif kind in {"lighting", "hardware_test"}:
            command = dict(action)
            if kind == "hardware_test":
                test_action = str(command.get("action", "")).strip().lower()
                if test_action not in {"backlight", "touch"}:
                    self._error("Unbekannter Hardwaretest."); return
                command = {"command": "test_" + test_action}
            command["command_id"] = action_id
            _atomic_json(self.private_dir / "hardware_command.json", command)
            ack = _wait_json(self.private_dir / "hardware_command_ack.json", "command_id", action_id, 30.0)
            if not ack or not bool(ack.get("applied", False)):
                self._error(str(ack.get("error", "Hardwareaktion wurde nicht bestätigt.")) if ack else "Hardwareaktion wurde nicht bestätigt.", 504); return
            if isinstance(ack.get("result", {}), dict):
                action_result = dict(ack.get("result", {}))
        elif kind == "reboot":
            marker = self.private_dir / "reboot_request"
            marker.write_text(action_id + "\n", encoding="utf-8"); os.chmod(marker, 0o600)
        else:
            self._error("Unbekannte Generation-2-Aktion."); return
        def remember(current):
            entries = [str(item) for item in current.get("applied_actions", []) if str(item)] if isinstance(current.get("applied_actions", []), list) else []
            if action_id not in entries:
                entries.append(action_id)
            current["applied_actions"] = entries[-128:]
            current["last_applied_at"] = time.time()
        self.store.mutate_node_state(remember)
        response = {"ok": True, "applied_id": action_id}
        if action_result:
            response["result"] = action_result
        self._json(response)



class _DiscoveryHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        raw, sock = self.request
        try:
            request = json.loads(raw.decode("utf-8"))
        except Exception:
            return
        if not isinstance(request, dict) or request.get("type") != MAGIC_REQUEST:
            return
        private_dir = Path(getattr(self.server, "private_dir"))
        store = Generation2Store(private_dir)
        identity, _, _, _ = _initial_node(store)
        payload = {
            "type": MAGIC_RESPONSE,
            "nonce": str(request.get("nonce", "")),
            "device_id": identity.device_id,
            "name": identity.name,
            "room": identity.room,
            "role": store.local_role(),
            "port": DEFAULT_PORT,
            "version": VERSION,
        }
        sock.sendto(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), self.client_address)


class _DiscoveryServer(socketserver.ThreadingUDPServer):
    allow_reuse_address = True
    daemon_threads = True


def run(private_dir: Path, host: str = "0.0.0.0", port: int = DEFAULT_PORT) -> None:
    private_dir = Path(private_dir)
    private_dir.mkdir(parents=True, exist_ok=True)
    _initial_node(Generation2Store(private_dir))
    server = ThreadingHTTPServer((host, int(port)), Generation2Handler)
    server.private_dir = private_dir  # type: ignore[attr-defined]
    udp = _DiscoveryServer(("0.0.0.0", DISCOVERY_PORT), _DiscoveryHandler)
    udp.private_dir = private_dir  # type: ignore[attr-defined]
    thread = threading.Thread(target=udp.serve_forever, name="curnt-gen2-discovery", daemon=True)
    thread.start()
    print(f"CURNT Generation-2 node API listening on :{port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        udp.shutdown(); udp.server_close(); server.server_close()


def main() -> int:
    private_dir = Path(os.environ.get("CURNT_PRIVATE_DIR", "/opt/curnt/private"))
    run(private_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
