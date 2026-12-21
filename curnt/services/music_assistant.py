"""Optional Music Assistant HTTP adapter. No native provider fallback or polling.
Only explicitly selected MA players with their own queue are controlled. Legacy names require unique resolution.
"""
from __future__ import annotations
import hashlib
from concurrent.futures import Future
import html
import json
import logging
from urllib.error import HTTPError
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from curnt.atomic_io import atomic_write_json

LOG=logging.getLogger(__name__)

FILE = 'music_assistant.json'
PLAYER_ID_PREFIX = 'ma-id:'
CATEGORIES = {'playlists':'playlist','albums':'album','artists':'artist','tracks':'track'}
_LOCK = threading.RLock()
_CACHE = {}
_INFLIGHT = {}
# Generation fences prevent an older read from repopulating an invalidated player cache.
_GENERATION = {}


def load(path):
    try:
        data=json.loads((Path(path)/FILE).read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}


def enabled(path):
    cfg=load(path)
    return cfg.get('enabled') is True and bool(cfg.get('url') and cfg.get('token'))


def validate_url(value):
    value=value.strip().rstrip('/')
    u=urlsplit(value)
    if u.scheme not in ('http','https') or not u.hostname or u.username is not None or u.password is not None or u.path or u.query or u.fragment or any(x.isspace() for x in value):
        raise ValueError('Music Assistant: use the server origin, e.g. http://192.168.1.10:8095')
    try: u.port
    except ValueError:raise ValueError('Music Assistant: invalid port') from None
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class Client:
    def __init__(self,cfg):
        self.url=validate_url(cfg['url']);self.token=cfg['token']
        self.scope=hashlib.sha256((self.url+'\0'+self.token).encode()).hexdigest()
    def call(self,command,**args):
        mid=uuid4().hex
        req=urllib.request.Request(self.url+'/api',data=json.dumps({'message_id':mid,'command':command,'args':args}).encode(),headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json','Accept':'application/json'},method='POST')
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=5) as response:
            raw=response.read(4*1024*1024+1)
        if len(raw)>4*1024*1024:raise RuntimeError('Music Assistant: response too large')
        try: data=json.loads(raw)
        except ValueError:raise RuntimeError('Music Assistant: invalid JSON response') from None
        # HTTP returns the raw result (unlike the websocket envelope).
        if isinstance(data,dict) and ('error_code' in data or data.get('error')):
            raise RuntimeError('Music Assistant: command not confirmed')
        if isinstance(data,dict) and 'message_id' in data:
            if data['message_id']!=mid or 'result' not in data:raise RuntimeError('Music Assistant: invalid response envelope')
            return data['result']
        return data
    def read(self,command,ttl=2,fresh=False,**args):
        key=(self.scope,command,json.dumps(args,sort_keys=True))
        with _LOCK:
            row=_CACHE.get(key)
            if not fresh and row and time.monotonic()-row[0]<ttl:return row[1]
            # Write safety checks marked fresh always use their own network read.
            # Only concurrent ordinary reads share a response.
            generation=_GENERATION.get(self.scope,0)
            flight_key=(key,generation)
            future=None if fresh else _INFLIGHT.get(flight_key)
            leader=future is None
            if leader and not fresh:
                future=Future();_INFLIGHT[flight_key]=future
        if not leader:return future.result()
        try:
            result=self.call(command,**args)
            with _LOCK:
                if _GENERATION.get(self.scope,0)==generation:
                    _CACHE[key]=(time.monotonic(),result)
                    if len(_CACHE)>128:_CACHE.pop(next(iter(_CACHE)))
            if future is not None:future.set_result(result)
            return result
        except BaseException as exc:
            if future is not None:future.set_exception(exc)
            raise
        finally:
            if future is not None:
                with _LOCK:_INFLIGHT.pop(flight_key,None)
    def invalidate(self):
        with _LOCK:
            _GENERATION[self.scope]=_GENERATION.get(self.scope,0)+1
            for k in list(_CACHE):
                if k[0]==self.scope and k[1].startswith(('players/','player_queues/')):_CACHE.pop(k,None)


def client(path):
    cfg=load(path)
    if cfg.get('enabled') is not True or not cfg.get('url') or not cfg.get('token'):raise ValueError('Music Assistant not configured')
    return Client(cfg)


def configure(path,on,url,token):
    old=load(path)
    url=validate_url(url) if url.strip() else (old.get('url','') if not on else '')
    # Never carry credentials to a changed origin without explicit token input.
    token=token.strip() or (old.get('token','') if url==old.get('url') else '')
    if len(token)>8192 or any(c.isspace() for c in token):raise ValueError('Music Assistant: invalid token')
    if on:
        if not url:raise ValueError('Music Assistant: server address required')
        if not token:raise ValueError('Music Assistant: access token required')
        # Read-only connection test before saving. No playback mutation.
        found=player_catalogue(Client({'url':url,'token':token}),fresh=True)
        names=sorted(n for n,p in unique_names(found).items() if independent(p))
        options=player_options(found)
    else:names=[];options=[]
    atomic_write_json(Path(path)/FILE,{'enabled':bool(on),'url':url,'token':token,'players':names,'player_options':options},mode=0o600)


def player_catalogue(api,fresh=False):
    raw=api.read('players/all',ttl=30,fresh=fresh)
    if not isinstance(raw,list):raise RuntimeError('Music Assistant: invalid player list')
    ids={}
    for p in raw:
        if not isinstance(p,dict):continue
        name,pid=p.get('name'),p.get('player_id')
        if (isinstance(name,str) and name and len(name)<=256 and isinstance(pid,str) and pid
                and len(pid)<=256-len(PLAYER_ID_PREFIX) and not any(ord(c)<32 for c in pid)):
            ids.setdefault(pid,[]).append(p)
    return {pid:ps[0] for pid,ps in ids.items() if len(ps)==1}


def unique_names(catalogue):
    names={}
    for p in catalogue.values():names.setdefault(p['name'],[]).append(p)
    return {n:ps[0] for n,ps in names.items() if len(ps)==1 and ps[0].get('available') is True and ps[0].get('enabled') is not False}


def players(api,fresh=False):
    return unique_names(player_catalogue(api,fresh))


def stable_player_identity(p):
    # Only explicit hardware UUID with provider/zone scope. IP/name never identify hardware.
    import uuid
    info=p.get('device_info') or {}; ids=info.get('identifiers') or {} if isinstance(info,dict) else {}
    if not isinstance(ids,dict):return ''
    try:value=str(uuid.UUID(str(ids.get('uuid',''))))
    except (ValueError,TypeError,AttributeError):return ''
    return hashlib.sha256(json.dumps([str(p.get('provider','')),value,str(ids.get('zone',''))]).encode()).hexdigest()

def hardware_uuid(p):
    # Only the DLNA provider's explicit UPnP UUID, never inferred from name/IP.
    from curnt.services.unified_audio import uuid_value
    info=p.get('device_info') or {}; ids=info.get('identifiers') or {} if isinstance(info,dict) else {}
    if not isinstance(ids,dict) or ids.get('zone'):return ''
    value=uuid_value(ids.get('uuid'));provider=str(p.get('provider',''))
    if provider=='dlna' or provider.startswith('dlna--'):return value
    protocols=p.get('protocols') or []
    if isinstance(protocols,list) and len(protocols)==1 and isinstance(protocols[0],dict) and protocols[0].get('domain')=='dlna' and uuid_value(protocols[0].get('protocol_id'))==value:return value
    return '' 

def player_options(catalogue):
    # Only individual players are supported. Temporary group/availability state
    # does not change the durable assignment; live commands recheck it.
    candidates=[p for p in catalogue.values() if p.get('type')=='player' and p.get('enabled') is not False]
    counts={}
    for p in candidates:counts[p['name']]=counts.get(p['name'],0)+1
    return [{'value':PLAYER_ID_PREFIX+p['player_id'], 'name':p['name'],
             'label':p['name']+(' · '+p['player_id'] if counts[p['name']]>1 else ''),
             'available':p.get('available') is True, 'problem':independent_problem(p), 'identity':stable_player_identity(p), 'hardware_uuid':hardware_uuid(p)}
            for p in sorted(candidates,key=lambda p:(p['name'].casefold(),p['player_id']))]


def room_player_options(path):
    if not enabled(path):return [],'disabled'
    try:return player_options(player_catalogue(client(path))),'ok'
    except (OSError,ValueError,RuntimeError):
        options=load(path).get('player_options',[])
        return (options if isinstance(options,list) else []),'offline'


def player_for_target(api,target,fresh=False):
    if not isinstance(target,str) or not target:return None
    if target.startswith(PLAYER_ID_PREFIX):
        p=player_catalogue(api,fresh).get(target[len(PLAYER_ID_PREFIX):])
        return p if p and p.get('available') is True and p.get('enabled') is not False else None
    return players(api,fresh).get(target)


def independent_problem(p):
    pid=p['player_id']; members=p.get('group_members',p.get('group_childs'))
    if p.get('type')!='player':return 'Music Assistant: target is not an individual player'
    if not isinstance(members,list) or 'active_source' not in p:return 'Music Assistant: player state incomplete'
    if p.get('synced_to') or p.get('active_group') or [m for m in members if m!=pid] or p.get('static_group_members'):
        return 'Music Assistant: target is grouped or synchronized'
    if p.get('active_source') not in (None,'',pid):return 'Music Assistant: target is using another source'
    return ''


def independent(p):return not independent_problem(p)


def saved_names(path):
    names=load(path).get('players',[])
    return [n for n in names if isinstance(n,str) and n] if enabled(path) and isinstance(names,list) else []


def sources(api):return sorted(n for n,p in players(api).items() if independent(p))


def items(api,category,with_identity=False):
    kind=CATEGORIES.get(category)
    if not kind:raise ValueError('Music Assistant category not supported')
    # Bounded collection; server library order or alphabetical locally.
    rows=[];seen=set()
    for offset in range(0,500,100):
        raw=api.read('music/'+category+'/library_items',ttl=120,limit=100,offset=offset)
        if not isinstance(raw,list):raise RuntimeError('Music Assistant: invalid library list')
        for item in raw:
            if not isinstance(item,dict):continue
            uri,name=item.get('uri'),item.get('name')
            if not isinstance(uri,str) or not uri.startswith('library://'+kind+'/') or not isinstance(name,str) or not name or uri in seen:continue
            seen.add(uri)
            if with_identity:
                from curnt.services.mixed_music import row
                parsed=row(item,kind)
                if parsed:rows.append(parsed)
            else:rows.append({'id':uri,'name':name,'media_type':kind})
        if len(raw)<100:break
    return rows


def player_queue(api,target,fresh=False):
    p=player_for_target(api,target,fresh)
    if not p:raise ValueError('Music Assistant: target unavailable or ambiguous; check room output')
    problem=independent_problem(p)
    if problem:raise ValueError(problem)
    q=api.read('player_queues/get',ttl=2,fresh=fresh,queue_id=p['player_id'])
    if not isinstance(q,dict) or q.get('queue_id')!=p['player_id']:raise RuntimeError('Music Assistant: queue unavailable')
    return p,q


def state(api,target):
    names=sources(api)
    base={'audio_source':'music_assistant','source':target or '', 'sources':names,'playing':False,'ha_state':'idle','title':'','artist':'','album':'','track_id':'','cover_reference':'','can_volume':False,'can_shuffle':False,'can_repeat':False,'position':None,'duration':None,'resume_available':False,'playlists':[]}
    if not target:return base
    p=player_for_target(api,target)
    if not p or not independent(p):return {**base,'ha_state':'unavailable'}
    if target not in names:base['sources']=[*names,target]
    base['source_label']=p['name']
    p,q=player_queue(api,target)
    status=q.get('state')
    if status not in ('idle','playing','paused','buffering'):return {**base,'ha_state':'unavailable'}
    if status in ('playing','paused','buffering') and (q.get('active') is not True or p.get('active_source')!=p['player_id']):return {**base,'ha_state':'unavailable'}
    item=q.get('current_item') or {}
    if not isinstance(item,dict):raise RuntimeError('Music Assistant: invalid queue item')
    media=item.get('media_item') or {}
    if not isinstance(media,dict):media={}
    artists=media.get('artists') or [];album=media.get('album') or {}
    features=p.get('supported_features') or []
    vol=p.get('volume_level');volume=vol if type(vol) is int and 0<=vol<=100 else None
    repeat={'off':'off','all':'context','one':'track'}.get(q.get('repeat_mode'))
    shuffle=q.get('shuffle_enabled')
    pos=q.get('elapsed_time');duration=item.get('duration') or media.get('duration');stamp=q.get('elapsed_time_last_updated')
    if type(stamp) not in (int,float) or not 0<stamp<=time.time()+5:stamp=None
    return {**base,'playing':status=='playing','ha_state':status,'title':str(media.get('name') or item.get('name') or ''),'artist':', '.join(a['name'] for a in artists if isinstance(a,dict) and isinstance(a.get('name'),str)),'album':str(album.get('name') or '') if isinstance(album,dict) else '', 'track_id':str(media.get('uri') or item.get('uri') or item.get('queue_item_id') or ''),'position':pos if type(pos) in (int,float) and pos>=0 else None,'duration':duration if type(duration) in (int,float) and duration>0 else None,'position_updated_at':stamp,'sample_age_seconds':max(0,time.time()-stamp) if stamp else 0,'volume':volume,'can_volume':volume is not None and 'volume_set' in features and q.get('active') is True,'shuffle':shuffle if type(shuffle) is bool else None,'can_shuffle':type(shuffle) is bool and q.get('active') is True,'repeat':repeat,'can_repeat':repeat is not None and q.get('active') is True}


def control(api,target,action,value=None):
    p,q=player_queue(api,target,True)
    pid=p['player_id']
    if q.get('active') is not True or p.get('active_source')!=pid:raise ValueError('Music Assistant queue is not active')
    if action=='toggle':action='pause' if q.get('state')=='playing' else 'play'
    args={'queue_id':pid}
    if action in ('play','pause','next','previous'):cmd='player_queues/'+action
    elif action=='volume' and type(value) is int and 0<=value<=100 and 'volume_set' in (p.get('supported_features') or []):cmd='players/cmd/volume_set';args={'player_id':pid,'volume_level':value}
    elif action=='shuffle' and type(value) is bool and type(q.get('shuffle_enabled')) is bool:cmd='player_queues/shuffle';args['shuffle_enabled']=value
    elif action=='repeat' and value in ('off','context','track') and q.get('repeat_mode') in ('off','all','one'):cmd='player_queues/repeat';args['repeat_mode']={'off':'off','context':'all','track':'one'}[value]
    else:raise ValueError('Music Assistant: command unavailable')
    try:api.call(cmd,**args)
    finally:api.invalidate()
    return {'accepted':True,'confirmed':False}


def submit_play(api,player,uri,option="replace"):
    if option not in ("replace", "next", "add"):
        raise ValueError("Invalid queue option")
    # The caller has validated the advertised reference and the current queue.
    # Never replay a failed write; record stage and status, not media or credentials.
    try:
        api.call('player_queues/play_media',queue_id=player['player_id'],media=uri,option=option)
    except HTTPError as exc:
        LOG.warning('MA_PLAY rejected upstream HTTP %s',exc.code)
        raise
    except (OSError,ValueError,RuntimeError) as exc:
        LOG.warning('MA_PLAY confirmation unavailable: %s',type(exc).__name__)
        raise RuntimeError('Music Assistant: playback request not confirmed') from exc
    finally:api.invalidate()


def play(api,target,category,uri):
    if not any(row['id']==uri for row in items(api,category)):raise ValueError('Music Assistant media not advertised')
    p,q=player_queue(api,target,True)
    submit_play(api,p,uri)
    return {'accepted':True,'confirmed':False,'target':target}


def render(path,csrf,language):
    c=load(path);esc=lambda x:html.escape(str(x),quote=True)
    en=language=='en';t=lambda de,en_:en_ if en else de
    return ('<form method="post" action="/system/music-assistant"><input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="return_page" value="integrations">'
        '<input type="hidden" name="enabled" value="1">'
        '<label>'+t('Music-Assistant-Adresse','Music Assistant address')+' <input name="url" type="url" value="'+esc(c.get('url',''))+'" placeholder="http://192.168.1.10:8095"></label>'
        '<label>'+t('Music-Assistant-Token','Music Assistant token')+' <input name="token" type="password" autocomplete="new-password" placeholder="'+t('Leer = unverändert' if c.get('token') else 'Token erforderlich','Blank = unchanged' if c.get('token') else 'Token required')+'"></label>'
        '<p class="hint">'+t('Eigene Music-Assistant-Adresse und eigener Token (kein HA-Token).','Use the Music Assistant address and its own token (not the HA token).')+'</p>'+
        ('<p role="alert" class="hint" style="color:var(--danger,#934343)">'+t('Konfiguration unvollständig: Adresse und Token prüfen.','Incomplete configuration: check address and token.')+'</p>' if c.get('enabled') is True and not enabled(path) else '')+
        '<button type="submit">'+t('Verbindung prüfen & speichern','Test connection & save')+'</button></form>'+
        ('<form method="post" action="/system/music-assistant"><input type="hidden" name="csrf_token" value="'+esc(csrf)+'"><input type="hidden" name="return_page" value="integrations"><input type="hidden" name="operation" value="pause"><button class="secondary">'+t('Verbindung pausieren','Pause connection')+'</button></form>' if c.get('enabled') is True else '')+
        '<p class="hint">'+t('Zuletzt erkannte Einzelplayer: ','Last detected individual players: ')+esc(', '.join(saved_names(path)) or '—')+'</p>')
