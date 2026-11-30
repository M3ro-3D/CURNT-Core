from pathlib import Path
from tempfile import TemporaryDirectory
from curnt.gen2.state import ClusterMember, ClusterState
from curnt.gen2.standby import _normalize_authority_metadata

root = Path(__file__).resolve().parents[1]
post = (root/'curnt/web_post.py').read_text()
for route in ('/bluetooth/scan','/bluetooth/enable','/bluetooth/connect','/bluetooth/reconnect','/bluetooth/disconnect','/bluetooth/remove'):
    assert route in post.split('SYSTEM_PATHS =',1)[1].split('}',1)[0], route
    assert route in post.split('JSON_POST_PATHS =',1)[1].split('}',1)[0], route

cluster = ClusterState(
    cluster_id='c', active_master_id='mod', standby_master_id='jarvis', master_epoch=3,
    members={
        'mod': ClusterMember(device_id='mod', name='MoD', role='active', standby_authorized_id='mod'),
        'jarvis': ClusterMember(device_id='jarvis', name='J.A.R.V.I.S', role='standby', standby_authorized_id=''),
        'pink': ClusterMember(device_id='pink', name='Pink', role='satellite', standby_authorized_id=''),
    },
)
_normalize_authority_metadata(cluster)
assert cluster.members['mod'].standby_authorized_id == ''
assert cluster.members['jarvis'].standby_authorized_id == 'jarvis'
assert cluster.members['pink'].standby_authorized_id == ''
print('0.6.15rc13 bluetooth/standby contract: OK')
