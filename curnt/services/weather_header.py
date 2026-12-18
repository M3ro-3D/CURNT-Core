"""Read-only shared weather summary for Android; uses the existing HA snapshot.
No external API calls, no location or credentials exposed to the client.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import math
import re
import logging

LOG=logging.getLogger(__name__)
from curnt.models import EntityState
from curnt.services.data import hourly_values, number
from curnt.services import badgeware
from curnt.atomic_io import atomic_write_json

FIELDS = ('temperature','outside_temperature','temperature_today_min','temperature_today_max','precipitation_probability','precipitation','weather_forecast')

def mapping(doc, private, path):
    saved=doc.get('header_weather')
    if isinstance(saved,dict) and isinstance(saved.get('entities'),dict):
        return dict(saved['entities']), saved.get('fallback') is True
    # The existing Main weather mapping belongs to its local DisplayConfig.
    # Reuse it until a central header mapping is explicitly saved.
    entities = private.get('entities', {})
    try:
        from curnt.web_context import device_context
        from curnt.web_setup_cache import CONFIG_PATH
        _, effective = device_context(CONFIG_PATH, private)
        entities = effective.get('entities', entities)
    except (OSError, ValueError, KeyError, RuntimeError, TypeError):
        pass
    return {k:str(entities.get(k,'') or '') for k in FIELDS}, True

def configure(path, entities, fallback, states, *, private=None, inherit=False):
    known={s.get('entity_id'):s for s in states if isinstance(s,dict)}
    with badgeware.locked(path) as doc:
        if inherit:
            doc.pop('header_weather',None)
            atomic_write_json(path,doc,mode=0o600)
            return
        old,_=mapping(doc,private or {},path)
        clean={}
        for k in FIELDS:
            value=str(entities.get(k,'')).strip()
            if value and not re.fullmatch(r'(?:sensor|weather)\.[a-z0-9_]+',value):
                raise ValueError('Ungültige Wetterentität.')
            if value and value not in known and value!=old.get(k):
                raise ValueError('Wetterentität nicht im Home-Assistant-Cache gefunden.')
            if k=='outside_temperature' and value and value in known:
                from curnt.services.room_control import temperature_sensor
                if not temperature_sensor(value,known[value]): raise ValueError('Außentemperatur benötigt einen Temperatursensor.')
            clean[k]=value
        doc['header_weather']={'entities':clean,'fallback':bool(fallback)}
        atomic_write_json(path,doc,mode=0o600)

def celsius(value, entity):
    if value is None or not math.isfinite(value): return None
    attrs=entity.attributes if entity else {}
    unit=attrs.get('unit_of_measurement') or attrs.get('temperature_unit') or '°C'
    if unit in ('°F','F'): value=(value-32)*5/9
    elif unit not in ('°C','C','°'): return None
    return round(value,1)

def summary(rows, entities, fallback, now):
    zone=str(now.tzinfo)
    states={r['entity_id']:EntityState.from_ha(r) for r in rows if isinstance(r,dict) and r.get('entity_id') in entities.values()}
    def ent(key): return states.get(entities.get(key,''))
    def temp(key):
        e=ent(key)
        if e is None:return None
        value=number(states,e.entity_id)
        if e.entity_id.startswith('weather.') and e.state not in ('unknown','unavailable'):
            try:value=float(e.attributes.get('temperature'))
            except (TypeError,ValueError):value=None
        return celsius(value,e)
    current=temp('outside_temperature') if entities.get('outside_temperature') else temp('temperature')
    source='sensor' if entities.get('outside_temperature') and current is not None else 'weather'
    if current is None and (fallback or not entities.get('outside_temperature')):
        current=temp('temperature')
        if current is None:current=temp('weather_forecast')
        source='weather'
    today=now.date()
    def series(key):
        e=ent(key)
        if e is None or e.state.lower() in ('unknown','unavailable') or not isinstance(e.attributes.get('data'),list):return []
        return [(t,v) for t,v in hourly_values(e,zone) if math.isfinite(v)]
    forecast=ent('temperature')
    vals=[celsius(v,forecast) for t,v in series('temperature') if t.date()==today]
    vals=[v for v in vals if v is not None]
    def limit(key, fn):
        e=ent(key)
        explicit=[celsius(v,e) for t,v in series(key) if t.date()==today]
        explicit=[v for v in explicit if v is not None]
        if explicit:return fn(explicit)
        if entities.get(key) and entities.get(key)!=entities.get('temperature'):
            v=temp(key)
            if v is not None:return v
        return fn(vals) if vals else None
    low,high=limit('temperature_today_min',min),limit('temperature_today_max',max)
    if low is not None and high is not None and low>high:low=high=None
    # Same probability hysteresis as the existing rain module; ignore elapsed
    # hours, keep gaps separate, and never describe absent data as dry.
    hour=now.replace(minute=0,second=0,microsecond=0)
    prob={t:v for t,v in series('precipitation_probability') if t>=hour and t.date()<=today+timedelta(days=1) and 0<=v<=100}
    amount={t:v for t,v in series('precipitation') if t>=hour and t.date()<=today+timedelta(days=1) and v>=0}
    samples=prob or amount
    rain={'kind':'unknown'}
    start=last=None
    for t,v in sorted(samples.items()):
        if start is not None and t-last>timedelta(hours=1):break
        wet=(v >= (50 if start is not None else 60)) if prob else v>0
        if wet:
            if start is None:start=t
            last=t
        elif start is not None:break
    if start is not None:
        rain={'kind':'window','start':start.strftime('%H:%M'),'end':(last+timedelta(hours=1)).strftime('%H:%M'),'tomorrow':start.date()>today,'active':start<=now<last+timedelta(hours=1)}
    elif all(hour+timedelta(hours=i) in samples for i in range(24-hour.hour)):
        rain={'kind':'dry'}
    condition=ent('weather_forecast')
    cond=condition.state if condition and condition.entity_id.startswith('weather.') and condition.state not in ('unknown','unavailable') else ''
    return {'current':current,'low':low,'high':high,'source':source if current is not None else '', 'condition':cond,'rain':rain,'available':any(v is not None for v in (current,low,high)) or rain['kind']!='unknown'}

def _snapshot(doc,item,private,path):
    from curnt.features import home_assistant_enabled
    enabled=item.get('header_weather_enabled') is True
    result={'enabled':enabled,'available':False}
    if not enabled or not home_assistant_enabled(private):return result
    from curnt.web_setup_cache import load_ha_entity_cache,load_ha_runtime_status
    import time
    entities,fallback=mapping(doc,private,path)
    if not any(entities.values()):return result
    rows,updated=load_ha_entity_cache()
    if not updated or (time.time()-updated>300 and not load_ha_runtime_status().get('connected')):return result
    try:zone=ZoneInfo(str(private.get('local',{}).get('timezone') or 'Europe/Berlin'))
    except Exception:zone=ZoneInfo('UTC')
    try:return {**result,**summary(rows,entities,fallback,datetime.now(zone))}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        LOG.warning('Weather cache could not be interpreted',exc_info=True)
        return result


def snapshot(doc,item,private,path):
    try:return _snapshot(doc,item,private,path)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,AttributeError):
        LOG.warning('Optional weather summary unavailable',exc_info=True)
        return {'enabled':item.get('header_weather_enabled') is True,'available':False}
