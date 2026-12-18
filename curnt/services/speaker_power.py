"""Master-owned, opt-in power-on jobs for explicitly assigned DLNA renderers.
No writes on discovery/status; never switch off. Jobs are not replayed on restart.
"""
import logging
import re
import threading
import time
from pathlib import Path
from curnt.services import badgeware

LOG = logging.getLogger(__name__)
DEFAULT_TIMEOUT = 60
_LOCK = threading.RLock()
_JOBS = {}
_MAX_JOBS = 4
_RETENTION = 30
_SWITCH = re.compile(r'switch\.[a-z0-9_]+\Z')


def configured(doc, room):
    """Resolve the power option only for a unique, explicitly owned radio route."""
    matches = [(sid, group) for sid, group in (doc.get('logical_speakers') or {}).items()
               if isinstance(group, dict) and (group.get('routes') or {}).get('radio_browser') == room]
    if len(matches) != 1:
        return None
    sid, group = matches[0]
    power = group.get('power') or {}
    record = power.get('dlna') or {}
    if not valid_switch(power.get('entity')) or record.get('name') != room or not record.get('udn'):
        return None
    if type(power.get('timeout')) is not int or not 5 <= power['timeout'] <= 120:
        return None
    return sid, power


def valid_switch(entity):
    return isinstance(entity, str) and len(entity) <= 255 and bool(_SWITCH.fullmatch(entity))


def switch_options(states):
    return {s['entity_id']: str((s.get('attributes') or {}).get('friendly_name') or s['entity_id'])
            for s in states or () if isinstance(s, dict) and valid_switch(s.get('entity_id'))}


def configure(path, doc, old, routes, entity, timeout, ha_states):
    """Validate form input; bind power to the verified DLNA UDN, not a name."""
    from curnt.services import dlna_audio
    previous = old.get('power') or {}
    if entity is None:
        entity = previous.get('entity', '')
        timeout = previous.get('timeout', DEFAULT_TIMEOUT)
    if not entity:
        return None
    if not valid_switch(entity) or entity not in switch_options(ha_states) and entity != previous.get('entity'):
        raise ValueError('Bitte eine bekannte Home-Assistant-Steckdose (switch) auswählen.')
    try:
        if isinstance(timeout, bool): raise ValueError()
        seconds = int(timeout)
    except (ValueError, TypeError):
        raise ValueError('Startzeit muss 5 bis 120 Sekunden betragen.')
    if not 5 <= seconds <= 120:
        raise ValueError('Startzeit muss 5 bis 120 Sekunden betragen.')
    room = routes.get('radio_browser')
    prior_record = previous.get('dlna') or {}
    if room and room == prior_record.get('name'):
        record = prior_record
    else:
        matches = [r for r in dlna_audio.cached(path) if r['name'] == room]
        current = dlna_audio.targets(path).get(room)
        if len(matches) != 1 or not current or matches[0]['udn'] != current['udn']:
            # A socket is a property of the physical speaker, even if its
            # playback route cannot yet support automatic power-on. Do not
            # arm a job until a verified DLNA identity is explicitly assigned.
            return {'entity': entity, 'timeout': seconds}
        record = matches[0]
    return {'entity': entity, 'timeout': seconds, 'dlna': {
        'name': room, 'udn': record['udn'], 'location': dlna_audio.location(record['location'])}}


def _key(path, room): return str(Path(path).resolve()), room


def _prune():
    for key, job in list(_JOBS.items()):
        if job['state'] != 'pending' and time.monotonic() - job['updated'] > _RETENTION:
            _JOBS.pop(key, None)


def status(path, room):
    with _LOCK:
        _prune()
        job = _JOBS.get(_key(path, room))
        if not job or job['cancel'].is_set() or job['state'] not in ('pending', 'failed'):
            return {}
        return {'speaker_start': job['state'], 'speaker_start_message': job['message'],
                'speaker_start_timeout': job['timeout'], 'speaker_start_station': job['station']}


def cancel(path, room):
    with _LOCK:
        job = _JOBS.get(_key(path, room))
        if job and job['state'] == 'pending':
            job['cancel'].set()
            return True
        return False


def clear_failure(path,room):
    with _LOCK:
        key=_key(path,room)
        if _JOBS.get(key,{}).get('state')=='failed':_JOBS.pop(key,None)


def enqueue(path, room, station, binding, private, probe, play):
    """Probe and play callbacks must verify exact device identity. One job/output.
    Pending status represents acceptance by CURNT, not playback confirmation.
    """
    from curnt.services.room_control import HA
    key = _key(path, room)
    sid, power = binding
    with _LOCK:
        _prune()
        existing = _JOBS.get(key)
        if existing and existing['state'] == 'pending':
            if existing['station'] != station or existing['cancel'].is_set():
                raise ValueError('Lautsprecher startet bereits. Bitte warten.')
            return {'accepted': True, 'confirmed': False, **status(path, room)}
        if sum(j['state'] == 'pending' for j in _JOBS.values()) >= _MAX_JOBS:
            raise ValueError('Zu viele Lautsprecher starten gleichzeitig.')
        ha = HA(private)  # validate HA config before accepting
        job = {'state': 'pending', 'message': 'Lautsprecher wird gestartet …',
               'station': station, 'timeout': power['timeout'], 'updated': time.monotonic(),
               'cancel': threading.Event()}
        _JOBS[key] = job
        deadline = time.monotonic() + power['timeout']
        # A logical speaker can be edited while a job is pending; fail closed.
        def guard():
            if job['cancel'].is_set(): raise ValueError('Start abgebrochen.')
            if time.monotonic() >= deadline: raise TimeoutError()
            if configured(badgeware.load(Path(path)/'tufty_music.json'), room) != (sid, power):
                raise ValueError('Lautsprecherkonfiguration wurde geändert.')
        def run():
            terminal, message = 'failed', 'Lautsprecher konnte nicht gestartet werden.'
            try:
                guard()
                entity = power['entity']
                raw = ha.state(entity)
                if raw.get('entity_id') != entity or raw.get('state') not in ('on', 'off'):
                    message='Steckdose nicht erreichbar.'
                    raise ValueError(message)
                guard()
                if time.monotonic() >= deadline: raise TimeoutError()
                if raw['state'] == 'off':
                    message='Steckdose konnte nicht eingeschaltet werden.'
                    ha.service('switch', 'turn_on', {'entity_id': entity})
                message='Lautsprecher konnte nicht gestartet werden.'
                while time.monotonic() < deadline:
                    guard()
                    device = probe(deadline)
                    if device is not None and time.monotonic() < deadline:
                        guard()
                        play(device, guard)
                        terminal, message = 'accepted', ''
                        break
                    job['cancel'].wait(min(1.5, max(0, deadline - time.monotonic())))
                else:
                    message = 'Lautsprecher nicht rechtzeitig erreichbar.'
                if terminal != 'accepted' and time.monotonic() >= deadline:
                    message = 'Lautsprecher nicht rechtzeitig erreichbar.'
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                if isinstance(exc,TimeoutError) or time.monotonic()>=deadline:message='Lautsprecher nicht rechtzeitig erreichbar.'
                LOG.warning('Speaker startup failed (%s)', type(exc).__name__)
            finally:
                with _LOCK:
                    if job['cancel'].is_set() and terminal != 'accepted':
                        terminal, message = 'cancelled', ''
                    job.update(state=terminal, message=message, updated=time.monotonic())
        try:
            threading.Thread(target=run, daemon=True, name='curnt-speaker-start').start()
        except RuntimeError:
            _JOBS.pop(key, None)
            raise
        return {'accepted': True, 'confirmed': False, **status(path, room)}
