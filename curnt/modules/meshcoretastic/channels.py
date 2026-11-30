from __future__ import annotations
import hashlib
import re


def canonical_channel_name(name: object) -> str:
    value = str(name or '').strip()
    if not value:
        return ''
    if value.lstrip('#').casefold() == 'public':
        return '#Public'
    return '#' + value.lstrip('#')


def hashtag_secret(name: object) -> str:
    canonical = canonical_channel_name(name)
    return hashlib.sha256(canonical.encode('utf-8')).digest()[:16].hex() if canonical else ''


def _secret_hex(secret: object) -> str:
    if isinstance(secret, (bytes, bytearray)):
        return bytes(secret).hex()
    value = str(secret or '').strip().lower()
    if value.startswith('0x'):
        value = value[2:]
    return value if re.fullmatch(r'[0-9a-f]{32}', value) else ''


def channel_key(name: object, secret: object = '') -> str:
    """Stable CURNT conversation identity; never a Companion slot number."""
    canonical = canonical_channel_name(name)
    if not canonical:
        return ''
    # Public is the protocol's canonical public conversation. Some Companion
    # firmwares expose more than one slot named Public and may return a secret
    # for one of them. That transport detail must never turn Public into a
    # private CURNT conversation.
    if canonical.casefold() == '#public':
        return 'hashtag:public'
    secret_hex = _secret_hex(secret)
    derived = hashtag_secret(canonical)
    if not secret_hex or secret_hex == derived:
        return 'hashtag:' + canonical[1:].casefold()
    return 'private:' + hashlib.sha256(bytes.fromhex(secret_hex)).hexdigest()[:32]


def channel_slot(channels: list[dict], key: str) -> int | None:
    target = str(key or '')
    # One-release transport compatibility for already queued slot-based sends.
    if target.isdigit():
        legacy=int(target)
        if any(isinstance(item,dict) and int(item.get("index",-1)) == legacy for item in channels):
            return legacy
    for item in channels:
        if not isinstance(item, dict):
            continue
        item_key = str(item.get('key') or channel_key(item.get('name'), item.get('secret')))
        if item_key == target:
            try:
                return int(item.get('index', item.get('id')))
            except (TypeError, ValueError):
                return None
    return None
