"""Small optional user MP3 library for CURNT timer alarms; Master-owned."""
from __future__ import annotations
import json
import re
import secrets
from pathlib import Path
from curnt.atomic_io import atomic_write_json
from curnt.services.tufty_timer_audio import MP3

MAX_BYTES = 128 * 1024


def _directory(private_dir):
    return Path(private_dir)/'timer_sounds'


def _index(private_dir):
    try:
        value = json.loads((_directory(private_dir)/'index.json').read_text(encoding='utf-8'))
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError):
        return {}


def available(private_dir):
    result = [{'id':'none','name':'Kein Gong'}, {'id':'gong','name':'CURNT Gong'}]
    for uid,name in sorted(_index(private_dir).items(),key=lambda x:str(x[1]).casefold()):
        if re.fullmatch('[a-f0-9]{16}',uid) and isinstance(name,str) and (_directory(private_dir)/(uid+'.mp3')).is_file():
            result.append({'id':uid,'name':name})
    return result


def validate_choice(private_dir, uid):
    uid = str(uid if uid is not None else 'gong')
    if uid not in {item['id'] for item in available(private_dir)}:
        raise ValueError('Unbekannte Timer-Klangdatei')
    return uid


def content(private_dir, uid):
    if uid == 'none':return None
    if uid == 'gong':return MP3.read_bytes()
    if not isinstance(uid,str) or not re.fullmatch('[a-f0-9]{16}',uid):return None
    if uid not in _index(private_dir):return None
    try:return (_directory(private_dir)/(uid+'.mp3')).read_bytes()
    except OSError:return None


def upload(private_dir,filename,payload):
    """Validate small MP3 files only; do not execute/parse untrusted metadata."""
    filename = str(filename or '')
    if not filename.lower().endswith('.mp3') or '/' in filename or '\\' in filename:
        raise ValueError('Nur MP3-Dateien erlaubt')
    name = filename[:-4].strip()
    if not name or len(name)>64 or any(ord(c)<32 for c in name):
        raise ValueError('Klangname ungültig')
    if not isinstance(payload,bytes) or not 100 < len(payload) <= MAX_BYTES:
        raise ValueError('MP3 muss kleiner als 128 KiB sein')
    # ID3v2 or MPEG-1/2 layer III sync; never trust extensions alone.
    if not (payload.startswith(b'ID3') or (payload[0]==0xff and payload[1]&0xe0==0xe0)):
        raise ValueError('Datei enthält keinen erkennbaren MP3-Anfang')
    directory=_directory(private_dir)
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    uid=secrets.token_hex(8)
    path=directory/(uid+'.mp3')
    with path.open('xb') as file:
        path.chmod(0o600)
        file.write(payload)
        file.flush()
        import os
        os.fsync(file.fileno())
    index=_index(private_dir)
    index[uid]=name
    atomic_write_json(directory/'index.json',index,mode=0o600)
    return {'id':uid,'name':name}
