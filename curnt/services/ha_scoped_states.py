"""Bounded, scoped live HA reads. Discovery is deliberately separate.

No stale shared state, no full-catalog fallback, and no retry of writes.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError

ENTITY_ID = re.compile(r'[a-z_]+\.[a-z0-9_]+\Z')
_READERS = ThreadPoolExecutor(max_workers=4, thread_name_prefix='curnt-ha-read')


def entity_id(value):
    if not isinstance(value, str) or not ENTITY_ID.fullmatch(value):
        raise ValueError('Invalid HA entity ID')
    return value


def read_one(fetch, eid):
    eid = entity_id(eid)
    try:
        row = fetch(eid)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if not isinstance(row, dict) or row.get('entity_id') != eid:
        raise ValueError('Unexpected HA entity response')
    return row


def read_many(fetch, ids):
    """Deduplicate and bound in-flight GETs across all remote requests."""
    keys = list(dict.fromkeys(entity_id(eid) for eid in ids))
    result = {}
    # Submit in bounded batches, rather than queueing an entire installation.
    for i in range(0, len(keys), 4):
        batch = [(eid, _READERS.submit(read_one, fetch, eid)) for eid in keys[i:i+4]]
        for eid, future in batch:
            row = future.result()
            if row is not None:
                result[eid] = row
    return result
