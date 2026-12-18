"""Regression checks: work only for the visible page, reuse a single registry."""
from unittest.mock import patch
import inspect
from bs4 import BeautifulSoup
from curnt import web_setup_aux_views as aux, web_setup_view_impl as view
from curnt.services import badgeware, room_targets, spotify_direct, spotify_runtime, spotify_extra_playlists, spotify_profiles, spotify_oauth_setup, raumfeld_radio, raumfeld_multiroom
from curnt import web_nfc_tags, web_prusalink, web_hue, web_core
import pytest

@pytest.fixture
def page(tmp_path, monkeypatch):
    p=tmp_path/'config.toml';p.write_text('[local]\nlanguage="de"\n')
    data={'local':{'language':'de'}}
    for mod in (aux,view):
        monkeypatch.setattr(mod,'CONFIG_PATH',p)
        monkeypatch.setattr(mod,'read_private',lambda:data)
    store=aux.store_for(p)
    device,*_=store.ensure_node(name='Master',room='')
    store.save_display(device.device_id,{})
    return lambda integrations: BeautifulSoup(aux.render_master_system_page(data,'tester','csrf',integrations=integrations),'html.parser')

def test_system_does_not_read_discarded_integration_data(page):
    def forbidden(*a,**k): raise AssertionError('not visible on system page')
    with patch.object(spotify_direct,'credentials',side_effect=forbidden),patch.object(spotify_runtime,'read_snapshot',return_value={}) as snapshot,patch.object(spotify_extra_playlists,'load',side_effect=forbidden),patch.object(spotify_profiles,'configured',side_effect=forbidden),patch.object(spotify_oauth_setup,'pending_settings',side_effect=forbidden),patch.object(web_prusalink,'system_section',side_effect=forbidden),patch.object(web_hue,'system_section',side_effect=forbidden):
        doc=page(False)
    # rc14 shares the one request-local snapshot across the common shell.
    assert snapshot.call_count==1
    assert doc.select_one('#nfc-tags') and doc.select_one('#general')
    assert not doc.select_one('#spotify-system')

def test_integrations_does_not_render_system_sections_and_reads_radio_flags_once(page):
    def forbidden(*a,**k):raise AssertionError('not visible on integrations page')
    calls=[]
    # Radio Browser has its own consumers; only the page's form/summary pair shares this snapshot.
    def probe(name,value):
        def read(*a,**k):
            frames=inspect.stack(context=0)
            caller=next((f.function for f in frames[1:] if f.filename.endswith('/curnt/web_setup_aux_views.py') or '/curnt/services/' in f.filename),None)
            if caller=='render_master_system_page': calls.append(name)
            return value
        return read
    with patch.object(web_nfc_tags,'system_section',side_effect=forbidden),patch.object(web_core,'master_backup_section',side_effect=forbidden),patch.object(raumfeld_radio,'enabled',side_effect=probe('radio',True)),patch.object(raumfeld_radio,'artwork_enabled',side_effect=probe('art',False)),patch.object(raumfeld_multiroom,'enabled',side_effect=probe('multi',True)):
        doc=page(True)
    assert sorted(calls)==['art','multi','radio']
    assert doc.select_one('#spotify-system') and not doc.select_one('#nfc-tags')
    assert doc.select_one('form[action="/system/raumfeld-radio"] input[name="enabled"]').has_attr('checked')
    assert doc.select_one('form[action="/system/raumfeld-multiroom"] input[name="enabled"]').has_attr('checked')
    assert not doc.select_one('form[action="/system/raumfeld-radio"] input[name="album_art"]').has_attr('checked')

def test_room_candidates_reuses_device_registry():
    doc={'room_control_rooms':{'r':{'name':'Room'}},'nfc_room_assignments':{},'nfc_tag_music_targets':{},'badgeware':{str(i):{'name':str(i),'token':'x'*32,'provider':'spotify_direct','room_access':['r'],'presto_music_target':'speaker'+str(i)} for i in range(10)}}
    with patch.object(badgeware,'entries',wraps=badgeware.entries) as count:
        assert room_targets.candidates(doc,'r')['spotify_direct']=={'speaker'+str(i) for i in range(10)}
        assert count.call_count==1
    assert badgeware.resolved_fixed_room(doc,'1')=='r'
    assert badgeware.resolved_fixed_room(doc,'1',device_entries={})==''
    with patch.object(badgeware,'entries',wraps=badgeware.entries) as count:
        assert badgeware.presto_room_choices(doc,'1')['r']['music_target']=='speaker1'
        assert count.call_count==1
