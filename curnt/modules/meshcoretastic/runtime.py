from __future__ import annotations
from datetime import datetime, timezone
from dataclasses import replace
import logging
from pathlib import Path
import threading
import time
from curnt.atomic_io import atomic_write_json
from curnt.integrations.bluetooth import BluetoothManager
from .backend import MeshCorePoller
from .store import MeshMessageStore

LOG = logging.getLogger(__name__)

class MeshCoreRuntime:
    """Periodic pull runtime: connect -> fetch queued messages -> disconnect -> sleep."""
    def __init__(self, private_dir: Path, config: dict, on_message=None):
        self.private_dir=Path(private_dir); self.config=config; self.on_message=on_message
        self.store=MeshMessageStore(self.private_dir)
        self.state_path=self.private_dir/'meshcoretastic_state.json'; self.outbox_wake_path=self.private_dir/'meshcoretastic_outbox.wake'; self.management_path=self.private_dir/'meshcoretastic_management.json'
        self._stop=threading.Event(); self._wake=threading.Event(); self._thread=None

    def _cfg(self): return dict(dict(self.config.get('modules',{})).get('meshcoretastic',{}))
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear(); self._thread=threading.Thread(target=self._run,name='meshcore-pull',daemon=True); self._thread.start()
        LOG.info('MeshCoreTastic Pull gestartet: keine dauerhafte BLE-Verbindung.')
    def _write(self, **values):
        try:
            import json
            current=json.loads(self.state_path.read_text(encoding='utf-8'))
        except Exception: current={}
        for key, value in values.items():
            if isinstance(value, dict) and isinstance(current.get(key), dict):
                merged=dict(current[key]); merged.update(value); current[key]=merged
            else:
                current[key]=value
        atomic_write_json(self.state_path,current,mode=0o600,preserve_owner=True)
    def _select(self, manager):
        paired=[x for x in manager.status() if x.enabled and x.paired and str(getattr(x,'protocol','')).lower()=='meshcore']
        wanted=str(self._cfg().get('companion_id','')).strip()
        if wanted: return next((x for x in paired if x.companion_id==wanted),None)
        return paired[0] if len(paired)==1 else None
    def _emit(self, msg, pending_presentation=None):
        # Sender timestamps can be delayed, stale or clock-skewed. "New" in
        # CURNT means newly received by this master, not recently authored.
        # Persist while the BLE session is active, but never run presentation
        # work on meshcore_py's asyncio/Bleak event loop. Rendering, HA reads and
        # satellite evaluation are synchronous and can starve an active GATT
        # session. Publish only after MeshCorePoller.fetch() has disconnected.
        received = replace(msg, received_at=datetime.now(timezone.utc))
        if self.store.append(received):
            if pending_presentation is not None:
                pending_presentation.append(received)
            return True
        return False

    def _publish_messages(self, messages):
        if not self.on_message:
            return
        for received in tuple(messages or ()):
            try:
                self.on_message(received)
            except Exception:
                # Presentation is downstream of durable RX storage. A display
                # failure must never turn a completed BLE pull into a transport
                # failure or prevent later stored messages from being published.
                LOG.exception("MeshCore Nachricht gespeichert, Darstellung fehlgeschlagen: %s", getattr(received, "message_id", "-"))
    def _consume_outbox_wake(self) -> bool:
        try:
            self.outbox_wake_path.unlink()
            return True
        except FileNotFoundError:
            return False
        except OSError:
            return False

    def _wait(self, seconds: float) -> None:
        """Sleep without polling BLE; a queued web message may request the next session."""
        deadline=time.monotonic()+max(0.0,float(seconds))
        while not self._stop.is_set():
            if self._consume_outbox_wake():
                return
            remaining=deadline-time.monotonic()
            if remaining <= 0:
                return
            if self._wake.wait(min(1.0,remaining)):
                self._wake.clear(); return

    @staticmethod
    def _contact_cache(raw) -> list[dict]:
        from .contacts import contact_cache
        return contact_cache(raw)

    def _hydrate_pending_contacts(self, pending):
        try:
            import json
            state=json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception:
            state={}
        cached=[dict(x) for x in state.get("contacts",[]) if isinstance(x,dict)]
        for item in pending:
            pdata=dict(getattr(item,"protocol_data",{}) or {})
            from .contacts import is_full_public_key
            if str(getattr(item,"type","") or "") != "direct" or is_full_public_key(pdata.get("contact_public_key","")):
                continue
            prefix=str(pdata.get("contact_prefix","") or "").lower()
            matches=[x for x in cached if str(x.get("public_key","") or "").lower().startswith(prefix)]
            if len(matches)==1:
                self.store.update_protocol(item.message_id,contact_public_key=str(matches[0].get("public_key","")).lower(),recipient=str(matches[0].get("name") or pdata.get("recipient") or prefix))
        return self.store.pending_outbox()

    def _management_queue(self):
        try:
            import json
            value=json.loads(self.management_path.read_text(encoding="utf-8"))
            items=[dict(x) for x in value if isinstance(x,dict) and int(x.get("schema_version",0) or 0)==2] if isinstance(value,list) else []
            # rc54/rc55 could create operations that were never executable because
            # fetch() dropped the management arguments. They are not replayed after
            # upgrade: an old accidental click must not mutate the Companion later.
            if isinstance(value,list) and len(items)!=len(value):
                self._save_management_queue(items)
            return items
        except Exception:
            return []
    def _save_management_queue(self, items):
        if items:
            atomic_write_json(self.management_path,items,mode=0o600,preserve_owner=True)
        else:
            try: self.management_path.unlink()
            except FileNotFoundError: pass

    def _run(self):
        manager=BluetoothManager(self.private_dir)
        while not self._stop.is_set():
            cfg=self._cfg()
            interval=max(30,min(3600,int(cfg.get('poll_seconds',60) or 60)))
            item=self._select(manager)
            if item is None:
                self._write(connection={'state':'waiting','reason':'select_paired_companion'}); self._wait(min(interval,30)); continue
            started=time.time()
            try:
                self._write(connection={'state':'connecting','companion_id':item.companion_id,'address':item.address})
                pending=self._hydrate_pending_contacts(self.store.pending_outbox())
                try:
                    import json
                    prior=json.loads(self.state_path.read_text(encoding="utf-8"))
                except Exception:
                    prior={}
                cached_contacts=[dict(x) for x in prior.get("contacts",[]) if isinstance(x,dict)]
                cached_channels=[dict(x) for x in prior.get("channels",[]) if isinstance(x,dict)]
                cached_device=dict(prior.get("device",{}) or {})
                management=self._management_queue()
                try:
                    metadata_age=time.time()-datetime.fromisoformat(str(prior.get("metadata_refreshed_at", "")).replace("Z", "+00:00")).timestamp()
                except Exception:
                    metadata_age=10**9
                refresh_metadata=bool(management or not cached_channels or not cached_device or metadata_age >= 900)
                completed=[]
                pending_presentation=[]
                try:
                    result=MeshCorePoller(item.address).fetch(
                        lambda msg: self._emit(msg, pending_presentation), fetch_seconds=float(cfg.get('fetch_seconds',4) or 4),
                        outbox=pending, update_outbox=self.store.update_protocol, management=management, completed_management=completed, cached_contacts=cached_contacts,
                        cached_channels=cached_channels, cached_device=cached_device, refresh_metadata=refresh_metadata,
                    )
                except Exception:
                    # fetch() disconnects in its finally block before returning
                    # here. Messages already committed to SQLite still deserve
                    # presentation even when a later BLE command failed.
                    self._publish_messages(pending_presentation)
                    raise
                self._publish_messages(pending_presentation)
                if completed:
                    done=set(completed); self._save_management_queue([op for op in management if str(op.get('id','')) not in done])
                remaining_pending=len(self.store.pending_outbox())
                state_values={'connection':{'state':'sleeping','companion_id':item.companion_id,'address':item.address,'last_success':datetime.now(timezone.utc).isoformat(),'next_poll_in_seconds':interval}, 'channels':result.get('channels',[]), 'device':result.get('device',{}), 'outbox':{'pending':remaining_pending,'last_session_sent':int(result.get('messages_sent',0) or 0)}}
                if bool(result.get('metadata_refreshed',False)):
                    state_values['metadata_refreshed_at']=datetime.now(timezone.utc).isoformat()
                # Keep the last known-good contact cache when this session could
                # not read contacts. An empty *successful* list is authoritative.
                if bool(result.get('contacts_ok',False)):
                    state_values['contacts']=self._contact_cache(result.get('contacts',{}))
                self._write(**state_values)
                LOG.info('MeshCore Pull abgeschlossen: %s, %s Nachricht(en) gesehen, %s Outbox-Nachricht(en) gesendet, %s ausstehend; BLE getrennt.',item.name,result.get('messages_seen',0),result.get('messages_sent',0),remaining_pending)
            except Exception as exc:
                LOG.warning('MeshCore Pull %s fehlgeschlagen: %s',item.name,exc)
                self._write(connection={'state':'error','companion_id':item.companion_id,'address':item.address,'reason':str(exc),'last_attempt':datetime.now(timezone.utc).isoformat()})
            wait=max(1.0,interval-(time.time()-started))
            self._wait(wait)
    def wake(self): self._wake.set()
    def stop(self):
        self._stop.set(); self._wake.set()
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread(): self._thread.join(timeout=8)
