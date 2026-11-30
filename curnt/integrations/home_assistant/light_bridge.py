from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Iterable, Mapping
from pathlib import Path

from curnt.models import EntityState


_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(value: str) -> str:
    slug = _SLUG_RE.sub("_", str(value or "").strip().lower()).strip("_")
    return slug or "display"


def light_object_id(device_id: str, name: str) -> str:
    """Return a stable, human-readable MQTT discovery object id."""
    suffix = _slug(device_id)[-6:]
    return f"curnt_{_slug(name)}_{suffix}" if suffix else f"curnt_{_slug(name)}"


def light_entity_id(device_id: str, name: str) -> str:
    return f"light.{light_object_id(device_id, name)}"


def discovery_topic(device_id: str, name: str) -> str:
    return f"homeassistant/light/{light_object_id(device_id, name)}/config"


def command_topic(device_id: str, name: str) -> str:
    return f"curnt/{light_object_id(device_id, name)}/light/set"


def discovery_payload(device_id: str, name: str, version: str) -> dict[str, Any]:
    object_id = light_object_id(device_id, name)
    return {
        "name": f"{name} Licht".strip(),
        "unique_id": f"{object_id}_light",
        # Home Assistant explicitly documents that the object id in the MQTT
        # discovery topic does not determine entity_id. Pin the initial entity
        # id instead of guessing it later from the discovery topic. Existing
        # registry entries may keep a user/legacy id, so runtime resolution
        # below also accepts the entity's friendly name.
        "default_entity_id": f"light.{object_id}",
        "schema": "json",
        "command_topic": command_topic(device_id, name),
        "optimistic": True,
        "brightness": True,
        "supported_color_modes": ["brightness"],
        "device": {
            "identifiers": [f"curnt_{_slug(device_id)}"],
            "name": str(name or "CURNT"),
            "manufacturer": "CURNT",
            "model": "CURNT Display",
            "sw_version": str(version),
        },
        "origin": {
            "name": "CURNT",
            "sw": str(version),
        },
    }


def brightness_percent(entity: EntityState | None, *, default: float = 20.0) -> float:
    """Translate an optimistic HA light state to CURNT's 0..100 brightness."""
    if entity is None or str(entity.state).strip().lower() != "on":
        return 0.0
    attrs = entity.attributes if isinstance(entity.attributes, dict) else {}
    raw = attrs.get("brightness")
    try:
        if raw is None:
            return max(0.0, min(100.0, float(default)))
        return max(0.0, min(100.0, float(raw) * 100.0 / 255.0))
    except (TypeError, ValueError):
        return max(0.0, min(100.0, float(default)))


@dataclass(frozen=True)
class HALightTarget:
    device_id: str
    name: str
    enabled: bool

    @property
    def entity_id(self) -> str:
        return light_entity_id(self.device_id, self.name)


class HomeAssistantLightDiscovery:
    """Publish CURNT light entities through Home Assistant's MQTT service.

    CURNT deliberately does not connect to the MQTT broker itself. It uses the
    already configured Home Assistant connection to ask HA's MQTT integration
    to publish retained discovery messages. The resulting MQTT light is
    optimistic; CURNT observes its normal HA state_changed event and treats it
    as a low-priority white-light baseline.
    """

    def __init__(self, base_url: str, token: str, *, timeout: float = 8.0) -> None:
        self.base_url = str(base_url or "").rstrip("/")
        self.token = str(token or "")
        self.timeout = float(timeout)

    def _mqtt_publish(self, topic: str, payload: str, *, retain: bool = True) -> None:
        body = json.dumps({
            "topic": topic,
            "payload": payload,
            "qos": 0,
            "retain": bool(retain),
        }, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/api/services/mqtt/publish",
            data=body,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                response.read(1024)
        except urllib.error.HTTPError as error:
            detail = ""
            try:
                detail = error.read(1024).decode("utf-8", "replace")
            except Exception:
                pass
            if error.code in {400, 404}:
                raise RuntimeError(
                    "Home Assistant MQTT ist nicht eingerichtet oder der Dienst mqtt.publish ist nicht verfügbar."
                ) from error
            raise RuntimeError(f"Home Assistant MQTT-Publish fehlgeschlagen (HTTP {error.code}): {detail[:160]}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Home Assistant für MQTT-Publish nicht erreichbar: {error.reason}") from error

    def sync(self, targets: Iterable[HALightTarget], *, version: str) -> None:
        for target in targets:
            topic = discovery_topic(target.device_id, target.name)
            payload = (
                json.dumps(discovery_payload(target.device_id, target.name, version), separators=(",", ":"), ensure_ascii=False)
                if target.enabled else ""
            )
            self._mqtt_publish(topic, payload, retain=True)

    def publish_light_state(self, device_id: str, name: str, brightness: float) -> None:
        """Feed a CURNT web command through the same optimistic HA light channel."""
        level = max(0.0, min(100.0, float(brightness)))
        payload: dict[str, Any] = {"state": "ON" if level > 0 else "OFF"}
        if level > 0:
            payload["brightness"] = max(1, min(255, int(round(level * 255.0 / 100.0))))
        self._mqtt_publish(
            command_topic(device_id, name),
            json.dumps(payload, separators=(",", ":")),
            retain=False,
        )

    def sync_with_ledger(self, targets: Iterable[HALightTarget], *, version: str, ledger_path: Path) -> None:
        desired = {
            discovery_topic(item.device_id, item.name): item
            for item in targets if item.enabled
        }
        previous: set[str] = set()
        try:
            raw = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                previous = {str(value) for value in raw.get("topics", []) if str(value).strip()}
        except Exception:
            previous = set()

        # With nothing exposed now or previously, do not require MQTT merely
        # because CURNT is connected to Home Assistant.
        if not desired and not previous:
            return

        for topic, target in desired.items():
            payload = json.dumps(
                discovery_payload(target.device_id, target.name, version),
                separators=(",", ":"), ensure_ascii=False,
            )
            self._mqtt_publish(topic, payload, retain=True)
        for topic in sorted(previous - set(desired)):
            self._mqtt_publish(topic, "", retain=True)

        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(
            json.dumps({"topics": sorted(desired)}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        try:
            ledger_path.chmod(0o600)
        except OSError:
            pass


def _normalise_name(value: object) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def target_light_entity(
    states: Mapping[str, EntityState], device_id: str, name: str
) -> EntityState | None:
    """Resolve CURNT's own discovered HA light without trusting entity_id naming.

    Home Assistant documents that the MQTT discovery topic object_id does not
    determine the resulting entity_id.  Older CURNT releases nevertheless
    reconstructed that id locally, so commands were invisible whenever HA had
    generated or retained a different registry id.  Prefer the deterministic
    id used by new discovery payloads, then recognise legacy registry entries
    by the friendly name that CURNT itself publishes.
    """
    direct = states.get(light_entity_id(device_id, name))
    if direct is not None:
        return direct

    wanted = _normalise_name(f"{name or 'CURNT'} Licht")
    # HA may expose the device-prefixed friendly name for MQTT entities.  Match
    # the exact CURNT name or a single device-name prefix; never use a broad
    # substring match across arbitrary HA lights.
    prefixed = _normalise_name(f"{name or 'CURNT'} {name or 'CURNT'} Licht")
    matches = []
    for entity in states.values():
        if not str(entity.entity_id).startswith("light."):
            continue
        friendly = _normalise_name((entity.attributes or {}).get("friendly_name"))
        if friendly in {wanted, prefixed}:
            matches.append(entity)
    return matches[0] if len(matches) == 1 else None


def is_target_light_entity(entity: EntityState, device_id: str, name: str) -> bool:
    if entity.entity_id == light_entity_id(device_id, name):
        return True
    return target_light_entity({entity.entity_id: entity}, device_id, name) is not None


def target_entity_brightness(
    states: Mapping[str, EntityState], device_id: str, name: str, *, default: float = 20.0
) -> float:
    return brightness_percent(target_light_entity(states, device_id, name), default=default)
