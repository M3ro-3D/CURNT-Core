"""Read-only activity snapshot. Unknown or active sources prevent sleep.

The Tufty alone tracks elapsed inactivity. Disabled devices do no provider work.
"""
import hmac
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


def music_idle(doc, header, private):
    from curnt.services.tufty_music_api import authenticated_config, bridge, native_state
    cfg = authenticated_config(header, doc)
    if cfg is None:
        return True  # Music Remote is not enabled for this device.
    s = native_state() if cfg.get('provider') == 'spotify_direct' else bridge(cfg, private).state()
    return s.get('playing') is False and s.get('ha_state') in ('idle','off','standby','paused')


def timer_idle(path, key):
    from curnt.services import tufty_timer as t
    with t._FILE_LOCK:
        run = t._read(t._runtime_path(path)).get(key) or {}
    return (run.get('status','idle') in ('idle','done','completed','cancelled','acknowledged','stopped','finished','error','missed')
            and run.get('light_phase') not in ('start','on','off')
            and run.get('restore_status') not in ('pending','reserved'))


def print_idle(path, header, private, cfg):
    if cfg.get('print_enabled') is not True:
        return True
    from curnt.services.tufty_print_api import authenticate
    from curnt.services.prusalink import PrusaLink, IDLE
    from curnt.services.tufty_print_ha import HAClient
    printers = authenticate(path, header)[3]
    if not printers:
        return False
    for p in printers.values():
        client = HAClient(p, private) if p.get('provider') == 'home_assistant' else PrusaLink(p)
        # Read live state, not the camera or preview, and never issue a command.
        s = client.state()
        if s.get('state') not in IDLE or (s.get('job_id') is not None and s.get('state') not in ('FINISHED','STOPPED')):
            return False
    return True


def snapshot(path, header, private):
    doc = badgeware.load(path)
    key, item = authorized(doc, header)
    if key is None:
        raise PermissionError('unauthorized')
    minutes = badgeware.deep_sleep_minutes(doc, key)
    if not minutes:
        return {'deep_sleep_minutes':0, 'idle':False}
    cfg = doc if key == 'legacy' else item
    try:
        idle = music_idle(doc, header, private) and timer_idle(path, key) and print_idle(path, header, private, cfg)
    except Exception:
        idle = False
    # Re-read config: disabling or changing the duration during a slow check
    # must not authorize sleep using the old settings.
    current = setting_for_header(path, header)
    return {'deep_sleep_minutes':current, 'idle':bool(idle and current == minutes)}


def handle(handler, path, private):
    try:
        handler.send_json(snapshot(path, handler.headers.get('Authorization'), private))
    except PermissionError:
        handler.send_json({'error':'unauthorized'},401)
    except Exception:
        handler.send_json({'error':'unavailable'},503)
