"""Read-only room music projection; no provider/network calls in rendering."""
import re
import unicodedata
from curnt.models import EntityState
from curnt.services.spotify_direct import DIRECT_ENTITY_ID
from curnt.services.raumfeld_multiroom import members

PREFIX='curnt.music_'

def room_id(room):
    s=str(room).strip().lower().replace('ä','ae').replace('ö','oe').replace('ü','ue').replace('ß','ss')
    return PREFIX+re.sub(r'[^a-z0-9]+','_',unicodedata.normalize('NFKD',s)).strip('_')

def combined(spotify, radios):
    if spotify is None and not radios:return None
    spotify=spotify or EntityState(DIRECT_ENTITY_ID,'unavailable')
    if not radios:return spotify
    return EntityState(spotify.entity_id,spotify.state,{**spotify.attributes,'_radio_rooms':dict(radios)},spotify.last_changed,spotify.last_updated)

def radio_entity(eid, radio):
    return EntityState(eid,radio.get('ha_state') or ('playing' if radio.get('playing') else 'paused'),{
        'audio_source':'radio','radio_service':radio.get('album') or 'Radio','media_content_id':radio.get('radio_station_id') or radio.get('track_id'),
        'media_title':radio.get('title'),'media_artist':radio.get('artist'), 'media_album_name':'',
        'source':radio.get('source'),'entity_picture':radio.get('cover_reference'),'station_logo':radio.get('station_logo'),'media_duration':None,'media_position':None,
        'spotify_release_year':'na','friendly_name':radio.get('album') or 'Radio','station':radio.get('title'),'volume':radio.get('volume')})

def raw_state(entity):
    if entity is not None and '_music_original' in (getattr(entity,'attributes',{}) or {}):
        raw=entity.attributes['_music_original']
        return EntityState.from_ha(raw) if raw else None
    return entity

def raw_states(states):
    if not any('_music_original' in (getattr(e,'attributes',{}) or {}) for e in states.values()):return states
    return {k:v for k,e in states.items() if (v:=raw_state(e)) is not None}

def spotify_states(states, extra_ids=()):
    for eid,e in raw_states(states).items():
        if eid==DIRECT_ENTITY_ID or eid in extra_ids or (eid.startswith('media_player.') and ('spotify' in eid.casefold() or 'spotify' in str(e.attributes.get('friendly_name','')).casefold())):
            yield e

def room_entities(states, rooms=(), extra_ids=(), grouped=False):
    """Use already sampled states. No HA or Spotify network IO."""
    native=raw_state(states.get(DIRECT_ENTITY_ID)); radios=(native.attributes.get('_radio_rooms') or {}) if native else {}
    names=set(rooms)|set(radios)
    # Index the current snapshot once. Preserve provider order and exact group
    # names, and never infer membership from malformed group names.
    groups={}; by_room={}; available_rooms=set()
    def group(source):
        if not grouped:return ()
        if source not in groups:groups[source]=members(source)
        return groups[source]
    for e in spotify_states(states,extra_ids):
        a=e.attributes; source=a.get('source'); sources=a.get('source_list')
        if isinstance(source,str) and source.strip():
            for name in dict.fromkeys((source,*group(source))):
                by_room.setdefault(name,[]).append(e)
        for name in [source,*(sources if isinstance(sources,(list,tuple)) else [])]:
            if isinstance(name,str) and name.strip():names.update(group(name) or (name,))
        if e.state not in ('unknown','unavailable') and isinstance(sources,(list,tuple)):
            available_rooms.update(name for name in sources if isinstance(name,str))
    result={}
    for room in sorted(n for n in names if isinstance(n,str) and n.strip() and n.casefold()!='all'):
        eid=room_id(room)
        if eid==PREFIX:continue
        # Ambiguous normalized names must not alias each other.
        if eid in result:
            result[eid]=EntityState(eid,'unavailable',{'friendly_name':'CURNT Music – ambiguous room'});continue
        radio=radios.get(room)
        local=by_room.get(room,())
        active=[e for e in local if e.state=='playing']
        chosen=radio_entity(eid,radio) if radio and radio.get('playing') is True else (active[0] if active else (radio_entity(eid,radio) if radio else next((e for e in local if e.state=='paused'),None)))
        a=dict(chosen.attributes) if chosen else {};a.pop('_radio_rooms',None)
        status=chosen.state if chosen else ('idle' if room in available_rooms else 'unavailable')
        if status not in ('playing','paused','idle','unavailable'):status='idle' if status in ('off','standby','stopped') else 'unavailable'
        title=a.get('media_title');artist=a.get('media_artist');volume=a.get('volume')
        if a.get('audio_source')=='radio' and a.get('radio_service')!='ARD Sounds':
            from curnt.services.radio_artwork import split
            pair=split(artist)
            if pair:artist,title=pair
            else:title,artist=artist,''
        if volume is None and type(a.get('volume_level')) in (int,float):volume=round(100*a['volume_level'])
        a.update(friendly_name='CURNT Music – '+room,source=room,audio_source=a.get('audio_source','spotify' if chosen else ''),title=title,artist=artist,station=a.get('station'),volume=volume)
        result[eid]=EntityState(eid,status,a)
    return result

def project(config,states):
    from dataclasses import asdict
    cfg=config.get('spotify',{}) or {};entities=config.get('entities',{}) or {}; eid=entities.get('spotify_entity')
    target=str(cfg.get('source') or '').strip()
    if not eid or not target or cfg.get('provider','spotify') not in ('spotify','spotify_direct'):return states
    base=raw_states(states);entity=base.get(eid);native=base.get(DIRECT_ENTITY_ID)
    radios=(native.attributes.get('_radio_rooms') or {}) if native else {}
    out=dict(base)
    # Existing globally derived room entities are authoritative; create the
    # configured room locally only when a scoped snapshot lacks it.
    derived=room_entities(base,[target],extra_ids=[eid])
    target_id=room_id(target)
    for key,value in derived.items():
        existing=out.get(key)
        if existing is None or (key==target_id and existing.state!='playing' and value.state=='playing'):
            out[key]=value
    if target.casefold()=='all':
        if entity and entity.state=='playing':return out
        choices=[s for s in radios.values() if s.get('playing') is True]
        radio=choices[0] if len(choices)==1 else None
    else:radio=radios.get(target)
    if not radio or radio.get('playing') is not True:return out
    projected=radio_entity(eid,radio)
    projected.attributes['_music_original']=asdict(entity) if entity else None
    out[eid]=projected
    return out


def web_states(private,raw,config=None, *, spotify_snapshot=None, radio_rooms=None):
    from dataclasses import asdict
    from curnt.services.spotify_runtime import read_snapshot
    from curnt.services import raumfeld_radio as radio, raumfeld_multiroom as multiroom
    states={item['entity_id']:EntityState.from_ha(item) for item in raw if item.get('entity_id')}
    # Request-local inputs only; an explicitly empty snapshot is authoritative.
    native=(read_snapshot(private) if spotify_snapshot is None else spotify_snapshot).get('entity')
    rooms=list(radio.all_rooms(private) if radio_rooms is None else radio_rooms)
    samples=radio.shared_samples(private) if rooms else {}
    result=combined(EntityState.from_ha(native) if native else states.get(DIRECT_ENTITY_ID),{room:hit[1] for room,hit in samples.items() if hit[1] is not None})
    if result:states[DIRECT_ENTITY_ID]=result
    config=config or {};room=config.get('spotify',{}).get('source');eid=config.get('entities',{}).get('spotify_entity')
    if room:rooms.append(room)
    derived=room_entities(states,rooms,[eid] if eid else [],grouped=multiroom.enabled(private))
    states.update(derived)
    return [asdict(v) for v in states.values()]


def display_project(config, states):
    """Only visual consumers see stable station data; lighting uses project()."""
    out = project(config, states)
    if (config.get('spotify') or {}).get('radio_subline', True) is not False:
        return out
    eid = (config.get('entities') or {}).get('spotify_entity')
    entity = out.get(eid)
    if not entity or entity.attributes.get('audio_source') != 'radio' or entity.attributes.get('radio_service') == 'ARD Sounds':
        return out
    a = dict(entity.attributes)
    a.update(media_content_id=a.get('station') or a.get('media_title') or '', media_artist='', media_album_name='', entity_picture=a.get('station_logo') or '', spotify_release_year='na')
    return {**out, eid: EntityState(entity.entity_id, entity.state, a, entity.last_changed, entity.last_updated)}
