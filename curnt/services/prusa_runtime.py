"""Native PrusaLink data source for the existing printer module."""
from dataclasses import asdict
import json
import threading
import time
from pathlib import Path
from curnt.models import EntityState
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware
from curnt.services.prusalink import PrusaLink, fingerprint
from curnt.services.spotify_runtime import runtime_dir

PREFIX = 'curnt.prusalink_'
INTERVAL = 10


def printers(path):
    return badgeware.load(Path(path) / 'tufty_music.json').get('prusa_printers', {})


def entity_id(pid):
    return PREFIX + pid


def entity(pid, config, s):
    return EntityState(entity_id(pid), str(s['state']).lower(), {
        'friendly_name': config['name'], 'progress': s.get('progress'), 'material': s.get('material'),
        'remaining_time': s.get('remaining'), 'temp_nozzle': s.get('nozzle'),
        'temp_bed': s.get('bed'), 'job_id': s.get('job_id'), 'file_name': s.get('name'),
    })


def snapshot_path(path):
    return runtime_dir(path) / 'prusalink_state.json'


def read_snapshot(path):
    try:
        doc = json.loads(snapshot_path(path).read_text())
        if time.time() - doc['updated'] > 45: return []
        registered = printers(path)
        return [s for s in doc['entities'] if s['entity_id'][len(PREFIX):] in registered]
    except (OSError, ValueError, KeyError, TypeError): return []


def read_printer_sample(path,pid,config,max_age=15):
    try:
        row=json.loads(snapshot_path(path).read_text())['samples'][pid]
        stamp=row['stamp']; data=row['state']
        if row['config']!=fingerprint(config) or not 0<=time.monotonic()-stamp<=max_age:return None
        if not isinstance(data,dict) or not isinstance(data.get('state'),str):return None
        return stamp,data
    except (OSError,ValueError,KeyError,TypeError):return None


class PrusaSource:
    def __init__(self, path):
        self.path = Path(path); self.states = {}; self.listeners = []
        self.lock = threading.Lock(); self.stop_event = threading.Event(); self.thread = None

    def add_listener(self, callback): self.listeners.append(callback)

    def snapshot(self, ids=None):
        with self.lock:
            if ids is None: return dict(self.states)
            return {k:self.states[k] for k in ids if k in self.states}

    def get(self, eid):
        with self.lock: return self.states.get(eid)

    def poll(self, configs=None):
        if configs is None:configs = printers(self.path)
        previous = self.snapshot(); new = {}; samples = {}
        # No configured printers: no redundant empty snapshots or file writes.
        # The runtime still probes configuration occasionally so adding a
        # printer in the web UI does not require a service restart.
        if not configs and not previous:
            return
        for pid, cfg in configs.items():
            if self.stop_event.is_set(): return
            try:
                stamp=time.monotonic(); raw=PrusaLink(cfg).state()
                s=entity(pid,cfg,raw); samples[pid]={'stamp':stamp,'config':fingerprint(cfg),'state':raw}
            except Exception: s = EntityState(entity_id(pid), 'unavailable', {'friendly_name': cfg['name']})
            new[s.entity_id] = s
        with self.lock: self.states = new
        try: atomic_write_json(snapshot_path(self.path), {'updated':time.time(),'entities':[asdict(s) for s in new.values()],'samples':samples}, mode=0o600)
        except OSError: pass
        for eid in previous.keys() | new.keys():
            old = previous.get(eid); s = new.get(eid) or EntityState(eid,'unavailable')
            if old != s:
                for cb in tuple(self.listeners):
                    try: cb(old,s)
                    except Exception:
                        import logging
                        logging.getLogger(__name__).exception('Prusa state listener failed')

    def run(self):
        while not self.stop_event.is_set():
            active = False
            try:
                configs = printers(self.path)
                active = bool(configs)
                if active or self.snapshot():
                    self.poll(configs)
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Prusa polling failed')
            # Idle installations do not query Prusa or write snapshots.
            self.stop_event.wait(INTERVAL if active else 15)

    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop_event.clear(); self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread: self.thread.join(timeout=5)
