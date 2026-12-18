"""Demand-driven workers and expired transient result lifetime."""
import threading
import time
from unittest.mock import patch
from curnt.services import release_year as year, raumfeld_live as rf, tufty_print_api as printer


def test_year_worker_drains_unique_jobs_and_retires(monkeypatch):
    monkeypatch.setattr(year,'_MEMORY_CACHE',{})
    monkeypatch.setattr(year,'_PENDING_LOOKUPS',{})
    monkeypatch.setattr(year,'_WORKER',None)
    started=threading.Event(); release=threading.Event(); seen=[]
    def lookup(artist,title,token,album):
        seen.append((title,threading.get_ident()))
        if title=='0':
            started.set(); assert release.wait(5)
        if title=='1':raise ValueError('simulated lookup failure')
        return '2000'
    monkeypatch.setattr(year,'get_release_year',lookup)
    try:
        assert year.get_release_year_nonblocking('Artist','0')=='na'
        assert started.wait(2)
        worker=year._WORKER
        for i in range(1,51):
            for _ in range(2):assert year.get_release_year_nonblocking('Artist',str(i))=='na'
        assert len(year._PENDING_LOOKUPS)==51
        assert year._WORKER is worker
        assert seen==[('0',worker.ident)]
    finally:
        release.set()
        worker=year._WORKER
        if worker:worker.join(5)
    assert year._WORKER is None
    assert not year._PENDING_LOOKUPS
    assert [t for t,_ in seen]==list(map(str,range(51)))
    assert len({ident for _,ident in seen})==1
    assert year.get_release_year_nonblocking('Artist','new')=='na'
    with year._PENDING_LOCK:worker=year._WORKER
    if worker:worker.join(5)
    assert seen[-1][0]=='new'
    assert year._WORKER is None


def test_year_cache_hits_do_not_start_worker(monkeypatch):
    monkeypatch.setattr(year,'_MEMORY_CACHE',{'artist - known':'1980','artist - missing':{'value':'na','checked_at':time.time()}})
    with patch.object(year.threading.Thread,'start') as start:
        assert year.get_release_year_nonblocking('Artist','known')=='1980'
        assert year.get_release_year_nonblocking('Artist','missing')=='na'
        start.assert_not_called()


def test_year_failed_thread_start_can_retry(monkeypatch):
    monkeypatch.setattr(year,'_MEMORY_CACHE',{})
    monkeypatch.setattr(year,'_PENDING_LOOKUPS',{})
    monkeypatch.setattr(year,'_WORKER',None)
    with patch.object(year.threading.Thread,'start',side_effect=RuntimeError('test')):
        assert year.get_release_year_nonblocking('Artist','new')=='na'
    assert not year._PENDING_LOOKUPS and year._WORKER is None


def test_raumfeld_results_expire_without_expiring_pending_job(monkeypatch):
    monkeypatch.setattr(rf,'_results',{'old':(10,'A','done'),'fresh':(129,'A','failed'),'active':(1,'A','pending')})
    monkeypatch.setattr(rf,'_job','active')
    monkeypatch.setattr(rf.time,'monotonic',lambda:130)
    assert rf.options('x','old',{},'A')=={'raumfeld_action':None,'raumfeld_job':None}
    assert 'old' not in rf._results
    assert 'active' in rf._results
    assert rf.options('x','fresh',{},'A')['raumfeld_job']=='failed'


def test_camera_start_failure_releases_slot(monkeypatch):
    monkeypatch.setattr(printer,'CAMERA_WORKERS',{})
    monkeypatch.setattr(printer,'CAMERA_FRAMES',{})
    monkeypatch.setattr(printer,'CAMERA_ATTEMPTS',{})
    slots=threading.BoundedSemaphore(1)
    monkeypatch.setattr(printer,'CAMERA_SLOTS',slots)
    monkeypatch.setattr(printer,'fingerprint',lambda _: 'printer')
    with patch.object(printer.threading.Thread,'start',side_effect=RuntimeError('test')):
        assert printer._get_camera_frame({'camera':'test'}) is None
    assert not printer.CAMERA_WORKERS
    assert slots.acquire(blocking=False)
    slots.release()
