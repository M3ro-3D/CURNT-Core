from __future__ import annotations

import secrets
import hashlib
import socket
import time
import threading

# Serialize all backup entry points (periodic, HELLO and explicit handover).
# The periodic path is off the runtime thread; role changes wait for it.
_BACKUP_LOCK = threading.RLock()

from curnt.gen2.capabilities import NodeCapabilities
from curnt.gen2.disaster_recovery import create_snapshot, mark_backup_dirty, handover_statistics_fingerprint
from curnt.gen2.handover_guard import guard
from curnt.gen2.state import ClusterMember, ClusterState, Generation2Store
from curnt.gen2.transport import Authority, MasterNodeClient, MasterPeerClient
from curnt.version import VERSION


def _normalize_authority_metadata(cluster: ClusterState) -> None:
    """Keep diagnostic member metadata aligned with the current authority roles.

    standby_authorized_id records confirmed standby trust for remote members.
    The active master's own member row does not need such a confirmation and
    must not retain the ID it had while it previously was standby.
    """
    active = cluster.members.get(cluster.active_master_id)
    if active is not None:
        active.standby_authorized_id = ""
    standby = cluster.members.get(cluster.standby_master_id)
    if standby is not None:
        standby.standby_authorized_id = cluster.standby_master_id


def member_url(member: ClusterMember) -> str:
    host = str(member.host).strip()
    if not host:
        return ""
    url = host if "://" in host else "http://" + host
    tail = url.rsplit("/", 1)[-1]
    if ":" not in tail:
        url = url.rstrip("/") + f":{int(member.port)}"
    return url



def preflight_standby_replacement(store: Generation2Store, candidate_id: str) -> dict[str, str]:
    """Read-only checks for replacing an existing standby; never changes trust.

    A live role replacement is intentionally not authorized by this function.
    It must not bypass revocation on the former standby or backup confirmation.
    """
    from curnt.gen2.standby_switch_journal import read_switch
    pending = read_switch(store.private_dir)
    if pending is not None and pending["phase"] != "committed":
        raise ValueError("Ein Standby-Wechsel ist bereits vorgemerkt und muss zuerst sicher abgeschlossen werden.")
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or cluster.active_master_id != identity.device_id:
        raise ValueError("Die Vorprüfung ist nur auf dem aktiven Master verfügbar.")
    old_id = str(cluster.standby_master_id or "").strip()
    candidate_id = str(candidate_id or "").strip()
    if not old_id:
        raise ValueError("Es ist noch kein Standby eingerichtet; normale Einrichtung verwenden.")
    if candidate_id in {old_id, identity.device_id, ""}:
        raise ValueError("Als neuen Standby ein anderes CURNT-Gerät auswählen.")
    old = cluster.members.get(old_id)
    candidate = cluster.members.get(candidate_id)
    if old is None or not old.secret:
        raise ValueError("Alter Standby ist nicht vollständig gekoppelt; Wechsel gesperrt.")
    if old.reachable == "unreachable" or not member_url(old):
        raise ValueError("Alter Standby nicht erreichbar; sichere Entziehung seiner Masterrechte nicht bestätigt.")
    if candidate is None or not candidate.secret or candidate.reachable == "unreachable" or not member_url(candidate):
        raise ValueError("Neuer Standby muss gekoppelt und erreichbar sein.")
    if not NodeCapabilities.from_raw(candidate.capabilities).system.raw.get("standby_capable", False):
        raise ValueError("Das Zielgerät unterstützt die Standby-Masterrolle nicht.")
    if int(cluster.standby_confirmed_backup_revision or 0) < max(1, int(cluster.backup_revision or 0)):
        raise ValueError("Aktuelle Sicherung auf bisherigem Standby ist noch nicht bestätigt.")
    return {"old_id": old_id, "new_id": candidate_id,
            "message": "Vorprüfung erfolgreich. Noch kein Rollenwechsel: Entzug der alten Standby-Autorisierung und bestätigte Erstübertragung an den neuen Standby fehlen."}


def prepare_standby_replacement(store: Generation2Store, candidate_id: str) -> dict[str, str]:
    """Persist validated switch intent; does not change either device's authority."""
    from curnt.gen2.standby_switch_journal import begin_switch
    checked = preflight_standby_replacement(store, candidate_id)
    cluster = store.load_cluster()
    if cluster is None:
        raise ValueError("Clusterzustand fehlt; Standby-Wechsel gesperrt.")
    journal = begin_switch(store.private_dir, cluster_id=cluster.cluster_id,
                           old_id=checked["old_id"], new_id=checked["new_id"],
                           epoch=cluster.master_epoch, revision=cluster.backup_revision)
    return {**checked, "phase": journal["phase"]}



def revoke_old_standby_for_replacement(store: Generation2Store) -> dict[str, str]:
    """Execute only the durable, retryable old-standby revocation phase.

    A failed acknowledgement leaves the journal at prepared.  No new standby
    is authorized here, and the cluster role is deliberately not committed.
    """
    from curnt.gen2.standby_switch_journal import read_switch, advance_switch
    pending = read_switch(store.private_dir)
    if pending is None:
        raise ValueError("Kein vorbereiteter Standby-Wechsel vorhanden.")
    if pending['phase'] == 'old_revoked':
        return {'phase': 'old_revoked', 'old_id': pending['old_id'], 'new_id': pending['new_id']}
    if pending['phase'] != 'prepared':
        raise ValueError("Standby-Wechsel ist nicht in der Entzugsphase.")
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or identity.device_id != cluster.active_master_id:
        raise ValueError("Standby-Entzug nur auf dem aktiven Master erlaubt.")
    if (cluster.cluster_id != pending['cluster_id'] or
            int(cluster.master_epoch) != int(pending['epoch']) or
            cluster.standby_master_id != pending['old_id']):
        raise ValueError("Clusterzustand hat sich seit der Vorbereitung verändert; Entzug gesperrt.")
    old = cluster.members.get(pending['old_id'])
    if old is None or not old.secret or old.reachable == 'unreachable' or not member_url(old):
        raise ValueError("Bisheriger Standby ist nicht authentifiziert erreichbar; Entzug gesperrt.")
    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    result = MasterNodeClient(authority, timeout=4.0).revoke_standby(old, pending['old_id'])
    if not isinstance(result, dict) or result.get('ok') is not True or not result.get('applied_id'):
        raise ValueError("Entzug der Standby-Berechtigung nicht bestätigt.")
    advanced = advance_switch(store.private_dir, old_id=pending['old_id'], new_id=pending['new_id'],
                              expected_phase='prepared', next_phase='old_revoked')
    return {'phase': advanced['phase'], 'old_id': advanced['old_id'], 'new_id': advanced['new_id']}



def validate_new_standby_baseline(store: Generation2Store) -> dict[str, object]:
    """Fail-closed local baseline readiness check after old standby revocation.

    Does not authorize the candidate, send data, mutate roles or advance the
    journal. A full baseline must still be acknowledged before role commit.
    """
    from curnt.gen2.standby_switch_journal import read_switch
    from curnt.gen2.disaster_recovery import inspect_snapshot
    pending = read_switch(store.private_dir)
    if pending is None or pending['phase'] != 'old_revoked':
        raise ValueError('Neue Ausgangssicherung erst nach bestätigtem Standby-Entzug zulässig.')
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or identity.device_id != cluster.active_master_id:
        raise ValueError('Ausgangssicherung nur auf dem aktiven Master zulässig.')
    if (cluster.cluster_id != pending['cluster_id'] or
            int(cluster.master_epoch) != int(pending['epoch']) or
            cluster.standby_master_id != pending['old_id']):
        raise ValueError('Clusterzustand weicht vom Standby-Wechseljournal ab.')
    candidate = cluster.members.get(pending['new_id'])
    if candidate is None or not candidate.secret or candidate.reachable == 'unreachable' or not member_url(candidate):
        raise ValueError('Neuer Standby ist nicht gekoppelt und erreichbar.')
    if not NodeCapabilities.from_raw(candidate.capabilities).system.raw.get('standby_capable', False):
        raise ValueError('Neuer Standby unterstützt die Rolle nicht.')
    # Do not read a stale revision from the original prepare phase: battery
    # measurements can keep arriving throughout the switch.
    revision = max(1, int(cluster.backup_revision or 0))
    snapshot = create_snapshot(store.private_dir, revision=revision, version=VERSION)
    metadata = inspect_snapshot(snapshot)
    if int(metadata['revision']) != revision:
        raise ValueError('Snapshot-Revision stimmt nicht mit dem aktuellen Master überein.')
    # The battery writer may increment the revision while the ZIP is being
    # assembled. Never advertise a baseline that is already obsolete.
    latest = store.load_cluster()
    if (latest is None or latest.cluster_id != pending['cluster_id'] or
            latest.active_master_id != identity.device_id or
            latest.standby_master_id != pending['old_id'] or
            int(latest.master_epoch) != int(pending['epoch']) or
            int(latest.backup_revision or 0) != revision):
        raise ValueError('Masterzustand hat sich während der Ausgangssicherung geändert; erneut prüfen.')
    return {'phase': pending['phase'], 'new_id': pending['new_id'],
            'revision': revision, 'snapshot_bytes': len(snapshot),
            'snapshot_sha256': hashlib.sha256(snapshot).hexdigest()}



def transfer_new_standby_baseline(store: Generation2Store) -> dict[str, object]:
    """Authorize the replacement and verify its exact initial DR payload.

    This deliberately does not commit cluster roles. If the network drops after
    delivery, repeating the phase is safe; a newer battery revision forces a
    fresh baseline before the journal can advance.
    """
    from curnt.gen2.standby_switch_journal import read_switch, advance_switch, update_baseline_evidence
    from curnt.gen2.disaster_recovery import inspect_snapshot
    pending = read_switch(store.private_dir)
    if pending is None or pending['phase'] not in ('old_revoked', 'new_baseline_confirmed', 'commit_intent'):
        raise ValueError('Keine bestätigte Standby-Entzugsphase vorhanden.')
    identity = store.node_identity()
    cluster = store.load_cluster()
    if (identity is None or cluster is None or identity.device_id != cluster.active_master_id or
            cluster.cluster_id != pending['cluster_id'] or
            cluster.standby_master_id != pending['old_id'] or
            int(cluster.master_epoch) != int(pending['epoch'])):
        raise ValueError('Clusterzustand passt nicht zum Standby-Wechseljournal.')
    candidate = cluster.members.get(pending['new_id'])
    if (candidate is None or not candidate.secret or candidate.reachable == 'unreachable' or
            not member_url(candidate) or
            not NodeCapabilities.from_raw(candidate.capabilities).system.raw.get('standby_capable', False)):
        raise ValueError('Neuer Standby ist nicht gekoppelt, erreichbar und standbyfähig.')
    revision = max(1, int(cluster.backup_revision or 0))
    # Candidate must receive a snapshot in which *it* is the standby. Never
    # modify the live master's cluster.json while preparing this payload.
    target_cluster = cluster.to_mapping()
    target_cluster['standby_master_id'] = pending['new_id']
    for member in target_cluster['members']:
        if member['device_id'] == pending['old_id']:
            member['role'] = 'satellite'
            member['standby_authorized_id'] = ''
        elif member['device_id'] == pending['new_id']:
            member['role'] = 'standby'
            member['standby_authorized_id'] = pending['new_id']
    snapshot = create_snapshot(store.private_dir, revision=revision, version=VERSION, cluster_override=target_cluster, include_statistics=getattr(candidate, "version", "") == VERSION)
    if int(inspect_snapshot(snapshot).get('revision', 0)) != revision:
        raise ValueError('Ungültige Revision der Ausgangssicherung.')
    digest = hashlib.sha256(snapshot).hexdigest()
    def assert_current() -> None:
        latest = store.load_cluster()
        if (latest is None or latest.cluster_id != pending['cluster_id'] or
                latest.active_master_id != identity.device_id or
                latest.standby_master_id != pending['old_id'] or
                int(latest.master_epoch) != int(pending['epoch']) or
                int(latest.backup_revision or 0) != revision):
            raise ValueError('Messdaten oder Masterzustand haben sich geändert; Ausgangssicherung erneut übertragen.')
    assert_current()
    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    client = MasterNodeClient(authority, timeout=5.0)
    # The old standby was already explicitly revoked and confirmed. A retry of
    # this grant must be safe even after a lost response.
    client.authorize_standby(candidate, pending['new_id'], member_url(candidate))
    result = client.standby_backup(candidate, snapshot, revision)
    if result.get('snapshot_sha256') != digest:
        raise ValueError('Empfänger hat den Inhalt der Ausgangssicherung nicht bestätigt.')
    assert_current()
    if pending['phase'] == 'old_revoked':
        advance_switch(store.private_dir, old_id=pending['old_id'], new_id=pending['new_id'],
                       expected_phase='old_revoked', next_phase='new_baseline_confirmed',
                       evidence={'baseline_revision': revision, 'baseline_sha256': digest})
    else:
        update_baseline_evidence(store.private_dir, old_id=pending['old_id'],
                                 new_id=pending['new_id'], revision=revision, digest=digest)
    return {'phase': 'new_baseline_confirmed', 'revision': revision, 'snapshot_sha256': digest,
            'new_id': pending['new_id']}



def verify_standby_replacement_commit_readiness(store: Generation2Store) -> dict[str, object]:
    """Read-only final gate; never changes cluster roles or grants.

    A confirmed baseline is not current if new battery measurements have
    arrived since the acknowledgement. This prevents committing stale data.
    """
    from curnt.gen2.standby_switch_journal import read_switch
    pending = read_switch(store.private_dir)
    if pending is None or pending['phase'] != 'new_baseline_confirmed':
        raise ValueError('Ausgangssicherung noch nicht bestätigt; Abschluss gesperrt.')
    identity = store.node_identity()
    cluster = store.load_cluster()
    if (identity is None or cluster is None or
            identity.device_id != cluster.active_master_id or
            cluster.cluster_id != pending['cluster_id'] or
            cluster.standby_master_id != pending['old_id'] or
            int(cluster.master_epoch) != int(pending['epoch'])):
        raise ValueError('Clusterzustand passt nicht zum Wechseljournal; Abschluss gesperrt.')
    revision = pending.get('baseline_revision')
    digest = pending.get('baseline_sha256')
    if (not isinstance(revision, int) or revision < 1 or
            not isinstance(digest, str) or len(digest) != 64 or
            any(c not in '0123456789abcdef' for c in digest)):
        raise ValueError('Bestätigter Sicherungsnachweis fehlt; erneut übertragen.')
    if int(cluster.backup_revision or 0) != revision:
        raise ValueError('Neue Messdaten seit Sicherungsbestätigung; erneut übertragen.')
    old = cluster.members.get(pending['old_id'])
    new = cluster.members.get(pending['new_id'])
    if old is None or new is None or not new.secret or new.reachable == 'unreachable':
        raise ValueError('Standby-Mitglieder nicht mehr vollständig vorhanden oder erreichbar.')
    return {'phase': pending['phase'], 'old_id': pending['old_id'],
            'new_id': pending['new_id'], 'revision': revision, 'snapshot_sha256': digest}


def _block_during_standby_switch(store: Generation2Store) -> None:
    from curnt.gen2.standby_switch_journal import read_switch
    pending = read_switch(store.private_dir)
    if pending is not None and pending["phase"] != "committed":
        raise ValueError("Standby-Wechsel läuft: andere Rollenänderungen sind gesperrt.")


def configure_standby(store: Generation2Store, standby_device_id: str) -> int:
    """Authorize exactly one already paired full Pi as passive standby.

    Reachable nodes learn the standby immediately. Offline nodes are deliberately
    not a blocker: they receive the same trust update on their next authenticated
    HELLO, exactly as agreed for Generation 2.
    """
    _block_during_standby_switch(store)
    identity = store.node_identity(); cluster = store.load_cluster()
    if identity is None or cluster is None or cluster.active_master_id != identity.device_id:
        raise ValueError("Diese Aktion ist nur auf dem aktiven Master verfügbar.")
    standby_device_id = str(standby_device_id).strip()
    candidate = cluster.members.get(standby_device_id)
    if candidate is None or standby_device_id == identity.device_id:
        raise ValueError("Ungültiger Standby-Kandidat.")
    system_caps = NodeCapabilities.from_raw(candidate.capabilities).system.raw
    if not bool(system_caps.get("standby_capable", False)):
        raise ValueError("Dieses CURNT kann nicht als Standby-Master verwendet werden.")
    if cluster.standby_master_id and cluster.standby_master_id != standby_device_id:
        raise ValueError("Es ist bereits ein anderer Standby-Master eingerichtet.")
    if not candidate.secret or candidate.reachable == "unreachable":
        raise ValueError("Der Standby muss für die Ersteinrichtung erreichbar sein.")

    if not cluster.authority_secret:
        cluster.authority_secret = secrets.token_urlsafe(32)
    cluster.standby_master_id = standby_device_id
    candidate.role = "standby"
    cluster.backup_revision += 1
    # Make the active master address useful inside the snapshot as well.
    active_member = cluster.members.get(identity.device_id)
    if active_member is not None and not active_member.host:
        active_member.host = socket.gethostname().strip() + ".local"
        active_member.port = 47772
    store.save_cluster(cluster)

    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    client = MasterNodeClient(authority, timeout=4.0)
    standby_url = member_url(candidate)
    if not standby_url:
        raise ValueError("Für den Standby ist keine erreichbare Adresse bekannt.")
    # Reachable nodes learn the standby now. Offline nodes keep their existing
    # trust and are updated on their next authenticated HELLO.
    for device_id, member in list(cluster.members.items()):
        if device_id == identity.device_id or not member.secret:
            continue
        if member.reachable == "unreachable":
            continue
        try:
            client.authorize_standby(member, standby_device_id, standby_url)
            def confirmed(current: ClusterState, did=device_id) -> None:
                current.record_authenticated_contact(did)
                current.members[did].standby_authorized_id = standby_device_id
            store.mutate_cluster(confirmed)
        except Exception:
            try:
                store.mutate_cluster(lambda current, did=device_id: current.mark_unreachable(did) or None)
            except Exception:
                pass
    send_backup(store, force=True)
    return store.load_cluster().backup_revision



def send_backup(store: Generation2Store, *, force: bool = False, now: float | None = None) -> bool:
    with _BACKUP_LOCK, guard(store.private_dir, "transport"):
        return _send_backup_locked(store, force=force, now=now)


def _send_backup_locked(store: Generation2Store, *, force: bool = False, now: float | None = None) -> bool:
    identity = store.node_identity(); cluster = store.load_cluster()
    if identity is None or cluster is None or cluster.active_master_id != identity.device_id or not cluster.standby_master_id:
        return False
    standby = cluster.members.get(cluster.standby_master_id)
    if standby is None or not standby.secret or standby.reachable == "unreachable":
        return False
    current = float(time.time() if now is None else now)
    daily_due = not cluster.standby_backup_time or current - cluster.standby_backup_time >= 86400
    # Never leave fresh measurements waiting for the daily snapshot.
    # Housekeeping already runs no more often than once per minute.
    revision_dirty = cluster.backup_revision > cluster.standby_confirmed_backup_revision
    if not force and not (daily_due or revision_dirty):
        return False
    revision = max(1, cluster.backup_revision)
    if cluster.backup_revision <= 0:
        store.mutate_cluster(lambda value: setattr(value, "backup_revision", revision))
        cluster = store.load_cluster() or cluster
    # Battery-only changes use authenticated append-only deltas after a confirmed
    # full baseline. Configuration changes always require a full snapshot.
    if (not force and not daily_due and cluster.battery_only_revision == revision
            and cluster.standby_confirmed_backup_revision > 0):
        from curnt.gen2.battery_delta import (
            create_delta, save_confirmed_cursor, cursor_after_delta, delta_has_pending,
        )
        authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
        client = MasterNodeClient(authority, timeout=5.0)
        # A bounded number of chunks per housekeeping pass prevents a large
        # backlog from monopolizing the master event loop.
        transferred = False
        for _ in range(4):
            payload = create_delta(store.private_dir, revision=revision)
            client.battery_delta(standby, payload, revision)
            save_confirmed_cursor(store.private_dir, cursor_after_delta(store.private_dir, payload))
            transferred = True
            if not delta_has_pending(store.private_dir):
                def delta_confirmed(value: ClusterState) -> None:
                    value.standby_confirmed_backup_revision = max(value.standby_confirmed_backup_revision, revision)
                    value.record_authenticated_contact(standby.device_id, now=current)
                store.mutate_cluster(delta_confirmed)
                return True
        # Keep revision dirty until the entire backlog has been acknowledged.
        return transferred
    snapshot = create_snapshot(store.private_dir, revision=revision, version=VERSION, include_statistics=standby.version == VERSION)
    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    MasterNodeClient(authority, timeout=5.0).standby_backup(standby, snapshot, revision)
    def confirmed(value: ClusterState) -> None:
        value.standby_confirmed_backup_revision = revision
        value.standby_backup_time = current
        value.record_authenticated_contact(standby.device_id, now=current)
    store.mutate_cluster(confirmed)
    from curnt.gen2.battery_delta import save_confirmed_cursor, cursor_from_snapshot
    save_confirmed_cursor(store.private_dir, cursor_from_snapshot(snapshot))
    return True


def note_master_change(store: Generation2Store, *, critical: bool = False) -> int:
    """Mark master-owned state changed; critical changes are backed up immediately."""
    revision = mark_backup_dirty(store)
    if critical and revision:
        try:
            send_backup(store, force=True)
        except Exception:
            # The desired revision remains dirty and will be delivered on the
            # next standby HELLO/daily backup window.
            pass
    return revision



def handover_to_standby(store: Generation2Store) -> tuple[str, str, int, list[str]]:
    with _BACKUP_LOCK, guard(store.private_dir, "transport"):
        return _handover_locked(store)


def _handover_locked(store: Generation2Store) -> tuple[str, str, int, list[str]]:
    """Perform a planned active-master -> authorized-standby handover.

    Unlike disaster takeover this is initiated by the current active master and
    requires the standby to be reachable and to own a confirmed current DR backup.
    """
    _block_during_standby_switch(store)
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or cluster.active_master_id != identity.device_id:
        raise ValueError("Diese Aktion ist nur auf dem aktiven Master verfügbar.")
    standby_id = str(cluster.standby_master_id or "").strip()
    if not standby_id:
        raise ValueError("Es ist kein Standby-Master eingerichtet.")
    standby = cluster.members.get(standby_id)
    if standby is None or standby.reachable == "unreachable" or not standby.secret:
        raise ValueError("Der Standby muss für die Masterübergabe erreichbar sein.")

    if standby.version != VERSION:
        raise ValueError("Für die vollständige Statistikübergabe müssen beide Master dieselbe aktuelle CURNT-Version verwenden.")
    standby_url = member_url(standby)
    if not standby_url or not cluster.authority_secret:
        raise ValueError("Die sichere Master-Peer-Verbindung zum Standby ist nicht verfügbar.")
    old_active = identity.device_id
    old_epoch = int(cluster.master_epoch)
    new_epoch = old_epoch + 1
    # Reverse backup needs a valid pairing secret on the former master.
    def prepare(value):
        old = value.members[old_active]
        if not old.secret or old.secret == "local":
            old.secret = secrets.token_urlsafe(32)
        if not old.host:
            old.host = socket.gethostname().strip() + ".local"
        old.version = VERSION
        value.backup_revision = max(1, value.backup_revision + 1)
        value.battery_only_revision = 0
    with guard(store.private_dir, "authority"):
        cluster, _ = store.mutate_cluster(prepare)
        revision = cluster.backup_revision
        fingerprint = handover_statistics_fingerprint(store.private_dir)
    snapshot = create_snapshot(store.private_dir, revision=revision, version=VERSION, cluster_override=cluster.to_mapping())
    digest = hashlib.sha256(snapshot).hexdigest()
    def check_current():
        current = store.load_cluster()
        if (current is None or current.master_epoch != old_epoch or current.active_master_id != old_active or current.standby_master_id != standby_id or current.backup_revision != revision or handover_statistics_fingerprint(store.private_dir) != fingerprint):
            raise ValueError("Masterzustand oder Statistiken seit finaler Sicherung geändert; Übergabe erneut versuchen.")
    check_current()
    result = MasterNodeClient(Authority(cluster.cluster_id, old_active, old_epoch), timeout=15.0).standby_backup(standby, snapshot, revision)
    if result.get("snapshot_sha256") != digest or int(result.get("applied_revision", 0)) != revision:
        raise ValueError("Finale Übergabesicherung vom Standby nicht vollständig bestätigt.")
    peer = MasterPeerClient(cluster_id=cluster.cluster_id, device_id=old_active, authority_secret=cluster.authority_secret, timeout=4.0)
    with guard(store.private_dir, "authority"):
        check_current()
        try:
            peer.handover(standby_url, old_active_master_id=old_active, new_active_master_id=standby_id, new_epoch=new_epoch, backup_revision=revision, snapshot_sha256=digest)
        except Exception as original:
            # A lost ACK is not a failed promotion. Verify the signed peer status.
            try:
                status = peer.hello(standby_url, old_epoch)
            except Exception as error:
                raise ValueError("Übergabestatus unklar: Ziel und Quelle vor weiterer Aktion prüfen.") from error
            if (status.get("active_master_id"), int(status.get("master_epoch", 0))) != (standby_id, new_epoch):
                raise original
        def demote(value):
            if not value.accept_authority(active_master_id=standby_id, standby_master_id=old_active, epoch=new_epoch):
                raise ValueError("Lokaler Authority-Wechsel abgelehnt.")
            _normalize_authority_metadata(value)
            value.standby_confirmed_backup_revision = 0
            value.standby_backup_time = 0
            value.battery_only_revision = 0
        cluster, _ = store.mutate_cluster(demote)
        store.update_node_trust(role="standby", cluster_id=cluster.cluster_id, active_master_id=standby_id, standby_master_id=old_active, master_epoch=new_epoch, secret=cluster.members[old_active].secret, master_callback_url=standby_url)
        marker = store.private_dir / "apply_request"
        marker.write_text(f"handover:{new_epoch}\n", encoding="utf-8")
        marker.chmod(0o600)

    failures: list[str] = []
    old_authority = Authority(cluster.cluster_id, old_active, old_epoch)
    client = MasterNodeClient(old_authority, timeout=4.0)
    for device_id, member in cluster.members.items():
        if device_id in {old_active, standby_id} or not member.secret or member.reachable == "unreachable":
            continue
        try:
            client.authority_transition(
                member,
                new_active_master_id=standby_id,
                new_standby_master_id=old_active,
                new_epoch=new_epoch,
            )
        except Exception:
            failures.append(device_id)

    return old_active, standby_id, new_epoch, failures




def remove_offline_standby(store: Generation2Store) -> str:
    """Forget exactly the configured dead standby without touching the active master."""
    _block_during_standby_switch(store)
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or cluster.active_master_id != identity.device_id:
        raise ValueError("Diese Aktion ist nur auf dem aktiven Master verfügbar.")
    standby_id = str(cluster.standby_master_id or "").strip()
    if not standby_id:
        raise ValueError("Es ist kein Standby-Master eingetragen.")
    standby = cluster.members.get(standby_id)
    if standby is None:
        raise ValueError("Der eingetragene Standby fehlt im Verbundzustand.")
    if standby.reachable != "unreachable":
        raise ValueError("Ein erreichbarer Standby darf nicht entfernt werden.")

    cluster.members.pop(standby_id, None)
    cluster.standby_master_id = ""
    cluster.standby_confirmed_backup_revision = 0
    cluster.standby_backup_time = 0.0
    store.save_cluster(cluster)
    store.archive_display(standby_id)
    return standby_id


def takeover(store: Generation2Store) -> tuple[str, str, int, list[str]]:
    """Perform the explicit manual standby takeover; no leader election."""
    identity = store.node_identity(); cluster = store.load_cluster(); node = store.load_node()
    if identity is None or cluster is None or cluster.standby_master_id != identity.device_id:
        raise ValueError("Dieses CURNT ist nicht der autorisierte Standby-Master.")
    trust = node.get("trust", {}) if isinstance(node.get("trust", {}), dict) else {}
    # A restored cluster.json is never sufficient authority for takeover.
    # The node's own pairing/trust record must explicitly authorize itself.
    if str(trust.get("standby_master_id", "")).strip() != identity.device_id:
        if str(trust.get("standby_revoked_id", "")).strip() == identity.device_id:
            raise ValueError("Standby-Autorisierung wurde entzogen; Notfallübernahme gesperrt.")
        raise ValueError("Lokale Standby-Autorisierung fehlt; Notfallübernahme gesperrt.")
    state = dict(node.get("state", {})) if isinstance(node.get("state", {}), dict) else {}
    received = int(state.get("standby_received_revision", 0) or 0)
    if received < max(1, cluster.backup_revision):
        raise ValueError("Das letzte Disaster-Recovery-Backup ist auf diesem Standby noch nicht bestätigt.")
    old_active = cluster.active_master_id
    old_epoch = cluster.master_epoch
    _, new_active, new_epoch = cluster.takeover(identity.device_id)
    _normalize_authority_metadata(cluster)
    store.save_cluster(cluster)
    store.update_node_trust(
        role="active", cluster_id=cluster.cluster_id, active_master_id=new_active,
        standby_master_id=old_active, master_epoch=new_epoch,
    )

    failures: list[str] = []
    old_authority = Authority(cluster.cluster_id, old_active, old_epoch)
    client = MasterNodeClient(old_authority, timeout=4.0)
    for device_id, member in cluster.members.items():
        if device_id in {identity.device_id, old_active} or not member.secret:
            continue
        try:
            client.authority_transition(
                member, new_active_master_id=identity.device_id,
                new_standby_master_id=old_active, new_epoch=new_epoch,
            )
        except Exception:
            failures.append(device_id)

    # The former active master is a special peer, not an ordinary satellite.
    # If reachable, demote it immediately using the authority secret that was
    # provisioned before the disaster. If it is offline, it learns the newer
    # epoch during the one-shot peer conversation on its next boot.
    old_member = cluster.members.get(old_active)
    old_url = member_url(old_member) if old_member is not None else ""
    if old_url and cluster.authority_secret:
        try:
            MasterPeerClient(
                cluster_id=cluster.cluster_id, device_id=identity.device_id,
                authority_secret=cluster.authority_secret, timeout=4.0,
            ).takeover(
                old_url, old_active_master_id=old_active,
                new_active_master_id=identity.device_id, new_epoch=new_epoch,
            )
        except Exception:
            failures.append(old_active)
    elif old_active:
        failures.append(old_active)

    # Authority itself is master-owned state. Create a fresh DR revision and,
    # when the former active is reachable, synchronize it immediately to the
    # new standby. HELLO reconciliation remains the fallback for an offline peer.
    try:
        mark_backup_dirty(store)
        send_backup(store, force=True)
    except Exception:
        pass

    # Runtime role changes on this full Pi through the existing root-owned
    # restart path. This is an authority transition, not a configuration Apply.
    marker = store.private_dir / "apply_request"
    marker.write_text(f"takeover:{new_epoch}\n", encoding="utf-8")
    marker.chmod(0o600)
    return old_active, new_active, new_epoch, failures



def reconcile_peer_on_boot(store: Generation2Store) -> bool:
    """One authenticated boot conversation lets a former master learn a higher epoch."""
    identity = store.node_identity(); cluster = store.load_cluster()
    if identity is None or cluster is None or not cluster.authority_secret:
        return False
    if identity.device_id not in {cluster.active_master_id, cluster.standby_master_id}:
        return False
    peer_id = cluster.standby_master_id if identity.device_id == cluster.active_master_id else cluster.active_master_id
    peer = cluster.members.get(peer_id)
    if peer is None or not peer.host:
        return False
    url = str(peer.host)
    if "://" not in url: url = "http://" + url
    tail = url.rsplit("/", 1)[-1]
    if ":" not in tail: url = url.rstrip("/") + f":{peer.port}"
    try:
        result = MasterPeerClient(
            cluster_id=cluster.cluster_id, device_id=identity.device_id,
            authority_secret=cluster.authority_secret, timeout=3.0,
        ).hello(url, cluster.master_epoch)
    except Exception:
        return False
    epoch = int(result.get("master_epoch", 0) or 0)
    if epoch <= cluster.master_epoch:
        return False
    if not cluster.accept_authority(
        active_master_id=str(result.get("active_master_id", "")),
        standby_master_id=str(result.get("standby_master_id", "")), epoch=epoch,
    ):
        return False
    store.save_cluster(cluster)
    role = "active" if cluster.active_master_id == identity.device_id else "standby"
    store.update_node_trust(role=role, active_master_id=cluster.active_master_id, standby_master_id=cluster.standby_master_id, master_epoch=cluster.master_epoch)
    return True


def commit_standby_replacement(store: Generation2Store) -> dict[str, object]:
    """Finish a verified replacement, or reconcile a crash after the cluster write.

    The old standby's local grant must already have been revoked. The new
    standby has already received and acknowledged a baseline with its future
    role. Cluster state is changed only under the store's exclusive lock.
    """
    from curnt.gen2.standby_switch_journal import read_switch, advance_switch, record_commit_intent
    pending = read_switch(store.private_dir)
    if pending is None:
        raise ValueError('Kein Standby-Wechsel vorbereitet.')
    identity = store.node_identity()
    cluster = store.load_cluster()
    if identity is None or cluster is None or identity.device_id != cluster.active_master_id:
        raise ValueError('Abschluss nur auf dem aktiven Master möglich.')
    if cluster.cluster_id != pending['cluster_id'] or cluster.master_epoch != pending['epoch']:
        raise ValueError('Clusterautorität hat sich geändert; Abschluss gesperrt.')
    old_id, new_id = pending['old_id'], pending['new_id']
    if pending['phase'] == 'committed':
        if cluster.standby_master_id != new_id:
            raise ValueError('Abgeschlossenes Journal widerspricht dem Cluster.')
        return {'phase': 'committed', 'old_id': old_id, 'new_id': new_id}
    if pending['phase'] == 'new_baseline_confirmed':
        record_commit_intent(store)
        pending = read_switch(store.private_dir)
    if pending['phase'] != 'commit_intent':
        raise ValueError('Standby-Sicherung nicht bestätigt; Abschluss gesperrt.')
    if cluster.standby_master_id == old_id:
        def change(current: ClusterState) -> None:
            if (current.cluster_id != pending['cluster_id'] or
                    current.active_master_id != identity.device_id or
                    current.master_epoch != pending['epoch'] or
                    current.standby_master_id != old_id or
                    current.backup_revision != pending['baseline_revision']):
                raise ValueError('Cluster oder Messdaten seit der Sicherung verändert; erneut abgleichen.')
            current.standby_master_id = new_id
            current.members[old_id].role = 'satellite'
            current.members[old_id].standby_authorized_id = ''
            current.members[new_id].role = 'standby'
            current.members[new_id].standby_authorized_id = new_id
            # Force a new backup of the post-commit cluster configuration.
            current.backup_revision += 1
            current.battery_only_revision = 0
            current.standby_confirmed_backup_revision = 0
        store.mutate_cluster(change)
    elif cluster.standby_master_id != new_id:
        raise ValueError('Unerwarteter Standby-Zustand; manuelle Prüfung nötig.')
    # The cluster write may have completed before a crash. Never repeat it.
    advance_switch(store.private_dir, old_id=old_id, new_id=new_id,
                   expected_phase='commit_intent', next_phase='committed')
    # A missing acknowledgement here must not undo the already committed role.
    # Node trust updates are retryable; offline nodes learn the authority on HELLO.
    return {'phase': 'committed', 'old_id': old_id, 'new_id': new_id}


def run_standby_replacement(store: Generation2Store, candidate_id: str) -> dict[str, object]:
    """Resume an existing journal or run a newly prepared switch to completion."""
    from curnt.gen2.standby_switch_journal import read_switch
    pending = read_switch(store.private_dir)
    if pending is None:
        prepare_standby_replacement(store, candidate_id)
        pending = read_switch(store.private_dir)
    if pending['new_id'] != candidate_id:
        raise ValueError('Anderes Zielgerät im laufenden Wechseljournal.')
    if pending['phase'] == 'prepared':
        revoke_old_standby_for_replacement(store)
        pending = read_switch(store.private_dir)
    # A crash can occur after the cluster role is persisted but before the
    # journal advances. In that state a baseline retry is invalid: the live
    # cluster already names the new standby, while baseline transfer requires
    # the old standby. Reconcile the durable commit first.
    cluster_before_commit = store.load_cluster()
    role_already_written = (
        pending['phase'] == 'commit_intent'
        and cluster_before_commit is not None
        and cluster_before_commit.standby_master_id == pending['new_id']
    )
    if pending['phase'] in ('old_revoked', 'new_baseline_confirmed', 'commit_intent') and not role_already_written:
        transfer_new_standby_baseline(store)
        pending = read_switch(store.private_dir)
    committed = commit_standby_replacement(store)
    cluster = store.load_cluster()
    identity = store.node_identity()
    if cluster is None or identity is None:
        raise ValueError('Cluster nach Standby-Wechsel nicht lesbar.')
    new_id = committed['new_id']
    standby = cluster.members.get(new_id)
    if standby is None or not member_url(standby):
        raise ValueError('Neuer Standby hat keine gültige Adresse.')
    authority = Authority(cluster.cluster_id, identity.device_id, cluster.master_epoch)
    client = MasterNodeClient(authority, timeout=4.0)
    pending_nodes = []
    for did, member in cluster.members.items():
        if did in (identity.device_id, new_id) or not member.secret:
            continue
        if member.reachable == 'unreachable':
            pending_nodes.append(did)
            continue
        try:
            client.authorize_standby(member, new_id, member_url(standby))
            store.mutate_cluster(lambda c, device_id=did: setattr(c.members[device_id], 'standby_authorized_id', new_id))
        except Exception:
            pending_nodes.append(did)
    # The post-commit cluster state must be backed up as well; a baseline with
    # the old role is not sufficient proof of completed synchronization.
    backup_ok = send_backup(store, force=True)
    committed['backup_confirmed'] = bool(backup_ok)
    committed['pending_nodes'] = pending_nodes
    return committed
