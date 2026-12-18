"""Explicit queue writes: never switch output, never replace playback, never replay."""
from pathlib import Path
from urllib.parse import urlencode
from curnt.services import mixed_music, music_assistant as ma, spotify_profiles as profiles
from curnt.services import android_search, radio_handoff, raumfeld_live, raumfeld_radio
from curnt.services.tufty_library import uri_valid


def execute(cfg, private, payload, api):
    mixed_music.guard_scope(cfg, payload, api)
    if cfg.get('hardware') != 'android' or payload.get('category') != 'tracks':
        raise ValueError('Queue: Android track required')
    mode, value = payload.get('mode'), payload.get('value')
    if mode not in ('next', 'add'):
        raise ValueError('Invalid queue mode')
    provider = 'spotify_direct' if uri_valid(value, 'track') else 'music_assistant' if mixed_music.uri_parts(value, 'track') else ''
    if provider not in android_search.available_sources(cfg, api):
        raise ValueError('Queue: source not available')
    with mixed_music._LOCK:
        if radio_handoff.busy() or raumfeld_live.busy():
            raise ValueError('Group change in progress')
        root = Path(api.SETTINGS).parent
        rt = api.radio_target(cfg)
        radio = raumfeld_radio.state(root, rt) if rt else None
        if radio and radio.get('playing'):
            raise ValueError('Radio playback active')
        if payload.get('search_ref'):
            row = android_search.resolve(cfg, payload, api)
            if provider == 'music_assistant' and row.get('_provider') != provider:
                raise ValueError('Media source changed')
            if provider == 'spotify_direct' and row.get('_provider') == 'music_assistant':
                raise ValueError('Media source changed')
        elif provider == 'music_assistant':
            service = ma.client(root)
            if 'tracks' not in api.exposed_categories(cfg) or not any(x['id'] == value for x in ma.items(service, 'tracks')):
                raise ValueError('Track not advertised')
        elif not any(x['id'] == value for x in api.library_items(cfg, api.bridge(cfg, private), 'tracks')):
            raise ValueError('Track not advertised')
        if provider == 'music_assistant':
            service = ma.client(root)
            target = mixed_music.target(cfg) if mixed_music.enabled(cfg, api) else api.selected_room(cfg)
            if mixed_music.enabled(cfg, api):
                native = mixed_music.active_native(cfg, private, api)
                if native and native.get('playing'):
                    raise ValueError('Native playback active')
            player, q = ma.player_queue(service, target, True)
            if q.get('active') is not True or player.get('active_source') != player['player_id'] or q.get('state') != 'playing':
                raise ValueError('Music Assistant queue is not actively playing')
            profiles.verify(cfg)
            ma.submit_play(service, player, value, option=mode)
        else:
            if mode != 'add':
                raise ValueError('Spotify supports adding to the queue only')
            if mixed_music.enabled(cfg, api):
                other = ma.state(mixed_music.client(api), mixed_music.target(cfg))
                if other.get('ha_state') in ('playing','buffering'):
                    raise ValueError('Music Assistant playback active')
            music = api.bridge(cfg, private)
            live = music._api('/me/player?additional_types=track,episode') or {}
            device = live.get('device') or {}
            # Exact target only. No implicit group membership or transfer.
            if live.get('is_playing') is not True or device.get('name') != api.selected_room(cfg) or not device.get('id') or device.get('is_restricted'):
                raise ValueError('Spotify playback target changed or is grouped')
            profiles.verify(cfg)
            music._api('/me/player/queue?' + urlencode({'uri':value, 'device_id':device['id']}), 'POST')
        return {'accepted':True,'confirmed':False,'target':api.selected_room(cfg)}
