"""Explicit, account-bound listening series and sleep controls.

Persistent series catalogue/progress; transient, exact-device playback jobs.
All observations use the existing Spotify polling sample. No auto-start.
"""
import json
import logging
import re
import threading
from collections import OrderedDict
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_bookmarks as bookmarks, spotify_direct as direct
from curnt.services.tufty_library import uri_valid

LOG = logging.getLogger(__name__)
MAX_SERIES = 30
END_WINDOW = 2500  # milliseconds; Spotify has no atomic stop-at-end operation
SERIES_END_WINDOW = 12000  # cover the normal 10 s polling cadence + bounded jitter
# The last observed chapter must still be the known final chapter and
# the timestamp must imply its end has elapsed. No blind completion.
END_CONFIRM_DELAY = 1.5
START_GRACE = 25
MAX_GAP = 20


def _read(path):
    try:
        row = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(row, dict):
        raise ValueError('Ungültiger Hörfortschritt')
    return row


def library_path(p):
    return Path(p.token_path).parent / 'spotify_series.json'


def runtime_path(p):
    from curnt.services.spotify_runtime import runtime_dir
    return runtime_dir(Path(p.token_path).parent) / 'spotify_listening.json'


def settings_path(token_path):
    return Path(token_path).parent / 'spotify_series_settings.json'


def enabled(token_path):
    # Existing installations retain the feature until explicitly disabled.
    return _read(settings_path(token_path)).get('enabled', True) is not False


def set_enabled(token_path, value):
    if type(value) is not bool:
        raise ValueError('Hörspiel-Serien: ungültige Einstellung')
    from curnt.services.spotify_runtime import runtime_dir
    runtime = runtime_dir(Path(token_path).parent) / 'spotify_listening.json'
    with direct.token_lock(runtime):
        atomic_write_json(settings_path(token_path), {'enabled': value}, mode=0o600)
        if not value:
            doc = _read(runtime)
            if 'run' in doc or 'paused_run' in doc:
                doc.pop('run',None)
                doc.pop('paused_run',None)
                atomic_write_json(runtime, doc, mode=0o600)


def require_enabled(token_path):
    if not enabled(token_path):
        raise ValueError('Hörspiel-Serien sind für dieses Spotify-Konto deaktiviert')


def library(p):
    doc = _read(library_path(p))
    return doc.get('series', {}) if doc.get('owner') == bookmarks.owner(p) else {}


def save_library(p, rows):
    path = library_path(p)
    old = _read(path)
    owner = bookmarks.owner(p)
    if old.get('owner') and old['owner'] != owner:
        import hashlib
        archive = path.with_name('spotify_series.archived-' + hashlib.sha256(str(old['owner']).encode()).hexdigest() + '.json')
        if not archive.exists():
            atomic_write_json(archive, old, mode=0o600)
    atomic_write_json(path, {'owner': owner, 'series': rows}, mode=0o600)


def jobs(p):
    doc = _read(runtime_path(p))
    return doc if doc.get('authorization_id') == bookmarks.identity(p) else {}


def save_jobs(p, doc):
    atomic_write_json(runtime_path(p), {**doc, 'authorization_id': bookmarks.identity(p)}, mode=0o600)


def active(private_dir):
    """Only enable second-account background samples while explicit work exists."""
    from curnt.services.spotify_runtime import runtime_dir
    try:
        doc = _read(runtime_dir(private_dir) / 'spotify_listening.json')
        auth = direct.credentials(Path(private_dir) / 'spotify_direct_tokens.json')
        if doc.get('authorization_id')!=auth.get('authorization_id'):return False
        resume=False
        if doc.get('paused_run'):
            mark=_read(runtime_dir(private_dir)/'spotify_listening_intent.json')
            resume=(mark.get('authorization_id')==auth.get('authorization_id')
                    and mark.get('action')=='/me/player/play'
                    and mark.get('at',0)>=doc['paused_run']['paused_at']
                    and 0<=time.time()-mark['at']<=START_GRACE)
        return bool((enabled(Path(private_dir)/'spotify_direct_tokens.json') and (doc.get('run') or resume))
                    or (doc.get('sleep') or {}).get('status') in ('running','pausing'))
    except (OSError, ValueError):
        return False


def album_tracks(p, album):
    if not uri_valid(album, 'album'):
        raise ValueError('Spotify-Album auswählen')
    rows = []; offset=0
    for page in range(20):
        data = p._api('/albums/' + album.split(':')[-1] + '/tracks?' + urlencode({'limit': 50, 'offset': offset}))
        if not isinstance(data, dict) or not isinstance(data.get('items'), list):
            raise ValueError('Kapitel konnten nicht bestätigt werden')
        for t in data['items']:
            if not isinstance(t, dict) or not uri_valid(t.get('uri'), 'track') or t.get('is_playable') is False or t.get('is_local') or not bookmarks.chapter_order(t) or type(t.get('duration_ms')) is not int or t['duration_ms'] <= 0:
                raise ValueError('Album enthält nicht eindeutig verfügbare Kapitel')
            rows.append({'uri': t['uri'], 'order': bookmarks.chapter_order(t), 'duration_ms': t['duration_ms']})
        if type(data.get('offset')) is int and data['offset']!=offset:raise ValueError('Unvollständige Kapitelseite')
        offset+=len(data['items'])
        if not data.get('next'):
            if type(data.get('total')) is int and data['total']!=offset:raise ValueError('Nicht alle Kapitel bestätigt')
            break
        if not data['items']:raise ValueError('Unvollständige Kapitelseite')
    else:
        raise ValueError('Album zu groß für bestätigte Kapitelfolge')
    if not rows or len({x['uri'] for x in rows}) != len(rows) or len({x['order'] for x in rows}) != len(rows):
        raise ValueError('Kapitelreihenfolge nicht eindeutig')
    bookmarks.identity(p)
    return [x['uri'] for x in sorted(rows, key=lambda x: x['order'])]


def _sorted(row):
    return sorted(row['episodes'], key=lambda x: x['number'])


def _public_series(rows):
    return [{'id':r['id'],'name':r['name'],'current':r['current'],'count':len(r['episodes']),'finished':r.get('finished',False),
             'current_episode':next((e for e in r['episodes'] if e['album_uri']==r['current']),None)}
            for r in rows.values()]


def public_series(p):
    with direct.token_lock(runtime_path(p)):
        return _public_series(library(p))


def _recency(value):
    import math
    return value if type(value) in (int,float) and math.isfinite(value) and value > 0 else 0


def series_suggestion(rows, saved_bookmarks=()):
    """One account-scoped suggestion; never start playback or query Spotify."""
    candidates = []
    for row in rows.values():
        episodes = row['episodes']
        ep = next((e for e in episodes if e['album_uri']==row['current']), None)
        if row.get('finished') or not ep or ep.get('completed'):
            continue
        def heard(e):
            return max(_recency(e.get('last_listened_at')), _recency(e.get('completed_at')),
                       _recency((e.get('position') or {}).get('saved_at')))
        last = max((heard(e) for e in episodes), default=0)
        completed = max((e for e in episodes if e.get('completed') and _recency(e.get('completed_at'))),
                        key=lambda e:e['completed_at'], default=None)
        pos = ep.get('position')
        bookmark = next((b for b in saved_bookmarks if b.get('album_uri')==ep['album_uri']), None)
        if bookmark and _recency(bookmark.get('saved_at')) > max(_recency(ep.get('restart_at')), _recency((pos or {}).get('saved_at'))):
            pos = bookmark
        candidates.append(((last, any(e.get('completed') for e in episodes)), {'series_id': row['id'], 'name': row['name'],
            'album_uri':ep['album_uri'], 'episode_name':ep['name'], 'number':ep['number'],
            'resume':bool(pos), 'position':pos,
            'last_completed_album':completed['album_uri'] if completed else None}))
    return max(candidates, key=lambda item:item[0])[1] if candidates else None


def detail(p, series_id):
    with direct.token_lock(runtime_path(p)):
        require_enabled(p.token_path)
        row=library(p).get(series_id)
        if not row:raise ValueError('Reihe nicht gefunden')
        return {**row,'episodes':_sorted(row)}


_PREVIEWS = OrderedDict()
_PREVIEW_LOCK = threading.RLock()


def episode_number(name, artist_name):
    """Suggest only explicitly numbered titles, not arbitrary title digits."""
    text=name.strip()
    if artist_name and text.casefold().startswith(artist_name.casefold()):
        text=text[len(artist_name):].lstrip(' :/–-')
    m=re.match(r'(?:Folge\s+)?0*(\d{1,3})(?=[\s:/.)–-]|$)',text,re.I)
    if not m:
        m=re.search(r'\bFolge\s+0*(\d{1,3})(?=[\s:/.)–-]|$)',text,re.I)
    n=int(m.group(1)) if m else 0
    return n if 1<=n<=999 else None


def artist_preview(cfg,private,artist,ref,api):
    from curnt.services import android_search
    key=android_search.scope(cfg,api)
    item=android_search.resolve(cfg,{'category':'artists','value':artist,'search_ref':ref,'source':key[2]},api)
    if not uri_valid(artist,'artist') or item.get('catalogue_source','spotify_direct')!='spotify_direct':raise ValueError('Spotify-Interpret auswählen')
    p=api.bridge(cfg,private);require_enabled(p.token_path);artist_id=artist.split(':')[-1];name=item['name']
    found={};partial=False;offset=0;started=time.monotonic()
    for _ in range(50):
        page=p._api('/artists/'+artist_id+'/albums?'+urlencode({'include_groups':'album','limit':10,'offset':offset}))
        if not isinstance(page,dict) or not isinstance(page.get('items'),list):raise ValueError('Alben nicht vollständig abrufbar')
        for x in page['items']:
            if not isinstance(x,dict) or not uri_valid(x.get('uri'),'album') or not isinstance(x.get('name'),str) or x.get('is_playable') is False:continue
            if not any(a.get('id')==artist_id or a.get('uri')==artist for a in x.get('artists',[]) if isinstance(a,dict)):continue
            found[x['uri']]={'album_uri':x['uri'],'name':x['name'][:300],'number':episode_number(x['name'],name),'completed':False}
        if not page.get('next'):break
        if not page['items']:raise ValueError('Unvollständige Spotify-Seite')
        offset+=len(page['items'])
        if time.monotonic()-started>65:
            partial=True
            break
    else:partial=True
    counts={}
    for x in found.values():
        n=x['number'];counts[n]=counts.get(n,0)+1
    numbered=sorted((x for x in found.values() if x['number'] is not None and counts[x['number']]==1),key=lambda x:x['number'])
    skipped=len(found)-len(numbered)
    if key!=android_search.scope(cfg,api):raise ValueError('Konfiguration geändert')
    preview_id=secrets.token_urlsafe(24)
    with _PREVIEW_LOCK:
        for k,v in list(_PREVIEWS.items()):
            if time.monotonic()-v[0]>600:_PREVIEWS.pop(k,None)
        _PREVIEWS[preview_id]=(time.monotonic(),key,numbered)
        while len(_PREVIEWS)>16:_PREVIEWS.popitem(last=False)
    return {'preview_id':preview_id,'items':numbered,'skipped':skipped,'partial':partial}


def import_preview(cfg,payload,api,rows,row):
    from curnt.services import android_search
    ref=payload.get('preview_id');mask=payload.get('selection')
    if not isinstance(ref,str) or not isinstance(mask,str) or not mask or any(x not in '01' for x in mask):raise ValueError('Auswahl bestätigen')
    with _PREVIEW_LOCK:entry=_PREVIEWS.get(ref)
    if not entry or time.monotonic()-entry[0]>600 or entry[1]!=android_search.scope(cfg,api) or len(mask)!=len(entry[2]):raise ValueError('Vorschau abgelaufen; erneut suchen')
    selected=[dict(x) for x,flag in zip(entry[2],mask) if flag=='1']
    if not selected:raise ValueError('Mindestens eine Folge auswählen')
    existing={x['number']:x['album_uri'] for x in row['episodes']}
    existing_albums={x['album_uri'] for x in row['episodes']}
    add=[]
    for x in selected:
        if existing.get(x['number'])==x['album_uri']:continue
        if x['number'] in existing or x['album_uri'] in existing_albums:raise ValueError('Folgenummer oder Album bereits anders zugeordnet')
        add.append(x)
    row['episodes'].extend(add)
    return len(add)


def _position(sample):
    return {'album_uri': sample['album_uri'], 'track_uri': sample['track_uri'],
            'position_ms': min(sample['position_ms'], sample['duration_ms']-1),
            'duration_ms': sample['duration_ms'], 'chapter': sample.get('chapter') or '',
            'saved_at': sample['sample_at']}


def _sample(payload):
    value = payload.get('bookmark_sample') or {}
    return value if (type(value.get('position_ms')) is int and type(value.get('duration_ms')) is int
                     and 0 <= value['position_ms'] <= value['duration_ms'] and value['duration_ms'] > 0
                     and type(value.get('sample_at')) in (int,float)) else {}


def _context(payload):
    s = _sample(payload)
    track = s.get('track_uri')
    if uri_valid(track, 'episode'):
        return track
    return s.get('context_uri') or track


def _same(job, payload):
    return bool(payload.get('device_id') == job['device'] and payload.get('source') == job['target'] and
                payload.get('device_id') and _context(payload) == job['context'])


def _clear_series_run(doc, series, album=None):
    for key in ('run','paused_run'):
        run=doc.get(key) or {}
        if run.get('series')==series and (album is None or run.get('context')==album):
            doc.pop(key,None)

def _series_diagnostic(doc, run, reason, now, terminal=None):
    # One bounded decision record; no tokens, device IDs or track lists.
    # Keep it across the next playback start, for diagnosis after the fact.
    last=run.get('last') or {}
    doc['series_diagnostic']={'reason':reason,'at':now,'series':run.get('series'),
        'album':run.get('context'),'last_chapter':last.get('last'),
        'remaining_ms':last.get('remaining'),'terminal':terminal}
    LOG.info('Spotify series decision: %s terminal=%s last_chapter=%s remaining_ms=%s',
             reason,terminal,last.get('last'),last.get('remaining'))

def _stop_series(doc,run,reason,now,terminal=None):
    _series_diagnostic(doc,run,reason,now,terminal)
    doc.pop('run',None)

def _finish_series(p, doc, rows, row, ep):
    run=doc.get('run')
    if run:_series_diagnostic(doc,run,'completed',time.time())
    ep['completed'] = True
    ep['completed_at'] = time.time()
    ep.pop('position', None)
    later = [e for e in _sorted(row) if e['number'] > ep['number']]
    row['current'] = later[0]['album_uri'] if later else None
    row['finished']=not later
    _clear_series_run(doc,row['id'])
    save_library(p, rows)


def playback_intent(token_path, method, path):
    """Persist only explicit timeline-changing writes, never tokens/URI/body.
    Record the intent even if Spotify's reply is ambiguous. A late stop/skip
    requested by CURNT must not be mistaken for natural completion."""
    endpoint=path.split('?',1)[0]
    if (method,endpoint) not in {
        ('PUT','/me/player/play'),('PUT','/me/player/pause'),
        ('PUT','/me/player/seek'),('PUT','/me/player'),
        ('POST','/me/player/next'),('POST','/me/player/previous'),
        ('PUT','/me/player/shuffle'),('PUT','/me/player/repeat'),
    }: return
    from curnt.services.spotify_runtime import runtime_dir
    try:
        auth=direct.credentials(token_path).get('authorization_id')
        if auth:
            atomic_write_json(runtime_dir(Path(token_path).parent)/'spotify_listening_intent.json',
                              {'authorization_id':auth,'at':time.time(),'id':secrets.token_hex(8),'action':endpoint},mode=0o600)
    except (OSError,ValueError,RuntimeError):
        LOG.warning('Spotify listening intent could not be recorded')

def _intent(p):
    try:
        mark=_read(runtime_path(p).with_name('spotify_listening_intent.json'))
        return mark.get('id') if mark.get('authorization_id')==bookmarks.identity(p) else None
    except (OSError,ValueError,RuntimeError): return None

def _terminal_sample(run,payload,sample,good,same_device):
    if payload.get('playing') is not False: return None
    # Spotify Connect can clear both item and active device when an album ends.
    # This is NOT a transport error: state() marks a valid empty player result.
    if (payload.get('context_missing') is True and not sample
            and payload.get('device_id') in (None,'',run['device'])
            and payload.get('source') in (None,'',run['target'])):
        # Some Connect renderers retain the device after the item disappears.
        # This is still a valid empty player sample, not loss of connectivity.
        return 'idle'
    if good and same_device and payload.get('shuffle') in (False,None) and payload.get('repeat') in ('off',None):
        track=sample.get('track_uri')
        if track==run['tracks'][-1] and sample['duration_ms']-sample['position_ms']<=300:return 'finished'
        if track in (run['tracks'][-1],run['tracks'][0]) and sample['position_ms']<=300:return 'reset'
    return None


def _series_observe(p, doc, payload, now):
    run = doc.get('run')
    if not enabled(p.token_path):
        doc.pop('run', None)
        doc.pop('paused_run',None)
        return None
    if not run:
        paused=doc.get('paused_run')
        if not paused:return None
        if not 0<=now-paused['paused_at']<=7*86400:
            doc.pop('paused_run',None)
            return None
        if payload.get('playing') is not True:return None
        sample=_sample(payload)
        doc.pop('paused_run',None)
        if not (_same(paused,payload) and sample.get('album_uri')==paused['context']
                and sample.get('track_uri') in paused['tracks']
                and payload.get('shuffle') is False and payload.get('repeat')=='off'):
            return None
        run={k:paused[k] for k in ('series','context','device','target','tracks')}
        run['started']=now
        doc['run']=run
    rows = library(p)
    row = rows.get(run['series'])
    ep = next((x for x in row['episodes'] if x['album_uri'] == run['context']), None) if row else None
    if not ep or row.get('current') != run['context']:
        _stop_series(doc,run,'series_changed',now)
        return None
    sample = _sample(payload)
    same_device = payload.get('device_id') == run['device'] and payload.get('source') == run['target']
    good = _same(run, payload) and sample.get('album_uri') == run['context'] and sample.get('track_uri') in run['tracks']
    if not run.get('seen') and now < run['started'] + START_GRACE and (not good or payload.get('shuffle') is not False or payload.get('repeat')!='off'):
        return 2
    sleep=doc.get('sleep') or {}
    if (good and sleep.get('status')=='pausing' and sleep.get('mode')=='end' and sleep.get('context')==run['context']
        and sleep.get('device')==run['device'] and _same(sleep,payload) and not payload.get('playing')
        and sample['track_uri']==run['tracks'][-1] and sample['duration_ms']-sample['position_ms']<=END_WINDOW
        and now<=sleep.get('pause_sent',0)+MAX_GAP):
        _finish_series(p,doc,rows,row,ep)
        return None
    previous = run.get('last')
    intent = _intent(p)
    pending = run.get('end_candidate')
    terminal = _terminal_sample(run,payload,sample,good,same_device)
    if pending:
        # Never turn an ambiguous device loss into a completion after a long
        # outage, manual command, another playing item, or a stale restart.
        age=now-pending['at']
        if (terminal and 0<=age<=MAX_GAP and intent==pending.get('intent')
                and terminal in ('idle','reset','finished')):
            if age<END_CONFIRM_DELAY: return max(.5,END_CONFIRM_DELAY-age)
            _finish_series(p,doc,rows,row,ep)
            return None
        run.pop('end_candidate',None)
        if terminal or not good:
            _stop_series(doc,run,'end_confirmation_changed',now,terminal)
            return None
    if previous and previous.get('last') and previous.get('playing'):
        delta = now-previous['at']
        remaining=previous['remaining']
        # Existing jobs without an intent field need a fresh playing sample
        # before any automatic completion after upgrading.
        unchanged='intent' in previous and previous.get('intent')==intent
        natural=0<=remaining<=SERIES_END_WINDOW and remaining/1000<=delta<=MAX_GAP and unchanged
        if natural and terminal=='finished':
            _finish_series(p,doc,rows,row,ep)
            return None
        if natural and terminal in ('idle','reset'):
            run['end_candidate']={'at':now,'intent':intent}
            return END_CONFIRM_DELAY
        if (natural and same_device and payload.get('playing') is True and payload.get('shuffle') is False
                and payload.get('repeat')=='off' and not good and sample
                and _context(payload)!=run['context']):
            _finish_series(p,doc,rows,row,ep)
            return None
    if not good or payload.get('shuffle') is not False or payload.get('repeat') != 'off':
        reason=('different_device' if sample and not same_device else 'unexpected_context' if sample else 'empty_player_unconfirmed') if not good else 'playback_mode_changed'
        _stop_series(doc,run,reason,now,terminal)
        return None
    if terminal=='reset' and previous and previous.get('last') and previous.get('playing'):
        # The Connect playhead may reset after a stop; do not overwrite the
        # actual saved position with a synthetic zero on an uncertain end.
        _stop_series(doc,run,'reset_without_end_evidence',now,terminal)
        return None
    first_playing = not run.get('seen_playing') and payload.get('playing') is True
    if payload.get('playing') is True:run['seen_playing'] = True
    run['seen'] = True
    remaining = sample['duration_ms'] - sample['position_ms']
    last = sample['track_uri'] == run['tracks'][-1]
    pos = _position(sample)
    prev_pos = ep.get('position') or {}
    changed = False
    if (pos['saved_at'] > prev_pos.get('saved_at', 0) and
        (pos['track_uri'] != prev_pos.get('track_uri') or not payload.get('playing') or
         pos['saved_at'] - prev_pos.get('saved_at', 0) >= 30 or (last and remaining <= SERIES_END_WINDOW))):
        ep['position'] = pos
        changed = True
    if payload.get('playing') is True and (first_playing or changed):
        ep['last_listened_at'] = now
        changed = True
    if changed:save_library(p, rows)
    run['last'] = {'at': now, 'remaining': remaining, 'last': last, 'playing': payload.get('playing') is True,'intent':intent}
    if not payload.get('playing'):
        # Keep a bounded, exact-device resume hint, without polling a paused
        # secondary account indefinitely or maintaining end evidence.
        if run.get('seen_playing'):
            doc['paused_run']={k:run[k] for k in ('series','context','device','target','tracks')}
            doc['paused_run']['paused_at']=now
        _stop_series(doc,run,'paused_before_confirmed_end',now,terminal)
        return None
    if last and remaining <= SERIES_END_WINDOW:
        return max(.5, (remaining - 700)/1000) if remaining > END_WINDOW else max(.5, remaining/1000 + .6)
    return None


def _status(job, status, message):
    job.update(status=status, message=message, ended_at=time.time())


def _sleep_observe(p, doc, payload, now):
    job = doc.get('sleep')
    if not job or job['status'] not in ('running','pausing'):
        return None
    if not _same(job, payload):
        _status(job, 'cancelled', 'Wiedergabeziel oder Inhalt gewechselt. Keine weitere Aktion.')
        return None
    sample = _sample(payload)
    if not sample:
        _status(job, 'cancelled', 'Position nicht bestätigt.')
        return None
    if job['status'] == 'pausing':
        if payload.get('playing') is False:
            _status(job, 'finished', 'Wiedergabe angehalten.')
            # Restore only if the paused session and our exact last volume still
            # match; a user volume change is never overwritten.
            if job.get('faded') and payload.get('can_volume') and payload.get('volume') == job.get('last_volume'):
                try:
                    p.command('volume', job['initial_volume'], device_id=job['device'])
                except (OSError, ValueError, RuntimeError):
                    job['message'] += ' Lautstärke nicht wiederhergestellt.'
            return None
        if now > job['pause_sent'] + MAX_GAP:
            _status(job, 'error', 'Pause nicht bestätigt.')
            return None
        return 2
    if not payload.get('playing'):
        _status(job, 'cancelled', 'Wiedergabe bereits pausiert.')
        return None
    if payload.get('can_pause') is False:
        _status(job,'cancelled','Spotify erlaubt keine Pause mehr.')
        return None
    if not 0 <= now - job['last_seen'] <= MAX_GAP:
        _status(job, 'cancelled', 'Wiedergabe war zwischenzeitlich nicht verlässlich erreichbar.')
        return None
    job['last_seen'] = now
    if job['mode'] == 'end':
        if job.get('album') and (payload.get('shuffle') is not False or payload.get('repeat') != 'off'):
            _status(job, 'cancelled', 'Shuffle oder Wiederholung aktiv.')
            return None
        if job.get('album') and sample.get('album_uri') != job['album']:
            _status(job, 'cancelled', 'Album gewechselt.')
            return None
        if sample.get('track_uri') != job['final']:
            return None
        remaining = (sample['duration_ms'] - sample['position_ms']) / 1000
    else:
        remaining = job['deadline'] - now
    cutoff = 2.0 if job['mode'] == 'end' else 0
    if remaining <= cutoff:
        if job['mode']=='end' and remaining < .4:
            _status(job,'error','Folgenende zu spät bestätigt; keine Pause der nächsten Wiedergabe.')
            return None
        if job.get('save') and uri_valid(sample.get('album_uri'), 'album') and sample.get('context_uri') == sample['album_uri']:
            try:
                bookmarks.save_sample(p, sample, auto=None, sync=False)
            except (OSError, ValueError, RuntimeError):
                job['save_error'] = True
        # Persist intent before the single targeted write. No retry after an
        # ambiguous response, not even after a process restart.
        job.update(status='pausing', pause_sent=now, message='Pause wird bestätigt …')
        save_jobs(p, doc)
        try:
            p.command('pause', device_id=job['device'])
        except (OSError, ValueError, RuntimeError):
            _status(job, 'error', 'Pause nicht bestätigt.')
            return None
        return 2
    if job.get('fade') and remaining <= 30 and payload.get('can_volume'):
        current = payload.get('volume')
        if current != job.get('last_volume'):
            job['fade'] = False  # local/manual volume takes precedence
        elif type(current) is int:
            desired = max(0, round(job['initial_volume'] * remaining/30))
            if desired < current and now - job.get('last_fade',0) >= 5:
                # After an uncertain write, never send a competing volume write.
                job.update(last_fade=now, last_volume=desired, faded=True)
                save_jobs(p, doc)
                try:
                    p.command('volume', desired, device_id=job['device'])
                except (OSError, ValueError, RuntimeError):
                    job['fade'] = False
    return max(.5, remaining - cutoff) if remaining <= 10 else None


def observe(p, payload):
    path = runtime_path(p)
    if not path.exists():
        return None
    with direct.token_lock(path):
        doc = jobs(p)
        if not doc:
            return None
        now = time.time()
        before = json.dumps(doc, sort_keys=True)
        a = _series_observe(p, doc, payload, now)
        b = _sleep_observe(p, doc, payload, now)
        if json.dumps(doc, sort_keys=True) != before:
            save_jobs(p, doc)
        return min(v for v in (a, b) if v is not None) if a is not None or b is not None else None


def unavailable(p,reason):
    path=runtime_path(p)
    if not path.exists():return
    with direct.token_lock(path):
        doc=jobs(p)
        if not doc:return
        now=time.time();changed=False
        hard=reason in ('rate_limited','quota_exceeded','authorization_failed','not_authorized')
        run=doc.get('run')
        if run and (hard or run.get('end_candidate') or now-(run.get('last') or {}).get('at',run['started'])>MAX_GAP):
            _stop_series(doc,run,'state_unavailable:'+str(reason),now);changed=True
        if reason in ('authorization_failed','not_authorized') and doc.pop('paused_run',None):changed=True
        job=doc.get('sleep') or {}
        if job.get('status') in ('running','pausing') and (hard or now-job.get('last_seen',0)>MAX_GAP):
            _status(job,'error','Spotify nicht verlässlich erreichbar; keine weitere Wiedergabeaktion.')
            changed=True
        if changed:save_jobs(p,doc)


def state(cfg, p, data, target):
    data['series_supported'] = enabled(p.token_path)
    data['series'] = []
    data['series_suggestion'] = None
    if data['series_supported']:
        with direct.token_lock(runtime_path(p)):
            rows = library(p)
            data['series'] = _public_series(rows)
            data['series_suggestion'] = series_suggestion(rows, data.get('bookmarks') or [])
    doc = jobs(p)
    job = doc.get('sleep') or {}
    if job.get('target') == target:
        data['sleep_timer'] = {k:job[k] for k in ('id','mode','deadline','status','message','save_error') if k in job}
    data['can_sleep_timer'] = (data.get('audio_source') not in ('radio','music_assistant') and
        isinstance(target,str) and bool(target) and data.get('source') == target and ',' not in target and not data.get('actual_source') and data.get('playing') is True and data.get('can_pause') is not False and bool(data.get('device_id')))
    album = uri_valid(data.get('spotify_album_uri'),'album') and data.get('spotify_album_uri')==data.get('spotify_context_uri')
    data['can_sleep_save']=bool(data['can_sleep_timer'] and album)
    data['can_sleep_end']=bool(data['can_sleep_timer'] and (uri_valid(data.get('track_id'),'episode') or
        (album and data.get('shuffle') is False and data.get('repeat')=='off')))


def _validated_target(p, target):
    if ',' in target:
        raise ValueError('Für diese Aktion einen einzelnen Lautsprecher wählen')
    matches = [d for d in p._devices() if d.get('name') == target and d.get('id') and not d.get('is_restricted')]
    if len(matches) != 1:
        raise ValueError('Spotify-Lautsprecher nicht eindeutig erreichbar')
    return matches[0]['id']


def execute(cfg, private, payload, api):
    from curnt.services import mixed_music, android_search, radio_handoff, raumfeld_live, raumfeld_radio, spotify_profiles
    mixed_music.guard_listening_scope(cfg, payload, api)
    if cfg.get('provider') != 'spotify_direct' or cfg.get('hardware') not in ('android','presto'):
        raise ValueError('Native Spotify-Verbindung erforderlich')
    p = api.bridge(cfg, private)
    target = api.selected_room(cfg)
    action = payload['action']
    path = runtime_path(p)
    with direct.token_lock(path):
        if action.startswith('series_'):
            require_enabled(p.token_path)
        doc = jobs(p)
        rows = library(p)
        row = rows.get(payload.get('series_id') or payload.get('value'))
        if action == 'series_create':
            name = payload.get('name')
            if not isinstance(name,str) or not 1 <= len(name.strip()) <= 80:
                raise ValueError('Name der Hörspiel-Serie ungültig')
            if len(rows) >= MAX_SERIES:
                raise ValueError('Maximal 30 Hörspiel-Serien pro Konto')
            key = secrets.token_hex(12)
            rows[key] = {'id':key,'name':name.strip(),'episodes':[],'current':None}
            save_library(p, rows)
        elif action == 'series_import':
            if not row:raise ValueError('Reihe auswählen')
            count=import_preview(cfg,payload,api,rows,row)
            save_library(p,rows)
            return {'accepted':True,'confirmed':True,'imported_count':count}
        elif action == 'series_add':
            if not row:
                raise ValueError('Reihe auswählen')
            number = payload.get('number')
            if type(number) is not int or not 1 <= number <= 9999:
                raise ValueError('Folgenummer ungültig')
            found = android_search.resolve(cfg,payload,api)
            album = found.get('id')
            if found.get('media_type') != 'album' or found.get('catalogue_source','spotify_direct') != 'spotify_direct' or not uri_valid(album,'album'):
                raise ValueError('Spotify-Album auswählen')
            if any(e['number'] == number or e['album_uri'] == album for e in row['episodes']):
                raise ValueError('Folge oder Album bereits vorhanden')
            row['episodes'].append({'album_uri':album,'name':str(found['name'])[:300],'number':number,'completed':False})
            save_library(p, rows)
        elif action in ('series_remove','series_select','series_complete','series_remove_episode','series_play'):
            if not row:
                raise ValueError('Reihe nicht gefunden')
            if action == 'series_remove':
                rows.pop(row['id'])
                _clear_series_run(doc,row['id'])
                save_jobs(p,doc);save_library(p, rows)
            else:
                album = payload.get('album_uri') if action in ('series_select','series_remove_episode') else row['current']
                ep = next((x for x in row['episodes'] if x['album_uri'] == album), None)
                if not ep:
                    raise ValueError('Folge auswählen')
                if action == 'series_select':
                    row['current'] = album
                    row['finished']=False
                    _clear_series_run(doc,row['id'])
                    save_library(p,rows);save_jobs(p,doc)
                elif action == 'series_remove_episode':
                    row['episodes'].remove(ep)
                    if row['current'] == album:
                        row['current'] = next((x['album_uri'] for x in _sorted(row) if x['number'] > ep['number']),None)
                        row['finished'] = bool(row['episodes']) and row['current'] is None
                    if not row['episodes']:
                        row['current'] = None
                        row['finished'] = False
                    _clear_series_run(doc,row['id'],album)
                    save_jobs(p,doc);save_library(p,rows)
                elif action == 'series_complete':
                    if payload.get('album_uri') != album:raise ValueError('Folge wurde geändert')
                    _finish_series(p,doc,rows,row,ep);save_jobs(p,doc)
                else:
                    if payload.get('album_uri') != album:raise ValueError('Folge wurde geändert')
                    if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Audio-Gruppenwechsel läuft')
                    radio = raumfeld_radio.state(Path(api.SETTINGS).parent,api.radio_target(cfg))
                    if radio and radio.get('playing'):raise ValueError('Radio zuerst pausieren')
                    tracks = album_tracks(p,album)
                    stored = ep.get('position')
                    bm = bookmarks.find(p,album)
                    if bm and bm['saved_at']>ep.get('restart_at',0) and (not stored or bm['saved_at'] > stored['saved_at']):stored=bm
                    restart=payload.get('restart') is True or ep.get('completed') is True
                    if restart:stored=None
                    if stored and stored.get('track_uri') not in tracks:raise ValueError('Gespeichertes Kapitel nicht mehr verfügbar; von vorn starten')
                    body = bookmarks.playback_body(album,stored)
                    spotify_profiles.verify(cfg)
                    if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Audio-Gruppenwechsel läuft')
                    if mixed_music.enabled(cfg,api):mixed_music.stop_ma_if_playing(cfg,api)
                    from contextlib import nullcontext
                    preparation=p.playback_target(target,exact=True,new_playback=True) if callable(getattr(type(p),'playback_target',None)) else nullcontext((_validated_target(p,target),None))
                    with preparation as (device,_):
                        from curnt.services.spotify_direct import ordered_start
                        ordered_start(p,device,body)
                    raumfeld_radio.invalidate(Path(api.SETTINGS).parent,api.radio_target(cfg))
                    ep['completed']=False
                    if restart:
                        ep.pop('position',None)
                        ep['restart_at']=time.time()
                    save_library(p,rows)
                    doc.pop('paused_run',None)
                    doc['run']={'series':row['id'],'context':album,'device':device,'target':target,'tracks':tracks,'started':time.time()}
                    if (doc.get('sleep') or {}).get('status') in ('running','pausing'):_status(doc['sleep'],'cancelled','Neue Folge gestartet.')
                    save_jobs(p,doc)
                    p._notify({'accepted':True,'confirmed':False})
                    return {'accepted':True,'confirmed':False}
        elif action == 'sleep_cancel':
            job = doc.get('sleep') or {}
            if job.get('id') != payload.get('value') or job.get('target') != target or job.get('status') != 'running':
                raise ValueError('Sleep-Timer wurde geändert oder Pause bereits gesendet')
            _status(job,'cancelled','Sleep-Timer beendet.');save_jobs(p,doc)
        elif action == 'sleep_extend':
            job = doc.get('sleep') or {}
            now = time.time()
            if job.get('id') != payload.get('value') or job.get('target') != target or job.get('status') != 'running':
                raise ValueError('Sleep-Timer wurde geändert oder Pause bereits gesendet')
            if not 0 <= now-job.get('last_seen',0) <= MAX_GAP:
                raise ValueError('Wiedergabe nicht verlässlich erreichbar')
            if job['mode'] != 'end' and job.get('deadline',0) <= now:
                raise ValueError('Sleep-Timer läuft bereits ab')
            # Update the existing, room-bound job atomically. No playback write
            # or new Spotify request; its existing observer validates the context.
            deadline = (now if job['mode']=='end' else job['deadline']) + 900
            if deadline-now > 4*3600:
                raise ValueError('Maximal vier Stunden Restzeit')
            job.update(mode='extended',deadline=deadline)
            save_jobs(p,doc)
        elif action == 'sleep_start':
            mode = payload.get('value')
            if type(mode) is not int and mode != 'end' or mode not in (15,30,45,60,'end'):
                raise ValueError('Ungültige Sleep-Timer-Dauer')
            if type(payload.get('fade')) is not bool or type(payload.get('save')) is not bool:
                raise ValueError('Sleep-Timer-Einstellungen bestätigen')
            if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Audio-Gruppenwechsel läuft')
            if (doc.get('sleep') or {}).get('status') in ('running','pausing'):
                raise ValueError('Aktiven Sleep-Timer zuerst beenden')
            live = p.state(sources=[])
            sample = _sample(live)
            if ',' in target or live.get('source') != target or not live.get('device_id') or not live.get('playing') or live.get('can_pause') is False or not sample or live.get('track_id') != payload.get('expected_track') or not _context(live):
                raise ValueError('Aktive Spotify-Wiedergabe im gewählten Raum bestätigen')
            if payload.get('fade') and not live.get('can_volume'):raise ValueError('Lautstärkeabsenkung nicht verfügbar')
            if payload.get('save') and not (uri_valid(sample.get('album_uri'),'album') and sample['album_uri']==sample.get('context_uri')):
                raise ValueError('Albumposition nur im Albumkontext verfügbar')
            job={'id':secrets.token_hex(12),'mode':mode,'target':target,'device':live['device_id'],'context':_context(live),'status':'running',
                 'fade':payload['fade'],'save':payload['save'],'initial_volume':live.get('volume'),'last_volume':live.get('volume'),'last_seen':time.time()}
            if mode == 'end':
                if uri_valid(sample.get('track_uri'),'episode'):job['final']=sample['track_uri']
                elif uri_valid(sample.get('album_uri'),'album') and sample.get('album_uri') == sample.get('context_uri') and live.get('shuffle') is False and live.get('repeat') == 'off':
                    job['album']=sample['album_uri'];job['final']=album_tracks(p,job['album'])[-1]
                else:raise ValueError('Für Folgenende ein Album in Reihenfolge oder eine Podcast-Folge abspielen')
            else:job['deadline']=time.time()+mode*60
            save_jobs(p,{**doc,'sleep':job})
            p._notify({'accepted':True,'confirmed':True})
        else:raise ValueError('Unbekannte Höraktion')
        return {'accepted':True,'confirmed':True}
