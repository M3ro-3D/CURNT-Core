#!/usr/bin/env python3
"""Explicitly enable the temporary Tufty bridge with native Spotify."""
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from curnt.services.spotify_direct import authorized_client_id, PRIVATE_DIR
from curnt.atomic_io import atomic_write_json
from curnt.services.badgeware import locked


def configure(private_dir):
    private_dir = Path(private_dir)
    if not authorized_client_id(private_dir / 'spotify_direct_tokens.json'):
        raise ValueError('Spotify zuerst im Master autorisieren.')
    target = private_dir / 'tufty_music.json'
    with locked(target) as current:
        token = current.get('token')
        if not isinstance(token, str) or len(token) < 32:
            if current.get('badgeware'):
                raise ValueError('Badgeware-Geräte bitte im CURNT-Webinterface verwalten.')
            token = secrets.token_urlsafe(32)
        current.update(provider='spotify_direct', token=token)
        atomic_write_json(target, current, mode=0o600)
        return token



def main():
    from curnt.web_context import store_for
    if store_for(PRIVATE_DIR / 'config.toml').local_role() not in {'active', 'standalone'}:
        raise ValueError('Nur am aktiven CURNT-Master ausführen.')
    token = configure(PRIVATE_DIR)
    print('Tufty-Konfiguration aktiviert. In apps/curnt_music/config.py eintragen:')
    print('API_TOKEN = ' + json.dumps(token))
    from curnt.tufty_tls import material
    _, ca = material(PRIVATE_DIR)
    print('SERVER_URL = "https://<IPv4-des-Masters>:8443"')
    print('TLS_CA_DER_B64 = ' + json.dumps(ca))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
