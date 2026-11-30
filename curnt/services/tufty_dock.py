"""Pure, side-effect-free Tufty NFC dock policy.

NFC reader drivers must supply a stable, validated tag UID. No NFC hardware
access or Spotify transfer is performed here. Mapping is explicitly configured.
"""
import re

_UID = re.compile(r'^[0-9A-F]{8,20}$')


def normalize_uid(uid):
    """Canonical NFC UID, accepting colon/dash separated hex bytes only."""
    if not isinstance(uid, str):
        raise ValueError('NFC UID must be a string')
    clean = uid.replace(':', '').replace('-', '').upper()
    if not _UID.fullmatch(clean) or len(clean) % 2:
        raise ValueError('Invalid NFC UID')
    return clean


def dock_target(uid, mapping, available_sources):
    """Resolve a known dock to an advertised source; fail closed otherwise."""
    key = normalize_uid(uid)
    if not isinstance(mapping, dict) or not isinstance(available_sources, list):
        raise ValueError('Invalid dock configuration')
    target = mapping.get(key)
    if target is None:
        return None
    if not isinstance(target, str) or target not in available_sources:
        raise ValueError('Dock target is not currently available')
    return target


def dock_action(uid, mapping, available_sources, playing, current_source):
    """Return a plan: never start playback merely because a dock was detected.

    On pause, remember target for a later explicit Play. While playing,
    request a transfer only when target differs from the current source.
    """
    target = dock_target(uid, mapping, available_sources)
    if target is None:
        return {'action': 'ignore', 'target': None}
    if not playing:
        return {'action': 'remember', 'target': target}
    if target == current_source:
        return {'action': 'unchanged', 'target': target}
    return {'action': 'transfer', 'target': target}
