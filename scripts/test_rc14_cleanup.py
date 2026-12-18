"""Request-local reuse, not a new cache or modified provider polling."""
from dataclasses import asdict
from unittest.mock import patch
from curnt.models import EntityState
from curnt.services import music_display_state as display, spotify_runtime, raumfeld_radio, raumfeld_multiroom, badgeware, nfc_tags, room_targets
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt import web_nfc_tags, web_setup, web_setup_aux_views as aux, web_setup_view_impl as view
from bs4 import BeautifulSoup
import pytest


def test_projection_reuses_supplied_state_even_when_empty_and_does_not_mutate_rooms(tmp_path):
    sources=['A']
    native=asdict(EntityState(DIRECT_ENTITY_ID,'playing',{'source':'B','media_title':'T','source_list':['B']}))
    with patch.object(spotify_runtime,'read_snapshot',side_effect=AssertionError('second read')),patch.object(raumfeld_radio,'all_rooms',side_effect=AssertionError('second read')),patch.object(raumfeld_radio,'shared_samples',return_value={}),patch.object(raumfeld_multiroom,'enabled',return_value=False):
        rows=display.web_states(tmp_path,[],{'spotify':{'source':'C'}},spotify_snapshot={'entity':native},radio_rooms=sources)
        assert {r['entity_id'] for r in rows}=={DIRECT_ENTITY_ID,'curnt.music_a','curnt.music_b','curnt.music_c'}
        assert sources==['A']
        assert display.web_states(tmp_path,[],{},spotify_snapshot={},radio_rooms=[])==[]


def test_browser_preview_reads_snapshot_once(tmp_path,monkeypatch):
    from curnt import web_preview
    from curnt.services import prusa_runtime
    from curnt.module_sdk.registry import ModuleRegistry
    p=tmp_path/'config.toml';monkeypatch.setattr(web_setup,'CONFIG_PATH',p);monkeypatch.setattr(web_setup,'MODULE_REGISTRY_PATH',tmp_path/'modules')
    native=asdict(EntityState(DIRECT_ENTITY_ID,'playing',{'source':'A','media_title':'T','source_list':['A']}))
    with patch.object(spotify_runtime,'read_snapshot',return_value={'entity':native}) as snapshot,patch.object(prusa_runtime,'read_snapshot',return_value=[]),patch.object(raumfeld_radio,'all_rooms',return_value=[]),patch.object(raumfeld_multiroom,'enabled',return_value=False),patch.object(web_preview,'render_browser_preview',return_value='preview') as render:
        assert web_setup._browser_display_preview('overview',{'local':{'language':'de'}},[])=='preview'
        assert snapshot.call_count==1
        assert next(row for row in render.call_args.args[2] if row['entity_id']==DIRECT_ENTITY_ID)['attributes']['media_title']=='T'


def test_system_and_integrations_share_snapshot(tmp_path,monkeypatch):
    p=tmp_path/'config.toml';p.write_text('[local]\nlanguage="de"\ntimezone="Europe/Berlin"\n');data={'local':{'language':'de','timezone':'Europe/Berlin'}}
    for mod in (aux,view):
        monkeypatch.setattr(mod,'CONFIG_PATH',p);monkeypatch.setattr(mod,'read_private',lambda:data)
    store=aux.store_for(p);device,*_=store.ensure_node(name='Master',room='');store.save_display(device.device_id,{})
    for integrations in (False,True):
        with patch.object(spotify_runtime,'read_snapshot',return_value={}) as snapshot,patch.object(aux,'system_timezone',side_effect=AssertionError('configured timezone')):
            markup=aux.render_master_system_page(data,'tester','csrf',integrations=integrations)
        assert snapshot.call_count==1
        page=BeautifulSoup(markup,'html.parser')
        assert bool(page.select_one('#spotify-system'))==integrations
        if not integrations:assert page.select_one('select[name="timezone"] option[selected]')['value']=='Europe/Berlin'


def test_batch_suggestions_and_system_page_reuse_registry(tmp_path):
    doc={'room_control_rooms':{'a':{'name':'A'},'b':{'name':'B'},'c':{'name':'C'}},'nfc_room_assignments':{'01020304':'a','01020305':'b'},'nfc_tag_music_targets':{'01020304':'tagA'},'badgeware':{'one':{'name':'one','token':'x'*32,'provider':'spotify_direct','fixed_room':'a','presto_music_target':'first','presto_room_targets':{'a':'ignored','b':'second'}},'two':{'name':'two','token':'y'*32,'provider':'music_assistant','fixed_room':'B','presto_music_target':'maB','presto_room_targets':{'c':'maC'}}}}
    with patch.object(badgeware,'entries',wraps=badgeware.entries) as entries,patch.object(badgeware,'resolved_fixed_room',wraps=badgeware.resolved_fixed_room) as fixed,patch.object(nfc_tags,'global_room_assignments',wraps=nfc_tags.global_room_assignments) as assignments:
        result=room_targets.candidates_by_room(doc,doc['room_control_rooms'])
        assert (entries.call_count,fixed.call_count,assignments.call_count)==(1,2,1)
    assert result['a']['spotify_direct']=={'first','tagA'}
    assert result['b']['spotify_direct']=={'second'} and result['b']['music_assistant']=={'maB'}
    assert result['c']['music_assistant']=={'maC'}
    with patch.object(badgeware,'load',return_value=doc),patch.object(badgeware,'entries',wraps=badgeware.entries) as entries,patch.object(badgeware,'resolved_fixed_room',wraps=badgeware.resolved_fixed_room) as fixed,patch.object(web_nfc_tags,'global_room_assignments',wraps=nfc_tags.global_room_assignments) as assignments:
        markup=web_nfc_tags.system_section(tmp_path/'tufty_music.json','csrf')
        assert (entries.call_count,fixed.call_count,assignments.call_count)==(1,2,1)
    page=BeautifulSoup(markup,'html.parser')
    forms={f.select_one('[name="room_id"]')['value']:f for f in page.select('form[action="/system/rooms"]')}
    assert forms['a'].select_one('[name="room_keep_spotify_direct"]').has_attr('checked')
    assert forms['b'].select_one('[name="room_target_spotify_direct"]')['value']=='second'
    assert forms['c'].select_one('[name="room_target_music_assistant"]')['value']=='maC'
    assert forms['c'].select_one('[name="room_target_spotify_direct"]')['value']==''
