#!/usr/bin/env python3
"""Read-only diagnostic; never modifies playback or groups."""
import argparse,json,sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from curnt.services.raumfeld_join import read_raw_zones,parse_zones,plan
from curnt.services.raumfeld_live import ZoneClient
from curnt.services.raumfeld_rendering import ZoneRendering
from curnt.services.tufty_timer_audio import cached_speakers
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--host',action='append',default=[])
p.add_argument('--private',default='/opt/curnt/private')
p.add_argument('--source');p.add_argument('--target');p.add_argument('--raw',action='store_true',help='Print original zone XML (contains local room names and identifiers)')
p.add_argument('--capabilities',action='store_true',help='Read host inventory, zone service descriptions and advertised actions; no writes')
a=p.parse_args()
hosts=a.host or list(dict.fromkeys(urlsplit(x['location']).hostname for x in cached_speakers(a.private)))
if not hosts:sys.exit('No cached speakers; specify --host <Raumfeld host IPv4>.')
success=False
for host in hosts:
    try:
        raw=read_raw_zones(host);d=parse_zones(raw);print(json.dumps({'host':host,**d},ensure_ascii=False,indent=2));success=True
        if a.raw:print(raw.decode('utf-8',errors='replace'))
        if a.capabilities:
            client=ZoneClient(host)
            try:host_info=client.host_info();print('Host API:',host_info.tag)
            except Exception as e:print('Host info unavailable:',type(e).__name__)
            try:
                inventory=client.inventory(force=True)
                print(json.dumps({'renderers_by_udn':inventory},ensure_ascii=False,indent=2))
                for zone in d['zones']:
                    uid=zone['udn'];location=inventory.get(uid.lower())
                    if not location:print('No virtual renderer advertised for',uid);continue
                    try:
                        rendering=ZoneRendering(location,uid)
                        supported={a:list(args) for a,args in rendering.actions.items() if a in ('GetVolume','SetVolume','GetRoomVolume','SetRoomVolume','GetRoomMute','SetRoomMute')}
                        print(json.dumps({'zone':uid,'rendering_actions':supported},ensure_ascii=False,indent=2))
                    except Exception as e:print('Zone rendering description unavailable:',uid,type(e).__name__,str(e))
            except Exception as e:print('Inventory unavailable:',type(e).__name__,str(e))
        if a.source and a.target:
            try:print('Normal zone candidate:',plan(d,a.source,a.target))
            except ValueError as e:print('No safe candidate:',e)
    except Exception as e:print(host,type(e).__name__,str(e))
sys.exit(0 if success else 1)
