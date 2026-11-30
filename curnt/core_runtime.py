"""Core master: data sources only, no display, GPIO or presentation runtime."""
from __future__ import annotations
import logging
import signal
import threading
from pathlib import Path
from curnt.gen2.state import Generation2Store
from curnt.features import home_assistant_enabled
from curnt.services.master_data import master_state_client
from curnt.web_setup_cache import save_ha_entity_cache, save_ha_runtime_status

LOG = logging.getLogger(__name__)

class CoreRuntime:
    def __init__(self, config, *, client=None):
        self.config = config
        self.client = client if client is not None else master_state_client(config)
        self.stop_event = threading.Event()

    def request_stop(self):
        self.stop_event.set()

    def publish_ha(self):
        enabled = home_assistant_enabled(self.config.data)
        available = enabled and self.client.is_available()
        contact = self.client.last_successful_contact() if enabled else None
        save_ha_runtime_status(available, contact.isoformat() if contact else '')
        if available:
            save_ha_entity_cache([
                {'entity_id': item.entity_id, 'state': item.state,
                 'attributes': item.attributes, 'last_changed': item.last_changed,
                 'last_updated': item.last_updated}
                for item in self.client.snapshot().values()
                if not item.entity_id.startswith('curnt.')
            ])

    def run(self):
        try:
            self.client.start()
            while not self.stop_event.is_set():
                try:
                    self.publish_ha()
                except Exception:
                    LOG.exception('Core HA cache update failed')
                self.stop_event.wait(30)
        finally:
            self.client.stop()


def run_core(config):
    # This first Core candidate deliberately admits only an active/local master.
    # Never activate a second provider poller on a standby or display satellite.
    store = Generation2Store(Path(config.path).parent)
    if store.local_role() not in {'active', 'standalone'}:
        raise RuntimeError('Core: diese Verbundrolle ist noch nicht freigegeben.')
    identity = store.node_identity()
    cluster = store.load_cluster()
    if not identity or (cluster and (cluster.active_master_id != identity.device_id or
                                      set(cluster.members) != {identity.device_id})):
        raise RuntimeError('Core: nur eigener Master ohne Display-Nodes freigegeben.')
    runtime = CoreRuntime(config)
    signal.signal(signal.SIGTERM, lambda *_: runtime.request_stop())
    signal.signal(signal.SIGINT, lambda *_: runtime.request_stop())
    runtime.run()
