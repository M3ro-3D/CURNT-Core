import json, tempfile, threading, time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import pytest
from curnt.services import music_assistant as ma, spotify_bookmarks as b, tufty_library as library, prusa_runtime as prusa
from scripts.test_rc10_liked_bookmarks import Provider, liked, track, A

@pytest.fixture(autouse=True)
def reset():
    ma._CACHE.clear();ma._GENERATION.clear();ma._INFLIGHT.clear();b._SYNC_LAST.clear()
    yield
    ma._CACHE.clear();ma._GENERATION.clear();ma._INFLIGHT.clear();b._SYNC_LAST.clear()

def client():return ma.Client({'url':'http://localhost:8095','token':'one'})

def test_ma_concurrent_read_single_network_call():
    entered=threading.Event();release=threading.Event();joined=threading.Event();calls=[]
    class ObservedFuture(Future):
        def result(self,*a,**kw):joined.set();return super().result(*a,**kw)
    def call(*args,**kw):calls.append(args);entered.set();assert release.wait(2);return {'ok':1}
    with patch.object(ma,'Future',ObservedFuture),patch.object(ma.Client,'call',side_effect=call),ThreadPoolExecutor(2) as pool:
        x=pool.submit(client().read,'players/all');assert entered.wait(1)
        y=pool.submit(client().read,'players/all');assert joined.wait(1);release.set()
        assert x.result(2)==y.result(2)=={'ok':1}
        assert len(calls)==1

def test_ma_fresh_checks_are_not_cached():
    a=client()
    with patch.object(a,'call',side_effect=[1,2,3]) as call:
        assert a.read('players/all')==1
        assert a.read('players/all')==1
        assert a.read('players/all',fresh=True)==2
        assert a.read('players/all',fresh=True)==3
        assert call.call_count==3

def test_ma_invalidated_inflight_does_not_restore_stale_state():
    a=client();entered=threading.Event();release=threading.Event()
    def old(*args,**kw):entered.set();assert release.wait(2);return 'old'
    with patch.object(a,'call',side_effect=old),ThreadPoolExecutor(1) as pool:
        task=pool.submit(a.read,'players/all');assert entered.wait(1);a.invalidate();release.set();assert task.result(2)=='old'
    with patch.object(a,'call',return_value='new') as call:
        assert a.read('players/all')=='new';assert call.call_count==1

def test_ma_failure_releases_flight():
    a=client()
    with patch.object(a,'call',side_effect=[OSError('offline'),3]):
        with pytest.raises(OSError):a.read('players/all')
        assert not ma._INFLIGHT
        assert a.read('players/all')==3

def test_ma_scope_isolation():
    a=client();other=ma.Client({'url':'http://localhost:8095','token':'two'})
    with patch.object(ma.Client,'call',side_effect=[1,2]) as call:
        assert a.read('players/all')==1;assert other.read('players/all')==2;assert call.call_count==2

def test_ma_single_configuration_read(tmp_path):
    with patch.object(ma,'load',return_value={'enabled':True,'url':'http://localhost:8095','token':'one'}) as read:
        ma.client(tmp_path);assert read.call_count==1

def test_prusa_passed_registry_not_reread(tmp_path):
    source=prusa.PrusaSource(tmp_path)
    with patch.object(prusa,'printers',side_effect=AssertionError('duplicate configuration read')):
        source.poll({})

def test_bookmark_reuses_existing_library_page(tmp_path):
    p=Provider(tmp_path/'token.json');b._change(p,A,{'album_uri':A,'track_uri':track(5)['uri'],'album':'Book','chapter':'5','position_ms':321,'saved_at':1000,'disc_number':1,'track_number':5})
    p.pages['/me/tracks?limit=50']={'items':[liked(8)],'next':None}
    assert library.fetch(p,'tracks')[0]['id']==track(8)['uri']
    assert b.find(p,A)['track_uri']==track(8)['uri']
    assert b.find(p,A)['position_ms']==0
    assert p.calls==['/me/tracks?limit=50']

def test_bookmark_reuse_does_not_read_legacy_track(tmp_path):
    p=Provider(tmp_path/'token.json');b._change(p,A,{'album_uri':A,'track_uri':track(5)['uri'],'album':'Book','chapter':'5','position_ms':321,'saved_at':1000})
    assert b.sync_liked(p,saved_pages=[{'items':[liked(8)],'next':None}])==0
    assert p.calls==[]

def test_bookmark_reuse_not_throttled_when_data_already_available(tmp_path):
    p=Provider(tmp_path/'token.json');b._change(p,A,{'album_uri':A,'track_uri':track(5)['uri'],'album':'Book','chapter':'5','position_ms':321,'saved_at':1000,'disc_number':1,'track_number':5})
    assert b.sync_liked(p)==0
    assert b.sync_liked(p,saved_pages=[{'items':[liked(8)],'next':None}])==1
    assert p.calls==['/me/tracks?limit=50&offset=0']
