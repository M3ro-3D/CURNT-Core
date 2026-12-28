"""Read-only local Connect inventory and explicit on-demand activation.

Only account-scoped, previously observed devices with a freshly verified
native physical identity are eligible. Web API credentials never go to LAN.
A separate explicitly authorized streaming-only grant enables the local login.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import logging
import re
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit, urlencode

from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_direct as direct
from curnt.services.tufty_timer_audio import _lan_ip, _safe_open

LOG = logging.getLogger(__name__)
TYPE = '_spotify-connect._tcp.local.'
HISTORY = 'spotify_connect_devices.json'
DAILY = 'spotify_connect_daily.json'
MAX_ROWS = 48
MAX_AGE = 30 * 86400
MISSING = 'Spotify single-room device unavailable'
PROBE_TIMEOUT = 1.5


def _read(path):
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _string(value, size=256):
    return value if isinstance(value, str) and 0 < len(value) <= size and value.strip() == value and all(ord(c) >= 32 for c in value) else ''


def _current_auth(music):
    path = Path(music.token_path)
    auth = direct.credentials(path)
    ident = getattr(music, 'authorization_id', None)
    if not ident or auth.get('authorization_id') != ident or not auth.get('refresh_token'):
        raise ValueError('Spotify authorization changed')
    return auth


def _cloud_rows(rows):
    # Include restricted/missing-ID entries to reject ambiguous names rather
    # than mistakenly using a remembered ID for such a name.
    return [{'name': _string(row.get('name')), 'id': _string(row.get('id')),
             'restricted': bool(row.get('is_restricted'))}
            for row in rows if isinstance(row, dict) and _string(row.get('name'))]


def remember(music, rows, *, now=None):
    """Persist observations only when changed or on a new day; no extra API call."""
    now = time.time() if now is None else now
    if not isinstance(rows, list) or len(rows) > 256:
        return
    path = Path(music.token_path).parent / HISTORY
    with direct.token_lock(path):
        auth = _current_auth(music)
        old = _read(path)
        if old.get('authorization_id') != auth['authorization_id']:
            old = {}
        stamp = int(now // 86400) * 86400
        known = {name: row for name, row in old.get('known', {}).items()
                 if isinstance(row, dict) and type(row.get('seen')) is int
                 and 0 <= now - row['seen'] <= MAX_AGE}
        available = _cloud_rows(rows)
        by_name = {}
        for row in available:
            by_name.setdefault(row['name'], []).append(row)
        for name, matches in by_name.items():
            row = matches[0]
            if len(matches) != 1 or row['restricted'] or not row['id'] or sum(x['id'] == row['id'] for x in available) != 1:
                known.pop(name, None)
                continue
            # A renamed device invalidates its old association.
            known = {n: v for n, v in known.items() if n == name or v.get('id') != row['id']}
            known[name] = {'id': row['id'], 'seen': stamp}
        known = dict(sorted(known.items(), key=lambda x: x[1]['seen'], reverse=True)[:256])
        doc = {'authorization_id': auth['authorization_id'], 'known': known,
               'available': sorted(available, key=lambda x: (x['name'], x['id'], x['restricted'])),
               'observed_day': stamp}
        if old != doc:
            atomic_write_json(path, doc, mode=0o600)


def known_id(music, target, *, now=None):
    auth = _current_auth(music)
    now = time.time() if now is None else now
    doc = _read(Path(music.token_path).parent / HISTORY)
    if doc.get('authorization_id') != auth['authorization_id']:
        return ''
    row = doc.get('known', {}).get(target, {})
    if not isinstance(row, dict) or type(row.get('seen')) is not int or not 0 <= now - row['seen'] <= MAX_AGE:
        return ''
    return _string(row.get('id'))


def endpoint(ip, port, path):
    ip = _lan_ip(ip)
    # Only the advertised path, never a URL, query, credentials or redirect.
    if (type(port) is not int or not 1 <= port <= 65535
            or not _string(path) or not path.startswith('/') or path.startswith('//')
            or any(c in path for c in '?#\\') or any(c.isspace() for c in path)
            or any(p in ('.', '..') for p in path.split('/'))):
        raise ValueError('Invalid Spotify Connect endpoint')
    return f'http://{ip}:{port}{path}'


def get_info(row):
    url = endpoint(row['ip'], row['port'], row['path'])
    raw = _safe_open(url + '?' + urlencode({'action': 'getInfo'}), timeout=PROBE_TIMEOUT)
    if len(raw) > 128*1024:
        raise ValueError('Spotify Connect response too large')
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('status') not in (101, '101'):
        raise ValueError('Spotify Connect getInfo not confirmed')
    name, ident = _string(data.get('remoteName')), _string(data.get('deviceID'))
    if not name or not ident:
        raise ValueError('Spotify Connect identity missing')
    return {**row, 'name': name, 'id': ident,
            'brand': _string(data.get('brandDisplayName')), 'model': _string(data.get('modelDisplayName')),
            'token_type': _string(data.get('tokenType', data.get('supportedTokenType'))),
            'scope': _string(data.get('scope')), 'client_id': _string(data.get('clientID')),
            'group_status': _string(data.get('groupStatus')), 'version': _string(data.get('version')),
            # Keep account identity only in memory for a live recovery check.
            'active_user': _string(data.get('activeUser'))}


def discover(*, timeout=1.5, ip=None):
    """Bounded mDNS discovery; no login, no write, no credentials."""
    from zeroconf import Zeroconf, ServiceBrowser, IPVersion
    found = set()
    lock = threading.Lock()
    class Listener:
        def add_service(self, z, typ, name):
            with lock:
                if len(found) < MAX_ROWS:
                    found.add(name)
        update_service = add_service
        def remove_service(self, z, typ, name):
            with lock:
                found.discard(name)
    z = Zeroconf(ip_version=IPVersion.V4Only)
    browser = None
    try:
        browser = ServiceBrowser(z, TYPE, Listener())
        time.sleep(timeout)
        with lock:
            names = list(found)
        def resolve(name):
            try:
                info = z.get_service_info(TYPE, name, timeout=750)
                if info is None:
                    return []
                props = {k.decode().lower(): v.decode() for k, v in info.properties.items()
                         if isinstance(k, bytes) and isinstance(v, bytes)}
                if props.get('ssl', '').lower() in ('1', 'true') or props.get('scheme') == 'https':
                    return []
                rows = []
                for address in info.parsed_addresses():
                    try:
                        address = _lan_ip(address)
                        if ip and ip != address:
                            continue
                        row = {'ip': address, 'port': info.port, 'path': props.get('cpath')}
                        rows.append(get_info(row))
                    except (OSError, ValueError, KeyError, TypeError):
                        continue
                return rows
            except (OSError, ValueError, TypeError):
                return []
        with ThreadPoolExecutor(max_workers=12) as pool:
            result = [row for rows in pool.map(resolve, names) for row in rows]
        return list({(r['ip'], r['port'], r['path']): r for r in result}.values())
    finally:
        try:
            if browser is not None:
                browser.cancel()
        finally:
            z.close()


def service_day(now):
    # Host local timezone, once per local morning at 06:00, catch up after boot.
    return (datetime.fromtimestamp(now) - timedelta(hours=6)).date().isoformat()


def daily_tick(private_dir, *, now=None):
    """Called from the existing master discovery worker; no Player writes."""
    from curnt.services import spotify_profiles
    from curnt.services.tufty_music_api import TuftySpotifyProvider
    base = Path(private_dir)
    now = time.time() if now is None else now
    path = base / DAILY
    day = service_day(now)
    old = _read(path)
    accounts = []
    for slot in spotify_profiles.SLOTS:
        p = spotify_profiles.token_path(slot, base)
        auth = direct.credentials(p)
        if auth.get('authorization_id') and auth.get('refresh_token') and auth.get('client_id'):
            accounts.append((slot, p, auth['authorization_id']))
    if not accounts:
        return False
    scope = {slot: ident for slot, _, ident in accounts}
    if old.get('day') == day and old.get('authorizations') == scope:
        return False
    # Record the attempt before doing network I/O; no 30-second retry loop
    # after a network failure or rate limit.
    with direct.token_lock(path):
        old = _read(path)
        if old.get('day') == day and old.get('authorizations') == scope:
            return False
        report = {'day': day, 'attempted_at': now, 'authorizations': scope, 'local': [], 'accounts': {}}
        atomic_write_json(path, report, mode=0o600)
        try:
            report['local'] = [{k: v for k, v in row.items() if k not in ('active_user','client_id','scope','group_status','version')} for row in discover()]
            report['local_status'] = 'ok'
        except Exception as exc:
            report['local_status'] = type(exc).__name__
        for slot, p, ident in accounts:
            try:
                music = TuftySpotifyProvider(token_path=p)
                if music.authorization_id != ident:
                    continue
                rows = music._devices()
                report['accounts'][slot] = {'status': 'ok', 'available': _cloud_rows(rows)}
                # Daily inventory becomes available to the poller without
                # another device-list call; normal poll samples remain live.
                report['accounts'][slot]['refreshed_at'] = time.time()
            except Exception as exc:
                report['accounts'][slot] = {'status': 'failed', 'reason': type(exc).__name__,
                                            'http': getattr(exc, 'code', None)}
        atomic_write_json(path, report, mode=0o600)
    LOG.info('Spotify Connect daily inventory: local=%s devices=%s accounts=%s',
             report.get('local_status'), len(report['local']),
             {slot: row['status'] for slot, row in report['accounts'].items()})
    return True


def daily_sources(private_dir, authorization_id, *, after=0):
    """Return a recent new successful daily inventory, scoped by auth ID."""
    from curnt.services import spotify_profiles
    private_dir = Path(private_dir)
    slot = spotify_profiles.SECOND if private_dir.name == 'second' and private_dir.parent.name == 'spotify-accounts' else spotify_profiles.DEFAULT
    base = private_dir.parent.parent if slot == spotify_profiles.SECOND else private_dir
    report = _read(base / DAILY)
    if report.get('authorizations', {}).get(slot) != authorization_id:
        return None
    row = report.get('accounts', {}).get(slot, {})
    at = row.get('refreshed_at', 0)
    if row.get('status') != 'ok' or not isinstance(at, (int, float)) or not after < at <= time.time() or time.time()-at > 86400:
        return None
    return at, sorted({x['name'] for x in row['available'] if not x['restricted']})


def _local_for_target(base, target, ip):
    # Fast path: re-probe only yesterday/today's exact endpoint, never trust
    # its cached identity. If it moved, run one fresh mDNS discovery instead.
    cached = _read(Path(base) / DAILY).get('local', [])
    rows = []
    for row in cached:
        if row.get('name') == target and row.get('ip') == ip:
            try:
                rows.append(get_info({k: row[k] for k in ('ip', 'port', 'path')}))
            except (OSError, KeyError, TypeError, ValueError):
                pass
    if not rows or not any(r.get('name') == target for r in rows):
        rows = discover(ip=ip)
    # Names are not identities. The caller also checks physical IP and
    # the account's previously observed cloud ID against the fresh local ID.
    matches = [r for r in rows if r.get('name') == target and r.get('ip') == ip]
    if len(matches) != 1:
        return None
    return matches[0]


def _matching_cloud(music, target, ident):
    response=music._api('/me/player/devices')
    if not isinstance(response,dict) or not isinstance(response.get('devices'),list):
        raise ValueError(MISSING + ': ungültige Spotify-Geräteliste')
    rows=response['devices']
    # Preserve the normal account-scoped observations, including ambiguity.
    remember(music,rows)
    matches=[r for r in rows if isinstance(r,dict) and (r.get('name')==target or r.get('id')==ident)]
    if not matches:
        return False
    if len(matches) != 1 or matches[0].get('name') != target or matches[0].get('id') != ident or matches[0].get('is_restricted'):
        raise ValueError(MISSING + ': Spotify-Geräteidentität nicht eindeutig')
    return True


def _idle_account(music):
    # The simplified UI sample treats an ad/no title as not playing. Use the
    # actual Spotify playback flag for mutation decisions instead.
    state = music._api('/me/player')
    if not isinstance(state, dict) or (state and state.get('is_playing') is not False):
        raise ValueError(MISSING + ': andere oder unbekannte Spotify-Wiedergabe')
    return ((state.get('device') or {}).get('id'), (state.get('item') or {}).get('id'))


def _physical_key(snapshot):
    if snapshot['mode'].lower() != 'singleroom' or snapshot['zones']:
        raise ValueError(MISSING + ': Raumfeld-Gruppenstatus')
    return tuple(sorted((r['name'], r['udn'], tuple(sorted(r.get('renderers', []))))
                        for r in snapshot['unassigned']))


def _local_idle(snapshot, target, inventory, resolver):
    from curnt.services import raumfeld_live as live
    # Match the target AND every locally active Connect session against actual
    # transport, including paused sessions (the active flag is not playback).
    rooms={r['name']:r for r in live.active_rooms(snapshot)}
    rooms[target]=live._room_rows(snapshot)[target]
    pairs=[]
    for room in rooms.values():
        ids=room.get('renderers', [])
        if len(ids)!=1 or not live._UUID.fullmatch(ids[0]) or ids[0].lower() not in inventory:
            raise ValueError(MISSING + ': lokaler Wiedergabestatus unbekannt')
        uid=ids[0].lower()
        pairs.append((inventory[uid],uid))
    with ThreadPoolExecutor(max_workers=min(4,len(pairs))) as pool:
        statuses=list(pool.map(lambda p:resolver.read(*p),pairs))
    if any(status not in live._IDLE for status in statuses):
        raise ValueError(MISSING + ': laufende oder unbekannte native Wiedergabe')


def _login_fields(local, token, user):
    if (local.get('token_type') != 'accesstoken' or local.get('scope') != 'streaming'
            or local.get('group_status') != 'NONE'
            or local.get('brand','').casefold() not in ('raumfeld','teufel')):
        raise ValueError(MISSING + ': lokaler Connect-Login nicht unterstützt')
    key=local.get('client_id')
    version=local.get('version') or '2.10.0'
    if (not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',key)
            or not isinstance(version,str) or len(version)>32
            or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',version)):
        raise ValueError(MISSING + ': lokaler Connect-Login nicht eindeutig')
    return {'action':'addUser','version':version,'tokenType':'accesstoken',
            'clientKey':key,'loginId':user,'userName':user,'blob':token}


def _add_user(local, token, user):
    url=endpoint(local['ip'],local['port'],local['path'])
    body=urlencode(_login_fields(local,token,user)).encode('ascii')
    # No redirect, proxy, response body logging or second login attempt.
    try:
        raw=_safe_open(url,data=body,headers={'Content-Type':'application/x-www-form-urlencoded'},timeout=5)
        result=json.loads(raw)
    except (OSError,ValueError,TypeError):
        raise ValueError(MISSING + ': lokale Anmeldung nicht bestätigt') from None
    if not isinstance(result,dict) or result.get('status') not in (101,'101') or result.get('spotifyError') not in (0,'0'):
        raise ValueError(MISSING + ': lokale Anmeldung abgelehnt')


def recover(path, music, target, client, resolver, snapshot, state):
    """One local streaming-only login after an explicit playback request.
    Never transfer stale player context, mutate groups, or guess device IDs.
    """
    from curnt.services import raumfeld_live as live
    from curnt.services import spotify_connect_grant as grant
    if not isinstance(music,direct.SpotifyDirect) or state.get('playing'):
        raise ValueError(MISSING + ': andere Spotify-Wiedergabe aktiv')
    # Registration lock also serializes local logins across account slots and
    # web/master processes, including grant removal and reauthorization.
    with direct.token_lock(Path(path)/'spotify-account-registration'):
        finish_by=time.monotonic()+45
        auth=_current_auth(music)
        topology=_physical_key(snapshot)
        ident=known_id(music,target)
        room=live._room_rows(snapshot).get(target)
        renderers=room.get('renderers',[]) if room else []
        if not ident or len(renderers)!=1 or not live._UUID.fullmatch(renderers[0]):
            raise ValueError(MISSING + ': gespeicherte Spotify-/Raumfeld-Identität fehlt')
        uid=renderers[0].lower()
        account=auth.get('spotify_identity') or {}
        def local_check():
            fresh=client.snapshot()
            if _physical_key(fresh)!=topology:
                raise ValueError(MISSING + ': Raumfeld-Topologie geändert')
            inventory=resolver.inventory(client,force=True)
            try:
                ip=_lan_ip(urlsplit(inventory[uid]).hostname)
                local=_local_for_target(path,target,ip)
            except (OSError,ValueError,ImportError,RuntimeError,KeyError,TypeError,AttributeError):
                local=None
            if (not local or local.get('id')!=ident or local.get('name')!=target
                    or local.get('ip')!=ip):
                raise ValueError(MISSING + ': Lautsprecheradresse nicht bestätigt')
            if local.get('active_user') and local['active_user'] not in (account.get('id'),account.get('account_id')):
                raise ValueError(MISSING + ': anderes Spotify-Konto am Lautsprecher')
            _local_idle(fresh,target,inventory,resolver)
            return local
        before=_idle_account(music)
        local=local_check()
        if _matching_cloud(music,target,ident):
            if _idle_account(music)!=before:
                raise ValueError(MISSING + ': Wiedergabe geändert')
            return ident
        if not grant.enabled(music.token_path):
            raise ValueError(MISSING + ': Lautsprecher-Aktivierung unter Integrationen → Spotify-Konten freigeben')
        _login_fields(local,'','')  # Validate advertised format before refresh.
        token,user,deadline=grant.streaming_access(music)
        fresh=local_check()
        if any(fresh.get(k)!=local.get(k) for k in ('ip','port','path','id','client_id')):
            raise ValueError(MISSING + ': Lautsprecher während Anmeldung geändert')
        if _idle_account(music)!=before or _current_auth(music)['authorization_id']!=auth['authorization_id']:
            raise ValueError(MISSING + ': Wiedergabe oder Spotify-Konto geändert')
        visible=_matching_cloud(music,target,ident)
        if _idle_account(music)!=before:
            raise ValueError(MISSING + ': Wiedergabe geändert')
        if visible:
            return ident
        if time.monotonic()>=finish_by:
            raise ValueError(MISSING + ': Aktivierungszeit überschritten')
        if time.monotonic()+15>=deadline:
            raise ValueError(MISSING + ': Streaming-Token abgelaufen')
        _add_user(fresh,token,user)
        del token
        # The getInfo status only acknowledges the HTTP login. Success means
        # the same exact ID is actually advertised in this account's Web API.
        for delay in (2,8,15):
            if time.monotonic()+delay>=finish_by:break
            time.sleep(delay)
            if _matching_cloud(music,target,ident):
                _idle_account(music)
                after=client.snapshot()
                if _physical_key(after)!=topology or _current_auth(music)['authorization_id']!=auth['authorization_id']:
                    raise ValueError(MISSING + ': Raum oder Konto nach Anmeldung geändert')
                _local_idle(after,target,resolver.inventory(client,force=True),resolver)
                if time.monotonic()>=finish_by:
                    raise ValueError(MISSING + ': Aktivierungszeit überschritten')
                LOG.info('Spotify Connect recovery: %s reactivated',target)
                return ident
        raise ValueError(MISSING + ': Reaktivierung nicht bestätigt; kein erneuter Anmeldeversuch')
