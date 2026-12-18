"""Request-local reuse: unchanged permissions, room labels and settings."""
import json
from types import SimpleNamespace
from unittest.mock import patch
from curnt import web_room_control
from curnt.services import badgeware as b, nfc_tags as n, android_nfc as a, room_control as rc, presto_settings as ps
import pytest

TOKEN='x'*32

def config(hardware='android'):
    return {'badgeware':{'phone':{'name':'Phone','token':TOKEN,'hardware':hardware,'application':'curnt_music','room_enabled':True,'fixed_room':'a','presto_music_target':'A','presto_room_targets':{'b':'B'},'room_access':['a','b'],'display_brightness':65,'caselights_enabled':True,'caselights_brightness':25,'nfc_reader_enabled':True}},'room_control_rooms':{k:{'name':k.upper(),'categories':[],'docks':[]} for k in ('a','b','c')},'nfc_room_assignments':{'01:02:03:04':'b','01020305':'b','01020306':'c','bad':'a'},'nfc_tag_music_targets':{'01020304':'Dock'},'nfc_tags':{'01020304':{'name':'Dock tag'}},'presto_timer_room_targets':{'a':'ha:media_player.a','b':'ha:media_player.b','c':'ha:media_player.c'},'nfc_retention_minutes':5}

@pytest.mark.parametrize('hardware',['android','presto','tufty'])
def test_room_page_reuses_permissions(tmp_path,hardware):
    p=tmp_path/'tufty_music.json';p.write_text(json.dumps(config(hardware)))
    with patch.object(b,'presto_room_choices',wraps=b.presto_room_choices) as calls:
        markup=web_room_control.body(p,'phone','csrf',ha_areas={})
    assert calls.call_count==(0 if hardware=='tufty' else 1)
    from bs4 import BeautifulSoup
    html=BeautifulSoup(markup,'html.parser')
    rooms={x['data-room-id']:x for x in html.select('.rc-room-shell')}
    assert set(rooms)=={'a','b','c'}
    assert 'Nicht zugeordnet' in rooms['c'].summary.get_text()
    if hardware!='tufty':
        assert 'Standardraum' in rooms['a'].summary.get_text()
        assert 'Raumwechsel erlaubt' in rooms['b'].summary.get_text()


def test_room_api_reuses_authenticated_key(tmp_path):
    p=tmp_path/'tufty_music.json';p.write_text(json.dumps(config('tufty')))
    responses=[]
    h=SimpleNamespace(path='/api/tufty/room/rooms',headers={'Authorization':'Bearer '+TOKEN},send_json=lambda data,status=200:responses.append((data,status)))
    with patch.object(b,'entries',wraps=b.entries) as entries:
        rc.handle(h,p,'GET',{})
    data,status=responses[0]
    assert status==200 and entries.call_count==3 # initial check, room authentication, settings
    assert data['brightness']==65 and data['caselights_brightness']==.25 and data['caselights_enabled']
    assert [r['id'] for r in data['rooms']]==['a','b']
    assert data['nfc_retention_minutes']==5


def test_nfc_normalizes_once_and_keeps_scope():
    doc=config()
    with patch.object(n,'normalize_uid',wraps=n.normalize_uid) as uid:
        assert n.room_assignments(doc,'phone',allowed={'b'})=={'01020304':'b','01020305':'b'}
        assert uid.call_count==4
    # Preserve pre-migration per-device behaviour as well.
    del doc['nfc_room_assignments'];doc['badgeware']['phone']['room_tag_assignments']={'01:02:03:04':'b','01020306':'c'}
    assert n.room_assignments(doc,'phone',allowed={'b'})=={'01020304':'b'}


def test_android_nfc_reuses_mapping_and_preserves_no_music():
    doc=config()
    with patch.object(n,'global_room_assignments',wraps=n.global_room_assignments) as calls:
        result=a.resolve(doc,'phone','01020304','b')
        assert calls.call_count==1
    assert result['music_target']=='Dock' and result['name']=='Dock tag'
    assert a.resolve(doc,'phone','01020305','b')['music_target']==''
    assert a.resolve(doc,'phone','01020306','c') is None
    assert a.resolve(doc,'phone','01020304','a') is None


def test_settings_reuses_choices_for_timer_without_expanding_scope():
    doc=config()
    with patch.object(b,'presto_room_choices',wraps=b.presto_room_choices) as calls:
        data=ps.snapshot(doc,'phone',doc['badgeware']['phone'],'b')
        assert calls.call_count==1
    assert data['room_id']=='b' and data['default_room_id']=='a' and data['music_target']=='B'
    assert [r['id'] for r in data['rooms']]==['a','b']
    assert [r['id'] for r in data['timer_rooms']]==['a','b']
    doc['presto_timer_room_targets']['b']=''
    assert [r['id'] for r in ps.snapshot(doc,'phone',doc['badgeware']['phone'])['timer_rooms']]==['a']
