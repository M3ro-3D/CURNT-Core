"""Server-owned personal media shortcuts; never accept an unadvertised media URI."""
import hashlib,json,secrets
from pathlib import Path
from curnt.services import badgeware, android_search, mixed_music, music_assistant as ma, spotify_profiles as profiles, room_control
from curnt.services.tufty_library import uri_valid
from curnt.atomic_io import atomic_write_json

KINDS={'tracks':'track','albums':'album','playlists':'playlist','radio':'radio'}

def identity(cfg,api):
    root=Path(api.SETTINGS).parent
    # Spotify profiles are shared only with the same authorization. Other
    # providers have no verified user identity: isolate their device profiles.
    principal=profiles.scope(cfg) if cfg.get('provider')=='spotify_direct' else cfg['token']
    return hashlib.sha256(json.dumps([principal,ma.load(root)],sort_keys=True).encode()).hexdigest()

def scenes(cfg,api):
    if cfg.get('room_enabled') is not True: return []
    try: rooms,_=room_control.authenticate(api.SETTINGS,'Bearer '+cfg['token'])
    except PermissionError:return []
    room=rooms.get(cfg.get('_room_id'))
    if not room:return []
    pairs=room_control.navigation_items(room)
    if pairs is None:pairs=[(c['kind'],eid) for c in room.get('categories',[]) for eid in c.get('entities',[])]
    return [{'id':eid,'name':eid.split('.',1)[-1].replace('_',' ')} for kind,eid in pairs if kind=='scene' and room_control.allowed_room_entity(room,kind,eid)]

def rows(cfg,api):
    if cfg.get('hardware')!='android':return []
    return badgeware.load(api.SETTINGS).get('music_shortcuts',{}).get(identity(cfg,api),[])

def state(cfg,data,api):
    if cfg.get('hardware')=='android':
        data['shortcuts']=rows(cfg,api)
        data['shortcut_scenes']=scenes(cfg,api)

def execute(cfg,private,p,api):
    mixed_music.guard_scope(cfg,p,api)
    if cfg.get('hardware')!='android':raise ValueError('Android profile required')
    key=identity(cfg,api); action=p['action']; path=Path(api.SETTINGS)
    if action=='shortcut_save':
        c=p.get('category'); v=p.get('value'); name=p.get('name'); scene=p.get('scene','')
        if c not in KINDS or not isinstance(v,str) or not isinstance(name,str) or not 1<=len(name.strip())<=60:raise ValueError('Invalid shortcut')
        kind=KINDS[c]
        provider='radio' if c=='radio' else 'spotify_direct' if uri_valid(v,kind) else 'music_assistant' if mixed_music.uri_parts(v,kind) else ''
        if provider!='radio' and provider not in android_search.available_sources(cfg,api):raise ValueError('Source unavailable')
        if not provider:raise ValueError('Invalid media')
        if p.get('search_ref') and c!='radio':
            match=android_search.resolve(cfg,p,api)
        else:
            if c=='radio': items=api.library_items(cfg,None,c)
            elif provider=='music_assistant': items=ma.items(ma.client(path.parent),c)
            else:items=api.library_items(cfg,api.bridge(cfg,private),c)
            match=next((x for x in items if x.get('id')==v),None)
        if not match or match.get('available') is False or match.get('is_playable') is False:raise ValueError('Media not advertised')
        if provider=='music_assistant' and match.get('_provider',provider)!=provider:raise ValueError('Media source changed')
        if scene and scene not in {x['id'] for x in scenes(cfg,api)}:raise ValueError('Scene not assigned to room')
        item={'id':secrets.token_urlsafe(12),'name':name.strip(),'category':c,'value':v,'provider':provider,'media_name':str(match.get('name',v))[:180],'scene':scene,'scene_room':cfg.get('_room_id','') if scene else ''}
        with badgeware.locked(path) as doc:
            group=doc.setdefault('music_shortcuts',{}).setdefault(key,[])
            if len(group)>=20:raise ValueError('Maximum 20 shortcuts')
            group.append(item);atomic_write_json(path,doc,mode=0o600)
        return {'accepted':True,'confirmed':True,'shortcuts':rows(cfg,api)}
    if action=='shortcut_remove':
        with badgeware.locked(path) as doc:
            groups=doc.setdefault('music_shortcuts',{});groups[key]=[x for x in groups.get(key,[]) if x['id']!=p.get('value')];atomic_write_json(path,doc,mode=0o600)
        return {'accepted':True,'confirmed':True,'shortcuts':rows(cfg,api)}
    item=next((x for x in rows(cfg,api) if x['id']==p.get('value')),None)
    if not item:raise ValueError('Shortcut not found')
    c,v,provider=item['category'],item['value'],item['provider']
    if provider!='radio' and provider not in android_search.available_sources(cfg,api):raise ValueError('Source unavailable')
    scene=item.get('scene')
    # A configured scene may run only in the room where it was selected.
    scene_ok=bool(scene and item.get('scene_room')==cfg.get('_room_id') and scene in {x['id'] for x in scenes(cfg,api)})
    cmd={'action':'play_media','category':c,'value':v,'source':api.selected_room(cfg),'expected_account_scope':profiles.scope(cfg),'_android_client':True,'scoped':True,'ordered_album':c=='albums'}
    if provider!='radio':
        row={'id':v,'name':item['media_name'],'media_type':KINDS[c],'_provider':provider,'catalogue_source':provider}
        cmd['search_ref']=android_search._reference_rows(android_search.scope(cfg,api),c,[row])['items'][0]['search_ref']
    result=api.command(cfg,private,cmd)
    if scene:
        result['scene_applied']=False
        if scene_ok and result.get('accepted') is True:
            try:
                room_control.command(room_control.HA(private),'scene',scene,'activate',None)
                result['scene_applied']=True
            except (ValueError,OSError,RuntimeError):pass
        if not result['scene_applied']:result['scene_warning']=True
    return result
