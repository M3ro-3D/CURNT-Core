"""One group-panel contract; route explicit requests to verified backends.

Room permissions and media-session checks live on the master. No UI learns
vendor-specific IDs or API commands. Existing native Raumfeld paths stay intact.
"""
from collections import Counter
from curnt.services import raumfeld_live as live, radio_handoff as hand, ha_radio

def radio_targets(path, doc, choices, legacy_targets=None):
    """Use only the authorized room choices, never all discovered devices."""
    from curnt.services import raumfeld_radio as radio, unified_audio as ua, room_targets
    known=set(radio.all_rooms(path));native=set(radio.known_rooms(path))
    if choices is None:
        return {name:label for name,label in (legacy_targets or {}).items() if name in known and ',' not in name}
    candidates=[]
    for rid,choice in choices.items():
        routes=ua.routes(doc,rid)
        if routes is not None:
            endpoint=routes.get('raumfeld_chime')
            name=radio.native_room_for_endpoint(path,endpoint) if endpoint else routes.get('radio_browser','')
            if endpoint and name not in native:continue
            if endpoint and any(sid!=(doc.get('room_speaker_ids') or {}).get(rid) and item.get('routes',{}).get('radio_browser')==name for sid,item in (doc.get('logical_speakers') or {}).items()):continue
        else:
            name=room_targets.explicit(doc,rid).get('radio_browser') or choice.get('music_target','')
        if name in known and ',' not in name:candidates.append((name,choice['name']))
    counts=Counter(name for name,_ in candidates)
    return {name:label for name,label in candidates if counts[name]==1}

def _ordered(info):
    rows=info.get('group_speakers')
    if isinstance(rows,list):
        info={**info,'group_speakers':sorted(rows,key=lambda row:(not row.get('member'),str(row.get('name','')).casefold()))}
    return info

def radio_panel(path,key,state,target,allowed,anchor):
    if state.get('radio_backend') in ha_radio.BACKENDS:
        from curnt.services import ha_group_panel
        return _ordered(ha_group_panel.panel(path,key,state,target,allowed,anchor))
    return _ordered(hand.panel(path,key,state,target,allowed,anchor))

def radio_command(path,key,state,target,allowed,anchor,source,member,action,value,private):
    if state.get('radio_backend') in ha_radio.BACKENDS:
        from curnt.services import ha_group_panel
        return ha_group_panel.command(path,key,state,target,allowed,anchor,source,member,action,value,private)
    return hand.panel_command(path,key,state,target,allowed,anchor,source,member,action,value)

def spotify_panel(path,key,state,target,allowed):
    return _ordered(live.group_options(path,key,state,target,allowed))
