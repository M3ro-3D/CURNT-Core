"""Durable, fail-closed intent for a future coordinated standby replacement.

This module deliberately does not grant/revoke authority.  A partially completed
operation must be visible after restart instead of being silently retried as a
fresh replacement.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from curnt.atomic_io import atomic_write_json

JOURNAL_NAME = 'standby_switch_pending.json'
PHASES = ('prepared', 'old_revoked', 'new_baseline_confirmed', 'commit_intent', 'committed')


def read_switch(private_dir: Path) -> dict[str, Any] | None:
    path = Path(private_dir) / JOURNAL_NAME
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(raw, dict) or raw.get('phase') not in PHASES:
        raise ValueError('Ungültiges Standby-Wechseljournal: Wechsel gesperrt.')
    if not all(isinstance(raw.get(key), str) and raw[key] for key in ('cluster_id', 'old_id', 'new_id')):
        raise ValueError('Unvollständiges Standby-Wechseljournal: Wechsel gesperrt.')
    if raw['old_id'] == raw['new_id']:
        raise ValueError('Standby-Wechseljournal mit identischen Geräten: Wechsel gesperrt.')
    return raw


def begin_switch(private_dir: Path, *, cluster_id: str, old_id: str, new_id: str,
                 epoch: int, revision: int) -> dict[str, Any]:
    """Write intent before any external action; retries cannot switch targets."""
    current = read_switch(private_dir)
    intended = dict(cluster_id=str(cluster_id), old_id=str(old_id), new_id=str(new_id),
                    epoch=int(epoch), revision=int(revision), phase='prepared')
    if not all((intended['cluster_id'], intended['old_id'], intended['new_id'])) or old_id == new_id:
        raise ValueError('Ungültiger Standby-Wechsel.')
    if current:
        if any(current.get(k) != intended[k] for k in ('cluster_id', 'old_id', 'new_id', 'epoch')):
            raise ValueError('Ein anderer Standby-Wechsel ist noch nicht abgeschlossen.')
        return current
    atomic_write_json(Path(private_dir) / JOURNAL_NAME, intended)
    return intended


def advance_switch(private_dir: Path, *, old_id: str, new_id: str,
                   expected_phase: str, next_phase: str,
                   evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    """Persist only monotonic phase changes, with exact device matching."""
    current = read_switch(private_dir)
    if current is None or current['old_id'] != old_id or current['new_id'] != new_id:
        raise ValueError('Standby-Wechseljournal passt nicht zum Vorgang.')
    if expected_phase not in PHASES or next_phase not in PHASES:
        raise ValueError('Unbekannte Wechselphase.')
    if PHASES.index(next_phase) != PHASES.index(expected_phase) + 1:
        raise ValueError('Unsicherer Phasensprung im Standby-Wechsel.')
    if current['phase'] == next_phase:
        return current  # Lost acknowledgement of a completed local journal write.
    if current['phase'] != expected_phase:
        raise ValueError('Standby-Wechselphase stimmt nicht überein.')
    updated = {**current, 'phase': next_phase}
    if evidence is not None:
        if next_phase != 'new_baseline_confirmed':
            raise ValueError('Sicherungsnachweis nur für die bestätigte Ausgangssicherung zulässig.')
        revision = evidence.get('baseline_revision')
        digest = evidence.get('baseline_sha256')
        if not isinstance(revision, int) or revision < 1 or not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Ungültiger Sicherungsnachweis.')
        updated['baseline_revision'] = revision
        updated['baseline_sha256'] = digest
    atomic_write_json(Path(private_dir) / JOURNAL_NAME, updated)
    return updated


def record_commit_intent(store) -> dict[str, Any]:
    """Persist the exact intended role write before touching cluster state.

    This is a write-ahead checkpoint, not permission to change roles.  A
    recovery worker must reconcile this checkpoint after a crash.
    """
    from curnt.gen2.standby import verify_standby_replacement_commit_readiness
    pending = read_switch(store.private_dir)
    if pending is None:
        raise ValueError('Kein Standby-Wechseljournal vorhanden.')
    if pending['phase'] == 'commit_intent':
        cluster = store.load_cluster()
        identity = store.node_identity()
        if (cluster is None or identity is None or
                identity.device_id != cluster.active_master_id or
                cluster.cluster_id != pending['cluster_id'] or
                int(cluster.master_epoch) != int(pending['epoch']) or
                cluster.standby_master_id not in (pending['old_id'], pending['new_id'])):
            raise ValueError('Commit-Absicht passt nicht zum Cluster; manuelle Prüfung erforderlich.')
        return pending
    verified = verify_standby_replacement_commit_readiness(store)
    return advance_switch(store.private_dir, old_id=verified['old_id'],
                          new_id=verified['new_id'],
                          expected_phase='new_baseline_confirmed',
                          next_phase='commit_intent')


def update_baseline_evidence(private_dir: Path, *, old_id: str, new_id: str,
                             revision: int, digest: str) -> dict[str, Any]:
    """Refresh the confirmed baseline when battery measurements arrive mid-switch."""
    current = read_switch(private_dir)
    if current is None or current['phase'] not in ('new_baseline_confirmed', 'commit_intent') or current['old_id'] != old_id or current['new_id'] != new_id:
        raise ValueError('Kein passender bestätigter Wechsel vorhanden.')
    if revision < int(current.get('baseline_revision', 0)) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Ungültiger oder älterer Sicherungsnachweis.')
    updated = {**current, 'baseline_revision': revision, 'baseline_sha256': digest}
    atomic_write_json(Path(private_dir) / JOURNAL_NAME, updated)
    return updated
