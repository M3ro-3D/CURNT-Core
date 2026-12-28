"""Read-only activity snapshot. Unknown or active sources prevent sleep.

The Tufty alone tracks elapsed inactivity. Disabled devices do no provider work.
"""
import hmac
import time
from curnt.services import badgeware


def authorized(doc, header):
    for key, item in badgeware.entries(doc).items():
        if hmac.compare_digest(str(header or ''), 'Bearer '+item['token']):
            return key, item
    return None, None


def setting_for_header(path, header):
    try:
        doc = badgeware.load(path)
        key, _ = authorized(doc, header)
        return badgeware.deep_sleep_minutes(doc, key) if key else 0
    except (OSError, ValueError, TypeError):
        return 0


def visual_theme_for_header(path,header):
    # No extra device requests. The already-authenticated state response
    # supplies the explicit profile selection, including removal as null.
    try:
        from curnt.services.theme_extensions import load,tufty_spec,velvet_led
        doc=badgeware.load(path);key,item=authorized(doc,header)
        if key is None or badgeware.hardware_type(item)!='tufty':return None
        theme=load(path.parent)
        return tufty_spec(badgeware.tufty_theme(doc,key,theme),theme,velvet_led(path.parent))
    except (OSError,ValueError,TypeError):
        return None


def music_idle(doc, header, private):
    from curnt.services.tufty_music_api import authenticated_config, bridge, native_state, selected_room, radio_rooms, SETTINGS
    cfg = authenticated_config(header, doc)
    if cfg is None:
        return True  # Music Remote is not enabled for this device.
    if cfg.get('provider')=='music_assistant':
        from curnt.services.tufty_music_api import get_state
        if not selected_room(cfg):return False
        s=get_state(cfg,private)
        return s.get('playing') is False and s.get('ha_state') in ('idle','paused')
    target=selected_room(cfg)
    if target and target in radio_rooms(cfg):
        from pathlib import Path
        from curnt.services.raumfeld_radio import state,sampled
        if not sampled(Path(SETTINGS).parent,target):return False
        radio=state(Path(SETTINGS).parent,target)
        if radio and (radio.get('playing') or radio.get('ha_state')=='buffering'):return False
    if cfg.get('provider')=='radio_browser':
        from curnt.services.raumfeld_radio import sampled,state
        from pathlib import Path
        targets=[target] if target else radio_rooms(cfg)
        return bool(targets) and all(sampled(Path(SETTINGS).parent,r) and not ((state(Path(SETTINGS).parent,r) or {}).get('playing') or (state(Path(SETTINGS).parent,r) or {}).get('ha_state')=='buffering') for r in targets)
    s = native_state() if cfg.get('provider') == 'spotify_direct' else bridge(cfg, private).state()
    return s.get('playing') is False and s.get('ha_state') in ('idle','off','standby','paused')


def timer_idle(path, key):
    from curnt.services import tufty_timer as t
    with t._FILE_LOCK:
        run = t._read(t._runtime_path(path)).get(key) or {}
    return (run.get('status','idle') in ('idle','done','completed','cancelled','acknowledged','stopped','finished','error','missed')
            and run.get('light_phase') not in ('start','on','off')
            and run.get('restore_status') not in ('pending','reserved')
            and not (run.get('audio_dispatch_pending') and time.time() < float(run.get('audio_dispatch_at',0))+120)
            and time.time() >= float(run.get('audio_power_until') or 0))


def timer_activity_marker(path, key):
    from curnt.services import tufty_timer as t
    with t._FILE_LOCK:
        run = t._read(t._runtime_path(path)).get(key) or {}
    return [run.get(k) for k in ('run_id','status','light_phase','restore_status','audio_dispatch_pending','audio_power_until')]


def print_idle(path, header, private, cfg):
    if cfg.get('print_enabled') is not True:
        return True
    from curnt.services.tufty_print_api import authenticate, state
    from curnt.services.prusalink import PrusaLink, IDLE
    from curnt.services.tufty_print_ha import HAClient
    printers = authenticate(path, header)[3]
    if not printers:
        return False
    for p in printers.values():
        client = HAClient(p, private) if p.get('provider') == 'home_assistant' else PrusaLink(p)
        # Read live state, not the camera or preview, and never issue a command.
        s = client.state() if p.get('provider')=='home_assistant' else state(client,p,fresh=True)
        if s.get('state') not in IDLE or (s.get('job_id') is not None and s.get('state') not in ('FINISHED','STOPPED')):
            return False
    return True


def snapshot(path, header, private, app=None):
    doc = badgeware.load(path)
    key, item = authorized(doc, header)
    if key is None:
        raise PermissionError('unauthorized')
    minutes = badgeware.deep_sleep_minutes(doc, key)
    if not minutes:
        return {'deep_sleep_minutes':0, 'idle':False}
    cfg = doc if key == 'legacy' else item
    try:
        # Old clients and unrecognized app IDs retain the conservative rule.
        check_print = app not in ('music', 'room', 'timer')
        marker = timer_activity_marker(path,key)
        idle = (music_idle(doc, header, private) and timer_idle(path, key)
                and (not check_print or print_idle(path, header, private, cfg)))
        latest_marker = timer_activity_marker(path,key)
        idle = idle and latest_marker == marker and timer_idle(path,key)
        marker = latest_marker
    except Exception:
        idle = False
        marker = None
    # Re-read config: disabling or changing the duration during a slow check
    # must not authorize sleep using the old settings.
    current = setting_for_header(path, header)
    return {'deep_sleep_minutes':current, 'idle':bool(idle and current == minutes), 'timer_activity':marker}


def handle(handler, path, private):
    try:
        data=snapshot(path, handler.headers.get('Authorization'), private, handler.headers.get('X-CURNT-App'))
        version=handler.headers.get('X-CURNT-Version')
        if version:
            from curnt.services.badgeware_update import record_version
            try:record_version(path,handler.headers.get('Authorization'),version)
            except (ValueError,OSError):pass
        handler.send_json(data)
    except PermissionError:
        handler.send_json({'error':'unauthorized'},401)
    except Exception:
        handler.send_json({'error':'unavailable'},503)
