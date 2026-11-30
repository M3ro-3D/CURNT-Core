"""Conservative Spotify resume for a CURNT-owned timer chime.

Never replay a queue, seek, transfer playback to another device or overwrite
new track/source selections. Playback may require user intervention on
Raumfeld models that don't report a clean pause during a DLNA source switch.
"""
from __future__ import annotations

import time


def capture(config_path, key):
    try:
        from curnt.services import badgeware
        from curnt.services.tufty_music_api import settings
        from curnt.services.spotify_runtime import read_snapshot
        from curnt.services import spotify_direct
        doc = badgeware.load(config_path)
        entry = badgeware.entries(doc).get(key) or {}
        if entry.get('provider') == 'spotify_direct':
            snap = read_snapshot(config_path.parent)
            if snap.get('reason') != 'ok' or time.time() - snap.get('updated_at',0) > 25:
                return None
            entity = snap.get('entity') or {}
            attrs = entity.get('attributes') or {}
            if entity.get('state') != 'playing' or not attrs.get('device_id') or not attrs.get('media_content_id'):
                return None
            return {'provider':'spotify_direct', 'device_id':attrs['device_id'],
                    'track_id':attrs['media_content_id'], 'time':time.time()}
        if entry.get('provider', 'home_assistant') != 'home_assistant':
            return None
        eid = entry.get('entity_id','')
        if not isinstance(eid,str) or not eid.startswith('media_player.'):
            return None
        from curnt.web_setup import read_private
        from curnt.services.room_control import HA
        ha = HA(read_private())
        state = ha.state(eid)
        attrs = state.get('attributes') or {}
        if state.get('state') != 'playing' or not attrs.get('media_content_id'):
            return None
        return {'provider':'home_assistant','entity_id':eid,
                'track_id':attrs['media_content_id'],'source':attrs.get('source',''),
                'time':time.time()}
    except (Exception):
        return None  # A failed snapshot must never delay/prevent the alarm.


def restore(snapshot):
    """Resume only a paused, still identical track and source.

    Returns 'resumed', 'already_playing' or 'skipped'; errors propagate to
    caller and are reported without repeating a potentially accepted command.
    """
    if not isinstance(snapshot,dict) or time.time() - snapshot.get('time',0) > 3600:
        return 'skipped'
    if snapshot.get('provider') == 'spotify_direct':
        from curnt.services.spotify_direct import SpotifyDirect
        player = SpotifyDirect()
        live = player._api('/me/player?additional_types=track,episode') or {}
        item = live.get('item') or {}
        dev = live.get('device') or {}
        if item.get('uri') != snapshot.get('track_id') or dev.get('id') != snapshot.get('device_id'):
            return 'skipped'
        if live.get('is_playing'):
            return 'already_playing'
        player.command('play')
        return 'resumed'
    if snapshot.get('provider') == 'home_assistant':
        from curnt.web_setup import read_private
        from curnt.services.room_control import HA
        ha = HA(read_private())
        state = ha.state(snapshot['entity_id'])
        attrs = state.get('attributes') or {}
        if (attrs.get('media_content_id') != snapshot.get('track_id') or
                attrs.get('source','') != snapshot.get('source','')):
            return 'skipped'
        if state.get('state') == 'playing':
            return 'already_playing'
        if state.get('state') != 'paused':
            return 'skipped'
        ha.service('media_player','media_play', {'entity_id':snapshot['entity_id']})
        return 'resumed'
    return 'skipped'
