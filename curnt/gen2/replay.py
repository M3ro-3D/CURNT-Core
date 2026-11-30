from __future__ import annotations

import threading
import time


class ReplayWindow:
    def __init__(self, ttl_seconds: int = 120, limit: int = 512):
        self.ttl = max(30, int(ttl_seconds))
        self.limit = max(64, int(limit))
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def accept(self, nonce: str, now: float | None = None) -> bool:
        nonce = str(nonce).strip()
        if not nonce:
            return False
        current = time.time() if now is None else float(now)
        cutoff = current - self.ttl
        with self._lock:
            for key in [key for key, stamp in self._seen.items() if stamp < cutoff]:
                self._seen.pop(key, None)
            if nonce in self._seen:
                return False
            self._seen[nonce] = current
            if len(self._seen) > self.limit:
                overflow = len(self._seen) - self.limit
                for key, _ in sorted(self._seen.items(), key=lambda item: item[1])[:overflow]:
                    self._seen.pop(key, None)
            return True
