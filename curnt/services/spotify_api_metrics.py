"""Temporary shared Web API counters in the shared systemd RAM directory."""
from pathlib import Path
from contextlib import closing
import os
import sqlite3
import time

PATH = Path('/run/curnt-spotify/requests.sqlite3')
WINDOWS = (30, 3600, 86400)


def record(path=None, *, now=None):
    path = Path(PATH if path is None else path)
    if not path.parent.is_dir():
        return
    now = time.time() if now is None else now
    try:
        fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path, timeout=0.2)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS requests (stamp REAL NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS requests_stamp ON requests(stamp)')
            db.execute('DELETE FROM requests WHERE stamp <= ? OR stamp > ?', (now - 86400, now))
            db.execute('INSERT INTO requests VALUES (?)', (now,))
    except (OSError, sqlite3.Error):
        pass


def counts(path=None, *, now=None):
    path = Path(PATH if path is None else path)
    now = time.time() if now is None else now
    if not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=0.2)) as db:
            return {str(w): db.execute('SELECT COUNT(*) FROM requests WHERE stamp > ? AND stamp <= ?', (now-w, now)).fetchone()[0] for w in WINDOWS}
    except (OSError, sqlite3.Error):
        return None
