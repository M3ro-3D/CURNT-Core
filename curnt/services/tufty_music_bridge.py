"""Isolated Tufty music bridge: reuses CURNT's existing HA client state and credentials.

Not registered as an HTTP route; callers must enforce pairing and authorization.
"""
from __future__ import annotations
import json
import logging
import time
import re
import hashlib
import threading
from functools import wraps
from datetime import datetime, timezone
import urllib.request
from typing import Any

_COMMAND_LOCK = threading.RLock()

def serialized(method):
    @wraps(method)
    def call(*args, **kwargs):
        with _COMMAND_LOCK:
            return method(*args, **kwargs)
    return call

FEATURES = {"pause": 1, "play": 16384, "previous": 16, "next": 32, "select_source": 2048, "shuffle":32768, "repeat":262144, "volume":4}
SERVICES = {"pause": "media_pause", "play": "media_play", "previous": "media_previous_track", "next": "media_next_track", "select_source": "select_source", "shuffle":"shuffle_set", "repeat":"repeat_set", "volume":"volume_set"}

class MusicBridge:
    def __init__(self, ha_client: Any, entity_id: str):
        if not isinstance(entity_id, str) or not entity_id.startswith("media_player."):
            raise ValueError("Expected a Home Assistant media_player entity")
        self.ha = ha_client
        self.entity_id = entity_id

    def _entity(self):
        entity = self.ha.get(self.entity_id)
        if entity is None or entity.state in ("unavailable", "unknown"):
            raise RuntimeError("Home Assistant media player unavailable")
        return entity

    def state(self) -> dict:
        entity = self._entity()
        a = entity.attributes or {}
        self.sample_cover_source = a.get("entity_picture")
        sources = a.get("source_list") or []
        if not isinstance(sources, list):
            sources = []
        def number(key):
            value = a.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 864000:
                return float(value)
            return None
        duration = number("media_duration")
        position = number("media_position")
        updated = a.get("media_position_updated_at")
        if isinstance(updated, str):
            try:
                updated = datetime.fromisoformat(updated.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
            except (ValueError, OverflowError):
                updated = None
        elif isinstance(updated, (int, float)) and not isinstance(updated, bool):
            updated = float(updated)
        else:
            updated = None
        features = int(a.get('supported_features') or 0)
        shuffle = a.get('shuffle')
        repeat = {'off':'off','all':'context','one':'track'}.get(a.get('repeat'))
        v = a.get('volume_level')
        volume = int(round(v*100)) if type(v) in (int,float) and 0 <= v <= 1 else None
        return {'shuffle':shuffle if type(shuffle) is bool else None, 'repeat':repeat, 'volume':volume,
                'can_shuffle':bool(features & FEATURES['shuffle']) and type(shuffle) is bool,
                'can_repeat':bool(features & FEATURES['repeat']) and repeat is not None,
                'can_volume':bool(features & FEATURES['volume']) and volume is not None,
                "duration": duration, "position": position, "position_updated_at": updated,
                "title": str(a.get("media_title") or ""), "artist": str(a.get("media_artist") or ""),
                "album": str(a.get("media_album_name") or ""), "source": str(a.get("source") or ""),
                "playing": entity.state == "playing", "sources": [s for s in sources if isinstance(s, str)],
                "playlists": [], "cover_reference": self.cover_reference(a.get("entity_picture")),
                "track_id": str(a.get("media_content_id") or ""),
                "sample_age_seconds": max(0, time.time()-updated) if updated is not None else 0,
                "ha_state": entity.state, "supported_features": int(a.get("supported_features") or 0)}

    @staticmethod
    def cover_reference(value):
        if isinstance(value,str) and re.fullmatch(r'https://i\.scdn\.co/image/[a-fA-F0-9]{20,128}',value):
            return value
        if isinstance(value,str) and value.startswith('/api/media_player_proxy/'):
            return 'ha-cover:' + hashlib.sha256(value.encode()).hexdigest()
        return ''

    def cover_source(self):
        return str((self._entity().attributes or {}).get('entity_picture') or '')

    def confirm_source(self, source):
        from curnt.services import raumfeld_multiroom as multiroom
        current = self.state()
        if multiroom.enabled():
            if multiroom.matches(current['source'],source,True):return
            source=multiroom.resolve(source,current['sources'],current['source'],True)
        if source not in current['sources']:
            raise ValueError('Playback target unavailable')
        if current['source'] == source:
            return
        self.command('select_source',source)
        # Bounded read-back of HA state only, not a new Spotify request.
        deadline = time.monotonic()+2
        while True:
            if self.state()['source'] == source:
                return
            if time.monotonic() >= deadline:
                raise RuntimeError('Target not yet confirmed; playback not started')
            time.sleep(.2)

    def play_media_on_source(self, media_id, media_type, source):
        with _COMMAND_LOCK:
            self.confirm_source(source)
            return self.play_media(media_id,media_type)

    @serialized
    def command(self, action: str, value: str | None = None, *, expected_source=None) -> dict:
        if action not in SERVICES:
            raise ValueError("Unsupported music command")
        entity = self._entity()
        attrs = entity.attributes or {}
        from curnt.services import raumfeld_multiroom as multiroom
        if expected_source is not None and not multiroom.matches(attrs.get("source"),expected_source,multiroom.enabled()):
            raise ValueError("Playback target changed")
        if action == "volume" and expected_source is not None and not (type(attrs.get("volume_level")) in (int,float) and 0 <= attrs["volume_level"] <= 1):
            raise ValueError("Volume unavailable")
        if not int(attrs.get("supported_features") or 0) & FEATURES[action]:
            raise ValueError("Action not advertised by Home Assistant")
        data = {"entity_id": self.entity_id}
        if action == "select_source":
            if multiroom.enabled():value=multiroom.resolve(value,attrs.get("source_list") or [],attrs.get("source"),True)
            if not isinstance(value, str) or value not in (attrs.get("source_list") or []):
                raise ValueError("Source not advertised by Home Assistant")
            data["source"] = value
        elif action == 'shuffle':
            if type(value) is not bool: raise ValueError('Invalid shuffle')
            data['shuffle'] = value
        elif action == 'repeat':
            if value not in ('off','context','track'): raise ValueError('Invalid repeat')
            data['repeat'] = {'off':'off','context':'all','track':'one'}[value]
        elif action == 'volume':
            if type(value) is not int or not 0 <= value <= 100: raise ValueError('Invalid volume')
            data['volume_level'] = value/100
        request = urllib.request.Request(
            self.ha.base_url + "/api/services/media_player/" + SERVICES[action],
            data=json.dumps(data).encode("utf-8"),
            headers={"Authorization": "Bearer " + self.ha.token, "Content-Type": "application/json"},
            method="POST")
        started = time.monotonic()
        with urllib.request.urlopen(request, timeout=5) as response:
            if action == 'select_source':
                logging.getLogger('curnt.music_diag').info(
                    'MUSIC_DIAG ha_select_source_response status=%s elapsed_ms=%s',
                    response.status, round((time.monotonic()-started)*1000))
            if not 200 <= response.status < 300:
                raise RuntimeError("Home Assistant rejected command")
        return {"accepted": True, "confirmed": False}  # state event confirms actual effect

    @serialized
    def play_media(self, media_id: str, media_type: str) -> dict:
        if not media_id or not media_type:
            raise ValueError('Invalid media reference')
        data = {'entity_id':self.entity_id, 'media_content_id':media_id, 'media_content_type':media_type}
        request = urllib.request.Request(self.ha.base_url + '/api/services/media_player/play_media',
            data=json.dumps(data).encode('utf-8'),
            headers={'Authorization':'Bearer '+self.ha.token,'Content-Type':'application/json'}, method='POST')
        with urllib.request.urlopen(request, timeout=5) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError('Home Assistant rejected media command')
        return {'accepted':True, 'confirmed':False}
