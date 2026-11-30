from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Callable

LOG = logging.getLogger(__name__)


class TestRequestProcessor:
    __test__ = False  # Runtime helper, not a pytest test class.
    def __init__(self, path: Path, handlers: dict[str, Callable[[], Any]], dynamic_handler: Callable[[dict[str, Any]], bool] | None = None) -> None:
        self.path = path
        self.handlers = handlers
        self.dynamic_handler = dynamic_handler
        self.ack_path = path.with_name("test_request_ack.json")

    def _ack(self, request_id: str, action: str, *, applied: bool, result: Any = None, error: str = "") -> None:
        if not request_id:
            return
        payload: dict[str, Any] = {"request_id": request_id, "action": action, "applied": bool(applied)}
        if isinstance(result, dict):
            payload["result"] = result
        if error:
            payload["error"] = str(error)[:500]
        temporary = self.ack_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, self.ack_path)

    def process_once(self) -> str | None:
        if not self.path.exists():
            return None
        processing = self.path.with_suffix(".processing")
        request_id = ""
        action = ""
        try:
            os.replace(self.path, processing)
            data = json.loads(processing.read_text(encoding="utf-8"))
            request_id = str(data.get("request_id", "")).strip()
            action = str(data.get("action", ""))
            handler = self.handlers.get(action)
            result: Any = None
            if handler is None:
                if self.dynamic_handler is None or not self.dynamic_handler(data):
                    raise ValueError(f"Unbekannter Testauftrag: {action}")
            else:
                result = handler()
            self._ack(request_id, action, applied=True, result=result)
            return action
        except Exception as error:
            LOG.exception("Testauftrag fehlgeschlagen")
            self._ack(request_id, action, applied=False, error=str(error))
            return None
        finally:
            try:
                processing.unlink(missing_ok=True)
            except Exception:
                LOG.exception("Testauftrag konnte nicht entfernt werden")
