from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Iterable

from curnt.atomic_io import atomic_write_json

_ADDRESS = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")

_MESHCORE_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
_MESHTASTIC_SERVICE = "6ba1b218-15a8-461f-9fa8-5dcae273eafd"
_SCAN_MIN_RSSI_DBM = -80
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

def detect_protocol_from_uuids(uuids: Iterable[str]) -> str:
    """Identify a companion protocol from advertised/discovered GATT services.

    Detection is capability based: no device names, models or MAC addresses are
    part of the contract. Unknown profiles stay unknown instead of being guessed.
    """
    values={str(value).strip().lower() for value in uuids}
    if _MESHCORE_SERVICE in values:
        return "meshcore"
    if _MESHTASTIC_SERVICE in values:
        return "meshtastic"
    return "unknown"

@dataclass(frozen=True)
class BluetoothCompanion:
    companion_id: str
    address: str
    name: str = "Bluetooth-Gerät"
    connected: bool = False
    paired: bool = False
    last_seen: float = 0.0
    enabled: bool = True
    rssi: int | None = None
    protocol: str = "unknown"

    @classmethod
    def from_dict(cls, value: dict) -> "BluetoothCompanion":
        address = str(value.get("address", "")).upper()
        return cls(
            companion_id=str(value.get("companion_id") or BluetoothCompanionStore.companion_id(address)),
            address=address,
            name=str(value.get("name") or "Bluetooth-Gerät"),
            connected=bool(value.get("connected", False)),
            paired=bool(value.get("paired", False)),
            last_seen=float(value.get("last_seen", 0.0) or 0.0),
            enabled=bool(value.get("enabled", True)),
            rssi=None,
            protocol=str(value.get("protocol") or "unknown"),
        )

class BluetoothCompanionStore:
    """Persistent list of companions owned by the active CURNT master."""
    def __init__(self, private_dir: Path):
        self.path = Path(private_dir) / "bluetooth_companions.json"

    @staticmethod
    def companion_id(address: str) -> str:
        return "ble-" + str(address).lower().replace(":", "")

    def load(self) -> list[BluetoothCompanion]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return []
        return [BluetoothCompanion.from_dict(item) for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []

    def save(self, values: Iterable[BluetoothCompanion]) -> None:
        atomic_write_json(self.path, [asdict(item) for item in values], mode=0o600, preserve_owner=True)

    def upsert(self, value: BluetoothCompanion) -> None:
        current = {item.companion_id: item for item in self.load()}; current[value.companion_id] = value
        self.save(current.values())

    def remove(self, companion_id: str) -> None:
        self.save(item for item in self.load() if item.companion_id != str(companion_id))

class BluetoothManager:
    """BlueZ adapter facade. Mesh protocols deliberately live above this layer."""
    def __init__(self, private_dir: Path): self.store = BluetoothCompanionStore(private_dir)

    @staticmethod
    def _run(*args: str, timeout: float = 12.0) -> str:
        try:
            result = subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=timeout, check=False)
        except FileNotFoundError as exc:
            raise RuntimeError("Bluetooth ist auf diesem Master nicht verfügbar (bluetoothctl fehlt).") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Bluetooth-Aktion hat das Zeitlimit überschritten.") from exc
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Bluetooth-Aktion fehlgeschlagen.").strip())
        return result.stdout

    @staticmethod
    def _address(value: str) -> str:
        address = str(value).strip().upper()
        if not _ADDRESS.fullmatch(address): raise ValueError("Ungültige Bluetooth-Adresse.")
        return address

    def adapter_state(self) -> dict[str, object]:
        # Hardware capability is the truth.  A Debian master without a Bluetooth
        # controller must not look like a temporarily disabled Bluetooth host.
        # /sys/class/bluetooth is kernel-owned and works without probing devices.
        sysfs = Path("/sys/class/bluetooth")
        try:
            kernel_controllers = [x for x in sysfs.iterdir() if x.name.startswith("hci")] if sysfs.is_dir() else []
        except OSError:
            kernel_controllers = []
        try:
            controllers = self._run("list", timeout=4)
        except RuntimeError as exc:
            if kernel_controllers:
                return {"available": True, "powered": False, "blocked": False, "error": str(exc)}
            return {"available": False, "powered": False, "blocked": False, "error": "Kein Bluetooth-Adapter gefunden."}
        if "Controller " not in controllers and not kernel_controllers:
            return {"available": False, "powered": False, "blocked": False, "error": "Kein Bluetooth-Adapter gefunden."}
        try:
            show = self._run("show", timeout=4)
        except RuntimeError as exc:
            return {"available": True, "powered": False, "blocked": False, "error": str(exc)}
        powered = bool(re.search(r"^\s*Powered:\s*yes\s*$", show, re.M | re.I))
        blocked = bool(re.search(r"^\s*PowerState:\s*off-blocked\s*$", show, re.M | re.I))
        return {"available": True, "powered": powered, "blocked": blocked, "error": ""}

    def available(self) -> bool:
        return bool(self.adapter_state().get("available"))

    def enable(self) -> dict[str, object]:
        # rfkill is needed for the common BlueZ "off-blocked" state. On systems
        # where the service account may not change rfkill, surface the real error.
        state = self.adapter_state()
        if not state.get("available"):
            raise RuntimeError(str(state.get("error") or "Kein Bluetooth-Adapter gefunden."))
        if state.get("blocked"):
            raise RuntimeError(
                "Bluetooth ist softwareseitig blockiert. Der CURNT-Bootdienst konnte den Adapter nicht freigeben; "
                "bitte Diagnose/Systemstatus prüfen."
            )
        self._run("power", "on", timeout=8)
        state = self.adapter_state()
        if not state.get("powered"):
            raise RuntimeError("Bluetooth-Adapter konnte nicht eingeschaltet werden.")
        return state

    def _info(self, address: str) -> dict[str, str]:
        output = self._run("info", self._address(address), timeout=5); result = {}
        for line in output.splitlines():
            if ":" in line:
                key, value = line.strip().split(":", 1); result[key.strip().lower()] = value.strip()
        return result

    def service_uuids(self, address: str) -> list[str]:
        output = self._run("info", self._address(address), timeout=5)
        values=[]
        for line in output.splitlines():
            match=re.search(r"\(([0-9a-fA-F-]{36})\)\s*$", line)
            if line.lstrip().lower().startswith("uuid:") and match:
                values.append(match.group(1).lower())
        return values

    def protocol_for(self, address: str) -> str:
        return detect_protocol_from_uuids(self.service_uuids(address))

    @staticmethod
    def _display_name(address: str, fallback: str, info: dict[str, str]) -> str:
        for key in ("alias", "name"):
            value = str(info.get(key, "")).strip()
            if value and value.upper() != address.upper() and value.replace("-", ":").upper() != address.upper():
                return value
        value = str(fallback or "").strip()
        if value and value.upper() != address.upper() and value.replace("-", ":").upper() != address.upper():
            return value
        return "Unbekanntes Bluetooth-Gerät"

    @staticmethod
    def _scan_observations(output: str) -> dict[str, dict[str, object]]:
        """Return devices actually observed during this discovery window.

        BlueZ keeps a cache of devices from older scans. `bluetoothctl devices`
        therefore cannot be used as the candidate list: doing so makes CURNT
        resolve every stale/remote device again. Discovery output contains RSSI
        changes for devices heard *now*, so it is the cheap first-stage filter.
        The strongest RSSI seen during the window wins to avoid dropping a nearby
        device because of one weak advertisement.
        """
        observed: dict[str, dict[str, object]] = {}
        for raw in str(output or "").splitlines():
            line = _ANSI_ESCAPE.sub("", raw).strip()
            address_match = re.search(r"\bDevice\s+([0-9A-Fa-f:]{17})\b", line)
            if not address_match:
                continue
            address = address_match.group(1).upper()
            row = observed.setdefault(address, {"rssi": None, "name": ""})
            rssi_match = re.search(r"\bRSSI:\s*(?:0x[0-9A-Fa-f]+\s*)?(?:\((-?\d+)\)|(-?\d+))", line)
            if rssi_match:
                value = int(rssi_match.group(1) or rssi_match.group(2))
                previous = row.get("rssi")
                if previous is None or value > int(previous):
                    row["rssi"] = value
            name_match = re.search(r"\b(?:Name|Alias):\s*(.+?)\s*$", line)
            if name_match:
                row["name"] = name_match.group(1).strip()
            else:
                new_match = re.search(r"(?:\[NEW\]|NEW)\s+Device\s+[0-9A-Fa-f:]{17}\s+(.+?)\s*$", line)
                if new_match:
                    row["name"] = new_match.group(1).strip()
        return observed

    @staticmethod
    def _uuids_from_info_output(output: str) -> list[str]:
        values: list[str] = []
        for line in str(output or "").splitlines():
            match = re.search(r"\(([0-9a-fA-F-]{36})\)\s*$", line)
            if line.lstrip().lower().startswith("uuid:") and match:
                values.append(match.group(1).lower())
        return values

    @staticmethod
    def _scan_session(seconds: int) -> str:
        """Run one finite LE discovery using bluetoothctl's normal scan path.

        This intentionally mirrors the interactive command that BlueZ users run
        manually (``bluetoothctl scan on``).  rc17 tried to drive bluetoothctl's
        scan submenu and source-side filters in one piped session; on real Pi/BlueZ
        that path could omit a nearby MeshCore device even though the ordinary scan
        reported it immediately.  CURNT therefore treats the actual discovery
        event stream as truth and applies its RSSI gate before detail lookups.
        """
        duration = max(8, min(20, int(seconds)))
        try:
            result = subprocess.run(
                ["bluetoothctl", "--timeout", str(duration), "scan", "on"],
                capture_output=True, text=True, timeout=duration + 5, check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("Bluetooth ist auf diesem Master nicht verfügbar (bluetoothctl fehlt).") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Bluetooth-Scan hat das Zeitlimit überschritten.") from exc
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "Bluetooth-Scan ist fehlgeschlagen.").strip())
        return result.stdout

    @staticmethod
    def _rssi_from_info(info: dict[str, str]) -> int | None:
        value = str(info.get("rssi", "")).strip()
        match = re.search(r"(?:0x[0-9A-Fa-f]+\s*)?(?:\((-?\d+)\)|(-?\d+))", value)
        return int(match.group(1) or match.group(2)) if match else None

    def scan(self, seconds: int = 15) -> list[BluetoothCompanion]:
        state = self.adapter_state()
        if not state.get("available"):
            raise RuntimeError(str(state.get("error") or "Kein Bluetooth-Adapter gefunden."))
        if not state.get("powered"):
            if state.get("blocked"):
                raise RuntimeError("Bluetooth ist deaktiviert und softwareseitig blockiert.")
            raise RuntimeError("Bluetooth ist deaktiviert.")
        scan_output = self._scan_session(seconds)
        # Only addresses emitted by this discovery session are candidates. BlueZ
        # already applies the -80 dBm filter before CURNT performs detail lookups.
        observations = self._scan_observations(scan_output)
        now = time.time(); found: list[BluetoothCompanion] = []
        known = {item.address: item for item in self.store.load()}
        for address, observation in observations.items():
            old = known.get(address)
            rssi = observation.get("rssi")
            # Cheap first stage: if the live discovery already says the signal is
            # too weak, do not spend another BlueZ query on that remote device.
            if isinstance(rssi, int) and rssi < _SCAN_MIN_RSSI_DBM:
                continue
            try:
                info_output = self._run("info", self._address(address), timeout=5)
            except RuntimeError:
                info_output = ""
            info: dict[str, str] = {}
            for line in info_output.splitlines():
                if ":" in line:
                    key, value = line.strip().split(":", 1)
                    info[key.strip().lower()] = value.strip()
            if not isinstance(rssi, int):
                rssi = self._rssi_from_info(info)
            # A device first announced without RSSI (as observed with the real
            # MeshCore companion) is retained and resolved once.  Only a measured
            # weak value is grounds for exclusion.
            if isinstance(rssi, int) and rssi < _SCAN_MIN_RSSI_DBM:
                continue
            fallback = str(observation.get("name") or "")
            name = self._display_name(address, fallback, info)
            protocol = detect_protocol_from_uuids(self._uuids_from_info_output(info_output))
            found.append(BluetoothCompanion(
                self.store.companion_id(address), address, name,
                connected=info.get("connected", "yes" if old and old.connected else "no").lower() == "yes",
                paired=info.get("paired", "yes" if old and old.paired else "no").lower() == "yes",
                last_seen=now, enabled=old.enabled if old else True,
                rssi=rssi if isinstance(rssi, int) else None, protocol=protocol,
            ))
        return sorted(found, key=lambda item: (
            item.protocol != "meshcore",
            item.name == "Unbekanntes Bluetooth-Gerät",
            -(item.rssi if item.rssi is not None else -127),
            item.name.casefold(), item.address,
        ))

    @staticmethod
    def _validate_pin(pin: str) -> str:
        value = str(pin or "").strip()
        if not value:
            return ""
        if not (1 <= len(value) <= 16) or any(ord(char) < 32 or ord(char) > 126 for char in value):
            raise ValueError("Bluetooth-PIN muss 1 bis 16 druckbare Zeichen enthalten.")
        return value

    def _pair_with_pin(self, address: str, pin: str) -> None:
        helper = Path(__file__).resolve().parents[3] / "scripts" / "bluetooth_pair_pin.py"
        if not helper.is_file():
            raise RuntimeError("CURNT Bluetooth-Pairing-Helfer fehlt.")
        try:
            result = subprocess.run(["/usr/bin/python3", str(helper), address, pin], capture_output=True, text=True, timeout=45, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Bluetooth-Pairing hat das Zeitlimit überschritten.") from exc
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "Bluetooth-Pairing mit PIN fehlgeschlagen.").strip()
            raise RuntimeError(message)

    def connect(self, address: str, name: str = "", pin: str = "") -> BluetoothCompanion:
        address = self._address(address)
        pin = self._validate_pin(pin)
        try:
            before = self._info(address)
        except RuntimeError:
            before = {}
        already_paired = str(before.get("paired", "no")).lower() == "yes"
        if pin:
            # An explicitly supplied PIN means the caller intentionally requests
            # a pairing transaction (first setup/repair). Normal reconnects pass
            # no PIN and reuse the persistent BlueZ bond below.
            self._pair_with_pin(address, pin)
        elif not already_paired:
            self._run("pair", address, timeout=30)
        # Trust is persistent BlueZ state. Re-applying it is harmless and makes
        # imported/older pairings converge to CURNT's companion contract.
        self._run("trust", address, timeout=8)
        # This connect is only an immediate setup/probe. Long-lived BLE/GATT
        # ownership belongs to the protocol runtime (e.g. MeshCoreBackend).
        self._run("connect", address, timeout=20)
        info = self._info(address)
        try:
            protocol = self.protocol_for(address)
        except RuntimeError:
            protocol = "unknown"
        item = BluetoothCompanion(self.store.companion_id(address), address,
            self._display_name(address, name, info),
            connected=False,
            paired=info.get("paired", "no").lower() == "yes", last_seen=time.time(), enabled=True,
            protocol=protocol)
        self.store.upsert(item)
        # Pairing/trust are persistent. CURNT deliberately does not keep an idle
        # GATT connection open; protocol users establish short sessions on demand.
        try: self._run("disconnect", address, timeout=8)
        except RuntimeError: pass
        return item

    def reconnect(self, companion_id: str) -> BluetoothCompanion:
        item = next((x for x in self.store.load() if x.companion_id == companion_id), None)
        if item is None: raise RuntimeError("Bluetooth-Companion ist nicht mehr gespeichert.")
        self._run("connect", item.address, timeout=20)
        info = self._info(item.address)
        protocol = item.protocol
        if protocol == "unknown":
            try: protocol = self.protocol_for(item.address)
            except RuntimeError: pass
        updated = BluetoothCompanion(item.companion_id, item.address,
            self._display_name(item.address, item.name, info),
            False,
            info.get("paired", "yes" if item.paired else "no").lower() == "yes", time.time(), True,
            protocol=protocol)
        self.store.upsert(updated)
        # Reconnect is a reachability probe, not ownership of a persistent GATT
        # session. The MeshCore protocol runtime opens its own short BLE session.
        try: self._run("disconnect", item.address, timeout=8)
        except RuntimeError: pass
        return updated

    def disconnect(self, companion_id: str, *, remove_pairing: bool = False, pause: bool = True) -> None:
        item = next((x for x in self.store.load() if x.companion_id == companion_id), None)
        if item is None: return
        try: self._run("disconnect", item.address, timeout=8)
        except RuntimeError: pass
        if remove_pairing:
            try: self._run("remove", item.address, timeout=8)
            except RuntimeError: pass
            self.store.remove(companion_id); return
        self.store.upsert(BluetoothCompanion(item.companion_id, item.address, item.name, False, item.paired, item.last_seen, not pause, protocol=item.protocol))

    def status(self) -> list[BluetoothCompanion]:
        result = []
        for item in self.store.load():
            try: info = self._info(item.address)
            except RuntimeError: info = {}
            # protocol is persistent capability metadata. Older CURNT versions
            # accidentally dropped it while refreshing BlueZ status. Recover
            # such records from the device's advertised/cached service UUIDs.
            protocol = item.protocol
            if protocol == "unknown":
                try: protocol = self.protocol_for(item.address)
                except RuntimeError: pass
            result.append(BluetoothCompanion(item.companion_id, item.address,
                self._display_name(item.address, item.name, info),
                info.get("connected", "no").lower() == "yes",
                info.get("paired", "yes" if item.paired else "no").lower() == "yes",
                item.last_seen, item.enabled, protocol=protocol))
        self.store.save(result); return result
