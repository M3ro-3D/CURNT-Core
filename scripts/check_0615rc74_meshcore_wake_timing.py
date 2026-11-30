#!/usr/bin/env python3
import asyncio, csv, io, tempfile
from pathlib import Path
from curnt.modules.meshcoretastic.backend import _read_self_info
from curnt.node_diagnostics import record_wake_timing, load, wake_timing_csv_bytes

class Result:
    payload={'name':'DE-NW-EIGEN','public_key':'ab'*32}
class Commands:
    async def send_appstart(self): return Result()
class Client: commands=Commands()
assert asyncio.run(_read_self_info(Client()))['name']=='DE-NW-EIGEN'

with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    assert record_wake_timing(root,'pink',{'schema':1,'wake_total_ms':6842,'wifi_connected_ms':1730,'hello_total_ms':420,'hello_calls':1,'pull_total_ms':760,'pull_calls':2,'render_wait_ms':2040,'refresh_ms':0,'refreshes':0},reason='interval',sleep_seconds=600,frame_id='abc')
    assert not record_wake_timing(root,'pink',None)
    d=load(root,'pink'); row=d['wake_timings'][-1]
    assert row['wake_total_ms']==6842 and row['reason']=='interval' and row['frame_id']=='abc'
    text=wake_timing_csv_bytes(root,'pink').decode('utf-8-sig')
    rows=list(csv.DictReader(io.StringIO(text)))
    assert rows[-1]['wake_total_ms']=='6842' and rows[-1]['render_wait_ms']=='2040'

src=Path('curnt/web_setup_view_impl.py').read_text()
assert 'input[name="message"]:focus{outline:none;box-shadow:inset 0 0 0 2px var(--ink)}' in src
assert 'send_appstart' in Path('curnt/modules/meshcoretastic/backend.py').read_text()
aux=Path('curnt/web_setup_aux_views.py').read_text()
assert 'Wake-Timing' in aux and 'WiFi verbunden bei' in aux and '/wake-timing.csv?device=' in aux
print('rc74 meshcore/wake timing contract: OK')
