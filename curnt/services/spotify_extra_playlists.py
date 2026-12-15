"""Master-owned explicit playlist shortcuts, scoped to the current Spotify authorization."""
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit
from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_direct

_LOCK = threading.RLock()
_PATTERN = re.compile(r'[A-Za-z0-9]{22}\Z')

def uri(value):
    value = str(value or '').strip()
    if value.startswith('spotify:playlist:'):
        ident = value.split(':')[-1]
    else:
        p = urlsplit(value)
        if p.scheme != 'https' or p.netloc != 'open.spotify.com' or p.fragment:
            raise ValueError('Spotify playlist link required')
        match = re.fullmatch(r'/playlist/([A-Za-z0-9]{22})/?', p.path)
        ident = match.group(1) if match else ''
    if not _PATTERN.fullmatch(ident):
        raise ValueError('Invalid Spotify playlist ID')
    return 'spotify:playlist:' + ident

def _path(token_path):
    return Path(token_path).parent / 'spotify_extra_playlists.json'

def load(token_path=None):
    token_path = token_path or spotify_direct.TOKEN_PATH
    auth = spotify_direct.credentials(token_path).get('authorization_id')
    if not auth: return []
    try:
        doc = json.loads(_path(token_path).read_text())
        if doc.get('authorization_id') != auth: return []
        rows = []
        for row in doc.get('items', [])[:200]:
            if isinstance(row, dict) and isinstance(row.get('name'), str) and row['name'] and uri(row.get('id')) == row['id']:
                rows.append({'id':row['id'], 'name':row['name'][:120], 'media_type':'playlist'})
        return rows
    except (OSError, ValueError, TypeError, AttributeError): return []

def save(name, link, *, remove=False, token_path=None):
    token_path = token_path or spotify_direct.TOKEN_PATH
    ident = uri(link)
    name = str(name or '').strip()
    if not remove and not 1 <= len(name) <= 120: raise ValueError('Playlist name required (max. 120 characters)')
    with _LOCK:
        auth = spotify_direct.credentials(token_path).get('authorization_id')
        if not auth: raise ValueError('Spotify authorization required')
        rows = load(token_path)
        rows = [row for row in rows if row['id'] != ident]
        if not remove:
            if len(rows) >= 200: raise ValueError('Too many additional playlists')
            rows.append({'id':ident,'name':name,'media_type':'playlist'})
        if spotify_direct.credentials(token_path).get('authorization_id') != auth: raise ValueError('Spotify authorization changed')
        atomic_write_json(_path(token_path), {'authorization_id':auth,'items':rows},mode=0o600)

def merge(rows, token_path):
    seen = {row['id'] for row in rows}
    return list(rows) + [row for row in load(token_path) if row['id'] not in seen]
