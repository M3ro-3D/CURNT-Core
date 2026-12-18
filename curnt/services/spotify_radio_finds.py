"""Explicit radio discoveries, Spotify account-bound; never issues player commands."""
from pathlib import Path
from urllib.parse import urlencode
import json
from curnt.atomic_io import atomic_write_json
from curnt.services import spotify_bookmarks as b, spotify_direct as direct, android_search, mixed_music
from curnt.services.tufty_library import uri_valid

def permissions(provider):
    b.identity(provider)
    raw=direct.credentials(provider.token_path).get('scope','')
    scopes=set(raw.split()) if isinstance(raw,str) else set()
    return {'favorite':'user-library-modify' in scopes,'playlist':bool(scopes & {'playlist-modify-private','playlist-modify-public'}),'create_private':'playlist-modify-private' in scopes}

def path_for(provider):
    return Path(provider.token_path).parent/'spotify_radio_finds.json'

def default(provider):
    try:
        doc=json.loads(path_for(provider).read_text())
    except FileNotFoundError:return None
    if isinstance(doc,dict) and doc.get('owner')==b.owner(provider):
        row=doc.get('playlist')
        if isinstance(row,dict) and uri_valid(row.get('id'),'playlist'):return row
    return None

def playlists(provider):
    """List only owned, scope-compatible playlists; no name-based guessing."""
    user=provider._api('/me')
    uid=user.get('id') if isinstance(user,dict) else None
    if not uid:raise ValueError('Spotify-Konto konnte nicht bestätigt werden')
    scopes=direct.credentials(provider.token_path).get('scope','')
    scopes=set(scopes.split()) if isinstance(scopes,str) else set()
    out=[]
    for n,page in enumerate(provider.playlist_pages()):
        for x in page['items']:
            if not isinstance(x,dict) or not uri_valid(x.get('uri'),'playlist') or (x.get('owner') or {}).get('id')!=uid:continue
            if x.get('public') is True and 'playlist-modify-public' not in scopes:continue
            if x.get('public') is not True and 'playlist-modify-private' not in scopes:continue
            out.append({'id':x['uri'],'name':str(x.get('name') or '')[:180]})
        if n>=19:break
    b.identity(provider)
    return sorted(out,key=lambda x:x['name'].casefold())

def select(provider, uri):
    if not uri_valid(uri,'playlist'):raise ValueError('Ungültige Playlist')
    row=next((x for x in playlists(provider) if x['id']==uri),None)
    if not row:raise ValueError('Playlist nicht beschreibbar oder nicht gefunden')
    path=path_for(provider)
    with direct.token_lock(path):
        atomic_write_json(path,{'owner':b.owner(provider),'playlist':row},mode=0o600)
    return row

def create(provider, name, make_default):
    """One explicit private playlist creation; no implicit retry or public sharing."""
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or type(make_default) is not bool:
        raise ValueError('Playlist-Name oder Auswahl ungültig')
    scopes=direct.credentials(provider.token_path).get('scope','')
    if not isinstance(scopes,str) or 'playlist-modify-private' not in scopes.split():
        raise ValueError('Spotify erneut für private Playlists autorisieren')
    auth=b.identity(provider)
    user=provider._api('/me')
    uid=user.get('id') if isinstance(user,dict) else None
    if not uid:raise ValueError('Spotify-Konto konnte nicht bestätigt werden')
    result=provider._api('/me/playlists','POST',{'name':name.strip(),'public':False})
    if (not isinstance(result,dict) or not uri_valid(result.get('uri'),'playlist') or
        (result.get('owner') or {}).get('id')!=uid or result.get('public') is not False or
        not isinstance(result.get('name'),str) or b.identity(provider)!=auth):
        raise RuntimeError('Playlist-Erstellung nicht bestätigt; Spotify prüfen, nicht blind erneut anlegen')
    row={'id':result['uri'],'name':result['name'][:180]}
    if make_default:
        path=path_for(provider)
        with direct.token_lock(path):
            atomic_write_json(path,{'owner':b.owner(provider),'playlist':row},mode=0o600)
    return {'accepted':True,'confirmed':True,'created_playlist':row,**({'radio_playlist':row} if make_default else {})}


def add_playlist(provider, playlist, track):
    if not uri_valid(playlist,'playlist') or not uri_valid(track,'track'):raise ValueError('Ungültige Playlist oder Titel')
    allowed=next((x for x in playlists(provider) if x['id']==playlist),None)
    if not allowed:raise ValueError('Playlist nicht beschreibbar oder nicht gefunden')
    base='/playlists/'+playlist.split(':')[-1]+'/items'
    # Lock across server processes. An ambiguous timeout is never retried blindly.
    with direct.token_lock(path_for(provider).with_suffix('.write')):
        for n in range(20):
            page=provider._api(base+'?'+urlencode({'limit':50,'offset':n*50}))
            if not isinstance(page,dict) or not isinstance(page.get('items'),list):raise ValueError('Playlist konnte nicht geprüft werden')
            for raw in page['items']:
                if not isinstance(raw,dict):continue
                item=raw.get('item') or raw.get('track') or {}
                if item.get('uri')==track:return {'accepted':True,'confirmed':True,'already_saved':True,'saved_to':allowed['name']}
            if not page.get('next'):break
        else:raise ValueError('Playlist zu groß für eine sichere Duplikatprüfung')
        result=provider._api(base,'POST',{'uris':[track]})
        if not isinstance(result,dict) or not result.get('snapshot_id'):raise RuntimeError('Spotify hat das Hinzufügen nicht bestätigt')
    return {'accepted':True,'confirmed':True,'saved_to':allowed['name']}

def state(cfg,provider,data):
    if cfg.get('provider')!='spotify_direct' or cfg.get('hardware') not in ('android','presto'):return
    data['radio_discovery']=permissions(provider)
    data['radio_playlist']=default(provider)
    if data.get('audio_source')=='radio':
        from curnt.services.radio_artwork import search_parts
        parts=search_parts(data.get('artist',''),data.get('title'))
        data['radio_query']=' '.join(parts)[:120] if parts else ''

def execute(cfg,private,p,api):
    mixed_music.guard_listening_scope(cfg,p,api)
    if cfg.get('provider')!='spotify_direct' or cfg.get('hardware') not in ('android','presto'):raise ValueError('Spotify nicht verfügbar')
    provider=api.bridge(cfg,private)
    perms=permissions(provider)
    if p['action']=='radio_playlist_create':
        return create(provider,p.get('name'),p.get('make_default'))
    if p['action']=='radio_playlist_target':
        if not perms['playlist']:raise ValueError('Spotify erneut autorisieren')
        return {'accepted':True,'confirmed':True,'radio_playlist':select(provider,p.get('value'))}
    row=android_search.resolve(cfg,p,api)
    track=row.get('id')
    if row.get('media_type')!='track' or not uri_valid(track,'track') or row.get('catalogue_source','spotify_direct')!='spotify_direct':
        raise ValueError('Spotify-Titel auswählen')
    if p['action']=='radio_add_favorite':
        if not perms['favorite']:raise ValueError('Spotify erneut autorisieren')
        with direct.token_lock(b.path_for(provider).with_suffix('.sync')):
            exists=b.contains(provider,track)
            if not exists:
                provider._api('/me/library?'+urlencode({'uris':track}),'PUT')
                if not b.contains(provider,track):raise RuntimeError('Spotify hat den Lieblingssong nicht bestätigt')
            # An explicitly favorited track may no longer be deleted by bookmark rotation.
            b.protect_favorite(provider,track)
        return {'accepted':True,'confirmed':True,'already_saved':exists,'saved_to':'Lieblingssongs'}
    if p['action']=='radio_add_playlist':
        if not perms['playlist']:raise ValueError('Spotify erneut autorisieren')
        dest=p.get('playlist')
        if not dest:
            selected=default(provider)
            dest=selected['id'] if selected else None
        if not dest:raise ValueError('Ziel-Playlist auswählen')
        return add_playlist(provider,dest,track)
    raise ValueError('Unbekannte Aktion')
