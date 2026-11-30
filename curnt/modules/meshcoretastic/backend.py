from __future__ import annotations
import asyncio
from datetime import datetime, timezone
import hashlib
import logging
import os
import fcntl
from contextlib import contextmanager
from pathlib import Path
from typing import Callable
from .models import MeshMessage
from .channels import channel_key, channel_slot
from .contacts import resolve_contact, is_full_public_key

LOG = logging.getLogger(__name__)

def _key_hex(value) -> str:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex().lower()
    return str(value or "").strip().lower().replace("0x", "")

def _contact_for_prefix(client, contacts, prefix: str):
    """Resolve a DM recipient using meshcore_py's own contact index first.

    get_contacts() populates the client contact table; the public helper is the
    authoritative prefix lookup and avoids duplicating library internals.
    """
    prefix=_key_hex(prefix)
    if not prefix:
        return None
    try:
        contact=client.get_contact_by_key_prefix(prefix)
        if isinstance(contact, dict):
            return contact
    except Exception:
        pass
    matches=[]
    for key, contact in dict(contacts or {}).items():
        if not isinstance(contact, dict):
            continue
        public_key=_key_hex(contact.get("public_key") or key)
        if public_key.startswith(prefix):
            candidate=dict(contact)
            candidate.setdefault("public_key", public_key)
            matches.append(candidate)
    return matches[0] if len(matches)==1 else None

async def _read_contacts(client, *, timeout: float = 90.0) -> dict:
    """Read the complete Companion contact table.

    meshcore_py 2.3.14 has its own per-contact inactivity timeout (default 5 s).
    A Companion may hold up to hundreds of contacts, so CURNT must pass the
    long timeout to get_contacts() itself; wrapping the default call only puts
    a larger ceiling around an operation that already aborted after 5 s.
    """
    from meshcore import EventType
    wait=max(10.0, float(timeout))
    result=await asyncio.wait_for(client.commands.get_contacts(timeout=wait), timeout=wait + 10.0)
    if result is None or result.type == EventType.ERROR:
        detail=dict(getattr(result, "payload", {}) or {}) if result is not None else {}
        raise RuntimeError(str(detail.get("reason") or detail.get("error") or "MeshCore-Kontakte konnten nicht geladen werden."))
    payload=getattr(result, "payload", None)
    if not isinstance(payload, dict):
        raise RuntimeError("MeshCore-Kontaktliste hat ein unerwartetes Format.")
    return dict(payload)


async def _read_self_info(client, *, timeout: float = 8.0) -> dict:
    """Read the Companion's own advertised identity.

    DEVICE_INFO contains capabilities/model data, not the advertised node name.
    APP_START/SELF_INFO is the protocol authority for the local Companion name.
    Older/mock clients without send_appstart remain compatible.
    """
    command = getattr(getattr(client, "commands", None), "send_appstart", None)
    if not callable(command):
        return {}
    try:
        result = await asyncio.wait_for(command(), timeout=max(1.0, float(timeout)))
        payload = getattr(result, "payload", None)
        return dict(payload) if isinstance(payload, dict) else {}
    except Exception as exc:
        LOG.debug("MeshCore SELF_INFO nicht gelesen: %s", exc)
        return {}

class MeshCorePoller:
    """Short-lived MeshCore BLE session.

    Pairing/bonding belongs to BlueZ. Each poll opens GATT, reads device/channels,
    fetches queued messages for a short bounded window and disconnects. Contacts
    are cached persistently and refreshed only when needed.
    No permanent BLE session and no background scan are used.
    """
    def __init__(self, address: str):
        self.address = str(address).strip().upper()

    @staticmethod
    def _message_id(kind: str, payload: dict) -> str:
        basis = "|".join([kind, str(payload.get("sender_timestamp", "")), str(payload.get("channel_idx", "")), str(payload.get("pubkey_prefix", "")), str(payload.get("text", ""))])
        return "meshcore:" + hashlib.sha256(basis.encode("utf-8", "replace")).hexdigest()[:32]

    @contextmanager
    def _session_lock(self):
        # curnt.service (poller) and curnt-config.service (web app) are separate
        # processes. Serialize short BLE sessions so a manual send cannot race
        # the periodic pull against the same companion.
        token = hashlib.sha256(self.address.encode("utf-8", "replace")).hexdigest()[:16]
        # PrivateTmp=true gives curnt.service and curnt-config.service different
        # /tmp namespaces, so a /tmp lock does NOT serialize the two processes.
        # Both services share the CURNT private directory; keep the lock there.
        private_config = Path(os.environ.get("CURNT_PRIVATE_CONFIG", "/opt/curnt/private/config.toml"))
        path = private_config.parent / f".meshcore-{token}.lock"
        with path.open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def fetch(self, emit: Callable[[MeshMessage], None], *, fetch_seconds: float = 4.0, outbox=(), update_outbox=None, management=(), completed_management=None, cached_contacts=(), cached_channels=(), cached_device=None, refresh_metadata=True) -> dict:
        with self._session_lock():
            return asyncio.run(self._fetch(emit, fetch_seconds=max(1.0, min(10.0, float(fetch_seconds))), outbox=tuple(outbox or ()), update_outbox=update_outbox, management=tuple(management or ()), completed_management=completed_management, cached_contacts=tuple(cached_contacts or ()), cached_channels=tuple(cached_channels or ()), cached_device=dict(cached_device or {}), refresh_metadata=bool(refresh_metadata)))

    def send_channel(self, channel_index: int, text: str) -> dict:
        with self._session_lock():
            return asyncio.run(self._send_channel(int(channel_index), str(text)))

    def send_direct(self, contact_prefix: str, text: str) -> dict:
        with self._session_lock():
            return asyncio.run(self._send_direct(str(contact_prefix), str(text)))

    async def _connect(self):
        try:
            from meshcore import MeshCore
        except ImportError as exc:
            raise RuntimeError("Python-Paket 'meshcore' fehlt.") from exc
        return await asyncio.wait_for(
            MeshCore.create_ble(self.address, auto_reconnect=False, max_reconnect_attempts=0), timeout=20.0
        )

    async def _send_channel(self, channel_index: int, text: str) -> dict:
        from meshcore import EventType
        message = str(text).strip()
        if not message:
            raise ValueError("Nachricht ist leer.")
        client = None
        try:
            client = await self._connect()
            self_info = await _read_self_info(client)
            own_name = str(self_info.get("adv_name") or self_info.get("name") or "").strip()
            if own_name:
                byte_limit = max(0, 160 - len(own_name.encode("utf-8")) - 2)
                used = len(message.encode("utf-8"))
                if used > byte_limit:
                    raise ValueError(f"MeshCore-Channel-Nachricht ist zu lang ({used}/{byte_limit} Byte).")
            result = await asyncio.wait_for(client.commands.send_chan_msg(int(channel_index), message), timeout=12.0)
            if result.type == EventType.ERROR:
                raise RuntimeError(str(dict(result.payload or {}).get("error") or "MeshCore hat die Nachricht abgelehnt."))
            return {"ok": True, "kind": "channel", "channel_index": int(channel_index), "text": message}
        finally:
            if client is not None:
                try: await asyncio.wait_for(client.disconnect(), timeout=5.0)
                except Exception: pass

    async def _send_direct(self, contact_prefix: str, text: str) -> dict:
        from meshcore import EventType
        message = str(text).strip()
        prefix = str(contact_prefix).strip().lower()
        if not message:
            raise ValueError("Nachricht ist leer.")
        used = len(message.encode("utf-8"))
        if used > 160:
            raise ValueError(f"MeshCore-Direktnachricht ist zu lang ({used}/160 Byte).")
        if not prefix:
            raise ValueError("MeshCore-Kontakt fehlt.")
        client = None
        try:
            client = await self._connect()
            contacts = await _read_contacts(client)
            matches = []
            for key, contact in contacts.items():
                if not isinstance(contact, dict):
                    continue
                public_key = str(contact.get("public_key") or key or "").lower()
                if public_key.startswith(prefix):
                    matches.append(contact)
            if len(matches) != 1:
                raise ValueError("Der MeshCore-Kontakt ist nicht mehr eindeutig verfügbar. Bitte erst eine neue Nachricht von diesem Kontakt empfangen.")
            result = await asyncio.wait_for(client.commands.send_msg(matches[0], message), timeout=12.0)
            if result.type == EventType.ERROR:
                raise RuntimeError(str(dict(result.payload or {}).get("error") or "MeshCore hat die Nachricht abgelehnt."))
            return {"ok": True, "kind": "direct", "contact_prefix": prefix, "contact_name": str(matches[0].get("adv_name") or prefix), "text": message}
        finally:
            if client is not None:
                try: await asyncio.wait_for(client.disconnect(), timeout=5.0)
                except Exception: pass

    def discover_contacts(self) -> list[dict]:
        """Explicitly refresh the Companion contact table."""
        with self._session_lock():
            return asyncio.run(self._discover_contacts())

    async def _discover_contacts(self) -> list[dict]:
        from meshcore import EventType
        client=None
        try:
            client=await self._connect()
            contacts=await _read_contacts(client)
            from .contacts import contact_cache
            return contact_cache(contacts)
        finally:
            if client is not None:
                try: await asyncio.wait_for(client.disconnect(),timeout=5.0)
                except Exception: pass

    def discover_channels(self) -> dict:
        """Read device/channel metadata without fetching queued messages."""
        with self._session_lock():
            return asyncio.run(self._discover_channels())

    async def _discover_channels(self) -> dict:
        """Read one *complete* device/channel snapshot.

        Channel metadata is configuration, not best-effort telemetry.  A timeout
        or ERROR for even one advertised slot makes the snapshot incomplete and
        must never be allowed to replace CURNT's last-known-good channel list.
        """
        try:
            from meshcore import MeshCore, EventType
        except ImportError as exc:
            raise RuntimeError("Python-Paket 'meshcore' fehlt.") from exc
        client = None
        channels: list[dict] = []
        try:
            client = await asyncio.wait_for(
                MeshCore.create_ble(self.address, auto_reconnect=False, max_reconnect_attempts=0),
                timeout=20.0,
            )
            self_info = await _read_self_info(client)
            device = await asyncio.wait_for(client.commands.send_device_query(), timeout=8.0)
            if device is None or device.type == EventType.ERROR:
                detail = dict(getattr(device, "payload", {}) or {}) if device is not None else {}
                raise RuntimeError(str(detail.get("reason") or detail.get("error") or "MeshCore-Geräteinformationen konnten nicht geladen werden."))
            device_payload = dict(device.payload or {})
            if self_info:
                device_payload.update({k: v for k, v in self_info.items() if k not in device_payload or k in {"name", "public_key"}})
            max_channels = max(0, int(device_payload.get("max_channels", 0) or 0))
            if max_channels <= 0:
                raise RuntimeError("MeshCore meldet keine gültige Channel-Kapazität; vorhandener Channel-Stand bleibt erhalten.")
            for idx in range(max_channels):
                try:
                    result = await asyncio.wait_for(client.commands.get_channel(idx), timeout=5.0)
                except asyncio.TimeoutError as exc:
                    raise RuntimeError(f"MeshCore-Channel-Snapshot unvollständig: Slot {idx} antwortet nicht.") from exc
                if result is None or result.type == EventType.ERROR:
                    detail = dict(getattr(result, "payload", {}) or {}) if result is not None else {}
                    reason = str(detail.get("reason") or detail.get("error") or "Fehler")
                    raise RuntimeError(f"MeshCore-Channel-Snapshot unvollständig: Slot {idx}: {reason}")
                payload = dict(result.payload or {})
                name = str(payload.get("name") or payload.get("channel_name") or "").strip()
                if name:
                    secret = payload.get("secret") or payload.get("channel_secret") or b""
                    key = channel_key(name, secret)
                    channels.append({"id": key, "key": key, "index": idx, "name": name, "secret": (bytes(secret).hex() if isinstance(secret, (bytes, bytearray)) else str(secret or ""))})
            contacts_cache = []
            contacts_ok = False
            try:
                contacts_result = await _read_contacts(client)
                contacts_ok = True
                for key, contact in contacts_result.items():
                    if not isinstance(contact, dict):
                        continue
                    public_key = _key_hex(contact.get("public_key") or key)
                    if public_key:
                        contacts_cache.append({"public_key": public_key, "name": str(contact.get("adv_name") or contact.get("name") or public_key[:12])})
            except Exception as exc:
                LOG.warning("MeshCore Kontaktliste beim manuellen Channel-Abruf nicht gelesen: %s", exc)
            return {"device": device_payload, "channels": channels, "channels_ok": True, "contacts": contacts_cache, "contacts_ok": contacts_ok}
        finally:
            if client is not None:
                try:
                    await asyncio.wait_for(client.disconnect(), timeout=5.0)
                except Exception:
                    pass

    async def _fetch(self, emit, *, fetch_seconds: float, outbox=(), update_outbox=None, management=(), completed_management=None, cached_contacts=(), cached_channels=(), cached_device=None, refresh_metadata=True) -> dict:
        try:
            from meshcore import MeshCore, EventType
        except ImportError as exc:
            raise RuntimeError("Python-Paket 'meshcore' fehlt.") from exc
        client = None
        channels: list[dict] = []
        device_payload: dict = {}
        delivered = 0
        try:
            client = await asyncio.wait_for(
                MeshCore.create_ble(self.address, auto_reconnect=False, max_reconnect_attempts=0),
                timeout=20.0,
            )
            # Device/channel metadata changes rarely. The old path issued DEVICE_QUERY
            # plus up to 32 GET_CHANNEL writes before *every* one-minute message
            # pull. Besides needless GATT traffic, this made a short mailbox poll a
            # long command burst. Reuse the last authoritative snapshot and refresh
            # it periodically or whenever channel management is pending.
            device_payload = dict(cached_device or {})
            channels = [dict(x) for x in cached_channels if isinstance(x, dict)]
            refresh_metadata = bool(refresh_metadata or management or not device_payload or not channels)
            metadata_complete = not refresh_metadata
            if refresh_metadata:
                self_info = await _read_self_info(client)
                device = await asyncio.wait_for(client.commands.send_device_query(), timeout=8.0)
                if device is None or device.type == EventType.ERROR:
                    detail = dict(getattr(device, "payload", {}) or {}) if device is not None else {}
                    raise RuntimeError(str(detail.get("reason") or detail.get("error") or "MeshCore-Geräteinformationen konnten nicht geladen werden."))
                candidate_device = dict(device.payload or {})
                if self_info:
                    candidate_device.update({k: v for k, v in self_info.items() if k not in candidate_device or k in {"name", "public_key"}})
                candidate_channels = []
            management_sent = {}
            for op in management:
                if str(op.get("op", "")) not in {"set_channel", "delete_channel"}:
                    continue
                try:
                    index = int(op.get("index"))
                    deleting = str(op.get("op")) == "delete_channel"
                    name = "" if deleting else str(op.get("name", ""))
                    secret = bytes(16) if deleting else bytes.fromhex(str(op.get("secret", "")))
                    if len(secret) != 16:
                        raise ValueError("Channel-Secret muss 16 Byte lang sein")
                    result = await asyncio.wait_for(client.commands.set_channel(index, name, secret), timeout=8.0)
                    if result.type == EventType.ERROR:
                        LOG.warning("MeshCore Channel-Änderung abgelehnt: %s", result.payload)
                        continue
                    management_sent[index] = op
                except Exception as exc:
                    LOG.warning("MeshCore Channel-Änderung wartet: %s", exc)
            if refresh_metadata:
                max_channels = max(0, int(candidate_device.get("max_channels", 0) or 0))
                if max_channels <= 0:
                    raise RuntimeError("MeshCore meldet keine gültige Channel-Kapazität; vorhandener Channel-Stand bleibt erhalten.")
                for idx in range(max_channels):
                    try:
                        result = await asyncio.wait_for(client.commands.get_channel(idx), timeout=5.0)
                    except asyncio.TimeoutError as exc:
                        raise RuntimeError(f"MeshCore-Channel-Snapshot unvollständig: Slot {idx} antwortet nicht.") from exc
                    if result is None or result.type == EventType.ERROR:
                        detail = dict(getattr(result, "payload", {}) or {}) if result is not None else {}
                        reason = str(detail.get("reason") or detail.get("error") or "Fehler")
                        raise RuntimeError(f"MeshCore-Channel-Snapshot unvollständig: Slot {idx}: {reason}")
                    payload = dict(result.payload or {})
                    name = str(payload.get("name") or payload.get("channel_name") or "").strip()
                    if name:
                        secret = payload.get("secret") or payload.get("channel_secret") or b""
                        key = channel_key(name, secret)
                        candidate_channels.append({"id": key, "key": key, "index": idx, "name": name, "secret": (bytes(secret).hex() if isinstance(secret, (bytes, bytearray)) else str(secret or ""))})
                device_payload = candidate_device
                channels = candidate_channels
                metadata_complete = True
            # A management operation is complete only after authoritative readback.
            # This prevents stale pending tabs from surviving a failed write and
            # prevents a successful write from being acknowledged before it exists.
            if completed_management is not None:
                channel_by_index = {int(x["index"]): x for x in channels}
                for index, op in management_sent.items():
                    deleting = str(op.get("op")) == "delete_channel"
                    current = channel_by_index.get(index)
                    confirmed = current is None if deleting else bool(current and str(current.get("name", "")) == str(op.get("name", "")))
                    if confirmed:
                        completed_management.append(str(op.get("id", "")))
            # Normal pulls use CURNT's persistent contact cache. Reading all up to
            # 350 Companion contacts on every short BLE session is unnecessary.
            contacts={}
            for cached in cached_contacts:
                if not isinstance(cached, dict):
                    continue
                key=_key_hex(cached.get("public_key", ""))
                if is_full_public_key(key):
                    contacts[key]={"public_key":key,"adv_name":str(cached.get("name") or key[:12])}
            contacts_ok=False
            unknown_direct_prefixes=set()

            async def refresh_contacts_if_needed(force=False):
                nonlocal contacts, contacts_ok
                if contacts and not force:
                    return
                try:
                    contacts=await _read_contacts(client); contacts_ok=True
                except Exception as exc:
                    LOG.warning("MeshCore Kontaktliste nicht gelesen: %s", exc)

            # First use seeds the persistent cache once. Later sessions skip this.
            if not contacts:
                await refresh_contacts_if_needed(force=True)

            def sender_for(prefix: str) -> str:
                p = _key_hex(prefix)
                resolved = resolve_contact(contacts, p)
                return str(resolved.get("name") or p or "Unbekannt")

            # Ask meshcore_py to decrypt channel RF logs. This lets its packet parser
            # attach a stable msg_hash to RX_LOG_DATA; we can then correlate the
            # actual RF packet with the queued channel message without guessing.
            try:
                client.set_decrypt_channel_logs(True)
            except Exception:
                pass
            rf_by_msg_hash = {}

            async def rx_log(event):
                p = dict(event.payload or {})
                msg_hash = p.get("msg_hash")
                if msg_hash is None:
                    return
                rf_by_msg_hash[int(msg_hash)] = {
                    key: p[key] for key in (
                        "route_type", "route_typename", "transport_code",
                        "path_len", "path_hash_size", "path", "snr", "rssi",
                        "recv_time", "pkt_hash"
                    ) if key in p
                }

            async def direct(event):
                nonlocal delivered
                p = dict(event.payload or {}); text = str(p.get("text", "")).strip()
                if not text: return
                # Message framing already decodes the upper two path bits into
                # path_hash_mode. Preserve the real size; never derive it from
                # the already-decoded path_len. Direct (255) has no hash size.
                try:
                    mode = int(p.get("path_hash_mode"))
                    if mode >= 0: p["path_hash_size"] = mode + 1
                except (TypeError, ValueError):
                    pass
                prefix=_key_hex(p.get("pubkey_prefix", ""))
                contact_matches=[]
                for key, contact in contacts.items():
                    if not isinstance(contact,dict): continue
                    public_key=_key_hex(contact.get("public_key") or key)
                    if public_key.startswith(prefix): contact_matches.append(public_key)
                if len(contact_matches)==1 and is_full_public_key(contact_matches[0]):
                    p["contact_public_key"]=contact_matches[0]
                    p["contact_name"]=sender_for(prefix)
                elif prefix:
                    unknown_direct_prefixes.add(prefix)
                ts = int(p.get("sender_timestamp", 0) or 0)
                emit(MeshMessage(self._message_id("direct", p), "meshcore-ble", "direct", sender_for(prefix), text, datetime.fromtimestamp(ts, tz=timezone.utc) if ts else datetime.now(timezone.utc), snr=p.get("SNR", p.get("snr")), rssi=p.get("RSSI", p.get("rssi")), protocol_data=p))
                delivered += 1

            async def channel(event):
                nonlocal delivered
                p = dict(event.payload or {}); raw_text = str(p.get("text", "")); text = raw_text.strip()
                if not text: return
                try:
                    mode = int(p.get("path_hash_mode"))
                    if mode >= 0: p["path_hash_size"] = mode + 1
                except (TypeError, ValueError):
                    pass
                # Correlate RX_LOG_DATA by the same timestamp+text hash used by
                # meshcore_py. Only exact matches are merged.
                try:
                    msg_hash = int.from_bytes(hashlib.sha256(int(p.get("sender_timestamp",0) or 0).to_bytes(4,"little",signed=False) + raw_text.encode("utf-8")).digest()[:4], "little")
                    rf = rf_by_msg_hash.pop(msg_hash, None)
                    if rf:
                        p["rf_log"] = rf
                        for key in ("route_type","route_typename","transport_code","path","rssi","recv_time","pkt_hash"):
                            if key in rf: p[key] = rf[key]
                        # RX log is authoritative for these radio measurements.
                        if "path_len" in rf: p["path_len"] = rf["path_len"]
                        if "path_hash_size" in rf: p["path_hash_size"] = rf["path_hash_size"]
                        if "snr" in rf: p["SNR"] = rf["snr"]
                        if "rssi" in rf: p["RSSI"] = rf["rssi"]
                except (TypeError, ValueError, OverflowError):
                    pass
                idx = int(p.get("channel_idx", 0) or 0); ts = int(p.get("sender_timestamp", 0) or 0)
                sender = ""
                if ":" in text:
                    candidate, _ = text.split(":", 1)
                    if candidate.strip() and len(candidate.strip()) <= 40: sender = candidate.strip()
                channel_info = next((x for x in channels if int(x["index"]) == idx), None)
                name = str(channel_info.get("name")) if channel_info else f"Channel {idx}"
                key = str(channel_info.get("key") or channel_key(name, channel_info.get("secret", ""))) if channel_info else channel_key(name)
                p["channel_index"] = idx
                p["channel_key"] = key
                emit(MeshMessage(self._message_id("channel", p), "meshcore-ble", "channel", sender or "MeshCore", text, datetime.fromtimestamp(ts, tz=timezone.utc) if ts else datetime.now(timezone.utc), channel_id=key, channel_name=name, channel_index=idx, snr=p.get("SNR", p.get("snr")), rssi=p.get("RSSI", p.get("rssi")), protocol_data=p))
                delivered += 1

            client.subscribe(EventType.RX_LOG_DATA, rx_log)

            # Drain the Companion hand-off queue to its protocol-defined end.
            # Every GET_MESSAGE result is terminal for that individual command:
            # a message continues the drain, NO_MORE_MSGS completes it, and
            # no_event_received means the queue stayed quiet for the command
            # timeout and therefore completes this short polling session too.
            # Any other ERROR aborts the session immediately.  In particular,
            # never retry GET_MESSAGE on the same client after meshcore_py has
            # reported a transport/command error: its connection flag can lag
            # behind BlueZ and is not a safe retry oracle.
            drain_deadline = asyncio.get_running_loop().time() + 120.0
            while True:
                remaining = drain_deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise RuntimeError("MeshCore Nachrichtenqueue nicht innerhalb von 120 s geleert")
                try:
                    result = await asyncio.wait_for(
                        client.commands.get_msg(timeout=min(5.0, remaining)),
                        timeout=min(8.0, remaining),
                    )
                except asyncio.TimeoutError as exc:
                    raise RuntimeError("MeshCore Nachrichtenabruf hat das Zeitlimit überschritten") from exc
                if result.type == EventType.NO_MORE_MSGS:
                    break
                if result.type == EventType.CONTACT_MSG_RECV:
                    await direct(result)
                    continue
                if result.type == EventType.CHANNEL_MSG_RECV:
                    await channel(result)
                    continue
                if result.type == EventType.ERROR:
                    payload = dict(result.payload or {})
                    reason = str(payload.get("reason", "") or "").strip().lower()
                    if reason == "no_event_received":
                        break
                    raise RuntimeError(f"MeshCore Nachrichtenabruf fehlgeschlagen: {result.payload}")

            # A new/unknown DM peer is the only automatic reason to refresh the
            # full contact table during an otherwise normal pull. The just-stored
            # message keeps its prefix; presentation resolves it from the new cache.
            if unknown_direct_prefixes:
                await refresh_contacts_if_needed(force=True)

            sent_count = 0
            async def apply_send_context(pdata: dict) -> None:
                scope=str(pdata.get("send_scope", "") or "").strip().lower()
                try: size=int(pdata.get("path_hash_size", 1) or 1)
                except (TypeError, ValueError): size=1
                if size not in {1,2,3}: size=1
                # meshcore_py exposes mode 0/1/2 for 1/2/3-byte path hashes.
                result=await asyncio.wait_for(client.commands.set_path_hash_mode(size-1), timeout=8.0)
                if result.type == EventType.ERROR:
                    raise ValueError(str(dict(result.payload or {}).get("error") or "Path-Hash-Größe wurde vom Companion abgelehnt."))
                result=await asyncio.wait_for(client.commands.set_flood_scope(scope), timeout=8.0)
                if result.type == EventType.ERROR:
                    raise ValueError(str(dict(result.payload or {}).get("error") or "Region/Scope wurde vom Companion abgelehnt."))

            sent_count = 0
            for queued in outbox:
                pdata = dict(getattr(queued, "protocol_data", {}) or {})
                try:
                    await apply_send_context(pdata)
                    if str(getattr(queued, "type", "")) == "channel":
                        # A send attempt is counted only when a transport command
                        # is actually issued, never merely because the queue was inspected.
                        attempts = (int(pdata.get("send_attempts", 0) or 0) if int(pdata.get("attempt_counter_version", 0) or 0) >= 2 else 0) + 1
                        if update_outbox:
                            update_outbox(queued.message_id, send_attempts=attempts, attempt_counter_version=2, last_send_error="")
                        LOG.info("MeshCore Outbox send: id=%s channel=%s attempt=%s", queued.message_id, getattr(queued, "channel_id", ""), attempts)
                        slot = channel_slot(channels, str(getattr(queued, "channel_id", "")))
                        if slot is None:
                            raise ValueError("Channel ist auf dem Companion nicht mehr vorhanden.")
                        result = await asyncio.wait_for(client.commands.send_chan_msg(slot, str(queued.text)), timeout=12.0)
                        if result.type == EventType.ERROR:
                            raise ValueError(str(dict(result.payload or {}).get("error") or "MeshCore hat die Nachricht abgelehnt."))
                        if update_outbox:
                            update_outbox(queued.message_id, delivery_status="sent", sent_at=datetime.now(timezone.utc).isoformat(), last_send_error="")
                        sent_count += 1
                        continue

                    prefix = _key_hex(pdata.get("contact_prefix", ""))
                    contact = _contact_for_prefix(client, contacts, prefix)
                    cached_key = _key_hex(pdata.get("contact_public_key", ""))
                    if contact is None and cached_key and cached_key.startswith(prefix):
                        contact = {"public_key": cached_key, "adv_name": pdata.get("recipient", prefix)}
                    if contact is None and len(prefix)==12:
                        # Incoming DMs carry the exact 6-byte destination prefix used
                        # by CMD_SEND_TXT_MSG. Keep replies possible even if that peer
                        # is not persisted in the Companion's normal contact table.
                        contact = bytes.fromhex(prefix)
                    if contact is None:
                        if update_outbox:
                            update_outbox(queued.message_id, delivery_status="waiting_contact", last_send_error="Empfänger ist weder als Kontakt noch als gültiger DM-Absender verfügbar")
                        LOG.info("MeshCore Outbox wartet auf Kontakt: id=%s prefix=%s", queued.message_id, prefix)
                        continue
                    public_key = _key_hex(contact.get("public_key", "")) if isinstance(contact,dict) else prefix
                    if not public_key:
                        if update_outbox:
                            update_outbox(queued.message_id, last_send_error="Companion-Kontakt enthält keinen öffentlichen Schlüssel")
                        LOG.warning("MeshCore Outbox Kontakt ohne Public Key: id=%s prefix=%s", queued.message_id, prefix)
                        continue
                    attempts = (int(pdata.get("send_attempts", 0) or 0) if int(pdata.get("attempt_counter_version", 0) or 0) >= 2 else 0) + 1
                    if update_outbox:
                        update_outbox(queued.message_id, send_attempts=attempts, attempt_counter_version=2, contact_public_key=public_key, recipient=str((contact.get("adv_name") if isinstance(contact,dict) else "") or pdata.get("recipient") or prefix), last_send_error="")
                    LOG.info("MeshCore Outbox send: id=%s target=%s attempt=%s", queued.message_id, prefix, attempts)
                    result = await asyncio.wait_for(client.commands.send_msg(contact, str(queued.text)), timeout=12.0)
                    if result.type == EventType.ERROR:
                        raise ValueError(str(dict(result.payload or {}).get("error") or "MeshCore hat die Nachricht abgelehnt."))
                    payload=dict(result.payload or {})
                    ack=payload.get("expected_ack")
                    if isinstance(ack,(bytes,bytearray)): ack_hex=bytes(ack).hex()
                    else: ack_hex=str(ack or "").lower().replace("0x","")
                    suggested=float(payload.get("suggested_timeout", 0) or 0)
                    timeout_s=max(1.0,min(15.0,suggested/1000.0 if suggested>100 else suggested or 10.0))
                    if update_outbox:
                        update_outbox(queued.message_id, delivery_status="sent", sent_at=datetime.now(timezone.utc).isoformat(), expected_ack=ack_hex, suggested_timeout_ms=int(suggested if suggested>100 else suggested*1000), last_send_error="")
                    sent_count += 1
                    confirmed=False
                    if ack_hex:
                        try:
                            ack_event=await client.wait_for_event(EventType.ACK, attribute_filters={"code": ack_hex}, timeout=timeout_s)
                            confirmed=bool(ack_event)
                        except Exception:
                            confirmed=False
                    if update_outbox:
                        update_outbox(queued.message_id, delivery_status="delivered" if confirmed else "unconfirmed", confirmed_at=datetime.now(timezone.utc).isoformat() if confirmed else "")
                except ValueError as exc:
                    LOG.warning("MeshCore Outbox rejected: id=%s error=%s", queued.message_id, exc)
                    if update_outbox:
                        update_outbox(queued.message_id, delivery_status="failed", last_send_error=str(exc))
                except Exception as exc:
                    LOG.warning("MeshCore Outbox pending after transport error: id=%s error=%s", queued.message_id, exc)
                    if update_outbox:
                        update_outbox(queued.message_id, delivery_status="pending", last_send_error=str(exc))
            return {"device": device_payload, "channels": channels, "contacts": contacts, "contacts_ok": contacts_ok, "messages_seen": delivered, "messages_sent": sent_count, "metadata_refreshed": bool(refresh_metadata and metadata_complete)}
        finally:
            if client is not None:
                try: await asyncio.wait_for(client.disconnect(), timeout=5.0)
                except Exception: pass
