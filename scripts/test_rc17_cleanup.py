"""Request-local music projection and browser startup regression coverage."""
from unittest.mock import patch
from curnt.models import EntityState
from curnt.services import music_display_state as m
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt.web_setup_client import render_client_script


def test_group_index_preserves_provider_order_radio_and_exact_names():
    a='media_player.spotify_a'; b='media_player.spotify_b'
    states={a:EntityState(a,'paused',{'source':'A,B','source_list':['A,B','Idle'],'media_title':'paused'}),
            b:EntityState(b,'playing',{'source':'A,B','source_list':['A,B'],'media_title':'first'}),
            DIRECT_ENTITY_ID:m.combined(EntityState(DIRECT_ENTITY_ID,'playing',{'source':'A,B','source_list':['A,B'],'media_title':'second'}),{'B':{'playing':True,'title':'Station'}})}
    with patch.object(m,'members',wraps=m.members) as parse:
        result=m.room_entities(states,['A,B','Unavailable'],grouped=True)
    assert result[m.room_id('A')].attributes['title']=='first'
    assert result[m.room_id('B')].attributes['audio_source']=='radio'
    assert result[m.room_id('A,B')].attributes['title']=='first'
    assert result[m.room_id('Idle')].state=='idle'
    assert result[m.room_id('Unavailable')].state=='unavailable'
    assert [c.args for c in parse.call_args_list]==[('A,B',),('Idle',)]
    with patch.object(m,'members',side_effect=AssertionError('grouping disabled')):
        result=m.room_entities(states,['A','A,B'],grouped=False)
    assert result[m.room_id('A')].state=='unavailable'
    assert result[m.room_id('A,B')].attributes['title']=='first'


def test_malformed_group_and_normalized_collision():
    s=EntityState(DIRECT_ENTITY_ID,'playing',{'source':'A,A','source_list':['A,A','Küche','Kueche']})
    result=m.room_entities({DIRECT_ENTITY_ID:s},['A'],grouped=True)
    assert result[m.room_id('A')].state=='unavailable'
    assert result[m.room_id('A,A')].state=='playing'
    assert result[m.room_id('Küche')].state=='unavailable'
    assert 'ambiguous' in result[m.room_id('Küche')].attributes['friendly_name']


def test_idle_availability_uses_exact_advertised_sources():
    s=EntityState(DIRECT_ENTITY_ID,'idle',{'source_list':['A,B','C',None,{}]})
    result=m.room_entities({DIRECT_ENTITY_ID:s},['A,B'],grouped=True)
    assert result[m.room_id('A')].state=='unavailable'
    assert result[m.room_id('B')].state=='unavailable'
    assert result[m.room_id('A,B')].state=='idle'
    assert result[m.room_id('C')].state=='idle'
    s.state='unavailable'
    assert m.room_entities({DIRECT_ENTITY_ID:s},grouped=True)[m.room_id('C')].state=='unavailable'


def test_browser_initializes_touch_through_lighting_once():
    for language in ('de','en'):
        js=render_client_script(language)
        assert "addEventListener('change',updateTouchHardware);updateTouchHardware();" not in js
        assert "addEventListener('change',updateTouchHardware);" in js
        lighting=js.split('function updateLighting(){',1)[1].split('function updateHomeAssistantDependencies()',1)[0]
        assert lighting.count('updateTouchHardware();')==1
        assert 'updateModules();updateLighting();updateDesign();' in js
