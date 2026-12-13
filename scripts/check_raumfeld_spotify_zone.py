#!/usr/bin/env python3
"""Read-only diagnostic; never modifies playback or groups."""
import argparse,json,sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from curnt.services.raumfeld_join import read_raw_zones,parse_zones,plan
from curnt.services.tufty_timer_audio import cached_speakers
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--host',action='append',default=[])
p.add_argument('--private',default='/opt/curnt/private')
p.add_argument('--source');p.add_argument('--target');p.add_argument('--raw',action='store_true',help='Print original zone XML (contains local room names and identifiers)')
a=p.parse_args()
hosts=a.host or list(dict.fromkeys(urlsplit(x['location']).hostname for x in cached_speakers(a.private)))
if not hosts:sys.exit('No cached speakers; specify --host <Raumfeld host IPv4>.')
success=False
for host in hosts:
    try:
        raw=read_raw_zones(host);d=parse_zones(raw);print(json.dumps({'host':host,**d},ensure_ascii=False,indent=2));success=True
        if a.raw:print(raw.decode('utf-8',errors='replace'))
        if a.source and a.target:
            try:print('Normal zone candidate:',plan(d,a.source,a.target))
            except ValueError as e:print('No safe candidate:',e)
    except Exception as e:print(host,type(e).__name__,str(e))
sys.exit(0 if success else 1)
