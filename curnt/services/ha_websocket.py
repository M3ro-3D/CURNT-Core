from __future__ import annotations

import json
import logging
import threading
from collections import OrderedDict, deque
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Iterable

import websocket

from curnt.models import EntityState

LOG = logging.getLogger(__name__)


class HomeAssistantClient:
    def __init__(
        self,
        url: str,
        token: str,
        reconnect_seconds: int = 10,
    ) -> None:
        self.base_url = url.rstrip("/")
        self.ws_url = self._to_ws_url(url)
        self.token = token
        self.reconnect_seconds = reconnect_seconds
        self.states: dict[str, EntityState] = {}

        self._listeners: list[
            Callable[[EntityState | None, EntityState], None]
        ] = []
        self._event_listeners: dict[str, list[Callable[[dict[str, Any]], None]]] = {}

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._next_id = 1

        # State listeners never execute on the WebSocket receive thread.
        # Rapid changes of the same entity are coalesced to oldest->newest so
        # HA input cannot be blocked by rendering, disk I/O or remote output.
        self._listener_condition = threading.Condition()
        self._pending_listener_events: OrderedDict[str, tuple[EntityState | None, EntityState]] = OrderedDict()
        self._listener_thread: threading.Thread | None = None
        self._event_condition = threading.Condition()
        self._pending_events = deque(maxlen=256)
        self._event_thread: threading.Thread | None = None

        self._last_successful_contact: datetime | None = None
        self._ws: websocket.WebSocket | None = None
        self._forecast_cache: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._forecast_pending: set[str] = set()
        self._forecast_retry: dict[str, float] = {}
        self._forecast_thread = None

    @staticmethod
    def _to_ws_url(url: str) -> str:
        base = url.rstrip("/")
        if base.startswith("https://"):
            base = "wss://" + base[8:]
        elif base.startswith("http://"):
            base = "ws://" + base[7:]
        return base + "/api/websocket"

    def add_listener(
        self,
        callback: Callable[[EntityState | None, EntityState], None],
    ) -> None:
        self._listeners.append(callback)

    def add_event_listener(self, event_type: str, callback: Callable[[dict[str, Any]], None]) -> None:
        """Subscribe to a HA event without creating a second WebSocket connection."""
        event_type = str(event_type).strip()
        if event_type:
            self._event_listeners.setdefault(event_type, []).append(callback)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        self._stop.clear()
        if not self._listener_thread or not self._listener_thread.is_alive():
            self._listener_thread = threading.Thread(
                target=self._listener_worker, name="ha-state-listeners", daemon=True
            )
            self._listener_thread.start()
        if not self._event_thread or not self._event_thread.is_alive():
            self._event_thread = threading.Thread(target=self._event_worker, name="ha-event-listeners", daemon=True)
            self._event_thread.start()
        self._thread = threading.Thread(
            target=self._run,
            name="ha-websocket",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._ready.clear()

        with self._lock:
            ws = self._ws

        if ws is not None:
            try:
                ws.close()
            except Exception:
                LOG.debug(
                    "Home-Assistant-WebSocket konnte beim Stoppen "
                    "nicht geschlossen werden.",
                    exc_info=True,
                )

        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=5)
        with self._listener_condition:
            self._listener_condition.notify_all()
        listener_thread = self._listener_thread
        if listener_thread and listener_thread.is_alive():
            listener_thread.join(timeout=5)
        with self._event_condition:
            self._event_condition.notify_all()
        event_thread = self._event_thread
        if event_thread and event_thread.is_alive():
            event_thread.join(timeout=5)

    def wait_ready(self, timeout: float = 30) -> bool:
        return self._ready.wait(timeout)

    def reconnect_now(self) -> None:
        """Nudges a stale connection without restarting CURNT."""
        self._ready.clear()
        with self._lock:
            ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                LOG.debug("HA-WebSocket konnte für Recovery nicht geschlossen werden.", exc_info=True)
        if not self._thread or not self._thread.is_alive():
            self.start()

    def is_available(self) -> bool:
        return self._ready.is_set()

    def last_successful_contact(self) -> datetime | None:
        with self._lock:
            return self._last_successful_contact

    def snapshot(self, entity_ids: Iterable[str] | None = None) -> dict[str, EntityState]:
        """Return a stable in-memory state snapshot.

        Callers that know their dependencies should pass ``entity_ids``.  This
        keeps the hot render/event paths O(relevant entities) instead of copying
        Home Assistant's complete state registry on every evaluation.  ``None``
        intentionally preserves the full snapshot for discovery, diagnostics and
        reconnect/cache duties that genuinely need all entities.
        """
        with self._lock:
            if entity_ids is None:
                return dict(self.states)
            wanted = {str(entity_id).strip() for entity_id in entity_ids if str(entity_id).strip()}
            return {entity_id: self.states[entity_id] for entity_id in wanted if entity_id in self.states}

    def media_snapshot(self) -> dict[str, EntityState]:
        """In-memory media subset for native Music entities, never a HA API read."""
        with self._lock:
            return {eid:state for eid,state in self.states.items() if eid.startswith('media_player.')}

    def get(self, entity_id: str) -> EntityState | None:
        with self._lock:
            return self.states.get(entity_id)

    def cached_hourly_forecast(self, entity_id: str, *, max_age_seconds: int = 600) -> list[dict[str, Any]]:
        """Optional render enrichment: a cache miss never blocks the renderer."""
        import time
        entity_id = str(entity_id or "").strip()
        if not entity_id.startswith("weather.") or self._stop.is_set():
            return []
        now = datetime.now(timezone.utc)
        with self._lock:
            cached = self._forecast_cache.get(entity_id)
            if cached and (now - cached[0]).total_seconds() < max_age_seconds:
                return [dict(item) for item in cached[1]]
            if entity_id not in self._forecast_pending and time.monotonic() >= self._forecast_retry.get(entity_id, 0):
                self._forecast_pending.add(entity_id)
                if self._forecast_thread is None:
                    self._forecast_thread = threading.Thread(target=self._refresh_forecasts, name="ha-weather-forecast", daemon=True)
                    self._forecast_thread.start()
        return []

    def _refresh_forecasts(self) -> None:
        import time
        while True:
            with self._lock:
                if self._stop.is_set() or not self._forecast_pending:
                    self._forecast_pending.clear()
                    self._forecast_thread = None
                    return
                entity_id = next(iter(self._forecast_pending))
            try:
                self.hourly_forecast(entity_id)
            except Exception:
                LOG.debug("HA weather refresh failed", exc_info=True)
            finally:
                with self._lock:
                    self._forecast_pending.discard(entity_id)
                    self._forecast_retry[entity_id] = time.monotonic() + 60

    def hourly_forecast(self, entity_id: str, *, max_age_seconds: int = 600) -> list[dict[str, Any]]:
        """Return HA's hourly weather forecast, cached and failure-safe.

        Forecasts are intentionally optional enrichment. A failed request must
        never remove or alter state-based weather/rain data.
        """
        entity_id = str(entity_id or "").strip()
        if not entity_id.startswith("weather."):
            return []
        now = datetime.now(timezone.utc)
        with self._lock:
            cached = self._forecast_cache.get(entity_id)
            if cached and (now - cached[0]).total_seconds() < max_age_seconds:
                return [dict(item) for item in cached[1]]
        request = urllib.request.Request(
            self.base_url + "/api/services/weather/get_forecasts?return_response",
            data=json.dumps({"entity_id": entity_id, "type": "hourly"}).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            service_response = payload.get("service_response", {}) if isinstance(payload, dict) else {}
            forecast = dict(service_response.get(entity_id, {}) or {}).get("forecast", [])
            normalized = [dict(item) for item in forecast if isinstance(item, dict)] if isinstance(forecast, list) else []
            if normalized:
                with self._lock:
                    self._forecast_cache[entity_id] = (now, normalized)
                return [dict(item) for item in normalized]
        except Exception:
            LOG.debug("Stündlicher HA-Wetterforecast für %s nicht verfügbar", entity_id, exc_info=True)
        return []


    @staticmethod
    def _state_payload_equal(left: EntityState | None, right: EntityState | None) -> bool:
        if left is None or right is None:
            return left is right
        return left.state == right.state and dict(left.attributes or {}) == dict(right.attributes or {})

    def _queue_listener_event(self, old: EntityState | None, new: EntityState) -> None:
        with self._listener_condition:
            existing = self._pending_listener_events.get(new.entity_id)
            if existing is None:
                self._pending_listener_events[new.entity_id] = (old, new)
            else:
                # Preserve the oldest pre-change value while replacing the
                # destination with the newest state. This safely coalesces a
                # burst without losing the semantic transition.
                self._pending_listener_events[new.entity_id] = (existing[0], new)
            self._listener_condition.notify()

    def _queue_reconnect_diff(
        self, previous_states: dict[str, EntityState], states: dict[str, EntityState]
    ) -> int:
        """Queue only HA state changes missed while the socket was offline."""
        reconciled = 0
        for entity_id, new_state in states.items():
            old_state = previous_states.get(entity_id)
            if not self._state_payload_equal(old_state, new_state):
                self._queue_listener_event(old_state, new_state)
                reconciled += 1
        # If an entity disappeared while HA was offline (for example during an
        # integration reload), route one synthetic unavailable transition.
        # Runtime truth already omits it from self.states; this event only lets
        # dependent consumers release focus/light/notification state now.
        now_iso = datetime.now(timezone.utc).isoformat()
        for entity_id in previous_states.keys() - states.keys():
            self._queue_listener_event(
                previous_states[entity_id],
                EntityState(
                    entity_id=entity_id, state="unavailable", attributes={},
                    last_changed=now_iso, last_updated=now_iso,
                ),
            )
            reconciled += 1
        return reconciled

    def _listener_worker(self) -> None:
        while not self._stop.is_set():
            with self._listener_condition:
                while not self._pending_listener_events and not self._stop.is_set():
                    self._listener_condition.wait(timeout=1.0)
                if self._stop.is_set():
                    break
                _, pair = self._pending_listener_events.popitem(last=False)
            old_state, new_state = pair
            for listener in tuple(self._listeners):
                try:
                    listener(old_state, new_state)
                except Exception:
                    LOG.exception("Fehler in State-Listener für %s", new_state.entity_id)

    def _send(
        self,
        ws: websocket.WebSocket,
        payload: dict[str, Any],
    ) -> int:
        message_id = self._next_id
        self._next_id += 1
        payload = {"id": message_id, **payload}
        ws.send(json.dumps(payload))
        return message_id

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._connect_once()
            except Exception as error:
                self._ready.clear()

                if not self._stop.is_set():
                    LOG.warning(
                        "Home Assistant momentan nicht erreichbar (%s) – neuer Versuch in %s s",
                        error,
                        self.reconnect_seconds,
                    )
                    LOG.debug(
                        "Home-Assistant-WebSocket Fehlerdetails",
                        exc_info=True,
                    )

            if self._stop.wait(self.reconnect_seconds):
                break

    def _queue_external_event(self, event_type: str, payload: dict[str, Any]) -> None:
        with self._event_condition:
            self._pending_events.append((event_type, payload))
            self._event_condition.notify()

    def _event_worker(self) -> None:
        while not self._stop.is_set():
            with self._event_condition:
                while not self._pending_events and not self._stop.is_set():
                    self._event_condition.wait(timeout=1.0)
                if self._stop.is_set():
                    return
                event_type, payload = self._pending_events.popleft()
            for callback in tuple(self._event_listeners.get(event_type, ())):
                try:
                    callback(payload)
                except Exception:
                    LOG.exception("HA-Event-Listener für %s fehlgeschlagen.", event_type)

    def _connect_once(self) -> None:
        LOG.info("Verbinde mit %s", self.ws_url)

        ws = websocket.create_connection(
            self.ws_url,
            timeout=45,
            enable_multithread=True,
        )

        with self._lock:
            self._ws = ws

        try:
            hello = json.loads(ws.recv())
            if hello.get("type") != "auth_required":
                raise RuntimeError(
                    f"Unerwartete HA-Antwort: {hello}"
                )

            ws.send(json.dumps({
                "type": "auth",
                "access_token": self.token,
            }))

            auth = json.loads(ws.recv())
            if auth.get("type") != "auth_ok":
                raise RuntimeError(
                    f"HA-Authentifizierung fehlgeschlagen: {auth}"
                )

            get_states_id = self._send(
                ws,
                {"type": "get_states"},
            )

            subscribe_ids = {self._send(
                ws,
                {
                    "type": "subscribe_events",
                    "event_type": event_type,
                },
            ): event_type for event_type in ("state_changed", *self._event_listeners.keys())}

            while not self._stop.is_set():
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    ws.ping()
                    continue

                if not raw:
                    raise ConnectionError(
                        "Leere WebSocket-Antwort"
                    )

                message = json.loads(raw)

                if (
                    message.get("id") == get_states_id
                    and message.get("type") == "result"
                    and message.get("success")
                ):
                    result = message.get("result", [])

                    states = {
                        item["entity_id"]: EntityState.from_ha(item)
                        for item in result
                    }

                    # Eine Verbindung mit 0 Entitäten wird nicht als
                    # betriebsbereiter Home Assistant akzeptiert.
                    if not states:
                        raise ConnectionError(
                            "Home Assistant lieferte 0 Entitäten"
                        )

                    with self._lock:
                        previous_states = dict(self.states)
                        had_previous_snapshot = bool(previous_states)
                        self.states = states
                        self._last_successful_contact = datetime.now(timezone.utc)

                    self._ready.set()

                    # Initial startup uses the normal startup reconciliation.
                    # On reconnect, however, synthesize only the state changes
                    # missed while offline so lighting/presentation can catch up
                    # without replaying or re-evaluating the whole HA universe.
                    reconciled = self._queue_reconnect_diff(previous_states, states) if had_previous_snapshot else 0

                    LOG.info(
                        "%d HA-Entitäten geladen%s",
                        len(states),
                        f"; {reconciled} Änderungen nach Reconnect nachgeführt" if had_previous_snapshot else "",
                    )
                    continue

                if (
                    message.get("id") in subscribe_ids
                    and message.get("type") == "result"
                ):
                    continue

                if message.get("type") != "event":
                    continue

                event = message.get("event", {})
                event_type = str(event.get("event_type", ""))
                if event_type != "state_changed":
                    if self._event_listeners.get(event_type):
                        self._queue_external_event(event_type, dict(event.get("data", {}) or {}))
                    continue

                data = event.get("data", {})
                new_raw = data.get("new_state")
                if not new_raw:
                    continue

                new_state = EntityState.from_ha(new_raw)

                with self._lock:
                    old_state = self.states.get(
                        new_state.entity_id
                    )
                    self.states[new_state.entity_id] = new_state
                    self._last_successful_contact = (
                        datetime.now(timezone.utc)
                    )

                self._queue_listener_event(old_state, new_state)

        finally:
            self._ready.clear()

            with self._lock:
                if self._ws is ws:
                    self._ws = None

            try:
                ws.close()
            except Exception:
                LOG.debug(
                    "WebSocket konnte nicht geschlossen werden.",
                    exc_info=True,
                )

class DisabledHomeAssistantClient:
    """No-op HA facade for installations that deliberately do not use HA.

    Keeping the runtime interface stable avoids a parallel CURNT execution path:
    render/presentation code can continue to ask for snapshots while the optional
    integration simply contributes no states.
    """
    base_url = ""
    ws_url = ""
    token = ""
    states: dict[str, EntityState] = {}
    def add_listener(self, callback) -> None: pass
    def add_event_listener(self, event_type: str, callback) -> None: pass
    def start(self) -> None: pass
    def stop(self) -> None: pass
    def wait_ready(self, timeout=None) -> bool: return True
    def is_available(self) -> bool: return True
    def last_successful_contact(self): return None
    def reconnect_now(self) -> None: pass
    def snapshot(self, entity_ids=None) -> dict[str, EntityState]: return {}
    def media_snapshot(self) -> dict[str, EntityState]: return {}
    def get(self, entity_id: str): return None
    def hourly_forecast(self, entity_id: str): return []
    def cached_hourly_forecast(self, entity_id: str, **kwargs): return []
