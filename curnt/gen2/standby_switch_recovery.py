"""Read-only restart reconciliation for an interrupted standby replacement.

Never changes authority: callers must not infer authorization from a journal
phase alone.  Inconsistent states are explicitly blocked for manual recovery.
"""
from __future__ import annotations

from curnt.gen2.standby_switch_journal import read_switch


def inspect_switch_recovery(store) -> dict[str, object]:
    pending = read_switch(store.private_dir)
    if pending is None:
        return {'status': 'none', 'safe_to_commit': False}
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or identity.device_id != cluster.active_master_id:
        return {'status': 'blocked', 'reason': 'Kein aktiver Master mit gültigem Clusterzustand.', 'safe_to_commit': False}
    if cluster.cluster_id != pending['cluster_id'] or int(cluster.master_epoch) != int(pending['epoch']):
        return {'status': 'blocked', 'reason': 'Cluster-ID oder Master-Epoch verändert.', 'safe_to_commit': False}
    old_id, new_id = pending['old_id'], pending['new_id']
    if old_id not in cluster.members or new_id not in cluster.members:
        return {'status': 'blocked', 'reason': 'Wechselgerät fehlt im Cluster.', 'safe_to_commit': False}
    phase = pending['phase']
    standby_id = cluster.standby_master_id
    if phase == 'committed':
        if standby_id != new_id:
            return {'status': 'blocked', 'reason': 'Journal abgeschlossen, Clusterrolle widerspricht.', 'safe_to_commit': False}
        return {'status': 'completed', 'phase': phase, 'safe_to_commit': False}
    if standby_id == new_id:
        # Cluster write may have completed immediately before a crash, but
        # without durable journal completion we must not auto-replay grants.
        return {'status': 'needs_reconciliation', 'phase': phase,
                'reason': 'Clusterrolle bereits geändert, Wechseljournal noch offen.', 'safe_to_commit': False}
    if standby_id != old_id:
        return {'status': 'blocked', 'phase': phase, 'reason': 'Unerwartete Standby-Rolle.', 'safe_to_commit': False}
    if phase == 'prepared':
        return {'status': 'retry_revocation', 'phase': phase, 'safe_to_commit': False}
    if phase == 'old_revoked':
        return {'status': 'retry_baseline', 'phase': phase, 'safe_to_commit': False}
    if phase in ('new_baseline_confirmed', 'commit_intent'):
        revision = pending.get('baseline_revision')
        digest = pending.get('baseline_sha256')
        if not isinstance(revision, int) or revision < 1 or not isinstance(digest, str) or len(digest) != 64:
            return {'status': 'blocked', 'phase': phase, 'reason': 'Sicherungsnachweis fehlt.', 'safe_to_commit': False}
        if int(cluster.backup_revision or 0) != revision:
            return {'status': 'retry_baseline', 'phase': phase,
                    'reason': 'Neue Messdaten nach Ausgangssicherung.', 'safe_to_commit': False}
        return {'status': 'commit_intent_pending' if phase == 'commit_intent' else 'awaiting_commit', 'phase': phase, 'safe_to_commit': False,
                'reason': 'Rollenwechsel und Berechtigungen noch nicht atomar abgeschlossen.'}
    return {'status': 'blocked', 'reason': 'Unbekannte Wechselphase.', 'safe_to_commit': False}
