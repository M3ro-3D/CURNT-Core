"""Read-only HA countdowns from explicitly selected entities; never actuate HA."""
from datetime import datetime
import math,re,time

def valid(eid):
    return isinstance(eid,str) and bool(re.fullmatch(r'(timer|sensor)\.[a-z0-9_]+',eid))

def choices(states):
    out={}
    for r in states:
        eid=r.get('entity_id','');a=r.get('attributes') or {}
        if valid(eid) and (eid.startswith('timer.') or a.get('device_class')=='timestamp'):
            out[eid]=str(a.get('friendly_name') or eid)
    return out

def snapshot(selected,now=None,loader=None):
    if not selected:return []
    if loader is None:
        from curnt.web_setup_cache import load_ha_entity_cache
        loader=load_ha_entity_cache
    rows,stamp=loader();now=time.time() if now is None else now
    if not stamp or not 0<=now-stamp<=180:return []
    names=choices(rows);result=[]
    for r in rows:
        eid=r.get('entity_id');state=r.get('state');a=r.get('attributes') or {}
        if eid not in selected or eid not in names or state in ('unavailable','unknown','idle','paused'):continue
        value=a.get('finishes_at') if eid.startswith('timer.') and state=='active' else state if eid.startswith('sensor.') else None
        if not isinstance(value,str):continue
        try:
            end=datetime.fromisoformat(value.replace('Z','+00:00'))
            if end.tzinfo is None:continue
            remaining=math.ceil(end.timestamp()-now)
        except (ValueError,TypeError,OverflowError,OSError):continue
        if 0<remaining<=7*86400:result.append({'name':names[eid][:80],'remaining':remaining,'kind':'timer' if eid.startswith('timer.') else 'end_time'})
    return sorted(result,key=lambda r:r['remaining'])
