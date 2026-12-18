from unittest.mock import patch
import json
from curnt.services import nfc_tags, room_targets, music_display_state, raumfeld_radio as radio, hue_ambient as hue, prusa_runtime as prusa
from curnt.models import EntityState

def test_nfc_mapping_once_and_tag_without_target():
    doc={'room_control_rooms':{'r':{'name':'R'}},'nfc_room_assignments':{'01020304':'r','01020305':'r','01020306':'r'},'nfc_tag_music_targets':{'01020304':'one','01020305':'two'},'room_music_targets':{'r':{'spotify_direct':'central'}}}
    with patch.object(nfc_tags,'global_room_assignments',wraps=nfc_tags.global_room_assignments) as count:
        assert nfc_tags.music_docks(doc)=={'01020304':'central','01020305':'central'}
        assert count.call_count==1
    with patch.object(nfc_tags,'global_room_assignments',wraps=nfc_tags.global_room_assignments) as count:
        assert room_targets.candidates(doc,'r')['spotify_direct']=={'one','two'}
        assert count.call_count==1

def test_nfc_legacy_migration_mapping_once():
    doc={'room_control_rooms':{'r':{'name':'R','docks':['01020304']}},'docks':{'01020304':'old'}}
    with patch.object(nfc_tags,'global_room_assignments',wraps=nfc_tags.global_room_assignments) as count:
        assert nfc_tags.music_docks(doc)=={'01020304':'old'}
        assert count.call_count==1

def test_web_music_reads_room_list_once(tmp_path):
    from curnt.services import spotify_runtime, raumfeld_multiroom
    with patch.object(radio,'all_rooms',return_value=['R']) as rooms,patch.object(radio,'shared_samples',return_value={}),patch.object(spotify_runtime,'read_snapshot',return_value={}),patch.object(raumfeld_multiroom,'enabled',return_value=False):
        rows=music_display_state.web_states(tmp_path,[],{'spotify':{'source':'S'}})
        assert rooms.call_count==1
        assert {x['entity_id'] for x in rows}=={'curnt.music_r','curnt.music_s'}

def test_prusa_scoped_state_does_not_iterate_catalogue(tmp_path):
    class NoScan(dict):
        def items(self):raise AssertionError('unnecessary catalogue scan')
    source=prusa.PrusaSource(tmp_path);state=EntityState('a','printing');source.states=NoScan(a=state,b=EntityState('b','idle'))
    assert source.get('a')==state and source.get('missing') is None
    assert source.snapshot({'a','missing'})=={'a':state}

def test_radio_only_writes_changed_samples_and_recovers_missing_file(tmp_path):
    from curnt.services import radio_browser, ard_sounds, dlna_radio
    import curnt.atomic_io as io
    source=radio.RadioStateSource(tmp_path);path=radio.snapshot_path(tmp_path)
    state={'playing':False,'title':'one'};samples={'R':(1,state)}
    with patch.object(radio,'enabled',return_value=False),patch.object(radio_browser,'enabled',return_value=False),patch.object(radio_browser,'configured',return_value=False),patch.object(ard_sounds,'enabled',return_value=False),patch.object(ard_sounds,'targets',return_value=[]),patch.object(ard_sounds,'refresh_if_due'),patch.object(radio_browser,'samples',side_effect=lambda *_:samples),patch.object(dlna_radio,'samples',return_value={}),patch.object(io,'atomic_write_json',wraps=io.atomic_write_json) as write:
        source.poll_once();source.poll_once();assert write.call_count==1
        samples['R']=(2,state);source.poll_once();assert write.call_count==2 and json.loads(path.read_text())['R'][0]==2
        samples.clear();source.poll_once();assert write.call_count==3 and json.loads(path.read_text())=={}
        path.unlink();source.poll_once();assert write.call_count==4

def test_hue_status_only_writes_changes(tmp_path):
    source=hue.HueAmbient(tmp_path,None);source.status={'R':'idle'}
    with patch.object(hue,'atomic_write_json',wraps=hue.atomic_write_json) as write:
        source._report();source._report();assert write.call_count==1
        source.status['R']='active';source._report();assert write.call_count==2
        source.status_path.unlink();source._report();assert write.call_count==3
