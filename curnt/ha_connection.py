from __future__ import annotations
import json
import time
import urllib.error
import urllib.request

DEFAULT_TIMEOUT_SECONDS = 45
DEFAULT_ATTEMPTS = 3
DEFAULT_RETRY_DELAY_SECONDS = 2.0

class HomeAssistantAuthError(RuntimeError):
    pass

class HomeAssistantConnectionError(RuntimeError):
    pass

def fetch_states(url: str, token: str, *, user_agent: str = "CURNT", timeout: int = DEFAULT_TIMEOUT_SECONDS,
                 attempts: int = DEFAULT_ATTEMPTS, retry_delay: float = DEFAULT_RETRY_DELAY_SECONDS) -> list[dict]:
    base = str(url or "").strip().rstrip("/")
    secret = str(token or "").strip()
    if not base or not secret:
        raise HomeAssistantConnectionError("Home-Assistant-Adresse oder Token fehlt.")
    last_error: Exception | None = None
    for attempt in range(max(1, attempts)):
        request = urllib.request.Request(
            base + "/api/states",
            headers={"Authorization": "Bearer " + secret, "Accept": "application/json", "User-Agent": user_agent},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            if not isinstance(payload, list):
                raise HomeAssistantConnectionError("Home Assistant lieferte keine Entitätsliste.")
            return [item for item in payload if isinstance(item, dict)]
        except urllib.error.HTTPError as error:
            if error.code in {401, 403}:
                raise HomeAssistantAuthError("Home Assistant hat das Token abgelehnt.") from error
            last_error = error
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, HomeAssistantConnectionError) as error:
            last_error = error
        if attempt + 1 < max(1, attempts):
            time.sleep(max(0.0, retry_delay))
    raise HomeAssistantConnectionError(
        f"Home Assistant war nach {max(1, attempts)} Versuchen nicht vollständig erreichbar."
    ) from last_error



def ping_api(url: str, token: str, *, user_agent: str = "CURNT", timeout: float = 2.0) -> bool:
    """Lightweight authenticated HA reachability check without loading entities."""
    base = str(url or "").strip().rstrip("/")
    secret = str(token or "").strip()
    if not base or not secret:
        return False
    request = urllib.request.Request(
        base + "/api/",
        headers={"Authorization": "Bearer " + secret, "Accept": "application/json", "User-Agent": user_agent},
    )
    try:
        with urllib.request.urlopen(request, timeout=max(0.2, float(timeout))) as response:
            return 200 <= int(getattr(response, "status", 200) or 200) < 300
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
        return False

def fetch_states_with_registry(url: str, token: str, *, user_agent: str = "CURNT", timeout: int = DEFAULT_TIMEOUT_SECONDS) -> list[dict]:
    """Fetch states and enrich them with current HA registry context when available.

    Registry enrichment is best-effort: a temporary registry/WebSocket failure must
    never make the base Home Assistant state connection unusable.
    """
    states = fetch_states(url, token, user_agent=user_agent, timeout=timeout)
    try:
        from curnt.integrations.home_assistant.registry import fetch_registry_context, enrich_states
        return enrich_states(states, fetch_registry_context(url, token, timeout=min(float(timeout), 12.0)))
    except Exception:
        return states
