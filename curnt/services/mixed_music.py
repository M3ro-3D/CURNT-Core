"""Unified Android catalogue, using only explicitly assigned room outputs.

The native Spotify configuration remains authoritative for account and room
permissions. Music Assistant is a supplementary catalogue, not a fallback for
an unsuccessful write. Provider media IDs and references stay server scoped.
"""
from pathlib import Path
import logging, re, threading
from urllib.parse import urlencode
from curnt.services import music_assistant as ma, spotify_profiles as profiles, raumfeld_multiroom as multiroom

LOG=logging.getLogger(__name__)
KINDS=ma.CATEGORIES
_LOCK=threading.RLock()


def enabled(cfg,api):
    targets=cfg.get('_room_targets') or {}
    return (cfg.get('hardware')=='android' and cfg.get('provider')=='spotify_direct' and cfg.get('combined_music',True)
            and bool(cfg.get('_room_id')) and bool(targets.get('spotify_direct'))
            and targets.get('spotify_direct')==api.selected_room(cfg)
            and bool(targets.get('music_assistant')) and ma.enabled(Path(api.SETTINGS).parent))


def target(cfg):return cfg['_room_targets']['music_assistant']

def client(api):return ma.client(Path(api.SETTINGS).parent)


def uri_parts(uri,kind):
    if not isinstance(uri,str) or len(uri)>512:return None
    m=re.fullmatch(r'([A-Za-z0-9_-]+)://'+re.escape(kind)+r'/([^\x00-\x20?#]+)',uri)
    if not m or m.group(1).lower() in ('http','https','file','ftp','data'):return None
    return m.groups()


def row(raw,kind):
    if not isinstance(raw,dict) or not uri_parts(raw.get('uri'),kind) or not isinstance(raw.get('name'),str) or not raw['name'] or raw.get('available') is False:return None
    artists=raw.get('artists') or []
    spotify=[]
    parts=uri_parts(raw['uri'],kind)
    if (parts[0]=='spotify' or parts[0].startswith('spotify--')) and re.fullmatch('[A-Za-z0-9]+',parts[1]):spotify.append('spotify:'+kind+':'+parts[1])
    for mapping in raw.get('provider_mappings') or []:
        if isinstance(mapping,dict) and mapping.get('provider_domain')=='spotify' and isinstance(mapping.get('item_id'),str) and re.fullmatch('[A-Za-z0-9]+',mapping['item_id']):spotify.append('spotify:'+kind+':'+mapping['item_id'])
    domains={m.get('provider_domain') for m in raw.get('provider_mappings') or [] if isinstance(m,dict) and isinstance(m.get('provider_domain'),str) and m.get('available') is not False}
    media_provider=next(iter(domains)) if len(domains)==1 else parts[0] if parts[0]!='library' else ''
    return {'id':raw['uri'],'name':raw['name'],'media_type':kind,'subtitle':', '.join(a['name'] for a in artists if isinstance(a,dict) and isinstance(a.get('name'),str)), '_spotify_ids':spotify, '_provider':'music_assistant', 'catalogue_source':'music_assistant', 'media_provider':media_provider}


def merge(native,other,priority='spotify_direct',bookmarked=()):
    """Deduplicate only exact provider identifiers, never names or track numbers."""
    native_ids={x['id'] for x in native}
    mapped={i for x in other for i in x.get('_spotify_ids',[]) if i in native_ids}
    if priority=='music_assistant':
        protected=native_ids.intersection(bookmarked)
        rows=[*filter(lambda x:not protected.intersection(x.get('_spotify_ids',[])),other),*[x for x in native if x['id'] not in mapped or x['id'] in protected]]
    else:
        rows=[*native,*[x for x in other if not native_ids.intersection(x.get('_spotify_ids',[]))]]
    out=[];seen=set()
    for x in rows:
        if x['id'] not in seen:out.append(x);seen.add(x['id'])
    return out


def bookmarked_albums(cfg,private,category,api):
    if category!='albums':return ()
    from curnt.services import spotify_bookmarks
    try:return [x['album_uri'] for x in spotify_bookmarks.list_items(api.bridge(cfg,private))]
    except (OSError,ValueError,RuntimeError,AttributeError):return ()


def fetch_search(cfg,private,query,category,api):
    kind=KINDS[category];native=[];other=[];failed=[]
    from curnt.services.tufty_library import uri_valid
    try:
        data=api.bridge(cfg,private)._api('/search?'+urlencode({'q':query,'type':kind,'limit':10}))
        if not isinstance(data,dict):raise ValueError('Invalid Spotify response')
        for x in (data.get(category) or {}).get('items',[]):
            if not isinstance(x,dict) or not uri_valid(x.get('uri'),kind) or not x.get('name') or x.get('is_playable') is False:continue
            native.append({'id':x['uri'],'name':x['name'],'media_type':kind,'subtitle':', '.join(a['name'] for a in x.get('artists',[]) if isinstance(a,dict) and isinstance(a.get('name'),str))})
    except (OSError,ValueError,RuntimeError):failed.append('spotify_direct')
    try:
        data=client(api).call('music/search',search_query=query,media_types=[kind],limit=10,library_only=False)
        if not isinstance(data,dict) or not isinstance(data.get(category),list):raise ValueError('Invalid Music Assistant response')
        other=[r for x in data[category] if (r:=row(x,kind))]
    except (OSError,ValueError,RuntimeError):failed.append('music_assistant')
    if len(failed)==2:raise RuntimeError('Music catalogues unavailable')
    return merge(native,other,'spotify_direct',bookmarked_albums(cfg,private,category,api)),bool(failed)


def fetch_library(cfg,private,category,api):
    from curnt.services import tufty_library as lib
    kind=KINDS[category];native=[];other=[];failed=[]
    try:
        music=api.bridge(cfg,private);native=lib.items(music,category)
        native=lib.sorted_items(music,native,cfg.get('media_sort',{}).get(category,'spotify'))
    except (OSError,ValueError,RuntimeError):failed.append('spotify_direct')
    try:
        other=ma.items(client(api),category,with_identity=True)
    except (OSError,ValueError,RuntimeError):failed.append('music_assistant')
    if len(failed)==2:raise RuntimeError('Music libraries unavailable')
    rows=merge(native,other,'spotify_direct',bookmarked_albums(cfg,private,category,api))
    if cfg.get('media_sort',{}).get(category)=='alphabetical':rows.sort(key=lambda x:x['name'].casefold())
    return rows,bool(failed)


def browse(cfg,private,category,media_id,ref,offset,api,search):
    if category not in ('albums','artists','playlists') or type(offset) is not int or not 0<=offset<=10000:raise ValueError('Invalid catalogue parent')
    parts=uri_parts(media_id,KINDS[category]);key=search.scope(cfg,api)
    if not parts:raise ValueError('Invalid catalogue parent')
    if ref:parent=search.resolve(cfg,{'search_ref':ref,'category':category,'value':media_id,'source':key[2]},api)
    else:parent=next((x for x in ma.items(client(api),category,with_identity=True) if x['id']==media_id),None) if category in api.exposed_categories(cfg) else None
    if not parent or parent.get('_provider')!='music_assistant':raise ValueError('Unadvertised Music Assistant parent')
    provider,item_id=parts
    endpoint={'albums':'music/albums/album_tracks','artists':'music/artists/artist_albums','playlists':'music/playlists/playlist_tracks'}[category]
    child='albums' if category=='artists' else 'tracks'
    # MA album and artist calls return ordered lists; paginate locally rather
    # than invent unsupported API paging parameters.
    data=client(api).read(endpoint,ttl=60,item_id=item_id,provider_instance_id_or_domain=provider)
    if not isinstance(data,list):raise ValueError('Invalid Music Assistant catalogue')
    if search.scope(cfg,api)!=key:raise ValueError('Configuration changed')
    rows=[r for x in data[offset:offset+10] if (r:=row(x,KINDS[child]))]
    return search._reference_rows(key,child,rows,category=child,next_offset=offset+10 if len(data)>offset+10 else -1)


def state(cfg,private,api):
    native=None
    try:native=api._single_state(cfg,private)
    except (OSError,ValueError,RuntimeError):pass
    other=None
    try:other=ma.state(client(api),target(cfg))
    except (OSError,ValueError,RuntimeError):pass
    local=api.selected_room(cfg)
    own_native=bool(native and native.get('source')==local and native.get('playing') is True)
    own_other=bool(other and other.get('ha_state') in ('playing','buffering'))
    if own_native and own_other:
        # Never choose a controller arbitrarily if independent outputs both play.
        return {'source':'','playing':False,'ha_state':'unavailable','title':'','artist':'','cover_reference':'','audio_source':'','mixed_conflict':True,'sources':[]}
    if other and (own_other or (other.get('ha_state')=='paused' and not own_native and not (native and native.get('playing')))):
        return {**other,'source':local,'actual_source':target(cfg),'sources':[local]}
    if native is not None:return native
    if other and other.get('ha_state')!='unavailable':return {**other,'source':local,'actual_source':target(cfg),'sources':[local]}
    raise RuntimeError('Music playback state unavailable')


def active_native(cfg,private,api):
    native=api._single_state(cfg,private)
    return native if native.get('source')==api.selected_room(cfg) else None


def stop_ma_if_playing(cfg,api,*,allow_unavailable=False):
    from curnt.services.raumfeld_live import wait_for
    requested=target(cfg)
    service=client(api)
    player=ma.player_for_target(service,requested,True)
    if not player:raise ValueError('Music Assistant target unavailable')
    problem=ma.independent_problem(player)
    if problem:
        if 'using another source' in problem:
            # Fresh player topology confirms that MA is not the queue owner.
            return
        raise ValueError(problem)
    p,q=ma.player_queue(service,requested,True)
    if q.get('state') in ('playing','buffering'):
        pid=p['player_id']
        if q.get('active') is not True or p.get('active_source')!=pid:raise ValueError('Music Assistant queue ownership not confirmed')
        item=(q.get('current_item') or {}).get('queue_item_id')
        ma.control(service,requested,'pause')
        def paused():
            latest,queue=ma.player_queue(service,requested,True)
            if latest['player_id']!=pid or latest.get('active_source') not in ('',None,pid):raise ValueError('Music Assistant source changed')
            if item and (queue.get('current_item') or {}).get('queue_item_id') not in (item,None):raise ValueError('Music Assistant queue changed')
            return queue.get('state') in ('paused','idle')
        wait_for(paused,timeout=6,interval=.5,stage='Music Assistant pause')
    elif q.get('state') not in ('paused','idle'):raise ValueError('Music Assistant playback state unavailable')


def guard_scope(cfg,payload,api):
    if payload.get('_android_client') is not True:raise ValueError('Android client required')
    if not api.selected_room(cfg) or payload.get('source')!=api.selected_room(cfg):raise ValueError('Playback target changed')
    if payload.get('expected_account_scope')!=profiles.scope(cfg):raise ValueError('Spotify profile changed')


def guard_listening_scope(cfg,payload,api):
    """Only authenticated native Presto/Android profiles (or web remote) use comfort actions."""
    if cfg.get('hardware')=='presto' and payload.get('_presto_client') is True:
        if not api.selected_room(cfg) or payload.get('source')!=api.selected_room(cfg):raise ValueError('Playback target changed')
        if payload.get('expected_account_scope')!=profiles.scope(cfg):raise ValueError('Spotify profile changed')
    elif cfg.get('hardware')=='android':guard_scope(cfg,payload,api)
    else:raise ValueError('Listening client required')

def command(cfg,private,payload,api):
    """Return None for unchanged native actions. Never replay a failed command."""
    from curnt.services import android_search,radio_handoff,raumfeld_live
    action=payload.get('action')
    if payload.get('_android_client') is not True:raise ValueError('Android client required')
    controls=('play','pause','toggle','previous','next','shuffle','repeat','volume')
    with _LOCK:
        if action in controls and payload.get('audio_source')=='music_assistant':
            guard_scope(cfg,payload,api)
            if payload.get('expected_source')!=api.selected_room(cfg):raise ValueError('Playback target changed')
            try:native=active_native(cfg,private,api)
            except (OSError,ValueError,RuntimeError):native=None
            if native and native.get('playing'):raise ValueError('Audio source changed; refresh playback')
            return ma.control(client(api),target(cfg),action,payload.get('value'))
        if action in ('play_media','play_playlist'):
            guard_scope(cfg,payload,api)
            category=payload.get('category') if action=='play_media' else 'playlists'
            value=payload.get('value')
            if category in KINDS and uri_parts(value,KINDS[category]):
                if payload.get('search_ref'):row=android_search.resolve(cfg,payload,api)
                else:row=next((x for x in ma.items(client(api),category,with_identity=True) if x['id']==value),None) if category in api.exposed_categories(cfg) else None
                if not row or row.get('_provider')!='music_assistant':raise ValueError('Unadvertised Music Assistant item')
                if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Group change in progress')
                service=client(api);player=ma.player_for_target(service,target(cfg),True)
                if not player:raise ValueError('Music Assistant target unavailable')
                native=active_native(cfg,private,api)
                problem=ma.independent_problem(player)
                if problem and not ('using another source' in problem and native and native.get('playing')):raise ValueError(problem)
                if native and native.get('playing'):
                    if native.get('audio_source')=='radio':raise ValueError('Pause radio before switching playback')
                    if multiroom.members(native.get('actual_source',native.get('source'))):raise ValueError('Leave playback group before switching source')
                    music=api.bridge(cfg,private);live=music.state()
                    if not live.get('device_id') or live.get('device_id')!=native.get('device_id') or live.get('source')!=api.selected_room(cfg) or not live.get('playing'):raise ValueError('Native playback target changed')
                    music.command('pause',device_id=live['device_id'])
                    def paused():
                        latest=raumfeld_live.playback_sample(music)
                        if latest.get('device_id')!=live['device_id'] or latest.get('source')!=live.get('source') or latest.get('track_id')!=live.get('track_id'):raise ValueError('Native playback changed')
                        return not latest.get('playing') and latest.get('ha_state') in ('paused','idle')
                    raumfeld_live.wait_for(paused,timeout=6,interval=.5,stage='Spotify pause before MA')
                profiles.verify(cfg)
                confirmed,_=ma.player_queue(service,target(cfg),True)
                if confirmed['player_id']!=player['player_id']:raise ValueError('Music Assistant target changed')
                ma.submit_play(service,confirmed,row['id'])
                return {'accepted':True,'confirmed':False,'target':api.selected_room(cfg)}
            # Validate an advertised native item before interrupting MA.
            if category in KINDS:
                if payload.get('search_ref'):row=android_search.resolve(cfg,payload,api)
                else:row=next((x for x in api.library_items(cfg,api.bridge(cfg,private),category) if x['id']==value),None)
                if not row or row.get('_provider')=='music_assistant':raise ValueError('Media not advertised')
                if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Group change in progress')
                stop_ma_if_playing(cfg,api)
            elif category in ('radio','football','episodes','podcasts'):
                # Validate the advertised selection and native target before
                # interrupting an active MA session.
                from curnt.services import raumfeld_radio,radio_browser,ard_sounds
                if category in ('radio','football'):
                    rows=api.library_items(cfg,None,category)
                    path=Path(api.SETTINGS).parent;local=api.radio_target(cfg) if hasattr(api,'radio_target') else api.selected_room(cfg)
                    allowed=ard_sounds.targets(path) if category=='football' else radio_browser.targets(path) if isinstance(value,str) and value.startswith(radio_browser.PREFIX) else [room for room in raumfeld_radio.all_rooms(path) if raumfeld_radio.available(path,room)]
                    if local not in allowed:raise ValueError('Radio not available for target')
                elif payload.get('search_ref') and category=='episodes':
                    found=android_search.resolve(cfg,payload,api)
                    rows=[found] if found.get('media_type')=='episode' and found.get('_provider')!='music_assistant' else []
                else:rows=api.library_items(cfg,api.bridge(cfg,private),category,payload.get('show'))
                if not any(r['id']==value for r in rows):raise ValueError('Media not advertised')
                if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Group change in progress')
                if category in ('radio','football'):
                    stop_ma_if_playing(cfg,api,allow_unavailable=True)
                else:stop_ma_if_playing(cfg,api)
        elif action in ('bookmark_resume','bookmark_from_start'):
            guard_scope(cfg,payload,api)
            from curnt.services import spotify_bookmarks
            if not spotify_bookmarks.find(api.bridge(cfg,private),payload.get('value')):raise ValueError('Bookmark not found')
            if radio_handoff.busy() or raumfeld_live.busy():raise ValueError('Group change in progress')
            stop_ma_if_playing(cfg,api)
        elif (action in controls or action in ('takeover','join','leave','resume_episode','group_join','group_leave','group_volume','group_level')) and payload.get('audio_source')!='radio':
            try:other=ma.state(client(api),target(cfg))
            except (OSError,ValueError,RuntimeError):other={}
            if other.get('ha_state') in ('playing','buffering'):raise ValueError('Audio source changed; refresh playback')
        # Execute native writes while holding the same handoff lock, rather
        # than allowing another mixed-client command between pause and play.
        return api._single_command(cfg,private,payload)
