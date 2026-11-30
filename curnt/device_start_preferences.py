"""Device-local navigation preferences; counts explicit menu selections only.

This module deliberately does not observe HTTP GET requests or form submissions.
The UI must explicitly submit a validated navigation click to record_selection.
"""
from __future__ import annotations

import json
from pathlib import Path
from threading import RLock
from contextlib import contextmanager
import fcntl
import os

from curnt.atomic_io import atomic_write_text

PAGES = frozenset({'start', 'display', 'modules', 'buttons', 'apps', 'device', 'system', 'diagnostics'})
DEFAULT_PAGE = 'device'
SWITCH_MARGIN = 3
_LOCK = RLock()


@contextmanager
def _locked_file(path: Path):
    """Serialize read/modify/write across web workers as well as threads."""
    from curnt.gen2.handover_guard import guard
    with guard(Path(path).parent, "authority", False), _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = path.with_name(path.name + '.lock')
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _valid_device_id(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 256 and not any(ord(c) < 32 for c in value)


def _valid_pages(available: object) -> set[str]:
    if not isinstance(available, (set, frozenset)):
        return set()
    return PAGES.intersection(available)



def _clean(raw: object) -> dict:
    if not isinstance(raw, dict):
        return {'devices': {}}
    devices = {}
    for device_id, value in raw.get('devices', {}).items() if isinstance(raw.get('devices'), dict) else ():
        if not _valid_device_id(device_id) or not isinstance(value, dict):
            continue
        counts = value.get('counts', {})
        counts = {page: min(int(n), 2**53 - 1) for page, n in counts.items()
                  if isinstance(page, str) and page in PAGES and type(n) is int and n >= 0} if isinstance(counts, dict) else {}
        mode = value.get('mode', 'auto')
        fixed = value.get('fixed', DEFAULT_PAGE)
        current = value.get('current', DEFAULT_PAGE)
        devices[device_id] = {'counts': counts, 'mode': mode if isinstance(mode, str) and mode in {'auto', 'fixed'} else 'auto',
                              'fixed': fixed if isinstance(fixed, str) and fixed in PAGES else DEFAULT_PAGE,
                              'current': current if isinstance(current, str) and current in PAGES else DEFAULT_PAGE}
    return {'devices': devices}


def load(path: Path) -> dict:
    try:
        return _clean(json.loads(path.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return {'devices': {}}


def landing(data: dict, device_id: str, available: set[str], fallback: str = DEFAULT_PAGE) -> str:
    """Select only from pages actually exposed for this device."""
    allowed = _valid_pages(available)
    default = fallback if fallback in allowed else (sorted(allowed)[0] if allowed else fallback)
    state = _clean(data)['devices'].get(device_id)
    if not state:
        return default
    if state['mode'] == 'fixed':
        return state['fixed'] if state['fixed'] in allowed else default
    current = state['current'] if state['current'] in allowed else default
    counts = state['counts']
    challenger = max(sorted(allowed), key=lambda p: counts.get(p, 0), default=current)
    if challenger != current and counts.get(challenger, 0) >= counts.get(current, 0) + SWITCH_MARGIN:
        return challenger
    return current


def record_selection(path: Path, device_id: str, page: str, available: set[str]) -> bool:
    """Called only by a verified explicit menu-click action, never by page render."""
    if not _valid_device_id(device_id) or not isinstance(page, str) or page not in _valid_pages(available):
        return False
    with _locked_file(path):
        data = load(path)
        state = data['devices'].setdefault(device_id, {'counts': {}, 'mode': 'auto', 'fixed': DEFAULT_PAGE, 'current': DEFAULT_PAGE})
        state['counts'][page] = min(state['counts'].get(page, 0) + 1, 2**53 - 1)
        state['current'] = landing(data, device_id, available)
        atomic_write_text(path, json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + '\n')
        return True


def configure(path: Path, device_id: str, mode: str, fixed: str, available: set[str]) -> bool:
    if not _valid_device_id(device_id) or not isinstance(mode, str) or mode not in {'auto', 'fixed'} or (mode == 'fixed' and fixed not in _valid_pages(available)):
        return False
    with _locked_file(path):
        data = load(path)
        state = data['devices'].setdefault(device_id, {'counts': {}, 'mode': 'auto', 'fixed': DEFAULT_PAGE, 'current': DEFAULT_PAGE})
        state['mode'] = mode
        if mode == 'fixed':
            state['fixed'] = fixed
        atomic_write_text(path, json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + '\n')
        return True
