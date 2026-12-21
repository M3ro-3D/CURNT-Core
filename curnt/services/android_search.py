"""On-demand Android catalogue search; existing Presto/Tufty paths unchanged."""
import hashlib, secrets, threading, time
from urllib.parse import urlencode
from pathlib import Path
from collections import OrderedDict

KINDS={'artists':'artist','albums':'album','playlists':'playlist','tracks':'track'}
SEARCH_KINDS={**KINDS,'podcasts':'show','episodes':'episode'}
LOCK=threading.RLock()
RESULTS=OrderedDict()
LAST={}
TTL=600

def scope(cfg, api):
    return (hashlib.sha256(cfg['token'].encode()).hexdigest(),api.library_scope(cfg),api.selected_room(cfg))

def available_sources(cfg,api):
    from curnt.services import mixed_music
    provider=cfg.get('provider','home_assistant')
    if not api.selected_room(cfg) or provider in ('radio_browser','alexa'):return []
    if mixed_music.enabled(cfg,api):return ['spotify_direct','music_assistant']
    return [provider]


def filtered_search(cfg,private,query,category,api,source):
    from curnt.services import mixed_music
    from curnt.services.tufty_library import uri_valid
    from concurrent.futures import ThreadPoolExecutor
    query=query.strip()
    if cfg.get('hardware')!='android' or not 2<=len(query)<=120 or category not in (*SEARCH_KINDS,'all'):
        raise ValueError('Invalid search')
    available=available_sources(cfg,api)
    if source!='all' and source not in available:raise ValueError('Music source not available for this room')
    sources=available if source=='all' else [source]
    if not sources:raise ValueError('No music catalogue configured')
    cats=list(SEARCH_KINDS) if category=='all' else [category]
    if 'spotify_direct' not in sources:cats=[c for c in cats if c in KINDS]
    if not cats:raise ValueError('This media type is not available for the selected source')
    if not any(c in KINDS for c in cats):sources=[src for src in sources if src=='spotify_direct']
    key=scope(cfg,api);now=time.monotonic()
    with LOCK:
        for k,v in list(LAST.items()):
            if now-v>TTL:LAST.pop(k,None)
        if now-LAST.get(key[0],-100)<2:raise ValueError('Please wait before searching again')
        LAST[key[0]]=now
    def fetch(src):
        rows={c:[] for c in cats}
        if src=='spotify_direct':
            data=api.bridge(cfg,private)._api('/search?'+urlencode({'q':query,'type':','.join(SEARCH_KINDS[c] for c in cats),'limit':10}))
            if not isinstance(data,dict):raise ValueError('Invalid Spotify response')
            for c in cats:
                for x in (data.get({'podcasts':'shows','episodes':'episodes'}.get(c,c)) or {}).get('items',[])[:10]:
                    if not isinstance(x,dict) or not uri_valid(x.get('uri'),SEARCH_KINDS[c]) or not x.get('name') or x.get('is_playable') is False:continue
                    rows[c].append({'id':x['uri'],'name':x['name'],'media_type':SEARCH_KINDS[c],'subtitle':', '.join(a['name'] for a in (x.get('artists') or []) if isinstance(a,dict) and isinstance(a.get('name'),str)), 'catalogue_source':src})
        elif src=='music_assistant':
            ma_cats=[c for c in cats if c in KINDS]
            if not ma_cats:return rows
            data=mixed_music.client(api).call('music/search',search_query=query,media_types=[KINDS[c] for c in ma_cats],limit=10,library_only=False)
            if not isinstance(data,dict):raise ValueError('Invalid Music Assistant response')
            for c in ma_cats:
                if not isinstance(data.get(c),list):raise ValueError('Invalid Music Assistant response')
                rows[c]=[r for x in data[c][:10] if (r:=mixed_music.row(x,KINDS[c]))]
        else:
            for c in cats:
                rows[c]=[{**x,'catalogue_source':src} for x in api.library_items(cfg,api.bridge(cfg,private),c) if query.casefold() in x['name'].casefold()][:10]
        return rows
    result={};failed=[];rate_limited=None
    with ThreadPoolExecutor(max_workers=min(2,len(sources))) as pool:
        pending={src:pool.submit(fetch,src) for src in sources}
        for src,future in pending.items():
            try:result[src]=future.result()
            except (OSError,ValueError,RuntimeError) as exc:
                failed.append(src)
                if src=='spotify_direct' and getattr(exc,'code',None)==429:rate_limited=exc
    if not result:
        if rate_limited is not None:raise rate_limited
        raise RuntimeError('Music catalogues unavailable')
    if scope(cfg,api)!=key:raise ValueError('Configuration changed')
    items=[]
    for c in cats:
        native=result.get('spotify_direct',{}).get(c,[])
        other=result.get('music_assistant',{}).get(c,[])
        merged=mixed_music.merge(native,other,'spotify_direct')+result.get('home_assistant',{}).get(c,[])
        for item in _reference_rows(key,c,merged)['items']:
            items.append({**item,'category':c})
    return {'items':items,'search_mode':'library' if sources==['home_assistant'] else 'catalogue','partial':bool(failed),'failed_sources':failed,'category':category}


def radio_search(cfg,private,query,api):
    """Explicit, ref-scoped Spotify track search for a radio discovery; no playback."""
    from curnt.services.tufty_library import uri_valid
    query=query.strip();key=scope(cfg,api);now=time.monotonic()
    if cfg.get('hardware') not in ('presto','android') or cfg.get('provider')!='spotify_direct' or not key[2] or not 2<=len(query)<=120:raise ValueError('Invalid radio search')
    with LOCK:
        for k,v in list(LAST.items()):
            if now-v>TTL:LAST.pop(k,None)
        if now-LAST.get(key[0],-100)<2:raise ValueError('Please wait before searching again')
        LAST[key[0]]=now
    data=api.bridge(cfg,private)._api('/search?'+urlencode({'q':query,'type':'track','limit':10}))
    rows=[]
    for x in (data.get('tracks') or {}).get('items',[])[:10]:
        if not isinstance(x,dict) or not uri_valid(x.get('uri'),'track') or not x.get('name') or x.get('is_playable') is False:continue
        rows.append({'id':x['uri'],'name':x['name'],'media_type':'track','subtitle':', '.join(a['name'] for a in (x.get('artists') or []) if isinstance(a,dict) and isinstance(a.get('name'),str)),'catalogue_source':'spotify_direct'})
    if scope(cfg,api)!=key:raise ValueError('Configuration changed')
    return _reference_rows(key,'tracks',rows)

def search(cfg, private, query, category, api):
    if cfg.get('hardware') not in ('presto','android'):raise ValueError('Presto profile required')
    query=query.strip()
    if not 2<=len(query)<=120 or category not in KINDS:raise ValueError('Invalid search')
    kind=KINDS[category]; provider=cfg.get('provider','home_assistant')
    if provider in ('radio_browser','alexa'):raise ValueError('No music catalogue configured')
    key=scope(cfg,api)
    if not key[2]:raise ValueError('No playback target configured')
    now=time.monotonic()
    with LOCK:
        for k,v in list(LAST.items()):
            if now-v>TTL:LAST.pop(k,None)
        if now-LAST.get(key[0],-100)<2:raise ValueError('Please wait before searching again')
        LAST[key[0]]=now
    from curnt.services import mixed_music
    if mixed_music.enabled(cfg,api):
        rows,partial=mixed_music.fetch_search(cfg,private,query,category,api)
        if scope(cfg,api)!=key:raise ValueError('Configuration changed')
        return _reference_rows(key,category,rows,partial=partial)
    mode='catalogue'; rows=[]
    if provider=='spotify_direct':
        from curnt.services.tufty_library import uri_valid
        data=api.bridge(cfg,private)._api('/search?'+urlencode({'q':query,'type':kind,'limit':10}))
        for x in (data.get(category) or {}).get('items',[]):
            if not isinstance(x,dict) or not uri_valid(x.get('uri'),kind) or not x.get('name') or x.get('is_playable') is False:continue
            rows.append({'id':x['uri'],'name':x['name'],'media_type':kind,'subtitle':', '.join(a['name'] for a in (x.get('artists') or []) if isinstance(a,dict) and isinstance(a.get('name'),str))})
    elif provider=='music_assistant':
        from curnt.services import music_assistant as ma
        data=ma.client(Path(api.SETTINGS).parent).call('music/search',search_query=query,media_types=[kind],limit=10,library_only=False)
        if not isinstance(data,dict) or not isinstance(data.get(category),list):raise ValueError('Invalid Music Assistant response')
        rows=[r for x in data[category][:30] if (r:=mixed_music.row(x,kind))]
    else:
        mode='library'; rows=[x for x in api.library_items(cfg,api.bridge(cfg,private),category) if query.casefold() in x['name'].casefold()][:30]
    if scope(cfg,api)!=key:raise ValueError('Configuration changed')
    with LOCK:
        for r,v in list(RESULTS.items()):
            if now-v[0]>TTL:RESULTS.pop(r,None)
        out=[]
        for row in rows[:30]:
            ref=secrets.token_urlsafe(24)
            RESULTS[ref]=(time.monotonic(),key,category,dict(row))
            out.append({**{k:v for k,v in row.items() if not k.startswith('_')},'search_ref':ref})
        while len(RESULTS)>512:RESULTS.popitem(last=False)
    return {'items':out,'search_mode':mode}

def resolve(cfg,payload,api):
    ref=payload.get('search_ref')
    if not isinstance(ref,str):raise ValueError('Invalid search reference')
    key=scope(cfg,api)
    with LOCK: entry=RESULTS.get(ref)
    if not entry or time.monotonic()-entry[0]>TTL or entry[1]!=key or entry[2]!=payload.get('category') or entry[3]['id']!=payload.get('value') or cfg.get('hardware') not in ('presto','android') or not key[2] or payload.get('source')!=key[2]:raise ValueError('Search result expired or playback target changed; search again')
    return entry[3]


def _reference_rows(key, child_category, rows, mode='catalogue', **extra):
    now=time.monotonic()
    with LOCK:
        for ref,entry in list(RESULTS.items()):
            if now-entry[0]>TTL:RESULTS.pop(ref,None)
        out=[]
        for row in rows:
            ref=secrets.token_urlsafe(24)
            RESULTS[ref]=(now,key,child_category,dict(row))
            out.append({**{k:v for k,v in row.items() if not k.startswith('_')},'search_ref':ref})
        while len(RESULTS)>512:RESULTS.popitem(last=False)
    return {'items':out,'search_mode':mode,**extra}


def browse(cfg, private, category, value, ref, offset, api):
    """Only authenticated, advertised parents; fixed Spotify paths, no arbitrary URLs."""
    from curnt.services.tufty_library import uri_valid
    from curnt.services import mixed_music
    if (mixed_music.enabled(cfg,api) or (cfg.get('hardware')=='android' and cfg.get('provider')=='music_assistant')) and category in KINDS and mixed_music.uri_parts(value,KINDS[category]):
        import sys
        return mixed_music.browse(cfg,private,category,value,ref,offset,api,sys.modules[__name__])
    if cfg.get('hardware') not in ('presto','android') or cfg.get('provider')!='spotify_direct':
        raise ValueError('Catalogue browsing is currently available for Spotify Direct only')
    key=scope(cfg,api)
    if not key[2]:raise ValueError('No playback target configured')
    if category not in ('artists','albums','playlists','podcasts') or not uri_valid(value,SEARCH_KINDS[category]):raise ValueError('Invalid catalogue parent')
    if type(offset) is not int or not 0<=offset<=10000:raise ValueError('Invalid page')
    provider=api.bridge(cfg,private)
    if ref:
        resolve(cfg,{'search_ref':ref,'category':category,'value':value,'source':key[2]},api)
    elif not any(row.get('id')==value for row in api.library_items(cfg,provider,category)):
        raise ValueError('Media not advertised')
    # Distinct bounded pages; no automatic traversal or prefetch of the catalogue.
    if category=='artists': endpoint='/artists/'+value.split(':')[-1]+'/albums'; child='albums'
    elif category=='albums': endpoint='/albums/'+value.split(':')[-1]+'/tracks'; child='tracks'
    elif category=='podcasts': endpoint='/shows/'+value.split(':')[-1]+'/episodes'; child='episodes'
    else: endpoint='/playlists/'+value.split(':')[-1]+'/tracks'; child='tracks'
    params={'limit':10,'offset':offset}
    if category=='artists':params['include_groups']='album,single,compilation,appears_on'
    data=provider._api(endpoint+'?'+urlencode(params))
    if not isinstance(data,dict) or not isinstance(data.get('items'),list):raise ValueError('Invalid catalogue response')
    rows=[]; seen=set()
    for raw in data['items']:
        x=raw.get('track',raw.get('item')) if category=='playlists' and isinstance(raw,dict) else raw
        if not isinstance(x,dict) or not uri_valid(x.get('uri'),SEARCH_KINDS[child]) or not x.get('name') or x.get('is_playable') is False or x['uri'] in seen:continue
        seen.add(x['uri']); row={'id':x['uri'],'name':x['name'],'media_type':SEARCH_KINDS[child],'subtitle':', '.join(a['name'] for a in (x.get('artists') or []) if isinstance(a,dict) and isinstance(a.get('name'),str))}
        if child=='albums':row['date']=x.get('release_date','')
        rows.append(row)
    if scope(cfg,api)!=key:raise ValueError('Configuration changed')
    return _reference_rows(key,child,[{**r,'catalogue_source':'spotify_direct'} for r in rows],category=child,next_offset=offset+len(data['items']) if data.get('next') and data['items'] else -1)


def shared_item(cfg, private, uri, api):
    """Resolve an explicitly shared Spotify item, never fetch a user-supplied URL."""
    from curnt.services.tufty_library import uri_valid
    if cfg.get('hardware')  not in ('presto','android') or cfg.get('provider') != 'spotify_direct':
        raise ValueError('Spotify Direct required for shared links')
    if not isinstance(uri,str) or len(uri)>100:raise ValueError('Invalid Spotify link')
    parts=uri.split(':')
    if len(parts)!=3 or parts[1] not in ('album','playlist','track','artist') or not uri_valid(uri,parts[1]):
        raise ValueError('Invalid Spotify link')
    kind=parts[1]; category=kind+'s'; key=scope(cfg,api)
    if not key[2]:raise ValueError('No playback target configured')
    with LOCK:
        now=time.monotonic()
        for k,v in list(LAST.items()):
            if now-v>TTL:LAST.pop(k,None)
        if now-LAST.get(key[0],-100)<2:raise ValueError('Please wait before searching again')
        LAST[key[0]]=now
    x=api.bridge(cfg,private)._api('/'+category+'/'+parts[2])
    if not isinstance(x,dict) or x.get('uri')!=uri or not x.get('name') or x.get('is_playable') is False:
        raise ValueError('Shared item unavailable')
    row={'id':uri,'name':x['name'],'media_type':kind,'subtitle':', '.join(a['name'] for a in (x.get('artists') or []) if isinstance(a,dict) and isinstance(a.get('name'),str))}
    if scope(cfg,api)!=key:raise ValueError('Configuration changed')
    return _reference_rows(key,category,[row],category=category)
