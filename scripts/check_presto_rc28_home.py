#!/usr/bin/env python3
from pathlib import Path
import asyncio
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'scripts/render_presto_rc28.py').read_text().split('def dev(id,name,**kw):')[0]
g={'__file__':str(ROOT/'scripts/render_presto_rc28.py'),'__name__':'home_test'};exec(compile(source,'desktop_adapter','exec'),g);ns=g['ns']
class End(Exception):pass
async def net():return
ns.update(splash=lambda:None,network_loop=net,leds=lambda *a:None,power_tick=lambda:None)
ns['state'][:]=[{'playing':False,'source':'Living'}, {'categories':[]},None,None]
def exercise(start,events,expected):
    ns.update(page=start,view=0,booting=False,boot_animation_requested=False,splash_anim=None,reveal_at=None,swallow=False,asleep=False,dirty=False,confirmation=None,highlighted=-1,pressed_rect=None,ui_busy=False)
    ns['render']();seq=iter([(0,0,False)]+events);count=[0]
    def poll():
        ns['presto'].touch_a=next(seq,(0,0,False));count[0]+=1
    ns['presto'].touch_poll=poll
    async def sleep_ms(ms):
        if count[0]>len(events):raise End()
        await asyncio.sleep(0)
    asyncio.sleep_ms=sleep_ms
    try:asyncio.run(ns['run']())
    except End:pass
    assert ns['page']==expected,(start,events,ns['page'],expected)
for app in range(4):exercise(app,[(42,36,True),(42,36,False)],-1)
exercise(0,[(42,36,True),(46,39,True),(46,39,False)],-1)
exercise(1,[(42,36,True),(146,146,True),(146,146,False)],0)
exercise(-1,[(334,146,True),(334,146,False)],1)
exercise(-1,[(42,36,True),(42,36,False)],-1)
print('PASS: actual touch loop Home from four apps, stationary jitter, intentional drag, direct app selection and blank-menu tap')
