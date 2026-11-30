from __future__ import annotations

import hashlib
import hmac
import json
import ssl
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

from PIL import Image

from curnt.gen2.security import PURPOSE_BACKUP, PURPOSE_FRAME, PURPOSE_UPDATE, auth_headers, authority_state_proof, open_pairing_secret, pairing_proof, seal
from curnt.gen2.state import ClusterMember, stable_action_id


class ConversationError(RuntimeError):
    """The remote CURNT was reached, but the authenticated conversation failed."""
    pass


class TransportUnavailable(ConversationError):
    """No usable network conversation with the CURNT endpoint could be established."""
    pass


class TransportBusy(ConversationError):
    """The node is reachable but temporarily cannot accept the desired state."""
    pass


def _json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _request_json(url: str, path: str, *, method: str = "POST", body: bytes = b"", headers: Mapping[str, str] | None = None, timeout: float = 5.0) -> dict[str, Any]:
    request = urllib.request.Request(url.rstrip("/") + path, data=body if method != "GET" else None, method=method, headers=dict(headers or {}))
    context = ssl.create_default_context() if request.full_url.startswith("https://") else None
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read(64 * 1024)
    except urllib.error.HTTPError as error:
        # An HTTP response proves that the node endpoint was reached. The request
        # may have been rejected or the hardware action may have failed, but this
        # is not evidence that the CURNT itself is offline.
        payload: dict[str, Any] = {}
        try:
            decoded = json.loads(error.read(16 * 1024).decode("utf-8"))
            payload = decoded if isinstance(decoded, dict) else {}
            message = str(payload.get("error", ""))
        except Exception:
            message = ""
        if int(error.code) in {429, 503}:
            raise TransportBusy(message or f"HTTP {error.code}") from error
        raise ConversationError(message or f"HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as error:
        raise TransportUnavailable(str(error)) from error
    except Exception as error:
        raise ConversationError(str(error)) from error
    if not raw:
        return {}
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as error:
        raise ConversationError("Ungültige Antwort vom CURNT-Gerät.") from error
    if not isinstance(payload, dict):
        raise ConversationError("Ungültige Antwort vom CURNT-Gerät.")
    return payload


def _display_error_message(reason: str) -> str:
    code = str(reason or "").strip()
    known = {
        "busy_timeout": "Das E-Paper antwortet nicht auf den Refresh (BUSY-Timeout).",
        "frame_geometry": "Das Vorschaubild passt nicht zur konfigurierten Displaygröße.",
    }
    return known.get(code, code or "Der Displaytreiber hat keinen Fehlergrund geliefert.")


@dataclass(frozen=True)
class Authority:
    cluster_id: str
    active_master_id: str
    epoch: int

    def headers(self) -> dict[str, str]:
        return {
            "X-CURNT-Cluster-ID": self.cluster_id,
            "X-CURNT-Master-ID": self.active_master_id,
            "X-CURNT-Master-Epoch": str(self.epoch),
        }


class MasterNodeClient:
    """Generation-2 master → node conversations.

    No status polling lives here.  Every method is a real user/runtime action;
    its success is therefore also the reachability signal.
    """

    def __init__(self, authority: Authority, *, timeout: float = 5.0):
        self.authority = authority
        self.timeout = float(timeout)

    @staticmethod
    def endpoint(member: ClusterMember) -> str:
        if not member.host:
            raise ConversationError("Für das CURNT ist keine erreichbare Adresse bekannt.")
        scheme = "https" if str(member.host).startswith("https://") else "http"
        host = str(member.host).replace("http://", "").replace("https://", "").rstrip("/")
        return f"{scheme}://{host}:{int(member.port)}"

    def _signed(self, member: ClusterMember, path: str, payload: Mapping[str, Any], *, timeout: float | None = None) -> dict[str, Any]:
        if not member.secret:
            raise ConversationError("CURNT ist nicht gekoppelt.")
        body = _json_bytes(payload)
        headers = {"Content-Type": "application/json", **auth_headers(member.secret, "POST", path, body), **self.authority.headers()}
        return _request_json(self.endpoint(member), path, body=body, headers=headers, timeout=self.timeout if timeout is None else timeout)

    def probe(self, member: ClusterMember) -> dict[str, Any]:
        action_id = stable_action_id("probe", {"device_id": member.device_id, "epoch": self.authority.epoch})
        result = self._signed(member, "/api/v2/probe", {"action_id": action_id})
        if str(result.get("applied_id", "")) != action_id:
            raise ConversationError("CURNT hat den Verbindungstest nicht bestätigt.")
        return result

    def action(self, member: ClusterMember, kind: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        action_id = stable_action_id(kind, payload)
        result = self._signed(member, "/api/v2/action", {"action_id": action_id, "kind": str(kind), "payload": dict(payload)}, timeout=max(self.timeout, 30.0))
        if str(result.get("applied_id", "")) != action_id:
            raise ConversationError("CURNT hat die Hardwareaktion nicht bestätigt.")
        return result

    def esp32_streaming_update(self, member: ClusterMember, firmware: bytes, *, version: str, source: str = "local") -> dict[str, Any]:
        """Send an ESP32 OTA image as a binary-safe authenticated raw body.

        The ESP writes this body incrementally to its inactive OTA partition.
        Authentication covers the exact raw body; the receiver must verify the
        request signature and SHA-256 before selecting the new boot partition.
        This intentionally avoids the Gen-2 AES-GCM envelope, whose API requires
        buffering the complete ciphertext before it can be authenticated.
        """
        body = bytes(firmware)
        digest = hashlib.sha256(body).hexdigest()
        path = "/api/v2/update"
        headers = {
            "Content-Type": "application/octet-stream",
            "X-CURNT-Update-Transport": "stream-v1",
            "X-CURNT-Update-Version": str(version),
            "X-CURNT-Update-SHA256": digest,
            "X-CURNT-Update-Size": str(len(body)),
            "X-CURNT-Update-Source": str(source or "local"),
            **auth_headers(member.secret, "POST", path, body),
            **self.authority.headers(),
        }
        result = _request_json(
            self.endpoint(member), path, body=body, headers=headers,
            timeout=max(self.timeout, 180.0),
        )
        if str(result.get("accepted_version", "")) != str(version):
            raise ConversationError("ESP32 hat das Streaming-OTA nicht bestätigt.")
        return result

    def satellite_update(self, member: ClusterMember, archive: bytes, *, version: str, source: str = "local") -> dict[str, Any]:
        """Stage an authorized release on a trusted Pi node."""
        plaintext = bytes(archive)
        digest = hashlib.sha256(plaintext).hexdigest()
        path = "/api/v2/update"
        body = seal(member.secret, PURPOSE_UPDATE, plaintext, path.encode("utf-8"))
        headers = {
            "Content-Type": "application/octet-stream",
            "X-CURNT-Update-Version": str(version),
            "X-CURNT-Update-SHA256": digest,
            "X-CURNT-Update-Source": str(source or "local"),
            **auth_headers(member.secret, "POST", path, body),
            **self.authority.headers(),
        }
        result = _request_json(
            self.endpoint(member), path, body=body, headers=headers,
            timeout=max(self.timeout, 120.0),
        )
        if str(result.get("accepted_version", "")) != str(version):
            raise ConversationError("CURNT hat das Satellite-Update nicht bestätigt.")
        return result

    def frame(
        self,
        member: ClusterMember,
        image: Image.Image,
        *,
        resync: bool = False,
        transient_seconds: int = 0,
        transient_generation: str = "",
        hardware_override: bool = False,
        force_apply: bool = False,
        frame_priority: str = "normal",
        input_enabled: bool = False,
        display_mode: str = "overview",
    ) -> dict[str, Any]:
        converted = image.convert("1")
        width, height = converted.size
        plaintext = bytes((~value) & 0xFF for value in converted.tobytes())
        frame_id = hashlib.sha256(plaintext).hexdigest()
        transient_seconds = max(0, int(transient_seconds or 0))
        transient_generation = str(transient_generation or "").strip()
        display_mode = str(display_mode or "overview").strip().lower()
        if display_mode not in {"overview", "curnt"}:
            raise ValueError("Ungültiger Display-Modus für Frame-Metadaten.")
        frame_priority = str(frame_priority or "normal").strip().lower()
        if frame_priority not in {"normal", "temporary", "urgent"}:
            raise ValueError("Ungültige Frame-Priorität.")
        action_id = stable_action_id(
            "frame",
            {
                "frame_id": frame_id,
                "transient_seconds": transient_seconds,
                "transient_generation": transient_generation,
                "hardware_override": bool(hardware_override),
                "force_apply": bool(force_apply),
                "frame_priority": frame_priority,
                "input_enabled": bool(input_enabled),
                "display_mode": display_mode,
            },
        )
        path = "/api/v2/frame"
        body = seal(member.secret, PURPOSE_FRAME, plaintext, path.encode("utf-8"))
        headers = {
            "Content-Type": "application/octet-stream",
            "X-CURNT-Format": "1bpp-black-msb",
            "X-CURNT-Width": str(width),
            "X-CURNT-Height": str(height),
            "X-CURNT-Frame-ID": frame_id,
            "X-CURNT-Action-ID": action_id,
            "X-CURNT-Resync": "1" if resync else "0",
            "X-CURNT-Transient-Seconds": str(transient_seconds),
            "X-CURNT-Transient-Generation": transient_generation,
            "X-CURNT-Hardware-Override": "1" if hardware_override else "0",
            "X-CURNT-Force-Apply": "1" if force_apply else "0",
            "X-CURNT-Frame-Priority": frame_priority,
            "X-CURNT-Input-Enabled": "1" if input_enabled else "0",
            "X-CURNT-Display-Mode": display_mode,
            **auth_headers(member.secret, "POST", path, body),
            **self.authority.headers(),
        }
        # `/frame` acknowledges durable desired-state acceptance only. Physical
        # E-Paper apply is deliberately node-owned and may happen later from the
        # single latest-wins pending slot.
        result = _request_json(
            self.endpoint(member),
            path,
            body=body,
            headers=headers,
            timeout=max(self.timeout, 10.0),
        )
        if str(result.get("accepted_id", "")) != action_id or str(result.get("frame_id", "")) != frame_id:
            raise ConversationError("CURNT hat den Sollframe nicht bestätigt.")
        if hardware_override and result.get("hardware_override") is not True:
            raise ConversationError(
                "Der Display-Node bestätigt den Hardware-Override nicht. "
                "Bitte die Node-Firmware auf die aktuelle CURNT-Version aktualisieren."
            )
        if force_apply and result.get("force_apply") is not True:
            raise ConversationError(
                "Der Display-Node bestätigt den manuellen E-Paper-Test nicht vollständig. "
                "Bitte die Node-Firmware auf die aktuelle CURNT-Version aktualisieren."
            )
        if str(result.get("frame_priority", "normal")) != frame_priority:
            raise ConversationError(
                "Der Display-Node bestätigt die Frame-Priorität nicht. "
                "Bitte die ESP-Firmware auf die aktuelle CURNT-Version aktualisieren."
            )
        return result

    def frame_status(self, member: ClusterMember, frame_id: str, *, action_id: str) -> dict[str, Any]:
        frame_id = str(frame_id or "").strip()
        action_id = str(action_id or "").strip()
        if not frame_id:
            raise ValueError("Frame-ID fehlt.")
        if not action_id:
            raise ValueError("Action-ID fehlt.")
        payload = {"frame_id": frame_id, "action_id": action_id}
        result = self._signed(member, "/api/v2/frame-status", payload)
        if str(result.get("frame_id", "")) != frame_id:
            raise ConversationError("CURNT hat einen ungültigen Frame-Status geliefert.")
        if str(result.get("action_id", "")) != action_id:
            raise ConversationError(
                "Der Display-Node kann diesen manuellen Refresh nicht eindeutig bestätigen. "
                "Bitte die Node-Firmware auf die aktuelle CURNT-Version aktualisieren."
            )
        return result

    def wait_frame_applied(
        self,
        member: ClusterMember,
        frame_id: str,
        *,
        action_id: str,
        timeout: float = 45.0,
        poll_interval: float = 1.0,
    ) -> dict[str, Any]:
        """Wait for physical E-Paper completion of one explicit frame.

        This is used only for user-facing/manual actions. Normal rendering stays
        asynchronous and event-driven; there is no background status polling.
        """
        deadline = time.monotonic() + max(1.0, float(timeout))
        last: dict[str, Any] = {"frame_id": str(frame_id), "state": "unknown"}
        transient_transport_error = ""
        while time.monotonic() < deadline:
            try:
                last = self.frame_status(member, frame_id, action_id=action_id)
                transient_transport_error = ""
            except (TransportBusy, TransportUnavailable) as error:
                # The frame POST already established an authenticated conversation
                # and durable acceptance. While E-Paper is physically refreshing,
                # a Pi node can briefly refuse/close a status-poll connection. That
                # must not turn an accepted manual preview into a false failure.
                # Keep polling this exact action_id until Apply or the user-facing
                # timeout expires. Normal rendering has no such polling loop.
                transient_transport_error = str(error)
                time.sleep(max(0.05, float(poll_interval)))
                continue
            state = str(last.get("state", "")).strip().lower()
            if state == "applied":
                return last
            if state in {"failed", "rejected"}:
                reason = _display_error_message(str(last.get("error", "")))
                raise ConversationError("E-Paper-Vorschau fehlgeschlagen: " + reason)
            time.sleep(max(0.05, float(poll_interval)))
        state = str(last.get("state", "unknown")).strip().lower() or "unknown"
        labels = {
            "pending": "Der Auftrag wartet noch auf den Displaytreiber.",
            "applying": "Der Displaytreiber hat den Refresh begonnen, aber nicht abgeschlossen.",
            "unknown": "Der Node kann den Zustand dieses konkreten Refresh-Auftrags nicht mehr zuordnen.",
        }
        detail = labels.get(state, f"Letzter Status: {state}.")
        if transient_transport_error:
            detail += " Der Node hatte während der Bestätigungsabfrage vorübergehend keine HTTP-Antwort geliefert."
        raise ConversationError(
            "Der manuelle E-Paper-Refresh wurde nicht bestätigt. " + detail
        )

    def unpair(self, member: ClusterMember) -> dict[str, Any]:
        action_id = stable_action_id("unpair", {"device_id": member.device_id})
        return self._signed(member, "/api/v2/unpair", {"action_id": action_id})

    def authorize_standby(self, member: ClusterMember, standby_device_id: str, standby_callback_url: str) -> dict[str, Any]:
        return self.action(member, "authorize_standby", {
            "standby_master_id": str(standby_device_id),
            "standby_callback_url": str(standby_callback_url),
        })

    def revoke_standby(self, member: ClusterMember, expected_standby_id: str) -> dict[str, Any]:
        """Revoke one exact standby grant; do not unpair or change device identity."""
        return self.action(member, "revoke_standby", {
            "expected_standby_master_id": str(expected_standby_id),
        })

    def battery_delta(self, member: ClusterMember, payload: bytes, revision: int) -> dict[str, Any]:
        path = "/api/v2/battery-delta"
        body = seal(member.secret, PURPOSE_BACKUP, bytes(payload), path.encode("utf-8"))
        headers = {
            "Content-Type": "application/octet-stream",
            "X-CURNT-Backup-Revision": str(int(revision)),
            **auth_headers(member.secret, "POST", path, body),
            **self.authority.headers(),
        }
        result = _request_json(self.endpoint(member), path, body=body, headers=headers, timeout=max(self.timeout, 30.0))
        if int(result.get("applied_revision", -1)) != int(revision):
            raise ConversationError("Standby hat die Akku-Differenz nicht bestätigt.")
        return result

    def standby_backup(self, member: ClusterMember, snapshot: bytes, revision: int) -> dict[str, Any]:
        path = "/api/v2/standby-backup"
        body = seal(member.secret, PURPOSE_BACKUP, bytes(snapshot), path.encode("utf-8"))
        headers = {
            "Content-Type": "application/octet-stream",
            "X-CURNT-Backup-Revision": str(int(revision)),
            **auth_headers(member.secret, "POST", path, body),
            **self.authority.headers(),
        }
        result = _request_json(self.endpoint(member), path, body=body, headers=headers, timeout=max(self.timeout, 90.0))
        if int(result.get("applied_revision", -1)) != int(revision):
            raise ConversationError("Standby hat das Disaster-Recovery-Backup nicht bestätigt.")
        return result

    def authority_transition(
        self, member: ClusterMember, *, new_active_master_id: str, new_standby_master_id: str, new_epoch: int
    ) -> dict[str, Any]:
        # Signed with the node's existing secret and the pre-transition authority headers.
        # The node accepts exactly the pre-authorized Active<->Standby swap +1.
        return self._signed(member, "/api/v2/authority", {
            "active_master_id": str(new_active_master_id),
            "standby_master_id": str(new_standby_master_id),
            "master_epoch": int(new_epoch),
        })


class MasterPeerClient:
    """One-shot active/standby boot conversation; never a polling channel."""

    def __init__(self, *, cluster_id: str, device_id: str, authority_secret: str, timeout: float = 4.0):
        self.cluster_id = str(cluster_id); self.device_id = str(device_id); self.secret = str(authority_secret); self.timeout = float(timeout)

    def hello(self, peer_url: str, epoch: int) -> dict[str, Any]:
        path = "/api/v2/peer-hello"
        body = _json_bytes({"cluster_id": self.cluster_id, "device_id": self.device_id, "master_epoch": int(epoch)})
        headers = {"Content-Type": "application/json", "X-CURNT-Peer-ID": self.device_id, **auth_headers(self.secret, "POST", path, body)}
        result = _request_json(str(peer_url).rstrip("/"), path, body=body, headers=headers, timeout=self.timeout)
        expected = authority_state_proof(
            self.secret, str(result.get("cluster_id", "")), str(result.get("active_master_id", "")),
            str(result.get("standby_master_id", "")), int(result.get("master_epoch", 0) or 0),
        )
        if not hmac.compare_digest(expected, str(result.get("authority_proof", ""))):
            raise ConversationError("Master-Peer-Antwort ist nicht authentifiziert.")
        return result

    def takeover(self, peer_url: str, *, old_active_master_id: str, new_active_master_id: str, new_epoch: int) -> dict[str, Any]:
        """Tell the former active master about the explicit authorized takeover.

        This is a one-shot peer conversation using the pre-shared authority
        secret. It is not a heartbeat or leader-election channel.
        """
        path = "/api/v2/peer-takeover"
        body = _json_bytes({
            "cluster_id": self.cluster_id,
            "old_active_master_id": str(old_active_master_id),
            "new_active_master_id": str(new_active_master_id),
            "new_standby_master_id": str(old_active_master_id),
            "master_epoch": int(new_epoch),
        })
        headers = {
            "Content-Type": "application/json",
            "X-CURNT-Peer-ID": self.device_id,
            **auth_headers(self.secret, "POST", path, body),
        }
        result = _request_json(str(peer_url).rstrip("/"), path, body=body, headers=headers, timeout=self.timeout)
        if int(result.get("applied_epoch", 0) or 0) != int(new_epoch):
            raise ConversationError("Alter Master hat die neue Authority-Epoch nicht bestätigt.")
        return result


    def handover(self, peer_url: str, *, old_active_master_id: str, new_active_master_id: str, new_epoch: int, backup_revision: int = 0, snapshot_sha256: str = "") -> dict[str, Any]:
        """Ask the authorized standby to accept a planned master handover."""
        path = "/api/v2/peer-handover"
        body = _json_bytes({
            "cluster_id": self.cluster_id,
            "old_active_master_id": str(old_active_master_id),
            "new_active_master_id": str(new_active_master_id),
            "new_standby_master_id": str(old_active_master_id),
            "master_epoch": int(new_epoch),
            "backup_revision": int(backup_revision),
            "snapshot_sha256": str(snapshot_sha256),
        })
        headers = {
            "Content-Type": "application/json",
            "X-CURNT-Peer-ID": self.device_id,
            **auth_headers(self.secret, "POST", path, body),
        }
        result = _request_json(str(peer_url).rstrip("/"), path, body=body, headers=headers, timeout=self.timeout)
        if int(result.get("applied_epoch", 0) or 0) != int(new_epoch):
            raise ConversationError("Standby hat die geplante Masterübergabe nicht bestätigt.")
        return result


class NodeMasterClient:
    """Generation-2 node → active-master conversations."""

    def __init__(self, *, master_url: str, device_id: str, secret: str, timeout: float = 5.0):
        self.master_url = str(master_url).rstrip("/")
        self.device_id = str(device_id)
        self.secret = str(secret)
        self.timeout = float(timeout)

    def _post(self, path: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        body = _json_bytes(payload)
        headers = {"Content-Type": "application/json", "X-CURNT-Device-ID": self.device_id, **auth_headers(self.secret, "POST", path, body)}
        return _request_json(self.master_url, path, body=body, headers=headers, timeout=self.timeout)

    def hello(self, *, boot_id: str, version: str, capabilities_revision: int, metadata_revision: int = 1, capabilities: Mapping[str, Any] | None = None, metadata: Mapping[str, Any] | None = None, current_frame_id: str = "", resync_requested: bool = False, resync_id: str = "", power: Mapping[str, Any] | None = None, battery_stats: Mapping[str, Any] | None = None, diagnostics: Mapping[str, Any] | None = None, wake_reason: str = "", input_action: str = "", input_id: str = "") -> dict[str, Any]:
        payload: dict[str, Any] = {
            "device_id": self.device_id,
            "boot_id": str(boot_id),
            "version": str(version),
            "capabilities_revision": int(capabilities_revision),
            "metadata_revision": int(metadata_revision),
            "current_frame_id": str(current_frame_id),
        }
        if resync_requested and str(resync_id).strip():
            payload["resync_requested"] = True
            payload["resync_id"] = str(resync_id).strip()
        wake = str(wake_reason).strip().lower()
        if wake in {"night_start", "night_end", "input"}:
            payload["wake_reason"] = wake
        action = str(input_action).strip().lower()
        if wake == "input" and action in {"previous", "next", "select", "back", "context_action"}:
            payload["input_action"] = action
            if str(input_id).strip():
                payload["input_id"] = str(input_id).strip()[:64]
        if capabilities is not None:
            payload["capabilities"] = dict(capabilities)
        if metadata is not None:
            payload["metadata"] = dict(metadata)
        if power is not None:
            payload["power"] = dict(power)
        if battery_stats is not None:
            payload["battery_stats"] = dict(battery_stats)
        if diagnostics is not None:
            payload["diagnostics"] = dict(diagnostics)
        return self._post("/api/v2/hello", payload)

    def input_event(self, *, input_id: str, gesture: str, event_id: str) -> dict[str, Any]:
        return self._post("/api/v2/input", {"event_id": str(event_id), "input": str(input_id), "gesture": str(gesture)})

    def lifecycle_event(
        self,
        *,
        event_id: str,
        event_type: str,
        frame_id: str = "",
        generation: str = "",
    ) -> dict[str, Any]:
        return self._post("/api/v2/event", {
            "event_id": str(event_id),
            "event_type": str(event_type),
            "frame_id": str(frame_id),
            "generation": str(generation),
        })

    def authority_status(self) -> dict[str, Any]:
        result = self._post("/api/v2/authority-status", {"device_id": self.device_id})
        expected = authority_state_proof(
            self.secret,
            str(result.get("cluster_id", "")),
            str(result.get("active_master_id", "")),
            str(result.get("standby_master_id", "")),
            int(result.get("master_epoch", 0) or 0),
        )
        if not hmac.compare_digest(expected, str(result.get("authority_proof", ""))):
            raise ConversationError("Ungültiger Authority-Nachweis.")
        return result


def pair_node(*, node_url: str, pairing_code: str, cluster_id: str, active_master_id: str, master_epoch: int, timeout: float = 5.0) -> dict[str, Any]:
    info = _request_json(str(node_url), "/api/v2/pair-info", method="GET", timeout=timeout)
    device_id = str(info.get("device_id", ""))
    nonce = str(info.get("pairing_nonce", ""))
    if not device_id or not nonce:
        raise ConversationError("CURNT befindet sich nicht im Pairing-Modus.")
    payload = {
        "cluster_id": str(cluster_id),
        "active_master_id": str(active_master_id),
        "master_epoch": int(master_epoch),
        "proof": pairing_proof(pairing_code, cluster_id, nonce, device_id),
    }
    body = _json_bytes(payload)
    response = _request_json(str(node_url), "/api/v2/pair", body=body, headers={"Content-Type": "application/json"}, timeout=timeout)
    secret = open_pairing_secret(pairing_code, nonce, cluster_id, device_id, str(response.get("sealed_secret", "")))
    response["secret"] = secret
    return response
