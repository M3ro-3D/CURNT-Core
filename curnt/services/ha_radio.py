"""Optional HA stream adapter. Native Raumfeld never uses this transport.

All observation uses the existing HA state subscription. Only explicit user
commands perform REST reads/writes. No guessed group compatibility or URLs.
"""
import json
import time
from dataclasses import asdict
from curnt.atomic_io import atomic_write_json
from curnt.services import radio_browser as rb, ard_sounds as ard, tufty_audio_outputs as outputs

GROUPING=524288
PLAY=512
STOP=4096
IDLE={'idle','off','standby'}
BACKENDS={'radio_browser','ard_sounds_ha'}


def targets(path):
    if not (rb.enabled(path) or ard.enabled(path)):return {}
    from curnt.services import raumfeld_radio as native
    reserved=set(native.known_rooms(path))
    return {room:eid for room,eid in rb.output_targets(path).items() if room not in reserved}


def ard_targets(path):return targets(path) if ard.enabled(path) else {}


def features(raw):return outputs._media_features(raw)


def attrs(raw):return (raw or {}).get('attributes') or {}


def members(raw,eid):
    value=attrs(raw).get('group_members')
    if value is None:return None if features(raw)&GROUPING else [eid]
    if not isinstance(value,list) or any(not isinstance(x,str) or not outputs.HA_ID.fullmatch(x) for x in value) or len(set(value))!=len(value):return None
    if not value:return [eid]
    return value if eid in value else None


def bindings_file(path):return ard.cache_path(path).with_name('ard_ha_sessions.json')


def bindings(path):
    try:
        data=json.loads(bindings_file(path).read_text());return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}


def bind(path,eid,row):
    data=bindings(path)
    data={k:v for k,v in data.items() if isinstance(v,dict) and v.get('end',0)>time.time()}
    data[eid]={k:row[k] for k in ('id','url','end','name','league')}
    atomic_write_json(bindings_file(path),data,mode=0o600)


def project(path,room,raw,*,artwork=True,sessions=None):
    if not raw or raw.get('state') not in ('playing','paused','buffering'):return None
    eid=raw.get('entity_id');url=attrs(raw).get('media_content_id')
    if ard.enabled(path):
        sessions=bindings(path) if sessions is None else sessions
        group=members(raw,eid)
        record=sessions.get(group[0] if group else eid)
        if isinstance(record,dict) and record.get('url')==url and record.get('end',0)>time.time():
            if not ard.valid_id(record.get('id')) or not ard.safe_url(url) or not record.get('name') or not record.get('league'):return None
            # Active observation does not require the catalogue to stay fresh.
            # A new start or takeover still does.
            row=record
            state=rb.project_station(room,raw,row,artwork=False)
            return {**state,'radio_backend':'ard_sounds_ha','album':'ARD Sounds','artist':row['league'],'cover_reference':'','station_logo':''}
    return rb.project(path,room,raw,artwork=artwork) if rb.enabled(path) else None


def samples(path,ha):
    if ha is None or not ha.is_available():return {}
    # Preserve the existing Radio Browser targets, including their legacy
    # aliases; native precedence remains in RadioStateSource.
    mapping={**rb.rooms(path),**ard_targets(path)}
    if not mapping:return {}
    peers={};raws={};sessions=bindings(path) if ard.enabled(path) else {}
    domains=outputs.group_domains(path)
    for room,eid in mapping.items():
        item=ha.get(eid)
        if item and item.state not in ('unknown','unavailable'):
            raw=asdict(item);raws[room]=raw
            peers[room]={'id':eid,'domain':domains.get(eid),'features':features(raw),'members':members(raw,eid),'state':raw['state']}
    result={}
    names={v['id']:k for k,v in peers.items()}
    for room,raw in raws.items():
        value=project(path,room,raw,sessions=sessions)
        if value:
            info=peers[room];group=info['members']
            value.update(ha_output=info['id'],ha_peers=peers,radio_members=[names[x] for x in group if x in names] if group else [room])
        result[room]=(time.monotonic(),value)
    return result


def _row(path,sid):
    return rb.playable_station(path,sid)


def _raw(ha,eid):
    raw=ha.state(eid)
    if not isinstance(raw,dict) or raw.get('entity_id')!=eid or raw.get('state') in ('unknown','unavailable'):raise ValueError('Audio output unavailable')
    return raw


def _start(path,room,sid,ha,*,idle_only=False):
    eid=targets(path).get(room)
    if not eid:raise ValueError('HA audio output unavailable')
    row=_row(path,sid);rb._public(row['url']);raw=_raw(ha,eid)
    if not features(raw)&PLAY:raise ValueError('Media playback unsupported')
    group=members(raw,eid)
    if idle_only and (raw['state'] not in IDLE or group!=[eid]):raise ValueError('Target already playing or grouped')
    if ard.valid_id(sid) and group and group[0]!=eid:raise ValueError('Choose the group leader for a new report')
    ha.service('media_player','play_media',{'entity_id':eid,'media_content_id':row['url'],'media_content_type':'music'})
    if ard.valid_id(sid):bind(path,eid,row)
    return {'accepted':True,'confirmed':False}


def play_ard(path,room,sid,private):
    with rb._WRITE:return _start(path,room,sid,rb._client(private))


def command(path,room,action,value,private):
    with rb._WRITE:
        eid=ard_targets(path).get(room)
        if not eid:raise ValueError('ARD output changed')
        ha=rb._client(private);raw=_raw(ha,eid);state=project(path,room,raw,artwork=False)
        if not state or state['radio_backend']!='ard_sounds_ha':raise ValueError('Audio source changed; refresh playback')
        if action=='toggle':action='pause' if state['playing'] else 'play'
        if action=='play':return _start(path,room,state['radio_station_id'],ha)
        if action=='pause':
            service='media_stop' if features(raw)&STOP else 'media_pause' if features(raw)&1 else None
            if not service:raise ValueError('Stop unsupported')
            ha.service('media_player',service,{'entity_id':eid})
        elif action=='volume' and state['can_volume'] and type(value) is int and 0<=value<=100:
            ha.service('media_player','volume_set',{'entity_id':eid,'volume_level':value/100})
        else:raise ValueError('Choose a live report from the football list')
        return {'accepted':True,'confirmed':False}


def capabilities(path,state,target):
    if not state or state.get('radio_backend') not in BACKENDS or state.get('playing') is not True:return False,None
    mapping=targets(path);source=state.get('source');peers=state.get('ha_peers') or {}
    a,b=peers.get(source,{}),peers.get(target,{})
    if not mapping.get(source) or not mapping.get(target) or a.get('id')!=mapping[source] or b.get('id')!=mapping[target]:return False,None
    group=a.get('members');sid=state.get('radio_station_id')
    if not sid or not group:return False,None
    if state['radio_backend']=='ard_sounds_ha' and not ard.enabled(path):return False,None
    if state['radio_backend']=='radio_browser' and not rb.enabled(path):return False,None
    compatible=bool(a.get('domain') and a.get('domain')==b.get('domain') and a.get('features',0)&GROUPING and b.get('features',0)&GROUPING)
    if b['id'] in group:
        # Never detach the leader, which may stop the entire group.
        return False,'leave' if compatible and len(group)>1 and group[0]!=b['id'] else None
    if source==target or b['id']==a['id'] or b.get('state') not in IDLE or b.get('members')!=[b['id']]:return False,None
    takeover=bool(group==[a['id']] and a.get('features',0)&STOP and b.get('features',0)&PLAY)
    if takeover:
        try:_row(path,sid)
        except (ValueError,TypeError):takeover=False
    return takeover,'join' if compatible and group[0]==a['id'] else None


def _same(path,room,raw,sid):
    state=project(path,room,raw,artwork=False)
    return bool(state and state['playing'] and state['radio_station_id']==sid)


def operate(path,source,target,expected,action,private):
    from curnt.services.raumfeld_live import wait_for
    with rb._WRITE:
        allowed,group_action=capabilities(path,expected,target)
        if (action=='takeover' and not allowed) or (action in ('join','leave') and group_action!=action):raise ValueError('HA action unavailable')
        mapping=targets(path);a,b=mapping[source],mapping[target];ha=rb._client(private);sid=expected['radio_station_id']
        raw_a,raw_b=_raw(ha,a),_raw(ha,b);group=members(raw_a,a)
        if not _same(path,source,raw_a,sid) or group!=expected['ha_peers'][source]['members']:raise ValueError('Source playback changed')
        if action=='leave':
            if not group or len(group)<2 or group[0]==b or members(raw_b,b)!=group:raise ValueError('Group changed')
            leader=group[0];leader_room=next((k for k,v in mapping.items() if v==leader),None)
            if not leader_room or not _same(path,leader_room,_raw(ha,leader),sid):raise ValueError('Group leader unavailable')
        else:
            if raw_b['state'] not in IDLE or members(raw_b,b)!=[b]:raise ValueError('Target already playing or grouped')
        if action in ('join','leave'):
            # Refresh provider identity on the explicit write; never guess
            # based on friendly names or feature flags alone.
            domains=outputs.discover_group_domains(ha,[a,b] if action=='join' else [leader,b])
            first=a if action=='join' else leader
            if not domains.get(first) or domains.get(first)!=domains.get(b) or not features(raw_a)&GROUPING or not features(raw_b)&GROUPING:raise ValueError('Incompatible HA group outputs')
            if action=='join':
                current_a,current_b=_raw(ha,a),_raw(ha,b)
                if not _same(path,source,current_a,sid) or members(current_a,a)!=group or current_b['state'] not in IDLE or members(current_b,b)!=[b]:raise ValueError('Playback or group changed')
                if not group or group[0]!=a:raise ValueError('Group leader changed')
                ha.service('media_player','join',{'entity_id':a,'group_members':[b]})
                def joined():
                    sa,sb=_raw(ha,a),_raw(ha,b)
                    return set(members(sa,a) or [])==set(group+[b]) and set(members(sb,b) or [])==set(group+[b]) and _same(path,source,sa,sid) and _same(path,target,sb,sid)
                wait_for(joined,timeout=12)
            else:
                if members(_raw(ha,b),b)!=group or not _same(path,leader_room,_raw(ha,leader),sid):raise ValueError('Playback or group changed')
                ha.service('media_player','unjoin',{'entity_id':b})
                def left():
                    sa,sb=_raw(ha,leader),_raw(ha,b)
                    return set(members(sa,leader) or [])==set(group)-{b} and members(sb,b)==[b] and _same(path,leader_room,sa,sid)
                wait_for(left,timeout=12)
            return
        if action!='takeover' or group!=[a] or not features(raw_a)&STOP:raise ValueError('Takeover unavailable')
        _start(path,target,sid,ha,idle_only=True)
        wait_for(lambda:_same(path,target,_raw(ha,b),sid),timeout=12)
        latest=_raw(ha,a)
        if members(latest,a)!=[a] or not _same(path,source,latest,sid):raise ValueError('Source changed; not stopped')
        ha.service('media_player','media_stop',{'entity_id':a})
        wait_for(lambda:_raw(ha,a)['state'] in IDLE,timeout=8)
