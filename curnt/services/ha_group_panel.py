"""HA group adapter for confirmed radio sessions (Sonos/HEOS/etc.).

No independent radio streams pretending to be synchronized. HA subscription
provides read-only observations, actual membership and session are checked
again on explicit commands. An uncertain write is never repeated.
"""
import time
from collections import Counter
from curnt.services import ha_radio as ha, radio_browser as rb, raumfeld_live as live
from curnt.services import radio_handoff as hand, tufty_audio_outputs as outputs

def context(path,state,target,allowed):
    if not state or state.get('radio_backend') not in ha.BACKENDS or state.get('playing') is not True:
        return None
    mapping=ha.targets(path)
    peers=state.get('ha_peers') or {}
    anchor=peers.get(target,{})
    group=anchor.get('members')
    if not group or not anchor.get('domain') or not anchor.get('features',0)&ha.GROUPING:
        return None
    # Map every entity uniquely to an authorized room; don't affect hidden peers.
    counts=Counter(mapping.values())
    reverse={eid:name for name,eid in mapping.items() if name in allowed and counts[eid]==1}
    if not set(group)<=set(reverse) or mapping.get(target) not in group:
        return None
    rooms=tuple(reverse[eid] for eid in group)
    provider=anchor['domain']
    for name,eid in zip(rooms,group):
        peer=peers.get(name,{})
        if peer.get('id')!=eid or not ha.same_group(peer.get('members'),group) or peer.get('domain')!=provider or not peer.get('features',0)&ha.GROUPING:
            return None
    leader=rooms[0]
    # Existing HA join/leave contract expects a leading source on join.
    leader_state={**state,'source':leader}
    candidates={}
    for name in allowed:
        peer=peers.get(name,{})
        if mapping.get(name)!=peer.get('id') or counts[mapping.get(name)]!=1:continue
        _,action=ha.capabilities(path,leader_state,name)
        if name in rooms or action=='join':
            candidates[name]=action
    return rooms,leader_state,candidates

def panel(path,key,state,target,allowed,anchor):
    ctx=context(path,state,target,allowed)
    if not ctx:return {}
    rooms,leader_state,candidates=ctx
    with live._lock:
        result=live._results.get(key)
        if result and (result[5]!=anchor or time.monotonic()-result[0]>=120):result=None
        pending=live.busy() or hand.busy()
        if len(rooms)==1 and len(candidates)==1 and not pending and not(result and result[2]=='failed'):
            return {}
        info={'group_source':','.join(rooms),'group_job':'pending' if pending else result[2] if result else None,
              'group_action':result[3] if result else None,'group_error':result[4] if result else None,'group_speakers':[]}
        peers=state['ha_peers']
        for name in (*rooms,*(n for n in candidates if n not in rooms)):
            row={'target':name,'name':allowed[name],'member':name in rooms,'action':None if pending else candidates.get(name)}
            if row['member'] and type(peers[name].get('volume')) is int:row['volume']=peers[name]['volume']
            info['group_speakers'].append(row)
        values=[r['volume'] for r in info['group_speakers'] if r['member'] and 'volume' in r]
        if len(values)==len(rooms):info['group_level']=max(values)
        return info

def read_group(path,client,state,rooms,allowed):
    mapping=ha.targets(path)
    peers=state['ha_peers']
    if not set(rooms)<=set(allowed) or any(mapping.get(r)!=peers[r]['id'] for r in rooms):
        raise ValueError('Speaker assignment changed')
    ids=[mapping[r] for r in rooms]
    raw={name:ha._raw(client,mapping[name]) for name in rooms}
    if any(not ha.same_group(ha.members(x,mapping[name]),ids) for name,x in raw.items()):
        raise ValueError('Group changed')
    if not ha._same(path,rooms[0],raw[rooms[0]],state['radio_station_id']):
        raise ValueError('Playback session changed')
    return mapping,raw

def volume_transaction(path,state,rooms,allowed,member,value,whole,private):
    with rb._WRITE:
        client=rb._client(private)
        mapping,raw=read_group(path,client,state,rooms,allowed)
        domains=outputs.discover_group_domains(client,[mapping[name] for name in rooms])
        if any(domains.get(mapping[name])!=state['ha_peers'][name]['domain'] for name in rooms):
            raise ValueError('Group changed')
        before={}
        selected=rooms if whole else (member,)
        for name in selected:
            x=raw[name];v=ha.attrs(x).get('volume_level')
            if not ha.features(x)&4 or type(v) not in (int,float) or not 0<=v<=1:
                raise ValueError('Speaker volume unavailable')
            before[name]=round(v*100)
        highest=max(before.values(),default=0)
        desired={name:round(v*value/highest) if whole and highest else value for name,v in before.items()}
        for name,v in desired.items():
            current_map,current=read_group(path,client,state,rooms,allowed)
            if current_map[name]!=mapping[name] or not ha.features(current[name])&4:raise ValueError('Speaker volume unavailable')
            client.service('media_player','volume_set',{'entity_id':mapping[name],'volume_level':v/100})
        def confirmed():
            _,current=read_group(path,client,state,rooms,allowed)
            return all(type(ha.attrs(current[name]).get('volume_level')) in (int,float) and round(ha.attrs(current[name])['volume_level']*100)==v for name,v in desired.items())
        live.wait_for(confirmed,timeout=5,interval=.5,stage='HA speaker volume')

def command(path,key,state,target,allowed,anchor,source,member,action,value,private):
    ctx=context(path,state,target,allowed)
    if not ctx:raise ValueError('Radio group unavailable or changed')
    rooms,leader_state,candidates=ctx
    if not live.same_source(source,rooms):raise ValueError('Group changed')
    if action in ('group_join','group_leave'):
        if member not in candidates or candidates[member]!=action[6:]:raise ValueError('Group action unavailable')
        def work():ha.operate(path,rooms[0],member,leader_state,action[6:],private,allowed=allowed)
    elif action in ('group_volume','group_level'):
        if type(value) is not int or not 0<=value<=100 or (action=='group_volume' and member not in rooms):raise ValueError('Invalid speaker volume')
        selected=rooms if action=='group_level' else (member,)
        if any(type(state['ha_peers'][name].get('volume')) is not int for name in selected):raise ValueError('Speaker volume unavailable')
        def work():volume_transaction(path,leader_state,rooms,allowed,member,value,action=='group_level',private)
    else:raise ValueError('Invalid group action')
    with live._lock:
        if live.busy() or hand.busy():raise ValueError('Group action already running')
        live._expire_results(time.monotonic())
        return live._launch(str(path),key,member,action[6:] if action in ('group_join','group_leave') else action,anchor,work,None,native_topology=False)
