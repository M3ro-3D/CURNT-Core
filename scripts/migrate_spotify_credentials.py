#!/usr/bin/env python3
"""One-way non-destructive migration of rc55 Spotify/Tufty private state."""
import json
from pathlib import Path
import sys
from curnt.services.spotify_direct import save_tokens, save_authorization


def migrate(private, legacy=Path('/var/lib/curnt')):
    private, legacy = Path(private), Path(legacy)
    marker = private / "spotify_credentials_migrated"
    if marker.exists():
        return
    private.mkdir(parents=True, exist_ok=True)
    def read(name):
        p = legacy / name
        if p.is_symlink() or not p.is_file():
            return {}
        try:
            data = json.loads(p.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}
    settings_path = private / 'tufty_music.json'
    old_settings = read('tufty_music.json')
    if old_settings and not settings_path.exists() and not settings_path.is_symlink():
        save_tokens(old_settings, settings_path)
    tokens_path = private / 'spotify_direct_tokens.json'
    old_tokens = read('spotify_direct_tokens.json')
    if old_tokens and not tokens_path.exists() and not tokens_path.is_symlink():
        client_id = old_tokens.get('client_id') or old_settings.get('spotify_client_id')
        if client_id and old_tokens.get('refresh_token') and old_tokens.get('access_token'):
            save_authorization(dict(old_tokens, client_id=client_id), tokens_path)
        else:
            print('Spotify: Alt-Autorisierung nicht eindeutig zuordenbar; erneut autorisieren.')
    marker.touch(mode=0o600)

if __name__ == '__main__':
    migrate(Path(sys.argv[1]))
