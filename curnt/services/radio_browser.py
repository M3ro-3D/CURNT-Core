"""Optional Radio Browser directory and shared HA audio outputs and optional legacy aliases.
No master audio proxy; no fuzzy device selection or periodic directory calls.
"""
import html
import http.client
import ipaddress
import json
import logging
import re
import socket
import ssl
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from curnt.atomic_io import atomic_write_json
from curnt.services import badgeware
from curnt.services.tufty_cover import NoRedirect
from curnt.services.tufty_audio_outputs import HA_ID, cached_ha
from curnt.version import VERSION

LOG = logging.getLogger(__name__)
PREFIX = 'radio-browser:'
UUID = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z')
UA = 'CURNT/'+VERSION+' (https://github.com/M3ro-3D/CURNT-Core)'
HOSTS = ('de1.api.radio-browser.info','nl1.api.radio-browser.info','at1.api.radio-browser.info')
_LOCK = threading.RLock()
_WRITE = threading.Lock()
_SEARCH = {}
_LOGOS = {}
_LOGO_BUSY = set()
_OBSERVED = {}
_OBSERVED_BUSY = set()

def file(path): return Path(path)/'radio_browser.json'

def load(path):
    try:
        d=json.loads(file(path).read_text())
        if isinstance(d,dict):return d
    except (OSError,ValueError):pass
    return {}

def output_targets(path):
    """Existing discovered HA output names are selectable directly.

    Keep explicit aliases from rc9/10; reject ambiguous names rather than
    guessing a physical device. No network discovery in this resolver.
    """
    from collections import Counter
    d=load(path)
    aliases={k:v for k,v in (d.get('rooms') or {}).items() if isinstance(k,str) and k and isinstance(v,str) and HA_ID.fullmatch(v)}
    catalogue=[(i['name'],i['location'][3:]) for i in cached_ha(path)
               if isinstance(i.get('name'),str) and i['name'] and ',' not in i['name'] and i.get('location','').startswith('ha:') and HA_ID.fullmatch(i['location'][3:])]
    counts=Counter(name for name,eid in catalogue)
    result=dict(aliases)
    aliased_ids=set(aliases.values())
    for name,eid in catalogue:
        if counts[name]==1 and name not in result and eid not in aliased_ids:
            result[name]=eid
    return result

def rooms(path):
    return output_targets(path) if load(path).get('enabled') is True else {}

def enabled(path): return load(path).get('enabled') is True

def native_rooms(path):
    from curnt.services import raumfeld_radio
    return raumfeld_radio.known_rooms(path) if enabled(path) else []

def targets(path):
    from curnt.services import dlna_radio
    return sorted(set(rooms(path)) | set(native_rooms(path)) | set(dlna_radio.targets(path)))

def configured(path): return bool(targets(path))

def rows(path): return load(path).get('favorites',[]) or []

def playable_station(path,sid):
    """Resolve an explicitly selected station for HA and DLNA playback."""
    from curnt.services import ard_sounds as ard
    if ard.valid_id(sid):return ard.row_for(path,sid,play=True)
    if enabled(path):
        row=next((x for x in rows(path) if x.get('id')==sid),None)
        if row:return row
    raise ValueError('Stream unavailable')

def options(path,enabled):
    with badgeware.locked(file(path)) as d:
        d['enabled']=bool(enabled);atomic_write_json(file(path),d,mode=0o600)

def map_room(path,room,entity):
    room=room.strip()
    if not room or len(room)>100 or ',' in room or any(ord(c)<32 for c in room):raise ValueError('Invalid radio room')
    if entity and ('ha:'+entity not in {x['location'] for x in cached_ha(path)} or not HA_ID.fullmatch(entity)):
        raise ValueError('Discover and select a compatible HA media player first')
    with badgeware.locked(file(path)) as d:
        mapping=d.setdefault('rooms',{})
        if entity:
            if any(k!=room and v==entity for k,v in mapping.items()):raise ValueError('Audio output already assigned')
            if len(mapping)>=32 and room not in mapping:raise ValueError('Too many radio rooms')
            mapping[room]=entity
        else:mapping.pop(room,None)
        atomic_write_json(file(path),d,mode=0o600)

def _url(url):
    if not isinstance(url,str) or len(url)>2048 or any(ord(c)<=32 for c in url):raise ValueError('Invalid public URL')
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.fragment or u.port not in (None,80,443,8000,8080,8443):raise ValueError('Invalid public URL')
    return u

def _public(url):
    u=_url(url);port=u.port or (443 if u.scheme=='https' else 80)
    addresses={r[4][0] for r in socket.getaddrinfo(u.hostname,port,type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):raise ValueError('Non-public radio URL')
    return u,port,sorted(addresses)[0]

def _api(endpoint,params=None):
    suffix='?'+urlencode(params) if params else ''
    opener=build_opener(ProxyHandler({}),NoRedirect())
    for host in HOSTS:
        try:
            with opener.open(Request('https://'+host+'/json/'+endpoint+suffix,headers={'User-Agent':UA}),timeout=4) as r:
                raw=r.read(1024*1024+1)
            if len(raw)>1024*1024:raise ValueError('Radio Browser response too large')
            return json.loads(raw)
        except (OSError,ValueError):continue
    raise RuntimeError('Radio Browser unavailable')

def _station(row):
    sid=str(row.get('stationuuid','')).lower();name=str(row.get('name','')).strip()[:120]
    url=row.get('url_resolved') or row.get('url')
    if not UUID.fullmatch(sid) or not name:raise ValueError('Invalid station')
    _url(url)
    logo=row.get('favicon') or ''
    try:_url(logo)
    except ValueError:logo=''
    return {'id':PREFIX+sid,'name':name,'url':url,'logo':logo,'country':str(row.get('country',''))[:60],'codec':str(row.get('codec',''))[:20]}

def search(path,query):
    if load(path).get('enabled') is not True:raise ValueError('Radio Browser disabled')
    query=query.strip()
    if not 2<=len(query)<=100:raise ValueError('Search requires 2–100 characters')
    result=[]
    data=_api('stations/search',{'name':query,'hidebroken':'true','limit':30,'order':'votes','reverse':'true'})
    if not isinstance(data,list):raise ValueError('Invalid Radio Browser response')
    for row in data[:30]:
        try:result.append(_station(row))
        except (ValueError,TypeError,AttributeError):continue
    with _LOCK:_SEARCH[str(path)]=(time.monotonic(),result)
    return result

def add(path,sid):
    if load(path).get('enabled') is not True:raise ValueError('Radio Browser disabled')
    if not isinstance(sid,str) or not sid.startswith(PREFIX) or not UUID.fullmatch(sid[len(PREFIX):]):raise ValueError('Invalid station ID')
    data=_api('stations/byuuid/'+sid[len(PREFIX):])
    if not isinstance(data,list):raise ValueError('Invalid Radio Browser response')
    result=[_station(v) for v in data if isinstance(v,dict) and v.get('stationuuid')==sid[len(PREFIX):]]
    if len(result)!=1:raise ValueError('Station unavailable')
    _public(result[0]['url'])
    with badgeware.locked(file(path)) as d:
        fav=[r for r in d.get('favorites',[]) if r.get('id')!=sid]
        if len(fav)>=100:raise ValueError('Too many radio favorites')
        d['favorites']=fav+result;atomic_write_json(file(path),d,mode=0o600)

def valid_id(sid):
    return isinstance(sid,str) and sid.startswith(PREFIX) and UUID.fullmatch(sid[len(PREFIX):]) is not None


def observed_station(path,sid):
    """Resolve an observed native station without enabling playback or modifying favorites.

    Directory lookups are bounded, deduplicated and never block the state poller.
    Only the fixed Radio Browser API is contacted, not an arbitrary renderer URL.
    """
    if not valid_id(sid):return None
    local=next((r for r in rows(path) if r.get('id')==sid),None)
    if local:return local
    key=(str(path),sid)
    with _LOCK:
        hit=_OBSERVED.get(key)
        if hit and time.monotonic()-hit[0]<(86400 if hit[1] else 3600):return hit[1]
        if key not in _OBSERVED_BUSY and len(_OBSERVED_BUSY)<2:
            _OBSERVED_BUSY.add(key)
            def run():
                row=None
                try:
                    data=_api('stations/byuuid/'+sid[len(PREFIX):])
                    matches=[_station(v) for v in data if isinstance(v,dict) and v.get('stationuuid')==sid[len(PREFIX):]]
                    if len(matches)==1:row=matches[0]
                except Exception:LOG.info('Radio Browser observed station lookup unavailable')
                finally:
                    with _LOCK:
                        if len(_OBSERVED)>=128:_OBSERVED.pop(next(iter(_OBSERVED)))
                        _OBSERVED[key]=(time.monotonic(),row);_OBSERVED_BUSY.discard(key)
            threading.Thread(target=run,daemon=True,name='radio-browser-station').start()
    return None


def set_logo(path,sid,url):
    if not valid_id(sid):raise ValueError('Invalid station ID')
    url=url.strip()
    if url:_public(url)
    with badgeware.locked(file(path)) as d:
        row=next((r for r in d.get('favorites',[]) if r.get('id')==sid),None)
        if row is None:raise ValueError('Station not saved')
        row['logo']=url
        atomic_write_json(file(path),d,mode=0o600)


def remove(path,sid):
    with badgeware.locked(file(path)) as d:
        d['favorites']=[r for r in d.get('favorites',[]) if r.get('id')!=sid];atomic_write_json(file(path),d,mode=0o600)

def favorites(path):return [{'id':r['id'],'name':r['name'],'media_type':'radio'} for r in rows(path)]

def _logo_download(url):
    # Pin a public address, retain TLS hostname verification, no redirects or proxy.
    u,port,ip=_public(url)
    conn=(http.client.HTTPSConnection(u.hostname,port,timeout=4,context=ssl.create_default_context()) if u.scheme=='https' else http.client.HTTPConnection(u.hostname,port,timeout=4))
    conn._create_connection=lambda addr,timeout,source_address=None:socket.create_connection((ip,port),timeout,source_address)
    try:
        conn.request('GET',(u.path or '/')+('?' + u.query if u.query else ''),headers={'User-Agent':UA})
        r=conn.getresponse()
        if r.status!=200:raise ValueError('Logo unavailable')
        raw=r.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError('Logo too large')
        from curnt.services.radio_artwork import _store
        return _store(raw)
    finally:conn.close()

def logo(row):
    url=row.get('logo')
    if not url:return ''
    with _LOCK:
        hit=_LOGOS.get(url)
        if hit and time.monotonic()-hit[0]<(3600 if hit[1] else 300):
            from curnt.services.radio_artwork import local_file
            if not hit[1] or local_file(hit[1]).is_file():return hit[1]
        if url not in _LOGO_BUSY and len(_LOGO_BUSY)<2:
            _LOGO_BUSY.add(url)
            def run():
                ref=''
                try:ref=_logo_download(url)
                except Exception:LOG.info('Radio Browser station logo unavailable')
                finally:
                    with _LOCK:
                        if len(_LOGOS)>=100:_LOGOS.pop(next(iter(_LOGOS)))
                        _LOGOS[url]=(time.monotonic(),ref);_LOGO_BUSY.discard(url)
            threading.Thread(target=run,daemon=True,name='radio-browser-logo').start()
    return ''

def project(path,room,raw,*,artwork=True):
    # Only an exact saved stream match authorizes radio controls. Never infer
    # that another session is ours from a room name or a generic music status.
    if not raw:return None
    a=raw.get('attributes') or {};state=raw.get('state')
    if state not in ('playing','paused','buffering'):return None
    matches=[r for r in rows(path) if a.get('media_content_id')==r.get('url')]
    if len(matches)!=1:return None
    return project_station(room,raw,matches[0],artwork=artwork)

def project_station(room,raw,r,*,artwork=True):
    a=raw.get('attributes') or {};state=raw.get('state')
    if state not in ('playing','paused','buffering'):return None
    title=str(a.get('media_title') or '')[:240];artist=str(a.get('media_artist') or '')[:120]
    subtitle=(artist+' - '+title if artist and title and title!=r['name'] else title if title!=r['name'] else '')
    volume=a.get('volume_level');volume=round(volume*100) if type(volume) in (float,int) and 0<=volume<=1 else None
    ref=logo(r) if artwork else ''
    try:features=int(a.get('supported_features') or 0)
    except (ValueError,TypeError):features=0
    return {'audio_source':'radio','radio_backend':'radio_browser','source':room,'sources':[room], 'playing':state=='playing','ha_state':state,
            'title':r['name'],'artist':subtitle,'album':'Radio Browser','cover_reference':ref,'station_logo':ref,'track_id':r['id'],'radio_station_id':r['id'],
            'position':None,'duration':None,'can_shuffle':False,'can_repeat':False,'shuffle':None,'repeat':None,'volume':volume,
            'can_volume':volume is not None and bool(features&4),'resume_available':False,'next_sample_in_seconds':5,'raumfeld_action':None,'raumfeld_job':None}

def samples(path,ha):
    from curnt.services import ha_radio
    return ha_radio.samples(path,ha)


def _client(private):
    from curnt.services.room_control import HA
    return HA(private)

def _play(path,room,sid,private):
    eid=rooms(path).get(room);r=next((x for x in rows(path) if x['id']==sid),None)
    if not eid or not r:raise ValueError('Radio station or room not configured')
    _public(r['url']);ha=_client(private);raw=ha.state(eid)
    if raw.get('entity_id')!=eid or raw.get('state') in ('unknown','unavailable') or not int((raw.get('attributes') or {}).get('supported_features') or 0)&512:raise ValueError('Audio output unavailable or does not support media playback')
    ha.service('media_player','play_media',{'entity_id':eid,'media_content_id':r['url'],'media_content_type':'music'})
    # Count explicit playback only; failure must not invalidate accepted play.
    def click():
        try:_api('url/'+sid[len(PREFIX):])
        except Exception:pass
    threading.Thread(target=click,daemon=True).start()
    return {'accepted':True,'confirmed':False}

def play(path,room,sid,private):
    from curnt.services import badgeware,speaker_power,dlna_radio
    if speaker_power.configured(badgeware.load(Path(path)/'tufty_music.json'),room):
        return dlna_radio.start(path,room,sid,private)
    if room in native_rooms(path):
        from curnt.services import raumfeld_radio
        return raumfeld_radio.play_stream(path,room,sid)
    from curnt.services import dlna_radio
    if room in dlna_radio.targets(path):return dlna_radio.start(path,room,sid,private)
    with _WRITE:return _play(path,room,sid,private)

def command(path,room,action,value,private):
    with _WRITE:
        eid=rooms(path).get(room)
        if not eid:raise ValueError('Radio output changed')
        ha=_client(private);raw=ha.state(eid);current=project(path,room,raw,artwork=False)
        if raw.get('entity_id')!=eid or not current:raise ValueError('Audio source changed; refresh playback')
        if action=='toggle':action='pause' if current['playing'] else 'play'
        features=int((raw.get('attributes') or {}).get('supported_features') or 0)
        if action=='play':return _play(path,room,current['radio_station_id'],private)
        if action=='pause':
            if features&4096:service='media_stop'
            elif features&1:service='media_pause'
            else:raise ValueError('Radio stop unsupported')
            ha.service('media_player',service,{'entity_id':eid})
        elif action=='volume' and current['can_volume'] and type(value) is int and 0<=value<=100:
            ha.service('media_player','volume_set',{'entity_id':eid,'volume_level':value/100})
        elif action in ('previous','next'):
            ids=[r['id'] for r in rows(path)];i=ids.index(current['radio_station_id'])
            return _play(path,room,ids[(i+(1 if action=='next' else -1))%len(ids)],private)
        else:raise ValueError('Unsupported radio action')
        return {'accepted':True,'confirmed':False}

def _render_helpers(csrf,language):
    e=lambda v:html.escape(str(v),quote=True)
    t=lambda de,en:en if language=='en' else de
    hidden='<input type="hidden" name="csrf_token" value="'+e(csrf)+'"><input type="hidden" name="return_page" value="integrations">'
    def form(action,body,cls=''):return '<form method="post" action="/system/radio-browser" class="'+cls+'">'+hidden+'<input type="hidden" name="operation" value="'+action+'">'+body+'</form>'
    def button(label):return '<button class="secondary" type="submit">'+e(label)+'</button>'
    return e,t,form,button


def render_output_aliases(path,csrf,language):
    # Compatibility aliases live in general audio settings, not a radio source.
    e,t,form,button=_render_helpers(csrf,language)
    mapping=load(path).get('rooms') or {}
    out='<details class="audio-aliases"><summary>'+t('Wiedergabeziel-Aliasse (optional)','Playback target aliases (optional)')+'</summary><p class="hint">'+t('Vorhandene HA-Ausgabeziele sind direkt verfügbar. Nur bei abweichenden Namen ein Alias anlegen.','Existing HA audio outputs are available directly. Only add an alias for a different name.')+'</p>'
    for room,eid in sorted(mapping.items()):
        out+=form('map','<div class="radio-row"><span>'+e(room)+' · '+e(eid)+'</span><input type="hidden" name="room" value="'+e(room)+'">'+button(t('Entfernen','Remove'))+'</div>')
    opts=''.join('<option value="'+e(row['location'][3:])+'">'+e(row['name'])+' · '+e(row['location'][3:])+'</option>' for row in cached_ha(path))
    if opts:
        out+=form('map','<div class="radio-row"><label>'+t('Name des Wiedergabeziels','Playback target name')+'<input name="room" maxlength="100" required></label><label>HA Media Player<select name="entity" required><option value="">'+t('Bitte auswählen','Please select')+'</option>'+opts+'</select></label>'+button(t('Alias speichern','Save alias'))+'</div>')
    return out+'</details>'


def render(path,csrf,language):
    d=load(path);e,t,form,button=_render_helpers(csrf,language)
    out='<section id="radio-browser">'
    out+=form('options','<label class="integration-toggle"><span>'+t('Radio Browser aktivieren','Enable Radio Browser')+'</span><input type="checkbox" name="enabled" value="1"'+(' checked' if d.get('enabled') else '')+' onchange="this.form.requestSubmit()"></label><noscript>'+button(t('Speichern','Save'))+'</noscript>')
    if not d.get('enabled'):return out+'</section>'
    if not targets(path):out+='<p class="hint">'+t('Noch keine kompatible Audioausgabe gefunden. Unter Audioausgabe Lautsprecher laden.','No compatible audio output found. Load speakers under Audio outputs.')+'</p>'
    out+='<p class="hint">'+t('Globale Favoriten. Nur vertrauenswürdige öffentliche Streams hinzufügen.','Global favorites. Only add trusted public streams.')+'</p><h4>'+t('Radiofavoriten','Radio favorites')+'</h4>'
    fav=d.get('favorites',[]) or [];saved={r['id'] for r in fav}
    out+='<div class="radio-list">'
    for row in fav:
        hidden='<input type="hidden" name="station" value="'+e(row['id'])+'">'
        out+='<div class="radio-item">'+form('remove','<div class="radio-row"><span>'+e(row['name'])+'</span>'+hidden+button(t('Entfernen','Remove'))+'</div>')
        out+='<details><summary>'+t('Senderlogo (optional)','Station logo (optional)')+'</summary>'+form('logo',hidden+'<label>'+t('Öffentliche Bild-URL','Public image URL')+'<input type="url" name="logo" maxlength="2048" value="'+e(row.get('logo',''))+'"></label>'+button(t('Speichern','Save')))+'</details></div>'
    out+='</div>'
    out+=form('search','<div class="radio-row radio-search"><label>'+t('Sender suchen','Find station')+'<input name="query" minlength="2" maxlength="100" required></label>'+button(t('Suchen','Search'))+'</div>')
    with _LOCK:hit=_SEARCH.get(str(path))
    if hit and time.monotonic()-hit[0]<300:
        out+='<h4>'+t('Suchergebnisse','Search results')+'</h4>'
        if not hit[1]:out+='<p>'+t('Keine Sender gefunden','No stations found')+'</p>'
        out+='<div class="radio-list">'
        for row in hit[1]:
            out+='<div class="radio-item">'
            text='<span><strong>'+e(row['name'])+'</strong><small>'+e(' · '.join(v for v in (row['country'],row['codec']) if v))+'</small></span>'
            if row['id'] in saved:
                out+='<div class="radio-row">'+text+'<small>'+t('Hinzugefügt','Added')+'</small></div>'
            else:out+=form('add','<div class="radio-row">'+text+'<input type="hidden" name="station" value="'+e(row['id'])+'">'+button(t('Hinzufügen','Add'))+'</div>')
            out+='</div>'
        out+='</div>'
    return out+'</section>'
