"""Request-local reuse and shared station validation; no network calls."""
from unittest.mock import patch
from types import SimpleNamespace
import pytest
from curnt.models import EntityState
from curnt.services import radio_browser as rb, ard_sounds as ard, ha_radio, dlna_radio, room_targets, badgeware


@pytest.mark.parametrize('adapter',[ha_radio._row,dlna_radio.row_for])
def test_shared_station_lookup_preserves_provider_guard(tmp_path,adapter):
    row={'id':'station','name':'Test','url':'https://example.invalid/stream'}
    with patch.object(rb,'enabled',return_value=True),patch.object(rb,'rows',return_value=[row]):
        assert adapter(tmp_path,'station') is row
        with pytest.raises(ValueError,match='Stream unavailable'):adapter(tmp_path,'missing')
    with patch.object(rb,'enabled',return_value=False),patch.object(rb,'rows',side_effect=AssertionError('disabled catalogue')):
        with pytest.raises(ValueError,match='Stream unavailable'):adapter(tmp_path,'station')
    with patch.object(ard,'row_for',return_value=row) as lookup,patch.object(rb,'enabled',side_effect=AssertionError('wrong provider')):
        assert adapter(tmp_path,'ard-sounds:123') is row
        lookup.assert_called_once_with(tmp_path,'ard-sounds:123',play=True)


def test_radio_render_uses_existing_favorites(tmp_path):
    doc={'enabled':True,'favorites':[{'id':'one','name':'Test FM'}]}
    with patch.object(rb,'load',return_value=doc) as load,patch.object(rb,'targets',return_value=['Living']),patch.object(rb,'rows',side_effect=AssertionError('duplicate read')):
        html=rb.render(tmp_path,'csrf','en')
    assert load.call_count==1 and 'Test FM' in html and 'value="one"' in html


def test_radio_aliases_keep_existing_precedence_and_ambiguity(tmp_path):
    doc={'rooms':{'Alias':'media_player.a','Manual':'media_player.d'}}
    catalogue=[{'name':name,'location':'ha:media_player.'+eid} for name,eid in [('Automatic','a'),('Duplicate','b'),('Duplicate','c'),('Manual','e'),('Kitchen','f')]]
    with patch.object(rb,'load',return_value=doc),patch.object(rb,'cached_ha',return_value=catalogue):
        assert rb.output_targets(tmp_path)=={'Alias':'media_player.a','Manual':'media_player.d','Kitchen':'media_player.f'}


def test_sparse_room_candidates_keep_fixed_room_and_other_sources():
    class Mapping(dict):
        reads=0
        def get(self,*args):self.reads+=1;return super().get(*args)
    mapping=Mapping({'a':'ignored','b':' B ','outside':'no','c':''})
    doc={'room_control_rooms':{r:{'name':r} for r in ['a','b','c',*[f'x{i}' for i in range(100)]]},'badgeware':{'d':{'name':'D','token':'x'*32,'provider':'spotify_direct','fixed_room':'a','presto_music_target':' A ','presto_room_targets':mapping}}}
    result=room_targets.candidates_by_room(doc,doc['room_control_rooms'],rooms={'uid':'b'},music={'uid':'tag'})
    assert mapping.reads==2
    assert result['a']['spotify_direct']=={'A'} and result['b']['spotify_direct']=={'B','tag'}
    assert result['c']['spotify_direct']==set() and result['x99']['spotify_direct']==set()
    assert 'outside' not in result


def test_ha_group_projection_preserves_alias_precedence(tmp_path):
    e1='media_player.one';e2='media_player.two'
    data={e1:EntityState(e1,'playing',{'group_members':[e1,e2]}),e2:EntityState(e2,'playing',{'group_members':[e1,e2]})}
    ha=SimpleNamespace(is_available=lambda:True,get=data.get)
    with patch.object(rb,'rooms',return_value={'Original':e1,'Kitchen':e2,'Alias':e1}),patch.object(ha_radio,'ard_targets',return_value={}),patch.object(ard,'enabled',return_value=False),patch.object(ha_radio.outputs,'group_domains',return_value={}),patch.object(ha_radio,'project',side_effect=lambda *a,**k:{'playing':True}):
        result=ha_radio.samples(tmp_path,ha)
    assert set(result)=={'Original','Kitchen','Alias'}
    assert all(v[1]['radio_members']==['Alias','Kitchen'] for v in result.values())
