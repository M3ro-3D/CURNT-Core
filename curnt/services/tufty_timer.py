"""CURNT Tufty TIMER: durable per-device countdowns executed by active Master.

No device-side timers, no dependency on Tufty Wi-Fi, no arbitrary HA service names.
At-most-once HA action attempt: a deadline is committed before a network call.
"""
from __future__ import annotations

import hmac
import json
import math
import re
import threading
import time
import uuid
import os
import secrets
import logging
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware

LOG = logging.getLogger(__name__)
MAX_PRESETS = 8
ALARM_MODES = ('once', 'ack')
REPEAT_OPTIONS = (5, 10, 20, 30, 60)
LIGHT_SECONDS = (1, 2, 3, 5, 10, 15, 20, 30, 60)
LIGHT_CYCLES = (1, 2, 3, 5, 10, 20, "ack")
AUDIO_LOCK = threading.RLock()
LIGHT_LOCK = threading.RLock()

MAX_SECONDS = 12 * 3600
MIN_SECONDS = 30
MANUAL_SECONDS_DEFAULT = 300
ACTIONS = {
    'none': (None, None),
    'scene': ('scene', 'turn_on'),
    'script': ('script', 'turn_on'),
    'light_on': ('light', 'turn_on'),
    'light_off': ('light', 'turn_off'),
    'switch_on': ('switch', 'turn_on'),
    'switch_off': ('switch', 'turn_off'),
}
_FILE_LOCK = threading.RLock()
_WORKER = None


def _valid_seconds(value, precise=False):
    # Reject booleans and fractions, always use 30s increments.
    try:
        num = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Ungültige Zeit')
    if isinstance(value, bool) or str(value).strip() != str(num) or not (1 if precise else MIN_SECONDS) <= num <= MAX_SECONDS or (not precise and num % 30):
        raise ValueError('Zeit: 1 Sekunde bis 12 Stunden' if precise else 'Zeit: 30 Sekunden bis 12 Stunden, in 30-Sekunden-Schritten')
    return num


def _valid_minutes(value):
    try:
        n = Decimal(str(value).strip()) * 60
        if not n.is_finite() or n != int(n): raise ValueError('Ungültige Minuten')
        return _valid_seconds(str(int(n)))
    except (InvalidOperation, TypeError):
        raise ValueError('Ungültige Minuten')


def _valid_hours_minutes(hours, minutes):
    """Parse explicit hour and minute fields into the existing 30s duration.

    Preserve the original 12-hour safety limit and allow half-minutes to match
    the Tufty hardware's +/-30s controls. A single total-seconds value remains
    the only persisted representation.
    """
    hours_text = str(hours).strip()
    try:
        h = int(hours_text)
        m = Decimal(str(minutes).strip())
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        raise ValueError('Ungültige Stunden- oder Minutenangabe')
    if hours_text != str(h) or not 0 <= h <= 12 or not m.is_finite() or not 0 <= m < 60:
        raise ValueError('Stunden: 0–12; Minuten: 0–59,5')
    secs = Decimal(h * 3600) + m * 60
    if secs != int(secs):
        raise ValueError('Ungültige Sekundenangabe')
    return _valid_seconds(str(int(secs)))


def _action(name, entity):
    if name not in ACTIONS:
        raise ValueError('Unbekannte Timer-Aktion')
    entity = str(entity or '').strip()
    domain = ACTIONS[name][0]
    if not domain:
        # When a user changes a row from HA entity to 'none', ignore its old
        # autocomplete value rather than rejecting an otherwise valid form.
        return {'type': 'none', 'entity': ''}
    if not re.fullmatch(re.escape(domain) + r'\.[a-z0-9_]+', entity):
        raise ValueError('Ungültige Home-Assistant-Entität für diese Aktion')
    return {'type': name, 'entity': entity}


def device(doc, key):
    return doc if key == 'legacy' else doc.get('badgeware', {}).get(key, {})


def _light(value, mode='once'):
    """Optional HA light sequence. Empty entity disables it, including legacy configs."""
    data = value if isinstance(value, dict) else {}
    entity = str(data.get('entity') or '').strip()
    on = data.get('on', 5)
    off = data.get('off', 2)
    cycles = data.get('cycles', 3)
    if entity and not re.fullmatch(r'light\.[a-z0-9_]+', entity):
        raise ValueError('Lichtsequenz benötigt eine HA-Lichtentität')
    if type(on) is not int or on not in LIGHT_SECONDS or type(off) is not int or off not in LIGHT_SECONDS:
        raise ValueError('Ungültige Ein-/Aus-Dauer für Lichtsequenz')
    if cycles not in LIGHT_CYCLES or isinstance(cycles, bool):
        raise ValueError('Ungültige Anzahl Lichtwiederholungen')
    if entity and cycles == 'ack' and mode != 'ack':
        raise ValueError('Licht bis Quittierung erfordert Alarmmodus Quittieren')
    return {'entity': entity, 'on': on, 'off': off, 'cycles': cycles}


def _light_form(entity, on, off, cycles, mode):
    try:
        return _light({'entity': entity, 'on': int(on), 'off': int(off),
                       'cycles': cycles if cycles == 'ack' else int(cycles)}, mode)
    except (ValueError, TypeError, OverflowError):
        raise ValueError('Ungültige Lichtsequenz')


def _alarm(value):
    # Older configurations are intentionally fire-and-forget without sound.
    item = value if isinstance(value, dict) else {}
    mode = item.get('mode', 'once')
    repeat = item.get('repeat', 10)
    speaker = item.get('speaker', '')
    output = item.get('output', 'legacy')
    if output not in ('legacy','fixed','nfc'):
        raise ValueError('Ungültiger Gong-Ausgabemodus')
    tone = item.get('tone', 'gong')
    if mode not in ALARM_MODES or type(repeat) is not int or repeat not in REPEAT_OPTIONS:
        raise ValueError('Ungültiger Alarmmodus')
    from curnt.services.tufty_audio_outputs import validate_target
    if not isinstance(tone,str) or not (tone in ('gong', 'none') or re.fullmatch(r'[a-f0-9]{16}',tone)):
        raise ValueError('Ungültige Klangdatei')
    return {'mode':mode, 'repeat':repeat, 'speaker':validate_target(speaker), 'tone':tone, 'output':output,
            'restore':item.get('restore', True) is not False,
            'light': _light(item.get('light'), mode)}


def _alarm_form(mode, repeat, speaker, restore, tone='gong', private_dir=None, light=None, output='legacy'):
    try:
        interval = int(repeat)
    except (ValueError, TypeError):
        raise ValueError('Ungültiges Wiederholungsintervall')
    if private_dir is not None:
        from curnt.services.tufty_timer_sounds import validate_choice
        tone=validate_choice(private_dir,tone)
    return _alarm({'mode':mode, 'repeat':interval, 'speaker':speaker,
                   'restore':restore == '1','tone':tone,'light':light,'output':output})


def config(doc, key):
    target = device(doc, key)
    p = target.get('timer_presets')
    presets = [v for v in p if isinstance(v, dict)] if isinstance(p, list) else []
    return {'enabled': target.get('timer_enabled', False) is True,
            'shared': target.get('timer_shared', False) is True,
            'external_sources':target.get('timer_external_sources',[]),
            'manual_seconds': target.get('timer_manual_seconds', MANUAL_SECONDS_DEFAULT),
            'manual_action': target.get('timer_manual_action') or {'type': 'none', 'entity': ''},
            'manual_alarm': _alarm(target.get('timer_manual_alarm') or {}),
            'presets': [dict(v, alarm=_alarm(v.get('alarm') or {})) for v in presets[:MAX_PRESETS]],
            'brightness': badgeware.display_brightness(doc, key),
            **badgeware.display_ambient_settings(doc,key),
            **badgeware.caselight_settings(doc,key),
            **badgeware.nfc_settings(doc,key)}


def configure(path, key, form):
    """Single compact form; preserve all other Badgeware application settings."""
    def first(name, fallback=''):
        return (form.get(name) or [fallback])[0]
    # The browser now submits hours and a 0..59.5 minute component. Still
    # accept the previous total-minutes form for compatibility with installed
    # rc116 integrations; stored settings already use seconds and need no migration.
    manual = (_valid_hours_minutes(first('timer_manual_hours'), first('timer_manual_minutes'))
              if 'timer_manual_hours' in form else _valid_minutes(first('timer_manual_minutes', '5')))
    manual_action = _action(first('timer_manual_action', 'none'), first('timer_manual_entity'))
    manual_mode = first('timer_manual_mode','once')
    manual_light = _light_form(first('timer_manual_light_entity'), first('timer_manual_light_on','5'),
                               first('timer_manual_light_off','2'), first('timer_manual_light_cycles','3'),manual_mode)
    manual_alarm = _alarm_form(manual_mode, first('timer_manual_repeat','10'),
                               first('timer_manual_speaker',''), first('timer_manual_restore','1'),
                               first('timer_manual_tone','gong'),Path(path).parent,manual_light,first('timer_manual_output','legacy'))
    fields = [form.get('timer_name', []), form.get('timer_minutes', []),
              form.get('timer_action', []), form.get('timer_entity', [])]
    optional = ('timer_mode','timer_repeat','timer_speaker','timer_restore','timer_tone',
                'timer_light_entity','timer_light_on','timer_light_off','timer_light_cycles','timer_output')
    for name in optional:
        values = form.get(name, [])
        if not isinstance(values, list) or (name in form and len(values) != len(fields[0])):
            raise ValueError('Ungültige Timer-Alarmoptionen')
    separate_hours = 'timer_hours' in form
    hours = form.get('timer_hours', []) if separate_hours else []
    if (any(not isinstance(v, list) for v in fields) or
            (separate_hours and not isinstance(hours, list)) or
            len(set(map(len, fields + ([hours] if separate_hours else [])))) != 1 or
            len(fields[0]) > MAX_PRESETS):
        raise ValueError('Ungültige Timer-Vorlagen')
    presets = []
    for i, (name, minutes, action_name, entity) in enumerate(zip(*fields)):
        name = str(name).strip()
        if not name: raise ValueError('Timer-Name fehlt')
        if len(name) > 30 or any(ord(c) < 32 for c in name):
            raise ValueError('Timername max. 30 Zeichen')
        seconds = (_valid_hours_minutes(hours[i], minutes) if separate_hours
                   else _valid_minutes(minutes))
        defaults = {'timer_mode':'once','timer_repeat':'10','timer_speaker':'','timer_restore':'1','timer_tone':'gong',
                    'timer_output':'legacy','timer_light_entity':'','timer_light_on':'5','timer_light_off':'2','timer_light_cycles':'3'}
        opts = {k: (form[k][i] if k in form else default) for k,default in defaults.items()}
        light = _light_form(opts['timer_light_entity'],opts['timer_light_on'],opts['timer_light_off'],opts['timer_light_cycles'],opts['timer_mode'])
        alarm = _alarm_form(opts['timer_mode'], opts['timer_repeat'], opts['timer_speaker'], opts['timer_restore'],opts['timer_tone'],Path(path).parent,light,opts['timer_output'])
        presets.append({'id': uuid.uuid4().hex[:12], 'name': name,
                        'seconds': seconds, 'action': _action(action_name, entity), 'alarm':alarm})
    with badgeware.locked(path) as doc:
        if key not in badgeware.entries(doc):
            raise ValueError('Unbekannter Tufty')
        target = device(doc, key)
        target.update(timer_enabled=first('timer_enabled') == '1',
                      timer_manual_seconds=manual, timer_manual_action=manual_action,
                      timer_manual_alarm=manual_alarm,
                      timer_presets=presets)
        if 'timer_shared_present' in form:
            target['timer_shared'] = first('timer_shared') == '1'
        if 'timer_external_present' in form:
            from curnt.services.external_timers import choices
            from curnt.web_setup_cache import load_ha_entity_cache
            known=choices(load_ha_entity_cache()[0]);selected=form.get('timer_external_source',[])
            if len(selected)>12 or any(eid not in known and eid not in target.get('timer_external_sources',[]) for eid in selected):raise ValueError('Ungültige Restlaufzeitquelle')
            target['timer_external_sources']=list(dict.fromkeys(selected))
        atomic_write_json(path, doc, mode=0o600)


def _runtime_path(config_path):
    return Path(config_path).parent / 'tufty_timer_runtime.json'


def _read(path):
    try:
        data = json.loads(Path(path).read_text('utf-8'))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}


def _write(path, doc):
    atomic_write_json(path, doc, mode=0o600)


def _auth(config_path, header):
    doc = badgeware.load(config_path)
    for key, entry in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''), 'Bearer ' + entry['token']):
            setup = config(doc, key)
            if not setup['enabled']: raise PermissionError('Timer nicht aktiviert')
            return key, setup
    raise PermissionError('Nicht autorisiert')


def _snapshot(run, setup):
    now = time.time()
    selected = run if isinstance(run, dict) else {}
    status = selected.get('status', 'idle')
    return {'status': status,
            'run_id': selected.get('run_id', ''),
            'preset_index': selected.get('preset_index'),
            'name': selected.get('name', ''),
            'seconds': selected.get('seconds', 0),
            'deadline': selected.get('deadline'),
            'server_now': now,
            'remaining': max(0, math.ceil(float(selected.get('deadline') or now) - now)) if status == 'running' else 0,
            'result': selected.get('result', ''),
            'audio_error': selected.get('audio_error', ''),
            'needs_ack': status == 'alarm',
            'alarm_mode': (selected.get('alarm') or {}).get('mode', 'once'),
            'manual_seconds': setup['manual_seconds'],
            'presets': [{'name':v['name'],'seconds':v['seconds']} for v in setup['presets']],
            'brightness': setup['brightness'],
            **{name:setup[name] for name in ('display_auto_brightness','display_brightness_min','display_brightness_max',
                                            'caselights_enabled','caselights_brightness')},
            'nfc_retention_minutes':setup.get('nfc_retention_minutes',0)}


def state(config_path, key, setup):
    with _FILE_LOCK:
        run = _read(_runtime_path(config_path)).get(key)
        return _snapshot(run, setup)


def shared_runs(config_path, key, setup):
    if not setup.get('shared'): return []
    with _FILE_LOCK:
        doc=badgeware.load(config_path); rows=[]
        for owner,run in _read(_runtime_path(config_path)).items():
            if owner==key or owner not in badgeware.entries(doc) or not isinstance(run,dict): continue
            other=config(doc,owner)
            if not other['enabled'] or not other['shared'] or run.get('status') not in ('running','firing','alarm'): continue
            state=_snapshot(run,other)
            rows.append({**{k:state[k] for k in ('run_id','name','status','seconds','remaining','needs_ack','alarm_mode')},
                         'device':badgeware.entries(doc)[owner]['name']})
        return sorted(rows,key=lambda x:(x['status']!='alarm',x['remaining'],x['device']))


def shared_command(config_path, key, payload, *, android_client=False):
    if not android_client or payload.get('command') not in ('stop','extend','ack') or not isinstance(payload.get('expected_run_id'),str):
        raise ValueError('Invalid shared timer command')
    command(config_path,key,None,{'command':payload['command'],'expected_run_id':payload['expected_run_id']},android_client=True,shared_authorized=True)
    return {'ok':True}


def command(config_path, key, setup, payload, *, android_dock=None, android_client=False, shared_authorized=False):
    if not isinstance(payload, dict) or payload.get('command') not in ('start', 'stop', 'ack', 'reset', 'extend'):
        raise ValueError('Ungültiger Timer-Befehl')
    path = _runtime_path(config_path)
    stop_job = None
    light_cleanup = None
    # Serialize acknowledgement with an in-flight HA light transition.
    with LIGHT_LOCK, _FILE_LOCK:
        all_runs = _read(path)
        if shared_authorized:
            # Resolve the original owner inside the mutation lock, then release
            # locks before any HA/audio I/O (same ordering as local commands).
            doc=badgeware.load(config_path)
            if key not in badgeware.entries(doc) or not config(doc,key)['enabled'] or not config(doc,key)['shared']:
                raise PermissionError('Shared timers disabled')
            rid=payload.get('expected_run_id')
            owners=[k for k,v in all_runs.items() if isinstance(v,dict) and v.get('run_id')==rid]
            if len(owners)!=1 or owners[0]==key or owners[0] not in badgeware.entries(doc):raise ValueError('Timer changed')
            key=owners[0]; setup=config(doc,key)
            if not setup['enabled'] or not setup['shared']:raise PermissionError('Shared timers disabled')
        current = all_runs.get(key) or {}
        op = payload['command']
        expected=payload.get('expected_run_id')
        if expected is not None or op=='extend':
            if not shared_authorized and (not android_client or badgeware.hardware_type(badgeware.entries(badgeware.load(config_path)).get(key,{})) not in ('presto','android')):
                raise PermissionError('Android Presto required')
            if not isinstance(expected,str) or not expected or expected!=current.get('run_id') or op not in ('extend','stop','ack'):
                raise ValueError('Timer changed')
        if op == 'extend':
            if current.get('status')!='running' or current['deadline']<=time.time():raise ValueError('Kein laufender Timer')
            if current['seconds']+60>MAX_SECONDS:raise ValueError('Maximal 12 Stunden')
            all_runs[key]={**current,'seconds':current['seconds']+60,'deadline':current['deadline']+60}
        elif op == 'reset':
            if current.get('status') in ('running', 'firing', 'alarm'):
                raise ValueError('Timer oder Alarm ist noch aktiv')
            if current.get('light_phase') in ('start', 'on', 'off') or current.get('restore_status') in ('pending', 'reserved'):
                raise ValueError('Ablaufaktion noch nicht abgeschlossen')
            # Reset clears only an already completed/cancelled run. No side effects
            # on timers belonging to other Tuftys or on HA devices.
            all_runs.pop(key, None)
        elif op == 'stop':
            if current.get('status') != 'running':
                raise ValueError('Kein laufender Timer')
            if current['deadline'] <= time.time():
                raise ValueError('Timer bereits abgelaufen')
            all_runs[key] = {**current, 'status': 'cancelled', 'result': ''}
        elif op == 'ack':
            if current.get('status') not in ('alarm','firing') or (current.get('alarm') or {}).get('mode') != 'ack':
                raise ValueError('Kein quittierbarer Alarm aktiv')
            current = {**current, 'status': 'acknowledged', 'result':'Alarm quittiert'}
            # Always persist acknowledgement first. Never re-arm on audio failure.
            if current.get('audio_started') and (current.get('alarm') or {}).get('restore'):
                current['restore_at'] = time.time() + 0.5
                current['restore_status'] = 'pending'
            all_runs[key] = current
            if (current.get('alarm') or {}).get('speaker'):
                stop_job = (key, current['run_id'])
            light_cleanup = (key, current['run_id'])
        else:
            if current.get('status') in ('running','firing','alarm') or current.get('light_phase') in ('start','on','off'):
                raise ValueError('Timer, Alarm oder Lichtsequenz bereits aktiv')
            if current.get('restore_status') in ('pending','reserved'):
                # Do not overwrite the run (and its Spotify snapshot) while
                # the previous one-shot chime is still playing / restoring.
                raise ValueError('Gong oder Spotify-Rückkehr noch nicht abgeschlossen')
            index = payload.get('preset')
            if type(index) is not int or not 0 <= index <= len(setup['presets']):
                raise ValueError('Unbekannte Timer-Vorlage')
            if index == 0:
                item=badgeware.entries(badgeware.load(config_path)).get(key,{})
                seconds = _valid_seconds(payload.get('seconds'), precise=badgeware.hardware_type(item) in ('presto','android'))
                name, action, alarm = 'Manuell', setup['manual_action'], setup['manual_alarm']
            else:
                selection = setup['presets'][index-1]
                seconds, name, action, alarm = selection['seconds'], selection['name'], selection['action'], selection['alarm']
            timer_room=payload.get('timer_room')
            if timer_room is not None:
                doc=badgeware.load(config_path)
                if badgeware.hardware_type(badgeware.entries(doc).get(key,{})) not in ('presto','android'):
                    raise PermissionError('Presto required')
                if not isinstance(timer_room,str) or timer_room not in badgeware.presto_timer_choices(doc,key):
                    raise ValueError('Timer room not allowed or no chime output')
                if alarm.get('tone')!='none':
                    alarm=dict(alarm,speaker=badgeware.presto_timer_targets(doc)[timer_room])
            uid = payload.get('dock_uid')
            if timer_room is None and uid is not None and alarm['output'] != 'fixed':
                from curnt.services.tufty_dock import normalize_uid
                from curnt.services.tufty_audio_outputs import validate_target
                doc = badgeware.load(config_path)
                if (device(doc,key).get('nfc_reader_enabled') is True and
                        (payload.get('retained_dock') is not True or badgeware.nfc_settings(doc,key)['nfc_retention_minutes'])):
                    from curnt.services.unified_audio import nfc_chime
                    target = nfc_chime(doc,normalize_uid(uid))
                    # Legacy installations only routed an already enabled speaker.
                    # Explicit NFC mode also supports NFC-only chimes.
                    if target and (alarm['output']=='nfc' or alarm.get('speaker')) and alarm.get('tone') != 'none':
                        alarm = dict(alarm, speaker=validate_target(target))
            if android_dock is not None and timer_room is None and alarm['output'] != 'fixed' and (alarm['output']=='nfc' or alarm.get('speaker')) and alarm.get('tone')!='none':
                from curnt.services.android_nfc import gong_target
                target=gong_target(badgeware.load(config_path),key,*android_dock)
                if target:alarm=dict(alarm,speaker=target)
            light_entity = (alarm.get('light') or {}).get('entity')
            if light_entity and any(other_key != key and isinstance(other, dict)
                    and (other.get('alarm') or {}).get('light',{}).get('entity') == light_entity
                    and (other.get('status') in ('running','firing','alarm') or other.get('light_phase') in ('start','on','off'))
                    for other_key,other in all_runs.items()):
                raise ValueError('Diese Lampe wird bereits von einem anderen Timer verwendet')
            all_runs[key] = {'run_id':uuid.uuid4().hex, 'name':name, 'seconds':seconds,
                             'deadline':time.time() + seconds,
                             'status':'running', 'preset_index':index, 'action':dict(action),
                             'alarm':dict(alarm), 'audio_token':secrets.token_hex(24) if alarm['speaker'] and alarm['tone']!='none' else '',
                             'result':'', 'audio_error':''}
        _write(path, all_runs)
        response = _snapshot(all_runs.get(key), setup)
    if stop_job:
        _stop_owned_audio(config_path, *stop_job)
    if light_cleanup:
        _finish_light(config_path, *light_cleanup)
    return response


def _service_action(private, action):
    if action['type'] == 'none': return
    from curnt.services.room_control import HA
    ha = HA(private)
    domain, service = ACTIONS[action['type']]
    ha.service(domain, service, {'entity_id': action['entity']})


def _audio_url(run):
    from curnt.services.tufty_audio_outputs import master_url_for
    from curnt.web_setup import PORT
    return master_url_for(run['alarm']['speaker'], run['run_id'], run['audio_token'], port=PORT)


def _current_run(config_path, key, run_id):
    with _FILE_LOCK:
        item = _read(_runtime_path(config_path)).get(key) or {}
        return dict(item) if item.get('run_id') == run_id else {}


def _update_run(config_path, key, run_id, **fields):
    with _FILE_LOCK:
        path = _runtime_path(config_path)
        runs = _read(path)
        item = runs.get(key) or {}
        if item.get('run_id') != run_id: return False
        item.update(fields)
        _write(path, runs)
        return True


def _play_owned_audio(config_path, key, run_id, *, sound=None, now=None):
    """The audio mutex serializes Play and Stop; never hold file lock over I/O."""
    from curnt.services import tufty_timer_audio as audio
    from curnt.services import tufty_audio_outputs as outputs
    with AUDIO_LOCK:
        item = _current_run(config_path,key,run_id)
        if item.get('status') not in ('alarm','finished','error') or not (item.get('alarm') or {}).get('speaker') or (item.get('alarm') or {}).get('tone')=='none':
            return False
        # A finished one-shot sound may be sent only once.
        if item['status'] in ('finished','error') and item.get('audio_started'):
            return False
        if item.get('audio_blocked'):
            return False
        ha_target = False
        try:
            url = _audio_url(item)
            # Repeat a gong only while the renderer still has our URL selected.
            # Someone starting Spotify or another source cancels further sound
            # pulses, while the CURNT alarm itself remains acknowledgeable.
            target = item['alarm']['speaker']
            ha_target = outputs.is_ha_target(target)
            if item.get('audio_started'):
                owned = (outputs.owned(target,item.get('audio_url',''),
                                       mode=item.get('audio_driver','upnp'),
                                       baseline=item.get('audio_baseline'))
                         if ha_target else audio.current_uri(target)==item.get('audio_url'))
                if not owned:
                    _update_run(config_path,key,run_id,
                                audio_blocked=True,
                                audio_error='Gong gestoppt: Lautsprecherquelle geändert')
                    return False
            # Spotify snapshot is a Raumfeld-specific legacy path. HA speakers
            # either announce natively or have no automatic media restore.
            if not ha_target and 'spotify_saved' not in item:
                from curnt.services.tufty_timer_spotify import capture
                saved = capture(Path(config_path), key)
                _update_run(config_path,key,run_id,spotify_saved=saved)
            # Acknowledgement can race with snapshot capture; never play after it.
            if _current_run(config_path,key,run_id).get('status') != item['status']:
                return False
            if sound is not None:
                sound(target,url)
                played = {'mode':'upnp'}  # historical test-injection contract
            elif ha_target:
                played = outputs.play(target,url)
            else:
                audio.play(target,url)
                played = {'mode':'upnp'}
            # Power gating also covers one-shot gongs with music restore disabled.
            from curnt.services.tufty_timer_sounds import content
            started = time.time() if sound is None or now is None else now
            try:
                duration = audio.mp3_duration_seconds(content(Path(config_path).parent, item['alarm']['tone']))
            except Exception:
                duration = None
            fields = {'audio_started':True, 'audio_error':'', 'audio_url':url,
                      'audio_power_until':started + (duration if duration and duration > 0 else 90) + 2,
                      'audio_driver':played['mode']}
            if 'baseline' in played:
                fields['audio_baseline'] = played['baseline']
            # Native HA announce handles its own resume; HA direct MP3 never
            # claims to restore a playlist or reselect a source.
            if ha_target:
                fields['restore_status'] = ('native_announcement' if played['mode']=='announce'
                                            else 'unavailable_for_direct_mp3')
            if (not ha_target and item['status'] in ('finished','error')
                    and item['alarm'].get('restore')):
                fields.update(audio_started_at=started, audio_duration=duration,
                              audio_seen_playing=False,
                              restore_at=started + (duration or 1) + 0.75,
                              restore_status='pending')
            latest = _current_run(config_path,key,run_id)
            if latest.get('status') == 'acknowledged' and item['alarm'].get('restore'):
                fields.update(restore_at=(time.time() if now is None else now)+0.5,
                              restore_status='pending')
            _update_run(config_path,key,run_id,**fields)
            return True
        except Exception as exc:
            LOG.warning('CURNT Timer: Lautsprecher-Gong fehlgeschlagen', exc_info=True)
            message = (str(exc)[:160] if isinstance(exc, ValueError)
                       else 'Lautsprecher-Gong konnte nicht gestartet werden')
            # A busy non-announcement player must not receive a late chime
            # after its owner has finished listening. Require a new timer run.
            _update_run(config_path,key,run_id,audio_error=message,
                        **({'audio_blocked':True} if ha_target and isinstance(exc,ValueError)
                           and 'würde laufende Musik unterbrechen' in message else {}))
            return False


def _stop_owned_audio(config_path, key, run_id, *, stop=None):
    from curnt.services import tufty_timer_audio as audio
    from curnt.services import tufty_audio_outputs as outputs
    with AUDIO_LOCK:
        item = _current_run(config_path, key, run_id)
        if not item.get('audio_started') or not item.get('audio_url'):
            return False
        try:
            target = item['alarm']['speaker']
            result = (stop(target,item['audio_url']) if stop is not None else
                      outputs.stop_if_ours(target,item['audio_url'],
                                          mode=item.get('audio_driver','upnp'))
                      if outputs.is_ha_target(target) else
                      audio.stop_if_ours(target,item['audio_url']))
            return bool(result)
        except Exception:
            LOG.warning('CURNT Timer: Audio-Abbruch fehlgeschlagen', exc_info=True)
            return False



def _finish_one_shot_audio(config_path, key, run_id, *, now, playback=None):
    """Gate Spotify resume on the user MP3 finishing, not a fixed timeout.

    A valid computed duration is the earliest possible fallback; if UPnP says
    still playing we wait longer. A user changing source always cancels restore.
    """
    from curnt.services import tufty_timer_audio as audio
    with AUDIO_LOCK:
        item = _current_run(config_path, key, run_id)
        if (item.get('restore_status') != 'pending' or
                item.get('status') not in ('finished', 'error')):
            return False
        started = float(item.get('audio_started_at') or now)
        duration = item.get('audio_duration')
        earliest = started + (duration or 0) + .75
        current = 'unknown'
        try:
            if playback is None:
                current = audio.playback_state(item['alarm']['speaker'], item['audio_url'])
            else:
                current = playback(item['alarm']['speaker'], item['audio_url'])
        except Exception:
            LOG.debug('CURNT Timer: UPnP-Wiedergabestatus nicht verfügbar', exc_info=True)
        if current == 'changed':
            _update_run(config_path, key, run_id, restore_status='skipped_source_changed')
            return False
        if current == 'playing':
            _update_run(config_path, key, run_id, audio_seen_playing=True,
                        restore_at=now + 1.5)
            return False
        if current in ('paused', 'buffering'):
            _update_run(config_path, key, run_id, restore_at=now + 1.5)
            return False
        if current == 'stopped' and (item.get('audio_seen_playing') or
                                     (duration is not None and now >= earliest)):
            _update_run(config_path, key, run_id, restore_status='reserved')
            return True
        # Some Raumfeld renderers don't implement GetTransportInfo reliably.
        # Duration+grace is safer than an arbitrary four-second timer, but
        # never override explicit PLAYING, PAUSED or TRANSITIONING reports.
        if current == 'unknown' and duration is not None and now >= earliest + max(2, min(8, duration * .15)):
            _update_run(config_path, key, run_id, restore_status='reserved')
            return True
        if duration is None and now - started >= 90 and current in ('unknown','stopped'):
            # Unknown duration and no trustworthy observed end: fail closed.
            _update_run(config_path, key, run_id,
                        restore_status='unverified_audio_end',
                        audio_error='Gong-Ende nicht nachweisbar; Spotify nicht automatisch fortgesetzt')
            return False
        _update_run(config_path, key, run_id, restore_at=now + 1.5)
        return False


def _restore_music(config_path,key,run_id,*,restore=None):
    item = _current_run(config_path,key,run_id)
    if item.get('restore_status') != 'reserved': return
    saved = item.get('spotify_saved')
    result = 'skipped'
    if saved:
        try:
            from curnt.services.tufty_timer_spotify import restore as native_restore
            result = (restore(saved) if restore is not None else native_restore(saved))
        except Exception:
            LOG.warning('CURNT Timer: Spotify-Rückkehr fehlgeschlagen', exc_info=True)
            result='failed'
    _update_run(config_path,key,run_id,restore_status=result)


def _ha_light(private, entity, *, desired=None, original=None):
    """Read a light, toggle it, or restore its initial attributes via HA.

    Only opt-in light entities are accessed. No groups/scene reverse inference.
    """
    from curnt.services.room_control import HA
    ha = HA(private)
    if desired is None and original is None:
        return ha.state(entity)
    if original is not None:
        state = original.get('state')
        if state not in ('on','off'):
            return
        payload = {'entity_id':entity}
        if state == 'on':
            attrs = original.get('attributes') or {}
            if isinstance(attrs.get('brightness'),int):payload['brightness']=attrs['brightness']
            # One colour representation only, never submit mutually exclusive formats.
            for field in ('rgb_color','color_temp_kelvin'):
                val=attrs.get(field)
                if field == 'rgb_color' and isinstance(val,(list,tuple)) and len(val)==3 and all(type(x) is int and 0<=x<=255 for x in val):
                    payload['rgb_color']=val;break
                if field == 'color_temp_kelvin' and type(val) is int and val>0:
                    payload['color_temp_kelvin']=val;break
        ha.service('light','turn_on' if state=='on' else 'turn_off',payload)
        return
    ha.service('light','turn_on' if desired=='on' else 'turn_off',{'entity_id':entity})


def _tick_light(config_path, key, run_id, *, now=None, driver=None):
    """At most one transition per tick; HA network traffic occurs outside file lock.

    Reserve the transition before its effect, so a Master restart cannot blindly
    repeat it. A conflicting external on/off state disables further transitions.
    """
    now = time.time() if now is None else now
    with LIGHT_LOCK:
        run = _current_run(config_path,key,run_id)
        phase=run.get('light_phase')
        setup=(run.get('alarm') or {}).get('light') or {}
        if not setup.get('entity') or phase not in ('start','on','off') or run.get('status') not in ('alarm','finished','error'):
            return
        if float(run.get('light_next_at',now+1))>now:
            return
        entity=setup['entity']
        try:
            if driver is None:
                from curnt.web_setup import read_private
                private=read_private()
                driver=lambda e,**kw:_ha_light(private,e,**kw)
            current=driver(entity)
            if not isinstance(current,dict) or current.get('state') not in ('on','off'):
                raise ValueError('HA-Lichtstatus nicht verfügbar')
            if phase=='start':
                _update_run(config_path,key,run_id,light_original=current)
                direction='on';next_phase='on';next_at=now+setup['on'];cycles=0
            elif phase=='on':
                if current['state']!='on':
                    _update_run(config_path,key,run_id,light_phase='interrupted',light_error='Licht extern geändert')
                    return
                direction='off';next_phase='off';next_at=now+setup['off'];cycles=run.get('light_cycles_done',0)+1
            else:
                if current['state']!='off':
                    _update_run(config_path,key,run_id,light_phase='interrupted',light_error='Licht extern geändert')
                    return
                cycles=run.get('light_cycles_done',0)
                limit=setup['cycles']
                if limit!='ack' and cycles>=limit:
                    _update_run(config_path,key,run_id,light_phase='complete')
                    _finish_light(config_path,key,run_id,driver=driver)
                    return
                direction='on';next_phase='on';next_at=now+setup['on']
            # Set next phase before network effect. Interrupted sends never replay automatically.
            _update_run(config_path,key,run_id,light_phase=next_phase,
                        light_next_at=next_at,light_cycles_done=cycles,light_expected=direction)
            if _current_run(config_path,key,run_id).get('status') not in ('alarm','finished','error'):
                return
            driver(entity,desired=direction)
        except Exception:
            LOG.warning('CURNT Timer: Lichtsequenz fehlgeschlagen',exc_info=True)
            _update_run(config_path,key,run_id,light_phase='failed',light_error='Lichtsequenz fehlgeschlagen')


def _finish_light(config_path,key,run_id,*,driver=None):
    """Restore only while light still matches the last CURNT command."""
    with LIGHT_LOCK:
        run=_current_run(config_path,key,run_id)
        original=run.get('light_original')
        setup=(run.get('alarm') or {}).get('light') or {}
        if not setup.get('entity') or not original or run.get('light_restored'):
            return False
        entity=setup['entity']
        try:
            if driver is None:
                from curnt.web_setup import read_private
                private=read_private()
                driver=lambda e,**kw:_ha_light(private,e,**kw)
            current=driver(entity)
            if current.get('state') != run.get('light_expected'):
                _update_run(config_path,key,run_id,light_restored='skipped',light_phase='interrupted')
                return False
            # Reserve restoration once before the HA network call.
            _update_run(config_path,key,run_id,light_restored='reserved',light_phase='complete')
            driver(entity,original=original)
            _update_run(config_path,key,run_id,light_restored='done')
            return True
        except Exception:
            LOG.warning('CURNT Timer: Lichtzustand konnte nicht wiederhergestellt werden',exc_info=True)
            _update_run(config_path,key,run_id,light_restored='failed')
            return False


def audio_bytes(config_path, run_id, secret):
    """Opaque, random, run-scoped MP3 resource. No logged-in browser needed."""
    if not re.fullmatch(r'[0-9a-f]{32}',run_id) or not re.fullmatch(r'[0-9a-f]{48}',secret):
        return None
    with _FILE_LOCK:
        for item in _read(_runtime_path(config_path)).values():
            if (isinstance(item,dict) and item.get('run_id') == run_id
                    and bool(item.get('audio_token')) and (item.get('alarm') or {}).get('tone') != 'none'
                    and hmac.compare_digest(str(item.get('audio_token','')),secret)
                    and item.get('status') in ('firing','alarm','finished','error','acknowledged')
                    and time.time() < float(item.get('deadline') or 0) + 3600):
                from curnt.services.tufty_timer_sounds import content
                return content(Path(config_path).parent,(item.get('alarm') or {}).get('tone','gong'))
    return None


def check_due(config_path, *, now=None, send=None, sound=None, stop=None, restore=None, playback=None, grace=120):
    """Master tick: persist transitions before HA/UPnP operations.

    Each HA scene/script attempt is reserved exactly once; each alarm audio
    pulse is reserved before network I/O. Failed sound repeats only while alarm
    remains unacknowledged. A restart never replays the HA side effect.
    """
    now = time.time() if now is None else now
    path = _runtime_path(config_path)
    ha_jobs, sound_jobs, restore_jobs, light_jobs, cleanup_jobs, stop_jobs = [], [], [], [], [], []
    with _FILE_LOCK:
        runs = _read(path)
        registry = badgeware.load(config_path)
        # Each run already has a validated, immutable alarm configuration.
        # An invalid *other* device's preset must not prevent this run firing.
        valid = {key for key in badgeware.entries(registry) if device(registry,key).get('timer_enabled') is True}
        changed = False
        for key,item in runs.items():
            if not isinstance(item,dict):continue
            if key not in valid and item.get('status') in ('running','alarm','firing'):
                item['status'] = 'cancelled';item['result']='Timer deaktiviert';changed=True
                if item.get('light_original'):cleanup_jobs.append((key,item['run_id']))
                if (item.get('alarm') or {}).get('speaker'):stop_jobs.append((key,item['run_id']))
            elif item.get('status') == 'firing':
                item['status'] = 'alarm' if (item.get('alarm') or {}).get('mode') == 'ack' else 'error'
                item['result'] = 'Aktion vor Master-Neustart nicht bestätigbar'
                if item['status'] == 'alarm':item['next_sound_at'] = now
                changed=True
            if item.get('status') == 'running' and isinstance(item.get('deadline'),(int,float)) and item['deadline'] <= now:
                if now-item['deadline']>grace:
                    item['status']='missed';item['result']='Master war nicht rechtzeitig erreichbar'
                else:
                    item['status']='firing';item['result']=''
                    ha_jobs.append((key,item['run_id'],dict(item['action'])))
                changed=True
        if changed:_write(path,runs)
    for key,run_id,action in ha_jobs:
        # Capture playback before either the HA action or the MP3 can alter
        # a source. This snapshot belongs to the alarm run, never to the
        # current Tufty view or to a later repeated chime.
        before = _current_run(config_path,key,run_id)
        if before.get('status') != 'firing':
            continue
        from curnt.services.tufty_audio_outputs import is_ha_target
        if ((before.get('alarm') or {}).get('speaker') and before['alarm'].get('tone') != 'none'
                and before['alarm'].get('restore') and not is_ha_target(before['alarm']['speaker'])):
            try:
                from curnt.services.tufty_timer_spotify import capture
                saved = capture(Path(config_path),key)
            except Exception:
                saved = None
            _update_run(config_path,key,run_id,spotify_saved=saved)
        # Capture can involve slow network I/O; don't dispatch a HA write
        # after the run has been acknowledged or the timer removed/disabled.
        if _current_run(config_path,key,run_id).get('status') != 'firing':
            continue
        registry = badgeware.load(config_path)
        if key not in badgeware.entries(registry) or device(registry,key).get('timer_enabled') is not True:
            _update_run(config_path,key,run_id,status='cancelled',result='Timer deaktiviert')
            continue
        error = ''
        try:
            if send is not None: send(action)
            else:
                from curnt.web_setup import read_private
                _service_action(read_private(),action)
        except Exception:
            error='HA-Aktion fehlgeschlagen'
        with _FILE_LOCK:
            runs = _read(path); item = runs.get(key) or {}
            if item.get('run_id') == run_id and item.get('status') == 'firing':
                alarm = item.get('alarm') or {}
                item['status'] = 'alarm' if alarm.get('mode') == 'ack' else 'error' if error else 'finished'
                item['result']=error
                if alarm.get('speaker') and alarm.get('tone') != 'none':
                    if item['status'] == 'alarm':item['next_sound_at'] = now
                    elif item['status'] in ('finished','error'):
                        item['audio_dispatch_pending'] = True
                        item['audio_dispatch_at'] = now
                        sound_jobs.append((key,run_id))
                if (alarm.get('light') or {}).get('entity'):
                    item['light_phase'] = 'start'
                    item['light_next_at'] = now
                    item['light_cycles_done'] = 0
                _write(path,runs)
    with _FILE_LOCK:
        runs = _read(path)
        changed = False
        for key,item in runs.items():
            if not isinstance(item,dict):continue
            if item.get('status') == 'alarm' and (item.get('alarm') or {}).get('speaker') and (item.get('alarm') or {}).get('tone') != 'none':
                if float(item.get('next_sound_at',now)) <= now:
                    sound_jobs.append((key,item['run_id']))
                    item['next_sound_at'] = now+int(item['alarm'].get('repeat',10))
                    changed=True
            if item.get('light_phase') in ('start','on','off') and item.get('status') in ('alarm','finished','error') and float(item.get('light_next_at', now+1)) <= now:
                light_jobs.append((key,item['run_id']))
            if item.get('status') in ('finished','error','acknowledged') and item.get('restore_status') == 'pending':
                if float(item.get('restore_at',now+1)) <= now:
                    # Do not mark completed before confirming the actual
                    # speaker state (or a conservative MP3-duration fallback).
                    if item.get('audio_started_at') and item.get('status') in ('finished','error'):
                        restore_jobs.append((key,item['run_id'],'wait_audio'))
                    else:
                        item['restore_status'] = 'reserved'
                        restore_jobs.append((key,item['run_id'],'resume'))
                        changed=True
        if changed:_write(path,runs)
    for key,run_id in sound_jobs:
        try:
            _play_owned_audio(config_path,key,run_id,sound=sound,now=now)
        finally:
            _update_run(config_path,key,run_id,audio_dispatch_pending=False)
    for key,run_id in light_jobs:
        _tick_light(config_path,key,run_id,now=now)
    for key,run_id in stop_jobs:
        _stop_owned_audio(config_path,key,run_id,stop=stop)
    for key,run_id in cleanup_jobs:
        _finish_light(config_path,key,run_id)
    for key,run_id,phase in restore_jobs:
        if phase == 'wait_audio' and not _finish_one_shot_audio(config_path,key,run_id,now=now,playback=playback):
            continue
        _restore_music(config_path,key,run_id,restore=restore)
    return len(ha_jobs)


def start_worker(config_path, is_master):
    """Start once per master process; 2s idle, 250ms near deadline or alarm."""
    global _WORKER
    if _WORKER is not None and _WORKER.is_alive():return
    config_path = Path(config_path)
    def run():
        while True:
            try:
                if is_master():
                    check_due(config_path)
                    doc = _read(_runtime_path(config_path))
                    active = any(isinstance(r,dict) and (r.get('status') in ('running','alarm','firing') or r.get('light_phase') in ('start','on','off')) for r in doc.values())
                    pause = .25 if active else 2.0
                else:pause=5.0
            except Exception:
                LOG.exception('CURNT Timer: Worker-Tick fehlgeschlagen')
                pause=2.0
            time.sleep(pause)
    _WORKER=threading.Thread(target=run,name='curnt-tufty-timer',daemon=True)
    _WORKER.start()


def handle(handler, config_path, method):
    try:
        from curnt.services.tufty_app_status import check
        if method=='GET' and urlsplit(handler.path).path.endswith('/state') and check(Path(config_path),handler.headers.get('Authorization'),'timer'):
            return handler.send_json({'error':'app_not_configured'},409)
        key, setup = _auth(config_path, handler.headers.get('Authorization'))
        route = urlsplit(handler.path).path.rsplit('/',1)[-1]
        if route == 'state' and method == 'GET':
            data=state(config_path,key,setup)
            if handler.headers.get('X-CURNT-Android')=='1' and badgeware.hardware_type(device(badgeware.load(config_path),key))=='android':
                data['shared_runs']=shared_runs(config_path,key,setup)
                from curnt.services.external_timers import snapshot as external_snapshot
                data['external_timers']=external_snapshot(setup.get('external_sources',[]))
            return handler.send_json(data)
        if route == 'command' and method == 'POST':
            size = int(handler.headers.get('Content-Length','0'))
            if not 0 < size <= 1024:raise ValueError('Ungültige Datenlänge')
            body = json.loads(handler.rfile.read(size))
            if isinstance(body,dict) and body.get('shared') is True:
                return handler.send_json(shared_command(config_path,key,body,android_client=handler.headers.get('X-CURNT-Android')=='1' and badgeware.hardware_type(device(badgeware.load(config_path),key))=='android'))
            if isinstance(body,dict) and body.get('command') == 'scan':
                if device(badgeware.load(config_path),key).get('nfc_reader_enabled') is not True:
                    raise PermissionError('NFC-Leser deaktiviert')
                from curnt.services.nfc_tags import observe
                _, uid = observe(config_path, handler.headers.get('Authorization'), body.get('uid'))
                return handler.send_json({'ok':True,'uid':uid})
            if (isinstance(body,dict) and body.get('command') == 'start' and body.get('dock_uid') is not None
                    and body.get('retained_dock') is not True
                    and device(badgeware.load(config_path),key).get('nfc_reader_enabled') is True):
                from curnt.services.nfc_tags import observe
                observe(config_path,handler.headers.get('Authorization'),body['dock_uid'])
            android_dock=None
            if (isinstance(body,dict) and body.get('command')=='start' and body.get('prefer_nfc') is True
                    and handler.headers.get('X-CURNT-Android')=='1'):
                from curnt.services.android_nfc import header_uid
                uid=header_uid(handler.headers)
                if uid:android_dock=(uid,handler.headers.get('X-CURNT-Room',''))
            return handler.send_json(command(config_path,key,setup,body,android_dock=android_dock,android_client=handler.headers.get('X-CURNT-Android')=='1'))

        return handler.send_json({'error':'not_found'},404)
    except PermissionError:
        return handler.send_json({'error':'unauthorized'},403)
    except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
        return handler.send_json({'error':str(exc)},400)
