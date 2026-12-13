"""Coalesced lighting reconciliation; never owns presentation or hardware timing."""
import logging
import threading

LOG = logging.getLogger(__name__)


class LightingUpdateWorker:
    def __init__(self, callback):
        self._callback = callback
        self._lock = threading.Lock()
        self._pending = False
        self._force_local = False
        self._thread = None
        self._closed = False

    def request(self, *, force_local=False):
        with self._lock:
            if self._closed:
                return
            self._pending = True
            self._force_local |= bool(force_local)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="curnt-lighting-reconcile", daemon=True)
                self._thread.start()

    def _run(self):
        while True:
            with self._lock:
                if self._closed or not self._pending:
                    self._thread = None
                    return
                force_local = self._force_local
                self._pending = self._force_local = False
            try:
                self._callback(force_local)
            except Exception:
                LOG.exception("Lighting reconciliation failed")

    def stop(self):
        with self._lock:
            self._closed = True
            self._pending = self._force_local = False
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=10)
