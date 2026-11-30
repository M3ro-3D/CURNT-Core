#!/usr/bin/env python3
"""Regression checks for rc90 topology/config hot-path I/O and allocations."""
from __future__ import annotations

from tempfile import TemporaryDirectory
from types import SimpleNamespace

from curnt.display_manager import DisplayManager
from curnt.gen2.config_partition import global_config_only
from curnt.gen2.state import ClusterMember, ClusterState, Generation2Store


class MustNotCopy:
    def __deepcopy__(self, memo):
        raise AssertionError("discarded per-display root was deep-copied")


class FakeHardware:
    def capabilities(self):
        return {
            "display": {"panel": "waveshare_7in5_v2", "orientation": "portrait"},
            "lighting": {"present": False, "type": "none", "addressable": False},
            "input": {"present": False, "inputs": []},
        }


class FakeStore:
    def __init__(self):
        self.identity = SimpleNamespace(device_id="local", name="Local", room="Room")
        self.hardware = FakeHardware()
        self.cluster_calls = 0
        self.display_calls = []
        self.role_clusters = []
        self.cluster = ClusterState(
            cluster_id="cluster",
            active_master_id="local",
            members={
                "remote": ClusterMember(
                    device_id="remote", name="Remote", room="Other", role="satellite",
                    secret="secret", reachable="reachable",
                    capabilities={"display": {"panel": "waveshare_7in5_v2", "orientation": "portrait"}},
                )
            },
        )

    def require_node(self):
        return self.identity, self.hardware, {}, {}

    def require_display_config(self, device_id):
        self.display_calls.append(str(device_id))
        return {"display": {"enabled": True}, "modules": {}}

    def load_cluster(self):
        self.cluster_calls += 1
        return self.cluster

    def local_role(self, *, cluster=None):
        self.role_clusters.append(cluster)
        assert cluster is self.cluster
        return "active"


def main() -> int:
    # Global partition must never clone roots that it will discard immediately.
    source = {"language": "de", "modules": MustNotCopy(), "entities": MustNotCopy()}
    assert global_config_only(source) == {"language": "de"}

    # One topology pass: one cluster read, one local DisplayConfig read, one
    # remote DisplayConfig read. The local config must not be loaded twice just
    # to inspect display.enabled and then build the target.
    fake = FakeStore()
    manager = DisplayManager(fake, {"language": "de", "modules": {"weather": {"enabled": True}}})
    fake.cluster_calls = 0
    fake.display_calls.clear()
    targets = manager.targets()
    assert [item.device_id for item in targets] == ["local", "remote"]
    assert fake.cluster_calls == 1, fake.cluster_calls
    assert fake.display_calls == ["local", "remote"], fake.display_calls
    assert fake.role_clusters == [fake.cluster]

    # Generation2Store.local_role itself must read node.json only once and may
    # reuse a caller-owned cluster snapshot without loading cluster.json again.
    with TemporaryDirectory(prefix="curnt-hotpath-") as temporary:
        store = Generation2Store(temporary)
        node_calls = 0
        cluster_calls = 0
        node = {"identity": {"device_id": "local"}, "trust": {}}
        cluster = ClusterState(cluster_id="cluster", active_master_id="local")

        def load_node():
            nonlocal node_calls
            node_calls += 1
            return node

        def load_cluster():
            nonlocal cluster_calls
            cluster_calls += 1
            return cluster

        store.load_node = load_node  # type: ignore[method-assign]
        store.load_cluster = load_cluster  # type: ignore[method-assign]
        assert store.local_role() == "active"
        assert node_calls == 1 and cluster_calls == 1, (node_calls, cluster_calls)
        assert store.local_role(cluster=cluster) == "active"
        assert node_calls == 2 and cluster_calls == 1, (node_calls, cluster_calls)

    print("hotpath I/O contract: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
